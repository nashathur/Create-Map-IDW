# static.py
"""
Static file management: downloads, fonts, basemap, elevation data.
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

from .config import cfg, CACHE_DIR, STATIC_FILES, data_base
from .status import update as status_update


# =============================================================================
# DOWNLOAD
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


def _get_template_filename(peta, tipe, skala):
    """Return the template filename needed for this map type."""
    templates = {
        'Verifikasi': 'template_verifikasi.png',
        'Probabilistik': 'template_probabilistik.png',
        'Normal': 'template_ch_bulanan.png',
        'HTH': 'template_hth.png',
    }
    if peta in templates:
        return templates[peta]
    if peta in ('Prakiraan', 'Analisis'):
        if tipe == 'SPI':
            return 'template_spi.png'
        default = {
            'Bulanan': {'Curah Hujan': 'template_ch_bulanan.png', 'Sifat Hujan': 'template_sh.png'},
            'Dasarian': {'Curah Hujan': 'template_ch_das.png', 'Sifat Hujan': 'template_sh.png'},
        }
        return default.get(skala, {}).get(tipe)
    return None


def download_static_files():
    """Download ALL static files (used by stress test path)."""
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
    """Download only the static files needed for this execution."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    status_update("Checking required static files")

    required = []

    if not cfg.png_only:
        template = _get_template_filename(peta, tipe, skala)
        if template:
            required.append(template)

    if peta == 'Normal':
        required.append('DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx')
    if cfg.create_word:
        required.append('template_doc.docx')

    for filename in required:
        if filename in PACKAGED_ASSETS:
            continue
        filepath = os.path.join(CACHE_DIR, filename)
        if not os.path.exists(filepath):
            url = STATIC_FILES.get(filename)
            if url:
                status_update(f"Downloading {filename}")
                urllib.request.urlretrieve(url, filepath)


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
# BASEMAP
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


class DownloadError(OSError):
    pass


class RegionError(ValueError):
    def __init__(self, code, what, fix):
        self.code, self.what, self.fix = code, what, fix
        super().__init__(f"{code}: {what} | fix: {fix}")


class RegionSelection(NamedTuple):
    keys: tuple
    parts: tuple
    src_orders: tuple


def _index():
    global _index_cache
    if _index_cache is None:
        _index_cache = json.loads((files('Main') / 'assets' / 'idkab_v2_index.json').read_text(encoding='utf-8'))
    return _index_cache


def _aliases():
    global _aliases_cache
    if _aliases_cache is None:
        _aliases_cache = json.loads((files('Main') / 'assets' / 'region_aliases.json').read_text(encoding='utf-8'))
    return _aliases_cache


def _forget_verified(path=None):
    if path is None:
        _verified_paths.clear()
    else:
        _verified_paths.discard(os.fspath(path))


def _fetch_data_file(name, size_bytes, sha256):
    os.makedirs(CACHE_DIR, exist_ok=True)
    target = os.path.join(CACHE_DIR, name)
    if os.path.isfile(target) and target in _verified_paths:
        return target
    if os.path.isfile(target):
        digest = hashlib.sha256()
        size = 0
        with open(target, 'rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                size += len(chunk)
                digest.update(chunk)
        if size == size_bytes and digest.hexdigest() == sha256:
            _verified_paths.add(target)
            return target
        status_update(f"{name} is missing or corrupted, re-downloading")
    base = data_base()
    url = base.rstrip('/') + '/' + name if base.startswith(('http://', 'https://', 'file://')) else os.path.join(base, name)
    last_reason = 'unknown error'
    for attempt in range(4):
        fd, part = tempfile.mkstemp(dir=CACHE_DIR, prefix=name + '.', suffix='.part')
        output = os.fdopen(fd, 'wb')  # owns fd from here; closed by the with below
        size = 0
        digest = hashlib.sha256()
        try:
            status_update(f"Downloading {name} ({size_bytes/1e6:.1f} MB)")
            with output:
                if base.startswith(('http://', 'https://', 'file://')):
                    source_context = urllib.request.urlopen(url)
                else:
                    source_context = open(url, 'rb')
                with source_context as source:
                    while True:
                        chunk = source.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)
            if size != size_bytes or digest.hexdigest() != sha256:
                raise OSError(f"checksum mismatch (got {size} bytes, sha256 {digest.hexdigest()})")
            os.replace(part, target)
            _verified_paths.add(target)
            download_stats['files'] += 1
            download_stats['bytes'] += size
            return target
        except Exception as exc:
            last_reason = str(exc)
            output.close()
            try:
                os.remove(part)
            except FileNotFoundError:
                pass
            if attempt < 3:
                time.sleep(2 ** attempt)
    raise DownloadError(f"{name}: download failed after 4 attempts ({last_reason}) from {url}")

