#!/usr/bin/env python
"""Run the same Create-Map-IDW map on two code trees and compare captures.

Example:
  python tools/diffcheck.py --old HEAD --new . --spec map.json --out diff-out

Capture expectations derived from processors.py and map_creation.py:
  Prakiraan, Analisis, Probabilistik, Verifikasi, Normal, Bias, and HTH all
  call create_map or create_scatter_map. Both use _prepare_map_context (which
  loads shp_main and clips points), and both perform a predicate='within'
  spatial join. Thus clip, joins, and basemaps are required for every current
  map family, including scatter/HTH. Probabilistik performs those steps six
  times, once for b50/b100/b150/a50/a100/a150. Every run also needs raw and
  final PNGs. Metrics apply only to Verifikasi; CSV applies only when requested;
  Word tables and a .docx apply only with create_word, outside png_only and Bias.
"""
from __future__ import annotations

import argparse
import csv
import contextlib
import datetime as _datetime
import hashlib
import json
import io
import os
import warnings
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tarfile
import traceback


def _jsonable(value):
    import numpy as np
    import pandas as pd
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (np.ndarray, pd.Index)):
        return [_jsonable(v) for v in value.tolist()]
    if isinstance(value, (np.generic,)):
        return _jsonable(value.item())
    if value is pd.NA:
        return {"__na__": True}
    if value is None or isinstance(value, (str, int, float, bool)):
        if isinstance(value, float) and (value != value or abs(value) == float("inf")):
            return {"__float__": repr(value)}
        return value
    try:
        return value.isoformat()
    except Exception:
        return repr(value)


def _frame(frame):
    import shapely
    cols = list(frame.columns)
    geom = frame.geometry.name if hasattr(frame, "geometry") else None
    rows, coordinate_dimensions = [], []
    for _, row in frame.iterrows():
        vals = {}
        for col in cols:
            val = row[col]
            if col == geom:
                vals[col] = None if val is None else shapely.to_wkb(val, output_dimension=2, hex=True)
                if val is not None:
                    try:
                        coordinate_dimensions.append(int(shapely.get_coordinate_dimension(val)))
                    except AttributeError:
                        coordinate_dimensions.append(3 if val.has_z else 2)
            else:
                vals[col] = _jsonable(val)
        rows.append(vals)
    return {"columns": cols, "dtypes": [str(frame[c].dtype) for c in cols],
            "index": [_jsonable(x) for x in frame.index.tolist()],
            "index_dtype": str(frame.index.dtype), "index_name": _jsonable(frame.index.name),
            "rows": rows, "geometry_column": geom,
            "coordinate_dimensions": coordinate_dimensions,
            "crs": str(frame.crs) if hasattr(frame, "crs") else None}


def _write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


_SUBKEYS = ("b50", "b100", "b150", "a50", "a100", "a150")


def _csv_content(data):
    """Normalize line endings and row order while retaining header and duplicates."""
    lines = data.decode("utf-8-sig").splitlines()
    if not lines:
        return b""
    return "\n".join([lines[0], *sorted(lines[1:])]).encode("utf-8")


def _csv_hex(data_hex):
    return _csv_content(bytes.fromhex(data_hex)).hex()


def _canonical(spec):
    """The spec as Main.create_map sets cfg from a resolved entry, given to BOTH sides.

    A monthly map has no dasarian, and maps without a version line (Analisis, Normal)
    take the period as version (Main/run.py _set_cfg). These fields only echo into
    plot_data metadata, but both sides must run the same settings to compare exactly.
    """
    spec = dict(spec)
    if spec.get("skala", "Bulanan") == "Bulanan":
        spec["dasarian"] = None
    if spec["jenis_peta"] in ("Analisis", "Normal"):
        spec["year_ver"], spec["month_ver"] = spec.get("year"), spec.get("month", 1)
        spec["dasarian_ver"] = spec["dasarian"]
    return spec


def _check_delivered(files, capture_dir, captures):
    """Problems with the files create_map returned, checked against this run's captures.

    Each PNG must equal the captured final image of its (sub-)map, and each CSV the bytes
    exported for its sub-map, so a misnamed, swapped or corrupted delivery is caught.
    """
    import numpy as np
    from PIL import Image
    problems = []
    exports = {}
    for item in captures["csv_exports"].values():
        exports.setdefault(item["value"] if item["value"] in _SUBKEYS else "", []).append(item["bytes"])
    for f in files:
        p = Path(f)
        key = next((k for k in _SUBKEYS if p.stem.endswith(f"({k})")), "")
        if p.suffix.lower() == ".png":
            ref = capture_dir / (f"final-result_{key}.png" if key else "final-00.png")
            if not ref.is_file():
                problems.append(f"PNG {p.name}: no captured final image {ref.name}")
                continue
            a = np.asarray(Image.open(p).convert("RGBA"))
            b = np.asarray(Image.open(ref).convert("RGBA"))
            if a.shape != b.shape or not (a == b).all():
                problems.append(f"PNG {p.name}: differs from {ref.name}")
        elif p.suffix.lower() == ".csv":
            if not any(_csv_content(p.read_bytes()) == _csv_content(bytes.fromhex(data_hex))
                       for data_hex in exports.get(key, [])):
                problems.append(f"CSV {p.name}: bytes match no export for sub-map {key or '(single)'}")
    return problems


