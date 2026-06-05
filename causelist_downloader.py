#!/usr/bin/env python3
"""
causelist_downloader.py
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Downloads ALL cause-list PDFs from:
    https://hcraj.nic.in/quick-causelist-jp/

Files are saved in an organised folder structure:
    downloads/
      └── YYYY-MM-DD/
            └── CourtXX_JudgeName_Type.pdf

Filters available (all optional – leave blank to download everything):
  - Court number
  - Judge name (partial match, case-insensitive)
  - Causelist type  (e.g. "Daily", "Supplementary")

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Dependencies:  pip install requests beautifulsoup4
"""

import re
import os
import sys
import time
import logging
import requests
from pathlib import Path
from datetime import datetime
from bs4 import BeautifulSoup

# ─── Configuration ────────────────────────────────────────────────────────────

BASE_URL    = "https://hcraj.nic.in/quick-causelist-jp/"
DOWNLOAD_DIR = Path(__file__).parent / "downloads"

# ─── Logging ──────────────────────────────────────────────────────────────────

def setup_logging(date_str: str):
    log_dir = Path(__file__).parent / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"causelist_{date_str}_{datetime.now().strftime('%H%M%S')}.log"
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

def safe_filename(text: str) -> str:
    """Strip characters that are invalid in Windows/Linux filenames."""
    return re.sub(r'[\\/*?:"<>|]', "_", text).strip()


def fetch_causelist_page(day: int, month: int, year: int) -> str | None:
    """POST to the site and return the response HTML."""
    payload = {"day": day, "month": month, "year": year}
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": BASE_URL,
        "Origin": "https://hcraj.nic.in",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    try:
        response = requests.post(BASE_URL, data=payload, headers=headers, timeout=30)
        response.raise_for_status()
        return response.text
    except requests.RequestException as exc:
        logging.error(f"❌  Network error while fetching causelist page: {exc}")
        return None


def parse_causelist_table(html: str) -> list[dict]:
    """
    Parse the HTML table and return a list of row dicts:
      {court, judge, cl_type, pdf_path_b64}
    """
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id="causelist-table")
    if not table:
        # Try generic table search
        table = soup.find("table")

    if not table:
        logging.warning("⚠️  No causelist table found in the response.")
        return []

    rows = []
    for tr in table.find_all("tr")[1:]:          # skip header row
        cols = tr.find_all("td")
        if len(cols) < 3:
            continue

        court    = cols[0].get_text(strip=True)
        judge    = cols[1].get_text(strip=True)
        type_col = cols[2]

        # Each link inside the type column is one causelist type
        links = type_col.find_all("a", attrs={"data-pdfpath": True})
        for link in links:
            cl_type     = link.get_text(strip=True)
            pdf_path_b64 = link["data-pdfpath"]
            rows.append({
                "court":        court,
                "judge":        judge,
                "cl_type":      cl_type,
                "pdf_path_b64": pdf_path_b64,
            })

        # Fallback: if there are no data-pdfpath links, look for href links
        if not links:
            for link in type_col.find_all("a", href=True):
                cl_type = link.get_text(strip=True)
                href    = link["href"]
                rows.append({
                    "court":   court,
                    "judge":   judge,
                    "cl_type": cl_type,
                    "href":    href,
                    "pdf_path_b64": None,
                })

    return rows