# Depth layer (plan Phase C1): name, size and sha256 of the data-v2 file.
# The grey neighbour file is pre-simplified at build time (tools/build_idkab.py,
# coverage_simplify 0.001 deg), so there is no runtime simplify tolerance.
HGT_FILE = ('hgt_v2.tif', 4499568, '90509011cd7807479c67ff8b1391552100e4db6c1488db0e4ab73a889a26fc7b')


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


def load_idkab(keys):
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


def flexible_match(query, choices, threshold=80, level='kabupaten'):
    if query in choices:
        return query

    prefixes = ["Kota", "Kabupaten"]
    for prefix in prefixes:
        if not query.startswith(prefix):
            prefixed_query = f"{prefix} {query}"
            if prefixed_query in choices:
                return prefixed_query

    matches = process.extractBests(query, choices, score_cutoff=threshold, limit=None)
    if matches:
        top = max(score for _, score in matches)
        tied = sorted(name for name, score in matches if score == top)
        if len(tied) > 1:
            raise RegionError('BAD_ARG', f'"{query}" matches several {level} equally ({", ".join(tied)})', f'use --{level} with the full name')
        return tied[0]

    for prefix in prefixes:
        if not query.startswith(prefix):
            prefixed_query = f"{prefix} {query}"
            matches = process.extractBests(prefixed_query, choices, score_cutoff=threshold, limit=None)
            if matches:
                top = max(score for _, score in matches)
                tied = sorted(name for name, score in matches if score == top)
                if len(tied) > 1:
                    raise RegionError('BAD_ARG', f'"{query}" matches several {level} equally ({", ".join(tied)})', f'use --{level} with the full name')
                return tied[0]
    return None


def clean_name(value):
    cleaned = re.sub(r'[^\w\s]|_', ' ', str(value).lower(), flags=re.UNICODE)
    words = ' '.join(cleaned.split()).strip().split()
    if len(words) > 1 and words[0] in ('kab', 'kabupaten'):
        words = words[1:]
    return ' '.join(words)


def _split_field(value):
    if value is None:
        return []
    if isinstance(value, str):
        values = value.split(',')
    elif isinstance(value, (list, tuple)):
        values = value
    else:
        raise RegionError('BAD_ARG', 'provinsi and kabupaten must be a comma-separated string or a list', 'pass e.g. "Papua Barat, Papua Barat Daya"')
    return [str(item).strip() for item in values if str(item).strip()]


def _resolve_item(item, level):
    column = 'PROVINSI' if level == 'provinsi' else 'KABUPATEN'
    rows = _index()['rows']
    values = sorted({row[column] for row in rows})
    cleaned = {clean_name(name): name for name in values}
    if level == 'kabupaten':
        slivers = {clean_name(name): name for name in _aliases()['province_slivers']}
        if clean_name(item) in slivers:
            sliver = slivers[clean_name(item)]
            raise RegionError('BAD_ARG', f'"{item}" is a province', f'use --provinsi "{sliver}"')
    query = clean_name(item)
    if query in cleaned:
        return cleaned[query]
    for alias, target in _aliases()[level].items():
        if query == clean_name(alias):
            return target
    choices = [name for name in values if level != 'kabupaten' or clean_name(name) not in {clean_name(s) for s in _aliases()['province_slivers']}]
    scored = process.extract(item, choices, limit=None)
    ranked = sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:3]
    names = [name for name, _ in ranked]
    if len(names) == 1:
        suggestion = f'did you mean {names[0]}?'
    elif len(names) == 2:
        suggestion = f'did you mean {names[0]} or {names[1]}?'
    else:
        suggestion = f'did you mean {", ".join(names[:-1])} or {names[-1]}?'
    word = 'kabupaten' if level == 'kabupaten' else 'provinsi'
    raise RegionError('NOT_FOUND', f'no {word} "{item}"', suggestion + ' (full list: create_map --list-regions)')


