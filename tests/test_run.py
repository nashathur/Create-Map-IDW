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
    name, files, _ = run.run_entry(entry("PROB", opsi={"png": True}), {"input": "forecast.csv"},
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
    first, _, _ = run.run_entry(item, paths, "Papua Barat", None, tmp_path)
    second, _, _ = run.run_entry(item, paths, "Papua Barat", None, tmp_path, taken=(first,))
    third, _, _ = run.run_entry(item, paths, "Papua Barat", None, tmp_path, taken=(first, second))
    assert second == f"{first} (versi 1 Desember 2025)"
    assert third == f"{second} (2)"


def test_word_failure_surfaces_after_png_is_saved(monkeypatch, tmp_path):
    fake_execute(monkeypatch, omit_word=True)
    with pytest.raises(run.MissingOutputs) as caught:
        run.run_entry(entry(opsi={"word": True}), {"input": "forecast.csv"}, ["Papua Barat"], [], tmp_path)
    error = caught.value
    assert error.missing == [("word", "", "Word not produced; see the message printed by word.arrange_word")]
    assert len(error.files) == 1 and error.files[0].endswith(".png")
    assert Path(error.files[0]).is_file()
    assert error.name
    assert error.seconds >= 0


def test_cfg_is_reset_between_runs_and_roles_are_routed(monkeypatch, tmp_path):
    observed = fake_execute(monkeypatch)
    first = entry(opsi={"csv": True, "word": True}, kolom="CH", kolom_pembanding="ACH")
    run.run_entry(first, {"input": "forecast.csv"}, ["Papua Barat"], [], tmp_path)
    second = entry(role="analisis", opsi={})
    run.run_entry(second, {"input": "analysis.csv"}, ["Papua Barat"], [], tmp_path)
    assert observed[0][4:7] == ("forecast.csv", None, None)
    assert observed[1][4:7] == (None, "analysis.csv", None)
    assert observed[1][7:11] == (False, False, None, None)
    with pytest.raises(ValueError, match="entry.role"):
        run.run_entry(entry(role=None), {}, ["Papua Barat"], [], tmp_path)


@pytest.mark.parametrize("item", [
    entry(opsi={"mystery": True}),
    entry(opsi={"word": True, "png": True}),
    entry("BIAS", role=None, opsi={"word": True}),
])
def test_invalid_options_fail_before_execute(monkeypatch, tmp_path, item):
    called = []
    monkeypatch.setattr(run, "execute", lambda *args: called.append(args))
    with pytest.raises(ValueError):
        run.run_entry(item, {}, ["Papua Barat"], [], tmp_path)
    assert called == []


def test_region_string_and_list_normalize_equally(monkeypatch, tmp_path):
    fake_execute(monkeypatch)
    region = lambda: (cfg.wilayah, list(cfg.provinsi), list(cfg.kabupaten))
    run.run_entry(entry(), {"input": "forecast.csv"}, " Papua Barat, Papua Barat Daya ", [], tmp_path)
    first = region()
    run.run_entry(entry(), {"input": "forecast.csv"}, ["Papua Barat", "Papua Barat Daya"], None, tmp_path)
    assert region() == first == (None, ["Papua Barat", "Papua Barat Daya"], [])
    with pytest.raises(ValueError, match="at least one"):
        run.run_entry(entry(), {}, None, " , ", tmp_path)


def test_stations_default_is_captured_when_run_module_imports(monkeypatch, tmp_path):
    observed = fake_execute(monkeypatch)
    original = cfg.nama_stasiun
    try:
        cfg.nama_stasiun = "mutated after import"
        run.run_entry(entry(), {}, ["Papua Barat"], [], tmp_path)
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
    run.run_entry(entry(), {}, ["Papua Barat"], [], tmp_path)
    assert image in closed
    assert not plt.fignum_exists(fig.number)

    caller_fig, _ = plt.subplots()
    leaked_figures = []
    def fail(*args):
        leaked_figures.append(plt.subplots()[0])
        raise RuntimeError("execute failed")
    monkeypatch.setattr(run, "execute", fail)
    with pytest.raises(RuntimeError, match="execute failed"):
        run.run_entry(entry(), {}, ["Papua Barat"], [], tmp_path)
    assert not plt.fignum_exists(leaked_figures[0].number)
    assert plt.fignum_exists(caller_fig.number)


def test_run_entry_settings_scoped_to_the_call(monkeypatch, tmp_path):
    """run_entry hides the CSV path line, writes to a temporary folder and skips
    the upload prompt only during the call, also on failure, so a later direct
    execute() in the same kernel uploads, writes and prints as usual."""
    monkeypatch.setattr(cfg, "output_is_final", True)
    monkeypatch.setattr(cfg, "output_dir", None)
    monkeypatch.setattr(cfg, "ask_upload", True)
    seen = []
    monkeypatch.setattr(run, "execute", lambda *args: seen.append(
        (cfg.output_is_final, cfg.output_dir is not None, cfg.ask_upload)) or {})
    with pytest.raises(run.MissingOutputs):
        run.run_entry(entry(), {}, ["Papua Barat"], [], tmp_path)
    assert seen == [(False, True, False)]
    assert (cfg.output_is_final, cfg.output_dir, cfg.ask_upload) == (True, None, True)

    def fail(*args):
        raise RuntimeError("execute failed")
    monkeypatch.setattr(run, "execute", fail)
    with pytest.raises(RuntimeError, match="execute failed"):
        run.run_entry(entry(), {}, ["Papua Barat"], [], tmp_path)
    assert (cfg.output_is_final, cfg.output_dir, cfg.ask_upload) == (True, None, True)


# ---- create_map(): the notebook's one call ----

def _plain_run(monkeypatch, tmp_path, *, upload=None):
    """Stub the region check, the upload prompt and run_entry; record what they got."""
    import Main.static as static
    import Main.upload as upload_module
    calls = {"entries": [], "uploads": 0}
    monkeypatch.setattr(static, "resolve_region", lambda provinsi, kabupaten: calls.setdefault(
        "region", (provinsi, kabupaten)))

    def fake_upload():
        calls["uploads"] += 1
        cfg.file_prakiraan, cfg.file_analisis, cfg.file_hth = upload or (None, None, None)
    monkeypatch.setattr(upload_module, "upload_files", fake_upload)

    def fake_run_entry(item, paths, provinsi, kabupaten, out_dir, taken=()):
        calls["entries"].append((item, paths, provinsi, kabupaten))
        made = Path(out_dir, "Peta.png")
        made.parent.mkdir(parents=True, exist_ok=True)
        made.write_bytes(b"png")
        return "Peta", [str(made)], 0.0
    monkeypatch.setattr(run, "run_entry", fake_run_entry)
    return calls


def test_create_map_verifikasi_dasarian_from_given_files(monkeypatch, tmp_path):
    calls = _plain_run(monkeypatch, tmp_path)
    forecast = _csv(tmp_path / "f.csv", "LON,LAT,CH")
    analysis = _csv(tmp_path / "a.csv", "LON,LAT,CH")
    files = run.create_map('Verifikasi', 'Curah Hujan', 'Dasarian', provinsi='Papua Barat',
                           year=2026, month=11, dasarian=3, year_ver=2026, month_ver=12,
                           dasarian_ver=1, create_word=True, verif_mode='Kualitatif',
                           file_prakiraan=forecast, file_analisis=analysis, out_dir=tmp_path / "out")
    assert calls["uploads"] == 0
    [(item, paths, provinsi, kabupaten)] = calls["entries"]
    assert (item["code"], item["skala"], item["year"], item["month"], item["dasarian"]) == (
        "VER", "Dasarian", 2026, 11, 3)
    assert (item["year_ver"], item["month_ver"], item["dasarian_ver"]) == (2026, 12, 1)
    assert (item["role"], item["file"], item["file_pembanding"]) == (None, "prakiraan", "analisis")
    assert paths == {"prakiraan": str(Path(forecast).resolve()), "analisis": str(Path(analysis).resolve())}
    assert item["opsi"] == {"png": False, "laut": True, "word": True, "csv": False,
                            "verif_mode": "kualitatif"}
    assert (provinsi, kabupaten) == ("Papua Barat", "")
    assert [Path(p).name for p in files] == ["Peta.png"]


def test_create_map_monthly_spi_png_only_and_prakiraan_spi(monkeypatch, tmp_path):
    calls = _plain_run(monkeypatch, tmp_path)
    source = _csv(tmp_path / "s.csv", "LON,LAT,SPI")
    # SPI ignores skala_peta and a typed dasarian; PNG-only drops the Word report.
    run.create_map('Analisis', 'SPI', 'Dasarian', kabupaten='Fakfak', year=2026, month=1,
                   dasarian=2, png_only=True, create_word=True, file_analisis=source, out_dir=tmp_path)
    item = calls["entries"][0][0]
    assert (item["code"], item["skala"], item["dasarian"], item["role"]) == ("SPI", "Bulanan", None, "analisis")
    assert item["opsi"]["word"] is False and item["opsi"]["png"] is True
    assert item["year_ver"] is None
    run.create_map('Prakiraan', 'SPI', 'Bulanan', provinsi='Papua Barat', year=2026, month=1,
                   year_ver=2025, month_ver=12, dasarian_ver=3, file_prakiraan=source, out_dir=tmp_path)
    item = calls["entries"][1][0]
    assert (item["code"], item["role"], item["file"]) == ("PSPI", "prakiraan", "prakiraan")
    assert run.MAPS_ALL["PSPI"] == ("Prakiraan", "SPI")


def test_create_map_uploads_missing_files_and_normal_needs_none(monkeypatch, tmp_path):
    source = _csv(tmp_path / "hth.xlsx", "x")
    calls = _plain_run(monkeypatch, tmp_path, upload=(None, None, str(source)))
    run.create_map('HTH', provinsi='Papua Barat', year=2026, month=1, dasarian=1, skala_peta='Dasarian',
                   year_ver=2026, month_ver=1, dasarian_ver=2, out_dir=tmp_path)
    assert calls["uploads"] == 1
    item, paths, _, _ = calls["entries"][0]
    assert (item["code"], item["role"], paths) == ("HTH", "hth", {"hth": str(source.resolve())})
    run.create_map('Normal', provinsi='Papua Barat', year=2026, month=3, out_dir=tmp_path)
    assert calls["uploads"] == 1
    item, paths, _, _ = calls["entries"][1]
    assert (item["code"], item["file"], paths) == ("NOR", None, {})


@pytest.mark.parametrize("kwargs, message", [
    (dict(jenis_peta='Prakiran'), "jenis_peta 'Prakiran'"),
    (dict(jenis_peta='Prakiraan', tipe_peta='Curah'), "tipe_peta 'Curah'"),
    (dict(jenis_peta='Prakiraan', skala_peta='Harian'), "skala_peta 'Harian'"),
    (dict(jenis_peta='Analisis', month=1), "year belum diisi"),
    (dict(jenis_peta='Analisis', year=2026, month=13), "month harus antara 1 dan 12"),
    (dict(jenis_peta='Analisis', skala_peta='Dasarian', year=2026, month=1), "dasarian belum diisi"),
    (dict(jenis_peta='Prakiraan', year=2026, month=1, year_ver=2025, month_ver='des', dasarian_ver=1),
     "month_ver harus angka"),
    (dict(jenis_peta='Verifikasi', year=2026, month=1, year_ver=2025, month_ver=12, dasarian_ver=1,
          verif_mode='kualitas'), "verif_mode 'kualitas'"),
])
def test_create_map_bad_settings_stop_before_upload(monkeypatch, tmp_path, kwargs, message):
    calls = _plain_run(monkeypatch, tmp_path)
    with pytest.raises(ValueError, match=message):
        run.create_map(provinsi='Papua Barat', out_dir=tmp_path, **kwargs)
    assert calls["uploads"] == 0 and calls["entries"] == []


@pytest.mark.parametrize("given, asked_as, uploaded", [
    ("prakiraan", "Analisis", "analisis"),
    ("analisis", "Prakiraan", "prakiraan"),
])
def test_create_map_uploads_only_the_missing_file_and_restores_cfg(monkeypatch, tmp_path, given, asked_as, uploaded):
    """Verifikasi with one file given asks only for the other, keeps the given one,
    and leaves cfg.ask_upload / cfg.jenis_peta as they were (also False)."""
    kept = _csv(tmp_path / "given.csv", "LON,LAT,CH")
    new = _csv(tmp_path / "uploaded.csv", "LON,LAT,CH")
    monkeypatch.setattr(cfg, "ask_upload", False)
    monkeypatch.setattr(cfg, "jenis_peta", "Normal")
    calls = _plain_run(monkeypatch, tmp_path)
    import Main.upload as upload_module
    seen = []

    def fake_upload():
        seen.append((cfg.jenis_peta, cfg.ask_upload))
        cfg.file_prakiraan = cfg.file_analisis = cfg.file_hth = None
        setattr(cfg, f"file_{uploaded}", str(new))
    monkeypatch.setattr(upload_module, "upload_files", fake_upload)
    run.create_map('Verifikasi', provinsi='Papua Barat', year=2026, month=1, year_ver=2025,
                   month_ver=12, dasarian_ver=1, out_dir=tmp_path, **{f"file_{given}": kept})
    assert seen == [(asked_as, True)]
    paths = calls["entries"][0][1]
    assert paths == {given: str(kept.resolve()), uploaded: str(new.resolve())}
    assert (cfg.ask_upload, cfg.jenis_peta) == (False, "Normal")


@pytest.mark.parametrize("field", ["month", "dasarian", "month_ver"])
def test_create_map_rejects_fractional_periods(monkeypatch, tmp_path, field):
    calls = _plain_run(monkeypatch, tmp_path)
    settings = dict(year=2026, month=11, dasarian=2, year_ver=2026, month_ver=10, dasarian_ver=1)
    settings[field] = settings[field] + 0.5
    with pytest.raises(ValueError, match=f"{field} harus bilangan bulat"):
        run.create_map('Prakiraan', 'Curah Hujan', 'Dasarian', provinsi='Papua Barat',
                       out_dir=tmp_path, **settings)
    assert calls["entries"] == []
    # A whole float (from a spreadsheet, say) is still accepted.
    settings[field] = float(int(settings[field]))
    run.create_map('Prakiraan', 'Curah Hujan', 'Dasarian', provinsi='Papua Barat',
                   file_prakiraan=_csv(tmp_path / "p.csv", "LON,LAT,CH"), out_dir=tmp_path, **settings)
    assert calls["entries"][0][0][field] == int(settings[field])


@pytest.mark.parametrize("jenis, shown", [("Bias", 0), ("Analisis", 1)])
def test_create_map_png_only_shown_once(monkeypatch, tmp_path, jenis, shown):
    """execute() already shows Bias; other PNG-only maps are shown by create_map."""
    import Main.config as config
    import Main.utils as utils
    calls = _plain_run(monkeypatch, tmp_path)
    displayed = []
    monkeypatch.setattr(config, "in_notebook_kernel", lambda: True)
    monkeypatch.setattr(config, "show_in_notebook", displayed.append)
    monkeypatch.setattr(config, "download_in_notebook", lambda path: True)
    monkeypatch.setattr(utils, "load_image_to_memory", lambda path: path)
    import IPython.display
    monkeypatch.setattr(IPython.display, "clear_output", lambda: None)
    source = _csv(tmp_path / "x.csv", "LON,LAT,CH")
    run.create_map(jenis, provinsi='Papua Barat', year=2026, month=1, year_ver=2025, month_ver=12,
                   dasarian_ver=1, png_only=True, file_prakiraan=source, file_analisis=source,
                   out_dir=tmp_path)
    assert len(displayed) == shown


def test_create_map_bad_region_stops_before_upload(monkeypatch, tmp_path):
    import Main.static as static
    calls = _plain_run(monkeypatch, tmp_path)

    def bad_region(provinsi, kabupaten):
        raise static.RegionError('NOT_FOUND', 'no region Fakfa', 'check the name')
    monkeypatch.setattr(static, "resolve_region", bad_region)
    with pytest.raises(static.RegionError):
        run.create_map('Analisis', kabupaten='Fakfa', year=2026, month=1, out_dir=tmp_path)
    assert calls["uploads"] == 0


def _csv(path, header):
    Path(path).write_text(header + "\n", encoding="utf-8")
    return path


def test_resolve_inputs_pairs_free_forecast_and_analysis(tmp_path):
    forecast = _csv(tmp_path / "forecast.csv", "LON,LAT,VAL")
    analysis = _csv(tmp_path / "analysis.csv", "LON,LAT,CH")
    entries, paths = run.resolve_inputs([], forecast=forecast, analysis=analysis,
                                        year=2026, month=1, version="2025-12-11")
    by_code = {item['code']: item for item in entries}
    assert set(by_code) == {"PCH", "ACH", "VER", "BIAS"}
    assert by_code["PCH"]["role"] == "prakiraan"
    assert by_code["ACH"]["role"] == "analisis"
    assert by_code["VER"]["role"] is None
    assert by_code["BIAS"]["role"] is None
    assert by_code["VER"]["file"] == "forecast.csv"
    assert by_code["VER"]["file_pembanding"] == "analysis.csv"
    assert by_code["PCH"]["kolom"] == "VAL"
    assert by_code["ACH"]["kolom"] == "CH"
    assert by_code["PCH"]["version_day"] == 11
    assert paths == {"forecast.csv": str(Path(forecast).resolve()),
                     "analysis.csv": str(Path(analysis).resolve())}


def test_resolve_inputs_one_file_period_does_not_leak_into_the_next(tmp_path):
    # Two dasarian files of one month, no period options: each keeps its own dasarian.
    first = _csv(tmp_path / "blendgsmap_pos.202601dec01.csv", "LON,LAT,CH")
    second = _csv(tmp_path / "blendgsmap_pos.202601dec02.csv", "LON,LAT,CH")
    entries, _ = run.resolve_inputs([first, second])
    assert sorted((item['code'], item['dasarian']) for item in entries) == [("ACH", 1), ("ACH", 2)]


def test_resolve_inputs_free_kind_scale_and_period_flags(tmp_path):
    forecast = _csv(tmp_path / "rain.csv", "LON,LAT,SH")
    entries, _ = run.resolve_inputs([forecast], jenis="Prakiraan", tipe="Sifat Hujan",
                                     skala="Dasarian", year=2026, month=4,
                                     dasarian=2, version="2026-03-21")
    assert entries[0]["code"] == "PSH"
    assert entries[0]["kolom"] == "SH"
    assert entries[0]["skala"] == "Dasarian"
    assert (entries[0]["year"], entries[0]["month"], entries[0]["dasarian"]) == (2026, 4, 2)
    assert (entries[0]["year_ver"], entries[0]["month_ver"],
            entries[0]["dasarian_ver"], entries[0]["version_day"]) == (2026, 3, 3, 21)


def test_resolve_inputs_free_prob_and_spi_kinds(tmp_path):
    probabilistic = _csv(tmp_path / "prob.csv", "LON,LAT,b50,b100,b150,a50,a100,a150")
    probability, _ = run.resolve_inputs([probabilistic], jenis="Probabilistik", year=2026,
                                        month=2, version="2026-01-01")
    assert [item["code"] for item in probability] == ["PROB"]
    spi = _csv(tmp_path / "spi.csv", "LON,LAT,SPI")
    spi_entries, _ = run.resolve_inputs([spi], jenis="Analisis", tipe="SPI", year=2026, month=4)
    assert [item["code"] for item in spi_entries] == ["SPI"]


def test_resolve_inputs_detected_dates_and_contradiction(tmp_path):
    source = _csv(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv", "LON,LAT,VAL")
    entries, _ = run.resolve_inputs([source], year=2026)
    assert entries[0]["year"] == 2026
    assert entries[0]["version_day"] == 1
    with pytest.raises(ValueError, match="contradicts"):
        run.resolve_inputs([source], month=2)
    with pytest.raises(ValueError, match="--version.*contradicts"):
        run.resolve_inputs([source], version="2025-11-01")


def test_resolve_inputs_role_flag_preserves_recognized_probabilistic_kind(tmp_path):
    source = _csv(tmp_path / "pch_prob.2026.02_ver_2026.01.01.csv",
                  "LON,LAT,b50,b100,b150,a50,a100,a150")
    entries, _ = run.resolve_inputs([], forecast=source)
    assert [item["code"] for item in entries] == ["PROB"]
    assert entries[0]["role"] == "prakiraan"


def test_resolve_inputs_hth_missing_dates_reports_all_flags(tmp_path):
    source = _csv(tmp_path / "hth.csv", "POS,LON,LAT,HTH")
    with pytest.raises(ValueError, match=r"--year, --month, --version"):
        run.resolve_inputs([source])


def test_resolve_inputs_normal_has_no_file(tmp_path):
    entries, paths = run.resolve_inputs([], jenis="Normal", year=2026, month=2)
    assert paths == {}
    assert entries[0]["code"] == "NOR"
    assert entries[0]["role"] is None
    assert entries[0]["skala"] == "Bulanan"


def test_resolve_inputs_rejects_duplicate_base_names(tmp_path):
    first = tmp_path / "first" / "same.csv"
    second = tmp_path / "second" / "same.csv"
    first.parent.mkdir()
    second.parent.mkdir()
    _csv(first, "LON,LAT,VAL")
    _csv(second, "LON,LAT,VAL")
    with pytest.raises(ValueError, match="duplicate base name: same.csv"):
        run.resolve_inputs([first, second], jenis="Prakiraan", year=2026,
                           month=1, version="2025-12-01")


def test_resolve_inputs_monthly_dated_file_rejects_dasarian_flag(tmp_path):
    source = _csv(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv", "LON,LAT,VAL")
    with pytest.raises(ValueError, match="--dasarian contradicts"):
        run.resolve_inputs([source], dasarian=2)
    hth = _csv(tmp_path / "hth.csv", "POS,LON,LAT,HTH")
    entries, _ = run.resolve_inputs([hth], year=2026, month=1, dasarian=2, version="2025-12-11")
    assert entries[0]["dasarian"] == 2


def test_resolve_inputs_spi_and_normal_are_monthly_only(tmp_path):
    spi = _csv(tmp_path / "spi.csv", "LON,LAT,SPI")
    with pytest.raises(ValueError, match="SPI is monthly only"):
        run.resolve_inputs([spi], jenis="Analisis", tipe="SPI", year=2026, month=4, dasarian=2)
    with pytest.raises(ValueError, match="SPI is monthly only"):
        run.resolve_inputs([spi], jenis="Analisis", tipe="SPI", skala="Dasarian",
                           year=2026, month=4, dasarian=2)
    with pytest.raises(ValueError, match="Normal is monthly only"):
        run.resolve_inputs([], jenis="Normal", skala="Dasarian", year=2026, month=2, dasarian=1)
    with pytest.raises(ValueError, match="Normal is monthly only"):
        run.resolve_inputs([], jenis="Normal", year=2026, month=2, dasarian=1)
    das = _csv(tmp_path / "BlendGSMAP_POS.202503dec02.csv", "LON,LAT,CH,SH%,SPI")
    entries, _ = run.resolve_inputs([das])
    assert sorted(e["code"] for e in entries) == ["ACH", "ASH"]


def test_resolve_inputs_validates_merged_period(tmp_path):
    source = _csv(tmp_path / "pch_ensMean.2026.13_ver_2025.12.01.csv", "LON,LAT,VAL")
    with pytest.raises(ValueError, match="month 13"):
        run.resolve_inputs([source])
    bad_day = _csv(tmp_path / "pch_ensMean.2026.01_ver_2025.02.30.csv", "LON,LAT,VAL")
    with pytest.raises(ValueError, match="not a real date"):
        run.resolve_inputs([bad_day])


def test_resolve_inputs_normal_rejects_input_files(tmp_path):
    source = _csv(tmp_path / "x.csv", "LON,LAT,VAL")
    with pytest.raises(ValueError, match="--jenis Normal takes no input files"):
        run.resolve_inputs([source], jenis="Normal", year=2026, month=1)
