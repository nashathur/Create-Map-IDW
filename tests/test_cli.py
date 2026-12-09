import os
from pathlib import Path
import subprocess
import sys

import pytest

import Main.cli as cli
import Main.run as run


def _input(path, header="LON,LAT,VAL"):
    Path(path).write_text(header + "\n", encoding="utf-8")
    return str(path)


def _region(monkeypatch, error=None):
    import Main.static as static

    calls = []
    def resolve(provinsi, kabupaten):
        calls.append((provinsi, kabupaten))
        if error:
            raise error
        return object()
    monkeypatch.setattr(static, "resolve_region", resolve)
    return calls


def test_list_regions_format(monkeypatch, capsys):
    import Main.static as static
    monkeypatch.setattr(static, "list_regions", lambda: {"Aceh": ["Banda Aceh", "Bener Meriah"],
                                                          "Bali": ["Badung"]})
    assert cli.main(["--list-regions"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Aceh: Banda Aceh, Bener Meriah", "Bali: Badung"]


def test_no_region_has_exact_plan_error(capsys):
    assert cli.main([]) == 2
    result = capsys.readouterr()
    assert result.out == ""
    assert result.err.strip() == (
        'ERROR create_map BAD_ARG: no region given | fix: add --provinsi "Papua Barat, Papua Barat Daya" '
        'or --kabupaten "Raja Ampat" (comma-separated; create_map --list-regions shows the names)')


def test_missing_input_is_not_found(tmp_path, capsys):
    missing = tmp_path / "missing.csv"
    assert cli.main([str(missing), "--provinsi", "Papua Barat"]) == 2
    result = capsys.readouterr()
    assert result.out == ""
    assert result.err.strip() == (f"ERROR create_map NOT_FOUND: input file not found: {missing} | "
                                  "fix: check the input file path")


def test_unknown_kabupaten_uses_real_region_error_line(tmp_path, capsys):
    import Main.static as static
    with pytest.raises(static.RegionError) as caught:
        static.resolve_region(None, "Raja Ampatt")
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    assert cli.main([source, "--kabupaten", "Raja Ampatt"]) == 2
    result = capsys.readouterr()
    assert result.out == ""
    assert result.err.strip() == (f"ERROR create_map {caught.value.code}: {caught.value.what} | "
                                  f"fix: {caught.value.fix}")
    assert 'no kabupaten "Raja Ampatt"' in result.err


def test_hth_without_dates_is_one_error_line(tmp_path, capsys):
    source = _input(tmp_path / "hth.csv", "POS;LON;LAT;HTH")
    assert cli.main([source, "--provinsi", "Papua Barat"]) == 2
    result = capsys.readouterr()
    assert result.out == ""
    assert len(result.err.splitlines()) == 1
    assert "ERROR create_map BAD_ARG:" in result.err
    assert "--year, --month, --version" in result.err


def test_word_png_only_is_rejected_before_resolving(capsys, monkeypatch):
    monkeypatch.setattr(run, "resolve_inputs", lambda *a, **k: pytest.fail("must not resolve"))
    assert cli.main(["--word", "--png-only"]) == 2
    result = capsys.readouterr()
    assert len(result.err.splitlines()) == 1
    assert "cannot be combined" in result.err


def test_word_with_selected_bias_is_rejected(tmp_path, monkeypatch, capsys):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    analysis = _input(tmp_path / "analysis.csv", "LON,LAT,CH")
    original = run.resolve_inputs
    def resolve(*args, **kwargs):
        entries, paths = original(*args, **kwargs)
        return entries, paths
    monkeypatch.setattr(run, "resolve_inputs", resolve)
    assert cli.main([source, "--analysis", analysis, "--maps", "BIAS",
                     "--word", "--year", "2026", "--month", "1",
                     "--provinsi", "Papua Barat"]) == 2
    result = capsys.readouterr()
    assert "drop --word or pick other maps with --maps" in result.err
    assert result.out == ""


def _pair_with_word(tmp_path, monkeypatch, *extra):
    """Run a forecast + analysis pair with --word; create_map writes each expected output."""
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    analysis = _input(tmp_path / "BlendGSMAP_POS.202601.csv", "LON,LAT,CH,SH%")
    _region(monkeypatch)
    observed = []

    def create_map(entry, paths, provinsi, kabupaten, out_dir, taken=()):
        observed.append(entry)
        os.makedirs(out_dir, exist_ok=True)
        files = []
        for item in run.expected_outputs(entry):      # raises if Bias were asked for Word
            kind = item.partition(":")[0]
            path = Path(out_dir, f"{entry['code']}.{ {'png': 'png', 'csv': 'csv', 'word': 'docx'}[kind] }")
            path.write_bytes(b"x")
            files.append(str(path))
        return entry["code"], files, 0.0

    monkeypatch.setattr(run, "create_map", create_map)
    code = cli.main([source, analysis, "--word", "--provinsi", "Papua Barat",
                     "--out", str(tmp_path / "out"), *extra])
    return code, observed


def test_word_with_bias_among_other_maps_skips_bias_with_one_warning(tmp_path, monkeypatch, capsys):
    code, observed = _pair_with_word(tmp_path, monkeypatch, "--maps", "VER,BIAS")
    result = capsys.readouterr()
    assert code == 0
    assert {e["code"]: e["opsi"]["word"] for e in observed} == {"VER": True, "BIAS": False}
    made = [Path(line).name for line in result.out.splitlines()]
    assert all(Path(line).is_file() for line in result.out.splitlines())
    assert sorted(made) == ["BIAS.png", "VER.docx", "VER.png"]
    warns = [l for l in result.err.splitlines() if l.startswith("WARN create_map")]
    assert warns == ["WARN create_map WORD_SKIPPED: no Word file for Bias maps | "
                     "fix: none needed; the other maps get theirs"]
    assert "ERROR" not in result.err


def test_word_default_pair_gives_every_map_but_bias_word(tmp_path, monkeypatch, capsys):
    code, observed = _pair_with_word(tmp_path, monkeypatch)
    result = capsys.readouterr()
    assert code == 0
    words = {e["code"]: e["opsi"]["word"] for e in observed}
    assert words.pop("BIAS") is False and words and all(words.values())
    assert result.err.count("WORD_SKIPPED") == 1


def test_map_selection_filters_backups_and_rejects_bad_codes(monkeypatch, capsys):
    primary = {"code": "PCH", "skala": "Bulanan", "year": 2026, "month": 1,
               "dasarian": None, "year_ver": 2025, "month_ver": 12,
               "version_day": 1, "file": "one.csv", "file_pembanding": None,
               "cadangan": False}
    backup = dict(primary, file="two.csv", cadangan=True)
    monkeypatch.setattr(run, "resolve_inputs", lambda *a, **k: ([primary, backup], {}))
    assert cli.main(["--list"]) == 0
    result = capsys.readouterr()
    assert len(result.out.splitlines()) == 1
    assert "one.csv" in result.out
    assert cli.main(["--list", "--all-versions"]) == 0
    result = capsys.readouterr()
    assert len(result.out.splitlines()) == 2
    assert "(cadangan)" in result.out
    assert cli.main(["--list", "--maps", "PCH"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert cli.main(["--list", "--maps", "invalid"]) == 2
    assert "unknown map code" in capsys.readouterr().err
    assert cli.main(["--list", "--maps", "SPI"]) == 2
    assert "leaves no maps" in capsys.readouterr().err


def test_no_depth_is_passed_to_bias(tmp_path, monkeypatch, capsys):
    entry = {"code": "BIAS", "skala": "Bulanan", "year": 2026, "month": 1,
             "dasarian": None, "year_ver": 2025, "month_ver": 12,
             "version_day": 1, "file": "forecast.csv", "file_pembanding": "analysis.csv",
             "cadangan": False, "role": None}
    monkeypatch.setattr(run, "resolve_inputs", lambda *a, **k: ([entry], {}))
    _region(monkeypatch)
    observed = []
    monkeypatch.setattr(run, "create_map", lambda *args, **kwargs:
                        observed.append(args[0]) or ("bias", [], 0.0))
    assert cli.main(["--maps", "BIAS", "--no-depth", "--provinsi", "Papua Barat",
                     "--out", str(tmp_path)]) == 0
    capsys.readouterr()
    assert observed[0]["opsi"]["laut"] is False


def test_list_on_local_fixture_data_skips_when_absent(capsys):
    test_data = Path(r"D:\Create-Map-IDW\_localrun\test_data")
    if not test_data.is_dir():
        pytest.skip("real fixture folder is not available")
    source = test_data / "pch_ensMean.2026.01_ver_2025.12.01.csv"
    if not source.is_file():
        candidates = sorted(test_data.iterdir())
        source = next((path for path in candidates if path.suffix.lower() in (".csv", ".xls", ".xlsx")), None)
    if source is None:
        pytest.skip("no readable real fixture is available")
    result = cli.main([str(source), "--list"])
    captured = capsys.readouterr()
    assert result == 0
    assert captured.err == ""
    assert captured.out.splitlines()


def test_normal_without_file_runs(tmp_path, monkeypatch, capsys):
    calls = _region(monkeypatch)
    observed = []
    def create_map(entry, paths, provinsi, kabupaten, out_dir, taken=()):
        observed.append((entry, paths, provinsi, kabupaten, out_dir, taken))
        output = Path(out_dir, "normal.png").resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"png")
        return "Normal", [str(output)], 0.0
    monkeypatch.setattr(run, "create_map", create_map)
    assert cli.main(["--jenis", "Normal", "--year", "2026", "--month", "2",
                     "--provinsi", "Papua Barat", "--out", str(tmp_path)]) == 0
    result = capsys.readouterr()
    assert result.out.strip() == str(tmp_path / "normal.png")
    assert Path(result.out.strip()).is_file()
    assert calls == [(["Papua Barat"], [])]
    assert observed[0][0]["code"] == "NOR"
    assert observed[0][1] == {}


def test_probabilistic_png_only_reports_all_six_existing_files(tmp_path, monkeypatch, capsys):
    source = _input(tmp_path / "forecast.csv", "LON,LAT,b50,b100,b150,a50,a100,a150")
    _region(monkeypatch)
    monkeypatch.setattr(run, "create_map", lambda entry, paths, provinsi, kabupaten, out_dir, taken=():
                        _fake_outputs(entry, out_dir))
    args = [source, "--jenis", "Probabilistik", "--year", "2026", "--month", "2",
            "--version", "2026-01-01", "--png-only", "--provinsi", "Papua Barat", "--out", str(tmp_path)]
    assert cli.main(args) == 0
    result = capsys.readouterr()
    paths = result.out.splitlines()
    assert len(paths) == 6
    assert all(Path(path).is_file() for path in paths)
    assert result.err == ""


def _fake_outputs(entry, out_dir):
    if entry["code"] == "PROB":
        files = []
        for key in run.PROB_KEYS:
            item = Path(out_dir, f"{key}.png").resolve()
            item.write_bytes(b"png")
            files.append(str(item))
    else:
        output = Path(out_dir, f"{entry['code']}.png").resolve()
        output.write_bytes(b"png")
        files = [str(output)]
    return "map", files, 0.0


def test_word_failure_keeps_partial_files_and_prints_error(tmp_path, monkeypatch, capsys):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    _region(monkeypatch)
    partial = Path(tmp_path, "partial.png").resolve()
    partial.write_bytes(b"png")
    def fail(*args, **kwargs):
        raise run.MissingOutputs("report", [str(partial)], [("word", "", "Word not produced")], 0.1)
    monkeypatch.setattr(run, "create_map", fail)
    code = cli.main([source, "--provinsi", "Papua Barat", "--word", "--out", str(tmp_path)])
    result = capsys.readouterr()
    assert code == 1
    assert result.out.strip() == str(partial)
    assert Path(result.out.strip()).is_file()
    assert result.err.strip() == ('ERROR create_map TOOL_FAILED: map report is missing Word | '
                                  'fix: check the map output and the Word generation message')


def test_map_exception_writes_traceback_log(tmp_path, monkeypatch, capsys):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    _region(monkeypatch)
    monkeypatch.setattr(cli.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(run, "create_map", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("map crashed")))
    assert cli.main([source, "--provinsi", "Papua Barat", "--out", str(tmp_path)]) == 1
    result = capsys.readouterr()
    assert result.out == ""
    line = result.err.strip()
    assert line.startswith("ERROR create_map TOOL_FAILED: map PCH failed: map crashed | fix: ")
    log_path = Path(line.rsplit(" | log: ", 1)[1])
    assert log_path.is_file()
    assert "RuntimeError: map crashed" in log_path.read_text(encoding="utf-8")


def test_traceback_logs_keep_only_last_50(tmp_path, monkeypatch):
    monkeypatch.setattr(cli.tempfile, "gettempdir", lambda: str(tmp_path))
    log_dir = tmp_path / "create_map" / "logs"
    log_dir.mkdir(parents=True)
    for index in range(50):
        (log_dir / f"old-{index}.log").write_text("old\n", encoding="utf-8")
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    _region(monkeypatch)
    monkeypatch.setattr(run, "create_map", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("latest")))
    assert cli.main([source, "--provinsi", "Papua Barat", "--out", str(tmp_path)]) == 1
    logs = list(log_dir.glob("*.log"))
    assert len(logs) == 50
    assert any("latest" in path.read_text(encoding="utf-8") for path in logs)


def test_cli_arguments_match_direct_create_map_call(tmp_path, monkeypatch, capsys):
    detected = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    forecast = _input(tmp_path / "named forecast.csv")
    analysis = _input(tmp_path / "named analysis.csv", "LON,LAT,CH")
    _region(monkeypatch)
    seen = []
    def create_map(entry, paths, provinsi, kabupaten, out_dir, taken=()):
        seen.append((entry, paths, provinsi, kabupaten, out_dir, taken))
        return "map", [], 0.0
    monkeypatch.setattr(run, "create_map", create_map)
    common = ["--provinsi", "Papua Barat, Papua Barat Daya", "--out", str(tmp_path), "--station", "Station X"]
    assert cli.main([detected, *common]) == 0
    direct_entries, direct_paths = run.resolve_inputs([detected])
    expected_detected = dict(direct_entries[0], opsi={"png": False, "laut": True, "word": False,
                                                        "csv": False, "verif_mode": "kuantitatif",
                                                        "stasiun": "Station X"})
    expected_args = (expected_detected, direct_paths, ["Papua Barat", "Papua Barat Daya"], [],
                     os.path.abspath(tmp_path), ())
    assert seen.pop(0) == expected_args
    capsys.readouterr()

    free_args = ["--forecast", forecast, "--analysis", analysis, "--year", "2026", "--month", "1",
                 "--version", "2025-12-01", "--maps", "VER", *common]
    assert cli.main(free_args) == 0
    direct_entries, direct_paths = run.resolve_inputs([], forecast=forecast, analysis=analysis,
                                                       year=2026, month=1, version="2025-12-01")
    expected = next(item for item in direct_entries if item["code"] == "VER")
    expected["opsi"] = {"png": False, "laut": True, "word": False,
                        "csv": False, "verif_mode": "kuantitatif", "stasiun": "Station X"}
    expected_args = (expected, direct_paths, ["Papua Barat", "Papua Barat Daya"], [],
                     os.path.abspath(tmp_path), ())
    assert seen.pop(0) == expected_args
    assert seen == []


@pytest.mark.parametrize("extra", [["--csv"], ["--word"]])
def test_subprocess_stdout_contains_only_existing_paths(tmp_path, extra):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    bootstrap = r'''
import sys
import types
from pathlib import Path
google = types.ModuleType("google")
google.__path__ = []
colab = types.ModuleType("google.colab")
files = types.SimpleNamespace(download=lambda path: (_ for _ in ()).throw(AssertionError("download called outside a kernel")))
colab.files = files
sys.modules["google"] = google
sys.modules["google.colab"] = colab
import Main.cli as cli
import Main.run as run
import Main.static as static
import Main.logger as logger
import Main.narasi as narasi
logger.log_execution = lambda *a, **k: None
narasi._gemini_client = lambda: (_ for _ in ()).throw(RuntimeError("offline Gemini stub"))
static.resolve_region = lambda *a, **k: object()
def create_map(entry, paths, provinsi, kabupaten, out_dir, taken=()):
    print("package status on stdout")
    png = Path(out_dir, "made.png").resolve()
    png.write_bytes(b"png")
    files = [str(png)]
    if entry["opsi"]["csv"]:
        csv = Path(out_dir, "made.csv").resolve()
        csv.write_bytes(b"x,y\n1,2\n")
        files.append(str(csv))
    if entry["opsi"]["word"]:
        raise run.MissingOutputs("map", files, [("word", "", "forced")], 0.0)
    return "map", files, 0.0
run.create_map = create_map
raise SystemExit(cli.main(sys.argv[1:]))
'''
    command = [sys.executable, "-c", bootstrap, source, "--year", "2026", "--month", "1",
               "--version", "2025-12-01", "--provinsi", "Papua Barat", "--out", str(tmp_path), *extra]
    env = dict(os.environ, CREATE_MAP_IDW_NO_LOG="1", MPLBACKEND="Agg")
    result = subprocess.run(command, cwd=Path(__file__).parents[1], env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == (1 if "--word" in extra else 0)
    lines = result.stdout.splitlines()
    assert lines
    assert all(Path(line).is_file() for line in lines)
    assert not any("package status" in line for line in lines)
    assert ("ERROR create_map TOOL_FAILED" in result.stderr) == ("--word" in extra)


def test_argparse_errors_are_one_error_line(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--skala", "Weekly"])
    assert stop.value.code == 2
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("ERROR create_map BAD_ARG: ")
    assert lines[0].endswith(" | fix: run create_map --help")
    with pytest.raises(SystemExit) as stop:
        cli.main(["--help"])
    assert stop.value.code == 0


def test_unexpected_error_before_maps_exits_one(tmp_path, monkeypatch, capsys):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    _region(monkeypatch)
    monkeypatch.setattr(cli.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(run, "resolve_inputs", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert cli.main([source, "--provinsi", "Papua Barat"]) == 1
    assert "ERROR create_map INTERNAL: boom" in capsys.readouterr().err


def test_normal_with_input_files_is_bad_arg(tmp_path, capsys):
    source = _input(tmp_path / "x.csv")
    assert cli.main([source, "--jenis", "Normal", "--year", "2026", "--month", "1",
                     "--provinsi", "Papua Barat"]) == 2
    assert "--jenis Normal takes no input files" in capsys.readouterr().err


def test_failed_map_reports_files_it_made_and_status_line_ends(tmp_path, monkeypatch, capsys):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    _region(monkeypatch)
    monkeypatch.setattr(cli.tempfile, "gettempdir", lambda: str(tmp_path))
    out = tmp_path / "out"
    out.mkdir()
    def crash(entry, paths, provinsi, kabupaten, out_dir, taken=()):
        print("status", end="")
        Path(out_dir, "b.png").write_bytes(b"x")
        Path(out_dir, "a.png").write_bytes(b"x")
        raise RuntimeError("crashed")
    monkeypatch.setattr(run, "create_map", crash)
    assert cli.main([source, "--provinsi", "Papua Barat", "--out", str(out)]) == 1
    result = capsys.readouterr()
    assert result.out.splitlines() == [str(out / "a.png"), str(out / "b.png")]
    assert "\nERROR create_map TOOL_FAILED" in result.err


def test_keyboard_interrupt_reports_paths_and_exits_130(tmp_path, monkeypatch, capsys):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    _region(monkeypatch)
    def interrupt(entry, paths, provinsi, kabupaten, out_dir, taken=()):
        raise KeyboardInterrupt
    monkeypatch.setattr(run, "create_map", interrupt)
    assert cli.main([source, "--provinsi", "Papua Barat", "--out", str(tmp_path)]) == 130
    result = capsys.readouterr()
    assert result.out == ""
    assert result.err.strip() == "ERROR create_map INTERRUPTED: stopped by the user | fix: run the command again"


def test_list_goes_to_stdout_only(tmp_path, capsys):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    assert cli.main([source, "--list"]) == 0
    result = capsys.readouterr()
    assert result.out.startswith("PCH ")
    assert result.err == ""


_STUB = r'''
import sys
from pathlib import Path
import Main.cli as cli
import Main.run as run
import Main.static as static
import Main.logger as logger
logger.log_execution = lambda *a, **k: None
static.resolve_region = lambda *a, **k: object()
def create_map(entry, paths, provinsi, kabupaten, out_dir, taken=()):
%s
run.create_map = create_map
raise SystemExit(cli.main(sys.argv[1:]))
'''


def _run_stub(tmp_path, body):
    source = _input(tmp_path / "pch_ensMean.2026.01_ver_2025.12.01.csv")
    command = [sys.executable, "-c", _STUB % body, source, "--provinsi", "Papua Barat",
               "--out", str(tmp_path)]
    env = dict(os.environ, CREATE_MAP_IDW_NO_LOG="1", MPLBACKEND="Agg", TMP=str(tmp_path), TEMP=str(tmp_path))
    return subprocess.run(command, cwd=Path(__file__).parents[1], env=env,
                          capture_output=True, text=True, timeout=30)


def test_subprocess_missing_csv_is_one_failure_line(tmp_path):
    body = '''
    png = Path(out_dir, "made.png").resolve()
    png.write_bytes(b"png")
    raise run.MissingOutputs("map", [str(png)], [("csv", "x", "missing")], 0.0)
'''
    result = _run_stub(tmp_path, body)
    assert result.returncode == 1
    lines = result.stdout.splitlines()
    assert lines and all(Path(line).is_file() for line in lines)
    assert result.stderr.count("ERROR create_map TOOL_FAILED") == 1


def test_subprocess_status_without_newline_then_exception(tmp_path):
    body = '''
    print("status text", end="")
    Path(out_dir, "partial.png").write_bytes(b"png")
    raise RuntimeError("crashed")
'''
    result = _run_stub(tmp_path, body)
    assert result.returncode == 1
    assert result.stdout.splitlines() == [str(Path(tmp_path, "partial.png").resolve())]
    error_lines = [line for line in result.stderr.splitlines() if line.startswith("ERROR create_map TOOL_FAILED")]
    assert len(error_lines) == 1
