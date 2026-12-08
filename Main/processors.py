# processors.py
"""
Map processing functions for different map types.
"""

import os

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from .config import cfg, CACHE_DIR
from .static import get_basemap, redownload, clip_points_to_region, region_request
from .utils import (
    load_prakiraan, load_analisis,
    arrange_table, calculate_metrics, pick_column, standard_column
)
from .map_creation import draw_map, draw_scatter_map, show_hgt
from .status import update as status_update


# =============================================================================
# HTH DATA LOADING
# =============================================================================

def load_hth():
    if cfg.file_hth is None:
        raise ValueError("cfg.file_hth not set. Set it to the uploaded file path.")

    filepath = cfg.file_hth
    if not os.path.isfile(filepath):
        raise FileNotFoundError(
            f"File tidak ditemukan: {filepath}. "
            f"Pastikan path file sudah benar dan file sudah diupload."
        )

    status_update(f"Loading HTH file: {filepath}")
    ext = os.path.splitext(filepath)[1].lower()
    if ext == '.csv':
        df = pd.read_csv(filepath, sep=None, engine='python')   # HTH exports often use ';'
    elif ext in ('.xlsx', '.xls'):
        df = pd.read_excel(filepath)
    else:
        raise FileNotFoundError(f"Format file tidak didukung: {filepath}. Gunakan file .csv, .xlsx, atau .xls.")

    # Normalize column names
    col_map = {}
    for col in df.columns:
        cu = str(col).upper().strip()
        if cu in ('BUJUR', 'LON', 'LONGITUDE'):
            col_map[col] = 'LON'
        elif cu in ('LINTANG', 'LAT', 'LATITUDE'):
            col_map[col] = 'LAT'
        elif cu in ('INDEKS HTH', 'INDEKS_HTH', 'INDEX_HTH', 'INDEKS'):
            col_map[col] = 'INDEKS_HTH'
        elif cu == 'HTH':
            col_map[col] = 'HTH'
        elif cu in ('KECAMATAN', 'KEC', 'KEC.'):
            col_map[col] = 'KECAMATAN'
        elif cu in ('POS', 'POS HUJAN', 'POS_HUJAN', 'STASIUN'):
            col_map[col] = 'POS'

    df = df.rename(columns=col_map)

    if 'LON' not in df.columns or 'LAT' not in df.columns:
        raise ValueError(f"Cannot find LON/LAT columns. Available: {list(df.columns)}")
    if 'INDEKS_HTH' not in df.columns:
        raise ValueError(f"Cannot find INDEKS HTH column. Available: {list(df.columns)}")

    df[['LON', 'LAT']] = df[['LON', 'LAT']].apply(pd.to_numeric, errors='coerce')
    df['INDEKS_HTH'] = pd.to_numeric(df['INDEKS_HTH'], errors='coerce').fillna(0).astype(int)
    df = df.dropna(subset=['LON', 'LAT'])

    status_update(f"HTH file loaded: {len(df)} stations")
    return df


# =============================================================================
# PRAKIRAAN
# =============================================================================

def get_pch():
    status_update("Processing PCH")
    df_pch = load_prakiraan()
    if cfg.skala == 'Bulanan':
        levels = [0, 20, 50, 100, 150, 200, 300, 400, 500, 1000]
        color = ['#340900', '#8E2800', '#DC6200', '#EFA800', '#eae100', '#e0fe7c', '#8bd48b', '#369134', '#00450c']
    else:
        levels = [0, 10, 20, 50, 75, 100, 150, 200, 300, 1000]
        color = ['#340900', '#8E2800', '#DC6200', '#EFA800', '#eae100', '#e0fe7c', '#8bd48b', '#369134', '#00450c']
    
    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region_request()
    
    if cfg.skala == 'Bulanan':
        value = pick_column(df_pch, cfg.kolom, 'VAL', 'CH')
        if value is None:
            raise ValueError(
                f"Kolom 'VAL' atau 'CH' tidak ditemukan pada file prakiraan. "
                f"Kolom yang tersedia: {list(df_pch.columns)}. "
                f"Untuk peta Prakiraan Curah Hujan Bulanan, file harus memiliki kolom VAL atau CH."
            )
        jenis = 'PCH'
        status_update(f"Creating {jenis} Map")
        plot_data = draw_map(df_pch, value, jenis, color, levels, info)
        return plot_data
    else:
        value = pick_column(df_pch, cfg.kolom, 'CH', 'VAL')
        if value is None:
            raise ValueError(
                f"Kolom 'CH' atau 'VAL' tidak ditemukan pada file prakiraan. "
                f"Kolom yang tersedia: {list(df_pch.columns)}. "
                f"Untuk peta Prakiraan Curah Hujan Dasarian, file harus memiliki kolom CH atau VAL."
            )
        jenis = 'PCHdas'

    status_update(f"Creating {jenis} Map")
    plot_data = draw_map(df_pch, value, jenis, color, levels, info)
    del df_pch
    return plot_data

