import hashlib
import json

import numpy as np
import rasterio
from rasterio.transform import from_origin

from tools.build_hgt import main


def make_source(path, data, nodata=-32768):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=data.shape[1],
        height=data.shape[0],
        count=1,
        dtype="int16",
        crs="EPSG:4326",
        transform=from_origin(129, 1, 0.005, 0.005),
        nodata=nodata,
    ) as dataset:
        dataset.write(data, 1)


def test_build_hgt_halves_rounds_preserves_nodata_and_reports_bad_src(tmp_path, capsys):
    src = tmp_path / "source.tif"
    out = tmp_path / "hgt_v2.tif"
    data = np.arange(40 * 40, dtype=np.int16).reshape(40, 40) - 800
    data[:4, :4] = -32768
    data[4:6, 4:6] = 100
    data[4, 4] = -32768
    make_source(src, data)

    assert main(["--src", str(src), "--out", str(out)]) == 0
    with rasterio.open(src) as source, rasterio.open(out) as result:
        values = result.read(1)
        assert values.shape == (20, 20)
        assert result.nodata == -32768
        assert result.dtypes[0] == "int16"
        assert np.all(values[:2, :2] == -32768)
        assert values[2, 2] == 100  # average ignores the one nodata source pixel
        valid = values[values != -32768]
        assert np.all(valid % 10 == 0)
        assert result.compression.value == "DEFLATE"
        assert result.tags(ns="IMAGE_STRUCTURE").get("PREDICTOR") == "2"
        assert abs(result.res[0] - 2 * source.res[0]) < 1e-12
        assert abs(result.res[1] - 2 * source.res[1]) < 1e-12

    manifest = json.loads((tmp_path / "hgt_v2.tif.json").read_text(encoding="utf-8"))
    assert manifest["output_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    assert manifest["source_sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()

    captured = capsys.readouterr()
    assert captured.err == ""
    assert "shape: [20, 20]" in captured.out

    assert main(["--src", str(tmp_path / "missing.tif"), "--out", str(out)]) != 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert len(captured.err.splitlines()) == 1
    assert captured.err.startswith("ERROR build_hgt NOT_FOUND:")
    assert " | fix: " in captured.err


def test_build_hgt_same_src_and_out_is_bad_arg(tmp_path, capsys):
    src = tmp_path / "source.tif"
    make_source(src, np.zeros((4, 4), dtype=np.int16))
    before = src.read_bytes()
    assert main(["--src", str(src), "--out", str(src)]) == 2
    captured = capsys.readouterr()
    assert len(captured.err.splitlines()) == 1
    assert captured.err.startswith("ERROR build_hgt BAD_ARG:")
    assert src.read_bytes() == before


def test_build_hgt_odd_dimensions_is_bad_input(tmp_path, capsys):
    src = tmp_path / "odd.tif"
    out = tmp_path / "out.tif"
    make_source(src, np.zeros((5, 6), dtype=np.int16))
    assert main(["--src", str(src), "--out", str(out)]) == 1
    captured = capsys.readouterr()
    assert len(captured.err.splitlines()) == 1
    assert captured.err.startswith("ERROR build_hgt BAD_INPUT:")
    assert not out.exists()


def test_build_hgt_failed_build_keeps_previous_output(tmp_path, capsys):
    src = tmp_path / "empty.tif"
    out = tmp_path / "out.tif"
    make_source(src, np.full((4, 4), -32768, dtype=np.int16))
    out.write_bytes(b"previous output bytes")
    assert main(["--src", str(src), "--out", str(out)]) == 1
    captured = capsys.readouterr()
    assert len(captured.err.splitlines()) == 1
    assert captured.err.startswith("ERROR build_hgt TOOL_FAILED:")
    assert out.read_bytes() == b"previous output bytes"
    assert not list(tmp_path.glob(".*.tmp.tif"))
