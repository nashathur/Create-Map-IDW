"""Rebuild the synthetic test inputs and compute the --wilayah cases (plan Phase 0.2).

    python tools/make_fixtures.py build     # writes D:\\Create-Map-IDW\\_localrun\\fixtures\\...
    python tools/make_fixtures.py wilayah   # prints the computed --wilayah facts as JSON

Every synthetic file is a text-level edit of a real input (lines duplicated, a
cell blanked, a row appended with LON/LAT replaced); no value is invented.
Values of appended rows are copied from the nearest real row. The recipes of
the last build are written to <fixtures>\\recipes.json.

Run it in the conda env `work` from the repo root (it imports Main.static for the
real `flexible_match` / `load_basemap`). Source files are read-only.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import warnings
from collections import defaultdict
from pathlib import Path

warnings.filterwarnings("ignore")

TOOL = "make_fixtures"
ROOT = Path(__file__).resolve().parents[1]
REAL = Path(r"D:\Create-Map-IDW\_localrun\test_data")
OUT = Path(r"D:\Create-Map-IDW\_localrun\fixtures")
STATIC = Path(os.environ.get("CREATE_MAP_IDW_CACHE_DIR") or os.path.expanduser(r"~\.create_map_idw\static_data"))
IDKAB = STATIC / "idkab.feather"

PCH = REAL / "pch_ensMean.2026.01_ver_2025.12.01.csv"
BLEND = REAL / "BlendGSMAP_POS.202601.xls"
PCH_DAS = REAL / "pch_det.2025.04.das.3_ver_2025.04.21.csv"
HTH = REAL / "HTH.csv"

N_DUP, N_CONFLICT, N_MISSING, N_PER_BORDER = 30, 6, 40, 12


def fail(code, what, fix):
    print(f"ERROR {TOOL} {code}: {what} | fix: {fix}", file=sys.stderr)
    sys.exit(2 if code == "BAD_ARG" else 1)


def need(path, what):
    if not Path(path).is_file():
        fail("NOT_FOUND", f"{what} missing: {path}", "restore the file (see tests/fixtures.md download notes)")


def load_idkab():
    need(IDKAB, "idkab.feather")
    import geopandas as gpd
    return gpd.read_feather(IDKAB).reset_index(drop=True)


def verts(geom):
    """All (x, y) vertices of a (Multi)Polygon, z dropped."""
    out = []
    for poly in (geom.geoms if hasattr(geom, "geoms") else [geom]):
        out += [c[:2] for c in poly.exterior.coords]
        for r in poly.interiors:
            out += [c[:2] for c in r.coords]
    return out


def spread(items, k):
    """k items evenly spaced over a sorted list (deterministic)."""
    import numpy as np
    idx = np.linspace(0, len(items) - 1, k).round().astype(int)
    return [items[i] for i in sorted(set(idx))]


def write_lines(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(lines).encode("utf-8"))


def build():
    import numpy as np
    import pandas as pd
    from shapely.geometry import Point
    for p, w in ((PCH, "pch_ensMean csv"), (BLEND, "BlendGSMAP xls"), (PCH_DAS, "pch_det dasarian csv")):
        need(p, w)
    g = load_idkab()
    pb = g[g.PROVINSI.isin(["Papua Barat", "Papua Barat Daya"])]
    pbd = g[g.PROVINSI == "Papua Barat Daya"]
    x0, y0, x1, y1 = pb.total_bounds

    raw = PCH.read_bytes().decode("utf-8").splitlines(keepends=True)
    head, body = raw[0], raw[1:]
    df = pd.read_csv(PCH)
    inside = df.index[(df.LON >= x0) & (df.LON <= x1) & (df.LAT >= y0) & (df.LAT <= y1)].tolist()
    recipes = {"source": str(PCH), "bbox_papua_barat_and_daya": [x0, y0, x1, y1],
               "rows_in_bbox": len(inside)}
    name = PCH.name

    # (a) exact duplicate rows: copy right after the original
    dup = spread(inside, N_DUP)
    out = []
    for i, ln in enumerate(body):
        out.append(ln)
        if i in dup:
            out.append(ln)
    write_lines(OUT / "dup" / name, [head] + out)
    recipes["dup"] = {"file": str(OUT / "dup" / name), "rule": f"{len(dup)} rows evenly spread over the "
                      "Papua Barat+Daya bbox rows, each repeated verbatim right after itself",
                      "source_row_indices_0based": dup}

    # (a2) same LON/LAT repeated, but VAL/MIN/MAX copied from the next real row
    conf = spread(inside, N_CONFLICT)
    out, rec = [], []
    for i, ln in enumerate(body):
        out.append(ln)
        if i in conf:
            k = i + 1 if i + 1 < len(body) else i - 1  # last row: borrow from the row before
            a, b = ln.rstrip("\r\n").split(","), body[k].rstrip("\r\n").split(",")
            out.append(",".join(a[:3] + b[3:]) + "\n")
            rec.append({"row": i, "LON": a[1], "LAT": a[2], "VAL_orig": a[3], "VAL_copied_from_row": k, "VAL_new": b[3]})
    write_lines(OUT / "dup_conflict" / name, [head] + out)
    recipes["dup_conflict"] = {"file": str(OUT / "dup_conflict" / name),
                               "rule": "same NOGRID/LON/LAT repeated after the original, VAL/MIN/MAX taken from the next real row",
                               "rows": rec}

    # (b) missing values: VAL blank for 40 rows, MIN and MAX also blank for 8 of them
    miss = spread(inside, N_MISSING)
    blank_all = set(miss[::5])
    out = []
    for i, ln in enumerate(body):
        if i in miss:
            f = ln.rstrip("\r\n").split(",")
            f[3] = ""
            if i in blank_all:
                f[4] = f[5] = ""
            ln = ",".join(f) + "\n"
        out.append(ln)
    write_lines(OUT / "missing" / name, [head] + out)
    recipes["missing"] = {"file": str(OUT / "missing" / name),
                          "rule": f"VAL blank in {len(miss)} rows spread over the bbox rows; MIN and MAX also blank in {len(blank_all)} of them",
                          "val_blank_row_indices_0based": miss, "min_max_also_blank": sorted(blank_all)}

    # (b2) missing CH in the analysis file (xls -> csv, same doubles), for VER/BIAS missing-value rules
    ba = pd.read_excel(BLEND)
    key = ba.index[(ba.LON >= x0) & (ba.LON <= x1) & (ba.LAT >= y0) & (ba.LAT <= y1)].tolist()
    mrows = spread(key, N_MISSING)
    ba.loc[mrows, "CH"] = np.nan
    bpath = OUT / "missing" / "BlendGSMAP_POS.202601.csv"
    bpath.parent.mkdir(parents=True, exist_ok=True)
    ba.to_csv(bpath, index=False)
    recipes["missing_ch"] = {"file": str(bpath), "source": str(BLEND),
                             "rule": f"BlendGSMAP xls read with pandas and written as csv; CH blank in {len(mrows)} rows spread over the bbox rows",
                             "ch_blank_row_indices_0based": mrows}

    # (c) points on district borders and on the Papua Barat Daya edge, given as exact vertices
    d = defaultdict(set)
    for i, row in pb.iterrows():
        for v in set(verts(row.geometry)):
            d[v].add(i)
    shared = sorted(v for v, s in d.items() if len(s) > 1)
    union = pbd.geometry.union_all()
    edge = sorted(set(v for poly in (union.geoms if hasattr(union, "geoms") else [union])
                      for v in [c[:2] for c in poly.exterior.coords]))
    picks = [("district_shared_vertex", v) for v in spread(shared, N_PER_BORDER)] + \
            [("papua_barat_daya_edge_vertex", v) for v in spread(edge, N_PER_BORDER)]
    xy = df[["LON", "LAT"]].to_numpy()
    rows, new_lines = [], []
    for kind, (vx, vy) in picks:
        j = int(np.argmin((xy[:, 0] - vx) ** 2 + (xy[:, 1] - vy) ** 2))
        f = body[j].rstrip("\r\n").split(",")
        f[1], f[2] = repr(float(vx)), repr(float(vy))
        new_lines.append(",".join(f) + "\n")
        rx, ry = round(vx, 2), round(vy, 2)
        rec = {"kind": kind, "LON": f[1], "LAT": f[2], "values_from_row": j,
               "nearest_real_LON_LAT": [float(xy[j, 0]), float(xy[j, 1])],
               "rounded_2dp": [rx, ry], "displacement_deg": max(abs(rx - vx), abs(ry - vy)),
               "raw_intersects_pbd_union": bool(Point(vx, vy).intersects(union)),
               "rounded_intersects_pbd_union": bool(Point(rx, ry).intersects(union))}
        if kind == "district_shared_vertex":
            rec["districts"] = sorted(pb.loc[list(d[(vx, vy)]), "KABUPATEN"])
        rows.append(rec)
    write_lines(OUT / "border_raw" / name, [head] + body + new_lines)
    recipes["border_raw"] = {"file": str(OUT / "border_raw" / name),
                             "rule": "all real rows, then 24 appended rows whose LON/LAT are exact boundary vertices of idkab.feather "
                                     "(12 shared by two Papua Barat/Daya districts, 12 on the outer ring of the Papua Barat Daya union); "
                                     "other fields copied from the nearest real row. NOTE the package rounds LON/LAT to 2 decimals on load, "
                                     "so these points leave the boundary by up to 0.005 deg.",
                             "points": rows}

    # (c2) real grid points that sit on a district edge to 1e-9 deg after 2-decimal rounding
    cand = [(97.25, 4.75), (140.75, -6.60), (140.75, -6.65), (120.5, -2.0), (109.0, 1.25)]
    nat = []
    for cx, cy in cand:
        hit = df[(abs(df.LON - cx) < 1e-9) & (abs(df.LAT - cy) < 1e-9)]
        p = Point(cx, cy)
        near = g[g.geometry.distance(p) < 1e-6]
        nat.append({"LON": cx, "LAT": cy, "rows_in_pch_ensMean": [int(i) for i in hit.index],
                    "districts_within_1e-6_deg": [f"{r.KABUPATEN} ({r.PROVINSI})" for r in near.itertuples()],
                    "distance_to_nearest_border_deg": float(min(r.geometry.boundary.distance(p) for r in near.itertuples())) if len(near) else None})
    recipes["natural_border_grid_points"] = nat

    # (c3) HTH stations exactly on a border. The HTH loader (Main/processors.py load_hth) does not round
    # LON/LAT, so full-precision vertices survive there (the forecast/analysis loaders round to 2 dp).
    need(HTH, "HTH csv")
    htext = HTH.read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in htext else "\n"
    hlines = htext.splitlines()
    hdf = pd.read_csv(HTH, sep=";")
    hxy = hdf[["LON", "LAT"]].to_numpy()
    union_pb = pb.geometry.union_all()
    outer = set(c[:2] for poly in (union_pb.geoms if hasattr(union_pb, "geoms") else [union_pb]) for c in poly.exterior.coords)
    outer_vertices = sorted(v for v in outer if v in d)  # vertices that are also exact idkab vertices

    def survives_loader(vs):
        """Vertices whose repr() text the HTH loader's pandas call (sep=None, python engine) reads back bitwise equal.
        That parser is not correctly rounded: a fifth to a quarter of the vertices come back one or two ulp off."""
        txt = "LON;LAT\n" + "".join(f"{x!r};{y!r}\n" for x, y in vs)
        t = pd.read_csv(io.StringIO(txt), sep=None, engine="python")
        t[["LON", "LAT"]] = t[["LON", "LAT"]].apply(pd.to_numeric, errors="coerce")
        return [v for v, a, b in zip(vs, t.LON, t.LAT) if a == v[0] and b == v[1]]

    shared_ok, outer_ok = survives_loader(shared), survives_loader(outer_vertices)
    recipes["hth_border_loader_roundtrip"] = {"shared": [len(shared_ok), len(shared)], "outer": [len(outer_ok), len(outer_vertices)]}
    hpicks = [("district_shared_vertex", v) for v in spread(shared_ok, 6)] + \
             [("papua_barat_union_outer_vertex", v) for v in spread(outer_ok, 6)]
    hrows, hnew = [], []
    for k, (kind, (vx, vy)) in enumerate(hpicks, 1):
        j = int(np.argmin((hxy[:, 0] - vx) ** 2 + (hxy[:, 1] - vy) ** 2))
        f = hlines[j + 1].split(";")
        f[0], f[1] = str(len(hdf) + k), f"{f[1]}_border{k}"
        f[2], f[3] = repr(float(vx)), repr(float(vy))
        hnew.append(";".join(f))
        rec = {"POS": f[1], "kind": kind, "LON": f[2], "LAT": f[3], "values_from_station": str(hdf.POS[j]),
               "districts": sorted(pb.loc[list(d[(vx, vy)]), "KABUPATEN"])}
        hrows.append(rec)
    hpath = OUT / "hth_border" / "HTH.csv"
    write_lines(hpath, [eol.join(hlines + hnew) + eol])

    # read it back with the package's own loader: appended points must equal the vertices bitwise
    sys.path.insert(0, str(ROOT))
    from Main.config import cfg
    from Main.processors import load_hth
    cfg.file_hth = str(hpath)
    with contextlib.redirect_stdout(io.StringIO()):
        back = load_hth()
    if len(back) != len(hdf) + len(hpicks):
        fail("INTERNAL", f"HTH loader returned {len(back)} rows, expected {len(hdf) + len(hpicks)}", "inspect the written file")
    for k, ((kind, (vx, vy)), rec) in enumerate(zip(hpicks, hrows)):
        row = back.iloc[len(hdf) + k]
        exact = bool(row.LON == vx and row.LAT == vy)
        inside = bool(Point(row.LON, row.LAT).intersects(g.geometry[list(d[(vx, vy)])[0]]))
        rec["loaded_bitwise_equal"], rec["intersects_its_district"] = exact, inside
        if not (exact and inside):
            fail("INTERNAL", f"HTH border point {rec['POS']} loaded as ({row.LON!r}, {row.LAT!r}), vertex is ({vx!r}, {vy!r}); "
                 f"bitwise_equal={exact}, intersects={inside}", "the HTH loader does not keep full precision; report this")
    recipes["hth_border"] = {"file": str(hpath), "source": str(HTH),
                             "rule": "all 27 real rows, then 12 appended rows whose LON/LAT are exact idkab.feather vertices written with repr(float): "
                                     "6 shared by two Papua Barat / Papua Barat Daya districts, 6 on the outer ring of the Papua Barat + Papua Barat Daya union; "
                                     "No. continues the count, POS = nearest real station + _border<n>, HTH and INDEKS_HTH copied from it. "
                                     "Only vertices whose text the loader's pandas parser reads back bitwise equal are used (see hth_border_loader_roundtrip). "
                                     "Verified with Main.processors.load_hth: each appended LON/LAT equals the vertex bitwise and intersects its district.",
                             "points": hrows}

    # free names the detector does not recognise (plain copies of real files)
    free = OUT / "free"
    free.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PCH, free / "cfsicjan.csv")
    shutil.copyfile(BLEND, free / "analisis2601.xls")
    recipes["free"] = {"cfsicjan.csv": f"byte copy of {PCH.name}", "analisis2601.xls": f"byte copy of {BLEND.name}"}

    # psh-named copy of the dasarian forecast (its SH column is the sifat hujan)
    psh = OUT / "psh" / "psh_det.2025.04.das.3_ver_2025.04.21.csv"
    psh.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PCH_DAS, psh)
    recipes["psh"] = {"file": str(psh), "rule": f"byte copy of {PCH_DAS.name} renamed with the psh_ prefix"}

    (OUT / "recipes.json").write_text(json.dumps(recipes, indent=1, default=str), encoding="utf-8")
    print(f"built {OUT}")
    for k in ("dup", "dup_conflict", "missing", "missing_ch", "border_raw", "hth_border", "psh"):
        print("  ", k, recipes[k]["file"])
    print("   free:", list(recipes["free"]))
    return recipes


def wilayah():
    sys.path.insert(0, str(ROOT))
    import numpy as np
    from pyproj import Geod
    import Main.static as st
    g = load_idkab()
    st._idkab_cache = g
    geod = Geod(ellps="WGS84")
    g["area_km2"] = [abs(geod.geometry_area_perimeter(x)[0]) / 1e6 for x in g.geometry]
    pv, kb = set(g.PROVINSI), set(g.KABUPATEN)

    def resolve(q):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                r = st.load_basemap(q, include_others=False)
            except Exception as e:
                return {"query": q, "error": str(e)[:80]}
        s = r["shp_main"]
        b = s.total_bounds
        return {"query": q, "title": r["nama_wilayah"], "rows": len(s),
                "provinsi": sorted(set(s.PROVINSI)), "bbox": [round(float(v), 4) for v in b],
                "area_km2": round(float(s.area_km2.sum()), 1)}

    reachable = {n: st.flexible_match(n, pv) is None for n in kb}
    per = g.groupby("KABUPATEN").agg(area=("area_km2", "sum"), rows=("area_km2", "size"))
    both = sorted(pv & kb)

    def aspect(sub):
        b = sub.total_bounds
        return float((b[3] - b[1]) / (b[2] - b[0]))

    tall_prov = sorted(((aspect(s), n, float(s.area_km2.sum())) for n, s in g.groupby("PROVINSI")), reverse=True)[:4]
    tall_kab = sorted(((aspect(s), n, float(s.area_km2.sum())) for n, s in g.groupby("KABUPATEN")
                       if reachable[n] and s.area_km2.sum() >= 1000), reverse=True)[:4]
    small_all = per.sort_values("area").head(3)
    small_reach = per[[reachable[n] for n in per.index]].sort_values("area").head(3)
    out = {
        "district_names": len(kb), "district_names_unreachable_alone": sorted(n for n, r in reachable.items() if not r),
        "names_both_province_and_district": [
            {"name": n, "district_rows": int((g.KABUPATEN == n).sum()),
             "district_area_km2": round(float(per.loc[n, "area"]), 3),
             "resolves_to": resolve(n)["title"], "province_rows": resolve(n)["rows"]} for n in both],
        "tall_narrow_province": [(round(a, 2), n, round(ar)) for a, n, ar in tall_prov],
        "tall_narrow_district_reachable_area_ge_1000km2": [(round(a, 2), n, round(ar)) for a, n, ar in tall_kab],
        "smallest_rows_overall": {n: round(float(v), 4) for n, v in small_all.area.items()},
        "smallest_reachable": {n: round(float(v), 3) for n, v in small_reach.area.items()},
        "cases": [resolve(q) for q in [
            "Papua Barat", "Fak Fak", "Fakfak", "Papua Barat, Papua Barat Daya", "Bali, Nusa Tenggara Barat, Nusa Tenggara Timur",
            "Papua Barat, Kota Sorong", "Fak Fak, Kaimana, Kota Sorong", "Sumenep", "Pangkajene Kepulauan", "Sorong Selatan",
            "Sulawesi Barat", "Kapuas", "Kota Magelang", "Maluku", "Gorontalo", "Merauke, Boven Digoel"]],
    }
    print(json.dumps(out, indent=1, default=str))
    bad = [c["query"] for c in out["cases"] if "error" in c]
    if bad:
        fail("TOOL_FAILED", f"wilayah cases did not resolve: {bad}", "check Main/static.py load_basemap and idkab.feather")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("build", "wilayah"):
        fail("BAD_ARG", f"usage: make_fixtures.py build|wilayah, got {sys.argv[1:]}", "pass exactly one of build or wilayah")
    try:
        build() if sys.argv[1] == "build" else wilayah()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        fail("INTERNAL", f"{type(e).__name__}: {e}", "rerun in the conda env work from the repo root; report the error")
