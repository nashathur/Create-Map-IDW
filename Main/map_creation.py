# map_creation.py
"""
Core map creation: raster interpolation and scatter plot visualization.
Shared plotting helpers + two public entry points: draw_map, draw_scatter_map.
"""

import io
import functools
import gc
from contextlib import contextmanager
from datetime import datetime

import numpy as np
import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import matplotlib.font_manager as fm
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import distance_transform_edt
import rioxarray
import xarray as xr
import rasterio.plot
import rasterio.windows
from rasterio.features import geometry_mask
from scipy.ndimage import gaussian_filter
import matplotlib
try:  # private rioxarray helper used by clip_raster_to_region; absent in some versions
    from rioxarray._spatial_utils import _add_attrs_proj
except ImportError:
    _add_attrs_proj = None

# The grid is drawn as a nearest-neighbour image only on the matplotlib versions
# where that was checked pixel-identical to the pcolormesh (3.11.x); older ones
# keep the mesh.
_RASTER_AS_IMAGE = tuple(int(p) for p in matplotlib.__version__.split('.')[:2]) >= (3, 11)
_IMAGE_MIN_CELLS = 1_000_000  # speed only: both paths draw the same pixels

from .config import cfg, in_notebook_kernel
from .static import font_path, get_basemap, get_hgt_data, clip_points_to_region, package_font
from .utils import load_image_to_memory, count_points, CATEGORY_SCHEMES
from .status import update as status_update, end_line as end_status_line


# =============================================================================
# SHARED PLOTTING HELPERS
# =============================================================================

@contextmanager
def _no_draw_idle(ax):
    """Skip the full canvas render geopandas' .plot() requests via draw_idle().

    On Agg, draw_idle() renders the whole figure synchronously and the result is
    thrown away; savefig renders again anyway. The skipped render had one lasting
    side effect the saved image depends on: Axes.draw applies the 'equal' aspect,
    which sets the axes' active position. That is kept here, so the saved pixels
    stay identical (without it, Probabilistik coastlines differ by 1 level in a
    few pixels).
    """
    canvas = ax.figure.canvas
    saved = vars(canvas).get('draw_idle')
    canvas.draw_idle = lambda *args, **kwargs: None
    try:
        yield
    finally:
        if saved is None:
            del canvas.draw_idle
        else:
            canvas.draw_idle = saved
    ax.apply_aspect()


def _setup_figure(figsize=(20, 20)):
    fig, ax = plt.subplots(figsize=figsize)
    fig.set_frameon(False)
    ax.set_position([0, 0, 1, 1])
    return fig, ax


def _setup_extent(ax, bounds, buffer_frac=0.05):
    minx, miny, maxx, maxy = bounds
    x_center = (minx + maxx) / 2
    y_center = (miny + maxy) / 2
    x_range = maxx - minx
    y_range = maxy - miny
    max_range = max(x_range, y_range)
    buffer = buffer_frac * max_range
    ax.set_xlim(x_center - (max_range + buffer) / 2, x_center + (max_range + buffer) / 2)
    ax.set_ylim(y_center - (max_range + buffer) / 2, y_center + (max_range + buffer) / 2)
    ax.set_aspect('equal', 'box')


def _add_kabupaten_labels(ax, shp_main, fontsize=26, font_style='medium'):
    status_update("Adding labels")
    fontprop = fm.FontProperties(fname=font_path(font_style), stretch=115)
    for _, row in shp_main.iterrows():
        centroid = row.geometry.centroid
        ax.annotate(
            row['KABUPATEN'], (centroid.x, centroid.y),
            fontsize=fontsize, ha='center', va='center',
            zorder=4, fontproperties=fontprop
        )


def _calculate_step(range_val):
    if range_val <= 0.1:
        return 0.05
    elif range_val <= 1:
        return 0.1
    elif range_val <= 3:
        return 0.5
    elif range_val <= 8:
        return 1.0
    else:
        return 2.0


