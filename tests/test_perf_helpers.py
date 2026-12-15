"""Helpers added for speed: each must leave the output exactly as before."""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from Main.map_creation import _no_draw_idle


def test_no_draw_idle_skips_and_restores():
    fig, ax = plt.subplots()
    canvas = fig.canvas
    calls = []
    orig = type(canvas).draw
    type(canvas).draw = lambda self, *a, **k: calls.append(1)
    try:
        with _no_draw_idle(ax):
            canvas.draw_idle()
        assert calls == []
        assert 'draw_idle' not in vars(canvas)  # class method visible again
        canvas.draw_idle()
        assert calls == [1]
    finally:
        type(canvas).draw = orig
        plt.close(fig)


def test_no_draw_idle_restores_instance_override():
    fig, ax = plt.subplots()
    marker = []
    fig.canvas.draw_idle = lambda *a, **k: marker.append(1)
    with _no_draw_idle(ax):
        fig.canvas.draw_idle()
    fig.canvas.draw_idle()
    assert marker == [1]
    plt.close(fig)


def test_no_draw_idle_keeps_aspect_side_effect():
    def build():
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.set_position([0, 0, 1, 1])
        ax.plot([0, 1], [0, 3])
        ax.set_aspect('equal', 'box')
        return fig, ax
    fig1, ax1 = build()
    fig1.canvas.draw()
    fig2, ax2 = build()
    with _no_draw_idle(ax2):
        pass
    assert ax2.get_position().bounds == ax1.get_position().bounds
    assert ax2.get_position().bounds != (0, 0, 1, 1)
    plt.close(fig1)
    plt.close(fig2)


def test_clip_points_to_region_matches_gpd_clip():
    import geopandas as gpd
    import numpy as np
    from shapely.geometry import box
    from Main.static import clip_points_to_region

    shp = gpd.GeoDataFrame({'KABUPATEN': ['A', 'B']},
                           geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)], crs='EPSG:4326')
    rng = np.random.default_rng(0)
    xy = rng.uniform(-0.5, 2.5, size=(200, 2))
    pts = gpd.GeoDataFrame({'v': np.arange(200)},
                           geometry=gpd.points_from_xy(xy[:, 0], xy[:, 1]), crs='EPSG:4326')
    basemaps = {'shp_main': shp}
    first = clip_points_to_region(pts, basemaps)
    assert 'shp_main_union' in basemaps
    again = clip_points_to_region(pts, basemaps)  # cached union
    ref = gpd.clip(pts, shp)
    for got in (first, again):
        assert list(got.index) == list(ref.index)
        assert got.equals(ref)


def test_clip_points_to_region_crs_mismatch_keeps_gpd_clip_warning():
    import geopandas as gpd
    import pytest
    from shapely.geometry import box
    from Main.static import clip_points_to_region

    shp = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)], crs='EPSG:4326')
    pts = gpd.GeoDataFrame({'v': [1, 2]}, geometry=gpd.points_from_xy([0.5, 5], [0.5, 5]), crs='EPSG:3857')
    basemaps = {'shp_main': shp}
    with pytest.warns(UserWarning, match='CRS mismatch'):
        got = clip_points_to_region(pts, basemaps)
    assert 'shp_main_union' not in basemaps
    with pytest.warns(UserWarning):
        assert got.equals(gpd.clip(pts, shp))


def test_clip_points_to_region_falls_back_to_unary_union(monkeypatch):
    from types import SimpleNamespace
    from Main import static
    class OldSeries:  # geopandas < 1.0 has no union_all
        unary_union = 'U'
    shp = SimpleNamespace(crs='EPSG:4326', geometry=OldSeries())
    points = SimpleNamespace(crs='EPSG:4326')
    seen = []
    monkeypatch.setattr(static.gpd, 'clip', lambda gdf, mask: seen.append((gdf, mask)) or 'clipped')
    basemaps = {'shp_main': shp}
    assert static.clip_points_to_region(points, basemaps) == 'clipped'
    assert basemaps['shp_main_union'] == 'U'
    assert seen == [(points, shp)]



def _grid(values):
    import numpy as np
    import xarray as xr
    import rioxarray  # noqa: F401
    ny, nx = values.shape
    da = xr.DataArray(values, coords={'lat': np.linspace(-2, 1, ny), 'lon': np.linspace(130, 134, nx)},
                      dims=['lat', 'lon'])
    da = da.rio.set_spatial_dims('lon', 'lat', inplace=True).rio.write_crs('EPSG:4326')
    return da