def _worker(code_dir, spec_path, capture_dir, new_via="execute"):
    code_dir, capture_dir = Path(code_dir).resolve(), Path(capture_dir).resolve()
    capture_dir.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(code_dir))
    os.environ["MPLBACKEND"] = "Agg"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    data_base = os.environ.get("DIFFCHECK_DATA_BASE")
    if data_base:
        os.environ["CREATE_MAP_IDW_DATA_BASE"] = data_base
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    for module_name in [name for name in sys.modules if name == "Main" or name.startswith("Main.")]:
        del sys.modules[module_name]
    import pandas as pd
    import numpy as np
    from PIL import Image
    import Main
    from Main.config import cfg
    import Main.static as static
    import Main.map_creation as mc
    import Main.template as template
    import Main.utils as utils
    import Main.narasi as narasi
    import Main.logger as logger
    _assert_main_tree(Main, code_dir)

    # Freeze package-local clocks used for map filenames and titles.
    fixed = _datetime.datetime(2026, 1, 15, 10, 0, 0)
    class FrozenDateTime(_datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.replace(tzinfo=tz) if tz else fixed
        @classmethod
        def today(cls):
            return fixed
    mc.datetime = template.datetime = logger.datetime = FrozenDateTime
    logger.log_execution = lambda *a, **k: None
    # Keep all Gemini entry points offline and return a fixed narration string.
    narasi._gemini_client = lambda: (_ for _ in ()).throw(RuntimeError("diffcheck Gemini stub"))
    narasi._llm_kabupaten_text = lambda *a, **k: "Narasi Gemini tetap dari stub diffcheck."
    import socket
    def no_network(*args, **kwargs):
        raise RuntimeError("network disabled by diffcheck; provide the local static cache")
    socket.socket.connect = no_network
    socket.create_connection = no_network

    captures = {"clip": [], "joins": [], "basemaps": [], "plot_data": [], "metrics": [], "tables": [], "csv": {}, "csv_exports": {}}
    real_clip = static.clip_points_to_region
    def clip_wrap(*args, **kwargs):
        result = real_clip(*args, **kwargs)
        captures["clip"].append(_frame(result.copy()))
        return result
    static.clip_points_to_region = mc.clip_points_to_region = clip_wrap

    real_basemap = static.get_basemap
    def basemap_wrap(*args, **kwargs):
        result = real_basemap(*args, **kwargs)
        shp = result["shp_main"]
        captures["basemaps"].append(_frame(shp.copy()))
        return result
    static.get_basemap = mc.get_basemap = basemap_wrap

    import geopandas as gpd
    real_sjoin = gpd.sjoin
    def sjoin_wrap(*args, **kwargs):
        result = real_sjoin(*args, **kwargs)
        if kwargs.get("predicate") == "within":
            captures["joins"].append(_frame(result.copy()))
        return result
    gpd.sjoin = sjoin_wrap

    real_metrics = utils.calculate_metrics
    def metrics_wrap(*args, **kwargs):
        result = real_metrics(*args, **kwargs)
        captures["metrics"].append(_jsonable(result))
        return result
    utils.calculate_metrics = metrics_wrap
    # processors imported calculate_metrics directly.
    import Main.processors as processors
    processors.calculate_metrics = metrics_wrap

    def save_plot(plot_data, tag):
        data = {k: _jsonable(v) for k, v in plot_data.items()
                if k in ("province_data", "kabupaten_data", "metrics", "accuracy", "hss", "pss", "value", "peta", "tipe", "skala", "jenis", "year", "month", "dasarian", "year_ver", "month_ver", "dasarian_ver", "nama_wilayah")}
        captures["plot_data"].append(data)
        image = plot_data.get("image")
        if image is not None:
            image.save(capture_dir / f"{tag}.png", format="PNG")
    real_overlay = template.overlay_image
    def overlay_wrap(plot_data):
        subkeys = ("result_b50", "result_b100", "result_b150", "result_a50", "result_a100", "result_a150")
        if all(key in plot_data for key in subkeys):
            for key in subkeys:
                save_plot(plot_data[key], f"raw-{key}")
        else:
            save_plot(plot_data, f"raw-{len(captures['plot_data']):02d}")
        result = real_overlay(plot_data)
        captures.setdefault("overlay_data", []).append({
            k: _jsonable(result[k]) for k in ("province_data", "kabupaten_data", "metrics", "accuracy", "hss", "pss", "value", "peta", "tipe", "skala", "jenis", "year", "month", "dasarian", "year_ver", "month_ver", "dasarian_ver", "nama_wilayah") if k in result
        })
        image = result.get("image")
        if image is not None:
            image.save(capture_dir / f"final-{len(list(capture_dir.glob('final-*.png'))):02d}.png", format="PNG")
        return result
    template.overlay_image = overlay_wrap

    real_csv_export = mc._export_csv
    def csv_export_wrap(plot_data):
        output_dir = Path(cfg.output_dir or capture_dir)
        result = real_csv_export(plot_data)
        value_col = plot_data.get("value")
        stem = Path(plot_data.get("file_name", "export")).stem
        # Newer trees suffix Probabilistik sub-map CSVs with their key; older ones don't.
        path = next((p for p in (output_dir / f"{stem}_{value_col}.csv", output_dir / f"{stem}.csv")
                     if p.is_file()), None)
        if path is not None:
            order = len(captures["csv_exports"]) + 1
            captures["csv_exports"][f"{order:02d}:{value_col or 'unknown'}"] = {
                "order": order,
                "value": value_col,
                "name": path.name,
                "bytes": path.read_bytes().hex(),
            }
        return result
    mc._export_csv = csv_export_wrap

    real_table = narasi.build_table_data
    def table_wrap(*args, **kwargs):
        result = real_table(*args, **kwargs)
        # Wrapped so a call that returns None (district-level reports have no table) still counts
        # as captured evidence and is compared, instead of reading as a missing channel.
        captures["tables"].append({"result": _jsonable(result)})
        return result
    narasi.build_table_data = table_wrap
    import Main.word as word
    word.build_table_data = table_wrap

    # Put all generated files into this side's capture directory.
    cfg.output_dir = str(capture_dir)
    for name in ("jenis_peta", "skala_peta", "wilayah", "year", "month", "dasarian", "year_ver", "month_ver", "dasarian_ver", "hgt", "png_only", "export_csv", "create_word", "verif_mode", "nama_stasiun", "file_prakiraan", "file_analisis", "file_hth", "kolom", "kolom_pembanding"):
        if name in spec:
            setattr(cfg, name, spec[name])
    has_region_api = hasattr(static, "resolve_region")
    if "wilayah" in spec:
        cfg.wilayah, cfg.provinsi, cfg.kabupaten = spec["wilayah"], None, None
    elif "provinsi" in spec or "kabupaten" in spec:
        provinsi, kabupaten = spec.get("provinsi", []), spec.get("kabupaten", [])
        provinsi = provinsi.split(",") if isinstance(provinsi, str) else list(provinsi or [])
        kabupaten = kabupaten.split(",") if isinstance(kabupaten, str) else list(kabupaten or [])
        if has_region_api:
            cfg.wilayah, cfg.provinsi, cfg.kabupaten = None, provinsi, kabupaten
        else:
            cfg.wilayah = ", ".join(str(x).strip() for x in provinsi + kabupaten if str(x).strip())
    warnings.filterwarnings("ignore", message="cfg.wilayah is deprecated", category=FutureWarning)
    cfg.tipe_peta = [spec["tipe"]]
    cfg.ask_upload = False
    cfg.stress_test = False
    cfg.skip_logging = True

    # Record CSV bytes and suppress possible display/network helpers; static inputs must be cached locally.
    old_cwd = os.getcwd()
    os.chdir(capture_dir)
    try:
        if new_via == "create_map":
            from Main.filenames import MAPS
            code = next((key for key, pair in MAPS.items()
                         if pair == (spec["jenis_peta"], spec["tipe"])), None)
            if spec["jenis_peta"] == "Normal":
                code = "NOR"
            if code is None:
                raise ValueError(f"No map code for {spec['jenis_peta']!r} / {spec['tipe']!r}")
            paths, entry = {}, {
                "code": code, "skala": spec.get("skala", "Bulanan"),
                "year": spec.get("year"), "month": spec.get("month", 1),
                "dasarian": spec.get("dasarian"), "year_ver": spec.get("year_ver"),
                "month_ver": spec.get("month_ver"), "dasarian_ver": spec.get("dasarian_ver"),
                "kolom": spec.get("kolom"), "kolom_pembanding": spec.get("kolom_pembanding"),
                "opsi": {"png": spec.get("png_only", False), "laut": spec.get("hgt", cfg.hgt),
                         "word": spec.get("create_word", False), "csv": spec.get("export_csv", False),
                         "verif_mode": spec.get("verif_mode", "kuantitatif"),
                         "stasiun": spec.get("nama_stasiun") or cfg.nama_stasiun},
            }
            if code not in ("NOR", "VER", "BIAS"):
                if spec.get("file_prakiraan"):
                    entry["role"], entry["file"] = "prakiraan", "main"
                    paths["main"] = spec["file_prakiraan"]
                elif spec.get("file_analisis"):
                    entry["role"], entry["file"] = "analisis", "main"
                    paths["main"] = spec["file_analisis"]
                elif spec.get("file_hth"):
                    entry["role"], entry["file"] = "hth", "main"
                    paths["main"] = spec["file_hth"]
            elif code in ("VER", "BIAS"):
                entry["file"], entry["file_pembanding"] = "main", "compare"
                paths["main"] = spec.get("file_prakiraan")
                paths["compare"] = spec.get("file_analisis")
            import Main.run as run_module
            real_run_execute = run_module.execute
            def capture_run_execute(*args):
                result = real_run_execute(*args)
                if isinstance(result, dict) and (cfg.png_only or args[0] == "Bias"):
                    subkeys = ("result_b50", "result_b100", "result_b150", "result_a50", "result_a100", "result_a150")
                    if all(key in result for key in subkeys):
                        for key in subkeys:
                            sub = result[key]
                            save_plot(sub, f"raw-{key}")
                            if sub.get("image") is not None:
                                sub["image"].save(capture_dir / f"final-{key}.png", format="PNG")
                    elif result.get("image") is not None:
                        save_plot(result, "raw-00")
                        result["image"].save(capture_dir / "final-00.png", format="PNG")
                return result
            run_module.execute = capture_run_execute
            if "wilayah" in spec and "provinsi" not in spec and "kabupaten" not in spec:
                raise ValueError("--new-via create_map requires spec provinsi and/or kabupaten; it has no legacy wilayah path")
            _, delivered, _ = Main.create_map(entry, paths, provinsi=spec.get("provinsi", []), kabupaten=spec.get("kabupaten", []),
                                              out_dir=str(capture_dir / "run"))
            result = None
            captures["delivered_problems"] = _check_delivered(delivered, capture_dir, captures)
        else:
            result = Main.execute(spec["jenis_peta"], spec["tipe"], spec.get("skala", "Bulanan"), spec.get("month", 1))
        if isinstance(result, dict):
            # png_only and Bias return raw map data without calling overlay_image.
            subkeys = ("result_b50", "result_b100", "result_b150", "result_a50", "result_a100", "result_a150")
            if all(key in result for key in subkeys) and not captures["plot_data"]:
                for key in subkeys:
                    sub = result[key]
                    save_plot(sub, f"raw-{key}")
                    if sub.get("image") is not None:
                        sub["image"].save(capture_dir / f"final-{key}.png", format="PNG")
            elif result.get("image") is not None and not captures["plot_data"]:
                save_plot(result, "raw-00")
                result["image"].save(capture_dir / "final-00.png", format="PNG")
        for path in sorted(capture_dir.rglob("*.csv")):
            captures["csv"][path.name] = path.read_bytes().hex()
        if spec.get("create_word") and not spec.get("png_only") and spec["jenis_peta"] != "Bias":
            docs = sorted(capture_dir.rglob("*.docx"))
            captures["word"] = _word_contents(docs[0]) if docs else None
    finally:
        os.chdir(old_cwd)
    _write_json(capture_dir / "captures.json", captures)
    sha = os.environ.get("DIFFCHECK_GIT_SHA")
    try:
        sha = sha or subprocess.check_output(["git", "-C", str(code_dir), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        pass
    versions = {}
    for pkg in ("numpy", "pandas", "geopandas", "Pillow"):
        try:
            from importlib.metadata import version
            versions[pkg] = version(pkg)
        except Exception:
            versions[pkg] = "unknown"
    _write_json(capture_dir / "meta.json", {"git_sha": sha, "python": sys.version, "versions": versions, "package_version": Main.__version__})


def _image_diff(left, right, out_path):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(left).convert("RGBA"))
    b = np.asarray(Image.open(right).convert("RGBA"))
    shape_changed = a.shape != b.shape
    h, w = max(a.shape[0], b.shape[0]), max(a.shape[1], b.shape[1])
    aa, bb = np.zeros((h, w, 4), dtype=np.uint8), np.zeros((h, w, 4), dtype=np.uint8)
    aa[:a.shape[0], :a.shape[1]] = a
    bb[:b.shape[0], :b.shape[1]] = b
    delta = np.abs(aa.astype(np.int16) - bb.astype(np.int16))
    changed = np.any(delta != 0, axis=2)
    if shape_changed:
        present_a, present_b = np.zeros((h, w), bool), np.zeros((h, w), bool)
        present_a[:a.shape[0], :a.shape[1]] = True
        present_b[:b.shape[0], :b.shape[1]] = True
        changed |= present_a != present_b
    Image.fromarray((changed.astype(np.uint8) * 255)).save(out_path)
    regions = []
    for gy in range(4):
        for gx in range(4):
            y0, y1 = gy*h//4, (gy+1)*h//4
            x0, x1 = gx*w//4, (gx+1)*w//4
            yy, xx = np.where(changed[y0:y1, x0:x1])
            count = int(len(xx))
            if count:
                regions.append({"region": f"r{gy+1}c{gx+1}", "changed_pixels": count,
                                "bbox": [int(xx.min()+x0), int(yy.min()+y0), int(xx.max()+x0), int(yy.max()+y0)]})
            else:
                regions.append({"region": f"r{gy+1}c{gx+1}", "changed_pixels": 0, "bbox": None})
    return {"identical": not bool(changed.any()), "shape": [list(a.shape), list(b.shape)] if shape_changed else None,
            "different_pixels": int(changed.sum()),
            "max_channel_difference": max(int(delta.max()), 255 if shape_changed else 0), "regions": regions}


def _assert_main_tree(main_module, code_dir):
    root = Path(code_dir).resolve()
    modules = {"Main": main_module}
    modules.update({name: module for name, module in sys.modules.items()
                    if name.startswith("Main.") and module is not None})
    for name, module in modules.items():
        filename = getattr(module, "__file__", None)
        if not filename:
            raise RuntimeError(f"{name} has no __file__; expected imports from {root}")
        path = Path(filename).resolve()
        try:
            path.relative_to(root)
        except ValueError:
            raise RuntimeError(f"{name} imported from outside selected code tree: {path} (expected under {root})")


def _word_contents(path):
    from docx import Document
    document = Document(str(path))
    return {
        "paragraphs": [paragraph.text for paragraph in document.paragraphs],
        "tables": [[[cell.text for cell in row.cells] for row in table.rows] for table in document.tables],
    }


def _without_dimensions(value):
    if isinstance(value, dict):
        return {key: _without_dimensions(item) for key, item in value.items() if key != "coordinate_dimensions"}
    if isinstance(value, list):
        return [_without_dimensions(item) for item in value]
    return value


def _item_count(value):
    if isinstance(value, list):
        return sum(_item_count(item) for item in value)
    if isinstance(value, dict):
        if "rows" in value and isinstance(value["rows"], list):
            return len(value["rows"])
        return len(value)
    return 1 if value is not None else 0


def _record_count(value):
    return len(value) if isinstance(value, (list, dict)) else (1 if value is not None else 0)


def _dimension_values(value):
    found = []
    if isinstance(value, dict):
        if "coordinate_dimensions" in value:
            found.extend(value["coordinate_dimensions"])
        for item in value.values():
            found.extend(_dimension_values(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_dimension_values(item))
    return found


def _accepted_basemap_z_drop(old, new):
    """Only accept complete 3D-to-2D basemap captures with every other field exact."""
    if not isinstance(old, list) or not isinstance(new, list) or not old or len(old) != len(new):
        return False
    for before, after in zip(old, new):
        dims_before = before.get("coordinate_dimensions", [])
        dims_after = after.get("coordinate_dimensions", [])
        if (not dims_before or not dims_after
                or any(dim != 3 for dim in dims_before)
                or any(dim != 2 for dim in dims_after)):
            return False
        if len(dims_before) != len(dims_after) or _without_dimensions(before) != _without_dimensions(after):
            return False
    return True


def _first_csv_row(a_hex, b_hex):
    a, b = bytes.fromhex(a_hex).decode("utf-8-sig").splitlines(), bytes.fromhex(b_hex).decode("utf-8-sig").splitlines()
    for i, (x, y) in enumerate(zip(a, b), 1):
        if x != y:
            return i, x, y
    return min(len(a), len(b)) + 1, a[min(len(a), len(b)):] or "<EOF>", b[min(len(a), len(b)):] or "<EOF>"


def _first_difference(a, b, path="$ "):
    if type(a) is not type(b):
        return f"{path.rstrip()}: {type(a).__name__} != {type(b).__name__}"
    if isinstance(a, dict):
        keys = sorted(set(a) | set(b))
        for key in keys:
            if key not in a or key not in b:
                return f"{path}{key}: missing on one side"
            found = _first_difference(a[key], b[key], f"{path}{key}.")
            if found:
                return found
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path.rstrip('. ')}: length {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            found = _first_difference(x, y, f"{path}[{i}].")
            if found:
                return found
        return None
    if a == b:
        return None
    where = path.rstrip('. ')
    if where.endswith("bytes") and isinstance(a, str) and isinstance(b, str):
        try:  # CSV captures are hex bytes: show the first differing line, not the hex
            row, x, y = _first_csv_row(a, b)
            return f"{where}: first differing CSV line {row}: {_short(x)} != {_short(y)}"
        except ValueError:
            pass
    return f"{where}: {_short(a)} != {_short(b)}"


def _short(value, limit=160):
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + f"... ({len(text)} chars)"


def _compare(left, right, spec_name, spec, allow_pixels, report_dir, new_via="execute"):
    a, b = json.loads((left / "captures.json").read_text(encoding="utf-8")), json.loads((right / "captures.json").read_text(encoding="utf-8"))
    failed = False
    accepted_differences = []
    lines = [f"SPEC {spec_name}"]
    probabilistic = spec["jenis_peta"] == "Probabilistik"
    expected_runs = 6 if probabilistic else 1
    requested = {
        "clip": True, "joins": True, "basemaps": True, "plot_data": True,
        "overlay_data": not spec.get("png_only") and spec["jenis_peta"] != "Bias",
        "metrics": spec["jenis_peta"] == "Verifikasi",
        "csv": bool(spec.get("export_csv")),
        "tables": bool(spec.get("create_word") and not spec.get("png_only") and spec["jenis_peta"] != "Bias"),
        "word": bool(spec.get("create_word") and not spec.get("png_only") and spec["jenis_peta"] != "Bias"),
    }
    expected_counts = {"clip": expected_runs, "joins": expected_runs, "basemaps": expected_runs,
                       "plot_data": expected_runs, "overlay_data": 1,
                       "metrics": 1, "tables": 1, "word": 1,
                       "csv": 6 if probabilistic else 1}
    for key in ("clip", "joins", "basemaps", "plot_data", "overlay_data", "metrics", "tables", "csv", "word"):
        if not requested[key]:
            lines.append(f"  {key}: SKIPPED (not requested)")
            continue
        av, bv = a.get(key), b.get(key)
        left_count, right_count = _item_count(av), _item_count(bv)
        left_records, right_records = _record_count(av), _record_count(bv)
        expected_count = expected_counts[key]
        if key == "csv":
            if new_via == "create_map":
                def content_only(capture):
                    exports = capture.get("csv_exports", {})
                    return {"exports": [{"order": item["order"], "value": item["value"], "bytes": _csv_hex(item["bytes"])}
                                        for item in sorted(exports.values(), key=lambda item: item["order"])]}
                av, bv = content_only(a), content_only(b)
            else:
                def normalized(capture):
                    files = {name: _csv_hex(data_hex) for name, data_hex in capture.get("csv", {}).items()}
                    exports = {key: dict(item, bytes=_csv_hex(item["bytes"]))
                               for key, item in capture.get("csv_exports", {}).items()}
                    return {"files": files, "exports": exports}
                av, bv = normalized(a), normalized(b)
            if new_via == "create_map":
                left_count, right_count = len(av["exports"]), len(bv["exports"])
            else:
                left_count = len(av["exports"]) if probabilistic else len(av["files"])
                right_count = len(bv["exports"]) if probabilistic else len(bv["files"])
            left_records, right_records = left_count, right_count
        if key == "word":
            left_count = 1 if av is not None else 0
            right_count = 1 if bv is not None else 0
            left_records, right_records = left_count, right_count
        if key == "metrics":
            expected_count = 1
        missing = left_count == 0 or right_count == 0 or left_records < expected_count or right_records < expected_count
        av_xy, bv_xy = _without_dimensions(av), _without_dimensions(bv)
        equal = av_xy == bv_xy
        dimension_values_a, dimension_values_b = _dimension_values(av), _dimension_values(bv)
        dimensions_a, dimensions_b = sorted(set(dimension_values_a)), sorted(set(dimension_values_b))
        dimension_change = dimension_values_a != dimension_values_b
        z_dropped = key == "basemaps" and _accepted_basemap_z_drop(av, bv)
        if z_dropped:
            lines.append("  basemaps: z dropped (3D -> 2D), XY exact (accepted, plan C2.1)")
            accepted_differences.append("basemaps coordinate_dimensions: 3D -> 2D; XY and all other fields exact")
        elif dimension_change:
            lines.append(f"  {key}: WARN coordinate dimensions {dimensions_a} != {dimensions_b} (XY compared in 2D)")
        if missing:
            lines.append(f"  {key}: MISSING (old {left_count}/{expected_count}; new {right_count}/{expected_count})")
            failed = True
            continue
        if key == "csv" and not equal:
            filenames = sorted(set(av) | set(bv))
            detail = f" ({_first_difference(av_xy, bv_xy)})"
            lines.append(f"  {key}: DIFF{detail}")
        else:
            detail = "" if equal else f" ({_first_difference(av_xy, bv_xy)})"
            count = left_count if left_count == right_count else f"old {left_count}; new {right_count}"
            lines.append(f"  {key}: {'OK' if equal else 'DIFF'} ({count} rows/items){detail}")
        failed |= (not equal or dimension_change) and not z_dropped
    left_images, right_images = sorted(left.glob("*.png")), sorted(right.glob("*.png"))
    for label, prefix, expected in (("raw PNGs", "raw-", expected_runs), ("final PNGs", "final-", 1)):
        files = [p for p in left_images if p.name.startswith(prefix)]
        right_files = [p for p in right_images if p.name.startswith(prefix)]
        if len(files) < expected or len(right_files) < expected:
            lines.append(f"  {label}: MISSING (old {len(files)}/{expected}; new {len(right_files)}/{expected})")
            failed = True
        else:
            lines.append(f"  {label}: OK ({len(files)} rows/items)")
    li = {p.name:p for p in left_images}; ri = {p.name:p for p in right_images}
    for name in sorted(set(li) | set(ri)):
        if name not in li or name not in ri:
            lines.append(f"  image {name}: DIFF (missing on one side)"); failed = True; continue
        diff = _image_diff(li[name], ri[name], report_dir / f"{spec_name}-{name.replace('.png','')}-diff.png")
        lines.append(f"  image {name}: {'IDENTICAL' if diff['identical'] else 'DIFF'}; pixels={diff['different_pixels']}; max_channel={diff['max_channel_difference']}")
        for region in diff["regions"]:
            lines.append(f"    {region['region']}: {region['changed_pixels']} changed; bbox={region['bbox']}")
        failed |= not diff["identical"] and not allow_pixels
    if new_via == "create_map":
        problems = b.get("delivered_problems")
        if problems is None:
            lines.append("  delivered files: DIFF (not checked)"); failed = True
        elif problems:
            lines.extend(f"  delivered files: DIFF ({p})" for p in problems); failed = True
        else:
            lines.append("  delivered files: OK (each matches its captured image or export)")
    report_dir.mkdir(parents=True, exist_ok=True)
    _write_json(report_dir / "report.json", {
        "spec": spec_name,
        "z_dropped": bool(accepted_differences),
        "accepted_differences": accepted_differences,
        "failed": failed,
        "lines": lines,
    })
    return lines, failed


def _error(code, what, fix, log=None):
    one_line = lambda value: str(value).replace("\r", " ").replace("\n", " ")
    print(f"ERROR diffcheck {code}: {one_line(what)} | fix: {one_line(fix)} | log: {one_line(log or '-')}", file=sys.stderr)


def main(argv=None):
    if argv is None and len(sys.argv) > 1 and sys.argv[1] == "--_worker":
        try:
            _worker(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else "execute")
            return 0
        except Exception:
            traceback.print_exc()
            return 1
    parser = argparse.ArgumentParser(description="Run one map on two code trees and compare exact data and pixels.", epilog='Example: python tools/diffcheck.py --old HEAD --new . --spec map.json --out diff-out')
    parser.add_argument("--old", required=True, help="git ref (commit/branch/tag) or directory")
    parser.add_argument("--new", required=True, help="git ref (commit/branch/tag) or directory")
    group = parser.add_mutually_exclusive_group(required=False)
    group.add_argument("--spec", help="JSON object describing one map")
    group.add_argument("--spec-list", help="JSON list of map spec objects")
    parser.add_argument("--jenis-peta", help="map family, e.g. Prakiraan or Analisis")
    parser.add_argument("--tipe", help="map type, e.g. Curah Hujan, Sifat Hujan, or SPI")
    parser.add_argument("--skala", default="Bulanan")
    for field in ("year", "month", "dasarian", "year-ver", "month-ver", "dasarian-ver"):
        parser.add_argument("--" + field, dest=field.replace("-", "_"), type=int)
    parser.add_argument("--wilayah")
    parser.add_argument("--provinsi")
    parser.add_argument("--kabupaten")
    parser.add_argument("--hgt", action="store_true")
    parser.add_argument("--png-only", action="store_true")
    parser.add_argument("--export-csv", action="store_true")
    parser.add_argument("--create-word", action="store_true")
    parser.add_argument("--verif-mode", default="kuantitatif")
    parser.add_argument("--nama-stasiun")
    for field in ("file-prakiraan", "file-analisis", "file-hth"):
        parser.add_argument("--" + field, dest=field.replace("-", "_"))
    parser.add_argument("--out", default="diffcheck-out", help="output directory for captures and report")
    parser.add_argument("--allow-pixel-change", action="store_true", help="report pixel diffs without failing")
    parser.add_argument("--new-via", choices=("execute", "create_map"), default="execute",
                        help="run the new side through Main.create_map instead of Main.execute")
    parse_stderr = io.StringIO()
    try:
        with contextlib.redirect_stderr(parse_stderr):
            args = parser.parse_args(argv)
    except SystemExit as exc:
        if exc.code == 0:
            return 0
        message = parse_stderr.getvalue().strip().splitlines()
        _error("BAD_ARG", message[-1] if message else "invalid arguments", "run --help and provide --old, --new, and one spec option")
        return 2
    try:
        spec_base = Path(args.spec or args.spec_list).expanduser().resolve().parent if (args.spec or args.spec_list) else Path.cwd()
        if args.spec or args.spec_list:
            specs = json.loads(Path(args.spec or args.spec_list).expanduser().read_text(encoding="utf-8"))
            if args.spec:
                specs = [specs]
        elif args.jenis_peta and args.tipe and (args.wilayah or args.provinsi or args.kabupaten):
            specs = [{k: v for k, v in vars(args).items() if k not in ("old", "new", "spec", "spec_list", "out", "allow_pixel_change") and v is not None}]
        else:
            raise ValueError("provide --spec/--spec-list or --jenis-peta, --tipe, and a region")
        if not isinstance(specs, list) or not specs or any(not isinstance(s, dict) for s in specs):
            raise ValueError("spec must be a JSON object or non-empty list of objects")
        required = ("jenis_peta", "tipe")
        for i, spec in enumerate(specs):
            missing = [k for k in required if k not in spec]
            if not any(k in spec for k in ("wilayah", "provinsi", "kabupaten")):
                missing.append("provinsi or kabupaten (or legacy wilayah)")
            if missing:
                raise ValueError(f"spec {i+1} missing {', '.join(missing)}")
            for field in ("file_prakiraan", "file_analisis", "file_hth"):
                if spec.get(field):
                    fixture = Path(spec[field]).expanduser()
                    if not fixture.is_absolute():
                        fixture = spec_base / fixture
                    fixture = fixture.resolve()
                    if not fixture.is_file():
                        raise ValueError(f"spec {i+1} {field} does not exist: {fixture}")
                    spec[field] = str(fixture)
    except Exception as exc:
        _error("BAD_ARG", str(exc), "provide a readable JSON spec with jenis_peta, tipe, and region fields")
        return 2
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "logs").mkdir(exist_ok=True)
    # Keep git metadata and temporary specs under the authorized worktree on Windows.
    temp_root = Path(tempfile.mkdtemp(prefix=".diffcheck-tmp-", dir=str(Path.cwd())))
    worktrees = []
    def resolve_source(source, label):
        path = Path(source).expanduser()
        if path.is_dir():
            resolved = path.resolve()
            try:
                sha = subprocess.check_output(["git", "-C", str(resolved), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
            except Exception:
                sha = None
            return resolved, sha
        try:
            root = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True, stderr=subprocess.DEVNULL).strip()
            dest = temp_root / f"{label}-tree"
            add = subprocess.run(["git", "-C", root, "worktree", "add", "--detach", str(dest), source], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if add.returncode == 0:
                worktrees.append((root, dest))
                sha = subprocess.check_output(["git", "-C", str(dest), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
                return dest, sha
            # Linked worktrees write to the common .git dir. When that is outside
            # the writable workspace, use an equivalent detached source snapshot.
            archived = subprocess.run(["git", "-C", root, "archive", "--format=tar", source], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if archived.returncode:
                raise RuntimeError(archived.stderr.decode("utf-8", "replace").strip() or "git archive failed")
            dest.mkdir(parents=True, exist_ok=True)
            with tarfile.open(fileobj=io.BytesIO(archived.stdout), mode="r:") as archive:
                if hasattr(tarfile, "data_filter"):
                    archive.extractall(dest, filter="data")
                else:
                    archive.extractall(dest)
            sha = subprocess.check_output(["git", "-C", root, "rev-parse", source], text=True, stderr=subprocess.DEVNULL).strip()
            return dest, sha
        except Exception as exc:
            raise FileNotFoundError(f"not a directory or resolvable git ref: {source} ({exc})")
    try:
        sources = {"old": resolve_source(args.old, "old"), "new": resolve_source(args.new, "new")}
        reports = []
        failed = False
        env = os.environ.copy()
        env["MPLBACKEND"] = "Agg"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        for ix, spec in enumerate(specs, 1):
            name = f"spec-{ix:02d}"
            side_dirs = {}
            for side in ("old", "new"):
                code_dir, source_sha = sources[side]
                cap = out / name / side
                if cap.exists():
                    shutil.rmtree(cap)
                cap.mkdir(parents=True, exist_ok=True)
                side_dirs[side] = cap
                payload = temp_root / f"{name}-{side}.json"
                _write_json(payload, _canonical(spec) if args.new_via == "create_map" else spec)
                worker_via = args.new_via if side == "new" else "execute"
                command = [sys.executable, str(Path(__file__).resolve()), "--_worker", str(code_dir), str(payload), str(cap), worker_via]
                child_env = env.copy()
                if source_sha:
                    child_env["DIFFCHECK_GIT_SHA"] = source_sha
                proc = subprocess.run(command, cwd=str(code_dir), env=child_env, text=True, capture_output=True)
                if proc.returncode:
                    log = out / "logs" / f"{name}-{side}.stderr.log"
                    log.write_text(proc.stderr or proc.stdout, encoding="utf-8")
                    tell = (proc.stderr or proc.stdout or "subprocess exited without diagnostic").strip().splitlines()[-1]
                    _error("TOOL_FAILED", f"{side} subprocess failed: {tell}", f"inspect the subprocess traceback and ensure local static assets are cached", log)
                    return 1
            lines, diff = _compare(side_dirs["old"], side_dirs["new"], name, spec, args.allow_pixel_change, out / name, args.new_via)
            reports.extend(lines); failed |= diff
        if args.new_via == "create_map":
            channels = "clip, joins, basemaps, plot_data, overlay_data, metrics, tables, CSV contents, Word contents, raw/final PNGs"
            reports.append(f"create_map capture channels compared: {channels}; result: {'equal' if not failed else 'differences reported above'}")
        if any(spec.get("export_csv") for spec in specs):
            reports.append("CSV row order ignored: rows now follow the input file's order, older trees wrote platform-dependent STRtree order")
        print("\n".join(reports))
        (out / "report.txt").write_text("\n".join(reports) + "\n", encoding="utf-8")
        _write_json(out / "report.json", {
            "failed": failed,
            "accepted_differences": [line.strip() for line in reports if "accepted, plan C2.1" in line],
            "lines": reports,
        })
        return 1 if failed else 0
    except FileNotFoundError as exc:
        _error("NOT_FOUND", str(exc), "check the path or git ref")
        return 1
    except Exception as exc:
        log = out / "logs" / "diffcheck-internal.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        _error("INTERNAL", str(exc), "inspect the detailed log and check the spec", log)
        return 1
    finally:
        for root, path in reversed(worktrees):
            subprocess.run(["git", "-C", root, "worktree", "remove", "--force", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