def get_psh():
    status_update("Processing PSH")
    levels = [0, 30, 50, 85, 115, 150, 200, 500]
    df_psh = load_prakiraan()
    color = ['#4a1600', '#a85b00', '#f3c40f', '#ffff00', '#8bb700', '#238129', '#00460e']
    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region_request()
    
    if cfg.skala == 'Bulanan':
        value = pick_column(df_psh, cfg.kolom, 'VAL', 'SH')
        if value is None:
            raise ValueError(
                f"Kolom 'VAL' atau 'SH' tidak ditemukan pada file prakiraan. "
                f"Kolom yang tersedia: {list(df_psh.columns)}. "
                f"Untuk peta Prakiraan Sifat Hujan Bulanan, file harus memiliki kolom VAL atau SH."
            )
        jenis = 'PSH'
    else:
        value = pick_column(df_psh, cfg.kolom, 'SH', 'VAL')
        if value is None:
            raise ValueError(
                f"Kolom 'SH' atau 'VAL' tidak ditemukan pada file prakiraan. "
                f"Kolom yang tersedia: {list(df_psh.columns)}. "
                f"Untuk peta Prakiraan Sifat Hujan Dasarian, file harus memiliki kolom SH atau VAL."
            )
        jenis = 'PSHdas'

    status_update(f"Creating {jenis} Map")
    plot_data = draw_map(df_psh, value, jenis, color, levels, info)
    del df_psh
    return plot_data


# =============================================================================
# ANALISIS
# =============================================================================

def get_ach():
    status_update("Processing ACH")
    df_ach = load_analisis()
    if cfg.skala == 'Bulanan':
        levels = [0, 20, 50, 100, 150, 200, 300, 400, 500, 1000]
        color = ['#340900', '#8E2800', '#DC6200', '#EFA800', '#eae100', '#e0fe7c', '#8bd48b', '#369134', '#00450c']
    else:
        levels = [0, 10, 20, 50, 75, 100, 150, 200, 300, 1000]
        color = ['#340900', '#8E2800', '#DC6200', '#EFA800', '#eae100', '#e0fe7c', '#8bd48b', '#369134', '#00450c']

    value = pick_column(df_ach, cfg.kolom, 'CH')
    if value is None:
        raise ValueError(
            f"Kolom 'CH' tidak ditemukan pada file analisis. "
            f"Kolom yang tersedia: {list(df_ach.columns)}. "
            f"Untuk peta Analisis Curah Hujan, file harus memiliki kolom CH (Curah Hujan)."
        )
    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region_request()

    if cfg.skala == 'Bulanan':
        jenis = 'ACH'
    else:
        jenis = 'ACHdas'

    status_update(f"Creating {jenis} Map")
    plot_data = draw_map(df_ach, value, jenis, color, levels, info)
    del df_ach
    return plot_data


def get_ash():
    status_update("Processing ASH")
    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region_request()
    df_ash = load_analisis()
    levels = [0, 30, 50, 85, 115, 150, 200, 500]
    color = ['#4a1600', '#a85b00', '#f3c40f', '#ffff00', '#8bb700', '#238129', '#00460e']

    value = pick_column(df_ash, cfg.kolom, 'SH%')
    if value is None:
        raise ValueError(
            f"Kolom 'SH%' tidak ditemukan pada file analisis. "
            f"Kolom yang tersedia: {list(df_ash.columns)}. "
            f"Untuk peta Analisis Sifat Hujan, file harus memiliki kolom SH% (Sifat Hujan persen)."
        )
    
    if cfg.skala == 'Bulanan':
        jenis = 'ASH'
    else:
        jenis = 'ASHdas'

    status_update(f"Creating {jenis} Map")
    plot_data = draw_map(df_ash, value, jenis, color, levels, info)
    del df_ash
    return plot_data

# =============================================================================
# SPI (STANDARDIZED PRECIPITATION INDEX)
# =============================================================================

