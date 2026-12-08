# template.py
"""
Image template loading and overlay composition.
"""

import os
import io
import re
from datetime import datetime
from functools import lru_cache
from importlib.resources import files

import numpy as np
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

from .config import cfg, CACHE_DIR, in_notebook_kernel
from .static import PACKAGED_ASSETS, _get_template_filename, asset_file, font_path, redownload
from .utils import load_image_to_memory, number_to_bulan, dasarian_romawi, dasarian_to_date
from .status import update as status_update


# Header block under the BMKG logo: the agency line and the station name, drawn
# together (plan D3). Measured 2026-12-08 from each 3506x2481 PNG (dark ink = any
# RGB channel below 250):
# - area: free space for the block. x: panel inner edges +/- 20 px; y0: BMKG
#   lettering bottom + 12 px; y1: top of the panel border below - 3 px.
# - x: centre of every line (today's station-name centre).
# - agency_size / agency_baseline: Liberation Sans Bold size nearest the baked
#   Arial line's width, and that line's ink bottom.
# - name_size / name_baseline: today's station-name size and baseline.
# - gap: ink gap from the agency line to the name's cap top in today's look.
# - logo_height: ink height of the BMKG logo baked into the template before it
#   was erased; the drawn logo stays within LOGO_RANGE of it (see layout_logo).
HEADER_LAYOUT = {
    'template_ch_bulanan.png': {
        'area': (2466, 657, 3413, 777), 'x': 2936,
        'agency_size': 35, 'agency_baseline': 709,
        'name_size': 35, 'name_baseline': 750, 'gap': 17, 'logo_height': 255,
    },
    'template_ch_das.png': {
        'area': (2466, 657, 3413, 777), 'x': 2936,
        'agency_size': 35, 'agency_baseline': 709,
        'name_size': 35, 'name_baseline': 750, 'gap': 17, 'logo_height': 255,
    },
    'template_sh.png': {
        'area': (2466, 657, 3413, 777), 'x': 2936,
        'agency_size': 35, 'agency_baseline': 709,
        'name_size': 35, 'name_baseline': 750, 'gap': 17, 'logo_height': 255,
    },
    'template_verifikasi.png': {
        'area': (2466, 657, 3413, 777), 'x': 2936,
        'agency_size': 35, 'agency_baseline': 709,
        'name_size': 35, 'name_baseline': 750, 'gap': 17, 'logo_height': 255,
    },
    'template_probabilistik.png': {
        'area': (74, 2307, 1569, 2423), 'x': 805,
        'agency_size': 39, 'agency_baseline': 2364,
        'name_size': 39, 'name_baseline': 2407, 'gap': 16, 'logo_height': 195,
    },
    'template_hth.png': {
        'area': (2472, 644, 3432, 741), 'x': 2967,
        'agency_size': 32, 'agency_baseline': 695,
        'name_size': 31, 'name_baseline': 735, 'gap': 19, 'logo_height': 256,
    },
    'template_spi.png': {
        'area': (2465, 783, 3408, 903), 'x': 2938,
        'agency_size': 35, 'agency_baseline': 828,
        'name_size': 44, 'name_baseline': 875, 'gap': 17, 'logo_height': 252,
    },
}

NAME_MIN = 12          # smallest station-name size; a name wider than that is clipped to the area
LINE_GAP_RATIO = 0.3   # gap between the two name lines, as a share of the name size
_AGENCY_TEXT = 'BADAN METEOROLOGI KLIMATOLOGI DAN GEOFISIKA'
_DESCENDERS = 'QJ,;()'  # deepest ink below the baseline in an uppercase name
# BMKG logo (Main/assets/logo/logo_bmkg.png: Wikimedia Commons "Logo BMKG (2010).png",
# public domain, by BMKG), drawn between the map title and the header block.
LOGO_PAD = 36     # gap from the logo to the title above and the header block below
LOGO_RANGE = 0.2  # the logo's height stays within +/- this share of logo_height


@lru_cache(maxsize=None)
def _header_font(size):
    return ImageFont.truetype(font_path('bold'), size=size)


def _header_line(text, size, x, baseline):
    left, top, right, bottom = _header_font(size).getbbox(text, anchor='ms')
    return {'text': text, 'size': size, 'x': x, 'baseline': baseline,
            'bbox': (x + left, baseline + top, x + right, baseline + bottom)}


def _header_width(text, size):
    left, _, right, _ = _header_font(size).getbbox(text, anchor='ms')
    return right - left


def _cap_height(size):
    return -_header_font(size).getbbox('H', anchor='ms')[1]


def _descent(size):
    return max(0, _header_font(size).getbbox(_DESCENDERS, anchor='ms')[3])