def _add_lonlat_ticks(ax, label_tick_fontsize=25, tick_width=3, tick_length=10, padding_label=20):
    ax.grid(c='k', alpha=0.1)
    ax.axis('on')

    xlim = ax.get_xlim()
    ylim = ax.get_ylim()
    xr_ = xlim[1] - xlim[0]
    yr_ = ylim[1] - ylim[0]

    x_step = _calculate_step(xr_)
    y_step = _calculate_step(yr_)

    xticks = np.arange(
        np.floor(xlim[0] / x_step) * x_step,
        np.ceil(xlim[1] / x_step) * x_step + x_step, x_step
    )
    yticks = np.arange(
        np.floor(ylim[0] / y_step) * y_step,
        np.ceil(ylim[1] / y_step) * y_step + y_step, y_step
    )
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)

    def format_tick(x, pos):
        if x == 0:
            return "0°"
        elif x < 0:
            return f"{abs(x):.2f}°W" if x_step < 1 else f"{abs(x):.0f}°W"
        else:
            return f"{x:.2f}°E" if x_step < 1 else f"{x:.0f}°E"

    def format_tick_y(y, pos):
        if y == 0:
            return "0°"
        elif y < 0:
            return f"{abs(y):.2f}°S" if y_step < 1 else f"{abs(y):.0f}°S"
        else:
            return f"{y:.2f}°N" if y_step < 1 else f"{y:.0f}°N"

    ax.xaxis.set_major_formatter(plt.FuncFormatter(format_tick))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(format_tick_y))

    ax.tick_params(
        which='both', direction='out', length=tick_length, width=tick_width,
        color='black', top=True, right=True, left=True, bottom=True,
        labeltop=True, labelright=True, labelleft=True, labelbottom=True,
        labelsize=label_tick_fontsize, pad=2
    )

    plt.setp(ax.get_yticklabels(), rotation=90, ha='center', va='center')

    yticklabels = ax.get_yticklabels()
    if yticklabels:
        ytickcoord = max([
            ytick.get_window_extent(renderer=plt.gcf().canvas.get_renderer()).width
            for ytick in yticklabels
        ])
        ax.yaxis.set_tick_params(pad=ytickcoord - padding_label)

    ax.set_xlim(xlim)
    ax.set_ylim(ylim)
    ax.set_xlabel('')
    ax.set_ylabel('')

    for spine in ax.spines.values():
        spine.set_linewidth(4)


def show_hgt(ax, pad=8):
    """Draw the ocean depth layer (hgt1.tif) on ax, cropped to the current view.

    The raster covers all of Indonesia; matplotlib colours and resamples the
    whole array in every render pass (2 GiB of RGBA for Papua Barat), although
    only the axes view is visible. This draws the pixel-aligned window under
    the view plus `pad` pixels, with the colour range of the full array, which
    renders the same pixels at a fraction of the time and memory.
    Call it after the axes limits are final.
    """
    hgt = get_hgt_data()
    data = hgt['data']
    left, right, bottom, top = hgt['extent']
    if 'range' not in hgt:
        hgt['range'] = (data.min(), data.max())
    vmin, vmax = hgt['range']

    ny, nx = data.shape
    res_x, res_y = (right - left) / nx, (top - bottom) / ny
    x0, x1 = sorted(ax.get_xlim())
    y0, y1 = sorted(ax.get_ylim())
    # When the view shrinks the raster, matplotlib's resampling filter reads up to
    # 4 output pixels (filterrad) past each edge, i.e. 4 x the shrink factor in
    # source pixels; the pad must cover that. The shrink factor is bounded by
    # assuming a save at 72 dpi or more (the package saves at 100 or 200).
    pos = ax.get_position()
    fig_w, fig_h = ax.figure.get_size_inches()
    shrink = max((x1 - x0) / res_x / max(pos.width * fig_w * 72, 1),
                 (y1 - y0) / res_y / max(pos.height * fig_h * 72, 1), 1.0)
    pad = max(pad, int(np.ceil(4 * shrink)) + 2)
    c0 = max(int(np.floor((x0 - left) / res_x)) - pad, 0)
    c1 = min(int(np.ceil((x1 - left) / res_x)) + pad, nx)
    r0 = max(int(np.floor((top - y1) / res_y)) - pad, 0)
    r1 = min(int(np.ceil((top - y0) / res_y)) + pad, ny)
    # View outside the raster, or rows not top-down (a notebook set image.origin):
    # draw it whole, as before.
    if c1 <= c0 or r1 <= r0 or matplotlib.rcParams['image.origin'] != 'upper':
        return rasterio.plot.show(data, ax=ax, extent=hgt['extent'], cmap='Blues_r')
    extent = (left + c0 * res_x, left + c1 * res_x, top - r1 * res_y, top - r0 * res_y)
    return rasterio.plot.show(data[r0:r1, c0:c1], ax=ax, extent=extent, cmap='Blues_r',
                              vmin=vmin, vmax=vmax)


