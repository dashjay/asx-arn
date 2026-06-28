"""Shared configuration: company identifiers, endpoints and on-disk paths."""

from __future__ import annotations

from pathlib import Path

# --- Company / data source -------------------------------------------------

COMPANY_NAME = "Aldoro Resources"
ASX_CODE = "ARN"

# WebLink investor-relations backend used by aldororesources.com.
# The public site is a Vue app that calls this JSON endpoint.
HEADLINE_URL = (
    "https://wcsecure.weblink.com.au/clients/aldororesources/headlinejson.aspx"
)

# Announcements exist from this year onward (matches the website's year picker).
FIRST_YEAR = 2018

# Polite scraping defaults.
USER_AGENT = (
    "aldoro-arn-research/1.0 (+https://github.com/; announcement archiver)"
)
REQUEST_TIMEOUT = 60  # seconds
REQUEST_DELAY = 0.6   # seconds between PDF downloads

# --- On-disk layout --------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
PDF_DIR = DATA_DIR / "pdf"          # gitignored: large, reproducible
TEXT_DIR = DATA_DIR / "text"        # gitignored: extraction cache
MANIFEST_PATH = DATA_DIR / "manifest.json"
SUMMARY_DIR = REPO_ROOT / "summaries"


def quarter_of(month: int) -> int:
    """Map a 1-12 month to its calendar quarter (1-4)."""
    return (month - 1) // 3 + 1


def ensure_dirs() -> None:
    for d in (DATA_DIR, PDF_DIR, TEXT_DIR, SUMMARY_DIR):
        d.mkdir(parents=True, exist_ok=True)
