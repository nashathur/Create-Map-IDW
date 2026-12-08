"""Bias draws depth only through draw_map (cfg.hgt), never in its own callback."""
import pandas as pd

import Main.map_creation as map_creation
import Main.processors as processors
from Main.config import cfg


def test_bias_decorate_does_not_draw_depth(monkeypatch):
    merged = pd.DataFrame({"LON": [1.0], "LAT": [2.0], "VAL": [10.0], "CH": [4.0]})
    monkeypatch.setattr(processors, "arrange_table", lambda: (None, None, merged))
    monkeypatch.setattr(cfg, "hgt", False)
    monkeypatch.setattr(cfg, "wilayah", None)
    monkeypatch.setattr(cfg, "provinsi", "Papua Barat")
    monkeypatch.setattr(cfg, "kabupaten", None)
    monkeypatch.setattr(cfg, "kolom", None)
    monkeypatch.setattr(cfg, "kolom_pembanding", None)

    depth_calls, messages = [], []
    record = lambda ax, *a, **k: depth_calls.append(ax)
    monkeypatch.setattr(map_creation, "show_hgt", record)
    monkeypatch.setattr(processors, "show_hgt", record, raising=False)
    monkeypatch.setattr(processors, "status_update", messages.append)

    def fake_draw_map(df, value, jenis, color, levels, info, decorate=None, dpi=200):
        assert jenis == "BIAS" and value == "bias"
        decorate(object(), object())
        return {"fig": object()}

    monkeypatch.setattr(processors, "draw_map", fake_draw_map)
    monkeypatch.setattr(processors.plt, "close", lambda fig: None)

    processors.bias_map()

    assert depth_calls == []
    assert "Saving bias map" in messages
    assert "Loading ocean depth layer" not in messages
