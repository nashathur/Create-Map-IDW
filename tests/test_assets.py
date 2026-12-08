import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import zipfile

import pandas as pd
import pytest

from Main.config import cfg
from Main.static import PACKAGED_ASSETS, asset_file


ASSET_HASHES = {
    'template_ch_bulanan.png': '90c9026d44822df7bf98cdca1e90053be21c03ec9bc840e5b73106e6354116af',
    'template_ch_das.png': '88e2ea7f84cd5a5d3d587d3ff8d3963d13d4f21220eca7249245e05859e81902',
    'template_sh.png': 'b9e9004fa25b337f5c3972b9a37f03f2d8bbb1d595c1962adb4122e80b32cd04',
    'template_verifikasi.png': 'e66893abf953351fb77063f6788fef5964beb2dbd3f9679e0d476fe1bdaa529b',
    'template_probabilistik.png': '1fd6388b174656e90cb6662e565da0209f6767f2937055486291261cdd666fd0',
    'template_hth.png': 'e15c02e3d30d9620d0422eaf4bf94f642082de806b175719f3da37901a55f7c1',
    'template_spi.png': 'a6d127f4c7b7803fe9f6406ad109c88882426566f8f2c5e04c920cdda0a885b6',
    'template_doc.docx': '908b21a091a173cf5677ef7370f6c8df87234e0796f10e40694860a0559b4880',
    'DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx': '51581f7181c4e444fff3c3c0eb6187f7922878bd9258fc82c15b247ef409e022',
    'idkab_v2_index.json': '921605942a4b14f6e96dbc7b62be03e62eb5fc3e3a4d5b1074e8e69f6962108f',
    'region_aliases.json': '01a3388ac6a20ca4562d64b03cbfb36ffde3f00b0f50b7da5e5f75a5cdcc991c',
}

FONT_HASHES = {
    'LiberationSans-Regular.ttf': '76d04c18ea243f426b7de1f3ad208e927008f961dc5945e5aad352d0dfde8ee8',
    'LiberationSans-Bold.ttf': '788abee4c806d660e8aee46689dd8540cd4bb98da03dcc9d171ce3efd99a9173',
    'LICENSE': '93fed46019c38bbe566b479d22148e2e8a1e85ada614accb0211c37b2c61c19b',
}


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_packaged_assets_open_and_match_release_hashes():
    assert PACKAGED_ASSETS == frozenset(ASSET_HASHES)
    for name, expected in ASSET_HASHES.items():
        with asset_file(name) as path:
            assert Path(path).is_file()
            assert _sha256(path) == expected


@pytest.mark.parametrize('map_args', [
    ('Prakiraan', 'Curah Hujan', 'Bulanan'),
    ('Prakiraan', 'Sifat Hujan', 'Bulanan'),
    ('Prakiraan', 'Curah Hujan', 'Dasarian'),
    ('Prakiraan', 'Sifat Hujan', 'Dasarian'),
    ('Prakiraan', 'SPI', 'Bulanan'),
    ('Analisis', 'Curah Hujan', 'Bulanan'),
    ('Probabilistik', 'Curah Hujan', 'Bulanan'),
    ('Verifikasi', 'Curah Hujan', 'Bulanan'),
    ('Normal', 'Curah Hujan', 'Bulanan'),
    ('HTH', 'Curah Hujan', 'Dasarian'),
    ('Bias', 'Curah Hujan', 'Bulanan'),
])
def test_required_downloads_skip_packaged_assets(map_args, tmp_path, monkeypatch):
    from Main import static

    calls = []
    monkeypatch.setattr(static, 'CACHE_DIR', str(tmp_path))
    monkeypatch.setattr(static.urllib.request, 'urlretrieve', lambda url, path: calls.append(Path(path).name))
    monkeypatch.setattr(cfg, 'png_only', False)
    monkeypatch.setattr(cfg, 'hgt', True)
    monkeypatch.setattr(cfg, 'create_word', True)

    static.download_required_files(*map_args)

    assert not PACKAGED_ASSETS.intersection(calls)


def test_download_static_files_skips_packaged_assets(tmp_path, monkeypatch):
    from Main import static

    calls = []
    monkeypatch.setattr(static, 'CACHE_DIR', str(tmp_path))
    monkeypatch.setattr(static.urllib.request, 'urlretrieve', lambda url, path: calls.append(Path(path).name))

    static.download_static_files()

    assert not PACKAGED_ASSETS.intersection(calls)


def test_redownload_packaged_asset_fails_without_network(monkeypatch):
    from Main import static

    def unexpected(*args, **kwargs):
        pytest.fail('network access attempted for packaged asset')

    monkeypatch.setattr(static.urllib.request, 'urlretrieve', unexpected)
    with pytest.raises(FileNotFoundError, match='included with the create-map-idw package'):
        static.redownload('template_sh.png')


