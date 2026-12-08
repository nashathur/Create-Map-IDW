# static.py
"""
Static file management: downloads, fonts, basemap, elevation data.
"""

import os
import time
import urllib.request
from contextlib import contextmanager
from importlib.resources import as_file, files

import numpy as np
import geopandas as gpd
import rasterio
import rasterio.plot
from shapely.geometry import MultiPolygon, Polygon
from thefuzz import process

from .config import cfg, CACHE_DIR, STATIC_FILES
from .status import update as status_update


# =============================================================================
# DOWNLOAD
# =============================================================================

_FONT_FILES = ['ARIAL.TTF', 'ARIALBD.TTF', 'ArialMdm.ttf']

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
})


@contextmanager
def asset_file(name):
    """Yield a filesystem path to a packaged asset for the duration of the context."""
    if name not in PACKAGED_ASSETS:
        raise ValueError(f"Not a packaged asset: {name}")
    resource = files('Main') / 'assets' / name
    with as_file(resource) as path:
        yield path


def _ensure_fonts():
    """Ensure individual font files are downloaded. No-op if already present."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    for fname in _FONT_FILES:
        filepath = os.path.join(CACHE_DIR, fname)
        if not os.path.exists(filepath):
            redownload(fname)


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
    _ensure_fonts()


def download_required_files(peta, tipe, skala):
    """Download only the static files needed for this execution."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    status_update("Checking required static files")

    required = ['idkab.feather']

    if not cfg.png_only:
        template = _get_template_filename(peta, tipe, skala)
        if template:
            required.append(template)

    if cfg.hgt and not cfg.png_only:
        required.append('hgt1.tif')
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

    _ensure_fonts()


# =============================================================================
# FONT
# =============================================================================

def font_path(font_style):
    font_files = {
        'regular': 'ARIAL.TTF',
        'bold': 'ARIALBD.TTF',
        'medium': 'ArialMdm.ttf',
    }
    _ensure_fonts()
    return os.path.join(CACHE_DIR, font_files[font_style])


# =============================================================================
# BASEMAP
# =============================================================================

# In-memory caches of the package, all per Python session:
#
# cache                                   key                           cleared by
# static._basemap_cache                   (wilayah, include_others,     clear_basemap_cache()
#                                          others_buffer_deg, simplify)
#   basemap dict ['shp_main_union']       one per basemap (the union    with its basemap
#                                          clip_points_to_region uses)
#   basemap dict ['raster_clip_masks']    (height, width, transform)    with its basemap
#                                          of the grid clipped by
#                                          clip_raster_to_region
# static._idkab_cache                     none (idkab.feather)          never (process lifetime)
# static._hgt_cache (+ its 'range')       none (hgt1.tif)               never (process lifetime)
# map_creation._grid_cache                shp_main.total_bounds         clear_spatial_cache()
# utils._df_prakiraan/_analisis_cache     none (the uploaded file)      clear_data_cache(), at
#                                                                        the start of execute()
#                                                                        except for HTH maps
_basemap_cache = {}
_idkab_cache = None
_hgt_cache = None

# Douglas-Peucker tolerance, in degrees, for the grey neighbouring regions.
# 0.001 deg is about 110 m: 1-2 pixels of the final map for a kabupaten, under
# one for a province. The old 0.01 (about 1.1 km) flattened bays and islands
# into visible straight segments on kabupaten maps.
OTHERS_SIMPLIFY_TOL = 0.001


def redownload(filename, max_retries=4):
    """Delete and re-download a static file with exponential backoff."""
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


def load_idkab():
    global _idkab_cache
    if _idkab_cache is None:
        status_update("Loading idkab feather")
        filepath = os.path.join(CACHE_DIR, "idkab.feather")
        try:
            _idkab_cache = gpd.read_feather(filepath)
        except Exception:
            status_update("idkab.feather is missing or corrupted, re-downloading")
            redownload("idkab.feather")
            _idkab_cache = gpd.read_feather(filepath)
        status_update("feather loaded")
    return _idkab_cache


def flexible_match(query, choices, threshold=80):
    if query in choices:
        return query

    prefixes = ["Kota", "Kabupaten"]
    for prefix in prefixes:
        if not query.startswith(prefix):
            prefixed_query = f"{prefix} {query}"
            if prefixed_query in choices:
                return prefixed_query

    matches = process.extractBests(query, choices, score_cutoff=threshold, limit=1)
    if matches:
        return matches[0][0]

    for prefix in prefixes:
        if not query.startswith(prefix):
            prefixed_query = f"{prefix} {query}"
            matches = process.extractBests(prefixed_query, choices, score_cutoff=threshold, limit=1)
            if matches:
                return matches[0][0]
    return None


