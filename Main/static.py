# static.py
"""
Static data: packaged assets, fonts, the data-v2 downloads (district boundaries,
grey neighbour areas, ocean depth), region selection and the basemap.
"""

import os
import time
import urllib.request
import hashlib
import json
import re
import shutil
import tempfile
import warnings
from contextlib import contextmanager
from importlib.resources import as_file, files
from typing import NamedTuple

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import rasterio.plot
from shapely.geometry import MultiPolygon, Polygon
from thefuzz import process

from .config import cfg, CACHE_DIR, STATIC_FILES, NO_REGION, data_base
from .status import update as status_update


# =============================================================================
# PACKAGED ASSETS AND RELEASE DOWNLOADS
# =============================================================================

PACKAGED_ASSETS = frozenset({
    'template_ch_bulanan.png',
    'template_ch_das.png',
    'template_sh.png',
    'template_verifikasi.png',
    'template_probabilistik.png',
    'template_hth.png',
    'template_spi.png',
    'template_doc.docx',
    'DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx',
    'idkab_v2_index.json',
    'region_aliases.json',
})


@contextmanager
def asset_file(name):
    """Yield a filesystem path to a packaged asset for the duration of the context."""
    if name not in PACKAGED_ASSETS:
        raise ValueError(f"Not a packaged asset: {name}")
    resource = files('Main') / 'assets' / name
    with as_file(resource) as path:
        yield path


@contextmanager
def packaged_asset(name):
    """asset_file(name), with any failure inside the block reported as a broken install.

    Keep only the reading and parsing of the asset inside the block.
    """
    try:
        with asset_file(name) as path:
            yield path
    except Exception as exc:
        raise RuntimeError(
            f"Packaged asset {name} is missing or corrupted; reinstall the create-map-idw package"
        ) from exc


