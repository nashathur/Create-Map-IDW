# config.py
"""
Global configuration and constants for Staklim package.
"""

import os
import tempfile
import warnings


def is_colab():
    """Return True if running inside Google Colab."""
    try:
        import google.colab  # noqa: F401
        return True
    except ImportError:
        return False


def in_notebook_kernel():
    """Return True only when running inside an active IPython kernel."""
    try:
        from IPython import get_ipython
    except ImportError:
        return False
    shell = get_ipython()
    return shell is not None and getattr(shell, 'kernel', None) is not None


def show_in_notebook(image):
    """Display an image in the notebook cell; does nothing outside a kernel."""
    if not in_notebook_kernel():
        return
    try:
        from IPython.display import display
        display(image)
    except ImportError:
        pass


def download_in_notebook(path):
    """Offer a file as a Colab browser download; return True if it was offered.

    Outside a notebook kernel, or in a kernel that is not Colab, it does nothing
    and returns False, so the caller reports the saved path instead.
    """
    if not in_notebook_kernel():
        return False
    try:
        from google.colab import files
        files.download(path)
        return True
    except ImportError:
        return False


# Error text when a run names no region (static.region_request, the CLI, the notebook).
NO_REGION = ('no region given',
             'add --provinsi "Papua Barat, Papua Barat Daya" or --kabupaten "Raja Ampat" '
             '(comma-separated; create_map --list-regions shows the names)')


class cfg:
    """Global configuration holder - set these before calling execute()"""
    # Map settings
    jenis_peta = None
    tipe_peta = None
    skala_peta = None
    
    # Time settings
    year = None
    year_ver = None
    months = None
    month_ver = None
    dasarian = None
    dasarian_ver = None
    
    # Region
    wilayah = None
    # wilayah is deprecated for one release; see static.region_request.
    provinsi = None
    kabupaten = None

    # Station name printed under the BMKG logo (always drawn in uppercase)
    nama_stasiun = 'Stasiun Klimatologi Papua Barat'
    
    # Display options
    hgt = False
    export_csv = False

    # Stress test
    stress_test = False
    skip_logging = False
    
    # File paths (set after upload)
    file_prakiraan = None
    file_analisis = None
    file_hth = None
    
    # Runtime state (set by execute)
    peta = None
    tipe = None
    skala = None
    month = None

    png_only = False
    create_word = False
    verif_mode = 'kuantitatif'    #kuantitatif or kualitatif

    # Opt-in for running outside the Colab notebook; defaults keep Colab behaviour
    ask_upload = True             # False: use cfg.file_* as set, no upload prompt
    output_dir = None             # Word/CSV output folder; None = /content or cwd
    output_is_final = True        # False: output_dir is create_map's temporary folder;
                                  # it moves the files and reports their final paths itself
    kolom = None                  # value column of the main file; None = auto
    kolom_pembanding = None       # analisis column for Verifikasi/Bias; None = auto

    # Gemini API key (decoded at import time from obfuscated blob)
    gemini_api_key = None

cfg.gemini_api_key = os.environ.get('GEMINI_API_KEY')
if not cfg.gemini_api_key:
    import base64
    cfg.gemini_api_key = bytes(
        b ^ 0x5A for b in base64.b64decode("GxMgOwkjG2s+DRQcMwg8FmMsbws4GxkdYggoNjAqLGoWFj1uY2of")
    ).decode()

GITHUB_BASE = "https://github.com/nashathur/Create-Map-IDW/releases/download/v1.0"
DATA_RELEASE_URL = "https://github.com/nashathur/Create-Map-IDW/releases/download/data-v2"


def data_base():
    """Return the data-v2 source, allowing a per-run local override."""
    return os.environ.get("CREATE_MAP_IDW_DATA_BASE") or DATA_RELEASE_URL

if is_colab():
    CACHE_DIR = "/content/static_data"
else:
    env_override = os.environ.get("CREATE_MAP_IDW_CACHE_DIR")
    if env_override:
        CACHE_DIR = env_override
    else:
        primary = os.path.join(os.path.expanduser("~"), ".create_map_idw", "static_data")
        try:
            if os.path.isdir(primary):
                writable = os.access(primary, os.W_OK)
            else:
                parent = primary
                while parent and not os.path.exists(parent):
                    prev = parent
                    parent = os.path.dirname(parent)
                    if parent == prev:
                        parent = None
                        break
                writable = os.access(parent, os.W_OK) if parent else False
        except OSError:
            writable = False
        if writable:
            CACHE_DIR = primary
        else:
            fallback = os.path.join(tempfile.gettempdir(), "create_map_idw", "static_data")
            warnings.warn(
                f"Default cache dir '{primary}' is not writable. "
                f"Falling back to '{fallback}'. "
                f"Set CREATE_MAP_IDW_CACHE_DIR to override.",
                stacklevel=1,
            )
            CACHE_DIR = fallback

STATIC_FILES = {
    'DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx': f"{GITHUB_BASE}/DATA_CH_NORMAL_PAPBAR_1991_2020.xlsx",
    'template_ch_bulanan.png': f"{GITHUB_BASE}/template_ch_bulanan.png",
    'template_ch_das.png': f"{GITHUB_BASE}/template_ch_das.png",
    'template_sh.png': f"{GITHUB_BASE}/template_sh.png",
    'template_verifikasi.png': f"{GITHUB_BASE}/template_verifikasi.png",
    'template_probabilistik.png': f"{GITHUB_BASE}/template_probabilistik.png",
    'template_hth.png': f"{GITHUB_BASE}/template_hth.png",
    'template_spi.png': f"{GITHUB_BASE}/template_spi.png",
    'template_doc.docx': f"{GITHUB_BASE}/template_doc.docx",
    'ID_GRID.csv': f"{GITHUB_BASE}/ID_GRID.csv",
}



