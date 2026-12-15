"""Verification skill scores (utils.calculate_metrics) and how undefined ones are shown."""

import numpy as np
import pandas as pd
import pytest

from Main import narasi
from Main import processors
from Main.config import cfg
from Main.utils import calculate_metrics, cohen_kappa

CATS = [1, 2, 3, 4]  # kualitatif


def _metrics(forecast, observed, cats=CATS):
    f, o = pd.Series(forecast), pd.Series(observed)
    ct = pd.crosstab(f, o, dropna=False, margins=True)  # same build as processors.get_verif
    ct = ct.reindex(index=cats + ['All'], columns=cats + ['All'], fill_value=0)
    return calculate_metrics(f, o, ct)


def _reference(forecast, observed, cats=CATS):
    """HSS and PSS from the joint table p[f, o], written independently (Wilks)."""
    k = len(cats)
    p = np.zeros((k, k))
    for f, o in zip(forecast, observed):
        p[cats.index(f), cats.index(o)] += 1
    p /= p.sum()
    pf, po = p.sum(axis=1), p.sum(axis=0)
    pc, e = np.trace(p), pf @ po
    return (pc - e) / (1 - e), (pc - e) / (1 - po @ po)


def test_defined_scores_match_reference():
    f = [1, 2, 2, 3, 4, 1, 2, 3]
    o = [1, 2, 3, 3, 4, 2, 2, 1]
    acc, hss, pss = _metrics(f, o)
    ref_hss, ref_pss = _reference(f, o)
    assert acc == pytest.approx(5 / 8)
    assert hss == pytest.approx(ref_hss)
    assert pss == pytest.approx(ref_pss)


def test_observations_in_one_category_pss_undefined():
    acc, hss, pss = _metrics([1, 2, 2, 3], [2, 2, 2, 2])
    assert pss is None
    assert hss == pytest.approx(0.0)  # defined: (PC - E) / (1 - E) with E = PC
    assert acc == pytest.approx(0.5)


def test_forecast_and_observations_in_same_one_category_both_undefined():
    acc, hss, pss = _metrics([2, 2, 2], [2, 2, 2])
    assert (acc, hss, pss) == (1.0, None, None)
    assert cohen_kappa([3, 3], [3, 3]) is None


def test_forecast_in_one_category_scores_defined():
    _, hss, pss = _metrics([2, 2, 2, 2], [1, 2, 3, 2])
    assert hss == pytest.approx(0.0) and pss == pytest.approx(0.0)


@pytest.mark.parametrize(('hss', 'pss', 'expected'), [
    (None, 0.123, ('HSS: -', 'PSS: 12%')),
    (0.0, None, ('HSS: 0%', 'PSS: -')),
])
def test_map_text_through_verification_map(monkeypatch, hss, pss, expected):
    merged = pd.DataFrame({
        'LON': [130.0], 'LAT': [-2.0],
        'index_forecast': [1], 'index_analysis': [1],
    })
    monkeypatch.setattr(cfg, 'verif_mode', 'kuantitatif')
    monkeypatch.setattr(cfg, 'png_only', True)
    monkeypatch.setattr(processors, 'arrange_table', lambda: (None, None, merged))
    monkeypatch.setattr(processors, '_info', lambda: (2026, 1, 1, 2025, 12, 1, 'wilayah'))
    monkeypatch.setattr(processors, 'get_basemap', lambda wilayah: {'crs': 'EPSG:4326', 'shp_main': object()})
    monkeypatch.setattr(processors, 'clip_points_to_region', lambda gdf, basemaps: gdf)
    monkeypatch.setattr(processors, 'calculate_metrics', lambda *args: (0.5, hss, pss))
    texts = []

    class Axes:
        def get_xlim(self):
            return (0, 100)

        def get_ylim(self):
            return (0, 100)

        def text(self, x, y, text, **kwargs):
            texts.append(text)

        def add_patch(self, patch):
            pass

    def draw_map(df, value, jenis, color, levels, info, decorate=None, dpi=200):
        decorate(object(), Axes())
        return {'fig': object()}

    monkeypatch.setattr(processors, 'draw_map', draw_map)
    processors.get_verif()
    assert tuple(text for text in texts if text.startswith(('HSS:', 'PSS:'))) == expected


def _md(hss, pss):
    counts = {'Sesuai': 1, 'total': 1}
    return {
        'peta': 'Verifikasi', 'tipe': 'Curah Hujan', 'skala': 'Bulanan',
        'year': 2026, 'month': 9, 'nama_wilayah': 'Kabupaten SORONG',
        'province_data': {'PAPUA BARAT': counts},
        'kabupaten_data': {'SORONG': counts},
        'accuracy': 0.5, 'hss': hss, 'pss': pss,
    }


def test_narration_undefined_scores():
    assert narasi.get_analysis(_md(0.0, None), use_llm=False).endswith(
        "Akurasi keseluruhan (PC) mencapai 50.00%, HSS sebesar 0.00%, sedangkan PSS tidak "
        "dapat dihitung karena seluruh titik observasi berada dalam satu kategori.")
    text = narasi.get_analysis(_md(None, None), use_llm=False)
    assert "HSS dan PSS tidak dapat dihitung" in text and 'nan' not in text
    assert narasi.get_analysis(_md(0.1, 0.2), use_llm=False).endswith(
        "HSS sebesar 10.00%, dan PSS sebesar 20.00%.")
