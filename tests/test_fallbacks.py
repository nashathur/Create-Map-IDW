"""Old-library fallbacks give the same result as the fast paths (pyproject allows old versions)."""

import io

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
from PIL import Image
from shapely.geometry import Polygon, box

import Main.map_creation as M
from Main.config import cfg


def _synthetic_basemaps():
    shp = gpd.GeoDataFrame(
        {'PROVINSI': ['P', 'P'], 'KABUPATEN': ['A', 'B']}, crs='EPSG:4326',
        geometry=[Polygon([(130.1, -1.9), (130.9, -1.7), (130.5, -1.1)]), box(130.95, -1.6, 131.4, -1.2)])
    return {'shp_main': shp, 'crs': shp.crs, 'others_shp': None, 'nama_wilayah': 'Uji'}


def _render(monkeypatch, as_image):
    basemaps = _synthetic_basemaps()
    monkeypatch.setattr(M, 'get_basemap', lambda wilayah: basemaps)
    monkeypatch.setattr(M, '_RASTER_AS_IMAGE', as_image)
    monkeypatch.setattr(M, '_IMAGE_MIN_CELLS', 1)  # the synthetic grid is small
    for k, v in dict(peta='Prakiraan', tipe='Curah Hujan', skala='Bulanan', png_only=True, hgt=False).items():
        monkeypatch.setattr(cfg, k, v, raising=False)
    M.clear_spatial_cache()
    lat, lon = np.meshgrid(np.arange(-2.0, -0.99, 0.25), np.arange(130.0, 131.51, 0.25), indexing='ij')
    rng = np.random.default_rng(11)
    df = pd.DataFrame({'LON': lon.ravel(), 'LAT': lat.ravel(), 'VAL': rng.uniform(0, 700, lat.size)})
    levels = [0, 100, 300, 500, 1000]
    pd_ = M.draw_map(df, 'VAL', 'PCH', ['#a00', '#0a0', '#00a', '#000'], levels,
                       (2026, 1, 1, 2025, 12, 1, 'Uji'), dpi=50)
    plt.close('all')
    return np.asarray(pd_['image']), pd_['province_data'], pd_['kabupaten_data']


def test_raster_mesh_fallback_draws_same_pixels(monkeypatch):
    img_a, prov_a, kab_a = _render(monkeypatch, True)
    img_m, prov_m, kab_m = _render(monkeypatch, False)
    assert img_a.shape == img_m.shape
    assert np.array_equal(img_a, img_m)
    assert prov_a == prov_m and kab_a == kab_m


def _points():
    rng = np.random.default_rng(5)
    xy = rng.uniform(-0.5, 2.5, size=(300, 2))
    return gpd.GeoDataFrame({'v': np.arange(300)}, geometry=gpd.points_from_xy(xy[:, 0], xy[:, 1]),
                            crs='EPSG:4326')


def test_points_clip_non_polygon_union_falls_back(monkeypatch):
    from shapely.geometry import GeometryCollection
    import Main.static as S
    shp = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1), box(1.5, 0, 2, 1)], crs='EPSG:4326')
    pts = _points()
    fast = S.clip_points_to_region(pts, {'shp_main': shp})
    basemaps = {'shp_main': shp}
    # A union that is not a (Multi)Polygon, e.g. one with a stray line: the clip uses shp_main itself.
    if hasattr(gpd.GeoSeries, 'union_all'):
        monkeypatch.setattr(gpd.GeoSeries, 'union_all', lambda gs: GeometryCollection(list(gs)))
    else:
        monkeypatch.setattr(gpd.GeoSeries, 'unary_union',
                            property(lambda gs: GeometryCollection(list(gs))))
    slow = S.clip_points_to_region(pts, basemaps)
    assert isinstance(basemaps['shp_main_union'], GeometryCollection)
    ref = gpd.clip(pts, shp)
    assert slow.equals(ref) and fast.equals(ref)
    assert list(slow.index) == list(ref.index) == list(fast.index)


def test_points_clip_crs_mismatch_falls_back_with_same_result():
    import warnings
    import Main.static as S
    shp = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)], crs='EPSG:4326')
    pts = _points().set_crs('EPSG:3857', allow_override=True)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        got = S.clip_points_to_region(pts, {'shp_main': shp})
        ref = gpd.clip(pts, shp)
    assert got.equals(ref) and list(got.index) == list(ref.index)


def test_raster_clip_without_private_helper_matches_fast_path(monkeypatch):
    import xarray as xr
    import rioxarray  # noqa: F401
    if M._add_attrs_proj is None:
        pytest.skip('this rioxarray has no _add_attrs_proj: only the fallback path exists')
    shp = gpd.GeoDataFrame(geometry=[Polygon([(130.5, -1.5), (132.2, -1.8), (131.4, 0.6)])], crs='EPSG:4326')
    vals = np.random.default_rng(6).random((61, 81))
    da = xr.DataArray(vals, coords={'lat': np.linspace(-2, 1, 61), 'lon': np.linspace(130, 134, 81)},
                      dims=['lat', 'lon']).rio.set_spatial_dims('lon', 'lat').rio.write_crs('EPSG:4326')
    fast = M.clip_raster_to_region(da, {'shp_main': shp})
    monkeypatch.setattr(M, '_add_attrs_proj', None)
    slow = M.clip_raster_to_region(da, {'shp_main': shp})
    xr.testing.assert_identical(fast, slow)
