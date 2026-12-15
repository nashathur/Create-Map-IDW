"""Placement checks for the BMKG logo drawn between the title and the header block."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from Main import template as T
from Main.template import HEADER_LAYOUT, LOGO_RANGE, draw_logo, layout_header, layout_logo

DEFAULT = "Stasiun Klimatologi Papua Barat"
MEDIUM = "Stasiun Meteorologi Kelas I Rendani Manokwari"
LONG = "Stasiun Meteorologi Maritim Kelas II Domine Eduard Osok Sorong Papua Barat Daya"
NAMES = [DEFAULT, MEDIUM, LONG, ""]
MIN_GAP = 24  # smallest gap to the title or the block that still reads as separate

BASE = dict(tipe='Curah Hujan', skala='Bulanan', year=2026, month=1, dasarian=1,
            dasarian_ver=1, month_ver=12, year_ver=2025, nama_wilayah='Provinsi Papua Barat')


def _blank():
    return Image.new("RGBA", (3506, 2481), "white")


def _ink_rows(image):
    ink = (np.asarray(image.convert("RGB")) < 250).any(axis=2)
    return np.where(ink.any(axis=1))[0]


# Every title drawn on each template, as overlay_image draws it.
TITLES = [
    ('template_ch_bulanan.png', T._draw_default_text, (dict(BASE, peta='Prakiraan'), 2940, 172, 60)),
    ('template_ch_bulanan.png', T._draw_default_text, (dict(BASE, peta='Analisis'), 2940, 172, 60)),
    ('template_ch_das.png', T._draw_default_text, (dict(BASE, peta='Prakiraan', skala='Dasarian'), 2940, 172, 60)),
    ('template_sh.png', T._draw_default_text, (dict(BASE, peta='Prakiraan', tipe='Sifat Hujan'), 2940, 172, 60)),
    ('template_verifikasi.png', T._draw_default_text, (dict(BASE, peta='Verifikasi'), 2940, 172, 60)),
    ('template_probabilistik.png', T._draw_default_text, (dict(BASE, peta='Probabilistik'), 822, 1916, 55)),
    ('template_spi.png', None, (dict(BASE, peta='Prakiraan'), 2940, 172, 60)),
    ('template_hth.png', None, (dict(BASE), 2950)),
]
TITLE_IDS = [f"{t}-{args[0].get('peta', 'HTH')}" for t, _, args in TITLES]


def _render_title(monkeypatch, template, draw_title, args):
    if draw_title is not None:
        image = _blank()
        return image, draw_title(ImageDraw.Draw(image), *args)

    plot_data = args[0]
    peta = 'HTH' if template == 'template_hth.png' else plot_data['peta']
    captured = {}
    monkeypatch.setattr(T, 'image_template', lambda: _blank())
    monkeypatch.setattr(T, 'show_in_notebook', lambda image: None)

    def capture_title_bottom(image, template_filename, title_bottom, name=None):
        captured['title_bottom'] = title_bottom
        return image

    monkeypatch.setattr(T, 'draw_logo', capture_title_bottom)
    map_data = {
        'peta': peta, 'tipe': 'SPI' if peta != 'HTH' else 'Curah Hujan',
        'skala': 'Bulanan', 'year': 2026, 'month': 1,
        'jenis': 'SPI' if peta != 'HTH' else 'HTH', 'dasarian': 1,
        'dasarian_ver': 1, 'month_ver': 12, 'year_ver': 2025,
        'province_data': None, 'kabupaten_data': None,
        'nama_wilayah': 'Provinsi Papua Barat', 'value': peta,
        'file_name': 'plot.png', 'image': Image.new('RGBA', (1, 1), (0, 0, 0, 0)),
    }
    result = T.overlay_image(map_data)
    return result['image'], captured['title_bottom']


@pytest.mark.parametrize("template, draw_title, args", TITLES, ids=TITLE_IDS)
def test_title_functions_return_their_ink_bottom(monkeypatch, template, draw_title, args):
    image, bottom = _render_title(monkeypatch, template, draw_title, args)
    last_ink = _ink_rows(image).max()
    assert last_ink < bottom <= last_ink + 2
    image.close()


@pytest.mark.parametrize("template, draw_title, args", TITLES, ids=TITLE_IDS)
@pytest.mark.parametrize("name", NAMES)
def test_logo_sits_centred_between_title_and_block(monkeypatch, template, draw_title, args, name):
    image, title_bottom = _render_title(monkeypatch, template, draw_title, args)
    image.close()
    block_top = layout_header(template, name)[0]["bbox"][1]
    left, top, right, bottom = layout_logo(template, title_bottom, name)
    base = HEADER_LAYOUT[template]["logo_height"]
    assert round(base * (1 - LOGO_RANGE)) <= bottom - top <= round(base * (1 + LOGO_RANGE))
    above, below = top - title_bottom, block_top - bottom
    assert min(above, below) >= MIN_GAP
    assert abs(above - below) <= 1
    assert abs((left + right) / 2 - HEADER_LAYOUT[template]["x"]) <= 1


@pytest.mark.parametrize("template", tuple(HEADER_LAYOUT))
def test_logo_shrinks_for_a_three_line_block_and_grows_for_a_short_title(template):
    tall_title, short_title = (2100, 1950) if 'probabilistik' in template else (400, 200)
    one = layout_logo(template, tall_title, DEFAULT)
    three = layout_logo(template, tall_title, LONG)
    roomy = layout_logo(template, short_title, DEFAULT)
    height = lambda box: box[3] - box[1]
    assert height(three) <= height(one) <= height(roomy)
    assert height(roomy) == round(HEADER_LAYOUT[template]["logo_height"] * (1 + LOGO_RANGE))


@pytest.mark.parametrize("template", tuple(HEADER_LAYOUT))
def test_draw_logo_only_draws_inside_its_box(template):
    title_bottom = 1950 if 'probabilistik' in template else 300
    image = draw_logo(_blank(), template, title_bottom, LONG)
    left, top, right, bottom = layout_logo(template, title_bottom, LONG)
    ink = (np.asarray(image.convert("RGB")) < 250).any(axis=2)
    assert ink[top:bottom, left:right].any()
    ink[top:bottom, left:right] = False
    assert not ink.any()


@pytest.mark.parametrize("template", [None, "bias.png", "missing.png"])
def test_unknown_template_gets_no_logo(template):
    image = _blank()
    before = np.asarray(image).copy()
    assert layout_logo(template, 300, DEFAULT) is None
    assert np.array_equal(np.asarray(draw_logo(image, template, 300, DEFAULT)), before)
