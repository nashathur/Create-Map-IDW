# Fixture list (plan Phase 0.2)

Baseline SHA: `0229bc7a0d7440230f1bbe6efabbccaa255fafec` (`origin/main`, 2026-12-07)

Purpose: one list of inputs that later phases run through old and new code to prove every data row stays exact (plan "Tolerances"). **No data file is committed**: the big files stay out of git. `tools/fixtures_manifest.py` recomputes `tests/fixtures_manifest.json` (hashes, sizes, tool versions) from the paths in the tables below. `tools/make_fixtures.py build` regenerates every synthetic fixture; `tools/make_fixtures.py wilayah` recomputes the region facts of the last section. Both run in conda env `work`.

How to get the inputs on another machine:
- **Real BMKG inputs (`REAL-*`)**: no public URL. Ask the maintainer or the BMKG source for the files; they must keep these exact names, then check the SHA-256 here.
- **Derived (`DER-*`, `SYN-*`)**: run `python tools/make_fixtures.py build` once the real inputs sit at the paths below (the script reads `D:\Create-Map-IDW\_localrun\test_data\`; edit the constants at its top for another machine). Output goes to `D:\Create-Map-IDW\_localrun\fixtures\` (git-ignored).
- **Static (`STATIC-*`)**: public, fetched by `download_static_files()` from the GitHub release `v1.0` (`Main/config.py`, `STATIC_FILES`) into `~/.create_map_idw/static_data` (or `CREATE_MAP_IDW_CACHE_DIR` if set; the tools honour it).
- **Generated assets**: built by a project tool, listed in the "Generated assets" table below; `fixtures_manifest.py` hashes each into the manifest.

## Fixtures

Columns: id, what it covers (jenis / tipe / skala, period, how the detector reads it), file, path on this PC, SHA-256, size in bytes, how to get it.

| id | covers | file | path | sha256 | size | how to get |
|---|---|---|---|---|---|---|
| REAL-PCH-M | Prakiraan / Curah Hujan / Bulanan, 2026.01, ver 2025.12.01. Column VAL (+MIN, MAX). Detected `pch` -> PCH. Forecast side of VER and BIAS with REAL-ACH-M | pch_ensMean.2026.01_ver_2025.12.01.csv | `D:\Create-Map-IDW\_localrun\test_data\pch_ensMean.2026.01_ver_2025.12.01.csv` | db5536878b27952184db986f5fca7c1e426c2036dd0f23574ffb45f613f7c725 | 2777320 | ask maintainer / BMKG source |
| REAL-PROB-M | Probabilistik / Curah Hujan / Bulanan, 2026.02, ver 2026.01.01. Columns b20..a600, all six b50 b100 b150 a50 a100 a150 present. Detected `prob` -> PROB (6 sub-maps) | pch_prob.2026.02_ver_2026.01.01.csv | `D:\Create-Map-IDW\_localrun\test_data\pch_prob.2026.02_ver_2026.01.01.csv` | 33621dde85ff6172b9b1709ed76c688c51ca07f62142801a89a4c1e832f381a4 | 4711047 | ask maintainer / BMKG source |
| REAL-ACH-M | Analisis / Curah Hujan (CH) and Sifat Hujan (SH%) / Bulanan, 2026.01. Detected -> ACH, ASH. Analysis side of VER and BIAS with REAL-PCH-M (same year/month, no dasarian) | BlendGSMAP_POS.202601.xls | `D:\Create-Map-IDW\_localrun\test_data\BlendGSMAP_POS.202601.xls` | 29ec9defadb365167edfddc5cb4d049e8b906de8c78eefe3559fc2b5374efe57 | 7045632 | ask maintainer / BMKG source |
| REAL-SPI-M | Analisis / SPI, 2026.04. Column VALSPI (read as SPI). Detected -> SPI | SPI1_Indo.2026.04.csv | `D:\Create-Map-IDW\_localrun\test_data\SPI1_Indo.2026.04.csv` | 1ae7b9ecb6fe0f8d6fc964cb775f4334f7092e21fdd987112cd355924b3b090c | 1639365 | ask maintainer / BMKG source |
| REAL-HTH | HTH / Curah Hujan, 27 stations, `;`-separated, columns No.;POS;LON;LAT;HTH;INDEKS_HTH. **All 27 station coordinates are off the 0.05 deg grid** (e.g. 133.6041388, -2.120138833). `Draft.Argis.HTH.TR.csv` in the same folder is byte-identical (same hash), so it is not listed twice | HTH.csv | `D:\Create-Map-IDW\_localrun\test_data\HTH.csv` | 6495e3cdbb76b00c977dd0fbf1aba2c36626fafacb03ca14824f379a5dbc2c5a | 1012 | ask maintainer / BMKG source |
| REAL-PCH-D | Prakiraan / Curah Hujan / Dasarian 3, 2025.04, ver 2025.04.21. Columns VAL, MIN, MAX, SH, CHp. Detected `pch` -> PCHdas (VAL) **and** PSHdas (SH column) | pch_det.2025.04.das.3_ver_2025.04.21.csv | `D:\Create-Map-IDW\_localrun\test_data\pch_det.2025.04.das.3_ver_2025.04.21.csv` | 4d48405b3878788ef6aa991c5125b2003ea9dd0d6998348f89792cea0cd21051 | 3424235 | ask maintainer / BMKG source |
| REAL-ACH-D | Analisis / CH and SH% / Dasarian 2 of 2025.03 (name `dec02`). Detected -> ACHdas, ASHdas | BlendGSMAP_POS.202503dec02.xls | `D:\Create-Map-IDW\_localrun\test_data\BlendGSMAP_POS.202503dec02.xls` | 872ca4321c10451fdf6a6055b7e658b554285b9d59f3ce45524a544b708c727b | 7045632 | ask maintainer / BMKG source |
| DER-PSH-D | Prakiraan / Sifat Hujan / Dasarian 3, 2025.04: the psh file kind (`psh_` prefix, SH column). Made by renaming a byte copy of REAL-PCH-D | psh_det.2025.04.das.3_ver_2025.04.21.csv | `D:\Create-Map-IDW\_localrun\fixtures\psh\psh_det.2025.04.das.3_ver_2025.04.21.csv` | 4d48405b3878788ef6aa991c5125b2003ea9dd0d6998348f89792cea0cd21051 | 3424235 | `make_fixtures.py build` |
| DER-FREE-PCH | Notebook-style free name the detector does **not** recognise (`parse_filename` returns None). Byte copy of REAL-PCH-M. Used as a forecast file with explicit settings | cfsicjan.csv | `D:\Create-Map-IDW\_localrun\fixtures\free\cfsicjan.csv` | db5536878b27952184db986f5fca7c1e426c2036dd0f23574ffb45f613f7c725 | 2777320 | `make_fixtures.py build` |
| DER-FREE-ANL | Free name, not recognised. Byte copy of REAL-ACH-M. Analysis file with explicit settings | analisis2601.xls | `D:\Create-Map-IDW\_localrun\fixtures\free\analisis2601.xls` | 29ec9defadb365167edfddc5cb4d049e8b906de8c78eefe3559fc2b5374efe57 | 7045632 | `make_fixtures.py build` |
| SYN-DUP | Duplicate rows. REAL-PCH-M plus 30 verbatim repeated rows (each right after its original), spread evenly over the rows inside the Papua Barat + Papua Barat Daya bounding box (3791 rows in the bbox). 62207 data rows | pch_ensMean.2026.01_ver_2025.12.01.csv | `D:\Create-Map-IDW\_localrun\fixtures\dup\pch_ensMean.2026.01_ver_2025.12.01.csv` | 770edbdbdaee68858e504985430294641b5e0a68a5277ac9245f2c8508700cc1 | 2778690 | `make_fixtures.py build` |
| SYN-DUPCONF | Same LON/LAT twice with different values. REAL-PCH-M plus 6 rows (same NOGRID/LON/LAT as the row above, VAL/MIN/MAX copied from the next real row), 6 evenly spread bbox rows | pch_ensMean.2026.01_ver_2025.12.01.csv | `D:\Create-Map-IDW\_localrun\fixtures\dup_conflict\pch_ensMean.2026.01_ver_2025.12.01.csv` | 024389014f7b57db6366a5f55c42a1aa615b2f30d5fcf5d4f5dac47c62381b15 | 2777594 | `make_fixtures.py build` |
| SYN-MISS-VAL | Missing values in the forecast. REAL-PCH-M with VAL blank in 40 bbox rows (MIN and MAX also blank in 8 of them) | pch_ensMean.2026.01_ver_2025.12.01.csv | `D:\Create-Map-IDW\_localrun\fixtures\missing\pch_ensMean.2026.01_ver_2025.12.01.csv` | a129f4725ca19ffb88c402ced2678f8be95c3fbb5da4514d6631d168aa785e36 | 2776887 | `make_fixtures.py build` |
| SYN-MISS-CH | Missing values in the analysis. REAL-ACH-M read with pandas and written as csv, CH blank in 40 bbox rows (pairs with REAL-PCH-M or SYN-MISS-VAL for VER/BIAS: the missing -> category 1 rule) | BlendGSMAP_POS.202601.csv | `D:\Create-Map-IDW\_localrun\fixtures\missing\BlendGSMAP_POS.202601.csv` | 2a61e4a93e65ec068f4b75109fdb6ab79c9430d0b111b6ffea1edbb2b18b1c23 | 4096846 | `make_fixtures.py build` |
| SYN-BORDER | Points on district borders and on the Papua Barat Daya edge. REAL-PCH-M plus 24 appended rows whose LON/LAT are exact vertices of `idkab.feather` (full precision): 12 shared by two Papua Barat / Papua Barat Daya districts, 12 on the outer ring of the Papua Barat Daya union. VAL/MIN/MAX/NOGRID copied from the nearest real row. See "Border points" below | pch_ensMean.2026.01_ver_2025.12.01.csv | `D:\Create-Map-IDW\_localrun\fixtures\border_raw\pch_ensMean.2026.01_ver_2025.12.01.csv` | f2fdc7dde93294303867c247ec24366ef0900f1c1bf415a43e575a899857601a | 2779050 | `make_fixtures.py build` |
| SYN-HTH-BORDER | HTH stations exactly on a border. REAL-HTH (27 rows) plus 12 appended rows whose LON/LAT are exact `idkab.feather` vertices, written with `repr(float)`: 6 shared by two Papua Barat / Papua Barat Daya districts, 6 on the outer ring of the Papua Barat + Papua Barat Daya union (coast, and the land border with Papua / Papua Tengah). The HTH loader does not round, so these points arrive unchanged; each was checked to load bitwise equal and to intersect its district. See "HTH border points" below | HTH.csv | `D:\Create-Map-IDW\_localrun\fixtures\hth_border\HTH.csv` | 6060503246335d014d4ba05f1a769ec76d6ebe44a6a29394f136126dd2aac603 | 1794 | `make_fixtures.py build` |
| STATIC-NORMAL | Normal / Curah Hujan: **no user input file**, the maps read this static workbook | DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx | `C:\Users\thurs\.create_map_idw\static_data\DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx` | 51581f7181c4e444fff3c3c0eb6187f7922878bd9258fc82c15b247ef409e022 | 630854 | GitHub release v1.0 via `download_static_files()` |

Boundary dataset and depth raster (hashes in the manifest under `boundary_dataset` and `hgt1`): `idkab.feather` and `hgt1.tif` in `~/.create_map_idw/static_data`, same download.

## Generated assets

Files built by a project tool, not inputs. `tools/fixtures_manifest.py` hashes each into `generated_assets` of the manifest (path, sha256, size); an asset not built yet is recorded as missing with a WARN line. The 530 C2a district files are not listed one by one: the index carries each file's size and SHA-256.

| id | file | path | how built |
|---|---|---|---|
| GEN-HGT-V2 | hgt_v2.tif | `D:\Create-Map-IDW\_localrun\assets\hgt_v2.tif` | `python tools/build_hgt.py --out <path>` (display-only compact depth raster; its `.json` manifest sits beside it) |
| GEN-IDKAB-V2-INDEX | idkab_v2_index.json | `D:\Create-Map-IDW\_localrun\assets\idkab_v2\idkab_v2_index.json` | `python tools/build_idkab.py --out <folder>` (index of the 530 full-detail district files: rows, keys, bboxes, per-file SHA-256) |
| GEN-IDKAB-V2-GREY | idkab_v2_grey.feather | `D:\Create-Map-IDW\_localrun\assets\idkab_v2\idkab_v2_grey.feather` | same run (all districts, `coverage_simplify` 0.001 deg, drawn only) |

Map types and the fixtures they run on:

| map | fixtures |
|---|---|
| PCH monthly | REAL-PCH-M (also SYN-*, DER-FREE-PCH) |
| PCH dasarian | REAL-PCH-D |
| PSH dasarian | REAL-PCH-D (SH column), DER-PSH-D |
| PSH monthly | **none** (gap, see below) |
| ACH / ASH monthly | REAL-ACH-M |
| ACH / ASH dasarian | REAL-ACH-D |
| SPI | REAL-SPI-M |
| PROB (all six outputs) | REAL-PROB-M |
| VER (kuantitatif and kualitatif) and BIAS | REAL-PCH-M + REAL-ACH-M; with defects: SYN-MISS-VAL / SYN-DUPCONF / SYN-DUP / SYN-BORDER in place of REAL-PCH-M, SYN-MISS-CH in place of REAL-ACH-M |
| Normal | STATIC-NORMAL |
| HTH | REAL-HTH; SYN-HTH-BORDER for exactly-on-border stations |
| free names | DER-FREE-PCH, DER-FREE-ANL |

Gaps, plainly:
- **PSH monthly forecast**: no real `psh_*` monthly file or monthly forecast with an SH column exists on this PC (searched `D:\`, Downloads, Documents, Desktop, OneDrive). Not invented: renaming a `pch` file would feed rainfall mm in as percentages. Ask the maintainer for one.
- **Dasarian VER/BIAS pair**: REAL-PCH-D is 2025.04 das 3 and REAL-ACH-D is 2025.03 das 2; `detect_maps` pairs only the same period, so there is no dasarian pair. The monthly pair covers both verification modes.
- `OneDrive\Dokumen\3.PCH_MAR22 (1).xlsx` (a March-2022 PCH workbook) could not be opened by pandas (Errno 22) and was not used.
- `D:\Create-Map-IDW\_localrun\in_prakiraan.csv`, `in_analisis.csv`, `in_hth.csv` are **not fixtures**: `run_local.py` fills them with random smooth fields on the real station grid. `D:\Projects\bench\out\ach_synth.csv` is synthetic too. Nothing was found in `_localrun\colab-staff`, `arcgis`, `hftest`, `rel`, `readme`, `mockup` beyond copies of the REAL files above (`hftest\data` and `rel` hold the same names and sizes as `test_data`).

### Border points (what survives the 2-decimal rounding)

`load_prakiraan()` / `load_analisis()` round LON and LAT to 2 decimals, so **a raw boundary vertex does not survive**: the 24 SYN-BORDER points move up to 0.0049 deg (median about 0.003). No vertex in `idkab.feather` has both coordinates at exact 2-decimal multiples (checked: all 13.5 million per-row vertices). Whether a moved point still falls inside is part of what the baseline records: of the 12 edge points 6 stay on or inside the Papua Barat Daya union after rounding and 6 fall outside; of the 12 shared vertices 6 stay inside Papua Barat Daya and 3 more were never in it (Papua Barat only) and 3 fall out. SYN-BORDER is therefore a test that clipping and counting decide identically on points hugging a border, not a test of exactly-on-border arithmetic.

For exactly-on-border arithmetic use these **real rows already in REAL-PCH-M** (row = 0-based data row). Each lies within about 1e-13 deg of a district edge after rounding (11 idkab vertices are within 1e-9 deg of a 0.01 multiple; these five sit on the 0.05 data grid):

| LON | LAT | row | edge between |
|---|---|---|---|
| 140.75 | -6.60 | 15247 | Boven Digoel / Merauke (Papua Selatan); the edge is the line x = 140.75000000000011, a vertex of both |
| 140.75 | -6.65 | 15192 | Boven Digoel / Merauke (the other end of the same edge) |
| 97.25 | 4.75 | 52506 | Aceh Utara / Bener Meriah (Aceh) |
| 120.50 | -2.00 | 54191 | Luwu Utara (Sulawesi Selatan) / Poso (Sulawesi Tengah): also a province edge |
| 109.00 | 1.25 | 45041 | Sambas (Kalimantan Barat): region edge |

Because the edge sits 1e-13 deg east of the data point in the first two rows, the point is strictly inside the western district in float arithmetic; `intersects` and `within` still agree, but only a hair apart. To reach these rows select the districts by name (e.g. `Merauke, Boven Digoel`) or the province `Papua Selatan` and compare old/new clip and join rows. None of them lie in Papua Barat or Papua Barat Daya.

### HTH border points (SYN-HTH-BORDER)

`load_hth()` (`Main/processors.py`) reads the file with `pd.read_csv(sep=None, engine="python")` and `pd.to_numeric`; unlike `load_prakiraan()` / `load_analisis()` it does **not** round LON/LAT (checked in `Main/processors.py` and `Main/utils.py`), so a full-precision vertex arrives as written. One catch: that pandas parser is not correctly rounded, so many vertex texts come back one or two ulp off, which moves a point off the edge (a vertex read one ulp off made `intersects` False). `make_fixtures.py` therefore keeps only vertices whose `repr()` text loads bitwise equal (shared: 78200 of 99078, outer: 613666 of 862655) and, after writing, reads the file back with the real `load_hth()` and checks each appended point equals the vertex and `shapely.intersects` its district. The recipe and the 12 points (district names, vertices) are in `recipes.json` under `hth_border`. The rows keep the 27 real stations first; appended `No.` continues at 28, `POS` is the nearest real station plus `_border<n>`, `HTH` and `INDEKS_HTH` are copied from it. Rows from a parser that rounds correctly (another pandas version) may load differently: rerun the tool's check.

## `--wilayah` cases (plan 0.2)

Facts computed from `idkab.feather` and the real `flexible_match` / `load_basemap` (`include_others=False`) of `Main/static.py` at the baseline. Areas are geodesic (WGS84), in km2.

**Rule that shapes every case today** (`load_basemap`): each query is fuzzy-matched against the PROVINSI column first (`thefuzz` WRatio, cutoff 80). If **any** query matches a province, the request is a province request and all queries that matched nothing are dropped silently. The KABUPATEN column is only used when no query matched any province. Consequences are in the notes.

| id | `--wilayah` query | resolves to | rows in `shp_main` | notes |
|---|---|---|---|---|
| W1 | `Papua Barat` | Provinsi Papua Barat | 7 | a province, 60338 km2 |
| W2 | `Fak Fak` | Kabupaten Fak Fak | 1 | a single district (also `Fakfak` by fuzzy match, same result) |
| W3 | `Papua Barat, Papua Barat Daya` | Provinsi Papua Barat DAN Papua Barat Daya | 13 | several provinces; the usual `cfg.wilayah` |
| W3b | `Bali, Nusa Tenggara Barat, Nusa Tenggara Timur` | three provinces | 41 | several provinces, another island group |
| W4 | `Papua Barat, Kota Sorong` | Provinsi Papua Barat | 7 | province + district mix: **the district is silently dropped**, result equals W1. Not a real mix today |
| W4b | `Fak Fak, Kaimana, Kota Sorong` | Kabupaten Fak Fak, Kaimana, DAN Kota Sorong | 3 | several districts across two provinces (the only way a district-only request has more than one name) |
| W5 | `Sumenep` | Kabupaten Sumenep | 2 | a district stored as two rows (Jawa Timur islands) |
| W5b | `Pangkajene Kepulauan` | **Provinsi Kepulauan Riau** (7 rows) | 7 | **cannot be selected alone**: the fuzzy province match ("Kepulauan Riau") wins. No spelling tried (`Kabupaten ...`, `Kab. ...`, `Pangkajene dan Kepulauan`) reaches it; `Pangkep` ties at fuzzy score 86 with many `Kota ...` names; `flexible_match` picks from a Python set, whose order depends on the hash seed, so the result changes from run to run (checked: PYTHONHASHSEED 1-4 gave Kota Tebing Tinggi, Kota Pangkal Pinang, Kota Padang Panjang, Kota Tanjung Pinang). The district's two rows are only reachable by changing the matching rules |
| W6 | each of the 11 names below | the **province** | see below | name is both province and district |
| W7 | `Sulawesi Barat` | Provinsi Sulawesi Barat | 6 | tall narrow region, see below |
| W7b | `Kapuas` / `Barru` | Kabupaten | 1 | tall narrow districts reachable by name |
| W8 | `Kota Magelang` | Kabupaten Kota Magelang | 1 | smallest district a request can select, 18.56 km2, see below |

**W6, the 11 names that are both a province and a district** (from the data: `set(PROVINSI) & set(KABUPATEN)`): Banten, Gorontalo, Jawa Timur, Kalimantan Barat, Kalimantan Timur, Karimun Jawa, Maluku, Maluku Utara, Sulawesi Selatan, Sumatera Barat, Sumatera Utara. Each has exactly one district row (Karimun Jawa has only that row; the province has 1 row too). All 11 resolve to the **province** (exact match, rows: Banten 9, Gorontalo 6, Jawa Timur 41, Kalimantan Barat 15, Kalimantan Timur 11, Karimun Jawa 1, Maluku 13, Maluku Utara 13, Sulawesi Selatan 27, Sumatera Barat 20, Sumatera Utara 34), so the same-named district can never be requested on its own. Nine of those district rows are slivers or gap-fillers, not real districts: areas in km2 Banten 0.24, Jawa Timur 0.10, Kalimantan Barat 0.45, Kalimantan Timur 0.013, Maluku 9.9, Maluku Utara 0.19, Sulawesi Selatan 0.25, Sumatera Barat 0.66, Sumatera Utara 1.45. Karimun Jawa is one real 46.6 km2 island polygon that is both province and district. `Gorontalo` is a real Kabupaten Gorontalo of 2160 km2 inside Provinsi Gorontalo's 6 rows. These rows are still inside the province request, so they count in the join.

**W7, tall narrow region** (height / width of `shp_main.total_bounds` in degrees, from the data; provinces and districts ranked, regions under 1000 km2 left out of the district list, districts the matcher cannot reach left out): the province with the largest ratio is **Sulawesi Barat, 2.44** (2.72 deg tall, 1.12 deg wide, 16583 km2); next DKI Jakarta 2.01 (661 km2, only because of Kepulauan Seribu), then Sumatera Utara 1.46. Districts reachable by name: Barru 2.87 (1202 km2), Donggala 2.84, Kapuas 2.75 (17034 km2), Pulang Pisau 2.52. Higher ratios exist for Kepulauan Sangihe (3.68), Badung (3.64), Kepulauan Talaud (3.13), Halmahera Barat and Halmahera Utara (about 3.1), but all of those are among the 158 district names the matcher cannot reach alone (see below). Use W7 `Sulawesi Barat` as the tall narrow case, `Barru` as a district alternative.

**W8, smallest district by area**: by raw area the smallest rows are slivers: Kalimantan Timur 0.0135 km2, Halmahera Utara/Halmahera Barat 0.026, Jawa Timur 0.10. None of them can be requested alone (province name wins, or the `/` name is fuzzy-matched elsewhere). The **smallest district a request can reach is Kota Magelang, 18.56 km2** (Jawa Tengah), then Kota Mojokerto 20.22 and Kota Sibolga 20.36. Use `Kota Magelang` for W8; add one of the unreachable slivers only after the matching rules change.

**Unreachable districts**: 158 of the 530 district names cannot be requested alone because the province fuzzy match wins (e.g. `Sorong Selatan` -> Provinsi Sulawesi Selatan or Provinsi Papua Selatan, a tie that depends on the hash seed: PYTHONHASHSEED 1, 3, 5, 7, 8 gave Papua Selatan, 2, 4, 6 gave Sulawesi Selatan, so the case is not reproducible and the unreachable fact is only that the province name wins; `Pangkajene Kepulauan` -> Kepulauan Riau, `Kepulauan Sangihe` -> Kepulauan Riau, `Maluku Tengah` -> Maluku, `Administrasi Kepulauan Seribu` -> Kepulauan Riau). `python tools/make_fixtures.py wilayah` prints the full list. Phase C2 (which districts a request selects must be "exact, today's rules") has to keep this behaviour, or the plan has to say it is being changed.

**Hash-seed check** (`make_fixtures.py wilayah` with PYTHONHASHSEED 1 to 8): every printed fact is identical across seeds (the 158 unreachable names, W1 to W8 results, areas) except the extra `Sorong Selatan` line, which switches between Provinsi Papua Selatan (seeds 1, 3, 5, 7, 8) and Provinsi Sulawesi Selatan (2, 4, 6). It is not one of the W cases; use `PYTHONHASHSEED=0` when a fixed result is needed.

All wilayah cases run on the bundled grid files (they cover all of Indonesia); REAL-HTH only has stations in Papua Barat / Papua Barat Daya, so use W1/W3 for it.