def download_pdf(row: dict, save_dir: Path, session: requests.Session) -> bool:
    """Download a single PDF and save it."""

    court    = safe_filename(row["court"])
    judge    = safe_filename(row["judge"])
    cl_type  = safe_filename(row["cl_type"])
    filename = f"Court{court}_{judge}_{cl_type}.pdf"
    save_path = save_dir / filename

    if save_path.exists():
        logging.info(f"  ⏭️  Already exists – skipping: {filename}")
        return True

    # Build the download URL
    if row.get("pdf_path_b64"):
        url = f"{BASE_URL}?path={row['pdf_path_b64']}"
    elif row.get("href"):
        url = row["href"]
        if not url.startswith("http"):
            url = "https://hcraj.nic.in" + url
    else:
        logging.warning(f"  ⚠️  No download URL found for: {filename}")
        return False

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": BASE_URL,
    }

    try:
        resp = session.get(url, headers=headers, timeout=60, stream=True)
        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "")
        if "pdf" not in content_type.lower() and len(resp.content) < 100:
            logging.warning(f"  ⚠️  Response may not be a PDF (Content-Type: {content_type})")

        with open(save_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

        size_kb = save_path.stat().st_size / 1024
        logging.info(f"  ✅  Saved: {filename}  ({size_kb:.1f} KB)")
        return True

    except requests.RequestException as exc:
        logging.error(f"  ❌  Download failed for {filename}: {exc}")
        return False


# ─── Filters ──────────────────────────────────────────────────────────────────

def matches_filter(row: dict, court_filter: str, judge_filter: str, type_filter: str) -> bool:
    if court_filter and court_filter.strip():
        if court_filter.strip().lower() not in row["court"].lower():
            return False
    if judge_filter and judge_filter.strip():
        if judge_filter.strip().lower() not in row["judge"].lower():
            return False
    if type_filter and type_filter.strip():
        if type_filter.strip().lower() not in row["cl_type"].lower():
            return False
    return True


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    today = datetime.now()
    day   = today.day
    month = today.month
    year  = today.year
    date_str = today.strftime("%Y-%m-%d")

    log_file = setup_logging(date_str)

    print()
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║        RAJASTHAN HIGH COURT – JAIPUR BENCH CAUSELIST         ║")
    print("║                     BULK DOWNLOADER                          ║")
    print("╚══════════════════════════════════════════════════════════════╝")
    print()
    print(f"  📅  Downloading cause lists for: {date_str}")
    print()

    # ── Optional filters ────────────────────────────────────────────────────
    print("  Filters (press Enter to skip / download ALL):")
    court_filter = input("  Filter by Court No.    (e.g. 1, 5, 12) : ").strip()
    judge_filter = input("  Filter by Judge name   (partial match)  : ").strip()
    type_filter  = input("  Filter by Type         (e.g. Daily, S)  : ").strip()
    print()

    # ── Save directory ───────────────────────────────────────────────────────
    save_dir = DOWNLOAD_DIR / date_str
    save_dir.mkdir(parents=True, exist_ok=True)
    logging.info(f"📁  Saving PDFs to: {save_dir}")
    logging.info(f"📋  Log file:       {log_file}")
    print()

    # ── Fetch causelist page ─────────────────────────────────────────────────
    logging.info(f"🌐  Fetching causelist for {day:02d}/{month:02d}/{year} …")
    html = fetch_causelist_page(day, month, year)

    if not html:
        logging.error("❌  Failed to fetch the causelist page. Aborting.")
        sys.exit(1)

    # ── Parse table ──────────────────────────────────────────────────────────
    rows = parse_causelist_table(html)

    if not rows:
        logging.warning("⚠️  No entries found in the causelist table for today.")
        logging.info("    This may mean cause lists haven't been uploaded yet,")
        logging.info("    or the date is a holiday / weekend.")
        sys.exit(0)

    logging.info(f"📊  Found {len(rows)} causelist entries in total.")

    # ── Apply filters ────────────────────────────────────────────────────────
    filtered = [r for r in rows if matches_filter(r, court_filter, judge_filter, type_filter)]
    logging.info(f"🔍  After filters: {len(filtered)} entries to download.")
    print()

    if not filtered:
        logging.warning("⚠️  No entries match the given filters. Nothing to download.")
        sys.exit(0)

    # ── Print summary table ──────────────────────────────────────────────────
    print(f"  {'Court':<10} {'Type':<16} {'Judge'}")
    print(f"  {'─'*10} {'─'*16} {'─'*45}")
    for r in filtered:
        print(f"  {r['court']:<10} {r['cl_type']:<16} {r['judge'][:60]}")
    print()

    # ── Download ─────────────────────────────────────────────────────────────
    session  = requests.Session()
    success  = 0
    failed   = 0
    skipped  = 0

    for idx, row in enumerate(filtered, 1):
        logging.info(
            f"[{idx}/{len(filtered)}]  Court {row['court']}  |  "
            f"{row['cl_type']}  |  {row['judge'][:50]}"
        )
        result = download_pdf(row, save_dir, session)
        if result:
            # distinguish skipped vs downloaded by checking file modified time
            save_path = save_dir / f"Court{safe_filename(row['court'])}_{safe_filename(row['judge'])}_{safe_filename(row['cl_type'])}.pdf"
            if save_path.exists() and (time.time() - save_path.stat().st_mtime) > 5:
                skipped += 1
            else:
                success += 1
        else:
            failed += 1
        time.sleep(0.5)   # polite delay between requests

    # ── Summary ──────────────────────────────────────────────────────────────
    print()
    print("═" * 60)
    print(f"  ✅  Downloaded : {success}")
    print(f"  ⏭️   Skipped   : {skipped}  (already existed)")
    print(f"  ❌  Failed     : {failed}")
    print(f"  📁  Folder     : {save_dir}")
    print("═" * 60)
    print()

    if success > 0 or skipped > 0:
        # Open the downloads folder in Explorer
        try:
            os.startfile(save_dir)
        except Exception:
            pass

    input("  Press Enter to exit …")


if __name__ == "__main__":
    main()
