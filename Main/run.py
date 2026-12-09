"""Turn input files into map entries, and run one entry into its output files.

resolve_inputs(files, ...) -> (entries, paths): what maps the files offer.
create_map(entry, paths, provinsi, kabupaten, out_dir) -> (name, files, seconds):
    set cfg, call execute(), save the PNGs, move the CSV/Word files under
    readable names, and check every requested output was made.
"""

import contextlib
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
ROLES = ('prakiraan', 'analisis', 'hth')
_DEFAULT_STASIUN = cfg.nama_stasiun

# A file with no recognised name, described only by --jenis.
_ROLE_BY_JENIS = {'Prakiraan': 'prakiraan', 'Probabilistik': 'prakiraan',
                  'Analisis': 'analisis', 'HTH': 'hth'}
# The parse_filename() record of a file whose name says nothing.
_BLANK_RECORD = dict(role=None, kind=None, model=None, year=None, month=None, dasarian=None,
                     year_ver=None, month_ver=None, dasarian_ver=None, version=None)


# =============================================================================
# INPUT FILES -> MAP ENTRIES
# =============================================================================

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
    """A period option as an int within its range; None when not given."""
    if value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"--{name} must be an integer") from None
    if not minimum <= number <= maximum:
        raise ValueError(f"--{name} must be between {minimum} and {maximum}")
    return number


def _kind_for(role, jenis, tipe):
    """The file kind (as parse_filename names it) for a file described by options."""
    if jenis == 'Probabilistik':
        return 'prob'
    if role == 'prakiraan':
        return 'psh' if tipe == 'Sifat Hujan' else 'pch'
    if tipe == 'SPI':
        return 'spi'
    return 'hth' if role == 'hth' else 'analisis'


def _apply_version(item, version, name):
    """Set the version fields from --version YYYY-MM-DD, checking it against the name's."""
    if not version:
        item.setdefault('version_day', item['version'][2] if item.get('version') else None)
        return
    try:
        version_date = date.fromisoformat(version)
    except (TypeError, ValueError):
        raise ValueError("--version must be YYYY-MM-DD") from None
    version_tuple = (version_date.year, version_date.month, version_date.day)
    existing = item.get('version')
    if existing and tuple(existing) != version_tuple:
        raise ValueError(f"--version {version} contradicts {name} "
                         f"({existing[0]:04d}-{existing[1]:02d}-{existing[2]:02d})")
    fields = (version_date.year, version_date.month, dasarian_of_day(version_date.day))
    for field, value in zip(('year_ver', 'month_ver', 'dasarian_ver'), fields):
        if item.get(field) is not None and item[field] != value:
            raise ValueError(f"--version {version} contradicts {name}")
        item[field] = value
    item['version'] = version_tuple
    item['version_day'] = version_date.day


def _apply_options(record, columns, role, kind, file_key, *, skala, year, month, dasarian,
                   version, from_name):
    """The file's record with the period options filled in and checked against its name.

    Returns (record, the map's skala). An option may fill a field the name left
    empty, never change one it set. from_name: the name was recognised.
    """
    name = os.path.basename(file_key)
    item = dict(record, file=file_key, role=role, kind=kind)

    requested = {
        'year': _period_value(year, 'year', 1, 9999),
        'month': _period_value(month, 'month', 1, 12),
        'dasarian': _period_value(dasarian, 'dasarian', 1, 3),
    }
    if (requested['dasarian'] is not None and item.get('year') is not None
            and item.get('dasarian') is None):
        # A dated name without a dasarian is a monthly file.
        raise ValueError(f"--dasarian contradicts {name} (monthly)")
    for field, value in requested.items():
        if value is None:
            continue
        if item.get(field) is not None and item[field] != value:
            raise ValueError(f"--{field} {value} contradicts {name} ({item[field]})")
        item[field] = value

    _apply_version(item, version, name)

    missing = [f"--{field}" for field in ('year', 'month') if item.get(field) is None]
    if role in ('hth', 'prakiraan') and item.get('year_ver') is None:
        missing.append('--version')
    if missing:
        raise ValueError(f"{name} needs {', '.join(missing)}")

    # A recognised name can carry an impossible period (month 13 in the file name).
    year_now, month_now, das_now = item.get('year'), item.get('month'), item.get('dasarian')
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

    has_dasarian = item.get('dasarian') is not None
    if kind == 'spi' and (has_dasarian or skala == 'Dasarian'):
        raise ValueError("SPI is monthly only")
    if skala and skala not in ('Bulanan', 'Dasarian'):
        raise ValueError("--skala must be Bulanan or Dasarian")
    if skala == 'Dasarian' and not has_dasarian:
        if from_name:
            raise ValueError(f"--skala Dasarian contradicts {name}")
        raise ValueError(f"{name} needs --dasarian with --skala Dasarian")
    if skala == 'Bulanan' and has_dasarian:
        raise ValueError(f"--skala Bulanan contradicts {name}")

    item['offers'] = _offers(kind, item.get('dasarian'), columns)
    return item, ('Dasarian' if has_dasarian else 'Bulanan')


