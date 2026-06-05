#!/usr/bin/env python3
"""
jodhpur_hc_downloader.py
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Downloads Rajasthan High Court – Principal Seat Jodhpur causelists.

How it works:
  1. POST to https://hcraj.nic.in/quick-causelist-jdp/
     with  day=<D> & month=<M> & year=<YYYY>
  2. Parse response HTML – each row has <a class="view-button"
     data-pdfpath="<BASE64>"> buttons (D = Daily, S = Supplementary)
  3. Decode base64 path, download via:
     GET https://hcraj.nic.in/quick-causelist-jdp/?path=<BASE64>

Files saved to:
  downloads_jodhpur_hc/
    └── YYYY-MM-DD/
          └── Court_<N>_<Judges>_<Type>.pdf

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Dependencies: pip install requests beautifulsoup4
"""

import os
import re
import sys
import time
import base64
import logging
import requests
from pathlib import Path
from datetime import datetime
from bs4 import BeautifulSoup

# ─── Configuration ────────────────────────────────────────────────────────────

BASE_URL  = "https://hcraj.nic.in/quick-causelist-jdp/"
SAVE_DIR  = Path(__file__).parent / "downloads_jodhpur_hc"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
    "Origin":  "https://hcraj.nic.in",
}

TYPE_LABELS = {
    "D": "Daily",
    "S": "Supplementary",
}

# ─── Logging ──────────────────────────────────────────────────────────────────

def setup_logging(date_str: str) -> Path:
    log_dir  = Path(__file__).parent / "logs_jodhpur_hc"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"jdp_{date_str}_{datetime.now().strftime('%H%M%S')}.log"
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


# ─── Helpers ──────────────────────────────────────────────────────────────────

def safe_filename(text: str, max_len: int = 60) -> str:
    """Strip illegal characters and shorten for use in file names."""
    text = re.sub(r'[\\/:*?"<>|,]', "_", text)
    text = re.sub(r'\s+', "_", text.strip())
    return text[:max_len]