def _save_plot_to_image(fig, dpi=200):
    status_update("Saving plot to buffer")
    buf = io.BytesIO()
    # fig.savefig, not plt.savefig: pyplot follows the save with a full draw_idle()
    # render whose result is discarded.
    fig.savefig(buf, format='png', dpi=dpi, transparent=True, bbox_inches='tight')
    buf.seek(0)
    return load_image_to_memory(buf)


# =============================================================================
# SHARED CONTEXT: PREPARE & FINALIZE
# =============================================================================

def _prepare_map_context(df, value, jenis, info):
    """Load basemap, build GeoDataFrame, clip, resolve filename."""
    status_update(f"Processing {value}")
    year, month, dasarian, year_ver, month_ver, dasarian_ver, wilayah = info

    basemaps = get_basemap(wilayah)
    shp_main = basemaps['shp_main']
    shp_crs = basemaps['crs']
    others_shp = basemaps['others_shp']
    nama_wilayah = basemaps['nama_wilayah']

    if cfg.peta in ('Prakiraan', 'Verifikasi'):
        if cfg.skala == "Bulanan":
            das_title = ""
            dasarian_ver_local = ""
        else:
            das_title = f".das{dasarian}"
            dasarian_ver_local = dasarian_ver
        ver_title = f"_ver_{year_ver}.{month_ver:02d}" + (f".{dasarian_ver_local}" if dasarian_ver_local else "")
    else:
        ver_title = ""
        das_title = ""

    status_update("Basemap loaded")

    if not isinstance(df, gpd.GeoDataFrame):
        gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.LON, df.LAT), crs=shp_crs)
    else:
        gdf = df

    clipped_gdf = clip_points_to_region(gdf, basemaps)
    if clipped_gdf.empty:
        raise ValueError(
            f"Tidak ada titik data yang berada dalam wilayah '{nama_wilayah}'. "
            f"Periksa apakah koordinat LON/LAT pada file sesuai dengan wilayah yang dipilih. "
            f"Data memiliki {len(gdf)} titik, tetapi tidak ada yang berada dalam batas wilayah."
        )
    status_update("Clipping data done")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_name = f"plot_{timestamp}_{jenis}_{year}.{month:02d}{das_title}{ver_title}.png"

    return {
        'year': year, 'month': month, 'dasarian': dasarian,
        'year_ver': year_ver, 'month_ver': month_ver, 'dasarian_ver': dasarian_ver,
        'shp_main': shp_main, 'shp_crs': shp_crs, 'others_shp': others_shp,
        'basemaps': basemaps,
        'nama_wilayah': nama_wilayah,
        'gdf': gdf, 'clipped_gdf': clipped_gdf,
        'jenis': jenis, 'value': value, 'file_name': file_name,
        'bounds': tuple(shp_main.total_bounds),
    }