def get_spi():
    status_update("Processing SPI")

    # SPI is sourced from either the prakiraan or analisis file depending on
    # cfg.peta (Prakiraan / Analisis). It is always a 1-monthly index.
    if cfg.peta == 'Analisis':
        df_spi = load_analisis()
    else:
        df_spi = load_prakiraan()

    value = pick_column(df_spi, cfg.kolom, 'SPI')
    if value is None:
        raise ValueError(
            f"Kolom 'SPI' tidak ditemukan pada file. "
            f"Kolom yang tersedia: {list(df_spi.columns)}. "
            f"Untuk peta SPI, file harus memiliki kolom VALSPI/SPI."
        )

    # Official BMKG SPI 7-class classification (McKee et al., 1993 breakpoints).
    # Sangat Kering (dry) -> Normal -> Sangat Basah (wet).
    levels = [-10, -2, -1.5, -1, 1, 1.5, 2, 10]
    color = ['#730000',  # Sangat Kering  (<= -2)
             '#FF0000',  # Kering         (-2 .. -1.5)
             '#E69800',  # Agak Kering    (-1.5 .. -1)
             '#FFFFBE',  # Normal         (-1 .. 1)
             '#7FCC00',  # Agak Basah     (1 .. 1.5)
             '#267300',  # Basah          (1.5 .. 2)
             '#00B0F0']  # Sangat Basah   (>= 2)

    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region_request()

    jenis = 'SPI'
    status_update(f"Creating {jenis} Map")
    plot_data = draw_map(df_spi, value, jenis, color, levels, info)
    del df_spi
    return plot_data


# =============================================================================
# PROBABILISTIK
# =============================================================================

def get_pch_prob():
    status_update("Processing PCH Prob")
    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region_request()
    df_prob = load_prakiraan()
    
    required_prob_cols = ['b50', 'b100', 'b150', 'a50', 'a100', 'a150']
    missing_cols = [c for c in required_prob_cols if c not in df_prob.columns]
    if missing_cols:
        raise ValueError(
            f"Kolom probabilistik tidak lengkap. Kolom yang tidak ditemukan: {missing_cols}. "
            f"Kolom yang tersedia: {list(df_prob.columns)}. "
            f"Untuk peta Probabilistik, file harus memiliki kolom: {required_prob_cols}."
        )
    
    levels = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    color = ['#ffffff', '#0000fe', '#007fff', '#01ffff', '#7eff80', '#fffe01', '#ffc800', '#ff7f00', '#ff3f01', '#b10101']

    if cfg.skala == 'Bulanan':
        jenis = 'PCH_Prob'
    else:
        jenis = 'PCH_Prob_das'

    status_update("Processing PCH Prob b50")
    result_b50 = draw_map(df_prob, 'b50', jenis, color, levels, info)

    status_update("Processing PCH Prob b100")
    result_b100 = draw_map(df_prob, 'b100', jenis, color, levels, info)

    status_update("Processing PCH Prob b150")
    result_b150 = draw_map(df_prob, 'b150', jenis, color, levels, info)

    status_update("Processing PCH Prob a50")
    result_a50 = draw_map(df_prob, 'a50', jenis, color, levels, info)

    status_update("Processing PCH Prob a100")
    result_a100 = draw_map(df_prob, 'a100', jenis, color, levels, info)

    status_update("Processing PCH Prob a150")
    result_a150 = draw_map(df_prob, 'a150', jenis, color, levels, info)

    status_update("Processing PCH Prob done")
    plot_data = {
        'result_b50': result_b50,
        'result_b100': result_b100,
        'result_b150': result_b150,
        'result_a50': result_a50,
        'result_a100': result_a100,
        'result_a150': result_a150,
        'peta': result_b50['peta'],
        'tipe': result_b50['tipe'],
        'skala': result_b50['skala'],
        'jenis': result_b50['jenis'],
        'year': result_b50['year'],
        'month_ver': result_b50['month_ver'],
        'year_ver': result_b50['year_ver'],
        'month': result_b50['month'],
        'dasarian': result_b50['dasarian'],
        'dasarian_ver': result_b50['dasarian_ver'],
        'nama_wilayah': result_b50['nama_wilayah'],
        'province_data': None,
        'kabupaten_data': None,
        'value': "PCHProb",
        'file_name': None
    }
    del df_prob, result_b50, result_b100, result_b150, result_a50, result_a100, result_a150
    return plot_data


# =============================================================================
# HTH
# =============================================================================

