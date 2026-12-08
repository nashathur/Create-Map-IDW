import contextlib
import sys
import types
from pathlib import Path

import geopandas as gpd
import pandas as pd
from PIL import Image
from shapely.geometry import box

from Main import config
from Main import map_creation
from Main import word


def _stub_colab(monkeypatch, calls):
    google = types.ModuleType("google")
    google.__path__ = []
    colab = types.ModuleType("google.colab")
    colab.files = types.SimpleNamespace(download=calls.append)
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.colab", colab)


def test_in_notebook_kernel_checks_active_kernel(monkeypatch):
    ipython = types.ModuleType("IPython")
    ipython.get_ipython = lambda: None
    monkeypatch.setitem(sys.modules, "IPython", ipython)
    assert config.in_notebook_kernel() is False

    ipython.get_ipython = lambda: object()
    assert config.in_notebook_kernel() is False

    ipython.get_ipython = lambda: types.SimpleNamespace(kernel=object())
    assert config.in_notebook_kernel() is True


def test_in_notebook_kernel_is_false_without_ipython(monkeypatch):
    monkeypatch.setitem(sys.modules, "IPython", None)
    assert config.in_notebook_kernel() is False


def test_csv_export_does_not_download_without_kernel(tmp_path, monkeypatch, capsys):
    calls = []
    _stub_colab(monkeypatch, calls)
    monkeypatch.setattr(map_creation, "in_notebook_kernel", lambda: False)
    monkeypatch.setattr(map_creation.cfg, "output_dir", str(tmp_path))
    monkeypatch.setattr(map_creation.cfg, "output_is_final", True)
    joined = gpd.GeoDataFrame(
        {"LON": [1.0], "LAT": [2.0], "VAL": [10], "PROVINSI": ["X"]},
        geometry=gpd.points_from_xy([1.0], [2.0]), crs="EPSG:4326",
    )
    map_creation._export_csv({"joined_gdf": joined, "value": "VAL", "file_name": "map.png"})
    path = tmp_path / "map.csv"
    assert path.is_file()
    assert calls == []
    out = capsys.readouterr().out
    # The path sits on its own line, not glued to the open \r status line.
    assert f"\nCSV saved to: {path}\n" in out


def test_csv_path_not_printed_from_create_map_temp_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(map_creation, "in_notebook_kernel", lambda: False)
    monkeypatch.setattr(map_creation.cfg, "output_dir", str(tmp_path))
    monkeypatch.setattr(map_creation.cfg, "output_is_final", False)
    joined = gpd.GeoDataFrame(
        {"LON": [1.0], "LAT": [2.0], "VAL": [10]},
        geometry=gpd.points_from_xy([1.0], [2.0]), crs="EPSG:4326",
    )
    map_creation._export_csv({"joined_gdf": joined, "value": "VAL", "file_name": "map.png"})
    assert (tmp_path / "map.csv").is_file()
    assert "CSV saved to" not in capsys.readouterr().out


def test_csv_export_downloads_once_in_kernel(tmp_path, monkeypatch):
    calls = []
    _stub_colab(monkeypatch, calls)
    monkeypatch.setattr(map_creation, "in_notebook_kernel", lambda: True)
    monkeypatch.setattr(map_creation.cfg, "output_dir", str(tmp_path))
    joined = gpd.GeoDataFrame(
        {"LON": [1.0], "LAT": [2.0], "VAL": [10]},
        geometry=gpd.points_from_xy([1.0], [2.0]), crs="EPSG:4326",
    )
    map_creation._export_csv({"joined_gdf": joined, "value": "VAL", "file_name": "map.png"})
    assert calls == [str(tmp_path / "map.csv")]


def _run_word_save(tmp_path, monkeypatch, in_kernel):
    calls = []
    _stub_colab(monkeypatch, calls)
    monkeypatch.setattr(word, "in_notebook_kernel", lambda: in_kernel)
    monkeypatch.setattr(word.cfg, "output_dir", str(tmp_path))
    monkeypatch.setattr(word, "get_full_narration", lambda data: "")
    monkeypatch.setattr(word, "build_table_data", lambda data: None)
    monkeypatch.setattr(word, "status_update", lambda message: None)
    template = tmp_path / "template.docx"
    template.write_bytes(b"stub")
    monkeypatch.setattr(word, "asset_file", lambda name: contextlib.nullcontext(template))

    class DocxTemplate:
        def __init__(self, stream):
            pass
        def init_docx(self):
            pass
        def render(self, context, autoescape):
            pass
        def save(self, path):
            open(path, "wb").write(b"docx")

    docxtpl = types.ModuleType("docxtpl")
    docxtpl.DocxTemplate = DocxTemplate
    docxtpl.InlineImage = lambda *args, **kwargs: object()
    monkeypatch.setitem(sys.modules, "docxtpl", docxtpl)
    monkeypatch.setitem(sys.modules, "docxcompose", types.ModuleType("docxcompose"))
    map_data = {"peta": "P", "tipe": "T", "skala": "Bulanan", "year": 2026,
                "month": 1, "image": Image.new("RGB", (1, 1))}
    path = word.arrange_word(map_data)
    return path, calls


def test_word_save_does_not_download_without_kernel(tmp_path, monkeypatch):
    path, calls = _run_word_save(tmp_path, monkeypatch, False)
    assert path is not None and Path(path).is_file()
    assert calls == []


def test_word_save_downloads_once_in_kernel(tmp_path, monkeypatch):
    path, calls = _run_word_save(tmp_path, monkeypatch, True)
    assert calls == [path]


def test_csv_export_sorts_rows_by_input_index_after_clip_and_sjoin(tmp_path, monkeypatch):
    polygon = gpd.GeoDataFrame(
        {"PROVINSI": ["X"], "KABUPATEN": ["Y"]},
        geometry=[box(0, 0, 5, 5)], crs="EPSG:4326",
    )
    basemaps = {"shp_main": polygon}
    records = pd.DataFrame({"LON": [1, 2, 3], "LAT": [1, 2, 3], "VAL": [10, 20, 30]})

    def export_for(frame, name):
        points = gpd.GeoDataFrame(frame, geometry=gpd.points_from_xy(frame.LON, frame.LAT), crs="EPSG:4326")
        clipped = map_creation.clip_points_to_region(points, basemaps)
        joined = gpd.sjoin(clipped, polygon[["PROVINSI", "KABUPATEN", "geometry"]], predicate="within")
        monkeypatch.setattr(map_creation.cfg, "output_dir", str(tmp_path))
        monkeypatch.setattr(map_creation, "in_notebook_kernel", lambda: False)
        map_creation._export_csv({"joined_gdf": joined, "value": "VAL", "file_name": name + ".png"})
        return pd.read_csv(tmp_path / (name + ".csv"))

    normal = export_for(records, "normal")
    shuffled_input = records.iloc[[2, 0, 1]].reset_index(drop=True)
    shuffled = export_for(shuffled_input, "shuffled")
    assert shuffled["VAL"].tolist() == [30, 10, 20]
    assert sorted(map(tuple, shuffled.drop(columns="geometry", errors="ignore").to_numpy())) == sorted(
        map(tuple, normal.to_numpy())
    )
