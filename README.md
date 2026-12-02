# Create-Map-IDW

**Publication-ready climate maps for BMKG in one Colab cell.** Upload a forecast or analysis file, choose the map type, and get the finished map on the official BMKG template, plus an optional Word report with an AI-written narrative and per-district tables.

Built for the [BMKG](https://www.bmkg.go.id/) climatology station of Papua Barat and Papua Barat Daya. Maps made from uploaded files work for any Indonesian province or district; the bundled 1991–2020 normals cover Papua Barat and Papua Barat Daya only.

![Rainfall forecast map, January 2026](docs/images/prakiraan_ch.jpg)

## What it makes

Every image below was produced by this package from real BMKG input files, with no manual editing.

| | |
|---|---|
| ![Analisis Curah Hujan](docs/images/analisis_ch.jpg) **Analisis Curah Hujan**: observed monthly rainfall, 9 classes from *Rendah* to *Sangat Tinggi* | ![Analisis Sifat Hujan](docs/images/analisis_sh.jpg) **Analisis Sifat Hujan**: rainfall as % of normal, *Bawah Normal* / *Normal* / *Atas Normal* |
| ![Verifikasi](docs/images/verifikasi.jpg) **Verifikasi**: forecast vs. observation, with accuracy (PC), HSS and PSS printed on the map | ![SPI](docs/images/spi.jpg) **SPI**: 1-month Standardized Precipitation Index in BMKG's official 7-class palette |
| ![Normal](docs/images/normal.jpg) **Normal**: 1991–2020 climate normal for the chosen month, no upload needed | ![HTH](docs/images/hth.jpg) **HTH**: consecutive dry days (*Hari Tanpa Hujan*) per rain station |

![Probabilistik](docs/images/probabilistik.jpg)
**Probabilistik**: six probability panels (< 50, < 100, < 150, > 50, > 100, > 150 mm) on one sheet.

## Features

- **Map types**: Prakiraan (forecast), Analisis (observed), Verifikasi, Probabilistik, Normal, Bias, HTH and SPI. Prakiraan, Analisis, Verifikasi and Probabilistik come monthly (*Bulanan*) or 10-day (*Dasarian*); Normal and SPI are monthly only.
- **Any region**: name one or more provinces (`"Papua Barat, Papua Barat Daya"`) or one or more districts (`"Kota Sorong, Sorong"`), not a mix of both; misspellings are fuzzy-matched. The map zooms to the region, labels every district and greys out neighbours.
- **Official look**: BMKG template, legend, logo, version date, north arrow, scale bar, data sources and your station's name under the logo (`cfg.nama_stasiun`). Bias maps are the exception: a plain map with a colour bar, no template or Word report.
- **Ocean depth background**: optional bathymetry/elevation shading (`cfg.hgt`; always on for Bias).
- **Verification scores**: Proportion Correct, Heidke Skill Score and Peirce Skill Score, on 9 quantitative or 4 qualitative classes.
- **Word reports**: a `.docx` with the map, an Indonesian narrative written by Google Gemini (checked to name every district and category, with a template fallback), and a per-province table of the dominant classes in each district; HTH reports list every station instead. Probabilistik reports carry the maps only.
- **CSV export**: the grid points inside the region with their values, province and district.
- **Fast**: a typical map renders in a few seconds after the first run (cached basemap, grid and clip masks).

## Quick start (Google Colab)

1. Open a new notebook at [colab.research.google.com](https://colab.research.google.com).
2. Paste the cell below, edit the settings, and run it.
3. When prompted, upload the input file(s) (see [Input files](#input-files)).
4. The finished map is shown in the cell output. Right-click it to save, or set `cfg.create_word = True` to get a `.docx` report in the Colab file browser (`/content`).

```python
from IPython.display import clear_output
try:
    from Main import cfg, execute
except ImportError:
    !pip install git+https://github.com/nashathur/Create-Map-IDW.git -q
    from Main import cfg, execute

# What to map
cfg.jenis_peta = 'Prakiraan'        # Prakiraan | Analisis | Verifikasi | Probabilistik | Normal | Bias | HTH
cfg.tipe_peta  = ['Curah Hujan']    # 'Curah Hujan' | 'Sifat Hujan' | 'SPI' (list: one map per item)
cfg.skala_peta = 'Bulanan'          # 'Bulanan' (monthly) | 'Dasarian' (10-day)
cfg.wilayah    = 'Papua Barat, Papua Barat Daya'   # provinces, or districts, comma-separated
cfg.nama_stasiun = 'Stasiun Klimatologi Papua Barat'

# Period shown in the title
cfg.year     = 2026
cfg.month    = 1                    # 1-12
cfg.dasarian = 1                    # 1-3 (Dasarian maps only)

# Version / issue date (Prakiraan, Probabilistik, Verifikasi, HTH update date)
cfg.year_ver     = 2025
cfg.month_ver    = 12
cfg.dasarian_ver = 1

# Options
cfg.hgt         = True              # ocean depth background
cfg.png_only    = False             # raw map only: no template, no Word
cfg.create_word = True              # Word report with AI narrative and tables
cfg.export_csv  = False             # CSV of the region's grid points and values
cfg.verif_mode  = 'kuantitatif'     # Verifikasi: 'kuantitatif' (9 classes) | 'kualitatif' (4 classes)

for tipe in cfg.tipe_peta:
    clear_output()
    map_data = execute(cfg.jenis_peta, tipe, cfg.skala_peta, cfg.month)
```

`execute()` returns a dict; `map_data['image']` is the finished map as a PIL image, so `map_data['image'].save('peta.png')` writes it to disk. (With `png_only` on a Probabilistik map, the six panels are in `map_data['result_b50']['image']` through `map_data['result_a150']['image']`.)

## Input files

Upload CSV or Excel (`.csv`, `.xls`, `.xlsx`). Coordinates may be named `LON`/`BUJUR`/`LONGITUDE` and `LAT`/`LINTANG`/`LATITUDE`. Gridded products (such as BMKG's 0.05° `NOGRID, LON, LAT, ...` files) are interpolated onto a fine grid and clipped to the region; HTH maps plot each station as a point.

| Map | Upload | Value column |
|---|---|---|
| Prakiraan Curah Hujan | forecast | `VAL` (monthly) or `CH` (dasarian) |
| Prakiraan Sifat Hujan | forecast | `VAL` (monthly) or `SH` (dasarian), in % of normal |
| Analisis Curah Hujan | analysis | `CH` |
| Analisis Sifat Hujan | analysis | `SH%` |
| SPI (Prakiraan or Analisis) | forecast or analysis | `SPI` / `VALSPI` / `VAL_SPI` / `NILAI_SPI` |
| Probabilistik | forecast | `b50, b100, b150, a50, a100, a150` (%) |
| Verifikasi, Bias | forecast **and** analysis, on the same grid points | forecast `CH` or `VAL`; analysis `CH` (rainfall only) |
| Normal | none (bundled 1991–2020 normals, Papua Barat and Papua Barat Daya) | |
| HTH | station list | `INDEKS_HTH`, codes 0–6 (`;` or `,` separated) |

For Prakiraan, Analisis, Verifikasi and Bias, `cfg.kolom` picks the value column when a file holds several (and `cfg.kolom_pembanding` the analysis column of Verifikasi/Bias). Probabilistik, Normal and HTH always read the columns listed above.

## Configuration reference

| Option | Default | Description |
|---|---|---|
| `cfg.jenis_peta` | | Map category (see table above) |
| `cfg.tipe_peta` | | List of `'Curah Hujan'`, `'Sifat Hujan'`, `'SPI'` |
| `cfg.skala_peta` | | `'Bulanan'` or `'Dasarian'` (SPI is always 1-monthly) |
| `cfg.wilayah` | | Provinces, or districts, comma-separated |
| `cfg.nama_stasiun` | `'Stasiun Klimatologi Papua Barat'` | Line under the BMKG logo (printed in uppercase) |
| `cfg.year`, `cfg.month`, `cfg.dasarian` | | Period in the title |
| `cfg.year_ver`, `cfg.month_ver`, `cfg.dasarian_ver` | | Version / update date |
| `cfg.hgt` | `False` | Ocean depth background |
| `cfg.png_only` | `False` | Raw map only; also turns off `hgt` (except on Bias), the template and Word |
| `cfg.create_word` | `False` | Word report |
| `cfg.export_csv` | `False` | CSV of the region's grid points and values |
| `cfg.verif_mode` | `'kuantitatif'` | `'kuantitatif'` (9 classes) or `'kualitatif'` (4 classes) |
| `cfg.kolom`, `cfg.kolom_pembanding` | `None` (auto) | Value column of the main / comparison file |
| `cfg.ask_upload` | `True` | `False` uses `cfg.file_prakiraan`, `cfg.file_analisis`, `cfg.file_hth` as set, without a prompt |
| `cfg.output_dir` | `None` | Existing folder for Word and CSV output (`/content` in Colab, else the working folder) |

## Running on your own computer

```bash
pip install git+https://github.com/nashathur/Create-Map-IDW.git
```

Without Colab, `execute()` opens a file picker. To script it instead, point `cfg` at the files:

```python
from Main import cfg, execute

cfg.ask_upload = False
cfg.file_prakiraan = 'pch_ensMean.2026.01_ver_2025.12.01.csv'
cfg.output_dir = '.'               # must already exist
cfg.jenis_peta, cfg.tipe_peta, cfg.skala_peta = 'Prakiraan', ['Curah Hujan'], 'Bulanan'
cfg.wilayah = 'Papua Barat, Papua Barat Daya'
cfg.year, cfg.month, cfg.dasarian = 2026, 1, 1
cfg.year_ver, cfg.month_ver, cfg.dasarian_ver = 2025, 12, 1
cfg.hgt = True

map_data = execute('Prakiraan', 'Curah Hujan', 'Bulanan', 1)
map_data['image'].save('prakiraan_ch.png')
```

Basemaps, templates and fonts (about 330 MB with the ocean depth raster) download once to `~/.create_map_idw/static_data`; set `CREATE_MAP_IDW_CACHE_DIR` to put them elsewhere. Set `GEMINI_API_KEY` to use your own Gemini key for the narrative.

## What's new

- **SPI maps**: 1-month Standardized Precipitation Index, from a forecast or analysis file, with BMKG's 7-class palette and report narrative.
- **Station name on the template**: `cfg.nama_stasiun` prints your office under the BMKG logo, sized to fit.
- **Faster rendering**: each map is drawn once instead of four times, the grid and clip masks are cached, and only the visible part of the ocean depth raster is drawn, so repeat maps take seconds. Tests check the interpolation matches the previous method bit for bit.
- **Better Word reports**: narrative and tables share one set of class definitions; HTH station tables merge repeated province and district cells; the AI text is checked to name every district and category before it is used.
- **Run outside Colab**: `cfg.ask_upload`, `cfg.output_dir`, `cfg.kolom` and `cfg.kolom_pembanding`.
- **Fixes**: HTH files separated by `;`, SPI region boundaries, and the HTH title no longer repeats "Provinsi".

## Development

```bash
pip install -e .[dev]
python -m pytest tests
```

The tests cover interpolation (bit-identical to SciPy's `RegularGridInterpolator`), the caches, old-library fallbacks, file names, the station label, and the narrative and Word tables with Gemini stubbed out. By default each successful run appends a line to this repository's `execution_log.csv` on GitHub (`cfg.skip_logging = True` turns it off).

Dependencies: pandas, numpy, geopandas, matplotlib, scipy, rioxarray, thefuzz, numba, Pillow, openpyxl, xlrd, pyarrow, docxtpl, docxcompose, python-docx, google-genai.
