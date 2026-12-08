"""Run one resolved map entry and collect its output files."""

import os
import re
import shutil
import tempfile
import time
from datetime import date

from . import execute
from .config import cfg
from .filenames import MAPS, _offers, dasarian_of_day, detect_maps, parse_filename
from .utils import dasarian_romawi, number_to_bulan


MAPS_ALL = dict(MAPS, NOR=('Normal', 'Curah Hujan'))
PROB_KEYS = ('b50', 'b100', 'b150', 'a50', 'a100', 'a150')
WITH_VERSION = ('PCH', 'PSH', 'PROB', 'VER', 'BIAS', 'HTH')
_DEFAULT_STASIUN = cfg.nama_stasiun


def _input_columns(path):
    """Read just the header, using the same formats as the map loaders."""
    import pandas as pd

    ext = os.path.splitext(path)[1].lower()
    if ext == '.csv':
        return list(pd.read_csv(path, sep=None, engine='python', nrows=0).columns)
    if ext in ('.xls', '.xlsx'):
        return list(pd.read_excel(path, nrows=0).columns)
    raise ValueError(f"Unsupported input format: {path}")


def _period_value(value, name, minimum, maximum):
    if value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"--{name} must be an integer") from None
    if not minimum <= number <= maximum:
        raise ValueError(f"--{name} must be between {minimum} and {maximum}")
    return number


def _free_input(parsed, columns, role, kind, file_key, *, skala=None, year=None,
                month=None, dasarian=None, version=None, is_free=True):
    """Return a parse_filename-shaped record with explicit fields filled in."""
    item = dict(parsed or {})
    item.update(file=file_key, role=role, kind=kind)
    if is_free:
        item.setdefault('year', None)
        item.setdefault('month', None)
        item.setdefault('dasarian', None)
        item.setdefault('year_ver', None)
        item.setdefault('month_ver', None)
        item.setdefault('dasarian_ver', None)
        item.setdefault('version', None)

    requested = {
        'year': _period_value(year, 'year', 1, 9999),
        'month': _period_value(month, 'month', 1, 12),
        'dasarian': _period_value(dasarian, 'dasarian', 1, 3),
    }
    name = os.path.basename(file_key)
    if (requested['dasarian'] is not None and item.get('year') is not None
            and item.get('dasarian') is None):
        # A dated name without a dasarian is a monthly file.
        raise ValueError(f"--dasarian contradicts {name} (monthly)")
    for field, value in requested.items():
        if value is not None:
            if item.get(field) is not None and item[field] != value:
                raise ValueError(f"--{field} {value} contradicts {os.path.basename(file_key)} ({item[field]})")
            if item.get(field) is None:
                item[field] = value

    version_date = None
    if version:
        try:
            version_date = date.fromisoformat(version)
        except (TypeError, ValueError):
            raise ValueError("--version must be YYYY-MM-DD") from None
        version_tuple = (version_date.year, version_date.month, version_date.day)
        version_fields = (version_date.year, version_date.month, dasarian_of_day(version_date.day))
        existing = item.get('version')
        if existing and tuple(existing) != version_tuple:
            raise ValueError(f"--version {version} contradicts {os.path.basename(file_key)} ({existing[0]:04d}-{existing[1]:02d}-{existing[2]:02d})")
        for field, value in zip(('year_ver', 'month_ver', 'dasarian_ver'), version_fields):
            if item.get(field) is not None and item[field] != value:
                raise ValueError(f"--version {version} contradicts {os.path.basename(file_key)}")
            item[field] = value
        item['version'] = version_tuple
        item['version_day'] = version_date.day
    else:
        item.setdefault('version_day', item['version'][2] if item.get('version') else None)

    missing = [f"--{field}" for field in ('year', 'month') if item.get(field) is None]
    if role in ('hth', 'prakiraan') and item.get('year_ver') is None:
        missing.append('--version')
    if missing:
        raise ValueError(f"{os.path.basename(file_key)} needs {', '.join(missing)}")

    month_now, das_now, year_now = item.get('month'), item.get('dasarian'), item.get('year')
    if year_now is not None and not 1 <= year_now <= 9999:
        raise ValueError(f"{name}: year {year_now} must be between 1 and 9999")
    if month_now is not None and not 1 <= month_now <= 12:
        raise ValueError(f"{name}: month {month_now} must be between 1 and 12")
    if das_now is not None and not 1 <= das_now <= 3:
        raise ValueError(f"{name}: dasarian {das_now} must be between 1 and 3")
    if item.get('version'):
        try:
            date(*item['version'])
        except (TypeError, ValueError):
            raise ValueError(f"{name}: version {tuple(item['version'])} is not a real date") from None
    if kind == 'spi' and (das_now is not None or skala == 'Dasarian'):
        raise ValueError("SPI is monthly only")

    inferred_skala = 'Dasarian' if item.get('dasarian') is not None else 'Bulanan'
    if skala and skala not in ('Bulanan', 'Dasarian'):
        raise ValueError("--skala must be Bulanan or Dasarian")
    if skala == 'Dasarian' and item.get('dasarian') is None:
        if is_free:
            raise ValueError(f"{os.path.basename(file_key)} needs --dasarian with --skala Dasarian")
        raise ValueError(f"--skala Dasarian contradicts {os.path.basename(file_key)}")
    if skala == 'Bulanan' and item.get('dasarian') is not None:
        raise ValueError(f"--skala Bulanan contradicts {os.path.basename(file_key)}")
    item['offers'] = _offers(kind, item.get('dasarian'), columns)
    return item, inferred_skala


