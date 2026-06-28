"""Command line interface: ``python -m arn <command>``."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from . import config, scrape, summarize, rollup


def _parse_years(value: str | None) -> list[int] | None:
    if not value:
        return None
    years: list[int] = []
    for part in value.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            years.extend(range(int(a), int(b) + 1))
        elif part:
            years.append(int(part))
    return sorted(set(years))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="arn",
        description="Aldoro Resources (ASX: ARN) announcement scraper & summariser.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scrape = sub.add_parser("scrape", help="Download new announcement PDFs (incremental).")
    p_scrape.add_argument("--years", help="e.g. 2026 or 2024-2026 or 2020,2021")
    p_scrape.add_argument("--force", action="store_true", help="Re-download existing files.")

    p_sum = sub.add_parser("summarize", help="Write per-file summaries (incremental).")
    p_sum.add_argument("--years", help="Restrict to these years.")
    p_sum.add_argument("--force", action="store_true", help="Rewrite existing summaries.")

    p_roll = sub.add_parser("rollup", help="Write quarterly + annual summaries for a year.")
    p_roll.add_argument("--year", type=int, default=datetime.now(timezone.utc).year)
    p_roll.add_argument("--force", action="store_true", help="Rewrite existing rollups.")
    p_roll.add_argument("--annual", action="store_true", help="Force the annual summary.")

    p_all = sub.add_parser("all", help="Run scrape -> summarize -> rollup end to end.")
    p_all.add_argument("--years", help="Restrict scrape/summarize to these years.")
    p_all.add_argument("--year", type=int, default=datetime.now(timezone.utc).year,
                       help="Year to roll up.")
    p_all.add_argument("--force", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "scrape":
        scrape.run(_parse_years(args.years), force=args.force)
    elif args.command == "summarize":
        summarize.run(_parse_years(args.years), force=args.force)
    elif args.command == "rollup":
        rollup.run(args.year, force=args.force, annual=args.annual or None)
    elif args.command == "all":
        years = _parse_years(args.years)
        scrape.run(years, force=args.force)
        summarize.run(years, force=args.force)
        rollup.run(args.year, force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