def _finalize_map(fig, ax, ctx, levels, province_counts=None, kabupaten_counts=None, joined_gdf=None, hth_table_data=None,
                  decorate=None, dpi=200):
    """Add overlays, ticks, save image, build plot_data dict, cleanup.

    decorate(fig, ax), if given, adds the caller's extra artists right before the
    one save, so callers that used to save a second time no longer need to.
    """
    _setup_extent(ax, ctx['bounds'])
    _add_kabupaten_labels(ax, ctx['shp_main'])

    if ctx['others_shp'] is not None and len(ctx['others_shp']) > 0 and not cfg.png_only:
        with _no_draw_idle(ax):
            ctx['others_shp'].plot(ax=ax, facecolor='0.8', edgecolor='k', zorder=1)

    if cfg.hgt:
        show_hgt(ax)
        status_update("Ocean depth layer loaded")

    if not cfg.png_only:
        if cfg.peta == 'Probabilistik':
            _add_lonlat_ticks(ax, label_tick_fontsize=45, tick_width=7, tick_length=20, padding_label=30)
        else:
            _add_lonlat_ticks(ax)

    if decorate is not None:
        decorate(fig, ax)

    img = _save_plot_to_image(fig, dpi=dpi)

    plot_data = {
        'fig': fig, 'ax': ax,
        'peta': cfg.peta, 'tipe': cfg.tipe, 'skala': cfg.skala,
        'jenis': ctx['jenis'], 'year': ctx['year'], 'month': ctx['month'],
        'dasarian': ctx['dasarian'], 'dasarian_ver': ctx['dasarian_ver'],
        'month_ver': ctx['month_ver'], 'year_ver': ctx['year_ver'],
        'value': ctx['value'], 'levels': levels,
        'province_data': province_counts, 'kabupaten_data': kabupaten_counts,
        'image': img, 'file_name': ctx['file_name'],
        'nama_wilayah': ctx['nama_wilayah'],
        'joined_gdf': joined_gdf,
        'hth_table_data': hth_table_data,
    }

    if not cfg.png_only and cfg.peta != 'Bias':
        plt.close(fig)
    gc.collect()
    status_update("Map creation complete")
    return plot_data


# =============================================================================
# GRID INTERPOLATION (raster-specific)
# =============================================================================

_grid_cache = {}  # every cache of the package is listed in static.py, above _basemap_cache


def _get_fine_grid(shp_main, shp_crs):
    bounds = tuple(shp_main.total_bounds)
    if bounds in _grid_cache:
        return _grid_cache[bounds]

    minx, miny, maxx, maxy = bounds
    output_cell_size = 0.0021648361216
    ncols = int(np.ceil((maxx - minx) / output_cell_size))
    nrows = int(np.ceil((maxy - miny) / output_cell_size))
    x_grid = np.linspace(minx, minx + ncols * output_cell_size, ncols + 1)
    y_grid = np.linspace(miny, miny + nrows * output_cell_size, nrows + 1)

    template = xr.DataArray(
        np.empty((len(y_grid), len(x_grid)), dtype=np.float32),
        coords={'lat': y_grid, 'lon': x_grid},
        dims=['lat', 'lon']
    )
    template = template.rio.set_spatial_dims("lon", "lat", inplace=True)
    template = template.rio.write_crs(shp_crs)

    result = {
        'x_grid': x_grid, 'y_grid': y_grid,
        'template': template, 'bounds': bounds,
    }
    _grid_cache[bounds] = result
    return result


def _points_to_grid(lon_pts, lat_pts, values):
    """The points on the grid of their unique lon/lat values (rows follow lat).

    Cells with no point (sea, missing rows) take the nearest cell's value, so the
    interpolation along the coast leans on land values, never on a gap.
    """
    # Points with no value still give their row/column, which is then filled like sea.
    keep = np.isfinite(lon_pts) & np.isfinite(lat_pts)
    lon_pts, lat_pts, values = lon_pts[keep], lat_pts[keep], values[keep]
    unique_lon, unique_lat = np.unique(lon_pts), np.unique(lat_pts)
    grid = np.full((len(unique_lat), len(unique_lon)), np.nan)
    grid[np.searchsorted(unique_lat, lat_pts), np.searchsorted(unique_lon, lon_pts)] = values
    empty = np.isnan(grid)
    if empty.any():
        grid = grid[tuple(distance_transform_edt(empty, return_distances=False, return_indices=True))]
    return unique_lon, unique_lat, grid


def _nearest_index(axis, q):
    """Index of the nearest axis value, ties to the lower one, computed as scipy's
    RegularGridInterpolator(method='nearest') does (fraction of the cell <= 0.5)."""
    if len(axis) == 1:
        return np.zeros(len(q), dtype=np.intp)
    i = np.clip(np.searchsorted(axis, q, side='left') - 1, 0, len(axis) - 2)
    return np.where((q - axis[i]) / (axis[i + 1] - axis[i]) <= 0.5, i, i + 1)


