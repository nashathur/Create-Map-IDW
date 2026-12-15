# Plan: command-line entry point and smaller static downloads

Status (2026-12-07): plan only; nothing built. Revised after two Codex reviews the same day (findings checked against the code; records at the end). Choices marked **Open** are not decided yet.

## Goal

1. **CLI.** Anyone with Python can make maps in two lines, an install and a run, with no notebook, and scripts or scheduled tasks can call it:
   ```
   pip install git+https://github.com/nashathur/Create-Map-IDW.git
   create_map pch_ensMean.2026.01_ver_2025.12.01.csv --provinsi "Papua Barat, Papua Barat Daya"
   ```
   The computing happens on the caller's machine. A hosted web API stays out of scope.
2. **Smaller download.** A first run downloads only what it needs, not the whole of Indonesia. Today:
   - `idkab.feather` (199 MB) is downloaded on every first run;
   - `hgt1.tif` (137 MB) is downloaded whenever ocean depth is on.
3. **Nothing breaks unannounced.** The package-based Colab use in README and installs of older versions keep working. The breaking changes are listed in the release notes: the `create_map` rename (A0), the required region (`--provinsi`/`--kabupaten`, with `cfg.wilayah` deprecated; see "Region selection"), and the visual changes below.
   - `Prakiraan.ipynb` moves onto the package (user, 2026-12-07; Phase N). Today it carries its own old copy of the code: IDW interpolation, its own basemap and templates, Google Drive file lookup, and Arial downloaded from a third-party site.
   - **No Space work** (user, 2026-12-07). The Gradio Space was removed from `main` in `deab579`, and the GUI stays the Colab notebook. The untracked `space/` folder in the working copy is only source material for A1.

## Tolerances

| What | Must hold | Why |
|---|---|---|
| Rows kept by the region clip (`clip_points_to_region`, `intersects`, so boundary points included) | **Exact**, same rows | Feeds verification metrics and exported CSV |
| District matches of the counting join (`sjoin within`, `map_creation.py:545`, `:694`), every match row counted | **Exact**, same rows and multiplicity; order exact except in the CSV (next row) | Feeds `count_points`, narration percentages, Word tables |
| CSV row order (user, 2026-12-08) | The input file's row order, on every platform. The P0 checker compares CSV rows by content and count, order ignored | `main` wrote STRtree order, which differs between Windows and Linux (`8872054`) |
| Province/district category counts, PC/HSS/PSS, CSV rows, Word table contents | **Exact** | Numbers people rely on |
| Which districts a `provinsi`/`kabupaten` request selects | **Exact**, by the rules in "Region selection": a name either resolves to one region or the run stops | Changes every number above |
| Which districts a legacy `cfg.wilayah` request selects | **Exact**, today's `flexible_match` rules (C2.3), except fuzzy-score ties, which pick at random today (hash seed) and now stop the run | Old notebooks must keep their maps; a tied name never gave a reliable map |
| Region and district names in the index | **Exact** match with the boundary data | Both resolvers match against them |
| Requested districts' boundaries | **Full detail**, same rows, index, attributes and XY as today | Keeps every row above exact for any coordinate, on the grid or off it (HTH stations) |
| Grey neighbour areas | Visual: shared edges line up, coasts look like coasts; judged on renders at the smallest district view and at province view | Only drawn, never counted |
| Ocean depth layer | Aesthetics only; no quantitative use. Any change that keeps the sea looking like sea is fine | User's call, 2026-12-07 |
| Fonts | Visual: text fits its panel, labels readable, no new overlaps | Looks only |
| Download size | Working range: tens of MB for one province | Cost only |
| CLI vs notebook run, same settings | Exact on every data row above; same image content. Timestamps in names and Gemini text excluded | Same `execute()` underneath |

Visual changes that become the default for every user: the depth layer (C1), the grey neighbour areas (C2), the font (D2), the header's agency and station lines (D3), and Bias maps without depth when depth is off (A5). Everything else must produce the same data.

The notebook is the exception: its maps change on purpose, from its own IDW copy to the package's PCHIP output. Its new output is held to the CLI row above, not to its old output.

## Region selection (user, 2026-12-07)

The single `wilayah` field becomes two, `provinsi` and `kabupaten`. Fuzzy matching no longer picks a region; it only suggests one in an error. Why: today's `flexible_match` (`static.py:184`) has three faults, all found in wave 1:
- the province column is tried first, so 158 of 530 district names can't be requested on their own (Pangkajene Kepulauan among them);
- the 11 names that are both a province and a district always resolve as the province, and in a province + district mix the district is silently dropped;
- fuzzy-score ties are broken by Python set order, which changes with the hash seed. "Pangkep" gave four different wrong districts in four runs, and "Sorong Selatan" flips between Papua Selatan and Sulawesi Selatan.

A wrong pick still draws a good-looking map, so nobody notices that the counts are wrong. The new rule is that a name resolves to exactly one region, or the run stops.

**Fields:**
- CLI: `--provinsi "A, B"` and `--kabupaten "C, D"`, each comma-separated. At least one is required; both together select the union. There is no `--wilayah` in the CLI.
- Package: `cfg.provinsi` and `cfg.kabupaten`, same meaning. Each takes a comma-separated string or a list; empty items are ignored.
- `cfg.wilayah` stays for one release as a deprecated path. It resolves with today's `flexible_match` rules, so old notebooks get the same maps, faults included, with one exception: a fuzzy-score tie stops the run instead of picking at random (user, 2026-12-08; C2.3). `region_request()` warns once per process with a `FutureWarning`: unlike `DeprecationWarning`, Python shows it by default, and the warning is raised inside the package, not in the user's cell. Setting `cfg.wilayah` together with either new field stops with BAD_ARG. The release after removes it.
- **Resets:** `cfg` is global and outlives each run, so every caller that sets a region sets all three fields and leaves the unused ones `None`. That covers `Main.create_map` (A1), the notebook (N1), and `stress.random_config` (C2b, which today writes only `cfg.wilayah`). Tests cover a legacy run followed by a new-field run, and the reverse.
- Each name is matched only against its own column: `provinsi` against `PROVINSI`, `kabupaten` against `KABUPATEN`.

**Matching, in order (new fields only):**
1. **Clean both sides the same way:** case ignored; every punctuation character replaced by a space (`Kab.Sorong` becomes `kab sorong`, `Fak-Fak` becomes `fak fak`); runs of spaces collapsed; then a leading `kab`/`kabupaten` word dropped. A leading `Kota` is kept, because `Kota Sorong` and `Sorong` are different districts.
2. **Exact match** of the cleaned name against the cleaned column. A match selects every row with that name (Sumenep and Pangkajene Kepulauan have two rows each).
3. **Short-name table** `Main/assets/region_aliases.json`, maintained by hand: `{"kabupaten": {"Pangkep": "Pangkajene Kepulauan", "Sorsel": "Sorong Selatan", "Toba": "Toba Samosir"}, "provinsi": {}, "province_slivers": [...]}`. Keys are cleaned the same way; each value must be an exact dataset name. C2b ships these three entries; the user adds the names staff use, one line each.
4. **No match:** stop with `ERROR create_map NOT_FOUND: no kabupaten "Raja Ampatt" | fix: did you mean Raja Ampat? (full list: create_map --list-regions)`. The suggestions are the up-to-three best `thefuzz` scores, ties listed in alphabetical order. They are only text in the message; nothing is selected.
- **Province-named slivers:** nine `KABUPATEN` rows carry their province's name and are slivers or gap-fillers, not districts (`tests/fixtures.md`, W6): Banten, Jawa Timur, Kalimantan Barat, Kalimantan Timur, Maluku, Maluku Utara, Sulawesi Selatan, Sumatera Barat, Sumatera Utara. They are listed under `province_slivers`. `--kabupaten` with one of them stops with `BAD_ARG: "Maluku" is a province | fix: use --provinsi "Maluku"`, and `list_regions()` leaves them out. They are still selected as part of their province, as today. Gorontalo (a real 2160 km2 district) and Karimun Jawa (its own one-row province) stay selectable as districts.
- Checked 2026-12-07 on the index: after cleaning, the 530 district names are unique across all provinces, and no `KABUPATEN` value carries a `Kabupaten` prefix. So a district needs no province qualifier. If a future dataset repeats a cleaned name in two provinces, the resolver stops with BAD_ARG naming both provinces; a qualifier syntax is added only then.
- `--list-regions` prints one line per province, `Province: district, district, ...`, and exits.

