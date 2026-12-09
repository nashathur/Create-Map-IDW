import base64
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import warnings

import geopandas as gpd
import pytest
from shapely import force_2d

from Main.config import cfg
from Main import static


LOCAL_DATA = Path(os.environ.get("CREATE_MAP_IDW_TEST_DATA",
                                r"D:\Create-Map-IDW\_localrun\assets\data_v2_local"))
needs_local_data = pytest.mark.skipif(not LOCAL_DATA.is_dir(),
                                      reason="local data-v2 folder unavailable (CREATE_MAP_IDW_TEST_DATA)")
OLD_NATIONAL = Path(r"C:\Users\thurs\.create_map_idw\static_data\idkab.feather")


def _basemap_title(parts, monkeypatch):
    selection = static.RegionSelection((), parts, ())
    boundaries = gpd.GeoDataFrame(
        {'src_order': [], 'KABUPATEN': [], 'PROVINSI': [], 'PULAU': []},
        geometry=gpd.GeoSeries([], crs='EPSG:4326'), crs='EPSG:4326')
    with monkeypatch.context() as patcher:
        patcher.setattr(static, 'resolve_region', lambda *args: selection)
        patcher.setattr(static, 'resolve_legacy', lambda *args: selection)
        patcher.setattr(static, 'load_idkab', lambda keys: boundaries)
        patcher.setattr(static, '_index', lambda: {'source_index_name': None})
        return static.load_basemap(('fields', (), ()), include_others=False)['nama_wilayah']


@pytest.fixture(autouse=True)
def reset_region_state(monkeypatch, tmp_path):
    static.clear_basemap_cache()
    static._idkab_cache.clear()
    static._grey_cache = None
    static._hgt_cache = None
    static._verified_paths.clear()
    static._index_cache = None
    static._aliases_cache = None
    static.download_stats.update(files=0, bytes=0)
    static._legacy_warning_emitted = False
    monkeypatch.setattr(static, 'CACHE_DIR', str(tmp_path))
    monkeypatch.setenv('CREATE_MAP_IDW_DATA_BASE', str(LOCAL_DATA))
    monkeypatch.setattr(cfg, 'png_only', True)
    monkeypatch.setattr(cfg, 'wilayah', None)
    monkeypatch.setattr(cfg, 'provinsi', None)
    monkeypatch.setattr(cfg, 'kabupaten', None)
    yield
    static.clear_basemap_cache()
    static._idkab_cache.clear()
    static._grey_cache = None
    static._hgt_cache = None
    static._verified_paths.clear()


@pytest.mark.parametrize(('value', 'expected'), [
    ('Kab.Sorong', 'sorong'), ('Fak-Fak', 'fak fak'),
    ('KABUPATEN Raja  Ampat', 'raja ampat'), ('Kota Sorong', 'kota sorong'),
    ('Sorong', 'sorong'), ('kab', 'kab'),
])
def test_clean_name_rules(value, expected):
    assert static.clean_name(value) == expected


def test_kota_prefix_is_kept_and_names_select_distinct_districts():
    kota = static.resolve_region(None, 'Kota Sorong')
    sorong = static.resolve_region(None, 'Sorong')
    assert kota.src_orders != sorong.src_orders
    assert static.clean_name('Kota Sorong') != static.clean_name('Sorong')


@pytest.mark.parametrize(('provinsi', 'kabupaten', 'what'), [
    (None, None, 'no region given'), (3, None, 'comma-separated string or a list'),
    (None, {'Raja Ampat'}, 'comma-separated string or a list'),
])
def test_bad_region_arguments_are_rejected(provinsi, kabupaten, what):
    with pytest.raises(static.RegionError, match=what):
        static.resolve_region(provinsi, kabupaten)


def test_resolve_province_district_and_mixed_union_title(monkeypatch):
    province = static.resolve_region('Papua Barat', None)
    district = static.resolve_region(None, 'Raja Ampat')
    multi = static.resolve_region('Papua Barat, Papua Barat Daya', None)
    mixed = static.resolve_region('Papua Barat', 'Raja Ampat')
    assert province.keys and district.keys
    assert multi.parts == (('PROVINSI', 'Papua Barat'), ('PROVINSI', 'Papua Barat Daya'))
    assert mixed.parts == (('PROVINSI', 'Papua Barat'), ('KABUPATEN', 'Raja Ampat'))
    assert mixed.src_orders == tuple(sorted(set(province.src_orders) | set(district.src_orders)))
    assert len(mixed.src_orders) == len(set(mixed.src_orders))
    assert _basemap_title(mixed.parts, monkeypatch) == 'Provinsi Papua Barat DAN Kabupaten Raja Ampat'