def load_basemap(wilayah, include_others=True, others_buffer_deg=2.0, simplify_others=True):
    status_update(f"Loading basemap for {wilayah}")
    idkab = load_idkab()

    if isinstance(wilayah, str):
        wilayah_list = [w.strip() for w in wilayah.split(',')]
    elif isinstance(wilayah, list):
        wilayah_list = [w.strip() for w in wilayah]
    else:
        raise ValueError("wilayah must be a string (comma-separated) or a list")

    found_wilayah = []
    kolom_types = []

    for kolom in ['PROVINSI', 'KABUPATEN']:
        unique_values = set(idkab[kolom].unique())
        for query in wilayah_list:
            match = flexible_match(query, unique_values)
            if match:
                found_wilayah.append(match)
                kolom_types.append(kolom)

        if not found_wilayah:
            continue

        status_update(f"Processing {kolom} geometry")
        shp_main = idkab[idkab[kolom].isin(found_wilayah)].copy()
        shp_crs = idkab.crs

        if include_others:
            status_update("Processing neighboring regions")
            minx, miny, maxx, maxy = shp_main.total_bounds
            bounds = idkab.geometry.bounds
            bbox_filter = (
                (bounds['minx'] <= maxx + others_buffer_deg) &
                (bounds['maxx'] >= minx - others_buffer_deg) &
                (bounds['miny'] <= maxy + others_buffer_deg) &
                (bounds['maxy'] >= miny - others_buffer_deg)
            )
            nearby = idkab[bbox_filter]
            others_shp = nearby[~nearby[kolom].isin(found_wilayah)].copy()

            if simplify_others and len(others_shp) > 0:
                status_update("Simplifying neighboring geometries")
                others_shp = others_shp.copy()
                others_shp['geometry'] = others_shp.geometry.simplify(OTHERS_SIMPLIFY_TOL, preserve_topology=True)
        else:
            others_shp = None

        status_update(f"Basemap loaded for {kolom}: {', '.join(found_wilayah)}")

        if len(set(kolom_types)) == 1:
            prefix = 'Provinsi' if kolom_types[0] == 'PROVINSI' else 'Kabupaten'
            if len(found_wilayah) == 1:
                formatted_title = f"{prefix} {found_wilayah[0]}"
            elif len(found_wilayah) == 2:
                formatted_title = f"{prefix} {found_wilayah[0]} DAN {found_wilayah[1]}"
            else:
                formatted_title = f"{prefix} " + ', '.join(found_wilayah[:-1]) + f", DAN {found_wilayah[-1]}"
        else:
            formatted_titles = []
            for wil, kol in zip(found_wilayah, kolom_types):
                prefix = 'Provinsi' if kol == 'PROVINSI' else 'Kabupaten'
                formatted_titles.append(f"{prefix} {wil}")

            if len(formatted_titles) == 2:
                formatted_title = f"{formatted_titles[0]} DAN {formatted_titles[1]}"
            else:
                formatted_title = ', '.join(formatted_titles[:-1]) + f", DAN {formatted_titles[-1]}"

        return {
            'shp_main': shp_main,
            'others_shp': others_shp,
            'crs': shp_crs,
            'nama_wilayah': formatted_title
        }

    raise ValueError(f"None of the specified wilayah {wilayah_list} found in PROVINSI or KABUPATEN")


def get_basemap(wilayah, include_others=True, others_buffer_deg=2.0, simplify_others=True):
    cache_key = (wilayah, include_others, others_buffer_deg, simplify_others)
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
        filepath = os.path.join(CACHE_DIR, 'hgt1.tif')
        try:
            with rasterio.open(filepath) as src:
                _hgt_cache = {
                    'data': src.read(1),
                    'extent': rasterio.plot.plotting_extent(src)
                }
        except Exception:
            status_update("hgt1.tif is missing or corrupted, re-downloading")
            redownload("hgt1.tif")
            with rasterio.open(filepath) as src:
                _hgt_cache = {
                    'data': src.read(1),
                    'extent': rasterio.plot.plotting_extent(src)
                }
        status_update("hgt cached to memory")
    return _hgt_cache