# Replace get_hth():
def get_hth():
    status_update("Processing HTH")
    df_hth = load_hth()

    hth_colors = {
        0: '#2E8B57',
        1: '#90EE90',
        2: '#FFD700',
        3: '#FF8C00',
        4: '#8B4513',
        5: '#FFB6C1',
        6: '#FF0000',
    }

    info = (
        cfg.year, cfg.month,
        cfg.dasarian,
        cfg.year_ver,
        cfg.month_ver,
        cfg.dasarian_ver,
        region_request(),
    )

    status_update("Creating HTH Map")
    plot_data = draw_scatter_map(df_hth, 'INDEKS_HTH', 'HTH', hth_colors, info)
    return plot_data


# =============================================================================
# VERIFIKASI
# =============================================================================

def _verif_mode():
    """cfg.verif_mode in any case/spacing -> 'kuantitatif' or 'kualitatif'; anything else raises."""
    mode = str(cfg.verif_mode).strip().lower()
    if mode not in ('kuantitatif', 'kualitatif'):
        raise ValueError(
            f"Nilai verif_mode tidak valid: {cfg.verif_mode!r}. Pilih 'kuantitatif' atau 'kualitatif'."
        )
    return mode


def get_verif():
    mode = _verif_mode()
    status_update("Processing Verifikasi")
    df_prakiraan, df_analisis, merged_df = arrange_table()
    region = region_request()
    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region

    basemaps = get_basemap(region)
    shp_main = basemaps['shp_main']
    shp_crs = basemaps['crs']
    status_update("Basemap loaded")

    if mode == 'kuantitatif':
        col_forecast = 'index_forecast'
        col_analysis = 'index_analysis'
        all_categories = list(range(1, 10))
        value = 'exact_index'
        jenis = 'VERquan'
    else:
        col_forecast = 'CH_category_forecast'
        col_analysis = 'CH_category_analysis'
        all_categories = list(range(1, 5))
        value = 'exact_match'
        jenis = 'VERqual'

    gdf_merged = gpd.GeoDataFrame(merged_df, geometry=gpd.points_from_xy(merged_df.LON, merged_df.LAT), crs=shp_crs)
    clipped_merged_df = clip_points_to_region(gdf_merged, basemaps)
    if clipped_merged_df.empty:
        raise ValueError(
            f"Tidak ada titik data verifikasi yang berada dalam wilayah yang dipilih. "
            f"Data gabungan memiliki {len(gdf_merged)} titik, tetapi tidak ada yang berada dalam batas wilayah."
        )

    status_update("Building contingency table")
    contingency = pd.crosstab(clipped_merged_df[col_forecast], clipped_merged_df[col_analysis], dropna=False, margins=True)
    contingency = contingency.reindex(index=all_categories + ['All'], columns=all_categories + ['All'], fill_value=0)

    color = ['white', 'dodgerblue']
    levels = [0, 1]

    status_update("Calculating metrics")
    accuracy, hss, pss = calculate_metrics(clipped_merged_df[col_forecast], clipped_merged_df[col_analysis], contingency)

    def add_metrics(fig, ax):
        minx, maxx = ax.get_xlim()
        miny, maxy = ax.get_ylim()
        x_pos = maxx - (maxx - minx) * 0.95
        width = maxx - minx
        height = maxy - miny
        space = height * 0.027344

        bottom_space = miny + (height * 0.05)
        middle_space = bottom_space + space
        top_space = middle_space + space

        status_update("Adding metrics to plot")
        ax.text(x_pos, top_space, f"Akurasi (PC): {((accuracy)*100):.0f}%", fontsize=32, ha='left', va='center', fontweight='bold', zorder=11)
        ax.text(x_pos, middle_space, f"HSS: {((hss)*100):.0f}%", fontsize=32, ha='left', va='center', fontweight='normal', zorder=11)
        ax.text(x_pos, bottom_space, f"PSS: {((pss)*100):.0f}%", fontsize=32, ha='left', va='center', fontweight='normal', zorder=11)

        rect_x = x_pos - (space * 0.5)
        rect_y = bottom_space - (space * 0.75)
        ax.add_patch(Rectangle((rect_x, rect_y), width * 0.248582, height * 0.098, edgecolor='black', facecolor='white', fill=True, lw=4, zorder=10))
        status_update("Saving verification plot")

    status_update("Creating verification map")
    # add_metrics runs inside draw_map, just before its one save (at 100 dpi).
    plot_data = draw_map(clipped_merged_df, value, jenis, color, levels, info, decorate=add_metrics, dpi=100)

    del df_prakiraan, df_analisis, merged_df, gdf_merged, clipped_merged_df

    fig = plot_data['fig']
    plot_data['accuracy'] = accuracy
    plot_data['hss'] = hss
    plot_data['pss'] = pss

    if not cfg.png_only:
        plt.close(fig)

    return plot_data

