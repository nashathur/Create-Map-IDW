# unused.py
"""
Archive of code the package no longer uses. Nothing in the pipeline imports it;
Main.get_visual_interpretation still loads from here for old notebooks.
"""

import os
import re
import time
from io import BytesIO

import numpy as np
import pandas as pd

from .config import cfg, CACHE_DIR
from .narasi import _categories, _counts_to_percentages, _join_id, _nice, _phrase, group_kabupaten
from .status import update as status_update


# =============================================================================
# FILES (was in utils.py)
# =============================================================================

def get_cached_file(folder_id, filename):
    filepath = os.path.join(CACHE_DIR, filename)
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Static file not found: {filename}")
    with open(filepath, 'rb') as f:
        return BytesIO(f.read())


# =============================================================================
# CATEGORIZATION, one value at a time (was in utils.py; categorize_*_vec replaced it)
# =============================================================================

def categorize_ch(value):
    fallback_strategy = 'lowest'
    ranges = {
        1: (0, 100),
        2: (101, 300),
        3: (301, 500),
        4: (501, float('inf'))
    }

    if pd.isna(value) or value is None:
        if fallback_strategy == 'lowest':
            return 1
        elif fallback_strategy == 'highest':
            return 4
        elif fallback_strategy == 'middle':
            return 2
        elif fallback_strategy == 'zero_as_lowest':
            return 1

    try:
        if np.isnan(value):
            if fallback_strategy == 'lowest':
                return 1
            elif fallback_strategy == 'highest':
                return 4
            elif fallback_strategy == 'middle':
                return 2
            elif fallback_strategy == 'zero_as_lowest':
                return 1
    except (TypeError, ValueError):
        pass

    if not isinstance(value, (int, float, np.integer, np.floating)):
        if fallback_strategy == 'lowest':
            return 1
        elif fallback_strategy == 'highest':
            return 4
        elif fallback_strategy == 'middle':
            return 2
        elif fallback_strategy == 'zero_as_lowest':
            return 1

    if value < 0:
        return 1

    for category, (min_val, max_val) in ranges.items():
        if min_val <= value <= max_val:
            return category

    return 4


def categorize_index(value):
    fallback_strategy = 'lowest'
    ranges = {
        1: (0, 20),
        2: (21, 50),
        3: (51, 100),
        4: (101, 150),
        5: (151, 200),
        6: (201, 300),
        7: (301, 400),
        8: (401, 500),
        9: (501, float('inf'))
    }

    if pd.isna(value) or value is None:
        if fallback_strategy == 'lowest':
            return 1
        elif fallback_strategy == 'highest':
            return 9
        elif fallback_strategy == 'middle':
            return 5
        elif fallback_strategy == 'zero_as_lowest':
            return 1

    try:
        if np.isnan(value):
            if fallback_strategy == 'lowest':
                return 1
            elif fallback_strategy == 'highest':
                return 9
            elif fallback_strategy == 'middle':
                return 5
            elif fallback_strategy == 'zero_as_lowest':
                return 1
    except (TypeError, ValueError):
        pass

    if not isinstance(value, (int, float, np.integer, np.floating)):
        if fallback_strategy == 'lowest':
            return 1
        elif fallback_strategy == 'highest':
            return 9
        elif fallback_strategy == 'middle':
            return 5
        elif fallback_strategy == 'zero_as_lowest':
            return 1

    if value < 0:
        return 1

    for category, (min_val, max_val) in ranges.items():
        if min_val <= value <= max_val:
            return category

    return 9


# =============================================================================
# GEMINI NARRATION (was in narasi.py)
# =============================================================================

# =============================================================================
# MODEL FALLBACK CHAINS — tried in order on 429 RESOURCE_EXHAUSTED
# =============================================================================

ANALYSIS_MODELS = [
    'gemini-3-flash-preview',
    'gemini-2.5-flash',
    'gemini-2.5-flash-lite',
]

VISUAL_MODELS = [
    'gemini-3-flash-preview',
    'gemini-2.5-flash',
    'gemini-2.5-flash-lite',
]


# =============================================================================
# RETRY HELPER
# =============================================================================

