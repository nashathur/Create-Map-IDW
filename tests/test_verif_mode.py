"""cfg.verif_mode is accepted in any case; a typo raises instead of silently picking qualitative."""

import pytest

import Main.processors as P
from Main.config import cfg


@pytest.mark.parametrize('raw, expected', [
    ('kuantitatif', 'kuantitatif'),
    ('Kuantitatif', 'kuantitatif'),
    (' KUANTITATIF ', 'kuantitatif'),
    ('kualitatif', 'kualitatif'),
    ('Kualitatif', 'kualitatif'),
])
def test_verif_mode_normalized(monkeypatch, raw, expected):
    monkeypatch.setattr(cfg, 'verif_mode', raw)
    assert P._verif_mode() == expected


@pytest.mark.parametrize('raw', ['kuantitativ', '', None])
def test_verif_mode_typo_raises(monkeypatch, raw):
    monkeypatch.setattr(cfg, 'verif_mode', raw)
    with pytest.raises(ValueError, match='verif_mode'):
        P._verif_mode()