# =============================================================================
# NORMAL & BIAS
# =============================================================================

def get_normal():
    status_update("Processing Normal map")
    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region_request()
    normal_filename = "DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx"
    status_update("Loading normal data")
    from .static import asset_file
    try:
        with asset_file(normal_filename) as normal_path:
            df_normal = pd.read_excel(normal_path)
    except Exception as exc:
        raise RuntimeError(
            f"Packaged asset {normal_filename} is missing or corrupted; "
            "reinstall the create-map-idw package"
        ) from exc
    df_normal[['LON', 'LAT']] = df_normal[['LON', 'LAT']].round(2)
    df_normal = df_normal.drop(columns=['PROVINSI', 'KABUPATEN'], errors='ignore')
    levels = [0, 20, 50, 100, 150, 200, 300, 400, 500, 1000]
    color = ['#340A00', '#8E2800', '#DC6200', '#EFA800', '#EBE100', '#E0FD68', '#8AD58B', '#369135', '#00460C']
    value = cfg.month
    jenis = 'NORMAL'
    status_update("Creating normal map")
    plot_data = draw_map(df_normal, value, jenis, color, levels, info)
    return plot_data


def bias_map():
    status_update("Processing Bias map")
    df_prakiraan, df_analisis, merged_df = arrange_table()
    info = cfg.year, cfg.month, cfg.dasarian, cfg.year_ver, cfg.month_ver, cfg.dasarian_ver, region_request()

    # Resolve prakiraan value column (VAL or CH_forecast from merge). A chosen
    # cfg.kolom was already checked by arrange_table; the merge may suffix it.
    if cfg.kolom:
        k = standard_column(cfg.kolom)
        forecast_col = pick_column(merged_df, None, k, k + '_forecast')
    else:
        forecast_col = pick_column(merged_df, None, 'VAL', 'VAL_forecast', 'CH_forecast')
    if forecast_col is None:
        raise ValueError(
            f"Kolom prakiraan ('VAL' atau 'CH') tidak ditemukan pada data gabungan (merged). "
            f"Kolom yang tersedia: {list(merged_df.columns)}. "
            f"Untuk peta Bias, file prakiraan harus memiliki kolom VAL atau CH."
        )

    # Resolve analisis value column (CH or CH_analysis from merge)
    if cfg.kolom_pembanding:
        k = standard_column(cfg.kolom_pembanding)
        actual_col = pick_column(merged_df, None, k, k + '_analysis')
    else:
        actual_col = pick_column(merged_df, None, 'CH', 'CH_analysis')
    if actual_col is None:
        raise ValueError(
            f"Kolom analisis ('CH') tidak ditemukan pada data gabungan (merged). "
            f"Kolom yang tersedia: {list(merged_df.columns)}. "
            f"Untuk peta Bias, file analisis harus memiliki kolom CH (Curah Hujan)."
        )

    status_update("Calculating bias")
    merged_df['bias'] = merged_df[forecast_col] - merged_df[actual_col]
    levels = [-1000, -500, -400, -300, -200, -100, -50, -25, 0, 25, 50, 100, 200, 300, 400, 500, 1000]
    color = ['#af3547', '#c74651', '#dc5b5e', '#ea7972', '#f19580', '#f5ae8a', '#f7c69a', '#ffffff', '#ffffff', '#bbe3f0', '#95d8ee', '#62cdef', '#34c0ec', '#0cafe4', '#0094d2', '#0074bc']
    value = 'bias'
    jenis = 'BIAS'
    def add_hgt(fig, ax):
        # The bias map always shows the ocean depth layer. draw_map draws it
        # when cfg.hgt is on (a second opaque copy would change no pixel);
        # otherwise it is added here.
        if not cfg.hgt:
            status_update("Loading ocean depth layer")
            show_hgt(ax)
            status_update("Ocean depth layer loaded")
        status_update("Saving bias map")

    status_update("Creating bias map")
    # add_hgt runs inside draw_map, just before its one save.
    plot_data = draw_map(merged_df, value, jenis, color, levels, info, decorate=add_hgt)
    fig = plot_data['fig']
    plt.close(fig)
    return plot_data