def download_static_files():
    """Download the release files that are not packaged (used by the stress test path)."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    status_update("Checking static files")
    for filename, url in STATIC_FILES.items():
        if filename in PACKAGED_ASSETS:
            continue
        filepath = os.path.join(CACHE_DIR, filename)
        if not os.path.exists(filepath):
            status_update(f"Downloading {filename}")
            urllib.request.urlretrieve(url, filepath)


def download_required_files(peta, tipe, skala):
    """Prepare the cache folder for one map.

    Nothing is downloaded up front any more: templates, the Word template and the
    normals ship with the package (PACKAGED_ASSETS), and the boundary and depth
    files are fetched on first use (_fetch_data_file). Kept for old callers.
    """
    os.makedirs(CACHE_DIR, exist_ok=True)
    status_update("Checking required static files")


def redownload(filename, max_retries=4):
    """Delete and re-download a static file with exponential backoff."""
    if filename == HGT_FILE[0]:
        path = os.path.join(CACHE_DIR, filename)
        if os.path.exists(path):
            os.remove(path)
        _forget_verified(path)
        return _fetch_data_file(*HGT_FILE)
    if filename in PACKAGED_ASSETS:
        raise FileNotFoundError(
            f"{filename} is included with the create-map-idw package; reinstall the package"
        )
    filepath = os.path.join(CACHE_DIR, filename)
    url = STATIC_FILES.get(filename)
    if url is None:
        raise FileNotFoundError(f"No download URL configured for {filename}")
    os.makedirs(CACHE_DIR, exist_ok=True)
    if os.path.exists(filepath):
        os.remove(filepath)
    for attempt in range(1, max_retries + 1):
        try:
            status_update(f"Downloading {filename} (attempt {attempt}/{max_retries})")
            urllib.request.urlretrieve(url, filepath)
            return
        except Exception:
            if os.path.exists(filepath):
                os.remove(filepath)
            if attempt == max_retries:
                raise
            delay = 2 ** attempt
            status_update(f"Download failed, retrying in {delay}s")
            time.sleep(delay)


# =============================================================================
# FONT
# =============================================================================

_PACKAGE_FONT_FAMILY = None


def font_path(font_style):
    font_files = {
        'regular': 'LiberationSans-Regular.ttf',
        'bold': 'LiberationSans-Bold.ttf',
        'medium': 'LiberationSans-Regular.ttf',
    }
    filename = font_files[font_style]
    resource = files('Main') / 'assets' / 'fonts' / filename
    try:
        resource_path = os.fspath(resource)
    except TypeError:
        resource_path = None
    if resource_path and os.path.isfile(resource_path):
        return resource_path

    cached_path = os.path.join(CACHE_DIR, 'fonts', filename)
    if not os.path.isfile(cached_path):
        os.makedirs(os.path.dirname(cached_path), exist_ok=True)
        partial = f'{cached_path}.{os.getpid()}.part'
        with resource.open('rb') as source, open(partial, 'wb') as destination:
            shutil.copyfileobj(source, destination)
        os.replace(partial, cached_path)  # never leave a half-written font behind
    return cached_path


def _register_package_font():
    """Register the packaged fonts with matplotlib once; return their family name."""
    global _PACKAGE_FONT_FAMILY
    if _PACKAGE_FONT_FAMILY:
        return _PACKAGE_FONT_FAMILY

    import matplotlib.font_manager as fm

    regular_path = font_path('regular')
    bold_path = font_path('bold')
    fm.fontManager.addfont(regular_path)
    fm.fontManager.addfont(bold_path)
    # A system copy of the same family (Windows, Colab) would win findfont's
    # score ties because addfont appends; put the packaged files first.
    ours = {os.path.normcase(os.path.abspath(p)) for p in (regular_path, bold_path)}
    fm.fontManager.ttflist.sort(
        key=lambda entry: os.path.normcase(os.path.abspath(entry.fname)) not in ours)
    cache_clear = getattr(getattr(fm.fontManager, '_findfont_cached', None), 'cache_clear', None)
    if cache_clear:
        cache_clear()
    _PACKAGE_FONT_FAMILY = fm.FontProperties(fname=regular_path).get_name()
    return _PACKAGE_FONT_FAMILY


@contextmanager
def package_font():
    """Draw matplotlib text with the packaged font inside this block only.

    The style keys are reset too, so a caller's italic or condensed default
    can't send findfont to a system face; the caller's settings come back on exit.
    """
    import matplotlib

    family = _register_package_font()
    with matplotlib.rc_context({'font.family': [family], 'font.style': 'normal',
                                'font.variant': 'normal', 'font.weight': 'normal',
                                'font.stretch': 'normal'}):
        yield


# =============================================================================
# CACHES
# =============================================================================

# In-memory caches of the package, all per Python session:
#
# cache                                   key                           cleared by
# static._basemap_cache                   (dataset version, region,     clear_basemap_cache()
#                                          grey drawn, buffer, simplify)
#   basemap dict ['shp_main_union']       one per basemap (the union    with its basemap
#                                          clip_points_to_region uses)
#   basemap dict ['raster_clip_masks']    (height, width, transform)    with its basemap
#                                          of the grid clipped by
#                                          clip_raster_to_region
# static._idkab_cache                     district key                  never (process lifetime)
# static._grey_cache                      grey file                     never (process lifetime)
# static._hgt_cache (+ its 'range')       hgt_v2.tif                     never (process lifetime)
# map_creation._grid_cache                shp_main.total_bounds         clear_spatial_cache()
# utils._df_prakiraan/_analisis_cache     none (the uploaded file)      clear_data_cache(), at
#                                                                        the start of execute()
#                                                                        except for HTH maps
_basemap_cache = {}
_idkab_cache = {}
_grey_cache = None
_hgt_cache = None
_index_cache = None
_aliases_cache = None
_verified_paths = set()
download_stats = {'files': 0, 'bytes': 0}


def _index():
    """The packaged boundary index: one entry per source row, per district file, the grey file."""
    global _index_cache
    if _index_cache is None:
        _index_cache = json.loads((files('Main') / 'assets' / 'idkab_v2_index.json').read_text(encoding='utf-8'))
    return _index_cache


def _aliases():
    """The packaged short-name table and the list of province-named slivers."""
    global _aliases_cache
    if _aliases_cache is None:
        _aliases_cache = json.loads((files('Main') / 'assets' / 'region_aliases.json').read_text(encoding='utf-8'))
    return _aliases_cache


# =============================================================================
# DATA-V2 FILES (district boundaries, grey neighbours, ocean depth)
# =============================================================================

# Depth layer (plan Phase C1): name, size and sha256 of the data-v2 file.
# The grey neighbour file is pre-simplified at build time (tools/build_idkab.py,
# coverage_simplify 0.001 deg), so there is no runtime simplify tolerance.
HGT_FILE = ('hgt_v2.tif', 4499568, '90509011cd7807479c67ff8b1391552100e4db6c1488db0e4ab73a889a26fc7b')

_DOWNLOAD_ATTEMPTS = 4
_CHUNK = 1024 * 1024


class DownloadError(OSError):
    pass


def _forget_verified(path=None):
    if path is None:
        _verified_paths.clear()
    else:
        _verified_paths.discard(os.fspath(path))


def _copy_hashed(source, output=None):
    """Read a stream to its end, copying it to output if given; return (size, sha256 hex)."""
    digest = hashlib.sha256()
    size = 0
    while True:
        chunk = source.read(_CHUNK)
        if not chunk:
            break
        if output is not None:
            output.write(chunk)
        digest.update(chunk)
        size += len(chunk)
    return size, digest.hexdigest()


def _fetch_data_file(name, size_bytes, sha256):
    """Path of a verified data-v2 file in the cache, downloaded first if missing or corrupt."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    target = os.path.join(CACHE_DIR, name)

    # Already in the cache: checked once per session.
    if os.path.isfile(target):
        if target in _verified_paths:
            return target
        with open(target, 'rb') as stream:
            if _copy_hashed(stream) == (size_bytes, sha256):
                _verified_paths.add(target)
                return target
        status_update(f"{name} is missing or corrupted, re-downloading")

    # Download through a temporary .part file, renamed into place once its checksum matches.
    base = data_base()
    remote = base.startswith(('http://', 'https://', 'file://'))
    url = base.rstrip('/') + '/' + name if remote else os.path.join(base, name)
    last_reason = 'unknown error'
    for attempt in range(_DOWNLOAD_ATTEMPTS):
        fd, part = tempfile.mkstemp(dir=CACHE_DIR, prefix=name + '.', suffix='.part')
        output = os.fdopen(fd, 'wb')  # owns fd from here; closed by the with below
        try:
            status_update(f"Downloading {name} ({size_bytes/1e6:.1f} MB)")
            with output:
                source = urllib.request.urlopen(url) if remote else open(url, 'rb')
                with source:
                    size, digest = _copy_hashed(source, output)
            if (size, digest) != (size_bytes, sha256):
                raise OSError(f"checksum mismatch (got {size} bytes, sha256 {digest})")
            os.replace(part, target)
        except Exception as exc:
            last_reason = str(exc)
            output.close()
            try:
                os.remove(part)
            except FileNotFoundError:
                pass
            if attempt < _DOWNLOAD_ATTEMPTS - 1:
                time.sleep(2 ** attempt)
            continue
        _verified_paths.add(target)
        download_stats['files'] += 1
        download_stats['bytes'] += size
        return target
    raise DownloadError(f"{name}: download failed after {_DOWNLOAD_ATTEMPTS} attempts "
                        f"({last_reason}) from {url}")


