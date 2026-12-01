import numpy as np
import pytest
from scipy.interpolate import RegularGridInterpolator

from Main.interp import clear_interp_cache, interpolate_regular_grid


def rgi_reference(lat, lon, values, y, x, method):
    interp = RegularGridInterpolator(
        (lat, lon), values, method=method, bounds_error=False, fill_value=np.nan
    )
    lat2d, lon2d = np.meshgrid(y, x, indexing="ij")
    return interp(np.column_stack((lat2d.ravel(), lon2d.ravel()))).reshape(lat2d.shape)


def assert_same(lat, lon, values, y, x, method):
    expected = rgi_reference(lat, lon, values, y, x, method)
    actual = interpolate_regular_grid(lat, lon, values, y, x, method)
    assert actual.shape == expected.shape
    assert actual.dtype == expected.dtype
    assert np.array_equal(actual, expected, equal_nan=True)


@pytest.mark.parametrize("method", ["linear", "nearest"])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_random_irregular_axes(method, dtype):
    rng = np.random.default_rng(90210)
    lat = np.cumsum(rng.uniform(.2, 1.5, 7))
    lon = np.cumsum(rng.uniform(.1, 2.0, 9))
    values = rng.normal(size=(len(lat), len(lon))).astype(dtype)
    y = np.linspace(lat[0] - .1, lat[-1] + .1, 43)
    x = np.linspace(lon[0] - .1, lon[-1] + .1, 51)
    assert_same(lat, lon, values, y, x, method)


@pytest.mark.parametrize("method", ["linear", "nearest"])
def test_nodes_midpoints_edges_and_outside(method):
    lat = np.array([-2., -.3, 1.4])
    lon = np.array([10., 10.7, 13.])
    values = np.array([[0., 100., 300.], [500., 100., 0.], [300., 500., 100.]], dtype=np.float32)
    y = np.array([-2., -1.15, -.3, .55, 1.4, -2.0001, 1.4001, -8.])
    x = np.array([10., 10.35, 10.7, 11.85, 13., 9.9999, 13.0001, 30.])
    assert_same(lat, lon, values, y, x, method)
    actual = interpolate_regular_grid(lat, lon, values, y, x, method)
    assert np.isnan(actual[-1]).all()
    assert np.isnan(actual[:, -1]).all()


@pytest.mark.parametrize("method", ["linear", "nearest"])
def test_category_values_and_interpolated_boundaries(method):
    lat = np.array([0., 2.])
    lon = np.array([0., 2.])
    # The affine plane gives 0, 100, 300, and 500 at selected query points.
    values = np.array([[0., 200.], [300., 500.]], dtype=np.float64)
    y = np.array([0., 2 / 3, 2.])
    x = np.array([0., 1., 2.])
    assert_same(lat, lon, values, y, x, method)


@pytest.mark.parametrize("method", ["linear", "nearest"])
def test_two_node_axis_and_single_row_query(method):
    lat = np.array([-1., 1.])
    lon = np.array([20., 21., 24.])
    values = np.arange(6, dtype=np.float32).reshape(2, 3)
    assert_same(lat, lon, values, np.array([0.]), np.array([20., 20.5, 22.5]), method)


@pytest.mark.parametrize("method", ["linear", "nearest"])
def test_singleton_axis_matches_rgi(method):
    lat = np.array([0.])
    lon = np.array([20., 21.])
    values = np.array([[5., 10.]], dtype=np.float32)
    assert_same(lat, lon, values, np.array([-1., 0., 1.]), np.array([20., 20.5]), method)


@pytest.mark.parametrize("method", ["linear", "nearest"])
def test_realistic_geographic_grid(method):
    lat = np.round(np.arange(-4.5, .0001, .05), 10)
    lon = np.round(np.arange(129., 136.0001, .05), 10)
    rng = np.random.default_rng(81)
    values = rng.uniform(0, 700, size=(len(lat), len(lon))).astype(np.float32)
    step = .0021648361216
    y = np.arange(-4.3, .9 + step / 2, step)
    x = np.arange(129.3, 135.3 + step / 2, step)
    assert_same(lat, lon, values, y, x, method)


def test_cache_repeat_and_clear():
    lat = np.array([0., 1.])
    lon = np.array([0., 1.])
    values = np.array([[0., 100.], [300., 500.]], dtype=np.float32)
    y, x = np.array([.1, .5]), np.array([.2, .5, .9])
    clear_interp_cache()
    first = interpolate_regular_grid(lat, lon, values, y, x, "linear")
    second = interpolate_regular_grid(lat, lon, values, y, x, "linear")
    assert np.array_equal(first, second, equal_nan=True)
    from Main import interp
    assert len(interp._interp_cache) == 1
    clear_interp_cache()
    assert len(interp._interp_cache) == 0


def test_other_methods_fall_back_to_rgi():
    lat = np.array([0., 1., 2., 3.])
    lon = np.array([0., 1., 2., 3.])
    values = np.arange(16., dtype=np.float32).reshape(4, 4)
    assert_same(lat, lon, values, np.array([.3, 1.7]), np.array([.2, 2.1]), "cubic")


def _old_interpolate_regular_grid(lon_pts, lat_pts, values, x_grid, y_grid, method):
    """The pre-wave-4 body of map_creation._interpolate_regular_grid."""
    from scipy.ndimage import distance_transform_edt
    unique_lon = np.sort(np.unique(lon_pts))
    unique_lat = np.sort(np.unique(lat_pts))
    grid_values = np.full((len(unique_lat), len(unique_lon)), np.nan, dtype=np.float32)
    grid_values[np.searchsorted(unique_lat, lat_pts), np.searchsorted(unique_lon, lon_pts)] = values
    mask = np.isnan(grid_values)
    if mask.any():
        ind = distance_transform_edt(mask, return_distances=False, return_indices=True)
        grid_values = grid_values[tuple(ind)]
    return rgi_reference(unique_lat, unique_lon, grid_values, y_grid, x_grid, method)


@pytest.mark.parametrize("method", ["linear", "nearest", "cubic"])
def test_wired_function_matches_old_body(method):
    from Main.map_creation import _interpolate_regular_grid
    rng = np.random.default_rng(7)
    lat_axis = np.round(np.arange(-4.5, -.95, .25), 2)
    lon_axis = np.round(np.arange(130., 134.01, .25), 2)
    lat2d, lon2d = np.meshgrid(lat_axis, lon_axis, indexing="ij")
    keep = rng.random(lat2d.shape) > .3  # holes, so the nearest fill runs
    lat_pts, lon_pts = lat2d[keep], lon2d[keep]
    values = rng.uniform(0, 700, lat_pts.size).astype(np.float32)
    values[:5] = np.nan  # missing station values are filled too
    step = .0021648361216
    x = np.linspace(129.9, 129.9 + 1900 * step, 1901)
    y = np.linspace(-4.6, -4.6 + 1700 * step, 1701)
    clear_interp_cache()
    expected = _old_interpolate_regular_grid(lon_pts, lat_pts, values, x, y, method)
    actual = _interpolate_regular_grid(lon_pts, lat_pts, values, x, y, method=method)
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    assert np.array_equal(actual, expected, equal_nan=True)


def test_clear_spatial_cache_clears_interp_cache():
    from Main import interp
    from Main.map_creation import clear_spatial_cache
    test_cache_repeat_and_clear()  # leaves the cache empty; fill it once more
    interpolate_regular_grid(np.array([0., 1.]), np.array([0., 1.]), np.ones((2, 2)),
                             np.array([.5]), np.array([.5]), "linear")
    assert interp._interp_cache
    clear_spatial_cache()
    assert not interp._interp_cache
