#!/usr/bin/env python3
"""
supreme_court_downloader.py
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Downloads Supreme Court of India cause-list PDFs.

URL Pattern (no CAPTCHA, no login required):
  https://api.sci.gov.in/jonew/cl/YYYY-MM-DD/[TYPE].pdf
  https://api.sci.gov.in/jonew/cl/advance/YYYY-MM-DD/[TYPE].pdf

List types downloaded:
  M_J_1   – Miscellaneous / Bench 1
  M_J_2   – Miscellaneous / Bench 2
  M_C_1   – Chamber Matters 1
  M_C_2   – Chamber Matters 2
  M_S_1   – Single-Judge Matters
  M_S_2   – Single-Judge Matters 2
  M_R_1   – Registrar Matters
  M_CC_1  – Constitution Bench / Special
  advance/M_J – Advance Cause List

Files saved to:
  downloads_supreme_court/
    └── YYYY-MM-DD/
          └── [TYPE].pdf

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Dependencies: pip install requests
"""

import os
import sys
import time
import logging
import requests
from pathlib import Path
from datetime import datetime

# ─── Configuration ────────────────────────────────────────────────────────────

API_BASE   = "https://api.sci.gov.in/jonew/cl"
SAVE_DIR   = Path(__file__).parent / "downloads_supreme_court"

# All known causelist types at the Supreme Court
# Format: (subfolder_or_None, filename_stem, friendly_label)
CL_TYPES = [
    (None,      "M_J_1",   "Main Miscellaneous Bench-1"),
    (None,      "M_J_2",   "Main Miscellaneous Bench-2"),
    (None,      "M_C_1",   "Chamber Matters-1"),
    (None,      "M_C_2",   "Chamber Matters-2"),
    (None,      "M_S_1",   "Single Judge-1"),
    (None,      "M_S_2",   "Single Judge-2"),
    (None,      "M_R_1",   "Registrar Matters"),
    (None,      "M_CC_1",  "Constitution/Special Bench-1"),
    (None,      "F_J_1",   "Forenoon Bench-1"),
    ("advance", "M_J",     "Advance Cause List"),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.sci.gov.in/cause-list",
}

# ─── Logging ──────────────────────────────────────────────────────────────────

def setup_logging(date_str: str):
    log_dir = Path(__file__).parent / "logs_supreme_court"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"sc_{date_str}_{datetime.now().strftime('%H%M%S')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return log_file


# ─── Download ─────────────────────────────────────────────────────────────────

def build_url(date_str: str, subfolder: str | None, stem: str) -> str:
    """Build the PDF URL for a given date and type."""
    if subfolder:
        return f"{API_BASE}/{subfolder}/{date_str}/{stem}.pdf"
    return f"{API_BASE}/{date_str}/{stem}.pdf"


def download_pdf(url: str, save_path: Path, session: requests.Session, label: str) -> str:
    """
    Download a single PDF.
    Returns: 'ok' | 'skipped' | 'missing' | 'error'
    """
    if save_path.exists():
        logging.info(f"  ⏭️  Already exists – skipping: {save_path.name}")
        return "skipped"

    try:
        resp = session.get(url, headers=HEADERS, timeout=60, stream=True)

        if resp.status_code == 404:
            logging.warning(f"  ⚠️  Not published yet (404): {label}")
            return "missing"

        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "")
        if "pdf" not in content_type.lower() and resp.headers.get("Content-Length", "1") == "0":
            logging.warning(f"  ⚠️  Empty/non-PDF response for: {label}")
            return "missing"

        with open(save_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

        size_kb = save_path.stat().st_size / 1024
        if size_kb < 1:
            # Suspiciously small – probably an error page
            save_path.unlink(missing_ok=True)
            logging.warning(f"  ⚠️  File too small ({size_kb:.1f} KB) – not a real PDF: {label}")
            return "missing"

        logging.info(f"  ✅  Saved: {save_path.name}  ({size_kb:.1f} KB)")
        return "ok"

    except requests.RequestException as exc:
        logging.error(f"  ❌  Download failed for {label}: {exc}")
        return "error"


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    today    = datetime.now()
    date_str = today.strftime("%Y-%m-%d")          # API format
    disp_str = today.strftime("%d-%m-%Y")          # display

    log_file = setup_logging(date_str)

    print()
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║         SUPREME COURT OF INDIA – CAUSELIST DOWNLOADER       ║")
    print("╚══════════════════════════════════════════════════════════════╝")
    print()
    print(f"  📅  Downloading cause lists for: {disp_str}")
    print(f"  📋  Log: {log_file}")
    print()

    save_dir = SAVE_DIR / date_str
    save_dir.mkdir(parents=True, exist_ok=True)
    logging.info(f"📁  Saving PDFs to: {save_dir}")

    session = requests.Session()
    results = {"ok": 0, "skipped": 0, "missing": 0, "error": 0}

    for subfolder, stem, label in CL_TYPES:
        url       = build_url(date_str, subfolder, stem)
        filename  = f"SC_{date_str}_{stem}.pdf"
        save_path = save_dir / filename
        logging.info(f"  🔗  {label:35s}  →  {url}")
        status = download_pdf(url, save_path, session, label)
        results[status] += 1
        time.sleep(0.4)

    print()
    print("═" * 60)
    print(f"  ✅  Downloaded : {results['ok']}")
    print(f"  ⏭️   Skipped   : {results['skipped']}  (already existed)")
    print(f"  ⚠️   Not found  : {results['missing']}  (not yet published)")
    print(f"  ❌  Failed     : {results['error']}")
    print(f"  📁  Folder     : {save_dir}")
    print("═" * 60)
    print()

    if results["ok"] > 0 or results["skipped"] > 0:
        try:
            os.startfile(save_dir)
        except Exception:
            pass

    input("  Press Enter to exit …")


if __name__ == "__main__":
    main()