**Contract:**
- `static.resolve_region(provinsi, kabupaten) -> RegionSelection` with:
  - `keys`: district keys, in `src_order`;
  - `parts`: `(level, name)` pairs in request order, provinces first, duplicates dropped; this is what the title uses.
- The legacy resolver returns the same type from `cfg.wilayah`.
- Errors raise `static.RegionError(code, what, fix)`, a `ValueError` subclass. The CLI prints it as the ERROR line and exits 2. Region errors are raised before any map runs, so NOT_FOUND exits 2 like BAD_ARG.
- `static.list_regions() -> {province: [district, ...]}`: provinces and districts sorted alphabetically, two-row districts listed once, slivers left out. `--list-regions` and the notebook lists read it.
- Callers: the CLI, the notebook, `execute()`, and `stress.py` (`_clip_grid_to_wilayah` and its messages, `stress.py:57-86`; `random_config`/`run_stress_test`, `stress.py:205-293`).

**Plumbing:**
- Today the region reaches `get_basemap` two ways:
  - as the last item of each processor's `info` tuple (`cfg.wilayah` at `processors.py:94, 128, 176, 191, 247, 262, 353, 379, 461, 484`), passed on by `map_creation.py:244-246`;
  - by a direct call in `get_verif`, `get_basemap(cfg.wilayah)` at `processors.py:381`, used for the clip that feeds PC/HSS/PSS.
- `stress.py:66` reads it the same way.
- All of these become `static.region_request()`, a hashable value built from `cfg`: the legacy string, or the two cleaned name tuples. `get_basemap` keeps its cache key on that value. `map_creation.py` doesn't change.
- Tests run both verification modes through the new fields.
- **Rows:** the selected rows are the union of both fields' matches, sorted by `src_order`; a district inside a requested province adds no duplicate rows.
- **Grey neighbours** exclude the selected rows themselves, by `src_order`. For a one-level request that is the same set as today's exclusion by name (`static.py:248`), because district names are unique.

**Title and narration:**
- **Title:** built from `parts` with today's mixed-level code (`static.py:259-276`). A one-level request gives exactly today's title for the same names. Mixed titles ("Provinsi A DAN Kabupaten B") were unreachable until now.
- **Narration:** `narasi._per_province` (`narasi.py:295-296`) narrates per province when the title starts with "Provinsi". A mixed request would then be narrated as if every district's whole province were selected. It also requires that the title contains no "Kabupaten". Mixed and district-only requests are narrated as one region, as district requests are today. Legacy titles are never mixed, so their narration doesn't change.

**Execution log:** the header stays at 15 columns. `logger.py` copies the remote CSV and appends rows under its existing header (`logger.py:95-99`), so a new column would leave its values unnamed. New-field runs write `provinsi: A, B; kabupaten: C` into the `wilayah` column, leaving out an empty part. Legacy runs write `cfg.wilayah` as today. A test appends to an existing old-format log.

**Tests** (A3 for the CLI, C2b for the resolver):
- each cleaning rule;
- an alias hit, plus a check that every alias value exists in the index and no alias key equals a different real name after cleaning;
- NOT_FOUND with suggestions, alphabetical ties included;
- a province sliver given as `--kabupaten` gives BAD_ARG;
- `cfg.wilayah` together with a new field gives BAD_ARG, and the two reset transitions above;
- the legacy path warns once and gives today's `shp_main` for the P0 cases;
- a mixed request's title and narration;
- the same `--kabupaten` request gives the same result under several `PYTHONHASHSEED` values.
- **P0 checker:** C2b extends `tools/diffcheck.py` so a spec can carry `provinsi`/`kabupaten`. The old side then runs the equivalent `wilayah`, for names today's matching resolves correctly. The new-field-only cases (unreachable districts, aliases, errors) are checked in `tests/test_region.py`, since today's code has no right answer to compare against.

## Phase 0: acceptance harness first

Every later phase is judged by it.

0.1 **Baseline.** Fetch first; the local `main` was stale (`aa59c19` vs `origin/main` `0229bc7`, 2026-12-07). The work starts from `origin/main` as fetched on the day work starts. That SHA goes into the manifest (0.4), and every "today" in this plan means that revision. One example: it already simplifies grey areas per district at 0.001 deg (`d39d5b8`), not at 0.01.

0.2 **One fixture list** in `tests/fixtures.md` (or a manifest file), naming each input and where it lives. The large files stay out of git, with a download note. Cover:
- forecast PCH and PSH, dasarian and monthly;
- analysis ACH, ASH and SPI;
- probabilistic (all six outputs);
- a VER pair in both verification modes, and a BIAS pair;
- Normal, which has no input file;
- HTH with off-grid station coordinates;
- notebook-style free names that the detector doesn't recognise (e.g. `cfsicjan.csv`, `analisis2601.xls`);
- duplicate rows, missing values, and points exactly on a district border and on the region edge;
- region cases, run through the legacy `cfg.wilayah` path against today's code, and through `--provinsi`/`--kabupaten` (see "Region selection"):
  - a province;
  - a single district;
  - several provinces;
  - a mix of province and district;
  - a district stored as two rows (Sumenep, Pangkajene Kepulauan);
  - a name that is both a province and a district (e.g. Maluku; 11 such names);
  - a tall, narrow region;
  - the smallest district by area;
  - new fields only: a district that today's matching can't reach (Pangkajene Kepulauan), a short name from the alias table (Pangkep), a district named like a province (Maluku as `--kabupaten`), and an unknown name (stops with NOT_FOUND). For a name today's matching resolves correctly, the new fields must give the same `shp_main`.

0.3 **A differential checker** (kept in the repo, e.g. `tools/diffcheck.py`).
- **How it runs:** one map twice, old code and new code, each in its own process so `cfg` and the caches can't leak between them.
- **What it compares:**
  - the clipped rows, the join rows (multiplicity and order included) and the basemap's `shp_main`, all captured *before* the template step, because `execute()`'s templated return no longer carries them;
  - `province_data` and `kabupaten_data`;
  - the verification metrics;
  - the CSV export;
  - the Word table data;
  - the map image (pixel diff).
- **It freezes time** and stubs out Gemini and GitHub logging.
- **Pixel acceptance:**
  - data rows must always be exact;
  - pixels must be exact, except for the visual change that phase is approved to make (C1 depth, C2 grey areas, D2 font, A5 Bias sea);
  - each run reports which parts of the image changed.

0.4 **Manifest.** It records:
- the baseline SHA;
- the fixture hashes;
- the source boundary dataset's hash;
- the hashes of generated assets;
- tool versions.

This makes a later exactness failure reproducible.

The Phase B membership numbers were exploratory only. They don't follow this production path (see the first review record).

## Phase A: CLI around one resolved map

A0. **Free the name `create_map`** (user, 2026-12-07: the command and the shared function share one name, `create_map`). Today `create_map` is the low-level raster drawer in `map_creation.py:475`, so it is renamed to a more generic name, with its scatter twin renamed to match:
- `map_creation.create_map` → `draw_map`; `map_creation.create_scatter_map` → `draw_scatter_map`. Signatures and behaviour unchanged.
- **Callers to update:**
  - `Main/processors.py` (the import at line 20 and 15 calls);
  - the lazy export table in `Main/__init__.py` (lines 20, 29, 200);
  - `tests/test_fallbacks.py:38`;
  - the module docstring at `map_creation.py:4`, the comments at `processors.py:440, 520, 530`;
  - the `create_map()` mentions in `CLAUDE.md` and `AGENTS.md`.
