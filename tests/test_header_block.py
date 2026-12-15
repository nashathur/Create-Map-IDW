"""Layout and draw checks for the combined agency and station header."""

import numpy as np
import pytest
from PIL import Image, ImageFont

from Main.static import asset_file, font_path
from Main.template import (
    HEADER_LAYOUT,
    NAME_MIN,
    _AGENCY_TEXT,
    draw_station_label,
    header_slots,
    layout_header,
)


DEFAULT = "Stasiun Klimatologi Papua Barat"
MEDIUM = "Stasiun Meteorologi Kelas I Rendani Manokwari"
LONG = "Stasiun Meteorologi Maritim Kelas II Domine Eduard Osok Sorong Papua Barat Daya"
SYNTHETIC = " ".join([LONG] * 3)
TEMPLATES = tuple(HEADER_LAYOUT)
NAME_FLOOR = 24  # readable floor the long Sorong name must reach on every template


def _width(text, size):
    font = ImageFont.truetype(font_path("bold"), size=size)
    left, _, right, _ = font.getbbox(text)
    return right - left


def _name_lines(lines):
    return [line for line in lines if line["text"] != _AGENCY_TEXT]


@pytest.mark.parametrize("template", TEMPLATES)
def test_short_and_long_name_line_counts_and_short_geometry(template):
    layout = HEADER_LAYOUT[template]
    short = layout_header(template, DEFAULT)
    assert [line["text"] for line in short] == [_AGENCY_TEXT, DEFAULT.upper()]
    assert [line["size"] for line in short] == [layout["agency_size"], layout["name_size"]]
    assert [line["baseline"] for line in short] == [layout["agency_baseline"], layout["name_baseline"]]

    long = layout_header(template, LONG)
    assert len(long) == 3
    assert len(_name_lines(long)) == 2


@pytest.mark.parametrize("template", TEMPLATES)
def test_long_name_uses_most_even_split_and_readable_floor(template):
    layout = HEADER_LAYOUT[template]
    lines = _name_lines(layout_header(template, LONG))
    assert len(lines) == 2
    size = lines[0]["size"]
    chosen_width = max(_width(line["text"], layout["name_size"]) for line in lines)
    words = LONG.upper().split()
    all_widths = [
        max(_width(" ".join(words[:i]), layout["name_size"]),
            _width(" ".join(words[i:]), layout["name_size"]))
        for i in range(1, len(words))
    ]
    assert chosen_width <= min(all_widths)
    assert size >= NAME_FLOOR

    synthetic = layout_header(template, SYNTHETIC)
    assert len(_name_lines(synthetic)) <= 2
    assert _name_lines(synthetic)[0]["size"] >= NAME_MIN


@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("name", [MEDIUM, LONG, SYNTHETIC, "Stasiun Klimatologi Papua Barat Daya Sorong"])
def test_name_never_smaller_than_one_shrunk_line(template, name):
    layout = HEADER_LAYOUT[template]
    x0, _, x1, _ = layout["area"]
    usable = 2 * min(layout["x"] - x0, x1 - layout["x"])
    one_line = max((s for s in range(NAME_MIN, layout["name_size"] + 1)
                    if _width(name.upper(), s) <= usable), default=None)
    names = _name_lines(layout_header(template, name))
    if one_line is None:
        return
    assert names[0]["size"] >= one_line
    if names[0]["size"] == one_line:
        assert len(names) == 1


@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("name", ["", "   "])
def test_empty_name_keeps_only_agency_at_measured_geometry(template, name):
    layout = HEADER_LAYOUT[template]
    lines = layout_header(template, name)
    assert len(lines) == 1
    assert lines[0]["text"] == _AGENCY_TEXT
    assert lines[0]["size"] == layout["agency_size"]
    assert lines[0]["baseline"] == layout["agency_baseline"]


@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("name", [DEFAULT, MEDIUM, LONG, "", "Stasiun Geofisika Quarry Jaya (Q, J)"])
def test_every_ink_box_is_contained_and_lines_do_not_overlap(template, name):
    area = HEADER_LAYOUT[template]["area"]
    lines = layout_header(template, name)
    for line in lines:
        x0, y0, x1, y1 = line["bbox"]
        assert area[0] <= x0 <= x1 <= area[2]
        assert area[1] <= y0 <= y1 <= area[3]
    for first, second in zip(lines, lines[1:]):
        a, b = first["bbox"], second["bbox"]
        assert a[3] <= b[1] or b[3] <= a[1]


@pytest.mark.parametrize("template", TEMPLATES)
def test_packaged_template_area_is_white_after_erase(template):
    area = HEADER_LAYOUT[template]["area"]
    with asset_file(template) as path:
        image = Image.open(path).convert("RGB")
    pixels = np.asarray(image)[area[1]:area[3] + 1, area[0]:area[2] + 1]
    assert np.all(pixels >= 250)


@pytest.mark.parametrize("template", TEMPLATES)
def test_lines_sit_on_the_predefined_slots(template):
    slots = header_slots(template)
    short = layout_header(template, DEFAULT)
    assert tuple(line["baseline"] for line in short) == slots["two"]
    for name in (MEDIUM, LONG):
        lines = layout_header(template, name)
        expected = slots["three"] if len(lines) == 3 else slots["two"]
        assert tuple(line["baseline"] for line in lines) == expected
        if len(lines) == 3:
            assert lines[1]["size"] <= slots["three_size"]


@pytest.mark.parametrize("template", TEMPLATES)
def test_three_line_slots_fit_the_area(template):
    # Every slot drawn at its size with descenders stays inside the area.
    slots = header_slots(template)
    layout = HEADER_LAYOUT[template]
    texts = ["BADAN METEOROLOGI KLIMATOLOGI DAN GEOFISIKA", "QJ,() HQ", "QJ,() HQ"]
    sizes = [layout["agency_size"], slots["three_size"], slots["three_size"]]
    from Main.template import _header_line
    lines = [_header_line(t, s, layout["x"], b) for t, s, b in zip(texts, sizes, slots["three"])]
    area = layout["area"]
    for line in lines:
        assert area[1] <= line["bbox"][1] and line["bbox"][3] <= area[3]
    for first, second in zip(lines, lines[1:]):
        assert first["bbox"][3] <= second["bbox"][1]


@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("name", [LONG, SYNTHETIC, "W" * 100 + " " + "W" * 100, "W" * 300])
def test_draw_station_label_only_draws_inside_area(template, name):
    # Names too long even at NAME_MIN are clipped to the area, never drawn past it.
    area = HEADER_LAYOUT[template]["area"]
    blank = Image.new("RGBA", (3506, 2481), "white")
    drawn = draw_station_label(blank, template, name)
    pixels = np.asarray(drawn.convert("RGB"))
    ink = (pixels < 250).any(axis=2)
    outside = np.ones(ink.shape, dtype=bool)
    outside[area[1]:area[3] + 1, area[0]:area[2] + 1] = False
    assert not ink[outside].any()


def test_unknown_template_has_no_layout():
    assert layout_header("missing.png", LONG) == []

