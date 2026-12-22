"""A failed log never stops a run or erases the history; CSVs saved by Indonesian Excel load."""

import base64

import pandas as pd
import pytest
import requests

from Main import logger, processors, utils
from Main.config import cfg


class _Response:
    def __init__(self, status_code, content=''):
        self.status_code = status_code
        self._content = content

    def json(self):
        return {'sha': 'old', 'content': base64.b64encode(self._content.encode()).decode()}


@pytest.fixture
def log(monkeypatch):
    """Run log_execution against fake GitHub answers; return the list of PUT calls."""
    monkeypatch.setattr(logger, '_get_token', lambda: 'token')
    for name, value in dict(skip_logging=False, wilayah='Papua Barat', peta='P', tipe='T', skala='S').items():
        monkeypatch.setattr(cfg, name, value)

    def run(get, put=_Response(200)):
        sent = []

        def answer(value, kwargs):
            assert kwargs['timeout']
            if isinstance(value, Exception):
                raise value
            return value
        monkeypatch.setattr(logger.requests, 'get', lambda *a, **k: answer(get, k))
        monkeypatch.setattr(logger.requests, 'put', lambda *a, **k: sent.append(k) or answer(put, k))
        logger.log_execution(cfg, 'x.png', 1)
        return sent
    return run


@pytest.mark.parametrize('get, put, puts', [
    (requests.ConnectionError('offline'), _Response(200), 0),
    (requests.Timeout('slow'), _Response(200), 0),
    (_Response(403), _Response(200), 0),            # rate limit: not "the file is missing"
    (_Response(200, ''), _Response(200), 0),        # above 1 MB GitHub leaves the content out
    (_Response(200, 'a,b\n'), _Response(409), 1),   # someone else logged in between
])
def test_failed_log_warns_and_never_raises(log, capsys, get, put, puts):
    assert len(log(get, put)) == puts
    assert capsys.readouterr().out.count('WARN create_map LOG_SKIPPED') == 1


def test_log_warning_never_shows_the_token(log, capsys):
    log(requests.exceptions.InvalidHeader("bad header: 'Bearer secret'"))
    assert 'secret' not in capsys.readouterr().out


def test_log_starts_a_new_file_only_on_404(log, capsys):
    sent = log(_Response(404))
    assert base64.b64decode(sent[0]['json']['content']).decode().startswith('timestamp,')
    assert 'WARN' not in capsys.readouterr().out


@pytest.mark.parametrize('text', [
    'LON,LAT,VAL\n131.25,-0.85,120.5\n132,-1,80\n',
    'LON;LAT;VAL\n131.25;-0.85;120.5\n132;-1;80\n',
    'LON;LAT;VAL\r\n131,25;-0,85;120,5\r\n132;-1;80\r\n',
    '\ufeffBUJUR;LINTANG;NILAI\n"131,25";"-0,85";"120,5"\n132;-1;80\n',
    'LON\tLAT\tVAL\n131,25\t-0,85\t120,5\n132\t-1\t80\n',
])
def test_csv_separator_and_decimal_mark(monkeypatch, tmp_path, text):
    path = tmp_path / 'data.csv'
    path.write_bytes(text.encode('utf-8'))
    expected = pd.DataFrame({'LON': [131.25, 132.0], 'LAT': [-0.85, -1.0], 'VAL': [120.5, 80.0]})
    for role, load in (('file_prakiraan', utils.load_prakiraan), ('file_analisis', utils.load_analisis)):
        monkeypatch.setattr(cfg, role, str(path))
        utils.clear_data_cache()
        pd.testing.assert_frame_equal(load(), expected)
    utils.clear_data_cache()


@pytest.mark.parametrize('text, expected', [
    ('LON,LAT,VAL,"Catatan;A;B;C;D"\n131.25,-0.85,1,x\n', (',', '.')),             # ';' only inside quotes
    ('LON;LAT;VAL\n' + '131;-1;80\n' * 60 + '132;-1;120,5\n', (';', ',')),        # first decimal is late
    ('LON;LAT;KODE\n131.25;-0.85;1,2\n132.25;-0.95;x\n', (';', '.')),             # stray '1,2' in a text column
])
def test_csv_format_edge_cases(tmp_path, text, expected):
    path = tmp_path / 'data.csv'
    path.write_text(text, encoding='utf-8')
    fmt = utils.csv_format(path)
    assert (fmt['sep'], fmt['decimal']) == expected


def test_hth_decimal_commas_keep_their_stations(monkeypatch, tmp_path):
    path = tmp_path / 'HTH.csv'
    path.write_text('POS;LON;LAT;INDEKS_HTH\nPrafi, SP 1;133,82;-0,87;2\n', encoding='utf-8')
    monkeypatch.setattr(cfg, 'file_hth', str(path))
    df = processors.load_hth()
    assert df[['POS', 'LON', 'LAT', 'INDEKS_HTH']].values.tolist() == [['Prafi, SP 1', 133.82, -0.87, 2]]


@pytest.mark.parametrize('png_only, dpi', [(True, 200), (False, 100)])
def test_probabilistik_png_only_keeps_full_resolution(monkeypatch, png_only, dpi):
    keys = ['b50', 'b100', 'b150', 'a50', 'a100', 'a150']
    drawn = []

    def draw_map(df, value, jenis, color, levels, info, decorate=None, dpi=200):
        drawn.append((value, dpi))
        return dict.fromkeys(('peta', 'tipe', 'skala', 'jenis', 'year', 'month', 'dasarian', 'year_ver',
                              'month_ver', 'dasarian_ver', 'nama_wilayah'))
    monkeypatch.setattr(processors, 'draw_map', draw_map)
    monkeypatch.setattr(processors, '_info', lambda: ())
    monkeypatch.setattr(processors, 'load_prakiraan', lambda: pd.DataFrame(columns=keys))
    monkeypatch.setattr(cfg, 'png_only', png_only)
    processors.get_pch_prob()
    assert drawn == [(key, dpi) for key in keys]


def test_archived_code_still_imports():
    from Main import get_visual_interpretation, unused
    assert get_visual_interpretation is unused.get_visual_interpretation
    assert unused.categorize_ch(150) == 2 and unused.categorize_index(150) == 4


@pytest.mark.parametrize('name', ['template_ch_bulanan.png', 'template_ch_das.png'])
def test_rain_colours_are_the_legend_colours(name):
    from PIL import Image
    from Main.static import asset_file
    with asset_file(name) as path, Image.open(path) as image:
        legend = {'#%02x%02x%02x' % rgb for _, rgb in image.convert('RGB').getcolors(maxcolors=2**24)}
    assert set(processors.CH_COLORS) <= legend