- **Left alone here:** `Prakiraan.ipynb` defines its own `create_map` and doesn't import the package's; Phase N replaces that code.
- **Compatibility** (user, 2026-12-07: keep the old names with a warning):
  - `Main.map_creation.create_map` and `create_scatter_map` stay as thin wrappers. Each calls `draw_map` / `draw_scatter_map` with the same arguments and first issues `warnings.warn(..., DeprecationWarning, stacklevel=2)`, naming the new function.
  - Only the root import `from Main import create_map` changes meaning, to the new run function. That can't keep both meanings.
  - The release notes show the migration for both import forms.
  - A test checks that each old name warns once and returns the same result as the new name.
- **Check:** the full test suite passes, and the P0 checker shows identical output before and after.

A1. **Shared run function** `Main/run.py: create_map(entry, paths, provinsi, kabupaten, out_dir, taken=()) -> (name, files, seconds)`, exported as `Main.create_map`.
- **Temporary region bridge:** A1 lands in wave 2, before C2b builds the resolver. Until then it sets `cfg.wilayah = ", ".join(provinsi + kabupaten)`, so it runs on today's matching. The bridge is marked `# bridge: removed by C2b` and has no tests of its own. C2b replaces it with the three-field reset ("Region selection").
- **Starting point:** the per-map part of the untracked `space/runner.py` (`_set_cfg`, `run_map`), copied in as source. The Space itself is not touched or revived.
- **Input:** one already-resolved map entry, carrying the fields `_set_cfg` reads (`role`, period, version, columns, and the options in its `opsi`). Raw `detect_maps()` output is not enough: it has no `role`, so an ACH file would land in `cfg.file_prakiraan`. There is one options schema, the entry's `opsi`, and no second `options` argument.
- **Moves with it:**
  - setting `cfg`;
  - calling `execute()`;
  - saving the PNG (it stays an in-memory image otherwise), including the six probabilistic maps;
  - collecting the CSV and Word files;
  - readable names, kept duplicate-safe through `taken`;
  - freeing figures and images.
- **Expected outputs:** before the run, the function lists the files the entry should produce (1 PNG, or 6 for probabilistic; the CSV if asked; Word if asked and possible). After the run it checks each one. A requested file that wasn't made, e.g. Word (`word.py:288` swallows its errors), is reported back, not hidden.

A2. **`Main/cli.py`** (argparse) plus `[project.scripts] create_map = "Main.cli:main"`. The command has the same name as the function it calls.
- **Positional:** input files. They are resolved with `parse_filename` and `detect_maps`, which also pairs a forecast with an analysis CH file into VER/BIAS.
- **Choosing maps:** by default the preferred entry per code and period. `--all-versions` adds the backups (`cadangan`). `--maps CODE,...` picks maps; `--list` prints the detected maps and exits.
- **Files the detector doesn't recognise:** a shared resolver in `Main/run.py` handles them, and the notebook (N1) uses the same resolver.
  - `--forecast FILE` and `--analysis FILE` give each file its role. That covers a VER/BIAS pair made of two free-named files.
  - Columns are found with `standard_column`, as for detected files.
  - `--jenis --tipe --skala --year --month --dasarian --version YYYY-MM-DD` set the rest. They are required for HTH, whose filename carries no dates, and for any free-named file.
  - `--jenis Normal` with no input file makes the Normal map.
- **Required:** a region, `--provinsi` and/or `--kabupaten` (user, 2026-12-07: no default; matching rules in "Region selection"). With neither, the command stops with `ERROR create_map BAD_ARG: no region given | fix: add --provinsi "Papua Barat, Papua Barat Daya" or --kabupaten "Raja Ampat" (comma-separated; create_map --list-regions shows the names)` and exit code 2. The help text and README examples always show it. `--list-regions` prints the names and exits.
- **Options:** `--station`, `--out DIR`, `--png-only`, `--no-depth`, `--word`, `--csv`, `--verif-mode`.
- **Combinations that can't work** stop with BAD_ARG (exit 2) before anything runs. `runner.py:150-152` disables these silently today:
  - `--word` with `--png-only`;
  - `--word` when every selected map is Bias.
- **`--word` with Bias among other maps** (user, 2026-12-08): the run goes on, and Bias gets no Word file.
  - **Why:** a forecast + analysis pair selects BIAS by default, so stopping would block Word output for every pair unless staff named the other maps with `--maps`.
  - **The warning:** one line on stderr, `WARN create_map WORD_SKIPPED: no Word file for Bias maps | fix: none needed; the other maps get theirs`.
  - **What still happens:** the other maps get their Word files, and Bias's PNG (and CSV if asked) are made as usual. Bias's expected outputs don't include Word, so the exit code stays 0 when everything else was made.
  - **Tests:** a pair with `--word` exits 0, makes Word for VER only, and prints one WARN line; `--maps BIAS --word` exits 2.
- **Output:**
  - stdout carries only the paths of the files made. The command runs each map with stdout redirected to stderr, so status lines, CSV export, Word fallback, logger and IPython display prints all land on stderr (`status.py:12`, `map_creation.py:757`, `word.py:150`, `logger.py:57`, `template.py:395`);
  - exit code 0 when every expected file was made; 1 when some failed, with one `ERROR create_map <CODE>: ...` line each; 2 for bad arguments;
  - the package can't import `C:\Tools\common\clierr.py`, so it writes the same line format itself.
- **Bias:** `--no-depth` applies to Bias too, once A5 lands.

A3. **Tests**, written by the A2 job (`tests/test_cli.py`, `tests/test_run.py`):
- arguments → resolved entries, free-named files with `--forecast/--analysis` included;
- `--list` on the fixtures;
- HTH without dates gives exit 2 and one ERROR line;
- `--word --png-only` gives exit 2;
- Normal with no file runs;
- a run writes the files it reports, all six for probabilistic;
- a forced Word failure gives exit 1;
- subprocess runs: stdout holds only paths, including on the CSV and Word failure paths;
- the P0 checker shows no difference between the CLI and a direct `Main.create_map` call.

An integration run of all fixtures through the CLI follows once wave 3 is merged.

A4. **README: a full factual pass**, not just a new section. Codex drafts the wording; Claude checks the facts.
- **Add:** a "Command line" section.
- **Correct:**
  - the ~330 MB download figures (`README.md:96, 176, 184, 241`);
  - "Bias always shows depth";
  - the font and grey-area notes;
  - the `create_map` rename.

A5. **Bias follows the depth switch** (user, 2026-12-07). Today `bias_map` draws depth even when depth is off (`processors.py:519-526`).
- **Change:** drop the `if not cfg.hgt: show_hgt(ax)` branch; keep the "Saving bias map" status line. Then Bias draws depth exactly when every other map type does: `cfg.hgt` on and not `png_only`.
- **Watch:** Bias colours the bins near zero white (`#ffffff`, `processors.py:516`), and without depth the sea is white too. Render one Bias map with depth off and check that the coastline still reads, from the district outlines.
- **Check:** with depth on, the P0 checker shows Bias unchanged; with depth off, only the sea pixels differ, and every data row stays exact.

## Phase N: the notebook onto the package

`Prakiraan.ipynb` stops carrying its own code and calls the package, so the notebook and the CLI make the same maps.

N0. **Inventory** (read-only). List each notebook cell's job:
- inputs: form fields, file names, period selections;
- outputs: where files go;
- anything the package lacks.

Each item is marked as kept (it calls the package), replaced (the package does it), or dropped. The result goes into this plan before N1 starts.

**Already found (2026-12-07): Google Drive only serves static files.**
- **Setup:** the notebook signs in to Google (`auth.authenticate_user()`) and builds a Drive API client.
- **What it reads:** with folder IDs, it reads the static files: the boundary feather, `hgt1.tif`, the normals spreadsheet and the map templates (`get_cached_file`).
- **Not from Drive:** the forecast and analysis files are read from the Colab session's local files, under free names (`Prakiraan.ipynb:37, 39`).
- **Never used:** `output_id` and `MediaIoBaseUpload` are defined but not used, so nothing is written back to Drive.

The package now supplies all of those files itself, so N1 drops the Drive connection and the Google sign-in (user, 2026-12-07: nobody updates files in that Drive folder any more).