def _pchip_along(axis, data, q, along):
    if len(axis) < 2:                    # one row or column: nothing to interpolate along it
        return np.repeat(data, len(q), axis=along)
    return PchipInterpolator(axis, data, axis=along, extrapolate=False)(q)


def _interpolate_grid(lon_pts, lat_pts, values, x_grid, y_grid, discrete=False):
    """The points interpolated onto the map grid (rows follow y_grid, columns x_grid).

    PCHIP (monotone piecewise cubic Hermite), in two passes: along longitude, then
    latitude. It is smooth, exact at the points, and never leaves the range of the
    four grid points around a pixel, so rain stays >= 0 and probabilities in 0-100.
    Pixels past the outermost points take the edge value. discrete=True gives the
    nearest grid point's value instead, for fields of category codes.
    """
    unique_lon, unique_lat, grid = _points_to_grid(lon_pts, lat_pts, values)
    qx = np.clip(x_grid, unique_lon[0], unique_lon[-1])
    qy = np.clip(y_grid, unique_lat[0], unique_lat[-1])
    if discrete:
        out = grid[np.ix_(_nearest_index(unique_lat, qy), _nearest_index(unique_lon, qx))]
    else:
        out = _pchip_along(unique_lat, _pchip_along(unique_lon, grid, qx, 1), qy, 0)
    return out.astype(np.float32)


def clip_raster_to_region(data_array, basemaps):
    """data_array.rio.clip(shp_main.geometry), rasterizing the clip mask once per grid.

    rio.clip rasterizes the same shp_main geometry on every call (about 1.4 s
    for Papua Barat). The mask and its data window are kept in the cached
    basemap dict, keyed by grid shape and transform, and applied the way
    rioxarray's own clip applies them (where, isel_window, astype, attrs), so the
    result is identical. Anything outside that simple case goes to rio.clip.
    """
    nodata = data_array.rio.nodata
    if _add_attrs_proj is None or (nodata is not None and not np.isnan(nodata)):
        return data_array.rio.clip(basemaps['shp_main'].geometry)

    height, width = int(data_array.rio.height), int(data_array.rio.width)
    transform = data_array.rio.transform(recalc=True)
    key = (height, width, tuple(transform))
    cache = basemaps.setdefault('raster_clip_masks', {})
    if key not in cache:
        mask = geometry_mask(basemaps['shp_main'].geometry, out_shape=(height, width),
                             transform=transform, invert=True, all_touched=False)
        window = (rasterio.windows.get_data_window(np.ma.masked_array(mask, ~mask))
                  if mask.any() else None)
        cache[key] = (mask, window)
    mask, window = cache[key]
    if window is None:  # nothing inside: let rio.clip raise its NoDataInBounds
        return data_array.rio.clip(basemaps['shp_main'].geometry)

    x_dim, y_dim = data_array.rio.x_dim, data_array.rio.y_dim
    cropped = data_array.where(xr.DataArray(mask, dims=(y_dim, x_dim)))
    cropped.rio.set_spatial_dims(x_dim=x_dim, y_dim=y_dim, inplace=True)
    cropped = cropped.rio.isel_window(window).astype(data_array.dtype)
    return _add_attrs_proj(new_data_array=cropped, src_data_array=data_array)


def clear_spatial_cache():
    global _grid_cache
    _grid_cache = {}


# =============================================================================
# PUBLIC: RASTER MAP (interpolated)
# =============================================================================

