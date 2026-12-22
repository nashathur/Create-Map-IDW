# narasi.py
"""
Map narration and Word table data.

Every sentence is built in code from the point counts: the opening sentence
(period, dominant category and its percentage per province), the kabupaten per
category and the verification metrics, so names and numbers are always exact.
The former Gemini version is archived in unused.py.

Narration and table use the same grouping (group_kabupaten) and the same
category scheme as count_points (utils.CATEGORY_SCHEMES), so they agree.
"""

import calendar

from .utils import number_to_bulan, dasarian_romawi, category_scheme
from .status import update as status_update


# =============================================================================
# CATEGORIES AND GROUPING (shared by narration and table)
# =============================================================================

_NEAR_TIE_PP = 10.0      # also list a kabupaten under categories this close to its dominant one
_EXTREME_MIN_PCT = 5.0   # ... and under any extreme category holding at least this share


def _categories(map_data):
    """[(label, range_text, extreme), ...] in low → high order for this map."""
    scheme = category_scheme(map_data.get('peta'), map_data.get('tipe'), map_data.get('skala'))
    if scheme is not None:
        return scheme[1]
    counts = map_data.get('kabupaten_data') or map_data.get('province_data') or {}
    first = next(iter(counts.values()), {})
    return [(k, '', False) for k in first if k != 'total']


def _counts_to_percentages(counts_dict):
    """Convert count_points output to sorted percentages.

    Input:  {"Rendah": 5, "Menengah": 20, "Tinggi": 18, "Sangat Tinggi": 4, "total": 47}
    Output: [("Menengah", 42.6), ("Tinggi", 38.3), ("Rendah", 10.6), ("Sangat Tinggi", 8.5)]
    """
    total = counts_dict.get('total', 0)
    if total == 0:
        return []
    result = []
    for k, v in counts_dict.items():
        if k == 'total':
            continue
        pct = round(v / total * 100, 1)
        if pct > 0:
            result.append((k, pct))
    result.sort(key=lambda x: x[1], reverse=True)
    return result


def _nice(name):
    """'Kabupaten SORONG DAN MAYBRAT' -> 'Kabupaten Sorong dan Maybrat'.

    Only all-caps words change, so already mixed-case words are kept.
    """
    words = [w.title() if w.isupper() else w for w in str(name).split()]
    return ' '.join('dan' if w == 'Dan' else w for w in words)


def group_kabupaten(kabupaten_data, categories):
    """Map each category label to the kabupaten listed under it.

    A kabupaten goes under its dominant category, under any category within
    _NEAR_TIE_PP percentage points of it, and under any extreme category
    holding at least _EXTREME_MIN_PCT of its points. Names are display-cased
    and sorted; every category of the scheme is a key, in scheme order.
    """
    extreme = {c[0] for c in categories if c[2]}
    groups = {c[0]: [] for c in categories}
    for kab in sorted(kabupaten_data, key=_nice):
        pcts = _counts_to_percentages(kabupaten_data[kab])
        if not pcts:
            continue
        top = pcts[0][1]
        for cat, pct in pcts:
            if top - pct <= _NEAR_TIE_PP or (cat in extreme and pct >= _EXTREME_MIN_PCT):
                groups.setdefault(cat, []).append(_nice(kab))
    return groups


# =============================================================================
# WORDING
# =============================================================================

_VERBS = {
    'Prakiraan': 'diprakirakan terjadi',
    'Probabilistik': 'diprakirakan terjadi',
    'Analisis': 'tercatat',
    'Normal': 'tercatat',
    'Bias': 'tercatat',
    'HTH': 'terpantau',
    'Verifikasi': 'terdapat',
}


def _phrase(kind, label, rng):
    return f"{kind} {label} ({rng})" if rng else f"{kind} {label}"


# =============================================================================
# NARRATION PIECES
# =============================================================================

def _join_id(items):
    """Indonesian list: 'A', 'A dan B', 'A, B, dan C'."""
    items = list(items)
    if len(items) <= 1:
        return ''.join(items)
    if len(items) == 2:
        return f"{items[0]} dan {items[1]}"
    return ', '.join(items[:-1]) + f", dan {items[-1]}"


# =============================================================================
# MAIN FUNCTION
# =============================================================================