def test_two_row_districts_and_aliases_resolve():
    for name in ('Sumenep', 'Pangkajene Kepulauan'):
        selected = static.resolve_region(None, name)
        assert len(selected.src_orders) == 2
    assert static.resolve_region(None, 'Pangkajene Kepulauan').keys
    assert static.resolve_region(None, 'Pangkep') == static.resolve_region(None, 'Pangkajene Kepulauan')


def test_sliver_and_exact_gorontalo_rules():
    with pytest.raises(static.RegionError) as err:
        static.resolve_region(None, 'Maluku')
    assert (err.value.code, err.value.fix) == ('BAD_ARG', 'use --provinsi "Maluku"')
    assert static.resolve_region(None, 'Gorontalo').keys


def test_not_found_suggestions_and_alphabetical_score_ties(monkeypatch):
    with pytest.raises(static.RegionError) as err:
        static.resolve_region(None, 'Raja Ampatt')
    assert err.value.code == 'NOT_FOUND'
    assert err.value.fix.startswith('did you mean Raja Ampat')
    monkeypatch.setattr(static.process, 'extract', lambda query, choices, limit=None: [('Zeta', 90), ('Alpha', 90), ('Beta', 80)])
    monkeypatch.setattr(static, '_index_cache', {
        'rows': [{'PROVINSI': 'P', 'KABUPATEN': 'real name', 'key': 'a', 'src_order': 0}],
    })
    monkeypatch.setattr(static, '_aliases_cache', {'kabupaten': {}, 'provinsi': {}, 'province_slivers': []})
    with pytest.raises(static.RegionError) as tie:
        static.resolve_region(None, 'typo')
    assert tie.value.fix.startswith('did you mean Alpha, Zeta or Beta?')


def test_ambiguous_duplicate_district_across_provinces(monkeypatch):
    rows = [
        {'PROVINSI': 'A', 'KABUPATEN': 'Sama', 'key': 'a', 'src_order': 1},
        {'PROVINSI': 'B', 'KABUPATEN': 'Sama', 'key': 'b', 'src_order': 2},
    ]
    monkeypatch.setattr(static, '_index_cache', {'rows': rows})
    monkeypatch.setattr(static, '_aliases_cache', {'kabupaten': {}, 'provinsi': {}, 'province_slivers': []})
    with pytest.raises(static.RegionError, match=r'is a kabupaten in several provinces \(A, B\)'):
        static.resolve_region(None, 'Sama')


def test_aliases_are_dataset_names_and_do_not_shadow_names():
    index = static._index()
    aliases = static._aliases()
    districts = {row['KABUPATEN'] for row in index['rows']}
    provinces = {row['PROVINSI'] for row in index['rows']}
    assert set(aliases['kabupaten'].values()) <= districts
    assert set(aliases['province_slivers']) <= districts & provinces
    for sliver in aliases['province_slivers']:
        assert any(row['PROVINSI'] == sliver and row['KABUPATEN'] == sliver for row in index['rows'])
    for level in ('kabupaten', 'provinsi'):
        real = {static.clean_name(row['KABUPATEN' if level == 'kabupaten' else 'PROVINSI'])
                for row in index['rows']}
        for alias, target in aliases[level].items():
            assert static.clean_name(alias) not in real or static.clean_name(alias) == static.clean_name(target)


def test_list_regions_sorted_and_slivers_removed_once():
    regions = static.list_regions()
    assert list(regions) == sorted(regions)
    assert all(names == sorted(set(names)) for names in regions.values())
    assert all(not set(static._aliases()['province_slivers']) & set(names) for names in regions.values())
    assert regions['Jawa Timur'].count('Sumenep') == 1


def test_every_stress_province_resolves():
    from Main.stress import PROVINCES
    for province in PROVINCES:
        assert static.resolve_region(province, None).keys, province