**Inventory (2026-12-07):** 40 cells (19 code, 21 headings). Cell numbers count from 0.
- **1, form (plain variables, no `#@param`):**
  - Fields: `jenis_peta`, `tipe_peta`, `skala_peta` (lists), `year`, `months` (list), `month_ver`, `year_ver`, `dasarian`, `dasarian_ver`, `wilayah`, `hgt`.
  - Forecast and analysis files: `file_prakiraan` + `type_prakiraan`, `file_analisis` + `type_analisis`, free names in the session folder.
  - Marking: **kept**, rebuilt as the N1 form.
- **2, file check:** `os.path.exists` on the two names, but `file_prakiraan` only when Prakiraan is listed and `file_analisis` only when Analisis is listed (no check for Verifikasi, Probabilistik or Bias, which also read files). **Replaced** by the shared resolver (A2).
- **5, installs and imports:**
  - Installs `pyinterpolate`, `scikit-learn`, `fuzzywuzzy`, `netCDF4`, `cartopy`, `dask` and others, and imports about 50 names. The package declares its own dependencies.
  - Also imports `docx`, which no cell uses. **Replaced** by one `pip install` cell.
- **7, Drive sign-in and folder IDs (`input_id`, `output_id`):** **dropped** (Drive finding above).
- **10, Drive helpers (`get_subfolder_id`, `get_file_id`, `process_file`, `list_folders`) and `build_df`:** **dropped**; `build_df` was used only to read the normals file, which the package loads.
- **12, Arial:** `wget` from `font.download`, unzip, move into `fonts/` (`font_path`). **Replaced** by `static.font_path` (fonts come from the release now; D2b after that).
- **14, basemap:** Drive-cached `load_idkab`, `flexible_match`, `load_basemap`, `get_basemap`. **Replaced** by `static.py`.
- **16, loaders:** `load_prakiraan` and `load_analisis` read `.csv`, `.xls` or `.xlsx` and round LON/LAT. **Replaced** by `utils.py` loaders and the resolver.
- **18, helpers:** `categorize_ch`, `categorize_index`, `calculate_metrics`, `count_points`, dasarian/month names, `date_checker` (never called). **Replaced** by `utils.py`.
- **21, 23, 25, 27, 29, 33, 35 (processors, template, overlay):** `get_pch`, `get_psh`, `get_ach`, `get_ash`, `get_pch_prob`, `get_verif_quan`, `get_verif_qual`, `get_normal`, `bias_map`, `image_template`, `overlay_image`. **Replaced** by `processors.py` and `template.py`. Notebook-only quirks go away with them: `get_verif_qual` is never called, and Bias shows depth from a separate `rasterio` read. Bias (`bias_map`, cell 29) is `VAL - CH` only and adds no colour bar, and `execute(info)` never passes it to `overlay_image` or displays it, so the notebook's Bias map shows nothing.
- **31, `create_map`:** its own copy, with IDW (`idw_numpy`, `cKDTree`, nearest-point fallback) and its own depth layer. **Replaced** by `map_creation.create_map` (PCHIP, one shared depth layer).
- **37, `execute(info)`:** dispatch on `peta`. **Replaced** by `Main.execute`.
- **39, loop:** runs every `jenis_peta` x `tipe_peta` x `skala_peta` x `months`.
  - Skips Sifat Hujan for Probabilistik, Normal and Verifikasi, and Normal x Dasarian.
  - When `month == 1` it overrides to `year_ver = year - 1`, `month_ver = 12`. This overwrites the global `year_ver` / `month_ver`, so it leaks into every later item of the same run; N1 must scope it per item.
  - Bias is not skipped for Sifat Hujan, so it runs twice when both `tipe` are listed.
  - **Kept** as the N1 run loop (the loop and the skip rules; the January rule needs a decision, see below).
