# CLAUDE.md — Create-Map-IDW

This file describes the codebase structure, conventions, and development workflows for AI assistants working on this project.

## Project Overview

**Create-Map-IDW** is a Python package for automated weather map generation, developed for BMKG (Badan Meteorologi, Klimatologi, dan Geofisika) — specifically the Papua Barat and Papua Barat Daya regional offices. It is designed to run in **Google Colab** and produces publication-ready weather maps using PCHIP spatial interpolation (the package name still says IDW, its original method).

- **Package name:** `create-map-idw`
- **Version:** 1.2.0
- **Python requirement:** >=3.9
- **Primary language:** Python
- **Deployment target:** Google Colab notebooks

---

## Repository Structure

```
Create-Map-IDW/
├── Main/                          # Core package
│   ├── __init__.py                # Public API, execute() entry point
│   ├── run.py                     # create_map(...) one call; resolve_inputs/run_entry for the CLI
│   ├── cli.py                     # `create_map` command line
│   ├── filenames.py               # Recognise BMKG input file names, offer maps
│   ├── stress.py                  # Random-config stress test
│   ├── config.py                  # Global cfg class + static file URLs
│   ├── logger.py                  # GitHub API execution logging
│   ├── map_creation.py            # Core map rendering (PCHIP raster, scatter)
│   ├── narasi.py                  # Template narration and Word table data
│   ├── processors.py              # Per-map-type data processors
│   ├── static.py                  # Static file downloads and basemap caching
│   ├── status.py                  # Status callback system (for Colab output)
│   ├── template.py                # Image template overlay composition
│   ├── upload.py                  # Google Colab file upload handler
│   ├── utils.py                   # Data loaders, metrics, helpers
│   ├── word.py                    # Word document generation (.docx)
│   └── unused.py                  # Archive of retired code (Gemini narration, old helpers)
├── Prakiraan.ipynb                # Colab notebook for staff: one cell of settings + create_map(...)
├── tools/                         # diffcheck (old vs new output), fixture and asset builders
├── execution_log.csv              # Auto-committed execution history log
├── pyproject.toml                 # Build config and dependencies
├── README.md                      # User-facing installation/usage guide
└── .gitignore                     # Ignores __pycache__/
```

---

## Module Responsibilities

| Module | Lines | Purpose |
|---|---|---|
| `__init__.py` | ~150 | Package exports; `execute()` orchestration |
| `config.py` | ~70 | Global `cfg` class, static file URLs, Gemini key |
| `processors.py` | ~416 | Map-type-specific data prep (`get_pch`, `get_psh`, etc.) |
| `map_creation.py` | ~549 | Core map rendering: PCHIP raster + scatter plot variants |
| `narasi.py` | ~330 | Template narration, percentages, Word table data |
| `utils.py` | ~371 | Data loaders, categorization, metrics |
| `template.py` | ~350 | PNG template overlay composition with PIL |
| `word.py` | ~245 | Jinja2 Word doc rendering via `docxtpl` |
| `static.py` | ~258 | Download static files from GitHub releases, basemap cache |
| `logger.py` | ~111 | Log execution metadata to `execution_log.csv` via GitHub API |
| `status.py` | ~12 | `update()` callback for Colab display |
| `upload.py` | ~30 | Colab file upload widget handler |

---

## Configuration System

All settings live on the `cfg` class in `config.py`. **Set all fields before calling `execute()`.**