def test_bias_template_remains_unpackaged():
    from Main.template import image_template

    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(cfg, 'peta', 'Bias')
        with pytest.raises(FileNotFoundError, match='No download URL configured for bias.png'):
            image_template()
    finally:
        monkeypatch.undo()


def test_sdist_and_wheel_install_load_assets_offline(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    dist = tmp_path / 'dist'
    dist.mkdir()
    build_dir = repo / 'build'
    egg_infos_before = set(repo.glob('*.egg-info'))
    build_existed = build_dir.exists()
    try:
        subprocess.run(
            [sys.executable, '-m', 'build', '--no-isolation', '--outdir', str(dist), str(repo)],
            check=True, cwd=tmp_path,
        )
        wheel = next(dist.glob('*.whl'))
        sdist = next(dist.glob('*.tar.gz'))
        with zipfile.ZipFile(wheel) as archive:
            wheel_assets = {Path(name).name: archive.read(name) for name in archive.namelist()
                            if '/assets/' in name}
            wheel_names = set(archive.namelist())
        with tarfile.open(sdist, 'r:gz') as archive:
            sdist_assets = {Path(member.name).name: archive.extractfile(member).read()
                            for member in archive.getmembers()
                            if member.isfile() and '/Main/assets/' in member.name}
            sdist_names = {member.name.replace('\\', '/') for member in archive.getmembers() if member.isfile()}
        expected_assets = ASSET_HASHES | FONT_HASHES
        assert set(wheel_assets) == set(expected_assets)
        assert set(sdist_assets) == set(expected_assets)
        assert {f'Main/assets/fonts/{name}' for name in FONT_HASHES} <= wheel_names
        assert all(any(name.endswith(f'/Main/assets/fonts/{font}') for name in sdist_names)
                   for font in FONT_HASHES)
        assert {'idkab_v2_index.json', 'region_aliases.json'} <= set(wheel_assets)
        assert {'idkab_v2_index.json', 'region_aliases.json'} <= set(sdist_assets)
        assert {name: hashlib.sha256(data).hexdigest() for name, data in wheel_assets.items()} == expected_assets
        assert {name: hashlib.sha256(data).hexdigest() for name, data in sdist_assets.items()} == expected_assets

        # The child asserts Main is imported from the venv, which holds even when the
        # parent env has an editable install (venv site-packages come first).
        venv = tmp_path / 'venv'
        # Conda's ensurepip bootstrap is unavailable; the fresh venv sees work's pip
        # through system-site-packages and pip still installs into the venv prefix.
        subprocess.run([sys.executable, '-m', 'venv', '--system-site-packages', '--without-pip', str(venv)],
                       check=True)
        venv_python = venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        subprocess.run([str(venv_python), '-m', 'pip', 'install', '--no-deps', '--no-index', str(wheel)],
                       check=True, cwd=tmp_path)
        cache = tmp_path / 'empty-cache'
        cache.mkdir()
        script = r'''
import pathlib, socket, sys
def blocked(*args, **kwargs): raise AssertionError("network access attempted")
socket.socket.connect = blocked
socket.create_connection = blocked
import pandas as pd
from docxtpl import DocxTemplate
from PIL import Image
from Main.static import PACKAGED_ASSETS, asset_file
from Main.utils import load_image_to_memory
from Main import template
from Main import word
package = pathlib.Path(__import__("Main").__file__).resolve()
package.relative_to(pathlib.Path(sys.prefix).resolve())
for name in sorted(n for n in PACKAGED_ASSETS if n.endswith(".png")):
    with asset_file(name) as path:
        image = load_image_to_memory(path)
        assert image.size == (3506, 2481)
        image.close()
with asset_file("DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx") as path:
    assert not pd.read_excel(path).empty
with asset_file("template_doc.docx") as path:
    import io
    with open(path, "rb") as f:
        template_bytes = io.BytesIO(f.read())
doc = DocxTemplate(template_bytes)
doc.init_docx()
assert doc.get_docx() is not None
import hashlib
from Main.static import font_path
font_hashes = {"regular": "76d04c18ea243f426b7de1f3ad208e927008f961dc5945e5aad352d0dfde8ee8",
               "bold": "788abee4c806d660e8aee46689dd8540cd4bb98da03dcc9d171ce3efd99a9173"}
for style, digest in font_hashes.items():
    font = pathlib.Path(font_path(style)).resolve()
    font.relative_to(pathlib.Path(sys.prefix).resolve())
    assert hashlib.sha256(font.read_bytes()).hexdigest() == digest
assert list(pathlib.Path(__import__("os").environ["CREATE_MAP_IDW_CACHE_DIR"]).iterdir()) == []
'''
        env = os.environ.copy()
        env['CREATE_MAP_IDW_CACHE_DIR'] = str(cache)
        subprocess.run([str(venv_python), '-c', script], check=True, cwd=tmp_path, env=env)
    finally:
        if not build_existed and build_dir.exists():
            shutil.rmtree(build_dir)
        for egg_info in set(repo.glob('*.egg-info')) - egg_infos_before:
            shutil.rmtree(egg_info)
