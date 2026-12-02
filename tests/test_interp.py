import numpy as np
import pytest
from scipy.interpolate import RegularGridInterpolator

from Main.map_creation import _interpolate_grid


def _grid_points(nx=9, ny=7, seed=0, step=0.05):
    """Points on a regular grid (as the ECMWF files are), flattened like a DataFrame."""
    rng = np.random.default_rng(seed)
    ux, uy = 130 + step * np.arange(nx), -2 + step * np.arange(ny)
    g = rng.uniform(0, 600, (ny, nx))
    g[2, 3] = 0.0                                    # dry cell next to wet ones
    g[4, 5] = 900.0                                  # a spike
    X, Y = np.meshgrid(ux, uy)
    return ux, uy, g, X.ravel(), Y.ravel(), g.ravel().copy()


def test_matches_scipy_pchip():
    ux, uy, g, lon, lat, val = _grid_points()
    x, y = np.linspace(ux[0], ux[-1], 41), np.linspace(uy[0], uy[-1], 29)
    got = _interpolate_grid(lon, lat, val, x, y)
    Y, X = np.meshgrid(y, x, indexing="ij")
    want = RegularGridInterpolator((uy, ux), g, method="pchip")(np.column_stack([Y.ravel(), X.ravel()]))
    np.testing.assert_allclose(got, want.reshape(Y.shape), rtol=1e-5, atol=1e-3)


def test_stays_inside_each_cell_and_exact_on_points():
    ux, uy, g, lon, lat, val = _grid_points(nx=12, ny=10, seed=1)
    x, y = np.linspace(ux[0], ux[-1], 111), np.linspace(uy[0], uy[-1], 91)
    got = _interpolate_grid(lon, lat, val, x, y)
    # every pixel lies within the four grid values around it: no negative rain, no prob > 100
    i = np.clip(np.searchsorted(uy, y, side="right") - 1, 0, len(uy) - 2)
    j = np.clip(np.searchsorted(ux, x, side="right") - 1, 0, len(ux) - 2)
    corners = np.stack([g[i][:, j], g[i + 1][:, j], g[i][:, j + 1], g[i + 1][:, j + 1]])
    assert (got >= corners.min(0) - 1e-3).all() and (got <= corners.max(0) + 1e-3).all()
    assert got.min() >= 0
    # a pixel on a point keeps its value exactly, even on a bin edge
    val[:] = 100.0
    val[0] = 50.0
    on = _interpolate_grid(lon, lat, val, ux, uy)
    assert on[0, 0] == 50.0 and on[3, 4] == 100.0


def test_discrete_takes_nearest_code():
    lon = np.array([0.0, 1.0, 0.0, 1.0])
    lat = np.array([0.0, 0.0, 1.0, 1.0])
    val = np.array([1.0, 2.0, 3.0, 4.0])
    got = _interpolate_grid(lon, lat, val, np.array([0.1, 0.4, 0.9]), np.array([0.2, 0.8]), discrete=True)
    np.testing.assert_array_equal(got, [[1, 1, 2], [3, 3, 4]])


def test_discrete_matches_scipy_nearest_on_uneven_axes_and_ties():
    ux = np.array([0.0, 0.05, 0.25, 0.30])            # a skipped stretch makes the axis uneven
    uy = np.array([-0.25, -0.05, 0.0])
    g = np.arange(12.0).reshape(3, 4)
    X, Y = np.meshgrid(ux, uy)
    x = np.concatenate([np.linspace(-0.1, 0.4, 51), [0.025, 0.15, 0.275]])   # midpoints too
    y = np.concatenate([np.linspace(-0.3, 0.1, 41), [-0.15, -0.025]])
    got = _interpolate_grid(X.ravel(), Y.ravel(), g.ravel(), x, y, discrete=True)
    Yq, Xq = np.meshgrid(np.clip(y, uy[0], uy[-1]), np.clip(x, ux[0], ux[-1]), indexing="ij")
    want = RegularGridInterpolator((uy, ux), g, method="nearest")(np.column_stack([Yq.ravel(), Xq.ravel()]))
    np.testing.assert_array_equal(got, want.reshape(Yq.shape))


def test_discrete_row_without_values_is_filled_not_dropped():
    lon, lat = np.zeros(3), np.array([0.0, 0.05, 0.10])
    val = np.array([1.0, np.nan, 2.0])               # the middle row has no value
    got = _interpolate_grid(lon, lat, val, np.array([0.0]), np.array([0.04, 0.06]), discrete=True)
    assert got[0, 0] == got[1, 0]                    # both pixels fall in the filled middle row


def test_gaps_nan_points_and_edges():
    ux, uy, g, lon, lat, val = _grid_points()
    val[:9] = np.nan                                  # a sea row: filled from the nearest land cell
    lon[20] = np.nan                                  # a point without coordinates is left out
    keep = ~((lat == uy[3]) & (lon < ux[4]))          # part of a row missing from the file
    got = _interpolate_grid(lon[keep], lat[keep], val[keep], np.linspace(129.9, 130.5, 30),
                            np.linspace(-2.1, -1.6, 20))
    assert np.isfinite(got).all()
    # pixels past the outermost points take the edge value
    assert got[0, 0] == pytest.approx(g[1, 0], rel=1e-6)


def test_single_row_or_column():
    lon, lat, val = np.array([0.0, 1.0, 2.0]), np.zeros(3), np.array([0.0, 10.0, 0.0])
    got = _interpolate_grid(lon, lat, val, np.linspace(0, 2, 5), np.array([-0.5, 0.0, 0.5]))
    assert got.shape == (3, 5) and (got[0] == got[2]).all()
    assert got.min() >= 0 and got.max() <= 10
