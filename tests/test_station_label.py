"""Station name drawn under the BMKG logo from cfg.nama_stasiun."""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from Main.config import cfg
from Main.static import font_path
from Main.template import HEADER_LAYOUT, draw_station_label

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


def test_old_printed_lines_are_wiped():
    # An older cached template with the agency line and a name baked in.
    area = HEADER_LAYOUT[NAME]['area']
    image = _blank()
    ImageDraw.Draw(image).rectangle(area, fill='black')
    out = np.asarray(draw_station_label(image, NAME, ''))
    clean = np.asarray(draw_station_label(_blank(), NAME, ''))
    assert np.array_equal(out, clean)


def test_default_size_kept_for_short_names():
    layout = HEADER_LAYOUT[NAME]
    text = 'STASIUN KLIMATOLOGI PAPUA BARAT'
    out = draw_station_label(_blank(), NAME, text)
    x0, y0, x1, y1 = layout['area']
    # The name's own strip: below the agency line's baseline.
    box = (x0, layout['agency_baseline'] + 2, x1, y1)
    bx0, _, bx1, _ = _dark_box(out, box)
    font = ImageFont.truetype(font_path('bold'), size=layout['name_size'])
    left, _, right, _ = font.getbbox(text)
    assert abs((bx1 - bx0 + 1) - (right - left)) <= 3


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