```python
from Main import cfg, execute, upload_files

# Map type
cfg.jenis_peta = 'Prakiraan'          # Prakiraan | Analisis | Verifikasi |
                                       # Probabilistik | Normal | Bias | HTH
cfg.tipe_peta  = ['Curah Hujan']      # 'Curah Hujan' | 'Sifat Hujan' (list)
cfg.skala_peta = 'Bulanan'            # 'Bulanan' | 'Dasarian'
cfg.wilayah    = 'Papua Barat, Papua Barat Daya'  # Province/district names

# Time settings
cfg.year        = 2026
cfg.month       = 2           # 1–12
cfg.dasarian    = 3           # 1–3

# Verification period settings
cfg.year_ver     = 2026
cfg.month_ver    = 2
cfg.dasarian_ver = 2

# Feature flags
cfg.hgt         = True        # Ocean depth layer (True/False)
cfg.png_only    = False       # Skip template overlay (True/False)
cfg.export_csv  = False       # Export interpolated data to CSV
cfg.create_word = False       # Generate Word document output
cfg.verif_mode  = 'kuantitatif'  # 'kuantitatif' | 'kualitatif'
cfg.nama_stasiun = 'Stasiun Klimatologi Papua Barat'  # Line under the BMKG logo, drawn in
                                       # uppercase into a blank space of each template
                                       # (template.HEADER_LAYOUT)

# File paths (set by upload_files() or manually)
cfg.file_prakiraan = None     # Path to uploaded forecast file
cfg.file_analisis  = None     # Path to uploaded analysis file
cfg.file_hth       = None     # Path to uploaded HTH file
```

`cfg` uses class-level attributes (no instantiation needed). Fields `peta`, `tipe`, `skala`, and `month` are set internally by `execute()` — do not set these directly.

---

## Entry points

- **Notebook:** `create_map(jenis_peta, tipe_peta, skala_peta, provinsi=..., year=..., ...)` in `run.py` takes the cfg fields as plain arguments (period and version always typed), asks for uploads, runs `run_entry`, shows the map and downloads the files. The notebook holds only those settings; keep any new behaviour inside the package.
- **CLI:** `create_map FILE... --provinsi ...` (`cli.main`) reads the period from the file names via `resolve_inputs`, then calls `run_entry` per map.
- **Legacy:** set `cfg.*` and call `execute()` (below). `run_entry` sets every cfg field it uses and restores `output_is_final`, `output_dir` and `ask_upload`, so the paths can be mixed in one kernel.

## Execution Flow

```
execute(peta, tipe, skala, month)
    │
    ├── download_static_files()        # Ensure basemap/template files exist
    ├── clear_data_cache()             # Reset in-memory data (except HTH)
    │
    ├── Processor dispatch:
    │   ├── get_pch()    → PCH, PCHdas
    │   ├── get_psh()    → PSH, PSHdas
    │   ├── get_ach()    → ACH, ACHdas
    │   ├── get_ash()    → ASH, ASHdas
    │   ├── get_spi()    → SPI
    │   ├── get_pch_prob() → PCH_Prob, PCH_Prob_das (6 sub-maps)
    │   ├── get_verif()  → VERquan | VERqual
    │   ├── get_normal() → NORMAL
    │   ├── bias_map()   → BIAS
    │   └── get_hth()    → HTH
    │
    ├── [Optional] _export_csv(plot_data)
    │
    ├── overlay_image(plot_data)       # Composite PNG template
    │
    ├── log_execution(cfg, filename, duration)
    │
    └── [Optional] arrange_word(map_data)
```

Each processor function calls `draw_map()` or `draw_scatter_map()` and returns a `plot_data` dict containing: `fig`, `ax`, `image`, `file_name`, `peta`, `tipe`, `skala`, `jenis`, `year`, `month`, `dasarian`, `month_ver`, `year_ver`, `dasarian_ver`, `nama_wilayah`, `province_data`, `kabupaten_data`, `value`.

---

## Map Types Reference

| `jenis_peta` | `tipe_peta` | `skala_peta` | Internal `jenis` |
|---|---|---|---|
| Prakiraan | Curah Hujan | Bulanan | PCH |
| Prakiraan | Curah Hujan | Dasarian | PCHdas |
| Prakiraan | Sifat Hujan | Bulanan | PSH |
| Prakiraan | Sifat Hujan | Dasarian | PSHdas |
| Analisis | Curah Hujan | Bulanan | ACH |
| Analisis | Curah Hujan | Dasarian | ACHdas |
| Analisis | Sifat Hujan | Bulanan | ASH |
| Analisis | Sifat Hujan | Dasarian | ASHdas |
| Prakiraan / Analisis | SPI | — (always 1-monthly) | SPI |
| Probabilistik | Curah Hujan | Bulanan/Dasarian | PCH_Prob / PCH_Prob_das |
| Verifikasi | — | — | VERquan / VERqual |
| Normal | — | — | NORMAL |
| Bias | — | — | BIAS |
| HTH | — | — | HTH |

