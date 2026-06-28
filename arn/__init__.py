"""Aldoro Resources (ASX: ARN) announcement research toolkit.

Modules:
    config     - shared paths and constants
    scrape     - incremental download of ASX announcements (PDF + manifest)
    extract    - PDF -> plain text extraction (cached)
    summarize  - per-file summaries (LLM optional, extractive fallback)
    rollup     - quarterly and annual synthesis summaries
    llm        - optional OpenAI-compatible LLM client
    cli        - command line entrypoint (python -m arn ...)
"""

__all__ = [
    "config",
    "scrape",
    "extract",
    "summarize",
    "rollup",
    "llm",
]