def _in_package_font(func):
    """Draw and save the map with the packaged font; the caller's rcParams stay."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with package_font():
            return func(*args, **kwargs)
    return wrapper


@_in_package_font
def draw_map(df, value, jenis, color, levels, info, decorate=None, dpi=200):
    """
    Create an interpolated raster map from gridded point data (e.g. ECMWF 0.05 deg).

    PCHIP interpolation (_interpolate_grid). Discrete fields (<=10 unique values:
    category codes such as the verification map's) take the nearest grid point's
    value instead, since blending codes would make categories no point has.

    The map is drawn and saved to plot_data['image'] once, at `dpi`, in this order:
    raster, region outline (plus the Probabilistik grid or the Bias colour bar),
    extent, kabupaten labels, neighbouring regions, ocean depth layer (cfg.hgt),
    lon/lat ticks, then decorate(fig, ax) if given, then the save. A caller that
    adds its own artists (Verifikasi's metric box, Bias's status line) passes
    them as `decorate`, so they are in the one saved image.
    """
    if value not in df.columns:
        raise ValueError(
            f"Kolom '{value}' tidak ditemukan pada DataFrame. "
            f"Kolom yang tersedia: {list(df.columns)}. "
            f"Pastikan file yang diupload memiliki kolom '{value}'."
        )

    ctx = _prepare_map_context(df, value, jenis, info)

    # ---- Interpolation ----
    lon_full = ctx['gdf'].geometry.x.to_numpy()
    lat_full = ctx['gdf'].geometry.y.to_numpy()
    values_full = ctx['gdf'][value].to_numpy()

    fine = _get_fine_grid(ctx['shp_main'], ctx['shp_crs'])

    unique_values = np.unique(values_full[~np.isnan(values_full)])
    if len(unique_values) == 0:
        raise ValueError(
            f"Kolom '{value}' tidak berisi nilai (semua kosong). "
            f"Pastikan file yang diupload memiliki data pada kolom '{value}'."
        )
    is_discrete = len(unique_values) <= 10

    status_update(f"Starting interpolation ({'nearest' if is_discrete else 'PCHIP'})")
    interpolated = _interpolate_grid(
        lon_full, lat_full, values_full.astype(np.float64),
        fine['x_grid'], fine['y_grid'], discrete=is_discrete
    )

    data_array = fine['template'].copy(data=interpolated)
    data_array = data_array.rio.set_spatial_dims("lon", "lat", inplace=True)
    clipped_data = clip_raster_to_region(data_array, ctx['basemaps'])
    status_update("Interpolation complete")

    # ---- Colormap ----
    status_update("Applying colormap")
    if color is not None:
        cmap = mcolors.ListedColormap(color) if isinstance(color, list) else color
    else:
        cmap = plt.cm.get_cmap('viridis' if not is_discrete else 'Set1', len(unique_values))

    if levels is None:
        if not is_discrete:
            vmin, vmax = np.nanmin(clipped_data), np.nanmax(clipped_data)
            levels = np.linspace(vmin, vmax, 10)
        else:
            levels = unique_values

    norm = mcolors.BoundaryNorm(levels, cmap.N)
    status_update("Colormap applied")

    # ---- Count points by region ----
    status_update("Counting points by region")
    clipped_gdf = ctx['clipped_gdf']
    joined = gpd.sjoin(clipped_gdf, ctx['shp_main'][['PROVINSI', 'KABUPATEN', 'geometry']], predicate='within')
    province_counts = {}
    for prov_name, group in joined.groupby('PROVINSI'):
        province_counts[prov_name] = count_points(group, value, levels)
    kabupaten_counts = {}
    for kab_name, group in joined.groupby('KABUPATEN'):
        kabupaten_counts[kab_name] = count_points(group, value, levels)
    status_update("Point counting complete")

    # ---- Plot ----
    status_update("Creating plot")
    fig, ax = _setup_figure()
    ax.axis('off')

    if 'spatial_ref' in clipped_data.coords:
        clipped_data = clipped_data.drop_vars('spatial_ref')
    # A nearest-neighbour image of the grid, not .plot()'s default pcolormesh:
    # both colour each output pixel by the grid cell under its centre, so the
    # saved pixels are the same, and the image draws much faster than a mesh
    # of ~7 million quads. xarray applies the same levels/norm/cmap handling.
    # A small grid (one city: ~20 thousand cells) stays a mesh: enlarging an
    # image to the 4000 px output costs more than drawing that few quads.
    # The image resamples the values first and colours them after
    # (interpolation_stage='data'). The default here colours all cells to RGBA
    # before resampling, which costs about 1 GB more during savefig; with
    # nearest-neighbour sampling both orders give the same pixels.
    as_image = _RASTER_AS_IMAGE and clipped_data.size >= _IMAGE_MIN_CELLS
    if as_image:
        clipped_data.plot.imshow(ax=ax, levels=levels, norm=norm, cmap=cmap, zorder=3, add_colorbar=False,
                                 interpolation_stage='data')
    else:
        clipped_data.plot(ax=ax, levels=levels, norm=norm, cmap=cmap, zorder=3, add_colorbar=False)
    with _no_draw_idle(ax):
        ctx['shp_main'].plot(ax=ax, facecolor="none", edgecolor='k', zorder=4)

    if not cfg.png_only and cfg.peta == 'Probabilistik':
        ax.grid(c='k', alpha=0.4)
        for spine in ax.spines.values():
            spine.set_linewidth(7)

    if jenis == 'BIAS':
        sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
        sm.set_array([])
        cbar = fig.colorbar(
            sm, ax=ax, orientation='horizontal',
            fraction=0.046, pad=0.04, shrink=0.8,
            ticks=levels,
        )
        cbar.set_label('Bias (mm)', fontsize=20, fontweight='bold')
        cbar.ax.tick_params(labelsize=14, rotation=45)

    plot_data = _finalize_map(fig, ax, ctx, levels, province_counts, kabupaten_counts, joined_gdf=joined,
                              decorate=decorate, dpi=dpi)

    del clipped_data, interpolated
    return plot_data


# =============================================================================
# HTH TABLE HELPER
# =============================================================================

_HTH_KLASIFIKASI = {
    i: f'{label} ({rng})'
    for i, (label, rng, _) in enumerate(CATEGORY_SCHEMES['HTH'][1]) if i > 0
}


def _build_hth_rows(joined):
    """Build lightweight HTH table data from the spatial-joined GeoDataFrame.

    Filters out index 0 (Masih Ada Hujan), maps indices to klasifikasi names,
    and detects optional KECAMATAN/POS columns.

    Returns:
        dict with 'columns' and 'rows', or None if no data after filtering.
    """
    df = joined[joined['INDEKS_HTH'] != 0].copy()
    if len(df) == 0:
        return None

    df['KLASIFIKASI'] = df['INDEKS_HTH'].map(_HTH_KLASIFIKASI)

    columns = ['Provinsi', 'Kabupaten']
    col_keys = ['PROVINSI', 'KABUPATEN']

    if 'KECAMATAN' in df.columns and df['KECAMATAN'].notna().any():
        columns.append('Kecamatan')
        col_keys.append('KECAMATAN')
    if 'POS' in df.columns and df['POS'].notna().any():
        columns.append('Pos Hujan')
        col_keys.append('POS')

    columns.append('Indeks HTH')

    df = df.sort_values(['PROVINSI', 'KABUPATEN', 'INDEKS_HTH'])

    rows = []
    for _, row in df.iterrows():
        r = [str(row.get(ck, '')) for ck in col_keys]
        r.append(str(row.get('KLASIFIKASI', '')))
        rows.append(r)

    # Provinsi and Kabupaten repeat down the sorted rows; word.py merges them.
    return {'columns': columns, 'rows': rows, 'merge_cols': 2}


# =============================================================================
# PUBLIC: SCATTER MAP (categorical points)
# =============================================================================

@_in_package_font
def draw_scatter_map(df, value, jenis, colors, info):
    if value not in df.columns:
        raise ValueError(
            f"Kolom '{value}' tidak ditemukan pada DataFrame. "
            f"Kolom yang tersedia: {list(df.columns)}. "
            f"Pastikan file yang diupload memiliki kolom '{value}'."
        )

    ctx = _prepare_map_context(df, value, jenis, info)
    scatter_sizes = {
        0: 300,
        1: 550,
        2: 600,
        3: 600,
        4: 600,
        5: 600,
    }
    # ---- Plot ----
    status_update("Creating scatter plot")
    fig, ax = _setup_figure()
    ax.axis('off')

    with _no_draw_idle(ax):
        ctx['shp_main'].plot(ax=ax, facecolor='#FFFDE7', edgecolor='k', linewidth=1.0, zorder=2)
        ctx['shp_main'].plot(ax=ax, facecolor="none", edgecolor='k', zorder=4)

    clipped_gdf = ctx['clipped_gdf']
    for cat_val, cat_color in colors.items():
        subset = clipped_gdf[clipped_gdf[value] == cat_val]
        if len(subset) > 0:
            ax.scatter(
                subset.geometry.x, subset.geometry.y,
                c=cat_color, s=scatter_sizes.get(cat_val, 300),
                edgecolors='black', linewidths=0.5, zorder=5
            )

    # Region columns already in the input (e.g. a re-uploaded CSV export) would
    # get _left/_right suffixes; the basemap's are the ones to group by.
    joined = gpd.sjoin(clipped_gdf.drop(columns=['PROVINSI', 'KABUPATEN'], errors='ignore'),
                       ctx['shp_main'][['PROVINSI', 'KABUPATEN', 'geometry']], predicate='within')

    levels = list(colors.keys())
    province_counts = {p: count_points(g, value, levels) for p, g in joined.groupby('PROVINSI')}
    kabupaten_counts = {k: count_points(g, value, levels) for k, g in joined.groupby('KABUPATEN')}

    # Pre-compute HTH table data if Word output is requested
    hth_table = None
    if cfg.create_word and cfg.peta == 'HTH':
        hth_table = _build_hth_rows(joined)

    return _finalize_map(fig, ax, ctx, levels, province_counts, kabupaten_counts,
                         joined_gdf=joined, hth_table_data=hth_table)


# =============================================================================
# CSV EXPORT
# =============================================================================

def _export_csv(plot_data):
    """Export station-level data from plot_data as CSV and auto-download in Colab."""
    import os
    import pandas as pd

    joined_gdf = plot_data.get('joined_gdf')
    if joined_gdf is None or len(joined_gdf) == 0:
        print("No data available for CSV export.")
        return

    value_col = plot_data.get('value')
    keep_cols = ['LON', 'LAT']
    if value_col and value_col in joined_gdf.columns:
        keep_cols.append(value_col)
    if 'PROVINSI' in joined_gdf.columns:
        keep_cols.append('PROVINSI')
    if 'KABUPATEN' in joined_gdf.columns:
        keep_cols.append('KABUPATEN')

    # Include any other numeric data columns present (but not index columns from sjoin)
    skip = {'index_right', 'index_left', 'geometry'}
    for col in joined_gdf.columns:
        if col not in keep_cols and col not in skip:
            if joined_gdf[col].dtype.kind in ('f', 'i'):
                keep_cols.append(col)

    export_df = joined_gdf.sort_index(kind='mergesort')
    export_df = export_df[[c for c in keep_cols if c in joined_gdf.columns]].copy()
    export_df = export_df.reset_index(drop=True)

    from .config import cfg, is_colab

    png_name = plot_data.get('file_name', 'export')
    # The six Probabilistik sub-maps share jenis and a one-second timestamp, so
    # their CSVs would overwrite each other; the sub-map key keeps them apart.
    suffix = f'_{value_col}' if value_col in ('b50', 'b100', 'b150', 'a50', 'a100', 'a150') else ''
    csv_name = os.path.splitext(png_name)[0] + suffix + '.csv'
    output_dir = cfg.output_dir or ('/content' if is_colab() else os.getcwd())
    csv_path = os.path.join(output_dir, csv_name)

    export_df.to_csv(csv_path, index=False)
    status_update(f"CSV exported: {csv_name} ({len(export_df)} rows)")

    if in_notebook_kernel():
        try:
            from google.colab import files
            files.download(csv_path)
            return
        except ImportError:
            pass
    if cfg.output_is_final:
        end_status_line()
        print(f"CSV saved to: {csv_path}")













# =============================================================================
# DEPRECATED NAMES (kept so old imports keep working)
# =============================================================================

import warnings


def create_map(*args, **kwargs):
    """Deprecated: use draw_map."""
    warnings.warn("create_map is deprecated; use draw_map", DeprecationWarning, stacklevel=2)
    return draw_map(*args, **kwargs)


def create_scatter_map(*args, **kwargs):
    """Deprecated: use draw_scatter_map."""
    warnings.warn("create_scatter_map is deprecated; use draw_scatter_map", DeprecationWarning, stacklevel=2)
    return draw_scatter_map(*args, **kwargs)