---

## Input Data Conventions

### Expected Column Names

All input DataFrames must use these normalized column names after loading:

| Column | Variants accepted | Notes |
|---|---|---|
| `LON` | BUJUR, LON, LONGITUDE | Longitude, rounded to 2 decimal places |
| `LAT` | LINTANG, LAT, LATITUDE | Latitude, rounded to 2 decimal places |
| `CH` | — | Curah Hujan (rainfall mm) in analisis |
| `VAL` | — | Forecast value (prakiraan bulanan) |
| `SH` | — | Sifat Hujan percentage (dasarian) |
| `SH%` | — | Sifat Hujan percentage (bulanan ASH) |
| `b50`, `b100`, `b150`, `a50`, `a100`, `a150` | — | Probabilistic columns |
| `INDEKS_HTH` | INDEKS HTH, INDEKS_HTH, INDEX_HTH | HTH index |
| `SPI` | SPI, VALSPI, VAL_SPI, NILAI_SPI | Standardized Precipitation Index (continuous) |

**CSV files:** `utils.csv_format()` finds the separator (`,` `;` tab `|`) and the decimal mark, so CSVs saved by Indonesian Excel (`;` with decimal commas) load.

### Data Categorization

**Curah Hujan (4-level):**
- 1: 0–100 mm
- 2: 101–300 mm
- 3: 301–500 mm
- 4: >500 mm

**Index (9-level, quantitative verification):**
- 1: 0–20 | 2: 21–50 | 3: 51–100 | 4: 101–150 | 5: 151–200 | 6: 201–300 | 7: 301–400 | 8: 401–500 | 9: >500

**Missing value fallback:** Always returns category `1` (lowest). Do not change this without updating `categorize_ch_vec()` and `categorize_index_vec()` in `utils.py`.

---

## Static Files and Caching

Static files are downloaded from GitHub releases. The cache directory is resolved by `_resolve_cache_dir()` in `config.py`:

1. **Google Colab:** `/content/static_data`
2. **Environment variable:** `CREATE_MAP_IDW_CACHE_DIR` (if set)
3. **Default (local):** `~/.create_map_idw/static_data`

| File | Purpose |
|---|---|
| `idkab.feather` | Indonesian district shapefile (GeoDataFrame) |
| `hgt1.tif` | Ocean depth/elevation raster |
| `DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx` | 1991–2020 climate normals |
| `template_ch_bulanan.png` | Map template (monthly CH) |
| `template_ch_das.png` | Map template (dasarian CH) |
| `template_sh.png` | Map template (SH) |
| `template_verifikasi.png` | Map template (verification) |
| `template_probabilistik.png` | Map template (probabilistic) |
| `template_hth.png` | Map template (HTH) |
| `arial.zip` | Arial font family |
| `template_doc.docx` | Word document base template |

**Cache behavior:**
- Basemap and HGT data are held in module-level global variables after first load
- Call `clear_basemap_cache()` or `clear_spatial_cache()` to force reload
- Data (prakiraan/analisis) is cached per session and cleared at the start of each `execute()` call (except for HTH maps)

---

## Interpolation (PCHIP)

Every raster map is PCHIP (monotone piecewise cubic Hermite, scipy `PchipInterpolator`), in `map_creation._interpolate_grid()`. There is no other method and no setting, by the user's choice (2026-12-02). Why PCHIP: the maps must be smooth, and holdout tests on 20 real files (PCH ensMean, SPI, 6 probabilistic, 12 normal months; rebuild every other 0.05 deg point) gave it the best category hits of the plain methods (~94.5%; bilinear 93.8%, IDW k=12 p=2 89.8% and bumpy), with no overshoot (bicubic gave negative rain and probabilities > 100). Slope variants from the literature (Steffen, Hyman, Huynh, ENO-Hermite, power mean) gained at most 0.12 points, so plain scipy PCHIP was kept. IDW (ArcGIS Pro defaults) was tried and dropped for its bumps.

