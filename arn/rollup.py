"""Quarterly and annual rollup summaries.

For a given year, group announcements by calendar quarter and write a synthesis
to ``summaries/<year>/Q<n>.md``. An annual summary (``<year>-annual.md``) is
written once the year is complete (or when forced) -- mirroring the request to
write the yearly summary at year end.

Like the per-file step, this uses the LLM when configured and otherwise builds
a structured digest from the manifest and per-file summaries.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import config, extract, llm, scrape, summarize


QUARTER_MONTHS = {1: "Jan-Mar", 2: "Apr-Jun", 3: "Jul-Sep", 4: "Oct-Dec"}

# Routine administrative announcements that rarely carry research signal.
_ADMIN_KEYWORDS = (
    "application for quotation",
    "cleansing",
    "trading halt",
    "change of director",
    "change in substantial",
    "becoming a substantial",
    "ceasing to be a substantial",
    "appendix 2a",
    "appendix 3",
    "appendix 4g",
    "notice of",
    "results of meeting",
    "proxy form",
    "dividend",
    "half year accounts",
    "change of address",
    "company secretary",
)


def _is_admin(title: str) -> bool:
    low = title.lower()
    return any(k in low for k in _ADMIN_KEYWORDS)


def _year_announcements(manifest: dict, year: int) -> list[dict]:
    anns = [
        a
        for a in manifest.get("announcements", {}).values()
        if a.get("year") == year and a.get("downloaded")
    ]
    return sorted(anns, key=lambda a: (a.get("date", ""), a.get("time", "")))


def _rel_link(from_path: Path, rec: dict) -> str:
    target = summarize.summary_path_for(rec)
    try:
        rel = target.relative_to(from_path.parent)
    except ValueError:
        rel = Path(target.name)
    return str(rel)


# ---------------------------------------------------------------------------
# Extractive digest
# ---------------------------------------------------------------------------


def _collect_highlights(rec: dict, max_lines: int = 4) -> list[str]:
    text = extract.get_text(rec)
    if not text:
        return []
    lines = summarize._clean_lines(text)
    hl = summarize._extract_highlights(lines)
    return hl[:max_lines]


def _build_digest(year: int, quarter: int | None, anns: list[dict], out_path: Path) -> str:
    if quarter is None:
        scope = f"{year} (full year)"
    else:
        scope = f"{year} Q{quarter} ({QUARTER_MONTHS[quarter]})"

    dates = [a["date"] for a in anns if a.get("date")]
    date_range = f"{dates[0]} to {dates[-1]}" if dates else "n/a"
    substantive = [a for a in anns if not _is_admin(a["title"])]
    admin = [a for a in anns if _is_admin(a["title"])]

    parts: list[str] = []
    parts.append(
        f"{config.COMPANY_NAME} (ASX: {config.ASX_CODE}) released "
        f"**{len(anns)} announcements** during {scope} "
        f"({date_range}). Of these, {len(substantive)} were market/operational "
        f"updates and {len(admin)} were administrative filings."
    )
    parts.append("")

    parts.append("## Key developments")
    parts.append("")
    if substantive:
        for a in substantive:
            link = _rel_link(out_path, a)
            parts.append(f"### {a['date']} — [{a['title']}]({link})")
            hl = _collect_highlights(a)
            if hl:
                for h in hl:
                    parts.append(f"- {h}")
            parts.append("")
    else:
        parts.append("_No operational announcements this period._")
        parts.append("")

    if admin:
        parts.append("## Administrative / corporate filings")
        parts.append("")
        for a in admin:
            link = _rel_link(out_path, a)
            parts.append(f"- {a['date']} — [{a['title']}]({link})")
        parts.append("")

    return "\n".join(parts).strip()


# ---------------------------------------------------------------------------
# LLM synthesis
# ---------------------------------------------------------------------------


def _build_llm(year: int, quarter: int | None, anns: list[dict]) -> str | None:
    bullets = []
    for a in anns:
        hl = _collect_highlights(a, max_lines=3)
        hl_txt = " | ".join(hl) if hl else ""
        bullets.append(f"- {a['date']} {a['title']}: {hl_txt}")
    listing = "\n".join(bullets)[:12000]

    scope = f"{year} Q{quarter}" if quarter else f"full-year {year}"
    prompt = (
        f"Below are {config.COMPANY_NAME} (ASX: {config.ASX_CODE}) ASX "
        f"announcements for {scope}, each with extracted highlights.\n\n"
        f"{listing}\n\n"
        "Write a markdown research digest with:\n"
        "## Overview (3-5 sentences on the period's narrative and momentum)\n"
        "## Key developments (grouped thematically, with the most material numbers)\n"
        "## Watch items (catalysts / risks to monitor next period)\n"
        "Be factual and do not invent figures."
    )
    system = (
        "You are an equity research analyst writing a period summary for an "
        "ASX-listed mineral exploration company. Be concise and factual."
    )
    return llm.complete(prompt, system=system, max_tokens=1200)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def _write(out_path: Path, title: str, year: int, quarter: int | None,
           anns: list[dict], force: bool) -> str:
    if out_path.exists() and not force:
        return "skip"
    method = "extractive"
    body = None
    if llm.is_enabled():
        body = _build_llm(year, quarter, anns)
        method = "llm" if body else "extractive"
    if not body:
        body = _build_digest(year, quarter, anns, out_path)
        method = "extractive"

    header = (
        f"# {title}\n\n"
        f"{summarize.GENERATED_MARK} method={method} "
        f"generated_at={datetime.now(timezone.utc).date()} -->\n\n"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(header + body + "\n", encoding="utf-8")
    return method


def run(year: int, force: bool = False, annual: bool | None = None) -> None:
    manifest = scrape.load_manifest()
    anns = _year_announcements(manifest, year)
    if not anns:
        print(f"No downloaded announcements for {year}; nothing to roll up.")
        return

    year_dir = config.SUMMARY_DIR / str(year)
    year_dir.mkdir(parents=True, exist_ok=True)

    for q in (1, 2, 3, 4):
        q_anns = [a for a in anns if a.get("quarter") == q]
        if not q_anns:
            continue
        out_path = year_dir / f"Q{q}.md"
        title = f"{config.COMPANY_NAME} ({config.ASX_CODE}) — {year} Q{q} ({QUARTER_MONTHS[q]}) Summary"
        method = _write(out_path, title, year, q, q_anns, force)
        print(f"  {year} Q{q}: {len(q_anns)} announcements -> {method} ({out_path.name})")

    current_year = datetime.now(timezone.utc).year
    if annual is None:
        annual = year < current_year
    if annual:
        out_path = year_dir / f"{year}-annual.md"
        title = f"{config.COMPANY_NAME} ({config.ASX_CODE}) — {year} Annual Summary"
        method = _write(out_path, title, year, None, anns, force)
        print(f"  {year} annual: {len(anns)} announcements -> {method} ({out_path.name})")
    else:
        print(f"  {year} annual: skipped (year not complete; pass --annual to force).")