def load_idkab(keys):
    """Full-detail boundary rows of the given district keys, in source order."""
    frames = []
    index = _index()
    for key in keys:
        if key not in _idkab_cache:
            info = index['keys'][key]
            path = _fetch_data_file(info['file'], info['size_bytes'], info['sha256'])
            _idkab_cache[key] = gpd.read_feather(path)
        frames.append(_idkab_cache[key])
    if not frames:
        return gpd.GeoDataFrame(columns=['PROVINSI', 'KABUPATEN', 'PULAU', 'geometry'], geometry='geometry', crs=index['crs'])
    return gpd.GeoDataFrame(pd.concat(frames), crs=frames[0].crs).sort_values('src_order', kind='stable')


def _read_grey():
    """The pre-simplified boundaries of all districts, for the grey neighbour areas."""
    global _grey_cache
    if _grey_cache is None:
        info = _index()['grey_file']
        _grey_cache = gpd.read_feather(_fetch_data_file(info['file'], info['size_bytes'], info['sha256']))
    return _grey_cache


def _read_hgt(path):
    with rasterio.open(path) as src:
        return {'data': src.read(1), 'extent': rasterio.plot.plotting_extent(src)}


def get_hgt_data():
    global _hgt_cache
    if _hgt_cache is None:
        status_update("Loading ocean depth data")
        filepath = _fetch_data_file(*HGT_FILE)
        try:
            _hgt_cache = _read_hgt(filepath)
        except Exception:
            status_update(f"{HGT_FILE[0]} is missing or corrupted, re-downloading")
            _hgt_cache = _read_hgt(redownload(HGT_FILE[0]))
        status_update("hgt cached to memory")
    return _hgt_cache