@lru_cache(maxsize=None)
def header_slots(template_filename):
    """The two predefined layouts of a template's header block.

    'two': agency line + one name line (today's look); baselines (agency, name).
    The name baseline moves up only if a descender would leave the area.
    'three': agency line moved up + two name lines; baselines (agency, name 1,
    name 2) and the largest name size, at most today's, whose three lines fit
    the area's height with the block on the area's bottom edge.
    """
    layout = HEADER_LAYOUT[template_filename]
    _, y0, _, y1 = layout['area']
    agency_size, size = layout['agency_size'], layout['name_size']
    two = (layout['agency_baseline'],
           min(layout['name_baseline'], y1 - _descent(size)))
    for s in range(size, NAME_MIN - 1, -1):
        cap = _cap_height(s)
        name_gap = round(LINE_GAP_RATIO * s)
        name2 = y1 - _descent(s)
        slack = (name2 - 2 * cap - name_gap - layout['gap'] - _cap_height(agency_size)) - y0
        if slack >= 0:
            # Spare height widens the gap between the name lines, up to the agency
            # gap, so the three lines are evenly spaced; the rest stays on top.
            name_gap += min(slack, max(0, layout['gap'] - name_gap))
            name1 = name2 - cap - name_gap
            agency = name1 - cap - layout['gap']
            return {'two': two, 'three': (agency, name1, name2), 'three_size': s}
    raise ValueError(f"{template_filename}: header area too small for three lines")


def _fit_size(texts, start, width):
    """Largest size from start down to NAME_MIN at which every text fits width."""
    for s in range(start, NAME_MIN - 1, -1):
        if all(_header_width(t, s) <= width for t in texts):
            return s
    return NAME_MIN


def layout_header(template_filename, name) -> list[dict]:
    """Lines of the header block, top to bottom, with their ink bboxes.

    Pure: reads no config and draws nothing. A name that fits one line at
    today's size uses the two-line layout as today; a longer one splits at the
    most even word break into the three-line layout, unless one shrunk line
    would be at least as large. Empty: the agency line alone, as today.
    """
    layout = HEADER_LAYOUT.get(template_filename)
    if layout is None:
        return []
    name = re.sub(r'\s+', ' ', str(name).strip().upper())
    slots = header_slots(template_filename)
    x, agency_size = layout['x'], layout['agency_size']
    area_x0, _, area_x1, _ = layout['area']
    width = 2 * min(x - area_x0, area_x1 - x)  # lines are centred on x
    agency_two, name_two = slots['two']
    if not name:
        return [_header_line(_AGENCY_TEXT, agency_size, x, agency_two)]

    one_size = _fit_size([name], layout['name_size'], width)
    words = name.split(' ')
    if one_size < layout['name_size'] and len(words) > 1:
        halves = min(
            ([' '.join(words[:i]), ' '.join(words[i:])] for i in range(1, len(words))),
            key=lambda h: max(_header_width(t, layout['name_size']) for t in h))
        two_size = _fit_size(halves, slots['three_size'], width)
        if two_size > one_size:
            agency, name1, name2 = slots['three']
            return [_header_line(_AGENCY_TEXT, agency_size, x, agency),
                    _header_line(halves[0], two_size, x, name1),
                    _header_line(halves[1], two_size, x, name2)]
    return [_header_line(_AGENCY_TEXT, agency_size, x, agency_two),
            _header_line(name, one_size, x, name_two)]


def draw_station_label(image, template_filename, text=None):
    """Draw the agency line and station name as one block in the template header.

    The area is cleared first (this also wipes the baked lines of older cached
    templates), and the block is drawn on a canvas the size of the area, so no
    ink can land outside it, even for a name too long to fit at NAME_MIN.
    """
    layout = HEADER_LAYOUT.get(template_filename)
    if layout is None:
        return image
    text = cfg.nama_stasiun if text is None else text
    x0, y0, x1, y1 = layout['area']
    canvas = Image.new('RGB', (x1 - x0 + 1, y1 - y0 + 1), 'white')
    draw = ImageDraw.Draw(canvas)
    for line in layout_header(template_filename, text):
        draw.text((line['x'] - x0, line['baseline'] - y0), line['text'], fill='black',
                  font=_header_font(line['size']), anchor='ms')
    image.paste(canvas, (x0, y0))
    return image


@lru_cache(maxsize=1)
def _logo():
    """The packaged BMKG logo, RGBA, cropped to its ink."""
    data = (files('Main') / 'assets' / 'logo' / 'logo_bmkg.png').read_bytes()
    logo = Image.open(io.BytesIO(data)).convert('RGBA')
    return logo.crop(logo.getchannel('A').getbbox())


