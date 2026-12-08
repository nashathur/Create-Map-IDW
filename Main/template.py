# template.py
"""
Image template loading and overlay composition.
"""

import os
import io
from datetime import datetime

import numpy as np
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

from .config import cfg, CACHE_DIR, in_notebook_kernel
from .static import PACKAGED_ASSETS, asset_file, font_path, redownload
from .utils import load_image_to_memory, number_to_bulan, dasarian_romawi, dasarian_to_date
from .status import update as status_update


# Station-name line under the BMKG logo, per template (pixels of the 3506x2481 template).
# box: area cleared before drawing (blank in the current templates; also wipes the
# printed name in older cached copies). x, baseline: centre and baseline of the text.
# size: Arial Bold size matching the original lettering; it shrinks to fit max_width.
_STD_LABEL = {'box': (2480, 716, 3420, 758), 'x': 2936, 'baseline': 750, 'size': 35, 'max_width': 900}
STATION_LABEL_LAYOUT = {
    'template_ch_bulanan.png': _STD_LABEL,
    'template_ch_das.png': _STD_LABEL,
    'template_sh.png': _STD_LABEL,
    'template_verifikasi.png': _STD_LABEL,
    'template_hth.png': {'box': (2480, 700, 3430, 742), 'x': 2967, 'baseline': 735, 'size': 31, 'max_width': 910},
    'template_spi.png': {'box': (2460, 832, 3420, 890), 'x': 2938, 'baseline': 875, 'size': 44, 'max_width': 920},
    'template_probabilistik.png': {'box': (100, 2368, 1540, 2418), 'x': 805, 'baseline': 2407, 'size': 39, 'max_width': 1400},
}


def draw_station_label(image, template_filename, text=None):
    """Draw the station name (uppercased) into the template's label space."""
    layout = STATION_LABEL_LAYOUT.get(template_filename)
    if layout is None:
        return image
    text = str(cfg.nama_stasiun if text is None else text).strip().upper()
    draw = ImageDraw.Draw(image)
    draw.rectangle(layout['box'], fill='white')
    if text:
        font = _get_scaled_font(text, font_path('bold'), layout['max_width'],
                                min_size=12, max_size=layout['size'])
        draw.text((layout['x'], layout['baseline']), text, fill='black', font=font, anchor='ms')
    return image


def image_template():
    templates = {
        'Verifikasi': 'template_verifikasi.png',
        'Probabilistik': 'template_probabilistik.png',
        'Bias': 'bias.png',
        'Normal': 'template_ch_bulanan.png',
        'HTH': 'template_hth.png',
        'default': {
            'Bulanan': {'Curah Hujan': 'template_ch_bulanan.png', 'Sifat Hujan': 'template_sh.png'},
            'Dasarian': {'Curah Hujan': 'template_ch_das.png', 'Sifat Hujan': 'template_sh.png'}
        }
    }
    try:
        if cfg.peta in templates:
            template_filename = templates[cfg.peta]
        elif cfg.peta in ['Analisis', 'Prakiraan'] and cfg.tipe == 'SPI':
            template_filename = 'template_spi.png'
        elif cfg.peta in ['Analisis', 'Prakiraan']:
            template_filename = templates['default'][cfg.skala][cfg.tipe]
        else:
            raise ValueError("Invalid peta.")
        status_update("Retrieving background template")
        if template_filename in PACKAGED_ASSETS:
            try:
                with asset_file(template_filename) as filepath:
                    background_template = load_image_to_memory(filepath).convert("RGBA")
            except Exception as exc:
                raise RuntimeError(
                    f"Packaged asset {template_filename} is missing or corrupted; "
                    "reinstall the create-map-idw package"
                ) from exc
        else:
            filepath = os.path.join(CACHE_DIR, template_filename)
            try:
                background_template = load_image_to_memory(filepath).convert("RGBA")
            except Exception:
                status_update(f"{template_filename} is missing or corrupted, re-downloading")
                redownload(template_filename)
                background_template = load_image_to_memory(filepath).convert("RGBA")
        return draw_station_label(background_template, template_filename)
    except KeyError:
        raise ValueError("Invalid combination of peta, skala, and tipe")

