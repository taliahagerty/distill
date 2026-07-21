"""
PDF text extraction + content-hash-based deduplication.

Scans a folder for `Sub NNN.pdf` files, extracts text, deduplicates
by content hash, and returns a list of Submission records ready for
analysis.
"""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

log = logging.getLogger(__name__)


@dataclass
class Submission:
    """A unique submission ready to send to Claude."""
    sub_number: str              # e.g. "138" or "5.1" or "118-alt"
    source_paths: list[Path]     # all PDFs with this content hash
    text: str                    # extracted text
    content_hash: str            # sha256 of text
    is_supplementary: bool = False


# Match "Sub 138.pdf", "Sub 5.1.pdf", "Sub 55[1].pdf" but not
# "Sub 55 - Attachment.pdf" or "Sub 55 - Attachment 2.pdf".
_SUB_FILE_RE = re.compile(
    r"^Sub\s+(?P<num>\d+(?:\.\d+)?)(?:\[(?P<alt>\d+)\])?\.pdf$",
    re.IGNORECASE,
)


def _extract_text(pdf_path: Path) -> str:
    """Extract text from a PDF. Returns empty string on failure."""
    try:
        reader = PdfReader(str(pdf_path))
        parts = []
        for page in reader.pages:
            try:
                parts.append(page.extract_text() or "")
            except Exception as exc:
                log.warning("Page extract failed in %s: %s", pdf_path.name, exc)
        return "\n\n".join(parts).strip()
    except Exception as exc:
        log.warning("Could not open %s: %s", pdf_path.name, exc)
        return ""


def _content_hash(text: str) -> str:
    """Stable hash over normalised text. Whitespace-insensitive."""
    normalised = re.sub(r"\s+", " ", text).strip().lower()
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def scan_folder(folder: Path) -> tuple[list[Submission], list[str], list[Path]]:
    """
    Return (submissions, missing_numbers, unreadable_paths).

    - submissions: unique, deduplicated Submission records.
    - missing_numbers: sub numbers not present in the folder
      (i.e. gaps in the 1..max sequence).
    - unreadable_paths: PDFs whose text could not be extracted.
    """
    if not folder.is_dir():
        raise FileNotFoundError(f"folder not found: {folder}")

    # Bucket PDF paths by (num, alt) key
    by_key: dict[str, list[Path]] = {}
    for path in sorted(folder.glob("Sub *.pdf")):
        # Skip attachment PDFs
        if " - Attachment" in path.name:
            continue
        m = _SUB_FILE_RE.match(path.name)
        if not m:
            log.debug("Skipping non-standard file: %s", path.name)
            continue
        key = m.group("num")
        by_key.setdefault(key, []).append(path)

    # Extract text once per file, group by content hash within each num
    submissions: list[Submission] = []
    unreadable: list[Path] = []
    for num, paths in sorted(by_key.items(), key=lambda kv: (float(kv[0]) if "." not in kv[0] else float(kv[0]))):
        # hash -> list of paths sharing that content
        by_hash: dict[str, list[Path]] = {}
        for p in paths:
            text = _extract_text(p)
            if not text:
                unreadable.append(p)
                continue
            h = _content_hash(text)
            by_hash.setdefault(h, []).append(p)
            # Remember the text once — store on the first path we see
            if h not in _TEXT_CACHE:
                _TEXT_CACHE[h] = text

        # Turn each unique-hash bucket into a Submission
        if not by_hash:
            continue
        if len(by_hash) == 1:
            # All copies of this number are identical — one submission
            (h, ps), = by_hash.items()
            submissions.append(Submission(
                sub_number=num,
                source_paths=ps,
                text=_TEXT_CACHE[h],
                content_hash=h,
                is_supplementary="." in num,
            ))
        else:
            # Multiple different-content PDFs share this number.
            # Keep them all, disambiguate with -alt suffixes.
            for idx, (h, ps) in enumerate(by_hash.items()):
                sub_id = num if idx == 0 else f"{num}-alt{idx}"
                submissions.append(Submission(
                    sub_number=sub_id,
                    source_paths=ps,
                    text=_TEXT_CACHE[h],
                    content_hash=h,
                    is_supplementary="." in num,
                ))

    # Missing = gaps in the integer sequence 1..max
    integer_nums = sorted({int(s.sub_number.split("-")[0].split(".")[0])
                           for s in submissions
                           if not s.is_supplementary})
    if integer_nums:
        top = max(integer_nums)
        present = set(integer_nums)
        missing = [str(n) for n in range(1, top + 1) if n not in present]
    else:
        missing = []

    return submissions, missing, unreadable


# Small in-process text cache so we hash and store text only once
_TEXT_CACHE: dict[str, str] = {}