def _rows_selection(rows, parts):
    src_orders = tuple(sorted({row['src_order'] for row in rows}))
    keys_with_order = {}
    for row in rows:
        keys_with_order[row['key']] = min(keys_with_order.get(row['key'], row['src_order']), row['src_order'])
    keys = tuple(key for key, _ in sorted(keys_with_order.items(), key=lambda pair: pair[1]))
    return RegionSelection(keys, tuple(parts), src_orders)


def resolve_region(provinsi, kabupaten):
    provinces, districts = _split_field(provinsi), _split_field(kabupaten)
    if not provinces and not districts:
        raise RegionError('BAD_ARG', 'no region given', 'add --provinsi "Papua Barat, Papua Barat Daya" or --kabupaten "Raja Ampat" (comma-separated; create_map --list-regions shows the names)')
    parts, rows = [], {}
    for level, items in (('provinsi', provinces), ('kabupaten', districts)):
        for item in items:
            name = _resolve_item(item, level)
            part = ('PROVINSI' if level == 'provinsi' else 'KABUPATEN', name)
            if part not in parts:
                parts.append(part)
            matches = [r for r in _index()['rows'] if r[part[0]] == name]
            if level == 'kabupaten':
                provinces_for_name = sorted({r['PROVINSI'] for r in matches})
                if len(provinces_for_name) > 1:
                    raise RegionError('BAD_ARG', f'"{item}" is a kabupaten in several provinces ({", ".join(provinces_for_name)})', 'a province qualifier is not supported yet; report this dataset issue')
            rows.update({r['src_order']: r for r in matches})
    return _rows_selection(list(rows.values()), parts)


def resolve_legacy(wilayah):
    if isinstance(wilayah, str):
        wilayah_list = [w.strip() for w in wilayah.split(',')]
    elif isinstance(wilayah, list):
        wilayah_list = [w.strip() for w in wilayah]
    else:
        raise ValueError("wilayah must be a string (comma-separated) or a list")
    rows, found, types = _index()['rows'], [], []
    for column in ('PROVINSI', 'KABUPATEN'):
        choices = set(row[column] for row in rows)
        for query in wilayah_list:
            match = flexible_match(query, choices, level='provinsi' if column == 'PROVINSI' else 'kabupaten')
            if match:
                found.append(match)
                types.append(column)
        if found:
            selected = [row for row in rows if row[column] in found]
            return _rows_selection(selected, [(col, name) for col, name in zip(types, found)])
    raise RegionError('NOT_FOUND', f"None of the specified wilayah {wilayah_list} found in PROVINSI or KABUPATEN", 'set cfg.provinsi / cfg.kabupaten with names from Main.static.list_regions()')


_legacy_warning_emitted = False


def region_request():
    global _legacy_warning_emitted
    p, k = _split_field(cfg.provinsi), _split_field(cfg.kabupaten)
    if cfg.wilayah and (p or k):
        raise RegionError('BAD_ARG', 'cfg.wilayah cannot be combined with cfg.provinsi or cfg.kabupaten', 'set cfg.wilayah = None and use cfg.provinsi / cfg.kabupaten')
    if cfg.wilayah:
        if not isinstance(cfg.wilayah, (str, list)):
            raise ValueError("wilayah must be a string (comma-separated) or a list")
        if not _legacy_warning_emitted:
            warnings.warn("cfg.wilayah is deprecated and will be removed in the next release; set cfg.provinsi and/or cfg.kabupaten instead (exact names: Main.static.list_regions())", FutureWarning, stacklevel=2)
            _legacy_warning_emitted = True
        return ('wilayah', cfg.wilayah if isinstance(cfg.wilayah, str) else tuple(cfg.wilayah))
    if not p and not k:
        raise RegionError('BAD_ARG', 'no region given', 'add --provinsi "Papua Barat, Papua Barat Daya" or --kabupaten "Raja Ampat" (comma-separated; create_map --list-regions shows the names)')
    return ('fields', tuple(p), tuple(k))


def _selection(region):
    if isinstance(region, tuple) and region and region[0] == 'wilayah':
        return resolve_legacy(region[1] if isinstance(region[1], str) else list(region[1]))
    if isinstance(region, tuple) and region and region[0] == 'fields':
        return resolve_region(list(region[1]), list(region[2]))
    return resolve_legacy(region)