def get_analysis(map_data, use_llm=False):
    """Generate the narration paragraph for a BMKG map.

    Args:
        map_data: dict returned by execute() or overlay_image(), must contain
                  'province_data', 'kabupaten_data', and map metadata.
        use_llm: ignored; kept so old notebooks that pass it still run.

    Returns:
        str: Narration paragraph in Bahasa Indonesia.
    """
    peta = map_data['peta']

    if peta == 'Probabilistik' and map_data.get('province_data') is None:
        return "Narasi otomatis tidak tersedia untuk peta Probabilistik."
    if map_data.get('province_data') is None or map_data.get('kabupaten_data') is None:
        return "Narasi otomatis tidak tersedia: data provinsi/kabupaten tidak ditemukan."

    status_update("Generating narration")
    categories = _categories(map_data)
    title = str(map_data.get('nama_wilayah', ''))
    per_province = title.startswith('Provinsi') and 'Kabupaten' not in title
    if per_province:
        dominants = []
        for prov, counts in map_data['province_data'].items():
            pcts = _counts_to_percentages(counts)
            if pcts:
                dominants.append((_nice(prov), pcts[0][0], pcts[0][1]))
    else:
        total = {}
        for counts in map_data['province_data'].values():
            for k, v in counts.items():
                total[k] = total.get(k, 0) + v
        pcts = _counts_to_percentages(total)
        dominants = [(_nice(map_data['nama_wilayah']), pcts[0][0], pcts[0][1])] if pcts else []
    if not dominants:
        return "Narasi otomatis tidak tersedia: tidak ada titik data di wilayah ini."

    tipe = map_data.get('tipe')
    rng = {c[0]: c[1] for c in categories}
    if peta in ('Prakiraan', 'Analisis', 'Normal', 'Probabilistik'):
        if tipe == 'Curah Hujan':
            kind = 'curah hujan'
        elif tipe == 'Sifat Hujan':
            kind = 'sifat hujan'
        else:
            kind = 'kategori'
    else:
        kind = 'kategori'

    if peta == 'Verifikasi':
        map_title = f"Verifikasi Prakiraan {tipe}"
    elif peta == 'Normal':
        map_title = "Normal Curah Hujan"
    elif peta == 'Bias':
        map_title = "Bias Curah Hujan"
    elif peta == 'HTH':
        map_title = "Monitoring Hari Tanpa Hujan Berturut-turut"
    elif peta == 'Probabilistik':
        map_title = "Prakiraan Probabilistik Curah Hujan"
    elif tipe == 'SPI':
        map_title = f"{peta} Indeks Presipitasi Terstandarisasi (SPI)"
    else:
        map_title = f"{peta} {tipe}"

    skala = map_data.get('skala', '')
    month = map_data['month']
    year = map_data['year']
    bulan = number_to_bulan(month)
    if peta == 'HTH':
        periode = (
            f"Update Dasarian {dasarian_romawi(map_data['dasarian_ver'])} "
            f"{number_to_bulan(map_data['month_ver'])} {map_data['year_ver']}"
        )
    elif skala == 'Dasarian':
        das = map_data['dasarian']
        periode = f"Dasarian {dasarian_romawi(das)} {bulan} {year}"
        start = {1: 1, 2: 11, 3: 21}[das]
        end = {1: 10, 2: 20, 3: calendar.monthrange(year, month)[1]}[das]
        periode += f" ({start} - {end} {bulan} {year})"
    elif peta == 'Normal':
        periode = f"Bulan {bulan} (Rata-rata 1991-2020)"
    else:
        periode = f"Bulan {bulan} {year}"
    head = f"{map_title} {periode}"

    if not per_province:
        place, cat, pct = dominants[0]
        lead = f"{head} di {place} didominasi {_phrase(kind, cat, rng.get(cat, ''))} sebesar {pct}%."
    elif len({d[1] for d in dominants}) == 1:
        cat = dominants[0][1]
        names = _join_id(d[0] for d in dominants)
        if len(dominants) == 1:
            share = f"{dominants[0][2]}%"
        else:
            share = _join_id(f"{d[2]}% di {d[0]}" for d in dominants)
        umumnya = 'umumnya ' if len(dominants) > 1 else ''
        lead = (f"{head} di Provinsi {names} {umumnya}didominasi "
                f"{_phrase(kind, cat, rng.get(cat, ''))} sebesar {share}.")
    else:
        parts = [f"Provinsi {place} didominasi {_phrase(kind, cat, rng.get(cat, ''))} sebesar {pct}%"
                 for place, cat, pct in dominants]
        lead = f"{head} di {parts[0]}, sementara " + ', '.join(parts[1:]) + "."

    groups = group_kabupaten(map_data['kabupaten_data'], categories)
    dominant_cats = {d[1] for d in dominants} if len({d[1] for d in dominants}) == 1 else set()
    items = [
        (label, category_range, groups[label])
        for label, category_range, extreme in categories
        if groups.get(label) and (extreme or label not in dominant_cats)
    ]
    verb = _VERBS.get(peta, 'terdapat')

    kab_text = ''
    if items:
        clauses = []
        for label, category_range, kabs in items:
            kab = [name for name in kabs if not name.lower().startswith(('kota ', 'kab'))]
            other = [name for name in kabs if name not in kab]
            kab_list = _join_id(([f"Kab. {kab[0]}"] + kab[1:] if kab else []) + other)
            clauses.append(f"{_phrase(kind, label, category_range)} {verb} di {kab_list}")
        if not clauses:
            template_text = ''
        elif len(clauses) == 1:
            template_text = clauses[0]
        else:
            template_text = ', '.join(clauses[:-1]) + ', sedangkan ' + clauses[-1]
        kab_text = template_text[:1].upper() + template_text[1:] + '.' if template_text else ''

    status_update("Narration complete")
    metrics = ''
    if map_data.get('peta') == 'Verifikasi' and 'accuracy' in map_data:
        pc = f"Akurasi keseluruhan (PC) mencapai {map_data['accuracy']:.2%}"
        hss, pss = map_data['hss'], map_data['pss']
        # None = undefined (utils.calculate_metrics). HSS undefined implies PSS undefined.
        if hss is None:
            metrics = (f"{pc}, sedangkan HSS dan PSS tidak dapat dihitung karena seluruh titik "
                       f"prakiraan dan observasi berada dalam satu kategori yang sama.")
        elif pss is None:
            metrics = (f"{pc}, HSS sebesar {hss:.2%}, sedangkan PSS tidak dapat dihitung karena "
                       f"seluruh titik observasi berada dalam satu kategori.")
        else:
            metrics = f"{pc}, HSS sebesar {hss:.2%}, dan PSS sebesar {pss:.2%}."
    return ' '.join(p for p in (lead, kab_text, metrics) if p)