def resolve_inputs(files, forecast=None, analysis=None, jenis=None, tipe=None,
                   skala=None, year=None, month=None, dasarian=None, version=None):
    """Resolve recognized and explicitly described files into create_map entries.

    Returns ``(entries, paths)``. ``paths`` maps each entry's base-name ``file``
    key to its absolute filesystem path. Each entry has the fields emitted by
    ``detect_maps`` plus ``role``, ``version_day`` and ``skala``.
    """
    if jenis == 'Normal' and (files or forecast or analysis):
        raise ValueError("--jenis Normal takes no input files")
    sources = [(path, None) for path in (files or [])]
    if forecast:
        sources.append((forecast, 'prakiraan'))
    if analysis:
        sources.append((analysis, 'analisis'))
    paths, parsed_files, roles, scales = {}, [], {}, {}
    for path, explicit_role in sources:
        absolute = os.path.abspath(os.fspath(path))
        if not os.path.isfile(absolute):
            raise FileNotFoundError(absolute)
        file_key = os.path.basename(absolute)
        if file_key in paths:
            raise ValueError(f"Input files have duplicate base name: {file_key}")
        paths[file_key] = absolute
        columns = _input_columns(absolute)
        parsed = parse_filename(file_key, columns)
        parsed_role = parsed.get('role') if parsed else None
        if explicit_role:
            role = explicit_role
            if parsed_role == explicit_role:
                inferred_kind = parsed['kind']
            else:
                inferred_kind = ('prob' if jenis == 'Probabilistik' else
                                 'psh' if role == 'prakiraan' and tipe == 'Sifat Hujan' else
                                 'pch' if role == 'prakiraan' else
                                 'spi' if tipe == 'SPI' else 'analisis')
        elif parsed:
            role, inferred_kind = parsed['role'], parsed['kind']
        else:
            role_by_jenis = {'Prakiraan': 'prakiraan', 'Probabilistik': 'prakiraan',
                             'Analisis': 'analisis', 'HTH': 'hth'}
            if jenis not in role_by_jenis:
                raise ValueError(f"{file_key} is not recognized; add --forecast or --analysis, or set --jenis")
            role = role_by_jenis[jenis]
            inferred_kind = ('prob' if jenis == 'Probabilistik' else
                             'psh' if role == 'prakiraan' and tipe == 'Sifat Hujan' else
                             'pch' if role == 'prakiraan' else
                             'spi' if tipe == 'SPI' else 'analisis' if role == 'analisis' else 'hth')
        if parsed is None:
            parsed = {
                'file': file_key, 'role': role, 'kind': inferred_kind, 'model': None,
                'year': None, 'month': None, 'dasarian': None,
                'year_ver': None, 'month_ver': None, 'dasarian_ver': None,
                'version': None,
            }
        # A supplied role flag intentionally overrides a recognized file's role.
        parsed, map_scale = _free_input(
            parsed, columns, role,
            parsed['kind'] if parsed_role == role else inferred_kind,
            file_key, skala=skala,
            year=year, month=month, dasarian=dasarian, version=version,
            is_free=not bool(parse_filename(file_key, columns)),
        )
        parsed_files.append(parsed)
        roles[file_key] = role
        scales[file_key] = map_scale

    if not parsed_files and jenis == 'Normal':
        y = _period_value(year, 'year', 1, 9999)
        m = _period_value(month, 'month', 1, 12)
        missing = [f"--{name}" for name, value in (('year', y), ('month', m)) if value is None]
        das = _period_value(dasarian, 'dasarian', 1, 3)
        scale = skala or 'Bulanan'
        if scale not in ('Bulanan', 'Dasarian'):
            raise ValueError("--skala must be Bulanan or Dasarian")
        if scale == 'Dasarian' or das is not None:
            raise ValueError("Normal is monthly only")
        if missing:
            raise ValueError(f"Normal needs {', '.join(missing)}")
        return ([dict(code='NOR', role=None, skala=scale, year=y, month=m,
                      dasarian=das, year_ver=None, month_ver=None, dasarian_ver=None,
                      version_day=None, file=None, file_pembanding=None, kolom=None,
                      kolom_pembanding=None, cadangan=False, stem='NOR')], {})
    if not parsed_files:
        raise ValueError("no input files; provide files or --jenis Normal")

    maps = detect_maps(parsed_files)
    for entry in maps:
        main_source = next(item for item in parsed_files if item['file'] == entry['file'])
        entry['role'] = None if entry['code'] in ('VER', 'BIAS') else roles[entry['file']]
        entry['version_day'] = main_source.get('version_day')
        entry['skala'] = scales[entry['file']]
    # SPI is monthly only: a dasarian analysis file with an SPI column still
    # makes its ACH/ASH maps, without an SPI one.
    maps = [m for m in maps if not (m['code'] == 'SPI' and m['skala'] == 'Dasarian')]
    return maps, paths