# =============================================================================
# REGION SELECTION
# =============================================================================
#
# Two ways to name a region:
# - cfg.provinsi / cfg.kabupaten (resolve_region): each name matched exactly after
#   clean_name, then through the alias table; anything else stops the run.
# - cfg.wilayah, deprecated (resolve_legacy): the old flexible_match rules, kept
#   so old notebooks draw the same maps; a fuzzy-score tie stops the run.
# Both return a RegionSelection; region_request() picks one from cfg.


class RegionError(ValueError):
    def __init__(self, code, what, fix):
        self.code, self.what, self.fix = code, what, fix
        super().__init__(f"{code}: {what} | fix: {fix}")


class RegionSelection(NamedTuple):
    keys: tuple        # district file keys, in source order
    parts: tuple       # (column, name) pairs as requested; the title is built from them
    src_orders: tuple  # the selected source rows


def clean_name(value):
    """Lowercase, punctuation to spaces, spaces collapsed, a leading kab/kabupaten word dropped."""
    cleaned = re.sub(r'[^\w\s]|_', ' ', str(value).lower(), flags=re.UNICODE)
    words = cleaned.split()
    if len(words) > 1 and words[0] in ('kab', 'kabupaten'):
        words = words[1:]
    return ' '.join(words)


def split_names(value):
    """A comma-separated string or a list of names -> the non-empty names, stripped."""
    if value is None:
        return []
    if isinstance(value, str):
        values = value.split(',')
    elif isinstance(value, (list, tuple)):
        values = value
    else:
        raise RegionError('BAD_ARG', 'provinsi and kabupaten must be a comma-separated string or a list',
                          'pass e.g. "Papua Barat, Papua Barat Daya"')
    return [str(item).strip() for item in values if str(item).strip()]


def _sliver_names():
    """Cleaned name -> name of the KABUPATEN rows that carry their province's name (not districts)."""
    return {clean_name(name): name for name in _aliases()['province_slivers']}


