"""PDF -> plain text extraction with an on-disk cache."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from . import config


def text_path_for(rec: dict) -> Path:
    fname = f"{rec['date']}_{rec['headlineid']}_{rec['slug']}.txt"
    return config.TEXT_DIR / str(rec["year"]) / fname


def extract_pdf_text(pdf_path: Path) -> str:
    """Extract text from a PDF, returning a best-effort plain-text string."""
    try:
        reader = PdfReader(str(pdf_path))
    except Exception as exc:  # noqa: BLE001
        return f"[extraction-error: {exc}]"

    parts: list[str] = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception as exc:  # noqa: BLE001
            parts.append(f"[page-error: {exc}]")
    return "\n".join(parts).strip()


def get_text(rec: dict, force: bool = False) -> str:
    """Return cached extracted text for a manifest record, extracting if needed."""
    tpath = text_path_for(rec)
    if tpath.exists() and not force:
        return tpath.read_text(encoding="utf-8")

    pdf_path = config.REPO_ROOT / rec["pdf_path"]
    if not pdf_path.exists():
        return ""
    text = extract_pdf_text(pdf_path)
    tpath.parent.mkdir(parents=True, exist_ok=True)
    tpath.write_text(text, encoding="utf-8")
    return text