def _get_scaled_font(text, font_path_str, max_width, min_size=24, max_size=40):
    """Return the font at the largest size whose text width fits max_width.

    Sizes stay within [min_size, max_size]; if nothing fits, min_size is returned.
    """
    def load(size):
        font = ImageFont.truetype(font_path_str, size=size)
        left, _, right, _ = font.getbbox(text)
        return font, right - left

    font, text_width = load(max_size)
    if text_width <= max_width or text_width == 0:
        return font

    # Proportional estimate, then correct it in whichever direction is needed
    size = max(min_size, min(int(max_size * max_width / text_width), max_size - 1))
    font, text_width = load(size)
    while text_width > max_width and size > min_size:
        size -= 1
        font, text_width = load(size)
    while size < max_size - 1:
        bigger, bigger_width = load(size + 1)
        if bigger_width > max_width:
            break
        size, font = size + 1, bigger
    return font

def _draw_hth_text(draw, plot_data, text_x):
    """Draw HTH-specific title text on the right panel."""
    month = plot_data['month']
    year = plot_data['year']
    dasarian_ver = plot_data['dasarian_ver']
    month_ver = plot_data['month_ver']
    year_ver = plot_data['year_ver']
    nama_wilayah = plot_data['nama_wilayah']

    title_lines = [
        "MONITORING HARI TANPA HUJAN",
        "BERTURUT-TURUT",
        "MONITORING OF CONSECUTIVE NO RAIN DAYS",
        nama_wilayah.upper(),
    ]
    update_line = f"Update: {dasarian_to_date(dasarian_ver)} {number_to_bulan(month_ver)} {year_ver}"

    PANEL_WIDTH = 996
    TEXT_PADDING = 40

    font_line1 = ImageFont.truetype(font_path('bold'), size=46)
    font_line2 = ImageFont.truetype(font_path('bold'), size=46)
    font_line3 = ImageFont.truetype(font_path('bold'), size=40)
    font_line4 = _get_scaled_font(title_lines[3], font_path('bold'), max_width=PANEL_WIDTH - TEXT_PADDING, min_size=24, max_size=36)
    font_update = ImageFont.truetype(font_path('regular'), size=36)

    fonts_title = [font_line1, font_line2, font_line3, font_line4]

    text_y_start = 100
    spacing = 50

    def draw_centered(y, text, font, fill='black'):
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text((text_x - tw // 2, y - th // 2), text, fill=fill, font=font)

    for i, line in enumerate(title_lines):
        draw_centered(text_y_start + i * spacing, line, fonts_title[i])

    draw_centered(
        text_y_start + len(title_lines) * spacing + 15,
        update_line, font_update, fill='blue'
    )

def _draw_spi_text(draw, plot_data, text_x, text_y, spacing):
    """Draw SPI map title text (6 rows).

    Row 1: PETA <PRAKIRAAN|ANALISIS>
    Row 2: STANDARDIZED PRECIPITATION INDEX (SPI)
    Row 3: INDEKS PRESIPITASI TERSTANDARISASI
    Row 4: 1-BULANAN
    Row 5: BULAN <month> <year>
    Row 6: <wilayah>
    """
    peta = plot_data['peta']
    month = plot_data['month']
    year = plot_data['year']
    nama_wilayah = plot_data['nama_wilayah']

    title = f"PETA {peta}".upper()
    line_spi_en = "STANDARDIZED PRECIPITATION INDEX (SPI)"
    line_spi_id = "INDEKS PRESIPITASI TERSTANDARISASI"
    line_skala = "1-BULANAN"
    line_periode = f"BULAN {number_to_bulan(month)} {year}".upper()
    subtitle_wilayah = nama_wilayah.upper()

    PANEL_WIDTH = 996
    TEXT_PADDING = 40
    max_width = PANEL_WIDTH - TEXT_PADDING

    font_title = ImageFont.truetype(font_path('bold'), size=52)
    font_spi_en = _get_scaled_font(line_spi_en, font_path('bold'), max_width=max_width, min_size=24, max_size=44)
    font_spi_id = _get_scaled_font(line_spi_id, font_path('bold'), max_width=max_width, min_size=24, max_size=44)
    font_skala = ImageFont.truetype(font_path('bold'), size=46)
    font_periode = ImageFont.truetype(font_path('bold'), size=46)
    font_wilayah = _get_scaled_font(subtitle_wilayah, font_path('bold'), max_width=max_width, min_size=24, max_size=40)

    def draw_centered(y, text, font, fill='black'):
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        draw.text((text_x - tw // 2, y - (bbox[3] - bbox[1]) // 2), text, fill=fill, font=font)

    draw_centered(text_y, title, font_title)
    draw_centered(text_y + spacing, line_spi_en, font_spi_en)
    draw_centered(text_y + spacing * 2, line_spi_id, font_spi_id)
    draw_centered(text_y + spacing * 3, line_skala, font_skala)
    draw_centered(text_y + spacing * 4, line_periode, font_periode)
    draw_centered(text_y + spacing * 5, subtitle_wilayah, font_wilayah)


def _draw_default_text(draw, plot_data, text_x, text_y, spacing):
    """Draw standard map title text (Prakiraan, Analisis, etc.)."""
    peta = plot_data['peta']
    tipe = plot_data['tipe']
    skala = plot_data['skala']
    year = plot_data['year']
    month = plot_data['month']
    dasarian = plot_data['dasarian']
    dasarian_ver = plot_data['dasarian_ver']
    month_ver = plot_data['month_ver']
    year_ver = plot_data['year_ver']
    nama_wilayah = plot_data['nama_wilayah']

    if peta in ['Prakiraan', 'Verifikasi', 'Probabilistik']:
        if skala == "Bulanan":
            subtitle_versi = f"Versi: 01 {number_to_bulan(month_ver)} {year_ver}"
        else:
            subtitle_versi = f"Versi: {dasarian_romawi(dasarian_ver)} {number_to_bulan(month_ver)} {year_ver}"
    else:
        subtitle_versi = ""

    if skala == 'Bulanan':
        subtitle = f"BULAN {number_to_bulan(month)} {year}"
    else:
        subtitle = f"DASARIAN {dasarian_romawi(dasarian)} {number_to_bulan(month)} {year}"

    subtitle_wilayah = nama_wilayah.upper()

    if peta == 'Probabilistik':
        title = f"PETA PRAKIRAAN {peta} {tipe}"
    else:
        title = f"PETA {peta} {tipe}"

    font_title = ImageFont.truetype(font_path('bold'), size=52)
    font_subtitle = ImageFont.truetype(font_path('bold'), size=46)
    font_versi = ImageFont.truetype(font_path('regular'), size=32)
    
    PANEL_WIDTH = 996
    TEXT_PADDING = 40  # 40px each side
    font_wilayah = _get_scaled_font(
        subtitle_wilayah, font_path('bold'),
        max_width=PANEL_WIDTH - TEXT_PADDING,
        min_size=24, max_size=40)

    def draw_centered(y, text, font, fill='black'):
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        draw.text((text_x - tw // 2, y - (bbox[3] - bbox[1]) // 2), text, fill=fill, font=font)

    draw_centered(text_y, title.upper(), font_title)
    draw_centered(text_y + spacing, subtitle.upper(), font_subtitle)
    draw_centered(text_y + spacing * 2, subtitle_wilayah, font_wilayah)
    draw_centered(text_y + int(spacing * 2.8), subtitle_versi, font_versi, fill='blue')


def overlay_image(plot_data):
    peta = plot_data['peta']
    tipe = plot_data['tipe']
    skala = plot_data['skala']
    year = plot_data['year']
    month = plot_data['month']
    jenis = plot_data['jenis']
    dasarian = plot_data['dasarian']
    dasarian_ver = plot_data['dasarian_ver']
    month_ver = plot_data['month_ver']
    year_ver = plot_data['year_ver']
    province_counts = plot_data['province_data']
    kabupaten_counts = plot_data['kabupaten_data']
    nama_wilayah = plot_data['nama_wilayah']
    value = plot_data['value']
    plot_file = plot_data['file_name']
    hth_table_data = plot_data.get('hth_table_data')

    if peta == 'Verifikasi':
        accuracy = plot_data['accuracy']
        hss = plot_data['hss']
        pss = plot_data['pss']
    else:
        accuracy = None
        hss = None
        pss = None

    status_update("Loading template image")
    background_template = image_template()
    status_update("Template image loaded")

    if peta == 'Probabilistik':
        status_update("Loading Probabilistik images")
        result_b50 = plot_data['result_b50']
        result_b100 = plot_data['result_b100']
        result_b150 = plot_data['result_b150']
        result_a50 = plot_data['result_a50']
        result_a100 = plot_data['result_a100']
        result_a150 = plot_data['result_a150']
        status_update("Probabilistik images loaded")
        x_dim, y_dim = 854, 777
        x_loc, y_loc = 171, 140
        dimension = (x_dim, y_dim)
        locations = [
            (x_loc, y_loc),
            (x_loc + x_dim + 300, y_loc),
            (x_loc + x_dim * 2 + 300 * 2, y_loc),
            (x_loc, y_loc + 900),
            (x_loc + x_dim + 300, y_loc + 900),
            (x_loc + x_dim * 2 + 300 * 2, y_loc + 900)
        ]

        results = [result_b50, result_b100, result_b150, result_a50, result_a100, result_a150]
        new_image = background_template.copy()

        status_update("Overlaying Probabilistik images")
        for result, location in zip(results, locations):
            img = result['image']
            img = img.resize(dimension)
            new_image.paste(img, location, img)

        for result in results:
            if 'fig' in result and result['fig'] is not None:
                plt.close(result['fig'])
            if 'image' in result and result['image'] is not None:
                result['image'].close()

        status_update("Probabilistik overlay complete")
        result_image = None

    else:
        # Same paste dimensions for all non-Probabilistik maps (including HTH)
        dimension = (2379, 2392)
        location = (40, 42)
        status_update("Processing plot image")

        if 'fig' in plot_data and plot_data['fig'] is not None:
            plt.close(plot_data['fig'])

        result_image = plot_data['image'].convert("RGBA")
        result_image = result_image.resize(dimension)
        plot_data['image'].close()
        status_update("Plot image processed")
        new_image = background_template.copy()
        new_image.paste(result_image, location, result_image)
        status_update("Image composite complete")

    del plot_data

    # ---- Build filename strings ----
    if peta in ['Prakiraan', 'Verifikasi', 'Probabilistik']:
        if skala == "Bulanan":
            das_title = ""
            dasarian_ver_local = ""
        else:
            das_title = f".das{dasarian}"
            dasarian_ver_local = dasarian_ver
        ver_title = f"_ver_{year_ver}.{month_ver:02d}" + (f".{dasarian_ver_local}" if dasarian_ver_local else "")
    else:
        das_title = ""
        ver_title = ""

    # ---- Text rendering ----
    status_update("Rendering text overlays")
    draw = ImageDraw.Draw(new_image)

    if peta == 'HTH':
        text_x = 2950
        _draw_hth_text(draw, {
            'year': year, 'month': month,
            'dasarian_ver': dasarian_ver, 'month_ver': month_ver, 'year_ver': year_ver,
            'nama_wilayah': nama_wilayah,
        }, text_x)
    elif peta == 'Probabilistik':
        _draw_default_text(draw, {
            'peta': peta, 'tipe': tipe, 'skala': skala, 'year': year, 'month': month,
            'dasarian': dasarian, 'dasarian_ver': dasarian_ver,
            'month_ver': month_ver, 'year_ver': year_ver, 'nama_wilayah': nama_wilayah,
        }, text_x=822, text_y=1916, spacing=55)
    elif jenis == 'SPI':
        _draw_spi_text(draw, {
            'peta': peta, 'month': month, 'year': year, 'nama_wilayah': nama_wilayah,
        }, text_x=2940, text_y=172, spacing=60)
    else:
        _draw_default_text(draw, {
            'peta': peta, 'tipe': tipe, 'skala': skala, 'year': year, 'month': month,
            'dasarian': dasarian, 'dasarian_ver': dasarian_ver,
            'month_ver': month_ver, 'year_ver': year_ver, 'nama_wilayah': nama_wilayah,
        }, text_x=2940, text_y=172, spacing=60)

    status_update("Text overlays complete")

    # ---- Display in notebook ----
    status_update("Preparing final output")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    status_update(f"Map: {jenis}_{year}.{month:02d}{das_title}{ver_title} ({value})")
    file_name = f"peta_{timestamp}_{jenis}_{year}.{month:02d}{das_title}{ver_title}.png"

    if in_notebook_kernel():
        try:
            from IPython.display import display
            display(new_image)
        except ImportError:
            pass

    background_template.close()
    if result_image is not None:
        result_image.close()

    map_data = {
        'peta': peta,
        'tipe': tipe,
        'skala': skala,
        'jenis': jenis,
        'year': year,
        'month_ver': month_ver,
        'year_ver': year_ver,
        'month': month,
        'dasarian': dasarian,
        'dasarian_ver': dasarian_ver,
        'province_data': province_counts,
        'kabupaten_data': kabupaten_counts,
        'image': new_image,
        'file_name': file_name,
        'nama_wilayah': nama_wilayah,
        'plot_file': plot_file,
        'hth_table_data': hth_table_data,
    }
    if peta == 'Verifikasi':
        map_data['accuracy'] = accuracy
        map_data['hss'] = hss
        map_data['pss'] = pss
    status_update("Overlay complete")
    return map_data













