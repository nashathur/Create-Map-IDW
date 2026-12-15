import hashlib
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
from shapely.affinity import translate

from tools import build_idkab


def _square(x0, x1):
    return shapely.Polygon([(x0, 0, 7), (x1, 0, 8), (x1, 1, 9), (x0, 1, 10), (x0, 0, 7)])


def _source(path: Path):
    frame = gpd.GeoDataFrame(
        {
            "PROVINSI": pd.Series(["Maluku", "Provinsi X", "Provinsi X", "Provinsi X"], dtype="string"),
            "KABUPATEN": pd.Series(["Maluku", "Two Part", "Two Part", "Next"], dtype="string"),
            "PULAU": pd.Series(["Maluku", "X", "X", "X"], dtype="string"),
            "code": pd.Series([1, 2, 3, 4], dtype="int32"),
            "geometry": [_square(0, 1), _square(1, 2), _square(2, 3), _square(3, 4)],
        },
        crs="EPSG:4326",
    )
    frame.index = pd.Index([41, 12, 73, 8], name="source_row")
    frame.to_feather(path)
    return frame


def test_build_splits_exact_districts_and_shared_grey_edges(tmp_path):
    source_path = tmp_path / "source.feather"
    original = _source(source_path)
    out = tmp_path / "out"

    manifest = build_idkab.build(source_path, out)

    assert len(manifest["keys"]) == 3
    key = build_idkab.district_key("Provinsi X", "Two Part")
    two_part = gpd.read_feather(out / manifest["keys"][key]["file"])
    assert len(two_part) == 2
    assert two_part.index.tolist() == [12, 73]
    assert two_part.index.name == "source_row"
    assert two_part["src_order"].tolist() == [1, 2]
    assert two_part["code"].dtype == original["code"].dtype
    assert two_part["code"].tolist() == [2, 3]
    assert two_part.crs == original.crs
    assert all(shapely.get_coordinate_dimension(geom) == 2 for geom in two_part.geometry)
    for got, src in zip(two_part.geometry, original.geometry.iloc[[1, 2]]):
        assert np.array_equal(shapely.get_coordinates(got), shapely.get_coordinates(shapely.force_2d(src)))

    grey = gpd.read_feather(out / "idkab_v2_grey.feather")
    assert len(grey) == len(original)
    assert grey.index.tolist() == original.index.tolist()
    assert grey.index.name == "source_row"
    assert grey["src_order"].tolist() == [0, 1, 2, 3]
    assert grey.geometry.iloc[0].boundary.intersection(grey.geometry.iloc[1].boundary).length == pytest.approx(1.0)

    index = json.loads((out / "idkab_v2_index.json").read_text(encoding="utf-8"))
    assert index["source_index_name"] == "source_row"
    for metadata in [*index["keys"].values(), index["grey_file"]]:
        data = (out / metadata["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == metadata["sha256"]
        assert len(data) == metadata["size_bytes"]
    assert index["rows"][0]["key"] == build_idkab.district_key("Maluku", "Maluku")


def test_tampered_district_file_emits_one_error_and_fails_check(tmp_path, monkeypatch, capsys):
    source_path = tmp_path / "source.feather"
    _source(source_path)
    out = tmp_path / "out"
    write = build_idkab._atomic_feather

    def tampering_write(frame, path):
        write(frame, path)
        if path.name.startswith("idkab_v2_") and path.name != "idkab_v2_grey.feather":
            changed = gpd.read_feather(path)
            changed.at[changed.index[0], "geometry"] = translate(changed.geometry.iloc[0], xoff=0.01)
            changed.to_feather(path, compression="zstd")

    monkeypatch.setattr(build_idkab, "_atomic_feather", tampering_write)
    result = build_idkab.main(["--source", str(source_path), "--out", str(out)])
    captured = capsys.readouterr()
    assert result != 0
    assert captured.out == ""
    lines = captured.err.strip().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("ERROR build_idkab BAD_INPUT: district build check failed")
    assert "| fix: " in lines[0]


@pytest.mark.parametrize("tamper, message", [
    (lambda frame: frame.rename_axis("other_name"), "index"),
    (lambda frame: frame.set_geometry(
        [shapely.force_3d(g, 5.0) for g in frame.geometry], crs=frame.crs), "not 2D"),
])
def test_index_name_and_z_tampering_fail_check(tmp_path, monkeypatch, capsys, tamper, message):
    source_path = tmp_path / "source.feather"
    _source(source_path)
    out = tmp_path / "out"
    write = build_idkab._atomic_feather

    def tampering_write(frame, path):
        if path.name.startswith("idkab_v2_") and path.name != "idkab_v2_grey.feather":
            frame = tamper(frame.copy())
        write(frame, path)

    monkeypatch.setattr(build_idkab, "_atomic_feather", tampering_write)
    result = build_idkab.main(["--source", str(source_path), "--out", str(out)])
    captured = capsys.readouterr()
    assert result != 0
    assert captured.out == ""
    lines = captured.err.strip().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("ERROR build_idkab BAD_INPUT: district build check failed")
    assert "| fix: " in lines[0]
    assert message in lines[0]