def list_regions():
    output = {}
    slivers = {clean_name(n) for n in _aliases()['province_slivers']}
    for province in sorted({r['PROVINSI'] for r in _index()['rows']}):
        districts = sorted({r['KABUPATEN'] for r in _index()['rows'] if r['PROVINSI'] == province and clean_name(r['KABUPATEN']) not in slivers})
        output[province] = districts
    return output


def _format_title(parts):
    """Today's title code (static.py at 0229bc7): one level -> prefix once, mixed -> per part."""
    names = [name for _, name in parts]
    if len({level for level, _ in parts}) == 1:
        prefix = 'Provinsi' if parts[0][0] == 'PROVINSI' else 'Kabupaten'
        if len(names) == 1:
            return f"{prefix} {names[0]}"
        if len(names) == 2:
            return f"{prefix} {names[0]} DAN {names[1]}"
        return f"{prefix} " + ', '.join(names[:-1]) + f", DAN {names[-1]}"
    titles = [("Provinsi" if level == 'PROVINSI' else "Kabupaten") + f" {name}" for level, name in parts]
    if len(titles) == 2:
        return f"{titles[0]} DAN {titles[1]}"
    return ', '.join(titles[:-1]) + f", DAN {titles[-1]}"


def _read_grey():
    global _grey_cache
    if _grey_cache is None:
        info = _index()['grey_file']
        _grey_cache = gpd.read_feather(_fetch_data_file(info['file'], info['size_bytes'], info['sha256']))
    return _grey_cache


def load_basemap(region, include_others=True, others_buffer_deg=2.0, simplify_others=True):
    sel = _selection(region)
    status_update(f"Loading basemap for {_format_title(sel.parts)}")
    main = load_idkab(sel.keys)
    main = main[main['src_order'].isin(sel.src_orders)].sort_values('src_order', kind='stable').copy()
    main = main.drop(columns=['src_order'])
    main = main[['KABUPATEN', 'PROVINSI', 'PULAU', 'geometry']]
    main.index.name = _index().get('source_index_name')
    others_shp = None
    if include_others and not cfg.png_only:
        status_update("Processing neighboring regions")
        rows = _index()['rows']
        minx, miny, maxx, maxy = main.total_bounds
        nearby_orders = {row['src_order'] for row in rows if row['bbox'][0] <= maxx + others_buffer_deg and row['bbox'][2] >= minx - others_buffer_deg and row['bbox'][1] <= maxy + others_buffer_deg and row['bbox'][3] >= miny - others_buffer_deg}
        selected = set(sel.src_orders)
        neighbour_orders = sorted(nearby_orders - selected)
        if neighbour_orders:
            if simplify_others:
                grey = _read_grey()
                others_shp = grey[grey['src_order'].isin(neighbour_orders)].sort_values('src_order', kind='stable').drop(columns=['src_order']).copy()
            else:
                neighbour_rows = [row for row in rows if row['src_order'] in neighbour_orders]
                neighbour_keys = sorted({row['key'] for row in neighbour_rows}, key=lambda key: min(row['src_order'] for row in neighbour_rows if row['key'] == key))
                full = load_idkab(neighbour_keys)
                others_shp = full[full['src_order'].isin(neighbour_orders)].sort_values('src_order', kind='stable').drop(columns=['src_order']).copy()
            others_shp = others_shp[['KABUPATEN', 'PROVINSI', 'PULAU', 'geometry']]
            others_shp.index.name = _index().get('source_index_name')
    status_update(f"Basemap loaded: {', '.join(name for _, name in sel.parts)}")
    return {'shp_main': main, 'others_shp': others_shp, 'crs': main.crs, 'nama_wilayah': _format_title(sel.parts)}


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


def get_hgt_data():
    global _hgt_cache
    if _hgt_cache is None:
        status_update("Loading ocean depth data")
        filepath = _fetch_data_file(*HGT_FILE)
        try:
            with rasterio.open(filepath) as src:
                _hgt_cache = {
                    'data': src.read(1),
                    'extent': rasterio.plot.plotting_extent(src)
                }
        except Exception:
            status_update("hgt_v2.tif is missing or corrupted, re-downloading")
            filepath = redownload("hgt_v2.tif")
            with rasterio.open(filepath) as src:
                _hgt_cache = {
                    'data': src.read(1),
                    'extent': rasterio.plot.plotting_extent(src)
                }
        status_update("hgt cached to memory")
    return _hgt_cache