def _resolve_item(item, level):
    """The dataset name one requested provinsi/kabupaten name stands for, or RegionError."""
    column = 'PROVINSI' if level == 'provinsi' else 'KABUPATEN'
    names = sorted({row[column] for row in _index()['rows']})
    query = clean_name(item)

    slivers = _sliver_names() if level == 'kabupaten' else {}
    if query in slivers:
        raise RegionError('BAD_ARG', f'"{item}" is a province', f'use --provinsi "{slivers[query]}"')

    cleaned = {clean_name(name): name for name in names}
    if query in cleaned:
        return cleaned[query]
    for alias, target in _aliases()[level].items():
        if clean_name(alias) == query:
            return target

    # Not found. Fuzzy scores only suggest names in the message; nothing is selected by them.
    choices = [name for name in names if clean_name(name) not in slivers]
    scored = process.extract(item, choices, limit=None)
    ranked = sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:3]
    closest = [name for name, _ in ranked]
    if len(closest) == 1:
        suggestion = f'did you mean {closest[0]}?'
    else:
        suggestion = f'did you mean {", ".join(closest[:-1])} or {closest[-1]}?'
    raise RegionError('NOT_FOUND', f'no {level} "{item}"', suggestion + ' (full list: create_map --list-regions)')


def _rows_selection(rows, parts):
    """RegionSelection of the given index rows; keys ordered by their first source row."""
    rows = sorted(rows, key=lambda row: row['src_order'])
    keys = []
    for row in rows:
        if row['key'] not in keys:
            keys.append(row['key'])
    src_orders = tuple(sorted({row['src_order'] for row in rows}))
    return RegionSelection(tuple(keys), tuple(parts), src_orders)


def resolve_region(provinsi, kabupaten):
    """The union of the requested provinces and districts (see "Region selection" in the plan)."""
    provinces = split_names(provinsi)
    districts = split_names(kabupaten)
    if not provinces and not districts:
        raise RegionError('BAD_ARG', *NO_REGION)

    parts = []
    rows = {}
    for level, items in (('provinsi', provinces), ('kabupaten', districts)):
        column = 'PROVINSI' if level == 'provinsi' else 'KABUPATEN'
        for item in items:
            name = _resolve_item(item, level)
            if (column, name) not in parts:
                parts.append((column, name))
            matches = [row for row in _index()['rows'] if row[column] == name]
            if level == 'kabupaten':
                provinces_of_name = sorted({row['PROVINSI'] for row in matches})
                if len(provinces_of_name) > 1:
                    raise RegionError('BAD_ARG', f'"{item}" is a kabupaten in several provinces '
                                      f'({", ".join(provinces_of_name)})',
                                      'a province qualifier is not supported yet; report this dataset issue')
            for row in matches:
                rows[row['src_order']] = row
    return _rows_selection(rows.values(), parts)


def _best_fuzzy_match(query, candidate, choices, threshold, level):
    """The best fuzzy match of candidate at or above threshold; None if none, BAD_ARG on a tie."""
    matches = process.extractBests(candidate, choices, score_cutoff=threshold, limit=None)
    if not matches:
        return None
    top = max(score for _, score in matches)
    tied = sorted(name for name, score in matches if score == top)
    if len(tied) > 1:
        raise RegionError('BAD_ARG', f'"{query}" matches several {level} equally ({", ".join(tied)})',
                          f'use --{level} with the full name')
    return tied[0]


def flexible_match(query, choices, threshold=80, level='kabupaten'):
    """Legacy cfg.wilayah matching; returns the matched name or None."""
    if query in choices:
        return query

    prefixes = ["Kota", "Kabupaten"]
    for prefix in prefixes:
        if not query.startswith(prefix):
            prefixed_query = f"{prefix} {query}"
            if prefixed_query in choices:
                return prefixed_query

    match = _best_fuzzy_match(query, query, choices, threshold, level)
    if match:
        return match

    for prefix in prefixes:
        if not query.startswith(prefix):
            match = _best_fuzzy_match(query, f"{prefix} {query}", choices, threshold, level)
            if match:
                return match
    return None