def test_hashseed_independent_district_and_legacy_ties():
    # Use a small script file so Windows command quoting and hash seeding stay explicit.
    script = """from Main.static import resolve_region, resolve_legacy
import json, sys
q = sys.argv[1]
if q == 'district':
 print(json.dumps(resolve_region(None, 'Raja Ampat').keys))
else:
 try: resolve_legacy(q)
 except Exception as e: print(str(e))
"""
    outputs = {}
    for seed in ('0', '1', '2', '123'):
        for query in ('district', 'Pangkep', 'Sorong Selatan'):
            env = os.environ.copy()
            env['PYTHONHASHSEED'] = seed
            child = subprocess.run([sys.executable, '-c', script, query], check=True, capture_output=True,
                                   text=True, env=env, cwd=Path(__file__).resolve().parents[1])
            outputs.setdefault(query, []).append(child.stdout.strip())
    assert len(set(outputs['district'])) == 1
    for query in ('Pangkep', 'Sorong Selatan'):
        assert len(set(outputs[query])) == 1
        assert 'matches several ' in outputs[query][0]
        assert '(' in outputs[query][0] and ')' in outputs[query][0]
        assert ', ' in outputs[query][0]


def test_legacy_warning_once_and_region_reset_orders():
    cfg.wilayah = 'Raja Ampat'
    with pytest.warns(FutureWarning):
        legacy = static.region_request()
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter('always')
        assert static.region_request() == legacy
    assert not records
    cfg.wilayah, cfg.provinsi, cfg.kabupaten = None, ['Papua Barat'], None
    assert static.region_request() == ('fields', ('Papua Barat',), ())
    cfg.wilayah, cfg.provinsi, cfg.kabupaten = 'Raja Ampat', ['Papua Barat'], None
    with pytest.raises(static.RegionError, match='cannot be combined'):
        static.region_request()
    cfg.wilayah, cfg.provinsi, cfg.kabupaten = None, None, ['Raja Ampat']
    assert static.region_request() == ('fields', (), ('Raja Ampat',))


def test_run_set_cfg_resets_both_region_transition_orders(tmp_path, monkeypatch):
    from Main import run
    entry = {'code': 'PCH', 'role': 'prakiraan', 'skala': 'Bulanan', 'year': 2026,
             'month': 1, 'dasarian': None, 'year_ver': 2025, 'month_ver': 12,
             'dasarian_ver': 1, 'file': None}
    # Legacy then the actual run.py field reset.
    cfg.wilayah, cfg.provinsi, cfg.kabupaten = 'Raja Ampat', None, None
    assert static.region_request()[0] == 'wilayah'
    monkeypatch.setattr(run, 'execute', lambda *args: None)
    monkeypatch.setattr(run, 'expected_outputs', lambda entry: [])
    run.create_map(entry, {}, ['Papua Barat'], [], str(tmp_path))
    assert cfg.wilayah is None and static.region_request() == ('fields', ('Papua Barat',), ())
    # New fields then the legacy caller reset clears both fields.
    cfg.wilayah, cfg.provinsi, cfg.kabupaten = None, ['Papua Barat'], ['Raja Ampat']
    cfg.wilayah, cfg.provinsi, cfg.kabupaten = 'Raja Ampat', None, None
    assert static.region_request()[0] == 'wilayah'
    run.create_map(entry, {}, [], ['Raja Ampat'], str(tmp_path))
    assert cfg.wilayah is None and static.region_request() == ('fields', (), ('Raja Ampat',))


def test_legacy_non_tied_name_matches_reference_steps():
    choices = set(row['KABUPATEN'] for row in static._index()['rows'])
    query = 'Raja Ampa'
    assert static.flexible_match(query, choices) == _today_flexible_match(query, choices)


def _today_flexible_match(query, choices, threshold=80):
    """Reference for the pre-C2b matcher: exact, prefixes, then fuzzy limit=1."""
    if query in choices:
        return query
    prefixes = ('Kota', 'Kabupaten')
    for prefix in prefixes:
        if not query.startswith(prefix) and f'{prefix} {query}' in choices:
            return f'{prefix} {query}'
    matches = static.process.extractBests(query, choices, score_cutoff=threshold, limit=1)
    if matches:
        return matches[0][0]
    for prefix in prefixes:
        if not query.startswith(prefix):
            matches = static.process.extractBests(f'{prefix} {query}', choices,
                                                  score_cutoff=threshold, limit=1)
            if matches:
                return matches[0][0]
    return None


