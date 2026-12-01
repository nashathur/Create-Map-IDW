"""Memory-conscious, bit-compatible regular-grid interpolation helpers."""

from __future__ import annotations

import hashlib

import numpy as np
from scipy.interpolate import RegularGridInterpolator

try:  # private SciPy helper RGI uses for float64 linear; absent in some versions
    from scipy.interpolate._rgi_cython import evaluate_linear_2d
except ImportError:
    evaluate_linear_2d = None


_interp_cache = {}  # listed with the package's other caches in static.py
_ROWS_PER_CHUNK = 1024


def clear_interp_cache():
    """Discard cached per-axis lookup arrays."""
    _interp_cache.clear()


def _array_digest(array):
    array = np.ascontiguousarray(array)
    digest = hashlib.blake2b(digest_size=16)
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(repr(array.shape).encode("ascii"))
    digest.update(array.view(np.uint8))
    return digest.digest()


def _axis_lookup(axis, query):
    if len(axis) == 1:
        return np.full(query.shape, -1, dtype=np.intp), np.zeros(query.shape, dtype=float)
    # scipy's find_indices uses the interval to the right of an exact node;
    # the final node is represented by the preceding interval at fraction 1.
    index = np.searchsorted(axis, query, side="right") - 1
    index = np.clip(index, 0, len(axis) - 2).astype(np.intp, copy=False)
    fraction = (query - axis[index]) / (axis[index + 1] - axis[index])
    return index, fraction


def _cached_lookups(unique_lat, unique_lon, y_grid, x_grid, method):
    arrays = (unique_lat, unique_lon, y_grid, x_grid)
    key = (method, *(_array_digest(array) for array in arrays))
    cached = _interp_cache.get(key)
    if cached is None:
        lat_i, lat_t = _axis_lookup(unique_lat, y_grid)
        lon_i, lon_t = _axis_lookup(unique_lon, x_grid)
        cached = (lat_i, lat_t, lon_i, lon_t)
        _interp_cache[key] = cached
    return cached


def _generic_linear_chunk(values, yi, yt, xi, xt):
    # Match RegularGridInterpolator._evaluate_linear's product and summation
    # order. For float32 grid values its accumulator and weights are float64.
    shifted_t = (1 - yt, 1 - xt)
    indices = (yi, xi)
    shifted_i = (yi + 1, xi + 1)
    value = np.array([0.])
    for y_index, y_weight in ((indices[0], shifted_t[0]), (shifted_i[0], yt)):
        for x_index, x_weight in ((indices[1], shifted_t[1]), (shifted_i[1], xt)):
            weight = np.array([1.])
            weight = weight * y_weight
            weight = weight * x_weight
            term = np.asarray(values[y_index, x_index]) * weight
            value = value + term
    return value


def interpolate_regular_grid(unique_lat, unique_lon, grid_values, y_grid, x_grid, method):
    """Interpolate onto a tensor-product query grid without a full query mesh.

    ``linear`` and ``nearest`` reproduce SciPy RGI's current 2-D behavior.
    Other methods are delegated to SciPy unchanged.
    """
    unique_lat = np.asarray(unique_lat, dtype=float)
    unique_lon = np.asarray(unique_lon, dtype=float)
    grid_values = np.asarray(grid_values)
    if not np.issubdtype(grid_values.dtype, np.inexact):
        grid_values = grid_values.astype(float)
    y_grid = np.asarray(y_grid, dtype=float)
    x_grid = np.asarray(x_grid, dtype=float)

    if method not in {"linear", "nearest"}:
        interpolator = RegularGridInterpolator(
            (unique_lat, unique_lon), grid_values, method=method,
            bounds_error=False, fill_value=np.nan,
        )
        lat2d, lon2d = np.meshgrid(y_grid, x_grid, indexing="ij")
        return interpolator(np.column_stack((lat2d.ravel(), lon2d.ravel()))).reshape(lat2d.shape)

    lat_i, lat_t, lon_i, lon_t = _cached_lookups(
        unique_lat, unique_lon, y_grid, x_grid, method
    )
    result_dtype = grid_values.dtype if method == "nearest" else np.result_type(grid_values.dtype, np.float64)
    result = np.empty((len(y_grid), len(x_grid)), dtype=result_dtype)
    lat_oob = (y_grid < unique_lat[0]) | (y_grid > unique_lat[-1]) | np.isnan(y_grid)
    lon_oob = (x_grid < unique_lon[0]) | (x_grid > unique_lon[-1]) | np.isnan(x_grid)

    if method == "nearest":
        # RGI chooses the lower node when the normalized distance is exactly .5.
        y_near = np.where(lat_t <= .5, lat_i, lat_i + 1)
        x_near = np.where(lon_t <= .5, lon_i, lon_i + 1)
        result[:] = grid_values[y_near[:, None], x_near[None, :]]
        result[lat_oob, :] = np.nan
        result[:, lon_oob] = np.nan
        return result

    for row_start in range(0, len(y_grid), _ROWS_PER_CHUNK):
        row_end = min(row_start + _ROWS_PER_CHUNK, len(y_grid))
        rows = row_end - row_start
        if evaluate_linear_2d is not None and grid_values.dtype in (np.dtype(np.float64), np.dtype(np.complex128)) and grid_values.flags.writeable and grid_values.dtype.byteorder == "=":
            yi = np.repeat(lat_i[row_start:row_end], len(x_grid))
            yt = np.repeat(lat_t[row_start:row_end], len(x_grid))
            xi = np.tile(lon_i, rows)
            xt = np.tile(lon_t, rows)
            indices = np.ascontiguousarray(np.stack((yi, xi)))
            fractions = np.ascontiguousarray(np.stack((yt, xt)))
            chunk = np.empty(rows * len(x_grid), dtype=grid_values.dtype)
            evaluate_linear_2d(grid_values, indices, fractions, (unique_lat, unique_lon), chunk)
            chunk = chunk.reshape(rows, len(x_grid))
        else:
            yi = lat_i[row_start:row_end, None]
            yt = lat_t[row_start:row_end, None]
            xi = lon_i[None, :]
            xt = lon_t[None, :]
            chunk = _generic_linear_chunk(grid_values, yi, yt, xi, xt)
        result[row_start:row_end, :] = chunk
        invalid_rows = lat_oob[row_start:row_end]
        if invalid_rows.any():
            result[row_start:row_end, :][invalid_rows, :] = np.nan
        if lon_oob.any():
            result[row_start:row_end, :][:, lon_oob] = np.nan
    return result