def resolve_legacy(wilayah):
    """cfg.wilayah: the province column is tried first, and the first column with any
    match decides the level for every name (a name only matching the other is dropped)."""
    if isinstance(wilayah, str):
        wilayah_list = [w.strip() for w in wilayah.split(',')]
    elif isinstance(wilayah, list):
        wilayah_list = [w.strip() for w in wilayah]
    else:
        raise ValueError("wilayah must be a string (comma-separated) or a list")

    rows = _index()['rows']
    for kolom in ['PROVINSI', 'KABUPATEN']:
        level = 'provinsi' if kolom == 'PROVINSI' else 'kabupaten'
        choices = {row[kolom] for row in rows}
        found = []
        for query in wilayah_list:
            match = flexible_match(query, choices, level=level)
            if match:
                found.append(match)
        if found:
            selected = [row for row in rows if row[kolom] in found]
            return _rows_selection(selected, [(kolom, name) for name in found])

    raise RegionError('NOT_FOUND', f"None of the specified wilayah {wilayah_list} found in PROVINSI or KABUPATEN",
                      'set cfg.provinsi / cfg.kabupaten with names from Main.static.list_regions()')


_legacy_warning_emitted = False


def region_request():
    """The region set on cfg, as a hashable value for get_basemap and its cache:
    ('fields', provinces, districts) or ('wilayah', legacy value)."""
    global _legacy_warning_emitted
    provinces = split_names(cfg.provinsi)
    districts = split_names(cfg.kabupaten)
    if cfg.wilayah and (provinces or districts):
        raise RegionError('BAD_ARG', 'cfg.wilayah cannot be combined with cfg.provinsi or cfg.kabupaten',
                          'set cfg.wilayah = None and use cfg.provinsi / cfg.kabupaten')

    if cfg.wilayah:
        if not isinstance(cfg.wilayah, (str, list)):
            raise ValueError("wilayah must be a string (comma-separated) or a list")
        if not _legacy_warning_emitted:
            warnings.warn("cfg.wilayah is deprecated and will be removed in the next release; set cfg.provinsi "
                          "and/or cfg.kabupaten instead (exact names: Main.static.list_regions())",
                          FutureWarning, stacklevel=2)
            _legacy_warning_emitted = True
        if isinstance(cfg.wilayah, str):
            return ('wilayah', cfg.wilayah)
        return ('wilayah', tuple(cfg.wilayah))

    if not provinces and not districts:
        raise RegionError('BAD_ARG', *NO_REGION)
    return ('fields', tuple(provinces), tuple(districts))


def _selection(region):
    """RegionSelection of a region_request() value; any other value is a bare legacy wilayah."""
    if isinstance(region, tuple) and region and region[0] == 'wilayah':
        wilayah = region[1]
        if not isinstance(wilayah, str):
            wilayah = list(wilayah)
        return resolve_legacy(wilayah)
    if isinstance(region, tuple) and region and region[0] == 'fields':
        return resolve_region(list(region[1]), list(region[2]))
    return resolve_legacy(region)


def list_regions():
    """{province: [district, ...]}, both sorted; province-named slivers left out."""
    rows = _index()['rows']
    slivers = _sliver_names()
    regions = {}
    for province in sorted({row['PROVINSI'] for row in rows}):
        districts = {row['KABUPATEN'] for row in rows if row['PROVINSI'] == province}
        regions[province] = sorted(name for name in districts if clean_name(name) not in slivers)
    return regions


def _format_title(parts):
    """The region part of the map title: 'Provinsi A', 'Provinsi A DAN B',
    'Kabupaten A, B, DAN C'; a mix of levels names each one's level."""
    levels = {column for column, _ in parts}
    if len(levels) == 1:
        prefix = 'Provinsi ' if parts[0][0] == 'PROVINSI' else 'Kabupaten '
        names = [name for _, name in parts]
    else:
        prefix = ''
        names = [('Provinsi ' if column == 'PROVINSI' else 'Kabupaten ') + name for column, name in parts]

    if len(names) == 1:
        return prefix + names[0]
    if len(names) == 2:
        return f"{prefix}{names[0]} DAN {names[1]}"
    return prefix + ', '.join(names[:-1]) + f", DAN {names[-1]}"


# =============================================================================
# BASEMAP
# =============================================================================