def test_specified_alias_keys_do_not_collide_with_real_different_names():
    rows = static._index()['rows']
    for alias, target in static._aliases()['kabupaten'].items():
        matches = {r['KABUPATEN'] for r in rows if static.clean_name(r['KABUPATEN']) == static.clean_name(alias)}
        assert not matches or matches == {target}


@pytest.mark.parametrize('region', [
    'Papua Barat, Papua Barat Daya', 'Raja Ampat', 'Maluku', 'Sumenep',
    'Kota Magelang', 'Jawa Timur, Bali', 'Papua Barat, Sorong',
    'Kepulauan Mentawai', 'Kalimantan Timur',
])
def test_shp_main_matches_old_national_rows_and_xy(region, monkeypatch):
    if not OLD_NATIONAL.is_file() or not LOCAL_DATA.is_dir():
        pytest.skip('old national feather or local data-v2 folder unavailable')
    old = gpd.read_feather(OLD_NATIONAL)
    queries = [item.strip() for item in region.split(',')]
    found, column = [], None
    for candidate_column in ('PROVINSI', 'KABUPATEN'):
        choices = set(old[candidate_column].unique())
        found = [m for query in queries if (m := _today_flexible_match(query, choices))]
        if found:
            column = candidate_column
            break
    if not found:
        pytest.skip(f'legacy matching does not resolve {region}')
    expected = old[old[column].isin(found)].copy()
    expected.geometry = expected.geometry.map(force_2d)
    cfg.wilayah = region
    with pytest.warns(FutureWarning):
        actual = static.get_basemap(static.region_request(), include_others=False)['shp_main']
    assert list(actual.columns) == list(expected.columns)
    assert actual.index.equals(expected.index)
    assert actual.index.dtype == expected.index.dtype
    assert actual.index.name == expected.index.name
    assert actual.dtypes.astype(str).to_dict() == expected.dtypes.astype(str).to_dict()
    assert actual[['PROVINSI', 'KABUPATEN', 'PULAU']].reset_index(drop=True).equals(
        expected[['PROVINSI', 'KABUPATEN', 'PULAU']].reset_index(drop=True))
    assert [g.wkb for g in actual.geometry] == [g.wkb for g in expected.geometry]
    assert [name for _, name in static.resolve_legacy(region).parts] == found
    field_request = ('fields', tuple(found), ()) if column == 'PROVINSI' else ('fields', (), tuple(found))
    field_actual = static.load_basemap(field_request, include_others=False)['shp_main']
    assert field_actual.index.equals(actual.index)
    assert [g.wkb for g in field_actual.geometry] == [g.wkb for g in actual.geometry]


@pytest.mark.parametrize('region', ['Papua Barat, Papua Barat Daya', 'Raja Ampat', 'Maluku', 'Sumenep', 'Kota Magelang', 'Jawa Timur, Bali', 'Papua Barat, Sorong', 'Kepulauan Mentawai', 'Kalimantan Timur'])
def test_grey_neighbour_src_orders_match_old(region):
    if not OLD_NATIONAL.is_file() or not LOCAL_DATA.is_dir():
        pytest.skip('old national feather or local data-v2 folder unavailable')
    cfg.png_only = False
    old = gpd.read_feather(OLD_NATIONAL)
    queries = [item.strip() for item in region.split(',')]
    found, column = [], None
    for candidate_column in ('PROVINSI', 'KABUPATEN'):
        choices = set(old[candidate_column].unique())
        found = [m for query in queries if (m := _today_flexible_match(query, choices))]
        if found:
            column = candidate_column
            break
    if not found:
        pytest.skip(f'legacy matching does not resolve {region}')
    selection = static.resolve_legacy(region)
    cfg.wilayah = region
    with pytest.warns(FutureWarning):
        basemap = static.get_basemap(static.region_request(), include_others=True)
    assert basemap['others_shp'] is not None
    assert len(basemap['others_shp']) > 0
    assert not set(selection.src_orders) & set(basemap['others_shp'].index)
    minx, miny, maxx, maxy = basemap['shp_main'].total_bounds
    bounds = old.geometry.bounds
    in_bbox = ((bounds.minx <= maxx + 2.0) & (bounds.maxx >= minx - 2.0)
               & (bounds.miny <= maxy + 2.0) & (bounds.maxy >= miny - 2.0))
    expected_others = old[in_bbox & ~old[column].isin(found)]
    assert list(basemap['others_shp'].index) == list(expected_others.index)


