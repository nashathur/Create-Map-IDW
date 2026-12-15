"""Build the v2 district and national grey boundary assets."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import uuid
import warnings
from pathlib import Path
from typing import Any


class BuildError(Exception):
    def __init__(self, code: str, message: str, fix: str):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fix = fix


def _imports():
    warnings.filterwarnings("ignore", category=FutureWarning, message=r"pyarrow\.feather.*deprecated as of 24\.0\.0.*")
    warnings.filterwarnings("ignore", category=UserWarning, message=r"Geometry is in a geographic CRS.*")
    try:
        import geopandas as gpd
        import numpy as np
        import pandas as pd
        import pyarrow
        import shapely
    except Exception as exc:
        raise BuildError("TOOL_FAILED", f"required build library could not be imported ({exc})", "activate the work environment and install the project build dependencies") from exc
    return gpd, np, pd, pyarrow, shapely


def _check_versions(shapely):
    try:
        version = tuple(int(part) for part in shapely.__version__.split(".")[:2])
        geos = tuple(int(part) for part in shapely.geos_version)
    except Exception as exc:
        raise BuildError("TOOL_FAILED", f"could not determine Shapely/GEOS versions ({exc})", "use Shapely >= 2.1 and GEOS >= 3.12") from exc
    if version < (2, 1) or geos < (3, 12):
        raise BuildError("TOOL_FAILED", f"Shapely {shapely.__version__} / GEOS {shapely.geos_version_string} is too old", "use Shapely >= 2.1 and GEOS >= 3.12")


def _slug_part(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", text)).strip("_")


def district_key(province: Any, district: Any) -> str:
    return f"{_slug_part(province)}__{_slug_part(district)}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_bytes(path: Path, payload: bytes):
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_bytes(payload)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _atomic_feather(frame, path: Path):
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        frame.to_feather(tmp, compression="zstd")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _json_value(value: Any):
    if hasattr(value, "item"):
        value = value.item()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, tuple):
        return [_json_value(v) for v in value]
    return str(value)


def _same_value(left, right, pd) -> bool:
    try:
        if pd.isna(left) and pd.isna(right):
            return True
    except (TypeError, ValueError):
        pass
    try:
        value = left == right
        return bool(value) if not hasattr(value, "all") else bool(value.all())
    except Exception:
        return False


def _same_index(actual, expected) -> bool:
    return (actual.equals(expected) and actual.name == expected.name
            and actual.names == expected.names and actual.dtype == expected.dtype)


def _verify_district(source, original_geoms, path: Path, source_orders, gpd, np, pd, shapely):
    """Check one district file against the source frame and against the untouched source geometries."""
    try:
        actual = gpd.read_feather(path)
        expected = source.iloc[source_orders].copy()
        actual = actual.sort_values("src_order", kind="stable")
        expected["src_order"] = source_orders
        if actual["src_order"].tolist() != list(source_orders):
            raise ValueError("src_order values differ")
        if actual.crs != source.crs:
            raise ValueError("CRS differs")
        if not _same_index(actual.index, expected.index):
            raise ValueError("index values, index name or index dtype differ")
        if list(actual.columns) != list(expected.columns):
            raise ValueError("columns differ")
        for column in expected.columns:
            if column == actual.geometry.name:
                continue
            left, right = actual[column], expected[column]
            if left.dtype != right.dtype:
                raise ValueError(f"attribute dtype differs for {column}")
            if not all(_same_value(a, b, pd) for a, b in zip(left.tolist(), right.tolist())):
                raise ValueError(f"attribute values differ for {column}")
        actual_geoms = actual.geometry.to_numpy()
        # Baseline: the geometries as read from the source file, before any processing (only Z may go).
        expected_geoms = original_geoms[list(source_orders)]
        for pos, (got, want) in enumerate(zip(actual_geoms, expected_geoms)):
            if got is not None and shapely.get_coordinate_dimension(got) != 2:
                raise ValueError(f"geometry is not 2D at source row {source_orders[pos]}")
            if shapely.to_wkb(got, output_dimension=2) != shapely.to_wkb(want, output_dimension=2):
                raise ValueError(f"geometry WKB differs at source row {source_orders[pos]}")
            if not np.array_equal(shapely.get_coordinates(got), shapely.get_coordinates(want)):
                raise ValueError(f"XY coordinates differ at source row {source_orders[pos]}")
    except Exception as exc:
        raise BuildError("BAD_INPUT", f"district build check failed for {path.name}: {exc}", "remove partial outputs and check the source feather and GeoPandas/Arrow versions") from exc


def _verify_grey(source, path: Path, gpd, pd, shapely):
    try:
        actual = gpd.read_feather(path)
        if actual.crs != source.crs:
            raise ValueError("CRS differs")
        if not _same_index(actual.index, source.index):
            raise ValueError("index values, index name or index dtype differ")
        if list(actual.columns) != list(source.columns):
            raise ValueError("columns differ")
        for column in source.columns:
            if column == actual.geometry.name:
                continue
            if actual[column].dtype != source[column].dtype:
                raise ValueError(f"attribute dtype differs for {column}")
            if not all(_same_value(a, b, pd) for a, b in zip(actual[column].tolist(), source[column].tolist())):
                raise ValueError(f"attribute values differ for {column}")
        if actual["src_order"].tolist() != source["src_order"].tolist():
            raise ValueError("src_order values differ")
        if any(shapely.get_coordinate_dimension(geom) != 2 for geom in actual.geometry):
            raise ValueError("grey geometries are not all 2D")
    except Exception as exc:
        raise BuildError("BAD_INPUT", f"grey build check failed for {path.name}: {exc}", "remove partial outputs and check the source feather and simplification result") from exc


def _plot_geometries(ax, geometries, facecolor, edgecolor="#555555", linewidth=0.28):
    for geom in geometries:
        if geom is None or geom.is_empty:
            continue
        parts = getattr(geom, "geoms", [geom])
        for part in parts:
            if part.geom_type == "Polygon":
                x, y = part.exterior.xy
                ax.fill(x, y, facecolor=facecolor, edgecolor=edgecolor, linewidth=linewidth, zorder=2)
                for ring in part.interiors:
                    x, y = ring.xy
                    ax.fill(x, y, facecolor="white", edgecolor=edgecolor, linewidth=linewidth, zorder=2)
            elif part.geom_type == "LineString":
                x, y = part.xy
                ax.plot(x, y, color=edgecolor, linewidth=linewidth, zorder=2)


def _visible(geometries, extent):
    bounds = geometries.bounds
    minx, maxx, miny, maxy = extent
    visible = (bounds["minx"] <= maxx) & (bounds["maxx"] >= minx) & (bounds["miny"] <= maxy) & (bounds["maxy"] >= miny)
    return geometries.loc[visible]


def _render(source, index, out_dir: Path, render_dir: Path, gpd, np, pd, shapely, render_district=None):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        raise BuildError("TOOL_FAILED", f"matplotlib could not be imported ({exc})", "activate the work environment with matplotlib available") from exc
    render_dir.mkdir(parents=True, exist_ok=True)
    rows = index["rows"]
    selected_provinces = {"Papua Barat", "Papua Barat Daya"}
    selected_orders = [row["src_order"] for row in rows if row["PROVINSI"] in selected_provinces]
    province_keys = dict.fromkeys(row["key"] for row in rows if row["PROVINSI"] in selected_provinces)
    selected = gpd.GeoDataFrame(pd.concat([gpd.read_feather(out_dir / index["keys"][key]["file"]) for key in province_keys]))
    if selected.empty:
        raise BuildError("BAD_INPUT", "render provinces were not found in the source", "check that the source contains Papua Barat and Papua Barat Daya")
    minx, miny, maxx, maxy = selected.total_bounds
    extent = (minx - 2, maxx + 2, miny - 2, maxy + 2)
    grey = gpd.read_feather(out_dir / "idkab_v2_grey.feather")
    grey_near = grey.loc[~grey["src_order"].isin(selected_orders)]
    fig, ax = plt.subplots(figsize=(10, 8), dpi=200)
    _plot_geometries(ax, _visible(grey_near.geometry, extent), "#dddddd")
    _plot_geometries(ax, selected.geometry, "#f2cf45", edgecolor="#555555", linewidth=0.32)
    ax.set_xlim(extent[0], extent[1]); ax.set_ylim(extent[2], extent[3]); ax.set_aspect("equal"); ax.axis("off")
    fig.savefig(render_dir / "idkab_v2_papua_provinces.png", dpi=200, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)

    grouped = source.assign(_area=source.geometry.area).groupby(["PROVINSI", "KABUPATEN"], sort=False)["_area"].sum()
    if render_district:
        # The smallest rows overall are slivers no request can select; let the caller name the district.
        matches = [pair for pair in grouped.index if pair[1] == render_district]
        if not matches:
            raise BuildError("BAD_ARG", f"render district not found: {render_district}", "pass a KABUPATEN name from the source")
        smallest_province, smallest_name = matches[0]
    else:
        smallest_province, smallest_name = grouped.idxmin()
    smallest_rows = source[(source["PROVINSI"] == smallest_province) & (source["KABUPATEN"] == smallest_name)]
    minx, miny, maxx, maxy = smallest_rows.total_bounds
    span = max(maxx - minx, maxy - miny)
    margin = span * 0.5 if span else 0.01
    bbox = (minx - margin, maxx + margin, miny - margin, maxy + margin)
    target_orders = smallest_rows["src_order"].tolist()
    target_key = district_key(smallest_province, smallest_name)
    smallest_full_detail = gpd.read_feather(out_dir / index["keys"][target_key]["file"])
    grey_near = grey.loc[~grey["src_order"].isin(target_orders)]
    grey_near = _visible(grey_near.geometry, bbox)
    full_detail_near = _visible(source.loc[~source["src_order"].isin(target_orders)].geometry, bbox)
    fig, axes = plt.subplots(1, 2, figsize=(12, 6), dpi=200)
    for ax, neighbor_shapes, title in ((axes[0], grey_near, "Coverage simplified neighbours"), (axes[1], full_detail_near, "Full-detail neighbours")):
        _plot_geometries(ax, neighbor_shapes, "#dddddd")
        _plot_geometries(ax, smallest_full_detail.geometry, "#f2cf45", linewidth=0.34)
        ax.set_xlim(bbox[0], bbox[1]); ax.set_ylim(bbox[2], bbox[3]); ax.set_aspect("equal"); ax.axis("off"); ax.set_title(title)
    fig.savefig(render_dir / "idkab_v2_smallest_district.png", dpi=200, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    return f"{smallest_province} / {smallest_name}"


def build(source_path: Path, out_dir: Path, render_dir: Path | None = None, render_district: str | None = None):
    gpd, np, pd, pyarrow, shapely = _imports()
    _check_versions(shapely)
    if not source_path.is_file():
        raise BuildError("NOT_FOUND", f"source file not found: {source_path}", "provide --source pointing to the idkab.feather source")
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    try:
        source_hash = _sha256(source_path)
        source = gpd.read_feather(source_path)
    except BuildError:
        raise
    except Exception as exc:
        raise BuildError("BAD_INPUT", f"could not read source feather ({exc})", "check that the source is a readable GeoPandas feather file") from exc
    if not {"KABUPATEN", "PROVINSI", "PULAU"}.issubset(source.columns) or source.geometry.name not in source:
        raise BuildError("BAD_INPUT", "source lacks required district attributes or geometry", "use the Indonesia idkab.feather source")
    if source.crs is None:
        raise BuildError("BAD_INPUT", "source CRS is missing", "restore the verified CRS metadata in the source feather")

    original_geoms = source.geometry.to_numpy().copy()
    source = source.copy()
    source["src_order"] = np.arange(len(source), dtype="int64")
    source["geometry"] = shapely.force_2d(source.geometry.to_numpy())
    keys = [district_key(p, d) for p, d in zip(source["PROVINSI"], source["KABUPATEN"])]
    grouped: dict[str, list[int]] = {}
    pair_to_key = {}
    for order, (province, district, key) in enumerate(zip(source["PROVINSI"], source["KABUPATEN"], keys)):
        pair = (province, district)
        previous = pair_to_key.setdefault(pair, key)
        if previous != key:
            raise BuildError("BAD_INPUT", f"unstable key for district {pair}", "check province and district names in the source")
        grouped.setdefault(key, []).append(order)
    if len(grouped) != len(pair_to_key):
        raise BuildError("BAD_INPUT", "district key collision: distinct districts produced the same slug", "adjust source names or the slug scheme to make keys unique")

    step_times = {}
    artifacts = {}
    rows = []
    district_started = time.perf_counter()
    for key, orders in grouped.items():
        filename = f"idkab_v2_{key}.feather"
        target = out_dir / filename
        frame = source.iloc[orders].copy()
        _atomic_feather(frame, target)
        _verify_district(source, original_geoms, target, orders, gpd, np, pd, shapely)
        artifacts[key] = {"file": filename, "size_bytes": target.stat().st_size, "sha256": _sha256(target)}
        for order in orders:
            row = source.iloc[order]
            rows.append({
                "PROVINSI": _json_value(row["PROVINSI"]),
                "KABUPATEN": _json_value(row["KABUPATEN"]),
                "PULAU": _json_value(row["PULAU"]),
                "key": key,
                "index": _json_value(source.index[order]),
                "src_order": order,
                "bbox": [float(v) for v in row.geometry.bounds],
            })
    step_times["district_files_seconds"] = time.perf_counter() - district_started
    covered = [order for orders in grouped.values() for order in orders]
    if sorted(covered) != list(range(len(source))) or len(set(covered)) != len(source):
        raise BuildError("BAD_INPUT", "district files do not cover every source row exactly once", "check the district grouping and source rows")

    grey_started = time.perf_counter()
    grey = source.copy()
    try:
        grey["geometry"] = shapely.coverage_simplify(source.geometry.to_numpy(), 0.001)
    except Exception as exc:
        raise BuildError("BAD_INPUT", f"coverage simplification failed ({exc})", "check source boundary coverage without repairing or changing it") from exc
    grey_path = out_dir / "idkab_v2_grey.feather"
    _atomic_feather(grey, grey_path)
    _verify_grey(source, grey_path, gpd, pd, shapely)
    step_times["grey_file_seconds"] = time.perf_counter() - grey_started

    crs_value = source.crs.to_wkt() if hasattr(source.crs, "to_wkt") else str(source.crs)
    import geopandas
    manifest = {
        "dataset_version": "v2",
        "source_file": source_path.name,
        "source_sha256": source_hash,
        "crs": crs_value,
        "source_index_name": source.index.name,
        "tool_versions": {
            "python": sys.version.split()[0], "shapely": shapely.__version__, "GEOS": shapely.geos_version_string,
            "geopandas": geopandas.__version__, "pyarrow": pyarrow.__version__,
        },
        "rows": rows,
        "keys": artifacts,
        "grey_file": {"file": grey_path.name, "size_bytes": grey_path.stat().st_size, "sha256": _sha256(grey_path)},
    }
    index_path = out_dir / "idkab_v2_index.json"
    index_started = time.perf_counter()
    _atomic_bytes(index_path, (json.dumps(manifest, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8"))
    step_times["index_seconds"] = time.perf_counter() - index_started

    render_name = None
    if render_dir is not None:
        render_started = time.perf_counter()
        render_name = _render(source, manifest, out_dir, render_dir, gpd, np, pd, shapely, render_district)
        step_times["render_seconds"] = time.perf_counter() - render_started

    step_times["total_seconds"] = time.perf_counter() - started
    district_total = sum(meta["size_bytes"] for meta in artifacts.values())
    grey_size = manifest["grey_file"]["size_bytes"]
    index_size = index_path.stat().st_size
    total_asset_size = district_total + grey_size + index_size
    region_sizes = {
        "Raja Ampat + grey": artifacts.get(district_key("Papua Barat Daya", "Raja Ampat"), {}).get("size_bytes", 0) + grey_size,
        "Papua Barat + Papua Barat Daya + grey": sum(meta["size_bytes"] for key, meta in artifacts.items() if any(row["key"] == key and row["PROVINSI"] in {"Papua Barat", "Papua Barat Daya"} for row in rows)) + grey_size,
    }
    areas = source.assign(_area=source.geometry.area).groupby(["PROVINSI", "KABUPATEN"], sort=False)["_area"].sum()
    smallest_pair = areas.idxmin()
    smallest_key = district_key(*smallest_pair)
    area_unit = source.crs.axis_info[0].unit_name if getattr(source.crs, "axis_info", None) else "source CRS units"
    report_lines = [
        "idkab v2 build report",
        f"District files: {len(artifacts)} ({district_total:,} bytes)",
        f"Grey file: {grey_size:,} bytes; index: {index_size:,} bytes; total data files: {len(artifacts) + 2}",
        f"Total asset size (districts + grey + index; report excluded): {total_asset_size:,} bytes ({total_asset_size / 1_000_000:.2f} MB)",
        "Build times: " + ", ".join(f"{name}={value:.2f}s" for name, value in step_times.items()),
        "Per-region sizes (district files plus grey file): " + "; ".join(f"{label}={size:,} bytes" for label, size in region_sizes.items()),
        f"Smallest district by summed source-CRS area: {smallest_pair[0]} / {smallest_pair[1]} ({areas.loc[smallest_pair]:.12g} {area_unit}^2); file={artifacts[smallest_key]['size_bytes']:,} bytes",
    ]
    if render_name:
        report_lines.append(f"Renders: {render_dir} (province view; smallest district view for {render_name})")
    report_path = out_dir / "build_report.txt"
    _atomic_bytes(report_path, ("\n".join(report_lines) + "\n").encode("utf-8"))
    print("\n".join(report_lines))
    return manifest


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BuildError("BAD_ARG", message, "run build_idkab.py --help for valid arguments")


def main(argv=None):
    parser = _Parser(description=__doc__)
    cache = os.environ.get("CREATE_MAP_IDW_CACHE_DIR") or str(Path.home() / ".create_map_idw" / "static_data")
    parser.add_argument("--source", type=Path, default=Path(cache) / "idkab.feather")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--render", type=Path)
    parser.add_argument("--render-district", help="KABUPATEN for the small-district render (default: smallest by area)")
    try:
        args = parser.parse_args(argv)
        build(args.source, args.out, args.render, args.render_district)
        return 0
    except BuildError as exc:
        message = " ".join(exc.message.splitlines())
        fix = " ".join(exc.fix.splitlines())
        print(f"ERROR build_idkab {exc.code}: {message} | fix: {fix}", file=sys.stderr)
        return 2 if exc.code == "BAD_ARG" else 1
    except Exception as exc:  # Keep unexpected build failures concise for CLI callers.
        message = " ".join(str(exc).splitlines())
        print(f"ERROR build_idkab INTERNAL: {message} | fix: inspect the source and build environment, then rerun", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