def _rows_in_order(boundaries, src_orders):
    """The rows with these src_orders, in source order, shaped as the source table was."""
    rows = boundaries[boundaries['src_order'].isin(src_orders)].sort_values('src_order', kind='stable')
    rows = rows[['KABUPATEN', 'PROVINSI', 'PULAU', 'geometry']].copy()
    rows.index.name = _index().get('source_index_name')
    return rows


def load_basemap(region, include_others=True, others_buffer_deg=2.0, simplify_others=True):
    sel = _selection(region)
    nama_wilayah = _format_title(sel.parts)
    status_update(f"Loading basemap for {nama_wilayah}")
    shp_main = _rows_in_order(load_idkab(sel.keys), sel.src_orders)

    # Grey neighbours: every district whose full-detail box reaches within the
    # buffer of the requested ones, chosen on the index's boxes.
    others_shp = None
    if include_others and not cfg.png_only:
        status_update("Processing neighboring regions")
        rows = _index()['rows']
        minx, miny, maxx, maxy = shp_main.total_bounds
        buffer = others_buffer_deg
        neighbours = []
        for row in rows:
            row_minx, row_miny, row_maxx, row_maxy = row['bbox']
            nearby = (row_minx <= maxx + buffer and row_maxx >= minx - buffer and
                      row_miny <= maxy + buffer and row_maxy >= miny - buffer)
            if nearby and row['src_order'] not in sel.src_orders:
                neighbours.append(row)
        neighbours.sort(key=lambda row: row['src_order'])
        neighbour_orders = [row['src_order'] for row in neighbours]

        if neighbours and simplify_others:
            # The grey file is simplified in advance (tools/build_idkab.py).
            others_shp = _rows_in_order(_read_grey(), neighbour_orders)
        elif neighbours:
            neighbour_keys = []
            for row in neighbours:
                if row['key'] not in neighbour_keys:
                    neighbour_keys.append(row['key'])
            others_shp = _rows_in_order(load_idkab(neighbour_keys), neighbour_orders)

    status_update(f"Basemap loaded: {', '.join(name for _, name in sel.parts)}")
    return {
        'shp_main': shp_main,
        'others_shp': others_shp,
        'crs': shp_main.crs,
        'nama_wilayah': nama_wilayah,
    }


def get_basemap(wilayah, include_others=True, others_buffer_deg=2.0, simplify_others=True):
    normalized = tuple(wilayah) if isinstance(wilayah, list) else wilayah
    cache_key = (_index()['dataset_version'], normalized, include_others and not cfg.png_only, others_buffer_deg, simplify_others)
    if cache_key not in _basemap_cache:
        _basemap_cache[cache_key] = load_basemap(wilayah, include_others, others_buffer_deg, simplify_others)
    else:
        status_update("Using cached basemap")
    return _basemap_cache[cache_key]


def clip_points_to_region(gdf, basemaps):
    """gpd.clip(gdf, basemaps['shp_main']) with the shp_main union computed once.

    gpd.clip dissolves the whole mask with union_all() on every call; this keeps
    that union in the cached basemap dict and hands it to gpd.clip, which then
    runs the same spatial-index query, so rows, order and values are identical.
    """
    shp_main = basemaps['shp_main']
    if not (gdf.crs == shp_main.crs):  # keep gpd.clip's CRS-mismatch warning
        return gpd.clip(gdf, shp_main)
    union = basemaps.get('shp_main_union')
    if union is None:
        union = _union(shp_main.geometry)
        basemaps['shp_main_union'] = union
    if isinstance(union, (Polygon, MultiPolygon)):
        return gpd.clip(gdf, union)
    return gpd.clip(gdf, shp_main)  # e.g. a GeometryCollection union


def _union(geoseries):
    """The dissolve gpd.clip itself uses: union_all() (geopandas >= 1.0), else unary_union."""
    if hasattr(geoseries, 'union_all'):
        return geoseries.union_all()
    return geoseries.unary_union


def clear_basemap_cache():
    global _basemap_cache
    _basemap_cache = {}
    status_update("Basemap cache cleared")