@needs_local_data
def test_cold_and_warm_local_downloads_and_png_only_skips_grey(monkeypatch, tmp_path):
    cfg.png_only = False
    request = ('fields', (), ('Raja Ampat',))
    result = static.get_basemap(request)
    first = dict(static.download_stats)
    assert first['files'] >= 2 and first['bytes'] > 0
    script = """from Main import static
from Main.config import cfg
cfg.png_only = False
cfg.provinsi = None
cfg.kabupaten = ['Raja Ampat']
static.get_basemap(static.region_request())
print(static.download_stats)
"""
    child_env = os.environ.copy()
    child_env['CREATE_MAP_IDW_CACHE_DIR'] = str(tmp_path)
    child_env['CREATE_MAP_IDW_DATA_BASE'] = str(LOCAL_DATA)
    child = subprocess.run([sys.executable, '-c', script], check=True, capture_output=True, text=True,
                           env=child_env, cwd=Path(__file__).resolve().parents[1])
    assert "'files': 0, 'bytes': 0" in child.stdout
    assert result['shp_main'].shape[0] > 0
    png_cache = tmp_path / 'png-only'
    png_cache.mkdir()
    monkeypatch.setattr(static, 'CACHE_DIR', str(png_cache))
    static.clear_basemap_cache(); static._idkab_cache.clear(); static._grey_cache = None; static._verified_paths.clear()
    static.download_stats.update(files=0, bytes=0)
    cfg.png_only = True
    static.get_basemap(request)
    assert static.download_stats['files'] == 1
    assert not (png_cache / 'idkab_v2_grey.feather').exists()


@pytest.mark.parametrize(('field', 'value'), [
    ('provinsi', 'Papua Barat, Papua Barat Daya'),
    ('kabupaten', 'Raja Ampat'),
])
@needs_local_data
def test_report_cold_and_fresh_process_download_measurements(field, value, monkeypatch, tmp_path):
    cache = tmp_path / field
    cache.mkdir()
    monkeypatch.setattr(static, 'CACHE_DIR', str(cache))
    monkeypatch.setenv('CREATE_MAP_IDW_DATA_BASE', str(LOCAL_DATA))
    cfg.png_only = False
    cfg.wilayah = None
    cfg.provinsi = value if field == 'provinsi' else None
    cfg.kabupaten = value if field == 'kabupaten' else None
    static.clear_basemap_cache(); static._idkab_cache.clear(); static._grey_cache = None; static._verified_paths.clear()
    static.download_stats.update(files=0, bytes=0)
    static.get_basemap(static.region_request(), include_others=True)
    cold = dict(static.download_stats)
    print(f'MEASURE {field} cold={cold}')
    script = f"""from Main import static
from Main.config import cfg
cfg.png_only = False
cfg.wilayah = None
cfg.provinsi = {value if field == 'provinsi' else None!r}
cfg.kabupaten = {value if field == 'kabupaten' else None!r}
static.get_basemap(static.region_request(), include_others=True)
print(static.download_stats)
"""
    child_env = os.environ.copy()
    child_env['CREATE_MAP_IDW_CACHE_DIR'] = str(cache)
    child_env['CREATE_MAP_IDW_DATA_BASE'] = str(LOCAL_DATA)
    child = subprocess.run([sys.executable, '-c', script], check=True, capture_output=True, text=True,
                           env=child_env, cwd=Path(__file__).resolve().parents[1])
    print(f'MEASURE {field} second_process={child.stdout.splitlines()[-1]}')
    assert cold['files'] > 0 and cold['bytes'] > 0
    assert "'files': 0, 'bytes': 0" in child.stdout