class MissingOutputs(Exception):
    """Raised when a requested output was not created by a map run."""

    def __init__(self, name, files, missing, seconds):
        self.name = name
        self.files = files
        self.missing = missing
        self.seconds = seconds
        super().__init__(f"Map {name!r} did not produce requested outputs: " +
                         ", ".join(f"{kind} {label}" for kind, label, _ in missing))


def _options(entry):
    options = dict(entry.get('opsi') or {})
    allowed = {'png', 'laut', 'word', 'csv', 'verif_mode', 'stasiun'}
    unknown = sorted(set(options) - allowed)
    if unknown:
        raise ValueError(f"Unknown opsi key: {unknown[0]}")
    result = {'png': False, 'laut': True, 'word': False, 'csv': False,
              'verif_mode': 'kuantitatif', 'stasiun': _DEFAULT_STASIUN}
    result.update(options)
    if result['verif_mode'] not in ('kuantitatif', 'kualitatif'):
        raise ValueError("opsi.verif_mode must be 'kuantitatif' or 'kualitatif'")
    if result['word'] and result['png']:
        raise ValueError("opsi.word cannot be combined with opsi.png")
    if result['word'] and entry.get('code') == 'BIAS':
        raise ValueError("opsi.word is not supported for BIAS")
    return result


def _region_names(value):
    if value is None:
        return []
    values = value.split(',') if isinstance(value, str) else value
    if not isinstance(values, (list, tuple)):
        raise ValueError("provinsi and kabupaten must be a list, string, or None")
    return [str(name).strip() for name in values if name is not None and str(name).strip()]


def _validate(entry, provinsi, kabupaten):
    if not isinstance(entry, dict):
        raise ValueError("entry must be a dict")
    code = entry.get('code')
    if code not in MAPS_ALL:
        raise ValueError(f"Unknown map code: {code!r}")
    if code not in ('NOR', 'VER', 'BIAS'):
        role = entry.get('role')
        if role not in ('prakiraan', 'analisis', 'hth'):
            raise ValueError("entry.role must be 'prakiraan', 'analisis', or 'hth'")
    elif entry.get('role') is not None and entry.get('role') not in ('prakiraan', 'analisis', 'hth'):
        raise ValueError("entry.role must be 'prakiraan', 'analisis', or 'hth'")
    provinsi = _region_names(provinsi)
    kabupaten = _region_names(kabupaten)
    if not provinsi and not kabupaten:
        raise ValueError("at least one province or kabupaten is required")
    options = _options(entry)
    return provinsi, kabupaten, options


