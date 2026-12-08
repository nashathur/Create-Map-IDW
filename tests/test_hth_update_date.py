"""HTH 'Update' line: the day after the version dasarian ends (user, 2026-12-09)."""
import pytest

from Main.utils import dasarian_update_date


@pytest.mark.parametrize("dasarian, month, year, expected", [
    (1, 1, 2026, "11 Januari 2026"),
    (2, 1, 2026, "21 Januari 2026"),
    (3, 1, 2026, "1 Februari 2026"),
    (3, 11, 2026, "1 Desember 2026"),
    (3, 12, 2026, "1 Januari 2027"),
    (2, 12, 2026, "21 Desember 2026"),
])
def test_update_date(dasarian, month, year, expected):
    assert dasarian_update_date(dasarian, month, year) == expected
