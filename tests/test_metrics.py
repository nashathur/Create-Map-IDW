"""Verification skill scores (utils.calculate_metrics) and how undefined ones are shown."""

import numpy as np
import pandas as pd
import pytest

from Main import narasi
from Main.processors import _score_text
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


def test_map_text():
    assert _score_text(None) == '-'
    assert _score_text(0.123) == '12%'
    assert _score_text(0.0) == '0%'


def _md(hss, pss):
    return {'peta': 'Verifikasi', 'accuracy': 0.5, 'hss': hss, 'pss': pss}


def test_narration_undefined_scores():
    assert narasi._metrics_sentence(_md(0.0, None)) == (
        "Akurasi keseluruhan (PC) mencapai 50.00%, HSS sebesar 0.00%, sedangkan PSS tidak "
        "dapat dihitung karena seluruh titik observasi berada dalam satu kategori.")
    text = narasi._metrics_sentence(_md(None, None))
    assert "HSS dan PSS tidak dapat dihitung" in text and 'nan' not in text
    assert narasi._metrics_sentence(_md(0.1, 0.2)).endswith("HSS sebesar 10.00%, dan PSS sebesar 20.00%.")