def _needs_version(code):
    return code in WITH_VERSION


def _title(entry):
    peta, tipe = MAPS_ALL[entry['code']]
    if entry['code'] == 'HTH':
        head = 'Hari Tanpa Hujan'
    elif entry['code'] == 'NOR':
        head = 'Normal Curah Hujan'
    else:
        head = f'{peta} {tipe}'
    if not entry.get('month') or not entry.get('year'):
        return head
    when = f"Bulan {number_to_bulan(entry['month'])}"
    if entry.get('skala') == 'Dasarian' and entry.get('dasarian'):
        when += f" Dasarian {dasarian_romawi(entry['dasarian'])}"
    return f"{head} {when} {entry['year']}"


def _version_text(entry):
    if not _needs_version(entry['code']) or not entry.get('year_ver'):
        return ''
    day = entry.get('version_day')
    if day:
        return f"versi {day} {number_to_bulan(entry['month_ver'])} {entry['year_ver']}"
    return (f"versi {number_to_bulan(entry['month_ver'])} Dasarian "
            f"{dasarian_romawi(entry['dasarian_ver'])} {entry['year_ver']}")


def _safe_name(name):
    return re.sub(r'[\\/:*?"<>|]', '', ' '.join(name.split()))


def _make_name(entry, taken):
    name = _title(entry)
    used = set(taken)
    if name in used and _version_text(entry):
        name += f" ({_version_text(entry)})"
    base, number = name, 2
    while name in used:
        name, number = f"{base} ({number})", number + 1
    return _safe_name(name)


def expected_outputs(entry):
    """Return requested output labels as ``kind[:label]`` strings."""
    if not isinstance(entry, dict) or entry.get('code') not in MAPS_ALL:
        code = entry.get('code') if isinstance(entry, dict) else None
        raise ValueError(f"Unknown map code: {code!r}")
    options = _options(entry)
    outputs = []
    if entry.get('code') == 'PROB' and options['png']:
        outputs.extend(f'png:{key}' for key in PROB_KEYS)
    else:
        outputs.append('png')
    if options['csv']:
        if entry.get('code') == 'PROB':
            outputs.extend(f'csv:{key}' for key in PROB_KEYS)
        else:
            outputs.append('csv')
    if options['word']:
        outputs.append('word')
    return outputs


def _set_cfg(entry, paths, provinsi, kabupaten, output_dir, options):
    peta, tipe = MAPS_ALL[entry['code']]
    cfg.ask_upload = False
    cfg.output_dir = output_dir
    cfg.output_is_final = False
    cfg.wilayah = None; cfg.provinsi = list(provinsi); cfg.kabupaten = list(kabupaten)
    cfg.jenis_peta, cfg.tipe_peta, cfg.skala_peta = peta, [tipe], entry['skala']
    cfg.year = int(entry['year'])
    cfg.dasarian = int(entry['dasarian']) if entry['skala'] == 'Dasarian' and entry.get('dasarian') else None
    if _needs_version(entry['code']):
        cfg.year_ver = int(entry['year_ver'])
        cfg.month_ver = int(entry['month_ver'])
        cfg.dasarian_ver = int(entry['dasarian_ver'])
    else:
        cfg.year_ver, cfg.month_ver, cfg.dasarian_ver = cfg.year, int(entry['month']), cfg.dasarian
    cfg.png_only = bool(options['png'])
    cfg.hgt = bool(options['laut']) and not cfg.png_only
    cfg.create_word = bool(options['word'])
    cfg.export_csv = bool(options['csv'])
    cfg.verif_mode = options['verif_mode']
    cfg.nama_stasiun = options['stasiun']
    cfg.kolom = entry.get('kolom') or None
    cfg.kolom_pembanding = entry.get('kolom_pembanding') or None
    cfg.stress_test = False

    cfg.file_prakiraan = cfg.file_analisis = cfg.file_hth = None
    main = paths.get(entry.get('file'))
    role = entry.get('role')
    if entry['code'] in ('VER', 'BIAS'):
        cfg.file_prakiraan = main
        cfg.file_analisis = paths.get(entry.get('file_pembanding'))
    elif role == 'hth':
        cfg.file_hth = main
    elif role == 'analisis':
        cfg.file_analisis = main
    else:
        cfg.file_prakiraan = main
    return peta, tipe


