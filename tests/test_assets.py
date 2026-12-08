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


# The seven templates differ from the release copies since D3 (agency line and BMKG
# logo erased; template.draw_station_label and template.draw_logo draw them); the rest match.
ASSET_HASHES = {
    'template_ch_bulanan.png': '2d7ddb7a65e97d22ca927b977490bd7fe99181868f3dae52c0f6727c0d33e6a4',
    'template_ch_das.png': 'fb722f6da0ed69dab7380e1d095c721b1bc8278d5afe2217f401eb4df7ab583a',
    'template_sh.png': '9fd59d87e43b8afe8de12a96c89f2cea0f86feaa334a04628b8c54db1faccb1b',
    'template_verifikasi.png': '6f68fa59916d96eeb9bb816124dd0b1db08120efc511c4af07d9b49f7793cc68',
    'template_probabilistik.png': '984987423cb04353c414ad5e5514bff7978bb15d306b1a48cdacb6490d8d484b',
    'template_hth.png': '42b6c84e6ba2a3c8719a8a48d1195329c63161587bdd98ba430a6da150023e3f',
    'template_spi.png': 'd274556db51fa09199a6fe3c688b00acf4eb9d8dd17e4860ec5d7d91f7130d3d',
    'template_doc.docx': '908b21a091a173cf5677ef7370f6c8df87234e0796f10e40694860a0559b4880',
    'DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx': '51581f7181c4e444fff3c3c0eb6187f7922878bd9258fc82c15b247ef409e022',
    'idkab_v2_index.json': '921605942a4b14f6e96dbc7b62be03e62eb5fc3e3a4d5b1074e8e69f6962108f',
    'region_aliases.json': '01a3388ac6a20ca4562d64b03cbfb36ffde3f00b0f50b7da5e5f75a5cdcc991c',
}

# Wikimedia Commons "Logo BMKG (2010).png" (public domain), byte-exact.
LOGO_HASHES = {
    'logo_bmkg.png': '559be557a0867f01ebf3d7edc308c7dae864f640f1bca32b2ff7f9fa7e9be5e4',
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
        expected_assets = ASSET_HASHES | FONT_HASHES | LOGO_HASHES
        assert set(wheel_assets) == set(expected_assets)
        assert set(sdist_assets) == set(expected_assets)
        assert {f'Main/assets/fonts/{name}' for name in FONT_HASHES} <= wheel_names
        assert {f'Main/assets/logo/{name}' for name in LOGO_HASHES} <= wheel_names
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
assert template._logo().size == (242, 300)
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
