import hashlib
from pathlib import Path
import zipfile

import matplotlib
import pytest
import requests

from Main import static


FONT_HASHES = {
    'regular': '76d04c18ea243f426b7de1f3ad208e927008f961dc5945e5aad352d0dfde8ee8',
    'bold': '788abee4c806d660e8aee46689dd8540cd4bb98da03dcc9d171ce3efd99a9173',
    'medium': '76d04c18ea243f426b7de1f3ad208e927008f961dc5945e5aad352d0dfde8ee8',
}


def test_font_paths_use_packaged_files_without_network(tmp_path, monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('network access attempted while resolving a packaged font')

    monkeypatch.setattr(static, 'CACHE_DIR', str(tmp_path))
    monkeypatch.setattr(requests, 'get', blocked)
    monkeypatch.setattr(static.urllib.request, 'urlopen', blocked)
    monkeypatch.setattr(static.urllib.request, 'urlretrieve', blocked)
    monkeypatch.setattr(static, '_fetch_data_file', blocked)

    for style, expected_hash in FONT_HASHES.items():
        path = Path(static.font_path(style))
        assert path.is_file()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_hash

    assert list(tmp_path.iterdir()) == []
    with pytest.raises(KeyError):
        static.font_path('unknown')


def test_font_path_copies_zip_resources_to_cache_once(tmp_path, monkeypatch):
    package_dir = Path(__file__).resolve().parents[1] / 'Main'
    archive_path = tmp_path / 'package.zip'
    with zipfile.ZipFile(archive_path, 'w') as archive:
        for filename in ('LiberationSans-Regular.ttf', 'LiberationSans-Bold.ttf'):
            source = package_dir / 'assets' / 'fonts' / filename
            archive.write(source, f'Main/assets/fonts/{filename}')

    package_resource = zipfile.Path(archive_path, at='Main/')
    monkeypatch.setattr(static, 'files', lambda package: package_resource)
    cache_dir = tmp_path / 'cache'
    monkeypatch.setattr(static, 'CACHE_DIR', str(cache_dir))

    for style, expected_hash in FONT_HASHES.items():
        if style == 'medium':
            continue
        first_path = Path(static.font_path(style))
        second_path = Path(static.font_path(style))
        assert first_path == second_path
        assert first_path.is_file()
        assert hashlib.sha256(first_path.read_bytes()).hexdigest() == expected_hash

    assert {path.name for path in (cache_dir / 'fonts').iterdir()} == {
        'LiberationSans-Regular.ttf', 'LiberationSans-Bold.ttf'
    }


def test_package_font_registers_once_and_restores_caller_settings(monkeypatch):
    import matplotlib.font_manager as fm

    monkeypatch.setattr(static, '_PACKAGE_FONT_FAMILY', None)
    original_addfont = fm.fontManager.addfont
    added = []

    def counted_addfont(path):
        added.append(path)
        original_addfont(path)

    monkeypatch.setattr(fm.fontManager, 'addfont', counted_addfont)
    with matplotlib.rc_context({'font.family': ['serif'], 'font.style': 'italic'}):
        with static.package_font():
            assert matplotlib.rcParams['font.family'] == ['Liberation Sans']
            assert matplotlib.rcParams['font.style'] == 'normal'
        with static.package_font():
            pass
        # the caller's settings come back, also after a reset between maps
        assert matplotlib.rcParams['font.family'] == ['serif']
        assert matplotlib.rcParams['font.style'] == 'italic'

    assert len(added) == 2


def test_packaged_font_wins_over_system_copy(tmp_path, monkeypatch):
    """A system font of the same family registered earlier must not be picked,
    even when the caller's default style is italic."""
    import os
    import shutil
    import matplotlib.font_manager as fm

    monkeypatch.setattr(fm.fontManager, 'ttflist', list(fm.fontManager.ttflist))
    monkeypatch.setattr(static, '_PACKAGE_FONT_FAMILY', None)
    for style in ('regular', 'bold'):  # stand-in "system" copies, registered first
        copy = tmp_path / Path(static.font_path(style)).name
        shutil.copyfile(static.font_path(style), copy)
        fm.fontManager.addfont(str(copy))
        fm.fontManager.ttflist.insert(0, fm.fontManager.ttflist.pop())

    def same(a, b):
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))

    try:
        with matplotlib.rc_context({'font.style': 'italic'}), static.package_font():
            assert same(fm.findfont(fm.FontProperties()), static.font_path('regular'))
            assert same(fm.findfont(fm.FontProperties(weight='bold')), static.font_path('bold'))
    finally:
        fm.fontManager._findfont_cached.cache_clear()


def test_draw_map_uses_package_font_and_leaves_rcparams(monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace
    from Main import map_creation

    seen = []

    @contextmanager
    def observed_package_font():
        with static.package_font():
            seen.append(list(matplotlib.rcParams['font.family']))
            yield

    monkeypatch.setattr(map_creation, 'package_font', observed_package_font)
    with matplotlib.rc_context({'font.family': ['serif']}):
        for draw, args in (
            (map_creation.draw_map, (SimpleNamespace(columns=[]), 'missing', 'TEST', None, None, ())),
            (map_creation.draw_scatter_map, (SimpleNamespace(columns=[]), 'missing', 'TEST', {}, ())),
        ):
            with pytest.raises(ValueError, match='tidak ditemukan pada DataFrame'):
                draw(*args)
        assert matplotlib.rcParams['font.family'] == ['serif']
    assert seen == [['Liberation Sans'], ['Liberation Sans']]


def test_no_arial_download_references_remain_in_font_code():
    for filename in ('static.py', 'config.py'):
        contents = (Path(__file__).resolve().parents[1] / 'Main' / filename).read_text()
        for forbidden in ('ARIAL', 'ArialMdm', 'arial.zip'):
            assert forbidden not in contents
