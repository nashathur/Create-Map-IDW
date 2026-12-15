import json
from pathlib import Path
import subprocess

import geopandas as gpd
from PIL import Image

from tools import diffcheck


def test_image_diff_reports_changed_grid_region(tmp_path):
    a = Image.new("RGBA", (8, 8), (0, 0, 0, 255))
    b = a.copy()
    for x in range(4, 6):
        for y in range(0, 2):
            b.putpixel((x, y), (255, 0, 0, 255))
    pa, pb, mask = tmp_path / "a.png", tmp_path / "b.png", tmp_path / "mask.png"
    a.save(pa); b.save(pb)
    result = diffcheck._image_diff(pa, pb, mask)
    assert not result["identical"]
    assert result["different_pixels"] == 4
    changed = [r for r in result["regions"] if r["changed_pixels"]]
    assert changed == [{"region": "r1c3", "changed_pixels": 4, "bbox": [4, 0, 5, 1]}]
    assert len([r for r in result["regions"] if r["changed_pixels"] == 0]) == 15
    assert Image.open(mask).getpixel((4, 0)) == 255


def test_frame_compare_detects_order_and_multiplicity():
    first = gpd.GeoDataFrame({"value": [1, 2]}, geometry=gpd.points_from_xy([0, 1], [0, 1]), crs="EPSG:4326")
    reordered = first.iloc[::-1].copy()
    duplicated = gpd.GeoDataFrame({"value": [1, 1]}, geometry=gpd.points_from_xy([0, 0], [0, 0]), crs="EPSG:4326")
    singleton = duplicated.iloc[:1].copy()
    assert diffcheck._frame(first) != diffcheck._frame(reordered)
    assert diffcheck._frame(duplicated) != diffcheck._frame(singleton)


def test_csv_content_ignores_row_order_but_checks_values_and_multiplicity():
    first = b"LON,LAT,VAL\r\n1,2,10\r\n3,4,20\r\n"
    reordered = b"LON,LAT,VAL\n3,4,20\n1,2,10\n"
    changed = b"LON,LAT,VAL\n1,2,11\n3,4,20\n"
    dropped = b"LON,LAT,VAL\n1,2,10\n"
    duplicated = b"LON,LAT,VAL\n1,2,10\n1,2,10\n3,4,20\n"
    assert diffcheck._csv_content(first) == diffcheck._csv_content(reordered)
    assert diffcheck._csv_content(first) != diffcheck._csv_content(changed)
    assert diffcheck._csv_content(first) != diffcheck._csv_content(dropped)
    assert diffcheck._csv_content(first) != diffcheck._csv_content(duplicated)


def test_bad_argument_is_one_error_line(tmp_path, capsys):
    result = diffcheck.main(["--old", ".", "--new", "."])
    captured = capsys.readouterr()
    assert result == 2
    assert captured.out == ""
    assert len(captured.err.splitlines()) == 1
    assert captured.err.startswith("ERROR diffcheck BAD_ARG:")
    assert "provide --spec/--spec-list" in captured.err


