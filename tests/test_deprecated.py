"""The old drawer names still work, warn once, and delegate to the new ones."""
import warnings

import pytest

import Main.map_creation as M


@pytest.mark.parametrize("old, new", [("create_map", "draw_map"),
                                      ("create_scatter_map", "draw_scatter_map")])
def test_old_name_warns_once_and_delegates(monkeypatch, old, new):
    calls = []
    sentinel = object()

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        return sentinel

    monkeypatch.setattr(M, new, fake)  # the wrapper looks the new name up at call time
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        result = getattr(M, old)(1, 2, x=3)
    dep = [x for x in w if issubclass(x.category, DeprecationWarning)]
    assert len(dep) == 1
    assert new in str(dep[0].message)
    assert dep[0].filename == __file__  # stacklevel=2 points at the caller
    assert result is sentinel
    assert calls == [((1, 2), {"x": 3})]


def test_new_names_exported_from_root():
    from Main import draw_map, draw_scatter_map
    assert draw_map is M.draw_map
    assert draw_scatter_map is M.draw_scatter_map