def get_full_narration(map_data):
    """Generate complete narration for a BMKG map.

    Args:
        map_data: dict returned by execute() or overlay_image().

    Returns:
        str: Generated narration paragraph in Bahasa Indonesia.
    """
    return get_analysis(map_data)


# =============================================================================
# TABLE DATA GENERATION
# =============================================================================

def build_table_data(map_data):
    """Build table data for the Word document report.

    For standard maps (CH, SH, Verifikasi, etc.): produces a KRITERIA vs DAERAH
    table where each row is a category (with its range) and the kabupaten
    listed under it by group_kabupaten — the same grouping the narration uses.

    For HTH maps: produces a station-level table with Provinsi, Kabupaten,
    optional Kecamatan/Pos, and the HTH classification name.

    Skips table for Probabilistik maps and kabupaten-level wilayah.

    Args:
        map_data: dict returned by overlay_image().

    Returns:
        dict with 'columns' (list[str]), 'rows' (list[list[str]]) and
        optionally 'merge_cols' (int), or None if no table should be generated.
    """
    peta = map_data.get('peta')

    # Skip for Probabilistik
    if peta == 'Probabilistik':
        return None

    # Skip if wilayah is kabupaten-level (no meaningful sub-breakdown)
    title = str(map_data.get('nama_wilayah', ''))
    if not (title.startswith('Provinsi') and 'Kabupaten' not in title):
        return None

    if peta == 'HTH':
        return map_data.get('hth_table_data')
    kabupaten_data = map_data.get('kabupaten_data')
    if not kabupaten_data:
        return None

    categories = _categories(map_data)
    if not categories:
        return None
    groups = group_kabupaten(kabupaten_data, categories)

    rows = []
    for label, rng, _ in categories:
        kabs = groups.get(label)
        rows.append([f"{label} ({rng})" if rng else label, ', '.join(kabs) if kabs else '-'])

    if map_data.get('peta') == 'Verifikasi':
        column_name = 'Verifikasi'
    elif map_data.get('peta') == 'Bias':
        column_name = 'Bias Curah Hujan'
    else:
        column_name = map_data.get('tipe') or 'Kriteria'
    return {
        'columns': [column_name, 'Daerah'],
        'rows': rows,
    }