@needs_local_data
def test_corrupt_district_is_redownloaded_and_stale_part_ignored(tmp_path):
    sel = static.resolve_region(None, 'Raja Ampat')
    static.get_basemap(('fields', (), ('Raja Ampat',)), include_others=False)
    info = static._index()['keys'][sel.keys[0]]
    target = tmp_path / info['file']
    target.write_bytes(b'bad')
    static._idkab_cache.clear(); static._verified_paths.discard(os.fspath(target))
    static.download_stats.update(files=0, bytes=0)
    (tmp_path / (info['file'] + '.old.part')).write_bytes(b'incomplete')
    loaded = static.load_idkab((sel.keys[0],))
    assert len(loaded) > 0 and static.download_stats['files'] == 1
    assert (tmp_path / (info['file'] + '.old.part')).exists()


def test_bad_checksum_retries_four_times_without_parts(tmp_path, monkeypatch):
    index = static._index()
    info = dict(index['keys'][next(iter(index['keys']))])
    source = tmp_path / 'source'
    source.mkdir()
    (source / info['file']).write_bytes(b'bad data')
    info.update(size_bytes=8, sha256='0' * 64)  # size matches, only the hash is wrong
    monkeypatch.setenv('CREATE_MAP_IDW_DATA_BASE', str(source))
    monkeypatch.setattr(static.time, 'sleep', lambda seconds: None)
    with pytest.raises(static.DownloadError, match='failed after 4 attempts'):
        static._fetch_data_file(info['file'], info['size_bytes'], info['sha256'])
    assert not (tmp_path / info['file']).exists()
    assert not list(tmp_path.glob('*.part'))


@needs_local_data
def test_hgt_v2_download_ignores_old_hgt1(tmp_path):
    (tmp_path / 'hgt1.tif').write_bytes(b'fake old depth')
    value = static.get_hgt_data()
    assert value['data'].size > 0
    assert (tmp_path / 'hgt_v2.tif').is_file()
    assert static.download_stats['files'] == 1


@needs_local_data
def test_interrupted_download_cleans_part_and_next_attempt_succeeds(monkeypatch, tmp_path):
    import builtins
    info = next(iter(static._index()['keys'].values()))
    source_path = str(LOCAL_DATA / info['file'])
    real_open = builtins.open
    calls = {'source': 0}

    class BrokenReader:
        def __init__(self, stream):
            self.stream = stream
            self.reads = 0
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.stream.close()
        def read(self, size=-1):
            self.reads += 1
            if self.reads > 1:
                raise OSError('simulated interrupted stream')
            return self.stream.read(size)

    def patched_open(path, *args, **kwargs):
        if str(path) == source_path and calls['source'] == 0:
            calls['source'] += 1
            return BrokenReader(real_open(path, *args, **kwargs))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, 'open', patched_open)
    monkeypatch.setattr(static.time, 'sleep', lambda seconds: None)
    fetched = static._fetch_data_file(info['file'], info['size_bytes'], info['sha256'])
    assert Path(fetched).is_file() and calls['source'] == 1
    assert not list(tmp_path.glob('*.part'))


