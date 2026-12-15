"""cfg.verif_mode is accepted in any case; a typo raises instead of silently picking qualitative."""

import pytest
import pandas as pd

import Main.processors as P
from Main.config import cfg


def _run_get_verif(monkeypatch):
    merged = pd.DataFrame({
        'LON': [130.0], 'LAT': [-2.0],
        'index_forecast': [1], 'index_analysis': [1], 'exact_index': [1],
        'CH_category_forecast': [1], 'CH_category_analysis': [1], 'exact_match': [1],
    })
    monkeypatch.setattr(P, 'arrange_table', lambda: (None, None, merged))
    monkeypatch.setattr(P, '_info', lambda: (2026, 1, 1, 2025, 12, 1, 'wilayah'))
    monkeypatch.setattr(P, 'get_basemap', lambda wilayah: {'crs': 'EPSG:4326', 'shp_main': object()})
    monkeypatch.setattr(P, 'clip_points_to_region', lambda gdf, basemaps: gdf)
    monkeypatch.setattr(P, 'calculate_metrics', lambda *args: (1.0, 0.5, 0.25))
    captured = {}

    def draw_map(df, value, jenis, color, levels, info, decorate=None, dpi=200):
        captured.update(value=value, jenis=jenis, decorate=decorate)
        return {'fig': object()}

    monkeypatch.setattr(P, 'draw_map', draw_map)
    monkeypatch.setattr(cfg, 'png_only', True)
    return P.get_verif(), captured


@pytest.mark.parametrize('raw, expected', [
    ('kuantitatif', 'kuantitatif'),
    ('Kuantitatif', 'kuantitatif'),
    (' KUANTITATIF ', 'kuantitatif'),
    ('kualitatif', 'kualitatif'),
    ('Kualitatif', 'kualitatif'),
])
def test_verification_mode_normalized(monkeypatch, raw, expected):
    monkeypatch.setattr(cfg, 'verif_mode', raw)
    _, captured = _run_get_verif(monkeypatch)
    assert captured['jenis'] == ('VERquan' if expected == 'kuantitatif' else 'VERqual')


@pytest.mark.parametrize('raw', ['kuantitativ', '', None])
def test_verification_mode_typo_raises(monkeypatch, raw):
    monkeypatch.setattr(cfg, 'verif_mode', raw)
    with pytest.raises(ValueError, match='verif_mode'):
        P.get_verif()