- The points go on the grid of their unique LON/LAT values (`_points_to_grid`); cells with no point (sea, missing rows) take the nearest cell's value, so the coast leans on land values. The input is assumed gridded (BMKG 0.05 deg files).
- Two separable passes, longitude then latitude, onto the fine grid. Each pixel stays within the four grid values around it (rain >= 0, probabilities 0-100) and a pixel on a grid point returns that point's value. Pixels past the outermost points take the edge value.
- Fields with <= 10 distinct values (category codes, e.g. Verifikasi) take the nearest grid point's value: blending codes would make categories no point has.
- `tests/test_interp.py` covers it (scipy `RegularGridInterpolator(method="pchip")` match, cell bounds, exact on points, nearest for codes, gaps, NaN, one row).

The caches (grid, clip union and mask) are listed with their keys in `static.py` above `_basemap_cache`.

---

## Verification Metrics

Implemented in `utils.py:calculate_metrics()`:

- **Accuracy (PC):** `correct / total` — proportion of exact category matches
- **HSS:** Heidke Skill Score via Cohen's Kappa (`cohen_kappa()`)
- **PSS:** Peirce Skill Score — `(hits - pixoi) / (1 - oi2)`

Displayed on the verification map as overlaid text. `kuantitatif` mode uses 9 categories; `kualitatif` uses 4.

---

## Key Design Patterns

### Global cfg Pattern
The `cfg` class uses class attributes as a simple global state container. There is no instantiation — all reads and writes use `cfg.field_name` directly. This is intentional for simplicity in Colab notebooks.

### Status Callback
`status_update(msg)` (from `status.py`) is a thin wrapper that forwards messages to a global callable. In Colab, this prints progress. When adding new processing steps, call `status_update()` at meaningful checkpoints.

### In-Memory Image Handling
Images are loaded into memory via `load_image_to_memory()` in `utils.py` to avoid PIL file-handle leaks. Always use this function when opening images that must outlive their source file handle.

### Processor Return Dictionary
All processor functions return a `plot_data` dict. The `overlay_image()` function in `template.py` expects specific keys. When adding a new map type, ensure the return dict matches the structure:

```python
plot_data = {
    'fig': matplotlib_figure,
    'ax': matplotlib_axes,
    'image': PIL_Image,         # In-memory PNG of the raw map
    'file_name': 'output.png',
    'peta': cfg.peta,
    'tipe': cfg.tipe,
    'skala': cfg.skala,
    'jenis': 'PCH',             # Internal map type identifier
    'year': ..., 'month': ..., 'dasarian': ...,
    'year_ver': ..., 'month_ver': ..., 'dasarian_ver': ...,
    'nama_wilayah': ...,
    'province_data': ...,       # Dict of province-level statistics
    'kabupaten_data': ...,      # Dict of district-level statistics
    'value': 'CH',              # Source column name
}
```

### Fuzzy Region Matching
`thefuzz` is used in `static.py` and related code for flexible region name matching. Indonesian province/district names may have spelling variants; fuzzy matching prevents failures on minor differences.

---

## Execution Logging

Every `execute()` call appends a record to `execution_log.csv` via the GitHub API (`logger.py`). The log captures:

- Timestamp, map type, scale, region
- Year/month/dasarian settings (title and version)
- Feature flags (`hgt`, `export_csv`, `png_only`, `create_word`, `verif_mode`)
- Output filename and execution duration (seconds)

Logging never stops a run: any failure (offline, timeout, rate limit, a log above 1 MB whose content GitHub leaves out) prints one `WARN create_map LOG_SKIPPED` line.

The GitHub token is XOR-obfuscated in `logger.py` with key `0x5A` and decoded at runtime using base64. **Do not replace or expose the raw token.**

Similarly, the Gemini API key in `config.py` is decoded at import time from an obfuscated blob — it is assigned to `cfg.gemini_api_key`, used only by the archived code in `unused.py`, and should not be hardcoded elsewhere.

---

## Narasi (Caption) System

`narasi.py` builds the Indonesian-language narration from templates, so every name and number comes from the point counts. Key functions:

- `get_analysis(plot_data)` — the narration paragraph (province shares, kabupaten per category, verification metrics)
- `get_full_narration(plot_data)` — the text used in the Word report
- `build_table_data(plot_data)` — structured data for Word tables

