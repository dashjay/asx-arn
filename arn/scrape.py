"""Incremental scraper for Aldoro Resources ASX announcements.

Fetches the per-year headline index from the WebLink JSON endpoint, then
downloads each announcement PDF that is not already present. A manifest
(``data/manifest.json``) records every announcement's metadata so subsequent
runs only fetch what is new.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import config


# ---------------------------------------------------------------------------
# Manifest helpers
# ---------------------------------------------------------------------------


def load_manifest() -> dict:
    if config.MANIFEST_PATH.exists():
        with config.MANIFEST_PATH.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    return {
        "company": config.COMPANY_NAME,
        "asx_code": config.ASX_CODE,
        "generated_at": None,
        "announcements": {},
    }


def save_manifest(manifest: dict) -> None:
    config.ensure_dirs()
    manifest["generated_at"] = datetime.now(timezone.utc).isoformat()
    # Sort announcements newest first for human-friendly diffs.
    anns = manifest.get("announcements", {})
    ordered = dict(
        sorted(
            anns.items(),
            key=lambda kv: (kv[1].get("date", ""), kv[1].get("time", "")),
            reverse=True,
        )
    )
    manifest["announcements"] = ordered
    with config.MANIFEST_PATH.open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def slugify(text: str, max_len: int = 70) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = text.strip("-")
    if len(text) > max_len:
        text = text[:max_len].rstrip("-")
    return text or "untitled"


def _fmt_date(yyyymmdd: str) -> str:
    """20260625 -> 2026-06-25 (best effort)."""
    if len(yyyymmdd) == 8 and yyyymmdd.isdigit():
        return f"{yyyymmdd[0:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:8]}"
    return yyyymmdd


def _fmt_time(hhmmss: str) -> str:
    if len(hhmmss) == 6 and hhmmss.isdigit():
        return f"{hhmmss[0:2]}:{hhmmss[2:4]}:{hhmmss[4:6]}"
    return hhmmss


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": config.USER_AGENT})
    return s


# ---------------------------------------------------------------------------
# Index fetching
# ---------------------------------------------------------------------------


def fetch_year_headlines(session: requests.Session, year: int) -> list[dict]:
    """Return all headline records for a year, following pagination."""
    headlines: list[dict] = []
    page = 1
    total_pages = 1
    while page <= total_pages:
        params = {"category": "all", "year": year, "pageNumber": page}
        resp = session.get(
            config.HEADLINE_URL, params=params, timeout=config.REQUEST_TIMEOUT
        )
        resp.raise_for_status()
        data = resp.json().get("WebLinkHeadlineData", {})
        total_pages = int(data.get("totalPages", 1) or 1)
        headlines.extend(data.get("headlines", []) or [])
        page += 1
    return headlines


def discover(session: requests.Session, years: list[int]) -> list[dict]:
    """Build normalized announcement records for the given years."""
    records: list[dict] = []
    for year in years:
        raw = fetch_year_headlines(session, year)
        print(f"  {year}: {len(raw)} announcements")
        for h in raw:
            date = _fmt_date(str(h.get("date", "")))
            try:
                month = int(date[5:7])
            except (ValueError, IndexError):
                month = 0
            title = (h.get("HeadlineText") or "").strip()
            records.append(
                {
                    "headlineid": str(h.get("headlineid")),
                    "date": date,
                    "time": _fmt_time(str(h.get("time", ""))),
                    "year": year,
                    "quarter": config.quarter_of(month) if month else None,
                    "title": title,
                    "pages": h.get("pages"),
                    "slug": slugify(title),
                    "source_url": h.get("pdfLink"),
                }
            )
    return records


# ---------------------------------------------------------------------------
# Downloading
# ---------------------------------------------------------------------------


def _pdf_relpath(rec: dict) -> str:
    fname = f"{rec['date']}_{rec['headlineid']}_{rec['slug']}.pdf"
    return str(Path("data/pdf") / str(rec["year"]) / fname)


def download_pdf(session: requests.Session, rec: dict, force: bool = False) -> dict:
    """Download a single announcement PDF; return the manifest entry."""
    relpath = _pdf_relpath(rec)
    abspath = config.REPO_ROOT / relpath
    entry = dict(rec)
    entry["pdf_path"] = relpath

    if abspath.exists() and abspath.stat().st_size > 0 and not force:
        data = abspath.read_bytes()
        entry.update(
            downloaded=True,
            bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
        )
        return entry

    abspath.parent.mkdir(parents=True, exist_ok=True)
    resp = session.get(
        rec["source_url"], timeout=config.REQUEST_TIMEOUT, allow_redirects=True
    )
    resp.raise_for_status()
    content = resp.content
    abspath.write_bytes(content)
    entry.update(
        downloaded=True,
        bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        pdf_url=resp.url,
    )
    time.sleep(config.REQUEST_DELAY)
    return entry


def run(years: list[int] | None = None, force: bool = False) -> dict:
    """Discover and download announcements, updating the manifest."""
    config.ensure_dirs()
    current_year = datetime.now(timezone.utc).year
    if years is None:
        years = list(range(config.FIRST_YEAR, current_year + 1))

    session = _session()
    print(f"Discovering announcements for years: {years[0]}-{years[-1]}")
    records = discover(session, years)
    print(f"Found {len(records)} announcements total.")

    manifest = load_manifest()
    anns = manifest.setdefault("announcements", {})

    new_count = 0
    for i, rec in enumerate(records, 1):
        hid = rec["headlineid"]
        already = hid in anns and anns[hid].get("downloaded") and not force
        relpath = _pdf_relpath(rec)
        on_disk = (config.REPO_ROOT / relpath).exists()
        if already and on_disk:
            # Refresh metadata but skip re-download.
            anns[hid].update({k: rec[k] for k in ("title", "pages", "quarter")})
            continue
        try:
            entry = download_pdf(session, rec, force=force)
            anns[hid] = entry
            new_count += 1
            print(f"  [{i}/{len(records)}] downloaded {rec['date']} {rec['title'][:60]}")
        except Exception as exc:  # noqa: BLE001 - keep going on individual failures
            print(f"  [{i}/{len(records)}] FAILED {rec['date']} {rec['title'][:50]}: {exc}")
            entry = dict(rec)
            entry["pdf_path"] = relpath
            entry["downloaded"] = False
            entry["error"] = str(exc)
            anns.setdefault(hid, entry)

    save_manifest(manifest)
    print(f"Done. {new_count} new file(s) downloaded. Manifest: {config.MANIFEST_PATH}")
    return manifest
