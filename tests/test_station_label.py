"""Station name drawn under the BMKG logo from cfg.nama_stasiun."""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from Main.config import cfg
from Main.static import font_path
from Main.template import STATION_LABEL_LAYOUT, draw_station_label

NAME = 'template_ch_bulanan.png'


def _blank():
    return Image.new('RGBA', (3506, 2481), 'white')


def _dark_box(image, box):
    x0, y0, x1, y1 = box
    gray = np.asarray(image.convert('L'))[y0:y1 + 1, x0:x1 + 1]
    ys, xs = np.nonzero(gray < 128)
    return (x0 + xs.min(), y0 + ys.min(), x0 + xs.max(), y0 + ys.max()) if len(xs) else None


def test_input_is_uppercased(monkeypatch):
    monkeypatch.setattr(cfg, 'nama_stasiun', '  Stasiun Meteorologi Sorong ')
    lower = np.asarray(draw_station_label(_blank(), NAME))
    upper = np.asarray(draw_station_label(_blank(), NAME, 'STASIUN METEOROLOGI SORONG'))
    assert np.array_equal(lower, upper)


def test_old_printed_name_is_wiped():
    layout = STATION_LABEL_LAYOUT[NAME]
    image = _blank()
    ImageDraw.Draw(image).rectangle(layout['box'], fill='black')
    out = draw_station_label(image, NAME, '')
    assert _dark_box(out, layout['box']) is None


@pytest.mark.parametrize('name', sorted(STATION_LABEL_LAYOUT))
def test_long_name_fits_inside_its_box(name):
    layout = STATION_LABEL_LAYOUT[name]
    out = draw_station_label(_blank(), name, 'stasiun meteorologi kelas I domine eduard osok sorong')
    x0, y0, x1, y1 = _dark_box(out, layout['box'])
    bx0, by0, bx1, by1 = layout['box']
    assert bx0 < x0 and x1 < bx1 and by0 < y0 and y1 < by1
    assert x1 - x0 <= layout['max_width']


def test_default_size_kept_for_short_names():
    layout = STATION_LABEL_LAYOUT[NAME]
    text = 'STASIUN KLIMATOLOGI PAPUA BARAT'
    out = draw_station_label(_blank(), NAME, text)
    x0, _, x1, _ = _dark_box(out, layout['box'])
    font = ImageFont.truetype(font_path('bold'), size=layout['size'])
    left, _, right, _ = font.getbbox(text)
    assert abs((x1 - x0 + 1) - (right - left)) <= 3


def test_unknown_template_untouched():
    image = _blank()
    ImageDraw.Draw(image).rectangle((0, 0, 50, 50), fill='black')
    before = np.asarray(image).copy()
    assert np.array_equal(np.asarray(draw_station_label(image, 'bias.png', 'X')), before)


@pytest.mark.parametrize('text', ['BINTUNI KLIMATOLOGI EDUARD GEOFISIKA', 'PAPUA BARAT DAYA', 'W' * 60, ''])
@pytest.mark.parametrize('max_width', [-1, 0, 150, 541, 777, 2000])
def test_scaled_font_is_largest_size_that_fits(text, max_width):
    from Main.template import _get_scaled_font
    path = font_path('bold')

    def width(size):
        left, _, right, _ = ImageFont.truetype(path, size=size).getbbox(text)
        return right - left

    fits = [s for s in range(12, 41) if width(s) <= max_width]
    expected = max(fits) if fits else 12
    if text == '':
        expected = 40
    assert _get_scaled_font(text, path, max_width, min_size=12, max_size=40).size == expected
