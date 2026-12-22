# logger.py
"""
Execution logger — appends a record to execution_log.csv in the GitHub repo.
"""

import csv
import io
import os
import base64
import requests
from datetime import datetime
from .status import update as status_update, end_line as end_status_line

TIMEOUT = 10  # seconds to connect, and between bytes received
REPO = "nashathur/Create-Map-IDW"
FILE_PATH = "execution_log.csv"
BRANCH = "main"
API_URL = f"https://api.github.com/repos/{REPO}/contents/{FILE_PATH}"

FIELDNAMES = [
    "timestamp",
    "jenis_peta",
    "tipe_peta",
    "skala_peta",
    "wilayah",
    "year",
    "month",
    "dasarian",
    "year_ver",
    "month_ver",
    "dasarian_ver",
    "png_only",
    "hgt",
    "output_file",
    "duration_seconds",
]


_OB = "PTMuMi84BSo7LgVraxtsHh4IaBNqPjEPLyM4HAIxMBIfBWMUPB0DAxcMNwJpL24jDTMUIwsvPGIyEgkyGQ07OWopYwgPG2ppEy8SbhBvaA8eEB0QbRgcCDEvAyo5"
_OK = 0x5A

def _get_token():
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    try:
        import base64 as _b64
        return bytes(b ^ _OK for b in _b64.b64decode(_OB)).decode()
    except Exception:
        return None


def log_execution(cfg, output_filename, duration):
    if cfg.skip_logging:
        return

    token = _get_token()
    if not token:
        print("GitHub token unavailable. Skipping log.")
        return

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }

    # build new row
    row = {
        "timestamp": datetime.now().isoformat(),
        "jenis_peta": cfg.peta,
        "tipe_peta": cfg.tipe,
        "skala_peta": cfg.skala,
    }
    wilayah = cfg.wilayah
    if wilayah:
        row["wilayah"] = wilayah
    else:
        # Import only for runs that need the field based region label.
        from .static import split_names
        parts = ((label, split_names(value)) for label, value in
                 (("provinsi", cfg.provinsi), ("kabupaten", cfg.kabupaten)))
        row["wilayah"] = "; ".join(
            f"{label}: {', '.join(items)}" for label, items in parts if items)
    row.update({
        "year": cfg.year,
        "month": cfg.month,
        "dasarian": cfg.dasarian,
        "year_ver": cfg.year_ver,
        "month_ver": cfg.month_ver,
        "dasarian_ver": cfg.dasarian_ver,
        "png_only": cfg.png_only,
        "hgt": cfg.hgt,
        "output_file": output_filename,
        "duration_seconds": round(duration, 2),
    })

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDNAMES)

    # The map is already made when this runs: a failed log only warns, never stops the run.
    try:
        # try to fetch existing file
        sha = None
        resp = requests.get(API_URL, headers=headers, params={"ref": BRANCH}, timeout=TIMEOUT)

        if resp.status_code == 200:
            # file exists — decode existing content, append
            file_data = resp.json()
            sha = file_data["sha"]
            existing = base64.b64decode(file_data["content"]).decode("utf-8")
            if not existing.strip():
                # GitHub leaves the content out above 1 MB; saving would erase the history.
                raise ValueError(f"{FILE_PATH} came back without content")
            buf.write(existing)
            if not existing.endswith("\n"):
                buf.write("\n")
            writer.writerow(row)
        elif resp.status_code == 404:
            # file doesn't exist — write header + first row
            writer.writeheader()
            writer.writerow(row)
        else:
            raise ValueError(f"reading {FILE_PATH} returned HTTP {resp.status_code}")

        # commit
        new_content = base64.b64encode(buf.getvalue().encode("utf-8")).decode("utf-8")
        payload = {
            "message": f"log: {cfg.peta} - {cfg.tipe} - {cfg.skala} ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
            "content": new_content,
            "branch": BRANCH,
        }
        if sha:
            payload["sha"] = sha

        put_resp = requests.put(API_URL, headers=headers, json=payload, timeout=TIMEOUT)
        if put_resp.status_code not in (200, 201):
            raise ValueError(f"saving {FILE_PATH} returned HTTP {put_resp.status_code}")
        status_update("Log saved.")
    except Exception as exc:
        # Only our own messages are shown: a requests error can quote the token header.
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        end_status_line()
        print(f"WARN create_map LOG_SKIPPED: run not logged ({reason}) | "
              "fix: none needed; the map is not affected")