def test_checker_z_rule_only_accepts_basemap_exact_3d_to_2d(tmp_path):
    from tools import diffcheck
    two = gpd.GeoDataFrame({'v': [1]}, geometry=gpd.GeoSeries.from_wkt(['POINT (1 2)'], crs='EPSG:4326'))
    three = gpd.GeoDataFrame({'v': [1]}, geometry=gpd.GeoSeries.from_wkt(['POINT Z (1 2 3)'], crs='EPSG:4326'))
    left, right = diffcheck._frame(three), diffcheck._frame(two)
    unchanged = diffcheck._frame(gpd.GeoDataFrame({'v': [9]}, geometry=gpd.points_from_xy([0], [0]), crs='EPSG:4326'))
    shared = {'clip': [unchanged], 'joins': [unchanged], 'basemaps': [unchanged],
                  'plot_data': [{'v': 1}], 'overlay_data': [{}], 'metrics': [], 'tables': [], 'csv': {}}
    for frame_name, before, after, should_pass in (
        ('basemaps', left, right, True),
        ('basemaps', left, {**right, 'rows': [{'v': 2, 'geometry': right['rows'][0]['geometry']} ]}, False),
        ('clip', left, right, False),
        ('basemaps', right, left, False),
            ('basemaps', {**left, 'coordinate_dimensions': [3, 2]},
             {**right, 'coordinate_dimensions': [2, 3]}, False),
    ):
        a, b = tmp_path / 'old', tmp_path / 'new'
        a.mkdir(exist_ok=True); b.mkdir(exist_ok=True)
        capture_a = {**shared, 'basemaps': [before] if frame_name == 'basemaps' else [unchanged], 'clip': [before] if frame_name == 'clip' else [unchanged]}
        capture_b = {**shared, 'basemaps': [after] if frame_name == 'basemaps' else [unchanged], 'clip': [after] if frame_name == 'clip' else [unchanged]}
        (a / 'captures.json').write_text(json.dumps(capture_a), encoding='utf-8')
        (b / 'captures.json').write_text(json.dumps(capture_b), encoding='utf-8')
        from PIL import Image
        for folder in (a, b):
            Image.new('RGBA', (1, 1)).save(folder / 'raw-00.png')
            Image.new('RGBA', (1, 1)).save(folder / 'final-00.png')
        lines, failed = diffcheck._compare(a, b, 'z', {'jenis_peta': 'Bias'}, False, tmp_path)
        assert failed is not should_pass, lines
        if should_pass:
            assert any('accepted, plan C2.1' in line for line in lines)
            report = json.loads((tmp_path / 'report.json').read_text(encoding='utf-8'))
            assert report['z_dropped'] is True
            assert report['accepted_differences']


def test_verification_modes_pass_region_request_to_get_basemap(monkeypatch):
    from Main import processors
    import pandas as pd
    seen = []
    request = ('fields', (), ('Raja Ampat',))
    monkeypatch.setattr(cfg, 'provinsi', None); monkeypatch.setattr(cfg, 'kabupaten', ['Raja Ampat'])
    monkeypatch.setattr(cfg, 'png_only', True)
    monkeypatch.setattr(processors, 'arrange_table', lambda: (None, None, pd.DataFrame({'LON': [1], 'LAT': [2]})))
    monkeypatch.setattr(processors, 'get_basemap', lambda region: seen.append(region) or {'shp_main': None, 'crs': 'EPSG:4326'})
    monkeypatch.setattr(processors, 'clip_points_to_region', lambda frame, maps: frame)
    monkeypatch.setattr(processors, 'calculate_metrics', lambda *a: (1, 2, 3))
    monkeypatch.setattr(processors, 'draw_map', lambda *a, **k: {'fig': None, 'info': a[5]})
    for mode in ('kuantitatif', 'kualitatif'):
        if mode == 'kuantitatif':
            frame = pd.DataFrame({'LON': [1], 'LAT': [2], 'index_forecast': [1], 'index_analysis': [1]})
        else:
            frame = pd.DataFrame({'LON': [1], 'LAT': [2], 'CH_category_forecast': [1], 'CH_category_analysis': [1]})
        monkeypatch.setattr(processors, 'arrange_table', lambda frame=frame: (None, None, frame))
        cfg.verif_mode = mode
        processors.get_verif()
    assert seen == [request, request]


def test_bias_stress_dispatch_skips_overlay(monkeypatch):
    from Main import stress, processors
    config = {'jenis': 'Bias', 'tipe': 'Curah Hujan', 'skala': 'Bulanan', 'month': 1, 'provinsi': 'Papua Barat'}
    monkeypatch.setattr(stress, 'random_config', lambda seed=None: config)
    monkeypatch.setattr(cfg, 'png_only', False)  # the case that failed before C2b
    monkeypatch.setattr(cfg, 'create_word', False)
    monkeypatch.setattr(cfg, 'export_csv', False)
    monkeypatch.setattr(processors, 'bias_map', lambda: {'image': None})
    from Main import template
    monkeypatch.setattr(template, 'overlay_image', lambda data: pytest.fail('Bias overlay should be skipped'))
    result = stress.run_stress_test()
    assert result['completed'] == 10


