from pathlib import Path

import matplotlib.pyplot as plt
from PIL import Image
import pytest

import Main.run as run
from Main.config import cfg


def entry(code="PCH", **overrides):
    value = {
        "code": code, "role": "prakiraan", "skala": "Bulanan", "year": 2026,
        "month": 1, "dasarian": None, "year_ver": 2025, "month_ver": 12,
        "dasarian_ver": 3, "version_day": 1, "file": "input", "opsi": {},
    }
    value.update(overrides)
    return value


def fake_execute(monkeypatch, *, omit_word=False):
    observed = []

    def execute(peta, tipe, skala, month):
        observed.append((peta, tipe, skala, month, cfg.file_prakiraan,
                         cfg.file_analisis, cfg.file_hth, cfg.create_word,
                         cfg.export_csv, cfg.kolom, cfg.kolom_pembanding,
                         cfg.nama_stasiun, cfg.wilayah))
        if cfg.export_csv:
            keys = run.PROB_KEYS if peta == "Probabilistik" else ("",)
            for key in keys:
                suffix = f"_{key}" if key else ""
                Path(cfg.output_dir, f"generated{suffix}.csv").write_text("x,y\n1,2\n")
        if cfg.create_word and not omit_word:
            Path(cfg.output_dir, "report.docx").write_bytes(b"docx")
        if peta == "Probabilistik" and cfg.png_only:
            return {f"result_{key}": {"image": Image.new("RGBA", (2, 2))}
                    for key in run.PROB_KEYS}
        return {"image": Image.new("RGBA", (2, 2))}

    monkeypatch.setattr(run, "execute", execute)
    return observed


def test_expected_outputs_counts_and_order():
    assert run.expected_outputs(entry()) == ["png"]
    assert run.expected_outputs(entry(opsi={"csv": True, "word": True})) == ["png", "csv", "word"]
    assert run.expected_outputs(entry("PROB", opsi={"png": True})) == [
        f"png:{key}" for key in run.PROB_KEYS
    ]
    assert run.expected_outputs(entry("PROB", opsi={"csv": True})) == [
        "png", *(f"csv:{key}" for key in run.PROB_KEYS)
    ]


def test_run_returns_all_six_probabilistic_pngs(monkeypatch, tmp_path):
    fake_execute(monkeypatch)
    name, files, _ = run.create_map(entry("PROB", opsi={"png": True}), {"input": "forecast.csv"},
                                    ["Papua Barat"], [], tmp_path)
    assert name.startswith("Probabilistik Curah Hujan")
    assert len(files) == 6
    assert {Path(path).name for path in files} == {
        f"Peta {name} ({key}).png" for key in run.PROB_KEYS
    }
    assert all(Path(path).is_file() for path in files)
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_file()) == sorted(Path(p).name for p in files)


def test_duplicate_names_use_version_then_number(monkeypatch, tmp_path):
    fake_execute(monkeypatch)
    item = entry()
    paths = {"input": "forecast.csv"}
    first, _, _ = run.create_map(item, paths, "Papua Barat", None, tmp_path)
    second, _, _ = run.create_map(item, paths, "Papua Barat", None, tmp_path, taken=(first,))
    third, _, _ = run.create_map(item, paths, "Papua Barat", None, tmp_path, taken=(first, second))
    assert second == f"{first} (versi 1 Desember 2025)"
    assert third == f"{second} (2)"


def test_word_failure_surfaces_after_png_is_saved(monkeypatch, tmp_path):
    fake_execute(monkeypatch, omit_word=True)
    with pytest.raises(run.MissingOutputs) as caught:
        run.create_map(entry(opsi={"word": True}), {"input": "forecast.csv"}, ["Papua Barat"], [], tmp_path)
    error = caught.value
    assert error.missing == [("word", "", "Word not produced; see the message printed by word.arrange_word")]
    assert len(error.files) == 1 and error.files[0].endswith(".png")
    assert Path(error.files[0]).is_file()
    assert error.name
    assert error.seconds >= 0


def test_cfg_is_reset_between_runs_and_roles_are_routed(monkeypatch, tmp_path):
    observed = fake_execute(monkeypatch)
    first = entry(opsi={"csv": True, "word": True}, kolom="CH", kolom_pembanding="ACH")
    run.create_map(first, {"input": "forecast.csv"}, ["Papua Barat"], [], tmp_path)
    second = entry(role="analisis", opsi={})
    run.create_map(second, {"input": "analysis.csv"}, ["Papua Barat"], [], tmp_path)
    assert observed[0][4:7] == ("forecast.csv", None, None)
    assert observed[1][4:7] == (None, "analysis.csv", None)
    assert observed[1][7:11] == (False, False, None, None)
    with pytest.raises(ValueError, match="entry.role"):
        run.create_map(entry(role=None), {}, ["Papua Barat"], [], tmp_path)


@pytest.mark.parametrize("item", [
    entry(opsi={"mystery": True}),
    entry(opsi={"word": True, "png": True}),
    entry("BIAS", role=None, opsi={"word": True}),
])
def test_invalid_options_fail_before_execute(monkeypatch, tmp_path, item):
    called = []
    monkeypatch.setattr(run, "execute", lambda *args: called.append(args))
    with pytest.raises(ValueError):
        run.create_map(item, {}, ["Papua Barat"], [], tmp_path)
    assert called == []


def test_region_string_and_list_normalize_equally(monkeypatch, tmp_path):
    fake_execute(monkeypatch)
    region = lambda: (cfg.wilayah, list(cfg.provinsi), list(cfg.kabupaten))
    run.create_map(entry(), {"input": "forecast.csv"}, " Papua Barat, Papua Barat Daya ", [], tmp_path)
    first = region()
    run.create_map(entry(), {"input": "forecast.csv"}, ["Papua Barat", "Papua Barat Daya"], None, tmp_path)
    assert region() == first == (None, ["Papua Barat", "Papua Barat Daya"], [])
    with pytest.raises(ValueError, match="at least one"):
        run.create_map(entry(), {}, None, " , ", tmp_path)


def test_stations_default_is_captured_when_run_module_imports(monkeypatch, tmp_path):
    observed = fake_execute(monkeypatch)
    original = cfg.nama_stasiun
    try:
        cfg.nama_stasiun = "mutated after import"
        run.create_map(entry(), {}, ["Papua Barat"], [], tmp_path)
    finally:
        cfg.nama_stasiun = original
    assert observed[-1][-2] == "Stasiun Klimatologi Papua Barat"


def test_figures_and_images_close_after_success_and_execute_failure(monkeypatch, tmp_path):
    closed = []
    original_close = Image.Image.close

    def track_close(image):
        closed.append(image)
        return original_close(image)

    monkeypatch.setattr(Image.Image, "close", track_close)
    image = Image.new("RGBA", (2, 2))
    fig, _ = plt.subplots()
    monkeypatch.setattr(run, "execute", lambda *args: {"image": image, "fig": fig})
    run.create_map(entry(), {}, ["Papua Barat"], [], tmp_path)
    assert image in closed
    assert not plt.fignum_exists(fig.number)

    caller_fig, _ = plt.subplots()
    leaked_figures = []
    def fail(*args):
        leaked_figures.append(plt.subplots()[0])
        raise RuntimeError("execute failed")
    monkeypatch.setattr(run, "execute", fail)
    with pytest.raises(RuntimeError, match="execute failed"):
        run.create_map(entry(), {}, ["Papua Barat"], [], tmp_path)
    assert not plt.fignum_exists(leaked_figures[0].number)
    assert plt.fignum_exists(caller_fig.number)
