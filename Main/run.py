"""Turn input files into map entries, and run one entry into its output files.

create_map(jenis_peta, tipe_peta, skala_peta, ...) -> files: the notebook's one
    call; plain settings in, upload, map, display and downloads handled here.
resolve_inputs(files, ...) -> (entries, paths): what maps the files offer (CLI).
run_entry(entry, paths, provinsi, kabupaten, out_dir) -> (name, files, seconds):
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
from .filenames import MAPS, PROB_COLUMNS, dasarian_of_day, detect_maps, parse_filename
from .utils import dasarian_romawi, number_to_bulan, standard_column


# PSPI (Prakiraan SPI) is made only by create_map(); no file name offers it.
MAPS_ALL = dict(MAPS, NOR=('Normal', 'Curah Hujan'), PSPI=('Prakiraan', 'SPI'))
PROB_KEYS = ('b50', 'b100', 'b150', 'a50', 'a100', 'a150')
WITH_VERSION = ('PCH', 'PSH', 'PSPI', 'PROB', 'VER', 'BIAS', 'HTH')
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
        return [dict(code='NOR', role=None, skala=scale, year=y, month=m,
                     dasarian=das, year_ver=None, month_ver=None, dasarian_ver=None,
                     version_day=None, file=None, file_pembanding=None, kolom=None,
                     kolom_pembanding=None, cadangan=False, stem='NOR')], {}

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

        import pandas as pd

        ext = os.path.splitext(absolute)[1].lower()
        if ext == '.csv':
            columns = list(pd.read_csv(absolute, sep=None, engine='python', nrows=0).columns)
        elif ext in ('.xls', '.xlsx'):
            columns = list(pd.read_excel(absolute, nrows=0).columns)
        else:
            raise ValueError(f"Unsupported input format: {absolute}")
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
            if jenis == 'Probabilistik':
                kind = 'prob'
            elif role == 'prakiraan':
                kind = 'psh' if tipe == 'Sifat Hujan' else 'pch'
            elif tipe == 'SPI':
                kind = 'spi'
            else:
                kind = 'hth' if role == 'hth' else 'analisis'

        name = os.path.basename(file_key)
        item = dict(parsed or _BLANK_RECORD, file=file_key, role=role, kind=kind)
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

        if not version:
            item.setdefault('version_day', item['version'][2] if item.get('version') else None)
        else:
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
            if parsed is not None:
                raise ValueError(f"--skala Dasarian contradicts {name}")
            raise ValueError(f"{name} needs --dasarian with --skala Dasarian")
        if skala == 'Bulanan' and has_dasarian:
            raise ValueError(f"--skala Bulanan contradicts {name}")

        if columns is None:
            default = {'pch': ['PCH'], 'psh': ['PSH'], 'prob': ['PROB'],
                       'analisis': ['ACH', 'ASH'], 'spi': ['SPI'], 'hth': ['HTH']}[kind]
            item['offers'] = {code: None for code in default}
        elif kind == 'hth':
            item['offers'] = {'HTH': None}
        else:
            cols = {standard_column(c) for c in columns}
            if kind == 'prob':
                item['offers'] = {'PROB': None} if all(c in cols for c in PROB_COLUMNS) else {}
            else:
                # Same preference order as get_pch() / get_psh().
                found = {
                    'pch': {'PCH': next((n for n in ('CH', 'VAL') if n in cols), None) if has_dasarian
                            else next((n for n in ('VAL', 'CH') if n in cols), None),
                            'PSH': next((n for n in ('SH',) if n in cols), None)},
                    'psh': {'PSH': next((n for n in ('SH', 'VAL') if n in cols), None) if has_dasarian
                            else next((n for n in ('VAL', 'SH') if n in cols), None)},
                    'analisis': {'ACH': next((n for n in ('CH',) if n in cols), None),
                                 'ASH': next((n for n in ('SH%',) if n in cols), None),
                                 'SPI': next((n for n in ('SPI',) if n in cols), None)},
                    'spi': {'SPI': next((n for n in ('SPI',) if n in cols), None)},
                }[kind]
                item['offers'] = {code: col for code, col in found.items() if col}
        record = item
        scales[file_key] = 'Dasarian' if has_dasarian else 'Bulanan'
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


def expected_outputs(entry):
    """Return requested output labels as ``kind[:label]`` strings."""
    if not isinstance(entry, dict) or entry.get('code') not in MAPS_ALL:
        code = entry.get('code') if isinstance(entry, dict) else None
        raise ValueError(f"Unknown map code: {code!r}")
    options = dict(entry.get('opsi') or {})
    allowed = {'png', 'laut', 'word', 'csv', 'verif_mode', 'stasiun'}
    unknown = sorted(set(options) - allowed)
    if unknown:
        raise ValueError(f"Unknown opsi key: {unknown[0]}")
    result = {'png': False, 'laut': True, 'word': False, 'csv': False,
              'verif_mode': 'kuantitatif', 'stasiun': _DEFAULT_STASIUN}
    result.update(options)
    options = result
    if options['verif_mode'] not in ('kuantitatif', 'kualitatif'):
        raise ValueError("opsi.verif_mode must be 'kuantitatif' or 'kualitatif'")
    if options['word'] and options['png']:
        raise ValueError("opsi.word cannot be combined with opsi.png")
    if options['word'] and entry.get('code') == 'BIAS':
        raise ValueError("opsi.word is not supported for BIAS")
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


# =============================================================================
# ONE ENTRY: OUTPUT FILES
# =============================================================================

def run_entry(entry, paths, provinsi, kabupaten, out_dir, taken=()):
    """Run one resolved map entry; return its readable name, files and seconds."""
    if not isinstance(entry, dict):
        raise ValueError("entry must be a dict")
    code = entry.get('code')
    if code not in MAPS_ALL:
        raise ValueError(f"Unknown map code: {code!r}")
    # Normal has no file, and VER/BIAS read two files of different roles.
    allowed_roles = (None,) + ROLES if code in ('NOR', 'VER', 'BIAS') else ROLES
    if entry.get('role') not in allowed_roles:
        raise ValueError("entry.role must be 'prakiraan', 'analisis', or 'hth'")
    if provinsi is None:
        provinsi = []
    else:
        provinsi = provinsi.split(',') if isinstance(provinsi, str) else provinsi
        if not isinstance(provinsi, (list, tuple)):
            raise ValueError("provinsi and kabupaten must be a list, string, or None")
        provinsi = [str(name).strip() for name in provinsi if name is not None and str(name).strip()]
    if kabupaten is None:
        kabupaten = []
    else:
        kabupaten = kabupaten.split(',') if isinstance(kabupaten, str) else kabupaten
        if not isinstance(kabupaten, (list, tuple)):
            raise ValueError("provinsi and kabupaten must be a list, string, or None")
        kabupaten = [str(name).strip() for name in kabupaten if name is not None and str(name).strip()]
    if not provinsi and not kabupaten:
        raise ValueError("at least one province or kabupaten is required")
    options = dict(entry.get('opsi') or {})
    allowed = {'png', 'laut', 'word', 'csv', 'verif_mode', 'stasiun'}
    unknown = sorted(set(options) - allowed)
    if unknown:
        raise ValueError(f"Unknown opsi key: {unknown[0]}")
    result = {'png': False, 'laut': True, 'word': False, 'csv': False,
              'verif_mode': 'kuantitatif', 'stasiun': _DEFAULT_STASIUN}
    result.update(options)
    options = result
    if options['verif_mode'] not in ('kuantitatif', 'kualitatif'):
        raise ValueError("opsi.verif_mode must be 'kuantitatif' or 'kualitatif'")
    if options['word'] and options['png']:
        raise ValueError("opsi.word cannot be combined with opsi.png")
    if options['word'] and entry.get('code') == 'BIAS':
        raise ValueError("opsi.word is not supported for BIAS")
    expected = expected_outputs(entry)
    taken = set(taken)
    peta, tipe = MAPS_ALL[entry['code']]
    if entry['code'] == 'HTH':
        head = 'Hari Tanpa Hujan'
    elif entry['code'] == 'NOR':
        head = 'Normal Curah Hujan'
    else:
        head = f'{peta} {tipe}'
    if not entry.get('month') or not entry.get('year'):
        name = head
    else:
        when = f"Bulan {number_to_bulan(entry['month'])}"
        if entry.get('skala') == 'Dasarian' and entry.get('dasarian'):
            when += f" Dasarian {dasarian_romawi(entry['dasarian'])}"
        name = f"{head} {when} {entry['year']}"
    # A name already taken gets the version first, then a number.
    if name in taken and entry['code'] in WITH_VERSION and entry.get('year_ver'):
        day = entry.get('version_day')
        if day:
            version_text = f"versi {day} {number_to_bulan(entry['month_ver'])} {entry['year_ver']}"
        else:
            version_text = (f"versi {number_to_bulan(entry['month_ver'])} Dasarian "
                            f"{dasarian_romawi(entry['dasarian_ver'])} {entry['year_ver']}")
        name += f" ({version_text})"
    base, number = name, 2
    while name in taken:
        name, number = f"{base} ({number})", number + 1
    name = re.sub(r'[\\/:*?"<>|]', '', ' '.join(name.split()))

    import matplotlib.pyplot as plt

    os.makedirs(out_dir, exist_ok=True)
    raw_dir = tempfile.mkdtemp(prefix='.raw-', dir=out_dir)  # execute() writes CSV/Word here
    saved_cfg = (cfg.output_is_final, cfg.output_dir, cfg.ask_upload)
    figures_before = set(plt.get_fignums())
    start = time.time()
    data = None
    outputs = []
    try:
        try:
            code = entry['code']
            peta, tipe = MAPS_ALL[code]
            cfg.ask_upload = False
            cfg.output_dir = raw_dir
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
            data = execute(peta, tipe, entry['skala'], int(entry['month']))
        finally:
            # Keep whatever was made, even when the run failed, then free memory.
            try:
                if not isinstance(data, dict):
                    saved = []
                else:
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
                        path = os.path.join(out_dir, f'Peta {name}{suffix}.png')
                        base, ext = os.path.splitext(path)
                        number = 2
                        while os.path.exists(path):
                            path = f'{base} ({number}){ext}'
                            number += 1
                        image.save(path, format='PNG')
                        saved.append(('png', key, path))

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
                    path = os.path.join(out_dir, target)
                    base, ext = os.path.splitext(path)
                    number = 2
                    while os.path.exists(path):
                        path = f'{base} {number}{ext}'
                        number += 1
                    shutil.move(os.path.join(raw_dir, filename), path)
                    moved.append((kind, key, path))
                outputs = saved + moved
            finally:
                new_figures = set(plt.get_fignums()) - figures_before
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
                if os.path.isdir(raw_dir) and not os.listdir(raw_dir):
                    os.rmdir(raw_dir)
    finally:
        # Scoped to this call: a later direct execute() in the same kernel asks
        # for uploads, writes to its usual folder and reports its CSV path again.
        cfg.output_is_final, cfg.output_dir, cfg.ask_upload = saved_cfg
    seconds = time.time() - start

    files = [path for _, _, path in outputs]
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
    if missing:
        raise MissingOutputs(name, files, missing, seconds)
    return name, files, seconds


# =============================================================================
# THE NOTEBOOK'S ONE CALL
# =============================================================================

# (jenis_peta, tipe_peta) -> map code; the other jenis have one map each.
_CODE_BY_TIPE = {('Prakiraan', 'Curah Hujan'): 'PCH', ('Prakiraan', 'Sifat Hujan'): 'PSH',
                 ('Prakiraan', 'SPI'): 'PSPI', ('Analisis', 'Curah Hujan'): 'ACH',
                 ('Analisis', 'Sifat Hujan'): 'ASH', ('Analisis', 'SPI'): 'SPI'}
_CODE_BY_JENIS = {'Probabilistik': 'PROB', 'Verifikasi': 'VER', 'Bias': 'BIAS',
                  'HTH': 'HTH', 'Normal': 'NOR'}


def create_map(jenis_peta, tipe_peta='Curah Hujan', skala_peta='Bulanan',
               provinsi='', kabupaten='', nama_stasiun=None,
               year=None, month=None, dasarian=None,
               year_ver=None, month_ver=None, dasarian_ver=None,
               hgt=True, png_only=False, create_word=False, export_csv=False,
               verif_mode='kuantitatif',
               file_prakiraan=None, file_analisis=None, file_hth=None, out_dir='hasil_peta'):
    """Make one map from plain settings; return the paths of the files made.

    The settings are the old cfg fields, typed in full (the file names are not
    read). Files not given are asked for with an upload prompt. In a notebook
    the cell's earlier output (pip install) is cleared first, the map is shown
    under the cell and every file made is downloaded.
    """
    from .static import resolve_region
    from .upload import upload_files
    from .config import download_in_notebook, in_notebook_kernel, show_in_notebook

    if in_notebook_kernel():
        from IPython.display import clear_output
        clear_output()  # drop the pip install lines above, as the old notebook did

    if jenis_peta in _CODE_BY_JENIS:
        code = _CODE_BY_JENIS[jenis_peta]
    elif (jenis_peta, tipe_peta) in _CODE_BY_TIPE:
        code = _CODE_BY_TIPE[(jenis_peta, tipe_peta)]
    elif jenis_peta in ('Prakiraan', 'Analisis'):
        raise ValueError(f"tipe_peta {tipe_peta!r} tidak dikenal; pilih 'Curah Hujan', 'Sifat Hujan' atau 'SPI'")
    else:
        raise ValueError(f"jenis_peta {jenis_peta!r} tidak dikenal; pilih "
                         "Prakiraan, Analisis, Verifikasi, Probabilistik, Normal, Bias atau HTH")
    # SPI and Normal are monthly only.
    skala = 'Bulanan' if code in ('SPI', 'PSPI', 'NOR') else skala_peta
    if skala not in ('Bulanan', 'Dasarian'):
        raise ValueError(f"skala_peta {skala_peta!r} tidak dikenal; pilih 'Bulanan' atau 'Dasarian'")

    needed = [('year', year, 1, 9999), ('month', month, 1, 12)]
    if skala == 'Dasarian':
        needed.append(('dasarian', dasarian, 1, 3))
    if code in WITH_VERSION:
        needed += [('year_ver', year_ver, 1, 9999), ('month_ver', month_ver, 1, 12),
                   ('dasarian_ver', dasarian_ver, 1, 3)]
    period = {}
    for field, value, low, high in needed:
        if value is None or str(value).strip() == '':
            raise ValueError(f"{field} belum diisi")
        if isinstance(value, float) and not value.is_integer():  # int(11.9) would be 11
            raise ValueError(f"{field} harus bilangan bulat, bukan {value!r}")
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{field} harus angka, bukan {value!r}") from None
        if not low <= number <= high:
            raise ValueError(f"{field} harus antara {low} dan {high}, bukan {number}")
        period[field] = number

    verif_mode = str(verif_mode).strip().lower()
    if verif_mode not in ('kuantitatif', 'kualitatif'):
        raise ValueError(f"verif_mode {verif_mode!r} tidak dikenal; pilih 'kuantitatif' atau 'kualitatif'")
    # As in the old cfg flow: PNG-only drops the depth layer and the Word report,
    # and Bias has no Word report.
    word = bool(create_word) and not png_only
    if word and code == 'BIAS':
        print('WARN create_map WORD_SKIPPED: no Word file for Bias maps | fix: none needed')
        word = False

    resolve_region(provinsi, kabupaten)  # stop on a bad region name before any upload

    roles = {'PCH': ['prakiraan'], 'PSH': ['prakiraan'], 'PSPI': ['prakiraan'],
             'PROB': ['prakiraan'], 'ACH': ['analisis'], 'ASH': ['analisis'],
             'SPI': ['analisis'], 'VER': ['prakiraan', 'analisis'],
             'BIAS': ['prakiraan', 'analisis'], 'HTH': ['hth'], 'NOR': []}[code]
    paths = {'prakiraan': file_prakiraan, 'analisis': file_analisis, 'hth': file_hth}
    missing = [role for role in roles if not paths[role]]
    if missing:
        # upload_files() asks for every file the cfg.jenis_peta needs; with one of
        # Verifikasi/Bias's two files given, ask as the jenis that needs only the other.
        ask_as = jenis_peta if missing == roles else {
            'prakiraan': 'Prakiraan', 'analisis': 'Analisis', 'hth': 'HTH'}[missing[0]]
        saved = (cfg.jenis_peta, cfg.ask_upload)
        try:
            cfg.jenis_peta, cfg.ask_upload = ask_as, True
            upload_files()
            for role in missing:
                paths[role] = getattr(cfg, f'file_{role}')
        finally:
            cfg.jenis_peta, cfg.ask_upload = saved
    for role in roles:
        if not paths[role]:
            raise FileNotFoundError(f"file {role} belum di-upload")
    paths = {role: os.path.abspath(paths[role]) for role in roles}
    for path in paths.values():
        if not os.path.isfile(path):
            raise FileNotFoundError(path)

    entry = dict(code=code, skala=skala, year=period['year'], month=period['month'],
                 dasarian=period.get('dasarian'), year_ver=period.get('year_ver'),
                 month_ver=period.get('month_ver'), dasarian_ver=period.get('dasarian_ver'),
                 version_day=None, kolom=None, kolom_pembanding=None,
                 opsi={'png': bool(png_only), 'laut': bool(hgt), 'word': word,
                       'csv': bool(export_csv), 'verif_mode': verif_mode})
    if nama_stasiun:
        entry['opsi']['stasiun'] = nama_stasiun
    if code in ('VER', 'BIAS'):
        entry.update(role=None, file='prakiraan', file_pembanding='analisis')
    elif code == 'NOR':
        entry.update(role=None, file=None, file_pembanding=None)
    else:
        entry.update(role=roles[0], file=roles[0], file_pembanding=None)

    try:
        _, files, _ = run_entry(entry, paths, provinsi, kabupaten, out_dir)
    except MissingOutputs as exc:
        files = exc.files
        for kind, label, reason in exc.missing:
            print(f"WARN create_map TOOL_FAILED: {reason} | fix: check the message above")
    files = [os.path.abspath(path) for path in files]
    print()
    for path in files:
        # Templated maps and Bias are shown by execute(); other PNG-only ones are not.
        if png_only and code != 'BIAS' and path.lower().endswith('.png') and in_notebook_kernel():
            from .utils import load_image_to_memory
            show_in_notebook(load_image_to_memory(path))
        if not download_in_notebook(path):
            print(f"Saved: {path}")
    return files