def test_empty_expected_captures_fail_as_missing(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(); new.mkdir()
    (old / "captures.json").write_text("{}", encoding="utf-8")
    (new / "captures.json").write_text("{}", encoding="utf-8")
    lines, failed = diffcheck._compare(old, new, "empty", {
        "jenis_peta": "Prakiraan", "tipe": "Curah Hujan", "wilayah": "Raja Ampat"
    }, False, tmp_path)
    assert failed
    assert any("clip: MISSING" in line for line in lines)
    assert any("raw PNGs: MISSING" in line for line in lines)
    assert any("final PNGs: MISSING" in line for line in lines)


def test_unrequested_csv_is_skipped(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(); new.mkdir()
    capture = {"clip": [{"rows": [1]}], "joins": [{"rows": [1]}], "basemaps": [{"rows": [1]}],
               "plot_data": [{"value": "CH"}], "overlay_data": [{"value": "CH"}]}
    for folder in (old, new):
        (folder / "captures.json").write_text(json.dumps(capture), encoding="utf-8")
        Image.new("RGBA", (1, 1)).save(folder / "raw-00.png")
        Image.new("RGBA", (1, 1)).save(folder / "final-00.png")
    lines, failed = diffcheck._compare(old, new, "skip", {
        "jenis_peta": "Prakiraan", "tipe": "Curah Hujan", "wilayah": "Raja Ampat"
    }, False, tmp_path)
    assert not failed
    assert "  csv: SKIPPED (not requested)" in lines


def _csv_compare(tmp_path, old_csv, new_csv):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(); new.mkdir()
    for folder, text in ((old, old_csv), (new, new_csv)):
        data = text.encode("utf-8").hex()
        capture = {"clip": [{"rows": [1]}], "joins": [{"rows": [1]}], "basemaps": [{"rows": [1]}],
                   "plot_data": [{"value": "CH"}], "overlay_data": [{"value": "CH"}],
                   "csv": {"map.csv": data},
                   "csv_exports": {"01:CH": {"order": 1, "value": "CH", "path": "map.csv", "bytes": data}}}
        (folder / "captures.json").write_text(json.dumps(capture), encoding="utf-8")
        Image.new("RGBA", (1, 1)).save(folder / "raw-00.png")
        Image.new("RGBA", (1, 1)).save(folder / "final-00.png")
    return diffcheck._compare(old, new, "csv", {
        "jenis_peta": "Prakiraan", "tipe": "Curah Hujan", "wilayah": "Raja Ampat", "export_csv": True
    }, False, tmp_path)


def test_compare_worker_csv_captures_ignore_row_order(tmp_path):
    lines, failed = _csv_compare(tmp_path, "LON,LAT,CH\r\n1,2,3\r\n4,5,6\r\n", "LON,LAT,CH\n4,5,6\n1,2,3\n")
    assert not failed
    assert any(line.startswith("  csv: OK") for line in lines)


def test_compare_worker_csv_captures_catch_changed_value(tmp_path):
    lines, failed = _csv_compare(tmp_path, "LON,LAT,CH\n1,2,3\n4,5,6\n", "LON,LAT,CH\n4,5,6\n1,2,9\n")
    assert failed


def test_main_import_outside_selected_tree_is_rejected(tmp_path):
    class Module:
        __file__ = str(tmp_path / "elsewhere" / "Main" / "__init__.py")
    try:
        diffcheck._assert_main_tree(Module(), tmp_path / "selected")
    except RuntimeError as exc:
        assert "imported from outside selected code tree" in str(exc)
    else:
        raise AssertionError("outside Main import was accepted")


def test_relative_fixture_path_is_resolved_from_spec_folder(tmp_path, monkeypatch, capsys):
    spec_dir = tmp_path / "specs"
    spec_dir.mkdir()
    fixture = spec_dir / "input.csv"
    fixture.write_text("x\n1\n", encoding="utf-8")
    spec_path = spec_dir / "map.json"
    spec_path.write_text(json.dumps({
        "jenis_peta": "Prakiraan", "tipe": "Curah Hujan", "wilayah": "Raja Ampat",
        "file_prakiraan": "input.csv"
    }), encoding="utf-8")
    seen = []
    def failed(command, **kwargs):
        if "--_worker" in command:
            payload = Path(command[4])
            seen.append(json.loads(payload.read_text(encoding="utf-8"))["file_prakiraan"])
            return subprocess.CompletedProcess(command, 1, "", "worker failed\n")
        return subprocess.CompletedProcess(command, 0, "", "")
    monkeypatch.setattr(diffcheck.subprocess, "run", failed)
    diffcheck.main(["--old", str(tmp_path), "--new", str(tmp_path), "--spec", str(spec_path), "--out", str(tmp_path / "out")])
    capsys.readouterr()
    assert seen == [str(fixture.resolve())]


def test_frame_uses_xy_wkb_and_reports_dimension_difference(tmp_path):
    two_d = gpd.GeoDataFrame({"value": [1]}, geometry=gpd.points_from_xy([1], [2]), crs="EPSG:4326")
    three_d = gpd.GeoDataFrame({"value": [1]}, geometry=gpd.GeoSeries.from_wkt(["POINT Z (1 2 3)"], crs="EPSG:4326"))
    left, right = diffcheck._frame(two_d), diffcheck._frame(three_d)
    assert diffcheck._without_dimensions(left) == diffcheck._without_dimensions(right)
    assert left["coordinate_dimensions"] == [2]
    assert right["coordinate_dimensions"] == [3]

    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(); new.mkdir()
    shared = {"joins": [], "basemaps": [], "plot_data": [{}], "overlay_data": [{}]}
    (old / "captures.json").write_text(json.dumps({**shared, "clip": [left]}), encoding="utf-8")
    (new / "captures.json").write_text(json.dumps({**shared, "clip": [right]}), encoding="utf-8")
    lines, failed = diffcheck._compare(old, new, "dimension", {
        "jenis_peta": "Prakiraan", "tipe": "Curah Hujan", "wilayah": "Raja Ampat"
    }, False, tmp_path)
    assert any("clip: WARN coordinate dimensions [2] != [3]" in line for line in lines)
    assert not any("clip: DIFF" in line for line in lines)


def test_subprocess_failure_logs_stderr_and_emits_one_error(tmp_path, monkeypatch, capsys):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"jenis_peta": "Prakiraan", "tipe": "Curah Hujan", "wilayah": "Raja Ampat"}), encoding="utf-8")
    def failed(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 1, "", "ValueError: expected fixture failure\n")
    monkeypatch.setattr(diffcheck.subprocess, "run", failed)
    rc = diffcheck.main(["--old", str(tmp_path), "--new", str(tmp_path), "--spec", str(spec), "--out", str(tmp_path / "out")])
    captured = capsys.readouterr()
    assert rc == 1
    assert len(captured.err.splitlines()) == 1
    assert "ERROR diffcheck TOOL_FAILED:" in captured.err
    logs = list((tmp_path / "out" / "logs").glob("*.log"))
    assert len(logs) == 1
    assert "expected fixture failure" in logs[0].read_text(encoding="utf-8")