def _call_with_model_fallback(fn, models, max_retries=3, initial_delay=2.0):
    """Try fn(model) across a list of models, falling back on rate limits.

    - 5xx errors: retry with backoff within the same model
    - 429/RESOURCE_EXHAUSTED: move to next model immediately
    - Other errors: raise immediately

    Returns response on success, None if all models exhausted.
    """
    for model_idx, model in enumerate(models):
        delay = initial_delay
        for attempt in range(max_retries + 1):
            try:
                return fn(model)
            except Exception as e:
                try:
                    from google.genai.errors import ClientError
                    if isinstance(e, ClientError) and '429' in str(e):
                        is_rate_limited = True
                    else:
                        is_rate_limited = False
                except ImportError:
                    is_rate_limited = False
                if not is_rate_limited:
                    err_str = str(e)
                    is_rate_limited = any(s in err_str for s in ('429', 'RESOURCE_EXHAUSTED'))
                if is_rate_limited:
                    if model_idx < len(models) - 1:
                        status_update(
                            f"Rate limited on {model}, trying next model..."
                        )
                    else:
                        status_update(
                            f"Rate limited on {model} (last model)."
                        )
                    break  # Move to next model

                # Check for 5xx server error → retry with backoff
                is_server = False
                try:
                    from google.genai.errors import ServerError
                    if isinstance(e, ServerError):
                        is_server = True
                except ImportError:
                    err_str = str(e)
                    if any(c in err_str for c in ('500', '502', '503', '504', 'UNAVAILABLE')):
                        is_server = True

                if not is_server:
                    raise  # Client errors other than 429 → raise

                if attempt == max_retries:
                    # Exhausted retries for this model, try next
                    if model_idx < len(models) - 1:
                        status_update(f"Server errors on {model}, trying next model...")
                    break

                status_update(
                    f"API error on {model} (attempt {attempt + 1}/{max_retries + 1}), "
                    f"retrying in {delay:.0f}s..."
                )
                time.sleep(delay)
                delay = min(delay * 2, 60.0)

    return None  # All models exhausted


def _gemini_client():
    """Return (genai, types, client), installing google-genai if needed."""
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        import subprocess
        status_update("Installing google-genai...")
        subprocess.check_call(['pip', 'install', 'google-genai', '-q'])
        from google import genai
        from google.genai import types
    api_key = cfg.gemini_api_key
    if not api_key:
        raise ValueError("Gemini API key not configured.")
    return genai, types, genai.Client(api_key=api_key)


_MARKDOWN = re.compile(r'[*_#`]+|^\s*[-•]\s*', re.MULTILINE)


_KAB_EXAMPLE = (
    "DATA:\n"
    "curah hujan Tinggi (300-500 mm): Kab. Manokwari, Kaimana\n"
    "curah hujan Sangat Tinggi (>500 mm): Kab. Pegunungan Arfak\n"
    "curah hujan Rendah (0-100 mm): Kab. Sorong Selatan, Fak Fak\n"
    "Output:\n"
    "Curah hujan Tinggi (300-500 mm) hingga Sangat Tinggi (>500 mm) diprakirakan terjadi di "
    "Kab. Manokwari, Kaimana, dan Pegunungan Arfak, sedangkan curah hujan Rendah (0-100 mm) "
    "diprakirakan terjadi di Kab. Sorong Selatan dan Fak Fak."
)


def gemini_kabupaten_text(lead, items, kind, verb):
    """The kabupaten sentences written by Gemini, or '' to use the template (was in get_analysis).

    Known flaw, the reason it was retired: the check finds a name anywhere in the text,
    so a dropped 'Sorong' passes when 'Sorong Selatan' is there, and a kabupaten under
    the wrong category passes too.
    """
    kab_text = ''
    try:
        _, _, client = _gemini_client()
    except Exception as e:
        status_update(f"Gemini unavailable ({e}); using template narration")
    else:
        data_parts = []
        for label, category_range, kabs in items:
            kab = [name for name in kabs if not name.lower().startswith(('kota ', 'kab'))]
            other = [name for name in kabs if name not in kab]
            kab_list = _join_id(([f"Kab. {kab[0]}"] + kab[1:] if kab else []) + other)
            data_parts.append(f"{_phrase(kind, label, category_range)}: {kab_list}")
        data = "\n".join(data_parts)
        prompt = (
            "Kamu penulis narasi peta cuaca BMKG. Kalimat pembuka narasi sudah ditulis:\n"
            f"\"{lead}\"\n\n"
            "Tulis 1-2 kalimat LANJUTAN yang menyebutkan kabupaten per kategori pada DATA.\n"
            "ATURAN:\n"
            "1. Sebutkan SEMUA kategori dan SEMUA kabupaten pada DATA, dengan ejaan yang sama persis.\n"
            "2. Tulis kategori beserta rentangnya persis seperti pada DATA.\n"
            f"3. Gunakan kata kerja '{verb}'.\n"
            "4. DILARANG menulis persentase, mengulang kalimat pembuka, menambah informasi "
            "di luar DATA, atau memakai formatting (bold, bullet, heading).\n\n"
            f"=== CONTOH ===\n{_KAB_EXAMPLE}\n=== AKHIR CONTOH ===\n\n"
            f"DATA:\n{data}\nOutput:"
        )

        def _generate(model):
            return client.models.generate_content(model=model, contents=prompt)

        try:
            response = _call_with_model_fallback(_generate, ANALYSIS_MODELS)
        except Exception as e:
            status_update(f"Gemini error ({e}); using template narration")
        else:
            if response is None:
                status_update("All models exhausted for narration; using template narration")
            else:
                text = ' '.join(_MARKDOWN.sub('', getattr(response, 'text', None) or '').split())
                if not text or len(text) > 1500:
                    valid = False
                else:
                    stripped = text
                    for _, category_range, _ in items:
                        if category_range:
                            stripped = stripped.replace(category_range, '')
                    if '%' in stripped:
                        valid = False
                    else:
                        low = text.lower()
                        valid = (all(kab.lower() in low for _, _, kabs in items for kab in kabs)
                                 and all(label.lower() in low and category_range in text
                                         for label, category_range, _ in items))
                if not valid:
                    status_update("Gemini narration failed checks; using template narration")
                else:
                    kab_text = text
    return kab_text