- **Outputs:** the notebook writes nothing to disk and nothing to Drive. `overlay_image` builds `file_name` (`peta_<timestamp>_...png`) but only calls `plt.show()`; the image stays in memory. N1's download step is **new**: the PNG saving will come from A1's `create_map` (the package's `execute()` only returns an in-memory image today), not from the package as it stands.
- **Not in the notebook, so nothing to drop:** Word, CSV export, Gemini captions, SPI, HTH, `verif_mode`, the station name line, execution log.

**Package lacks:**
- A multi-map loop over map types, scales and months. The CLI (A2) covers it; the notebook keeps its own loop until then, or calls `create_map` per item.
- The January rule: `year_ver = year - 1`, `month_ver = 12` when `month == 1`. In the package the version period is always set by the caller. **Decided (user, 2026-12-08): dropped.** The version comes from the file name when the resolver detects it; for free-named files, the form's `year_ver`/`month_ver`/`dasarian_ver` are used as typed, the same as the CLI. No January override.
- Qualitative verification is reachable only through `cfg.verif_mode`; the notebook's `get_verif_qual` was dead code, so nothing is lost.
- Everything else in the notebook has an equivalent in `Main/`.

N1. **Rebuild the notebook** on the inventory:
- **Install:** one cell, `pip install git+...@v1.2` (the release tag from this plan). The tag is created on the reviewed branch head *before* the merge (see the release section), so the pinned reference always exists.
- **Form:** one cell of `#@param` fields mirroring the CLI options.
- **Region:** chosen from lists, not typed (`#@param` dropdowns can't select several items, so these two are `ipywidgets.SelectMultiple`). The two lists are independent, matching the CLI's union:
  - the first lists the provinces;
  - the second lists every district as `District (Province)`, sorted by province, then district.
  
  Choosing a province never filters or narrows the district list, so Papua Barat + Raja Ampat (in Papua Barat Daya) can be picked. Both lists come from `list_regions()`, so every choice is an exact name. Choosing nothing in both stops with the same ERROR line as the CLI.
- **Run:** the uploaded files go through the shared resolver (A2: detected names, or a forecast/analysis role field for free names; Normal without a file), then `create_map` once per map, then the files are offered for download.
- **Input files:** uploaded to the Colab session as today.
- **Removed:**
  - the IDW copy;
  - its own basemap and template handling;
  - the `wget` of Arial from `font.download` (the fonts come from the package after D2b);
  - all of Drive: `auth.authenticate_user()`, the Drive API client, the folder IDs (`input_id`, `output_id`, the basemap folder), `get_subfolder_id`, `get_file_id`, `get_cached_file`, `list_folders`, and the `googleapiclient` imports. No Google sign-in step is left.
- **Check:**
  - one run per map type on the P0 fixtures, free-named files included, matches the CLI run with the same settings, to the "CLI vs notebook" tolerance;
  - a fresh Colab runtime run end to end against the tag (Claude or the user; Codex can't run Colab). It runs in the final step, after D2b is merged, so the font removal is covered too.

## Phase B: measurements (done 2026-12-07)

Env `work`. Scripts and images are in `_localrun/measure/`, not committed.

What the files are now:
- `idkab.feather`: 532 rows, 13.5 M vertices, with an unused Z coordinate. Columns `KABUPATEN`, `PROVINSI`, `PULAU`; no district code. Sumenep and Pangkajene Kepulauan have two rows each. No district name appears in two provinces, but 11 names are both a province and a district (e.g. Maluku, Banten).
- `hgt1.tif`: int16 at 0.005 deg, tiled, **uncompressed**.

| File / change | Size | Note |
|---|---|---|
| idkab as published | 198.5 MB | |
| drop Z + zstd feather (lossless in 2D) | 181.7 MB | |
| drop Z + FlatGeobuf | 216.5 MB | |
| coverage simplify 0.0001 / 0.0003 / 0.001 deg + zstd | 42.3 / 20.2 / 8.1 MB | Changes district assignments, so never used for counting. At 0.001 it is C2's grey file |
| Papua Barat Daya + 2 deg neighbours, full detail, zstd | 26.4 MB | |
| Raja Ampat: province files in bbox + 2 deg / in the map view / its own district file | 30.4 / 14.6 / 5.6 MB | `basemap_limit.py` |
| Papua Barat + PBD: the same three | 37.7 / 37.7 / 14.2 MB | |
| grey file, `simplify(0.01)` per district | 1.4 MB | Coordinate-identical to the 0.01 runtime step (25 Raja Ampat neighbours) |
| hgt as published | 136.7 MB | |
| DEFLATE + predictor (lossless) | 25.7 MB | |
| half resolution 0.01 deg + rounded to 10 m + DEFLATE | **4.5 MB** | Raja Ampat render: max 5/255 per channel |
| COG with overviews | 44.6 MB | Not needed (C1 keeps one national file) |

Grey areas, Raja Ampat render (`render_grey.py`, images in `out/render/grey_cov0.001/`):
- **`simplify(0.01)` per district** (the code before `d39d5b8`): about 7 px segments at district zoom, triangle islands, doubled borders between grey districts, and a mismatched edge against the yellow.
- **`coverage_simplify` at 0.001:** clean shared edges and real coastlines. Simplifying 34 districts took 5.8 s.
- **Not yet compared:** `main`'s current per-district `simplify(0.001)`. C2.5's renders compare against it.

These are exploratory image diffs on one kabupaten (Raja Ampat PCH). That's enough for depth, which is aesthetics only. It isn't used to accept boundary changes, since C2 keeps the requested districts at full detail.

Fonts: in the Raja Ampat render and a specimen of the template strings, Liberation Sans Regular and Bold match Arial's widths exactly (e.g. the title is 868 px in both). Liberation has no Medium; Arial Medium is about 5% narrower than Liberation Regular on the kabupaten labels.

## Phase C1: depth file (small, independent)

- Build `hgt` at half resolution (0.01 deg), rounded to 10 m, DEFLATE with predictor, about 4.5 MB (`tools/build_hgt.py`).
- **New name everywhere:** it is published as `hgt_v2.tif`, and the code uses that name in every place it names the file today:
  - the `STATIC_FILES` key (`config.py:131`);
  - `download_required_files` (`static.py:83`);
  - `get_hgt_data`'s read and recovery (`static.py:327, 335-336`);
  - the cache comment (`static.py:129`).

  The download check only tests whether the file exists (`static.py:89`), so pointing the old name at a new URL would leave every existing 137 MB cache in place. `hgt1.tif` stays published for older versions; an old cached copy is simply no longer read.
- It stays one national file. No regional depth reads, so the depth view box and colour-range questions don't arise. `show_hgt` still takes min/max from the whole array, as today.
- **Check:**
  - one render per map type looks right (aesthetics only, no exact comparison);
  - an empty cache downloads `hgt_v2.tif`;
  - a cache holding the old `hgt1.tif` also downloads and reads `hgt_v2.tif`.
- The code switch is part of the C2b job, which owns `static.py`'s download and cache code in its wave.

## Phase C2: requested districts at full detail, one small grey file

Settled 2026-12-07 (user).
- **Requested districts:** only these are downloaded at full detail. They are the only shapes the exact calculations use: the clip (`static.py:291`), the counting joins (`map_creation.py:545, 694`) and the raster clip mask (`map_creation.py:443`).
- **Grey neighbours:** they are only drawn (`map_creation.py:305-307`). They come from one small national file, built in advance with `shapely.coverage_simplify`.

Measured: Raja Ampat needs about 14 MB and Papua Barat + Papua Barat Daya about 22 MB (each district's full detail plus the 8.1 MB grey file), against 199 MB today.

C2.1 **Build script** kept in the repo (`tools/build_idkab.py`). It records the source checksum, tool versions and the CRS (verified, not overridden). It needs shapely ≥ 2.1 with GEOS ≥ 3.12 for `coverage_simplify`. That is a build-tool requirement only, not added to the package's runtime dependencies. It writes three things.
- **One zstd feather per district key:**
  - **Key:** a slug of province and district. The source has no district code column.
  - **Contents:** full detail, 2D (the unused Z is dropped), with every source row of that district kept. Sumenep and Pangkajene Kepulauan carry two rows each.
  - **Row identity:** each row keeps its original index (and index name), a `src_order` column with its position in the source file, and all attributes.
  - **Build check:** the XY coordinates and CRS of every file equal the source's.
- **One grey file for all of Indonesia:**
  - built with `shapely.coverage_simplify(all districts, 0.001)`, then 2D zstd, about 8.1 MB;
  - its rows carry the same index and `src_order` as the district files;
  - all districts are simplified together, so neighbours share one simplified edge.

  The tolerance is the method's simplification setting, not a guaranteed maximum shift. Whether the grey areas look right is judged on renders (C2.5), including the smallest district view, where 0.001 deg is the most pixels. Accepted (user, 2026-12-08) on the wave 1 renders: at Kota Magelang, the closest zoom, a hairline of grey edge shows beside the yellow in places; the province view is clean.

  There is no overlap check or repair (user, 2026-12-07: the old border defects came from the coarse resolution, not from the source data). So the coverage's validity stays deliberately unverified, and the renders are the check.
- **An index** of a few KB, shipped in `Main/assets/` (written there by C2b):
  - per source row: province, district name, key, original index, `src_order`, and the **full-detail** bounding box;
  - per key: file name, size and checksum;
  - the grey file's name, size and checksum;
  - a dataset version.

C2.2 **Release:** the files go up on their own data release (e.g. tag `data-v2`, assets `idkab_v2_<key>.feather` and `idkab_v2_grey.feather`, plus `hgt_v2.tif`), so the code releases stay readable. That is 534 assets, under GitHub's 1000-per-release limit. `idkab.feather` and `hgt1.tif` stay on v1.0 for older versions. Uploading is a publish step: the user approves it first.

C2.3 **Loading.**
- **`load_idkab(keys)`:**
  - **Signature:** it now takes the district keys that `resolve_region` returns (see "Region selection"), and its national form is removed. Its only caller on `main` is `load_basemap` (`static.py:204`); the notebook is rebuilt in Phase N.
  - **What it does:** downloads the requested districts' files and returns them in source order.
- **`provinsi`/`kabupaten` requests** resolve by the rules in "Region selection": each field against its own column, exact after cleaning, then the alias table, else NOT_FOUND. Fuzzy matching only suggests names.
- **Legacy `cfg.wilayah` requests keep today's rules exactly** (`static.py:178, 216-228`), run against the index's names. This is a deprecated path, kept for one release:
  - the `PROVINSI` column is tried first, then `KABUPATEN`;
  - each query goes through `flexible_match` against the set of that column's names: exact, then the "Kota"/"Kabupaten" prefixes, then fuzzy at 80;
  - the first column with any match wins, and the request is resolved at that level only. In a mixed province + district request, a query that only matches the other level is dropped, as today;
  - a matched name selects every row with that name;
  - a name that is both a province and a district resolves as the province.

  - **Ties stop the run** (user, 2026-12-08). In either fuzzy step of `flexible_match` (the plain query, then the prefixed one), when two or more names share the top score at or above 80, the legacy resolver stops with `ERROR create_map BAD_ARG: "Pangkep" matches several kabupaten equally (A, B, C) | fix: use --kabupaten with the full name`, the tied names in alphabetical order. The package raises `ValueError` with the same text. Today `extractBests(limit=1)` hides the tie, so the check scores every choice and compares the top scores. Exact matches, prefix matches and untied fuzzy matches are unchanged. Test: "Pangkep" and "Sorong Selatan" stop with BAD_ARG under several `PYTHONHASHSEED` values; a non-tied fuzzy name still resolves as today.
  - Otherwise these legacy rules don't change; the fix for their other faults is the new fields.
- **`load_basemap()`:**
  - **`shp_main`:** the requested districts' rows, concatenated and then sorted by `src_order`, with the original index restored. It equals today's `idkab[idkab[kolom].isin(found)]` in rows, order, index, attributes and XY.
  - **Grey neighbours:** chosen with **today's filter**, on the index's full-detail bounding boxes (district box within 2 deg of the requested districts). Their geometry is then taken from the grey file, in `src_order`. Filtering on the simplified shapes could drop a district that only just reaches the margin.
  - **Simplify step:** the runtime `simplify(...)` goes, because the grey file is already simplified. `simplify_others=False` downloads the neighbours' full-detail files instead; no current caller passes it.
  - **PNG-only:** the grey file is downloaded only when grey areas are drawn (`include_others` and not `png_only`, `map_creation.py:305`).
  - **Title:** `nama_wilayah` is built exactly as today for the legacy path. For the new fields it follows the "Region selection" title rule.
- **Downloads** go to a temporary file, are checked against the index checksum, then renamed into place.
- **Caches:** the disk and memory caches are keyed by dataset version and region; `_idkab_cache` becomes one entry per district key plus the grey file.

C2.4 **Testing before the upload:** C2b's tests point the downloader at a local folder of C2a's outputs, so the cold-download, checksum and recovery tests run before the data release exists. The real release URL is checked once in the final step.

C2.5 **Checks:**
- the P0 checker shows exact rows, counts, metrics and row order on every fixture, HTH included. Only the grey pixels may differ;
- for every P0 region case on the legacy `cfg.wilayah` path: `shp_main` equals today's in rows, order, index, attributes and XY, and the matched names are the same;
- for the same names given through `--provinsi`/`--kabupaten`, wherever today's matching was right, `shp_main` is identical; the new-field-only cases select the intended districts;
- the set of grey districts is identical to today's for the same cases;
- renders at province view and at the smallest district view look right (no gaps, doubled lines or triangle islands), compared with today's `main`;
- a second run downloads nothing;
- an interrupted download recovers.

**Not chosen:**
- **Province files** (an earlier version of this plan): 30.4 MB for Raja Ampat, because a province that only touches the 2 deg margin comes down whole.
- **Filtering by the square map view only:** it cut Raja Ampat to 14.6 MB but left Papua Barat + Papua Barat Daya at 37.7 MB (six provinces either way).
- **Range reads** (COG/FlatGeobuf over HTTP): pre-cut files are simpler, and one 100-byte test proved feasibility, not the cost.
- **Simplified requested districts and a grid-to-kabupaten table:** these would need a second counting system, with exceptions for boundary points and off-grid inputs.

## Phase D: small assets into the package; then fonts

D1. **Package the small assets unchanged:** `template_*.png`, `template_doc.docx` and `DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx` go into `Main/assets/`, declared as package data. The C2 index is added there by C2b.
- **Change every consumer and recovery path:**
  - `_get_template_filename` (`static.py:37`), which only picks the name;
  - the template loader (`template.py:73`);
  - the normals loader (`processors.py:465`);
  - the Word loader (`word.py:249`);
  - `download_required_files`, `download_static_files` and `redownload`.
- **Access:** through `importlib.resources`. Any path handed to PIL or docx must stay valid while it's used.
- **Release copies stay**, for older versions.
- **Tests:**
  - build the wheel and sdist, inspect their contents, and install into a fresh env outside the checkout;
  - with an empty cache and no network, the templates, the docx and the normals load as files.

  A full offline map run still needs Arial until D2b lands (`template.py:45`, `static.py:104`), so that run moves to the final step.

D2. **Fonts: a separate, visible change.** Arial isn't redistributable. Liberation Sans Regular and Bold (SIL OFL) go into `Main/assets/fonts/` with the license file.
- `font_path()` keeps its signature. `_ensure_fonts()` and the font entries in `STATIC_FILES` go.
- **One font everywhere** (user, 2026-12-07): Liberation Sans only, so no Arimo and no third font file.
  - The `medium` style used for the kabupaten labels (`map_creation.py:93`, no fitting logic) maps to Liberation Sans Regular. That is the nearest weight; Bold is heavier.
  - Regular is about 5% wider than Arial Medium on those labels, which the province-map check below covers.
  - **Map text drawn with matplotlib's default font** also switches to Liberation Sans, by registering the packaged files and setting matplotlib's font family:
    - coordinate ticks (`map_creation.py:158`);
    - the verification scores (`processors.py:430`);
    - the Bias colour bar (`map_creation.py:593`).
  - **Word documents keep Times New Roman** (user, 2026-12-07; `word.py:33`). "Everywhere" means the maps. Word draws the font on the reader's machine, so nothing is shipped for it.
  - The notebook uses the same files once it runs on the package (Phase N).
- **Checks:**
  - each template type with long region and station names;
  - the fixed-size title lines and their vertical alignment;
  - kabupaten labels on a **province** map, to look for new overlaps;
  - ticks, scores and colour bar still fit.
- Taking Arial off the public release is a separate compatibility decision, for later. **Open:** when.

D3. **Agency line and station name drawn together, placed by the station name's length** (user, 2026-12-08). Today "BADAN METEOROLOGI KLIMATOLOGI DAN GEOFISIKA" is pixels in every template (`Main/assets/template_*.png`, still in Arial), and `template.draw_station_label` fits the station name into the fixed strip under it (`STATION_LABEL_LAYOUT`, a 42 px box), shrinking it to fit the width.
- **The problem:** a long name only gets that strip. *Stasiun Meteorologi Maritim Kelas II Domine Eduard Osok Sorong Papua Barat Daya* prints at size 18, against 35 for a short name, and widening to the full panel only reaches 19. A two-line mock-up inside today's strip reached size 26 but sat tight against the agency line and the border (`_localrun/station_mock.png`).
- **Templates:**
  - Erase the agency line from all seven packaged templates (`ch_bulanan`, `ch_das`, `sh`, `verifikasi`, `probabilistik`, `hth`, `spi`): white it out, nothing else in the image changes.
  - The release copies stay as they are, for older versions.
- **Code draws both lines** in Liberation Sans Bold, centred, as one block in the template's free area. That area runs from just below the logo's "BMKG" lettering to just above the panel border, measured per template.
  - **Agency line:** at today's size, unless the block needs the room.
  - **Station name, short:** if it fits on one line at its full size (today's `size` per template), it goes on one line. With a short name, the block looks as it does today: agency line, then the station name at full size.
  - **Station name, long:** otherwise it splits into two lines at the word break that gives the most even halves, at the largest size that fits both the width and the area's height. The agency line moves up as far as the area allows to make room.
  - **Shrinking:** if even two lines would fall below a readable floor, the name shrinks on two lines (no third line).
  - **Empty station name:** the agency line alone, at today's position.
- **Limits:** nothing may touch the logo, the border or the text above it.
  - The layout table replaces `STATION_LABEL_LAYOUT` with, per template: the free area's box, the centre x, and the full sizes of the two lines.
  - `cfg.nama_stasiun` stays the only setting.
- **Tolerance:** visual only, like the fonts. Header pixels differ from `0229bc7` by design; every data channel stays exact.
- **Checks:**
  - renders of all seven templates with four station names: the default *Stasiun Klimatologi Papua Barat*, a medium one, the long Sorong name above, and an empty one;
  - a unit test of the layout function: one line or two, and the block inside its area for each template.
- **Who:** a Codex build after wave 4 merges, before the final steps. Reviews: Codex review plus Antigravity review, and Claude checks the renders before the user sees them.
- **Extended (user, 2026-12-08): the BMKG logo is drawn by code too.** Long names on two lines pushed the text block into the baked logo, so:
  - the logo was erased from the seven templates;
  - the code draws `Main/assets/logo/logo_bmkg.png` ("Logo BMKG (2010).png", public domain, Wikimedia Commons), centred between the bottom of the title and the top of the text block, with a 36 px gap on each side;
  - its height may vary within ±20% of the old baked logo on that template.
  
  The size stays dynamic by the user's choice: maps without a "Versi" line (Analisis) get a logo up to about 17% larger than Prakiraan, and the probabilistic map with a long name gets the smallest (the −20% floor). Bias has no template and keeps its own logo.
- **Done:** `17212bc`, pushed. Long names print on two lines at full size (35 on the standard templates, against 18 before). `CLAUDE.md:95` still names the removed `STATION_LABEL_LAYOUT`.

## Parallel execution

Two jobs never write the same file at the same time; that rule decides what runs together.

Each job runs in its own git worktree off the working branch. Each wave is merged before the next wave starts, because a new worktree only sees merged work.

Who does what:
- Codex `build` runs the settled code jobs in the background.
- Sonnet agents run the small jobs the next step waits on.
- Claude reviews every diff, settles conflicts and merges.

### File ownership

| Job | Writes | Needs first |
|---|---|---|
| P0a fixtures + manifest | `tests/fixtures.md`, the manifest, fixture download note | – |
| P0b checker | `tools/diffcheck.py`, its test | – |
| C1a depth file | `tools/build_hgt.py`, the output file (not in git) | – |
| C2a district files, grey file, index | `tools/build_idkab.py`, its outputs (not in git; the index goes into `Main/assets/` in C2b) | – |
| N0 notebook inventory | nothing (report into this plan) | – |
| A0 rename drawer | `Main/map_creation.py` (rename + deprecated wrappers), `Main/processors.py` (import and calls only), `Main/__init__.py`, `tests/test_fallbacks.py`, `tests/test_deprecated.py`, `CLAUDE.md`, `AGENTS.md` | P0a, P0b (for the before/after check) |
| A1 run function | `Main/run.py`, `Main/__init__.py` (export), `tests/test_run.py` (run part) | P0, A0 merged |
| D1 package assets | `Main/assets/` (templates, docx, normals), `Main/static.py` (download/redownload), `Main/template.py`, `Main/processors.py`, `Main/word.py`, `pyproject.toml` (package data), `tests/test_assets.py` | P0 merged |
| A2 CLI + resolver + tests (A3) | `Main/cli.py`, `Main/run.py` (resolver), `pyproject.toml` (`[project.scripts]`), `tests/test_cli.py`, `tests/test_run.py` (resolver part) | A1, D1, C2b merged |
| C2b region loading + depth switch | `Main/static.py` (`load_basemap`, `load_idkab`, `resolve_region`, `list_regions`, `region_request`, `get_hgt_data`, downloads, caches), `Main/config.py` (`provinsi`, `kabupaten`, `wilayah` deprecation), `Main/assets/` index and `region_aliases.json`, `Main/processors.py` (the region reads only, including `get_verif`'s direct `get_basemap` call), `Main/logger.py` (the `wilayah` value), `Main/stress.py` (region, and skipping the template for Bias), `Main/narasi.py` (`_per_province` only), `Main/run.py` (A1's bridge only), `tools/diffcheck.py` (region spec fields), `tests/test_region.py` | A1, D1, C1a, C2a merged |
| A5 Bias depth | `Main/processors.py` (`bias_map` only), `tests/` Bias case | A0, D1, C2b merged (same file) |
| D2b fonts | `Main/static.py` (`font_path`), `Main/assets/fonts/`, `Main/config.py`, `Main/map_creation.py` and `Main/processors.py` (font family only) | C2b, A5 merged (same files) |
| A4 README | `README.md` | A2, C2b merged |
| N1 notebook rebuild | `Prakiraan.ipynb` | N0; A2, C2b merged |
| D3 header lines | `Main/assets/template_*.png` (agency line erased), `Main/template.py` (header layout and drawing), `tests/` header test | wave 4 merged (D2b's fonts) |

### Waves

0. **Before wave 1:** fetch `origin/main`, create the working branch, and commit this plan. The remaining open questions each wait for their own job.
1. **Wave 1, all in parallel:** P0a, P0b, C1a, C2a, N0, and A0 once P0a and P0b are in. A0 is the only one that touches package code, and none of the others writes its files.
   - A0: a sonnet agent does the rename (mechanical, about 25 edits), then runs the tests and the P0 checker.
   - N0: a sonnet agent reads the notebook and writes the inventory.
   - P0a: a sonnet agent gathers and lists the fixtures and writes the manifest.
   - P0b: Codex builds the checker.
   - C1a, C2a: Codex builds and runs the build scripts and reports sizes and checksums. Nothing is uploaded yet.
2. **Wave 2, in parallel:** A1 and D1. Their files don't overlap.
   - Both are Codex builds, each checked with the P0 checker before merging.
3. **Wave 3, C2b alone; then wave 3b, A2 and A5 in parallel.** C2b goes first because A2 calls its resolver and A5 writes the same `processors.py`.
   - C2b is a Codex build with the risky review. It tests against a local copy of C2a's outputs (C2.4) and owns every file in its ownership row while it runs, including A1's bridge line in `Main/run.py`.
   - C2b also fixes the stress test's Bias case (user, 2026-12-08; found in wave 2). `execute()` returns before `overlay_image` for Bias (`Main/__init__.py:164`), but `stress.py:345` overlays a template whenever `png_only` is off. `image_template()` then asks for `bias.png`, which no release has, and `redownload` raises, so the stress run fails. The fix: skip the overlay for Bias, as `execute()` does. Test: a stress run with a Bias config and `png_only` off finishes. The `'Bias': 'bias.png'` entry in `template.py` stays; nothing reaches it.
   - A2 is a Codex build. It owns `pyproject.toml`, `Main/cli.py` and `Main/run.py` in wave 3b, and calls C2b's `resolve_region`/`list_regions` directly; no stub.
   - A5 is a small edit by a sonnet agent, with the Bias renders checked by Claude. It is the only wave 3b job that writes `processors.py`.
   - After the merge: the CLI integration run over all fixtures (A3).
   - **Early Colab check** (user, 2026-12-08), before wave 4 starts. A fresh Colab VM, started through the `colab` CLI, installs `git+...@cli-slim-static`. It then runs one map per data channel (raster, probabilistic, verification, HTH scatter) for Papua Barat + Papua Barat Daya through `Main.create_map`. The VM gets the needed district files, the grey file and `hgt_v2.tif` uploaded, and `CREATE_MAP_IDW_DATA_BASE` points at them, because `data-v2` isn't published yet.
     - **What it catches:** clashes with Colab's preinstalled packages and Python version, and the `/content/static_data` cache path.
     - **Record:** the Colab Python and package versions, and the run result.
     - **Output check:** the maps are checked for rows and counts against the same run on this PC; pixels aren't compared, since font and library versions can differ.
     - **On failure:** a failure here goes back to the job that owns the file before wave 4 starts.
   - **Result (2026-12-08):** the data matched this PC, and three fixes landed before wave 4 (`8872054`):
     - `files.download` and `display()` run only inside a notebook kernel (`config.in_notebook_kernel`), so `create_map --csv`/`--word` work on Colab;
     - `rioxarray>=0.13.0,<0.21`, because 0.21 and later make pip change Colab's preinstalled xarray and pandas; rerun the install check on each new Colab image;
     - CSV rows follow the input file (Tolerances).
   - **Timing (manual notebook runs, fresh runtimes):** six maps took 166 s on the first batch on the branch, against 177 s on `main`; the second batch took 143 s against 145 s. On `main`, `savefig` at 200 dpi takes most of each map (about 60 s of the 80 s probabilistic map). Speed work is set aside for now.
4. **Wave 4, in parallel:** D2b, A4 and N1.
   - D2b is a Codex build.
   - A4: Codex drafts the README wording, and Claude checks it.
   - N1 is a Codex build of the notebook.
   - **Done 2026-12-08:** `d489bae`, `f7af4f9`, `d9e51e1` and `4d4a522`, pushed. N1 runs the `create_map` command in a subprocess, not `Main.create_map`, because in the kernel the package would download the raw files before they are moved. It still imports `cli._error_line` and `cli._NO_REGION`.
4b. **D3 header lines**, alone (user, 2026-12-08).
5. **Final, in sequence:**
   1. The P0 checker on every fixture against the merged branch.
   2. The installed-package test: fresh env, empty cache, no network beyond the local asset folder, with a full map run, fonts included.
   3. Upload the data release (user's go-ahead), then a cold run against the real URLs. The run happens twice:
      - on this PC;
      - on a fresh Colab VM through the `colab` CLI, which starts with no cache at all. It records the bytes downloaded for Raja Ampat and for Papua Barat + Papua Barat Daya, and confirms the checksums pass.
   4. Bump the version in both places (`pyproject.toml:7`, `Main/__init__.py:14`), commit, and tag `v1.2` on that commit (user's go-ahead).
   5. The notebook's fresh Colab run against `@v1.2`, in two parts:
      - **Scripted run on a Colab VM** (`colab` CLI): the notebook's code cells with the form values set and the input files uploaded to `/content`. Covers every map type in the fixtures and the Word and CSV outputs. The output files are downloaded and checked against the same run on this PC, by rows and counts. Repeatable at every later release.
      - **A short manual run** in the Colab UI: the upload widget and the forms, which the CLI can't drive.
   6. A smoke run of the previous release (`@v1.1`) against the old assets, on a fresh Colab VM through the `colab` CLI, to confirm older installs still work.
   - **Colab CLI facts:**
     - the `colab` CLI runs from the WSL workshop only (the `colab` skill);
     - the free tier allows two runtimes at a time, each stopping after about 90 minutes idle;
     - the BMKG files may be sent to the VM.

### Reviews in parallel

- Each job's review starts as soon as that job finishes, without waiting for the rest of its wave.
- **Risky jobs (A1, A2, C2b, D1, N1; N1 is what staff run):** Codex review and Claude's own review, each blind to the other.
- **The rest:** Codex review plus Antigravity review, with Claude verifying their findings.
- A finding that sends a job back doesn't hold up the other jobs in its wave, unless it changes a file they share.

### Fallbacks

- **A job runs over:** jobs later in the same wave and in later waves that don't need it carry on. Only the jobs listed under "Needs first" wait.
- **Codex at its quota limit:** builds move to sonnet agents one at a time, and the waves become sequential. The file ownership above still holds.

## Branch, merge to main, release

- **Branch:** a new branch off the fetched `origin/main` (0.1), e.g. `cli-slim-static`.
  - Its first commit is this plan doc.
  - Each job's worktree branches from it, and each wave merges back into it, never straight into `main`.
- **Why `main` comes last:** README users install `git+...Create-Map-IDW.git`, which is `main`, and Colab opens `Prakiraan.ipynb` from `main`. Whatever lands on `main` reaches every user on their next run.
- **Ready for `main` when all of these hold:**
  - the final steps pass;
  - every job's review is settled;
  - the data release is on GitHub;
  - `v1.2` is tagged on the tested branch head.
- **Order:** each step that publishes waits for the user's go-ahead.
  1. Upload the data release (final step 3).
  2. Tag `v1.2` on the tested branch head (final step 4). The notebook on the branch already installs `@v1.2`, so it works the moment it reaches `main`.
  3. Push the branch and tag, and open the PR to `main`. The release notes cover:
     - the `create_map` rename and its migration;
     - the required `--provinsi`/`--kabupaten`, and `cfg.wilayah` deprecated (exact matching; short names via the alias table);
     - the font, grey-area and depth changes;
     - Bias without depth.
  4. The user merges it, as a merge commit or fast-forward, so the tagged commit is in `main`'s history.

## Open questions

Settled 2026-12-07:
- Names: the command and the function are both `create_map`, with underscores and no hyphen alias. The old drawer becomes `draw_map`, with `draw_scatter_map` beside it.
- A region is required: `--provinsi` and/or `--kabupaten`, each matched exactly against its own column (after cleaning and an alias table), with fuzzy matching only in error suggestions. `cfg.wilayah` stays one release as a deprecated path with today's rules, except that a fuzzy-score tie stops the run (2026-12-08). The notebook picks regions from lists. Details in "Region selection".
- The env is `work`.
- The notebook moves onto the package (Phase N) and drops Google Drive and the sign-in step.
- Bias follows the depth switch (A5).
- Boundaries (C2):
  - `load_idkab(keys)` downloads only the requested districts at full detail, plus one grey file built with `coverage_simplify` at 0.001 deg (renders accepted 2026-12-08);
  - the national form of `load_idkab` is removed;
  - no overlap check on the source boundaries.
- Fonts: Liberation Sans everywhere on the maps, with labels in Regular.
- No Space work; the GUI stays the Colab notebook.

- The old drawer names stay as deprecated wrappers that warn (A0).

- Word documents keep Times New Roman (D2).

Still open:
1. When to take Arial off the public release (after N1).

## Review record (Codex, 2026-12-07, first review)

The verdict was "needs changes". All items below were checked against the code and folded in above:
- the membership test wasn't the production path (clip `intersects` + counting every `within` row);
- the grid table can't represent boundary points or off-grid inputs, so it was replaced by full-detail regional boundaries;
- `_set_cfg` needs resolved entries;
- the CLI example name wasn't recognised, and HTH has no dates;
- `execute()` doesn't save the PNG;
- the Space downloads nationally at startup (now moot: no Space work);
- "exact output" needed definitions;
- the image diffs were exploratory;
- the fixture location was wrong;
- range reads had no cost evidence;
- the depth box would have to follow the square view (moot with a national depth file);
- assets and caches need version keys;
- Phase D needs a full consumer inventory and installed-package tests.

One finding was partial: font fitting. Regular and Bold widths are identical; the risk is only in the Medium labels. Also kept: the pre-existing Bias/depth mismatch, and partial-failure exit codes for the CLI.

## Review record (Codex, 2026-12-07, second review)

The verdict was "needs changes". Each finding was checked against the code. Folded in:
- **Baseline:** pin the starting commit; the local `main` was stale and `main` already simplifies grey areas at 0.001 (0.1).
- **Name matching:** today's rules written out exactly (C2.3); the duplicate rows and the province/district name clashes were confirmed in the data.
- **Row identity and order** kept through the split files (C2.1, C2.3).
- **Depth file:** a new name everywhere, not just a new URL; the switch moved into C2b (C1).
- **A0's API change** is stated openly; the old drawer names stay as warning wrappers (user).
- **The Space** is not versioned on `main`, so it was dropped (user).
- **Notebook pin:** the tag is created before the merge (release section).
- **Free-named files and Normal without a file** go through a shared resolver (A2).
- **Schedule:** missing waits added (A0, D1's offline run, N1, C2b's local assets); A3 got an owner; the index has one owner.
- **Grey neighbours** are filtered on full-detail boxes (C2.3); the "within 1 px" claim was replaced by render checks (C2.1, C2.5).
- **CLI:** combinations that can't work are rejected, expected files are checked, and stdout carries only paths (A1, A2).
- **Checker:** intermediates captured before the template step, Normal and both verification modes added, pixel acceptance per phase (0.3).
- **Map fonts** cover matplotlib's default text; Word keeps Times New Roman (user) (D2).
- **README:** a full factual pass (A4).
- **Grey file** skipped for PNG-only maps (C2.3).
- **Codex's extras:** the manifest (0.4), build-only shapely requirement (C2.1), and the older-release smoke test (final step 6).

## Review record (Codex + Antigravity, 2026-12-07, region selection)

Both reviewed the "Region selection" change against the code. Taken, each checked against the code first:
- **`get_verif`'s direct lookup** (`processors.py:381`) was missing from the plumbing (Codex, Antigravity).
- **Log header:** appending columns would leave them unnamed under the old header, so the region goes into the existing `wilayah` column (Codex, Antigravity).
- **Notebook lists:** a district list filtered by province couldn't express a cross-province union; the lists are now independent (Codex).
- **Wave order:** A1 couldn't set the new fields before C2b, so there is a temporary bridge, C2b runs alone, and A2 and A5 run after it (Codex, Antigravity).
- **Resets between legacy and new runs:** added (Codex, Antigravity).
- **Mixed-request narration:** decided by the "Provinsi" title prefix, now excludes titles that contain "Kabupaten" (Antigravity).
- **Province-named slivers:** stop under `--kabupaten` (Antigravity).
- **Smaller gaps:** the `FutureWarning` instead of `DeprecationWarning`, the contract and error types, the cleaning details, the exit code for NOT_FOUND, `list_regions` format, `stress.py` ranges, and diffcheck ownership (Antigravity).

Not taken: that the legacy path still has today's faults. That is by design for one release, and the warning says so.