def _normal_entry(skala, year, month, dasarian):
    """The one entry of a Normal map, which has no input file."""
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
    return dict(code='NOR', role=None, skala=scale, year=y, month=m,
                dasarian=das, year_ver=None, month_ver=None, dasarian_ver=None,
                version_day=None, file=None, file_pembanding=None, kolom=None,
                kolom_pembanding=None, cadangan=False, stem='NOR')


def resolve_inputs(files, forecast=None, analysis=None, jenis=None, tipe=None,
                   skala=None, year=None, month=None, dasarian=None, version=None):
    """Resolve recognized and explicitly described files into create_map entries.

    Returns ``(entries, paths)``. ``paths`` maps each entry's base-name ``file``
    key to its absolute filesystem path. Each entry has the fields emitted by
    ``detect_maps`` plus ``role``, ``version_day`` and ``skala``.
    """
    if jenis == 'Normal':
        if files or forecast or analysis:
            raise ValueError("--jenis Normal takes no input files")
        return [_normal_entry(skala, year, month, dasarian)], {}

    # A --forecast/--analysis role overrides the role a recognised name gives.
    sources = [(path, None) for path in (files or [])]
    if forecast:
        sources.append((forecast, 'prakiraan'))
    if analysis:
        sources.append((analysis, 'analisis'))
    if not sources:
        raise ValueError("no input files; provide files or --jenis Normal")

    paths, records, scales = {}, [], {}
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
        if explicit_role:
            role = explicit_role
        elif parsed:
            role = parsed['role']
        elif jenis in _ROLE_BY_JENIS:
            role = _ROLE_BY_JENIS[jenis]
        else:
            raise ValueError(f"{file_key} is not recognized; add --forecast or --analysis, or set --jenis")

        if parsed and parsed['role'] == role:
            kind = parsed['kind']
        else:
            kind = _kind_for(role, jenis, tipe)

        record, scales[file_key] = _apply_options(
            parsed or _BLANK_RECORD, columns, role, kind, file_key, skala=skala,
            year=year, month=month, dasarian=dasarian, version=version,
            from_name=parsed is not None)
        records.append(record)

    by_file = {record['file']: record for record in records}
    maps = detect_maps(records)
    for entry in maps:
        record = by_file[entry['file']]
        entry['role'] = None if entry['code'] in ('VER', 'BIAS') else record['role']
        entry['version_day'] = record.get('version_day')
        entry['skala'] = scales[entry['file']]
    # SPI is monthly only: a dasarian analysis file with an SPI column still
    # makes its ACH/ASH maps, without an SPI one.
    maps = [m for m in maps if not (m['code'] == 'SPI' and m['skala'] == 'Dasarian')]
    return maps, paths