The former Gemini narration is archived in `unused.py`: its check could miss a dropped kabupaten ("Sorong" passed when "Sorong Selatan" was present). `Main.get_visual_interpretation` still loads from there.

---

## Word Document Generation

`word.py:arrange_word(map_data)` uses `docxtpl` (Jinja2 templates for Word) with `python-docx` to produce `.docx` output. The base template is `template_doc.docx` from static files. Enable with `cfg.create_word = True`.

---

## Dependencies

```toml
[project.dependencies]
pandas >= 1.5.0        # DataFrame operations
numpy >= 1.21.0        # Numerical arrays
geopandas >= 0.12.0    # Geospatial shapefiles
matplotlib >= 3.5.0    # Map visualization
scipy >= 1.9.0         # PCHIP interpolation, nearest fill
rioxarray >= 0.13.0    # GeoTIFF raster handling
thefuzz >= 0.22.0      # Fuzzy string matching
Pillow >= 9.0.0        # Image composition
openpyxl >= 3.0.0      # Excel file I/O
pyarrow >= 10.0.0      # Feather file I/O
docxtpl >= 0.16.0      # Word template rendering
python-docx >= 0.8.11  # Word document model
requests               # Execution log (GitHub API)

[project.optional-dependencies]
dev = ["pytest >= 7.0.0", "ipython", "build", "setuptools"]
```

---

## Testing

`tests/test_narasi_word.py` covers `count_points`, the narration/table grouping, and Word table merging: `python -m pytest tests`. `test_reliability.py` covers failed logging and CSV formats; `test_interp.py` covers the PCHIP interpolation (scipy match, bounds, nearest for codes); `test_perf_helpers.py` and `test_fallbacks.py` cover the rendering speed-ups: the cached clips, the HGT crop, and each old-library fallback matching the fast path. Map rendering is still validated through the `execution_log.csv` history and manual notebook runs.

Category bins, labels and range text live in one place, `utils.CATEGORY_SCHEMES`; `count_points`, `narasi.py` and the Word table all read it.

Rain colours and levels live in one place too, `CH_*` / `SH_*` at the top of `processors.py`; `CH_COLORS` are the exact legend colours of the templates.

**GitHub Actions** (`.github/workflows/tests.yml`) runs on every pull request and on pushes to `main`, except log-only commits: a clean install that imports every module, then the tests on Linux. Tests that need the local data files skip there, so run the full suite locally before a pull request.

When adding tests, place them in a `tests/` directory. Use `pytest` as the test runner. Test data should mock `cfg` settings and stub out GitHub API calls.

---

## Installation

```bash
# Install from GitHub (typical Colab usage)
pip install git+https://github.com/nashathur/Create-Map-IDW.git

# Local development
pip install -e .
```

---

## Git Conventions

- Branch names: short, self-describing, no prefix (e.g. `fix-spi-boundaries`, `hth-table-merge`)
- Execution log commits follow the format: `log: <MapType> - <Tipe> - <Skala> (YYYY-MM-DD HH:MM)`
- Feature/fix branches merged to `main` via pull requests
- The `master` branch is the primary local development branch

---

## Common Gotchas

1. **`cfg.png_only = True`** disables `cfg.hgt` automatically, skips template overlay, and skips Word generation.

2. **Probabilistik maps** are drawn at 100 dpi for the template (each shrinks to 854x777 px) and 200 dpi for PNG-only. They return a nested dict with 6 sub-maps (`result_b50` through `result_a150`). The `overlay_image()` and `_export_csv()` functions handle this case differently from other map types.

3. **Region name in `cfg.wilayah`** can be a comma-separated list of provinces and/or districts. Fuzzy matching handles minor name variants. Use exact or near-exact Indonesian geographic names.

4. **`cfg.tipe_peta`** is a list (not a string). The calling notebook loops over this list and calls `execute()` once per type.

5. **Static files** are cached to `/content/static_data`. On a fresh Colab runtime, `download_static_files()` re-downloads everything. If a file is corrupted, `redownload()` in `static.py` handles it.

6. **Data column flexibility:** Prakiraan data may use either `CH` or `VAL` for forecast values. Always check for both columns in order (`CH` first, then `VAL`).
