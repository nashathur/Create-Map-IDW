"""Recompute tests/fixtures_manifest.json from the paths listed in tests/fixtures.md (plan Phase 0.4).

    python tools/fixtures_manifest.py                 # check hashes in fixtures.md, write the manifest
    python tools/fixtures_manifest.py --update-md     # first fill the sha256 and size cells of fixtures.md

fixtures.md tables read by this tool (found by their header row; rows start with an id such as PCH-M):
    | id | covers | file | path | sha256 | size | how to get |   fixtures; path cell holds one backticked path
    | id | file | path | how built |                              "Generated assets", hashed into the manifest
A path may be Windows or POSIX. A fixture row without a backticked path is an error; a generated
asset that is not built yet gets a WARN and is recorded as missing. The manifest keeps other ids
a later job put under "generated_assets".
The static folder is CREATE_MAP_IDW_CACHE_DIR if set, else ~/.create_map_idw/static_data.
Run in the conda env `work`; it reads the static_data folder and the installed libraries.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

TOOL = "fixtures_manifest"
ROOT = Path(__file__).resolve().parents[1]
MD = ROOT / "tests" / "fixtures.md"
MANIFEST = ROOT / "tests" / "fixtures_manifest.json"
STATIC = Path(os.environ.get("CREATE_MAP_IDW_CACHE_DIR") or os.path.expanduser(r"~\.create_map_idw\static_data"))
ROW = re.compile(r"^\|\s*([A-Z][A-Z0-9-]*)\s*\|")
PATH = re.compile(r"`([A-Za-z]:[\\/][^`]+|/[^`]+)`")
BASELINE = re.compile(r"Baseline SHA:\s*`([0-9a-f]{40})`")


def fail(code, what, fix):
    print(f"ERROR {TOOL} {code}: {what} | fix: {fix}", file=sys.stderr)
    sys.exit(2 if code == "BAD_ARG" else 1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_md():
    if not MD.is_file():
        fail("NOT_FOUND", f"{MD} missing", "create tests/fixtures.md first")
    text = MD.read_text(encoding="utf-8")
    m = BASELINE.search(text)
    if not m:
        fail("BAD_INPUT", "no 'Baseline SHA: `<40 hex>`' line in fixtures.md", "add the full SHA of origin/main")
    rows, assets, header = [], [], None
    for n, line in enumerate(text.splitlines(), 1):
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[0] == "id":
            low = [c.lower() for c in cells]
            if "path" in low and "sha256" in low:
                header = ("fixture", low.index("path"), low.index("sha256"), low.index("size"), len(low))
            elif "path" in low and "how built" in low:
                header = ("asset", low.index("path"), None, None, len(low))
            else:
                header = None
            continue
        if header is None or not ROW.match(line):
            continue
        kind, ip, isha, isize, ncell = header
        if len(cells) < ncell:
            fail("BAD_INPUT", f"fixtures.md line {n}: row {cells[0]} has {len(cells)} cells, its table has {ncell}", "fix the row")
        p = PATH.search(cells[ip])
        if not p:
            fail("BAD_INPUT", f"fixtures.md line {n}: row {cells[0]} has no backticked path in its path cell", "write the path in backticks")
        if kind == "fixture":
            rows.append({"line": n, "id": cells[0], "path": p.group(1), "sha": cells[isha], "size": cells[isize]})
        else:
            assets.append({"id": cells[0], "path": p.group(1)})
    if not rows:
        fail("BAD_INPUT", "no fixture rows found in fixtures.md", "check the table format in the header of fixtures_manifest.py")
    ids = [r["id"] for r in rows + assets]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        fail("BAD_INPUT", f"duplicate fixture ids {dup}", "make ids unique")
    return text, m.group(1), rows, assets


def versions():
    from importlib import metadata
    out = {"python": sys.version.split()[0]}
    for dist in ("numpy", "pandas", "geopandas", "shapely", "pyproj", "scipy", "matplotlib", "rasterio", "Pillow",
                 "pyarrow", "xlrd", "openpyxl", "thefuzz", "rioxarray", "xarray", "docxtpl", "python-docx"):
        try:
            out[dist] = metadata.version(dist)
        except Exception as e:  # noqa: BLE001
            out[dist] = f"unavailable ({type(e).__name__})"
    try:
        import shapely
        out["GEOS"] = shapely.geos_version_string
    except Exception:  # noqa: BLE001
        out["GEOS"] = "unavailable"
    try:
        import rasterio
        out["GDAL"] = rasterio.__gdal_version__
    except Exception:  # noqa: BLE001
        pass
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--update-md", action="store_true", help="write the computed sha256 and size into fixtures.md first")
    args = ap.parse_args()

    text, baseline, rows, assets = parse_md()
    for r in rows:
        if not os.path.isfile(r["path"]):
            fail("NOT_FOUND", f"fixture {r['id']} missing: {r['path']}",
                 "restore it (see its 'how to get' cell) or run tools/make_fixtures.py build")
        r["calc_sha"], r["calc_size"] = sha256(r["path"]), os.path.getsize(r["path"])

    if args.update_md:
        lines = text.splitlines()
        for r in rows:
            cells = lines[r["line"] - 1].strip().strip("|").split("|")
            # the fixture table's sha256 and size cells (columns 5 and 6)
            cells[4], cells[5] = f" {r['calc_sha']} ", f" {r['calc_size']} "
            lines[r["line"] - 1] = "|" + "|".join(cells) + "|"
        MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"updated hashes in {MD}")
    else:
        bad = [r["id"] for r in rows if r["sha"] != r["calc_sha"] or r["size"] != str(r["calc_size"])]
        if bad:
            fail("HASH_MISMATCH", f"fixtures changed since fixtures.md was written: {bad}",
                 "restore the originals, or rerun with --update-md if the change is intended")

    try:
        subprocess.run(["git", "cat-file", "-e", baseline + "^{commit}"], cwd=ROOT, check=True, capture_output=True)
    except Exception:  # noqa: BLE001
        print(f"WARN {TOOL} BASELINE_UNKNOWN: commit {baseline} not in this repository | fix: git fetch origin", file=sys.stderr)

    if not STATIC.is_dir():
        fail("NOT_FOUND", f"static data folder missing: {STATIC}", "run download_static_files() once")
    static = {p.name: {"path": str(p), "sha256": sha256(p), "size": p.stat().st_size}
              for p in sorted(STATIC.iterdir()) if p.is_file()}
    for need in ("idkab.feather", "hgt1.tif"):
        if need not in static:
            fail("NOT_FOUND", f"{need} missing in {STATIC}", "run download_static_files() once")

    kept = {}
    if MANIFEST.is_file():
        try:
            kept = json.loads(MANIFEST.read_text(encoding="utf-8")).get("generated_assets", {})
        except ValueError:
            fail("BAD_INPUT", f"{MANIFEST} is not valid JSON", "delete it and rerun")
    for a in assets:
        if os.path.isfile(a["path"]):
            kept[a["id"]] = {"path": a["path"], "sha256": sha256(a["path"]), "size": os.path.getsize(a["path"])}
        else:
            print(f"WARN {TOOL} ASSET_MISSING: generated asset {a['id']} not built: {a['path']} | fix: build it (see its 'how built' cell)",
                  file=sys.stderr)
            kept[a["id"]] = {"path": a["path"], "missing": True}

    manifest = {
        "baseline": {"ref": "origin/main", "sha": baseline},
        "fixtures": {r["id"]: {"path": r["path"], "sha256": r["calc_sha"], "size": r["calc_size"]} for r in rows},
        "boundary_dataset": static["idkab.feather"],
        "hgt1": static["hgt1.tif"],
        "static_files": static,
        "tool_versions": versions(),
        "generated_assets": kept,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST} ({len(rows)} fixtures, {len(static)} static files)")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        fail("INTERNAL", f"{type(e).__name__}: {e}", "rerun in the conda env work; report the error")