# =============================================================================
# ONE ENTRY: OPTIONS, NAME, CFG
# =============================================================================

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
    """The entry's opsi with defaults filled in; unknown keys and impossible combinations raise."""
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
    """(provinces, districts, options) of a run; raises ValueError before anything runs."""
    if not isinstance(entry, dict):
        raise ValueError("entry must be a dict")
    code = entry.get('code')
    if code not in MAPS_ALL:
        raise ValueError(f"Unknown map code: {code!r}")
    # Normal has no file, and VER/BIAS read two files of different roles.
    allowed_roles = (None,) + ROLES if code in ('NOR', 'VER', 'BIAS') else ROLES
    if entry.get('role') not in allowed_roles:
        raise ValueError("entry.role must be 'prakiraan', 'analisis', or 'hth'")
    provinsi = _region_names(provinsi)
    kabupaten = _region_names(kabupaten)
    if not provinsi and not kabupaten:
        raise ValueError("at least one province or kabupaten is required")
    return provinsi, kabupaten, _options(entry)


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
    if entry['code'] not in WITH_VERSION or not entry.get('year_ver'):
        return ''
    day = entry.get('version_day')
    if day:
        return f"versi {day} {number_to_bulan(entry['month_ver'])} {entry['year_ver']}"
    return (f"versi {number_to_bulan(entry['month_ver'])} Dasarian "
            f"{dasarian_romawi(entry['dasarian_ver'])} {entry['year_ver']}")


def _make_name(entry, taken):
    """Readable name of the map, made unique against taken: version first, then a number."""
    name = _title(entry)
    if name in taken and _version_text(entry):
        name += f" ({_version_text(entry)})"
    base, number = name, 2
    while name in taken:
        name, number = f"{base} ({number})", number + 1
    return re.sub(r'[\\/:*?"<>|]', '', ' '.join(name.split()))


def expected_outputs(entry):
    """Return requested output labels as ``kind[:label]`` strings."""
    if not isinstance(entry, dict) or entry.get('code') not in MAPS_ALL:
        code = entry.get('code') if isinstance(entry, dict) else None
        raise ValueError(f"Unknown map code: {code!r}")
    options = _options(entry)
    prob = entry['code'] == 'PROB'
    # A templated Probabilistik run makes one combined PNG; PNG-only makes six.
    if prob and options['png']:
        outputs = [f'png:{key}' for key in PROB_KEYS]
    else:
        outputs = ['png']
    if options['csv'] and prob:
        outputs += [f'csv:{key}' for key in PROB_KEYS]
    elif options['csv']:
        outputs.append('csv')
    if options['word']:
        outputs.append('word')
    return outputs


def _set_cfg(entry, paths, provinsi, kabupaten, output_dir, options):
    """Point every cfg field a run reads at this entry; return (peta, tipe) for execute()."""
    code = entry['code']
    peta, tipe = MAPS_ALL[code]
    cfg.ask_upload = False
    cfg.output_dir = output_dir
    cfg.output_is_final = False
    cfg.wilayah, cfg.provinsi, cfg.kabupaten = None, list(provinsi), list(kabupaten)
    cfg.jenis_peta, cfg.tipe_peta, cfg.skala_peta = peta, [tipe], entry['skala']
    cfg.year = int(entry['year'])
    cfg.dasarian = int(entry['dasarian']) if entry['skala'] == 'Dasarian' and entry.get('dasarian') else None
    if code in WITH_VERSION:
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
    if code in ('VER', 'BIAS'):
        cfg.file_prakiraan = main
        cfg.file_analisis = paths.get(entry.get('file_pembanding'))
    elif entry.get('role') == 'hth':
        cfg.file_hth = main
    elif entry.get('role') == 'analisis':
        cfg.file_analisis = main
    else:
        cfg.file_prakiraan = main
    return peta, tipe


# =============================================================================
# ONE ENTRY: OUTPUT FILES
# =============================================================================

def _free_path(path, brackets):
    """path itself if free, else the first free 'name (2).ext' (brackets) or 'name 2.ext'."""
    base, ext = os.path.splitext(path)
    number = 2
    while os.path.exists(path):
        if brackets:
            path = f'{base} ({number}){ext}'
        else:
            path = f'{base} {number}{ext}'
        number += 1
    return path