def _numbered_path(path):
    base, ext = os.path.splitext(path)
    candidate, number = path, 2
    while os.path.exists(candidate):
        candidate, number = f'{base} ({number}){ext}', number + 1
    return candidate


def _save_png(image, path):
    path = _numbered_path(path)
    image.save(path, format='PNG')
    return path


def _move(src, dst):
    base, ext = os.path.splitext(dst)
    number = 2
    while os.path.exists(dst):
        dst, number = f'{base} {number}{ext}', number + 1
    shutil.move(src, dst)
    return dst


def _release(data, new_figures=()):
    import matplotlib.pyplot as plt
    if not isinstance(data, dict):
        for figure in new_figures:
            plt.close(figure)
        return
    parts = [data] + [data.get(f'result_{key}') for key in PROB_KEYS]
    for part in parts:
        if not isinstance(part, dict):
            continue
        if part.get('fig') is not None:
            plt.close(part['fig'])
        try:
            if part.get('image') is not None:
                part['image'].close()
        except Exception:
            pass
    for figure in new_figures:
        plt.close(figure)


def _save_and_move(data, raw_dir, out_dir, name):
    files, made = [], []
    if isinstance(data, dict):
        if data.get('image') is not None:
            path = _save_png(data['image'], os.path.join(out_dir, f'Peta {name}.png'))
            files.append(path)
            made.append(('png', '', path))
        else:
            for key in PROB_KEYS:
                sub = data.get(f'result_{key}')
                if isinstance(sub, dict) and sub.get('image') is not None:
                    path = _save_png(sub['image'], os.path.join(out_dir, f'Peta {name} ({key}).png'))
                    files.append(path)
                    made.append(('png', key, path))
    for filename in sorted(os.listdir(raw_dir)):
        src = os.path.join(raw_dir, filename)
        low = filename.lower()
        if low.endswith('.docx'):
            path = _move(src, os.path.join(out_dir, f'Laporan {name}.docx'))
            files.append(path)
            made.append(('word', '', path))
        elif low.endswith('.csv'):
            key = next((key for key in PROB_KEYS if f'_{key}' in low), '')
            suffix = f' ({key})' if key else ''
            path = _move(src, os.path.join(out_dir, f'Data {name}{suffix}.csv'))
            files.append(path)
            made.append(('csv', key, path))
        else:
            # Preserve unexpected files instead of silently discarding them.
            path = _move(src, os.path.join(out_dir, filename))
            files.append(path)
    return files, made


def create_map(entry, paths, provinsi, kabupaten, out_dir, taken=()):
    """Run one resolved map entry; return its readable name, files and seconds."""
    provinsi, kabupaten, options = _validate(entry, provinsi, kabupaten)
    expected = expected_outputs(entry)
    name = _make_name(entry, taken)
    os.makedirs(out_dir, exist_ok=True)
    raw_dir = tempfile.mkdtemp(prefix='.raw-', dir=out_dir)
    output_was_final = cfg.output_is_final
    try:
        peta, tipe = _set_cfg(entry, paths, provinsi, kabupaten, raw_dir, options)

        data = None
        files = []
        made = []
        start = time.time()
        import matplotlib.pyplot as plt
        figures_before = set(plt.get_fignums())
        try:
            data = execute(peta, tipe, entry['skala'], int(entry['month']))
        finally:
            try:
                files, made = _save_and_move(data, raw_dir, out_dir, name)
            finally:
                _release(data, set(plt.get_fignums()) - figures_before)
                if os.path.isdir(raw_dir) and not os.listdir(raw_dir):
                    os.rmdir(raw_dir)
    finally:
        # Scoped to this call: a later direct execute() reports its CSV path again.
        cfg.output_is_final = output_was_final
    seconds = time.time() - start

    labels = {f'{kind}:{label}' if label else kind
              for kind, label, path in made if os.path.isfile(path)}
    missing = []
    for item in expected:
        kind, _, label = item.partition(':')
        if item not in labels:
            reason = "Word not produced; see the message printed by word.arrange_word" if kind == 'word' else f"{kind.upper()} not produced"
            missing.append((kind, label, reason))
    if missing:
        raise MissingOutputs(name, files, missing, seconds)
    return name, files, seconds