def get_visual_interpretation(map_data, analysis_text=None):
    """Generate a freeform visual interpretation of a BMKG map image using Gemini.

    Args:
        map_data: dict returned by execute() or overlay_image(), must contain
                  'image' (PIL Image).

    Returns:
        str: Freeform analytical interpretation in Bahasa Indonesia.
    """
    _, types, client = _gemini_client()

    # --- Guard: missing image ---
    if map_data.get('image') is None:
        return "Interpretasi visual tidak tersedia: gambar peta tidak ditemukan."

    status_update("Generating visual interpretation")

    # Convert PIL Image to PNG bytes
    import io
    buf = io.BytesIO()
    map_data['image'].save(buf, format='PNG')
    image_bytes = buf.getvalue()

    # Build grounding data from count_points to reduce hallucination
    grounding = ""
    if map_data.get('province_data') and map_data.get('kabupaten_data'):
        lines = ["=== PROVINSI ==="]
        for name, counts in map_data['province_data'].items():
            pcts = _counts_to_percentages(counts)
            if pcts:
                pct_str = ", ".join(f"{cat}: {val}%" for cat, val in pcts)
                lines.append(f"{_nice(name)} (dominan: {pcts[0][0]}): {pct_str}")
        groups = group_kabupaten(map_data['kabupaten_data'], _categories(map_data))
        kab_lines = [f"{cat}: {', '.join(kabs)}" for cat, kabs in groups.items() if kabs]
        if kab_lines:
            lines.append("=== KABUPATEN PER KATEGORI ===")
            lines.extend(kab_lines)
        grounding = (
            "\n\nBerikut data statistik aktual sebagai referensi (GUNAKAN angka ini, "
            "JANGAN mengarang angka sendiri):\n"
            + "\n".join(lines)
        )

    # Include prior analysis text so Gemini avoids repeating it
    prior_context = ""
    if analysis_text:
        prior_context = (
            "\n\nBerikut adalah narasi analisis yang SUDAH ditulis sebelumnya. "
            "JANGAN ulangi informasi yang sudah disebutkan di narasi ini. "
            "Tulislah kalimat yang MELENGKAPI narasi berikut, fokus pada pola spasial "
            "yang BELUM disebutkan:\n"
            f'"""{analysis_text}"""'
        )

    prompt = (
        "Kamu analis cuaca BMKG. "
        "Lihat peta berikut dan tulis TEPAT 3 kalimat interpretasi visual.\n\n"
        "FORMAT WAJIB:\n"
        "- Deskripsikan POLA SPASIAL yang terlihat di peta "
        "(konsentrasi warna, gradien, sebaran geografis).\n"
        "- Kalimat harus langsung menyambung narasi sebelumnya "
        "tanpa mengulang periode/judul.\n\n"
        "LARANGAN:\n"
        "1. DILARANG mengarang angka atau persentase yang tidak ada di data referensi.\n"
        "2. DILARANG mengulang kategori, persentase, atau nama wilayah dari narasi sebelumnya.\n"
        "3. DILARANG menggunakan formatting (bold, italic, bullet, heading, asterisk).\n"
        "4. DILARANG menulis lebih dari 3 kalimat.\n"
        "5. DILARANG menambahkan kesimpulan atau rekomendasi."
        + grounding
        + prior_context
    )

    image_part = types.Part.from_bytes(data=image_bytes, mime_type="image/png")

    # --- Generate with model fallback ---
    def _generate(model):
        return client.models.generate_content(
            model=model,
            contents=[prompt, image_part]
        )
    response = _call_with_model_fallback(_generate, VISUAL_MODELS)
    if response is None:
        status_update("All models exhausted for visual interpretation")
        return "Interpretasi visual tidak tersedia: semua model API telah mencapai batas kuota."
    status_update("Visual interpretation complete")
    return ' '.join(_MARKDOWN.sub('', response.text or '').split())