def _save_pngs(data, out_dir, name):
    """Save the run's in-memory images; return (kind, label, path) of each."""
    if not isinstance(data, dict):
        return []

    images = []
    if data.get('image') is not None:
        images.append(('', data['image']))
    else:  # Probabilistik PNG-only: six sub-maps
        for key in PROB_KEYS:
            sub = data.get(f'result_{key}')
            if isinstance(sub, dict) and sub.get('image') is not None:
                images.append((key, sub['image']))

    saved = []
    for key, image in images:
        suffix = f' ({key})' if key else ''
        path = _free_path(os.path.join(out_dir, f'Peta {name}{suffix}.png'), brackets=True)
        image.save(path, format='PNG')
        saved.append(('png', key, path))
    return saved


def _move_written_files(raw_dir, out_dir, name):
    """Move the files execute() wrote to raw_dir under readable names.

    Returns (kind, label, path) of each; kind is None for an unexpected file,
    which is kept under its own name rather than silently discarded.
    """
    moved = []
    for filename in sorted(os.listdir(raw_dir)):
        low = filename.lower()
        key = ''
        if low.endswith('.docx'):
            kind, target = 'word', f'Laporan {name}.docx'
        elif low.endswith('.csv'):
            for prob_key in PROB_KEYS:
                if f'_{prob_key}' in low:
                    key = prob_key
                    break
            suffix = f' ({key})' if key else ''
            kind, target = 'csv', f'Data {name}{suffix}.csv'
        else:
            kind, target = None, filename
        path = _free_path(os.path.join(out_dir, target), brackets=False)
        shutil.move(os.path.join(raw_dir, filename), path)
        moved.append((kind, key, path))
    return moved


def _release(data, new_figures):
    """Close the run's figures and images, so a long batch does not pile them up."""
    import matplotlib.pyplot as plt

    parts = []
    if isinstance(data, dict):
        parts = [data] + [data.get(f'result_{key}') for key in PROB_KEYS]
    for part in parts:
        if not isinstance(part, dict):
            continue
        if part.get('fig') is not None:
            plt.close(part['fig'])
        if part.get('image') is not None:
            with contextlib.suppress(Exception):
                part['image'].close()
    for figure in new_figures:
        plt.close(figure)


def _missing_outputs(expected, outputs):
    """(kind, label, reason) of each expected output that is not on disk."""
    made = set()
    for kind, label, path in outputs:
        if kind and os.path.isfile(path):
            made.add(f'{kind}:{label}' if label else kind)

    missing = []
    for item in expected:
        if item in made:
            continue
        kind, _, label = item.partition(':')
        if kind == 'word':
            reason = "Word not produced; see the message printed by word.arrange_word"
        else:
            reason = f"{kind.upper()} not produced"
        missing.append((kind, label, reason))
    return missing


def create_map(entry, paths, provinsi, kabupaten, out_dir, taken=()):
    """Run one resolved map entry; return its readable name, files and seconds."""
    provinsi, kabupaten, options = _validate(entry, provinsi, kabupaten)
    expected = expected_outputs(entry)
    name = _make_name(entry, set(taken))

    import matplotlib.pyplot as plt

    os.makedirs(out_dir, exist_ok=True)
    raw_dir = tempfile.mkdtemp(prefix='.raw-', dir=out_dir)  # execute() writes CSV/Word here
    output_was_final = cfg.output_is_final
    figures_before = set(plt.get_fignums())
    start = time.time()
    data = None
    outputs = []
    try:
        try:
            peta, tipe = _set_cfg(entry, paths, provinsi, kabupaten, raw_dir, options)
            data = execute(peta, tipe, entry['skala'], int(entry['month']))
        finally:
            # Keep whatever was made, even when the run failed, then free memory.
            try:
                outputs = _save_pngs(data, out_dir, name) + _move_written_files(raw_dir, out_dir, name)
            finally:
                _release(data, set(plt.get_fignums()) - figures_before)
                if os.path.isdir(raw_dir) and not os.listdir(raw_dir):
                    os.rmdir(raw_dir)
    finally:
        # Scoped to this call: a later direct execute() reports its CSV path again.
        cfg.output_is_final = output_was_final
    seconds = time.time() - start

    files = [path for _, _, path in outputs]
    missing = _missing_outputs(expected, outputs)
    if missing:
        raise MissingOutputs(name, files, missing, seconds)
    return name, files, seconds