def test_check_delivered_catches_swapped_png_and_csv(tmp_path):
    red, blue = Image.new("RGBA", (2, 2), (255, 0, 0, 255)), Image.new("RGBA", (2, 2), (0, 0, 255, 255))
    red.save(tmp_path / "final-result_b50.png"); blue.save(tmp_path / "final-result_a50.png")
    captures = {"csv_exports": {"01:b50": {"value": "b50", "bytes": b"b50".hex()},
                                "02:a50": {"value": "a50", "bytes": b"a50".hex()}}}
    good_png, bad_png = tmp_path / "Peta X (b50).png", tmp_path / "Peta X (a50).png"
    red.save(good_png); red.save(bad_png)              # a50 delivered with b50's image
    good_csv, bad_csv = tmp_path / "Data X (b50).csv", tmp_path / "Data X (a50).csv"
    good_csv.write_bytes(b"b50"); bad_csv.write_bytes(b"b50")
    problems = diffcheck._check_delivered([good_png, bad_png, good_csv, bad_csv], tmp_path, captures)
    assert problems == ["PNG Peta X (a50).png: differs from final-result_a50.png",
                        "CSV Data X (a50).csv: bytes match no export for sub-map a50"]


def test_canonical_spec_matches_create_map_settings():
    spec = {"jenis_peta": "Analisis", "skala": "Bulanan", "year": 2026, "month": 3,
            "dasarian": 2, "year_ver": 2025, "month_ver": 1, "dasarian_ver": 1}
    out = diffcheck._canonical(spec)
    assert (out["dasarian"], out["year_ver"], out["month_ver"], out["dasarian_ver"]) == (None, 2026, 3, None)
    assert spec["dasarian"] == 2                       # input left alone
    pch = diffcheck._canonical(dict(spec, jenis_peta="Prakiraan", skala="Dasarian"))
    assert (pch["dasarian"], pch["year_ver"], pch["month_ver"]) == (2, 2025, 1)
