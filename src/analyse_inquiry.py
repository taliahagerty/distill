#!/usr/bin/env python3
"""
Analyse a folder of inquiry submission PDFs and produce a summary
Word document.

Usage:
  python analyse_inquiry.py \
    --folder "C:\\path\\to\\submissions" \
    --inquiry-title "Inquiry into ..." \
    --committee "Committee name" \
    --output-name "Claude summary - Something"

The output docx is written to `<folder>/<output-name> - YYYY-MM-DD.docx`.
Per-PDF Claude analyses are cached in `<folder>/.cache/analysis_cache.json`
so re-runs only cost API calls for NEW submissions.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import logging
import sys
from pathlib import Path

from extract_pdf import scan_folder
from analyse_with_claude import analyse, load_cache, save_cache
from generate_docx import build_document
from dotenv import load_dotenv

load_dotenv()

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder", required=True, type=Path,
                    help="Folder containing Sub NNN.pdf files")
    ap.add_argument("--inquiry-title", required=True,
                    help="Full inquiry title (used on the cover page)")
    ap.add_argument("--committee", required=True,
                    help="Committee name (used on the cover page)")
    ap.add_argument("--output-name", required=True,
                    help="Base filename (without .docx). Date is appended.")
    ap.add_argument("--top-n-themes", type=int, default=10,
                    help="Number of themes to include in main body (default 10)")
    ap.add_argument("--examples-per-theme", type=int, default=4,
                    help="Number of example submissions per theme (default 4)")
    ap.add_argument("--verbose", "-v", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log = logging.getLogger("analyse_inquiry")

    if not args.folder.is_dir():
        log.error("Folder does not exist: %s", args.folder)
        return 2

    log.info("Scanning %s for PDFs...", args.folder)
    submissions, missing, unreadable = scan_folder(args.folder)
    log.info("Unique submissions: %d; missing numbers: %d; unreadable: %d",
             len(submissions), len(missing), len(unreadable))

    if missing:
        log.info("Missing submission numbers: %s", ", ".join(missing))
    if unreadable:
        log.info("Unreadable PDFs: %s", ", ".join(p.name for p in unreadable))

    # Build duplicate groups for the coverage notes
    from collections import defaultdict
    groups = defaultdict(list)
    for s in submissions:
        if len(s.source_paths) > 1:
            groups[s.content_hash].extend(p.name for p in s.source_paths)
    duplicate_groups = [sorted(v) for v in groups.values()]

    # Analyse (with cache)
    cache_path = args.folder / ".cache" / "analysis_cache.json"
    cache = load_cache(cache_path)
    log.info("Loaded cache with %d entries from %s", len(cache), cache_path)

    analyses = analyse(submissions, cache)

    save_cache(cache, cache_path)
    log.info("Saved cache with %d entries", len(cache))

    # Build docx
    date_str = _dt.date.today().strftime("%Y-%m-%d")
    output_path = args.folder / f"{args.output_name} - {date_str}.docx"
    log.info("Generating docx: %s", output_path)
    build_document(
        output_path=output_path,
        inquiry_title=args.inquiry_title,
        committee=args.committee,
        analyses=analyses,
        total_unique_submissions=len(submissions),
        missing_numbers=missing,
        unreadable_files=unreadable,
        duplicate_groups=duplicate_groups,
        top_n_themes=args.top_n_themes,
        examples_per_theme=args.examples_per_theme,
    )
    log.info("Done: %s", output_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