def test_random_config_sets_all_region_fields(monkeypatch):
    from Main import stress
    monkeypatch.setattr(stress, '_generate_random_data', lambda *args: None)
    summary = stress.random_config(seed=7)
    assert cfg.wilayah is None
    assert cfg.provinsi == [summary['provinsi']]
    assert cfg.kabupaten is None
    assert static.resolve_region(cfg.provinsi, cfg.kabupaten).keys


def test_logger_region_row_values_append_to_old_header(monkeypatch):
    from Main import logger
    class Response:
        status_code = 200
        def json(self):
            return {'sha': 'old', 'content': __import__('base64').b64encode(
                (','.join(logger.FIELDNAMES) + '\n').encode()).decode()}
    sent = []
    monkeypatch.setattr(logger, '_get_token', lambda: 'token')
    monkeypatch.setattr(logger.requests, 'get', lambda *a, **k: Response())
    monkeypatch.setattr(logger.requests, 'put', lambda *a, **k: sent.append(base64.b64decode(k['json']['content']).decode()) or type('R', (), {'status_code': 200})())
    cfg.skip_logging = False; cfg.peta = 'P'; cfg.tipe = 'T'; cfg.skala = 'S'; cfg.wilayah = None
    cfg.provinsi = [' Papua Barat ', 'Papua Barat Daya']; cfg.kabupaten = [' Raja Ampat ']
    logger.log_execution(cfg, 'x.png', 1)
    rows = list(csv.DictReader(io.StringIO(sent[0])))
    assert rows[-1]['wilayah'] == 'provinsi: Papua Barat, Papua Barat Daya; kabupaten: Raja Ampat'
    cfg.provinsi = ' Papua Barat , Papua Barat Daya'; cfg.kabupaten = None
    logger.log_execution(cfg, 'x.png', 1)
    assert list(csv.DictReader(io.StringIO(sent[1])))[-1]['wilayah'] == 'provinsi: Papua Barat, Papua Barat Daya'
    cfg.provinsi = []; cfg.kabupaten = [' Raja Ampat ']
    logger.log_execution(cfg, 'x.png', 1)
    assert list(csv.DictReader(io.StringIO(sent[2])))[-1]['wilayah'] == 'kabupaten: Raja Ampat'
    cfg.wilayah = 'Raja Ampat'
    logger.log_execution(cfg, 'x.png', 1)
    assert list(csv.DictReader(io.StringIO(sent[3])))[-1]['wilayah'] == 'Raja Ampat'


def test_mixed_title_is_not_narrated_as_province(monkeypatch):
    title = _basemap_title((('PROVINSI', 'Papua Barat'), ('KABUPATEN', 'Raja Ampat')), monkeypatch)
    assert title.startswith('Provinsi') and 'Kabupaten' in title
    from Main import narasi
    assert narasi.build_table_data({'peta': 'Analisis', 'nama_wilayah': title}) is None



@pytest.mark.parametrize(('wilayah', 'title'), [
    ('Papua Barat, Papua Barat Daya', 'Provinsi Papua Barat DAN Papua Barat Daya'),
    ('Jawa Timur, Bali, Papua', 'Provinsi Jawa Timur, Bali, DAN Papua'),
    ('Raja Ampat', 'Kabupaten Raja Ampat'),
    ('Raja Ampat, Manokwari', 'Kabupaten Raja Ampat DAN Manokwari'),
])
def test_legacy_titles_match_todays_code(wilayah, title, monkeypatch):
    parts = static.resolve_legacy(wilayah).parts
    assert _basemap_title(parts, monkeypatch) == title


def test_mixed_and_one_level_field_titles(monkeypatch):
    one_level = static.resolve_region('Papua Barat, Papua Barat Daya', None).parts
    mixed = static.resolve_region('Papua Barat', 'Raja Ampat, Sorong').parts
    assert _basemap_title(one_level, monkeypatch) == \
        'Provinsi Papua Barat DAN Papua Barat Daya'
    assert _basemap_title(mixed, monkeypatch) == \
        'Provinsi Papua Barat, Kabupaten Raja Ampat, DAN Kabupaten Sorong'


@pytest.mark.parametrize('value', [123, {'Papua Barat': 1}, {'Papua Barat'}])
def test_legacy_wilayah_bad_type_keeps_todays_value_error(value):
    cfg.wilayah = value
    with pytest.raises(ValueError, match='wilayah must be a string'):
        static.region_request()
