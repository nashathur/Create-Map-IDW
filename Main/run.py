"""Run one resolved map entry and collect its output files."""

import os
import re
import shutil
import tempfile
import time

from . import execute
from .config import cfg
from .filenames import MAPS
from .utils import dasarian_romawi, number_to_bulan


MAPS_ALL = dict(MAPS, NOR=('Normal', 'Curah Hujan'))
PROB_KEYS = ('b50', 'b100', 'b150', 'a50', 'a100', 'a150')
WITH_VERSION = ('PCH', 'PSH', 'PROB', 'VER', 'BIAS', 'HTH')
_DEFAULT_STASIUN = cfg.nama_stasiun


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