def test_clip_raster_to_region_matches_rio_clip():
    import pytest
    import Main.map_creation as M
    if M._add_attrs_proj is None:
        pytest.skip('this rioxarray has no _add_attrs_proj: only the fallback path runs')
    import geopandas as gpd
    import numpy as np
    import pytest
    import xarray as xr
    from rioxarray.exceptions import NoDataInBounds
    from shapely.geometry import Polygon, box
    from Main.map_creation import clip_raster_to_region

    shp = gpd.GeoDataFrame({'KABUPATEN': ['A', 'B']}, crs='EPSG:4326', geometry=[
        Polygon([(130.5, -1.5), (132.2, -1.8), (131.4, 0.6)]), box(132.5, -0.5, 133.6, 0.4)])
    basemaps = {'shp_main': shp}
    rng = np.random.default_rng(2)
    for _ in range(2):  # second pass uses the cached mask
        vals = rng.random((61, 81))
        vals[5, 30] = np.nan
        da = _grid(vals)
        xr.testing.assert_identical(clip_raster_to_region(da, basemaps), da.rio.clip(shp.geometry))
    assert len(basemaps['raster_clip_masks']) == 1

    far = {'shp_main': gpd.GeoDataFrame(geometry=[box(10, 10, 11, 11)], crs='EPSG:4326')}
    with pytest.raises(NoDataInBounds):
        clip_raster_to_region(_grid(rng.random((61, 81))), far)


def test_clip_raster_to_region_fallback_without_private_helper(monkeypatch):
    import geopandas as gpd
    import numpy as np
    import xarray as xr
    from shapely.geometry import box
    import Main.map_creation as M

    monkeypatch.setattr(M, '_add_attrs_proj', None)
    shp = gpd.GeoDataFrame(geometry=[box(130.5, -1.5, 132.2, 0.6)], crs='EPSG:4326')
    basemaps = {'shp_main': shp}
    da = _grid(np.random.default_rng(4).random((61, 81)))
    xr.testing.assert_identical(M.clip_raster_to_region(da, basemaps), da.rio.clip(shp.geometry))
    assert 'raster_clip_masks' not in basemaps


def test_show_hgt_crop_renders_same_pixels(monkeypatch):
    import io
    import numpy as np
    import rasterio.plot
    from PIL import Image
    import Main.map_creation as M

    rng = np.random.default_rng(3)
    data = (rng.random((300, 500)) * 6000 - 5000).astype(np.int16)
    data[0, 0] = -32768  # nodata value counts in the colour range, as in hgt1.tif
    hgt = {'data': data, 'extent': (100.0, 150.0, -20.0, 10.0)}
    monkeypatch.setattr(M, 'get_hgt_data', lambda: hgt)

    def render(crop, xlim, ylim):
        fig, ax = plt.subplots(figsize=(4, 4))
        ax.set_xlim(*xlim)
        ax.set_ylim(*ylim)
        ax.set_aspect('equal', 'box')
        if crop:
            M.show_hgt(ax)
        else:
            rasterio.plot.show(data, ax=ax, extent=hgt['extent'], cmap='Blues_r')
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, transparent=True, bbox_inches='tight')
        plt.close(fig)
        return np.asarray(Image.open(buf))

    for xlim, ylim in (((120.3, 127.9), (-6.1, 1.7)),   # inside
                       ((97.0, 104.0), (-23.0, -16.0)),  # over a corner
                       ((160.0, 170.0), (20.0, 30.0))):  # outside: whole array
        assert np.array_equal(render(True, xlim, ylim), render(False, xlim, ylim))

    # A notebook that set image.origin='lower' gets the whole raster, as before.
    with plt.rc_context({'image.origin': 'lower'}):
        xlim, ylim = (120.3, 127.9), (-6.1, 1.7)
        assert np.array_equal(render(True, xlim, ylim), render(False, xlim, ylim))


def test_clear_functions_empty_their_caches():
    import numpy as np
    import Main.static as S
    import Main.map_creation as M

    S._basemap_cache[('x', True, 2.0, True)] = {'shp_main_union': 'U', 'raster_clip_masks': {1: 2}}
    M._grid_cache[(0, 0, 1, 1)] = {}
    S.clear_basemap_cache()  # the union and clip masks live in the basemap dicts it drops
    assert S._basemap_cache == {}
    M.clear_spatial_cache()
    assert M._grid_cache == {}


def test_show_hgt_crop_wide_view_with_downsampling_filter(monkeypatch):
    # A view that shrinks the raster ~8x and a filter with a 4-pixel radius: the crop's pad
    # must hold every source pixel the filter reads, or edge pixels differ from the full draw.
    import io
    import numpy as np
    import rasterio.plot
    from PIL import Image
    import Main.map_creation as M

    rng = np.random.default_rng(8)
    data = (rng.random((2000, 5000)) * 6000 - 5000).astype(np.int16)
    hgt = {'data': data, 'extent': (100.0, 150.0, -10.0, 10.0)}
    monkeypatch.setattr(M, 'get_hgt_data', lambda: hgt)

    def render(crop):
        with plt.rc_context({'image.interpolation': 'lanczos'}):
            fig, ax = plt.subplots(figsize=(4, 4))
            ax.set_xlim(104.0, 146.0)
            ax.set_ylim(-8.0, 8.0)
            if crop:
                M.show_hgt(ax)
            else:
                rasterio.plot.show(data, ax=ax, extent=hgt['extent'], cmap='Blues_r')
            buf = io.BytesIO()
            fig.savefig(buf, format='png', dpi=100, transparent=True, bbox_inches='tight')
            plt.close(fig)
        return np.asarray(Image.open(buf))

    assert np.array_equal(render(True), render(False))