def fetch_table(session: requests.Session, day: int, month: int, year: int) -> str | None:
    """POST to the quick-causelist page and return the HTML response."""
    payload = {"day": day, "month": month, "year": year}
    try:
        resp = session.post(BASE_URL, data=payload, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        return resp.text
    except requests.RequestException as exc:
        logging.error(f"  ❌  Failed to fetch causelist table: {exc}")
        return None


def parse_rows(html: str):
    """
    Parse the DataTable HTML response.

    Each row looks like:
      <tr>
        <td>1</td>
        <td>THE JUSTICE ACTING CHIEF JUSTICE</td>
        <td>
          <a class="btn btn-primary view-button" data-type="D"
             data-pdfpath="<BASE64>">D</a>
          <a class="btn btn-primary view-button" data-type="S"
             data-pdfpath="<BASE64>">S</a>
        </td>
      </tr>

    Yields dicts: {court_no, judges, btn_type, pdfpath_b64}
    """
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select("table tbody tr")

    if not rows:
        # Try alternate selector (sometimes wrapped differently)
        rows = soup.select("tr")

    for row in rows:
        cells = row.find_all("td")
        if len(cells) < 3:
            continue
        court_no = cells[0].get_text(strip=True)
        judges   = cells[1].get_text(strip=True)
        buttons  = cells[2].find_all("a", class_="view-button")
        for btn in buttons:
            btn_type = btn.get("data-type", btn.get_text(strip=True)).upper()
            pdfpath  = btn.get("data-pdfpath", "")
            if pdfpath:
                yield {
                    "court_no": court_no,
                    "judges":   judges,
                    "btn_type": btn_type,
                    "pdfpath":  pdfpath,
                }


def download_pdf(
    session: requests.Session,
    pdfpath_b64: str,
    save_path: Path,
    label: str,
) -> str:
    """
    Download a single PDF using the base64-encoded path parameter.
    Returns: 'ok' | 'skipped' | 'missing' | 'error'
    """
    if save_path.exists():
        logging.info(f"  ⏭️  Already exists – skipping: {save_path.name}")
        return "skipped"

    url = f"{BASE_URL}?path={pdfpath_b64}"
    try:
        resp = session.get(url, headers=HEADERS, timeout=60, stream=True)

        if resp.status_code == 404:
            logging.warning(f"  ⚠️  Not found (404): {label}")
            return "missing"

        resp.raise_for_status()

        # Sanity-check: must be a PDF (or close enough)
        content_type = resp.headers.get("Content-Type", "")
        first_chunk  = b""
        chunks       = []
        for chunk in resp.iter_content(chunk_size=8192):
            if not first_chunk:
                first_chunk = chunk
            chunks.append(chunk)

        if first_chunk and not first_chunk.startswith(b"%PDF"):
            logging.warning(f"  ⚠️  Response is not a PDF for: {label}")
            return "missing"

        with open(save_path, "wb") as f:
            for chunk in chunks:
                f.write(chunk)

        size_kb = save_path.stat().st_size / 1024
        if size_kb < 1:
            save_path.unlink(missing_ok=True)
            logging.warning(f"  ⚠️  File too small ({size_kb:.1f} KB): {label}")
            return "missing"

        logging.info(f"  ✅  Saved: {save_path.name}  ({size_kb:.1f} KB)")
        return "ok"

    except requests.RequestException as exc:
        logging.error(f"  ❌  Download failed for {label}: {exc}")
        return "error"


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    today    = datetime.now()
    date_str = today.strftime("%Y-%m-%d")
    disp_str = today.strftime("%d-%m-%Y")

    log_file = setup_logging(date_str)

    print()
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║   RAJASTHAN HIGH COURT – JODHPUR CAUSELIST DOWNLOADER       ║")
    print("╚══════════════════════════════════════════════════════════════╝")
    print()
    print(f"  📅  Downloading cause lists for: {disp_str}")
    print(f"  📋  Log: {log_file}")
    print()

    save_dir = SAVE_DIR / date_str
    save_dir.mkdir(parents=True, exist_ok=True)
    logging.info(f"📁  Saving PDFs to: {save_dir}")

    session = requests.Session()

    # ── Step 1: Fetch the table ──────────────────────────────────────────────
    logging.info(f"  🌐  Fetching causelist table for {disp_str} …")
    html = fetch_table(session, today.day, today.month, today.year)

    if not html:
        print()
        print("  ❌  Could not retrieve the causelist table. Exiting.")
        input("  Press Enter to exit …")
        return

    # Quick sanity check
    if "view-button" not in html and "pdfpath" not in html:
        logging.warning("  ⚠️  No download buttons found in the response.")
        logging.warning("      The court may not have published today's causelist yet.")
        print()
        input("  Press Enter to exit …")
        return

    # ── Step 2: Parse rows and download ─────────────────────────────────────
    results    = {"ok": 0, "skipped": 0, "missing": 0, "error": 0}
    downloaded = []

    for item in parse_rows(html):
        court_no  = item["court_no"]
        judges    = item["judges"]
        btn_type  = item["btn_type"]
        pdfpath   = item["pdfpath"]
        type_lbl  = TYPE_LABELS.get(btn_type, btn_type)

        label     = f"Court {court_no} – {judges[:50]} ({type_lbl})"
        fname     = f"Court_{court_no}_{safe_filename(judges)}_{type_lbl}.pdf"
        save_path = save_dir / fname

        logging.info(f"  📄  {label}")
        status = download_pdf(session, pdfpath, save_path, label)
        results[status] += 1
        if status == "ok":
            downloaded.append(save_path.name)
        time.sleep(0.3)

    # ── Step 3: Summary ──────────────────────────────────────────────────────
    print()
    print("═" * 60)
    print(f"  ✅  Downloaded : {results['ok']}")
    print(f"  ⏭️   Skipped   : {results['skipped']}  (already existed)")
    print(f"  ⚠️   Not found  : {results['missing']}  (not yet published)")
    print(f"  ❌  Failed     : {results['error']}")
    print(f"  📁  Folder     : {save_dir}")
    print("═" * 60)
    print()

    if downloaded:
        print("  📄  Files downloaded:")
        for f in downloaded:
            print(f"       • {f}")
        print()

    if results["ok"] > 0 or results["skipped"] > 0:
        try:
            os.startfile(save_dir)
        except Exception:
            pass

    input("  Press Enter to exit …")


if __name__ == "__main__":
    main()