def layout_logo(template_filename, title_bottom, name):
    """Box (left, top, right, bottom) of the BMKG logo, or None for an unknown template.

    Pure. The logo is centred on the header block's x and in the band between
    the title's ink bottom and the header block's top. Its height fills the band
    less LOGO_PAD on each side, kept within LOGO_RANGE of the template's baked
    logo height, so a 3-line station name or a short title moves and resizes it.
    """
    layout = HEADER_LAYOUT.get(template_filename)
    if layout is None:
        return None
    block_top = layout_header(template_filename, name)[0]['bbox'][1]
    base = layout['logo_height']
    height = min(max(block_top - title_bottom - 2 * LOGO_PAD, round(base * (1 - LOGO_RANGE))),
                 round(base * (1 + LOGO_RANGE)))
    logo_w, logo_h = _logo().size
    width = round(height * logo_w / logo_h)
    top = round((title_bottom + block_top - height) / 2)
    left = layout['x'] - width // 2
    return (left, top, left + width, top + height)


def draw_logo(image, template_filename, title_bottom, name=None):
    """Draw the BMKG logo between the title and the header block (see layout_logo)."""
    box = layout_logo(template_filename, title_bottom,
                      cfg.nama_stasiun if name is None else name)
    if box is None:
        return image
    left, top, right, bottom = box
    logo = _logo().resize((right - left, bottom - top), Image.LANCZOS)
    image.paste(logo, (left, top), logo)
    return image


def _draw_centered(draw, x, y, text, font, fill='black'):
    """Draw text centred on x with its bbox height centred on y; return its ink bottom (0 if empty)."""
    bbox = draw.textbbox((0, 0), text, font=font)
    position = (x - (bbox[2] - bbox[0]) // 2, y - (bbox[3] - bbox[1]) // 2)
    draw.text(position, text, fill=fill, font=font)
    return draw.textbbox(position, text, font=font)[3] if text else 0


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
    """Draw HTH-specific title text on the right panel; return the title's ink bottom."""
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
        return _draw_centered(draw, text_x, y, text, font, fill)

    bottoms = [draw_centered(text_y_start + i * spacing, line, fonts_title[i])
               for i, line in enumerate(title_lines)]
    bottoms.append(draw_centered(
        text_y_start + len(title_lines) * spacing + 15,
        update_line, font_update, fill='blue'
    ))
    return max(bottoms)

def _draw_spi_text(draw, plot_data, text_x, text_y, spacing):
    """Draw SPI map title text (6 rows); return the title's ink bottom.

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
        return _draw_centered(draw, text_x, y, text, font, fill)

    return max(
        draw_centered(text_y, title, font_title),
        draw_centered(text_y + spacing, line_spi_en, font_spi_en),
        draw_centered(text_y + spacing * 2, line_spi_id, font_spi_id),
        draw_centered(text_y + spacing * 3, line_skala, font_skala),
        draw_centered(text_y + spacing * 4, line_periode, font_periode),
        draw_centered(text_y + spacing * 5, subtitle_wilayah, font_wilayah),
    )


def _draw_default_text(draw, plot_data, text_x, text_y, spacing):
    """Draw standard map title text (Prakiraan, Analisis, etc.); return the title's ink bottom."""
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
        return _draw_centered(draw, text_x, y, text, font, fill)

    return max(
        draw_centered(text_y, title.upper(), font_title),
        draw_centered(text_y + spacing, subtitle.upper(), font_subtitle),
        draw_centered(text_y + spacing * 2, subtitle_wilayah, font_wilayah),
        draw_centered(text_y + int(spacing * 2.8), subtitle_versi, font_versi, fill='blue'),
    )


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
        title_bottom = _draw_hth_text(draw, {
            'year': year, 'month': month,
            'dasarian_ver': dasarian_ver, 'month_ver': month_ver, 'year_ver': year_ver,
            'nama_wilayah': nama_wilayah,
        }, text_x)
    elif peta == 'Probabilistik':
        title_bottom = _draw_default_text(draw, {
            'peta': peta, 'tipe': tipe, 'skala': skala, 'year': year, 'month': month,
            'dasarian': dasarian, 'dasarian_ver': dasarian_ver,
            'month_ver': month_ver, 'year_ver': year_ver, 'nama_wilayah': nama_wilayah,
        }, text_x=822, text_y=1916, spacing=55)
    elif jenis == 'SPI':
        title_bottom = _draw_spi_text(draw, {
            'peta': peta, 'month': month, 'year': year, 'nama_wilayah': nama_wilayah,
        }, text_x=2940, text_y=172, spacing=60)
    else:
        title_bottom = _draw_default_text(draw, {
            'peta': peta, 'tipe': tipe, 'skala': skala, 'year': year, 'month': month,
            'dasarian': dasarian, 'dasarian_ver': dasarian_ver,
            'month_ver': month_ver, 'year_ver': year_ver, 'nama_wilayah': nama_wilayah,
        }, text_x=2940, text_y=172, spacing=60)
    draw_logo(new_image, _get_template_filename(peta, tipe, skala), title_bottom)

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













