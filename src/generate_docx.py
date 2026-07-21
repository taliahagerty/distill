"""
Build the summary Word document.

Style matches the JRNSW template summaries: title page, About-this-
analysis, Themes-at-a-glance table, Theme detail with example boxes,
Notes on coverage.
"""
from __future__ import annotations

import datetime as _dt
from collections import Counter
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Pt, RGBColor, Cm

from analyse_with_claude import SubmissionAnalysis
from themes import THEMES, THEME_INTROS

BRAND_COLOR = RGBColor(0x1F, 0x38, 0x64)   # deep navy
GREY = RGBColor(0x59, 0x59, 0x59)
BOX_BORDER = "BFBFBF"
TABLE_HEADER_FILL = "1F3864"


def _set_cell_border(cell, color=BOX_BORDER, sz=4):
    """Add a thin border to all sides of a cell."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{edge}")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), str(sz))
        b.set(qn("w:color"), color)
        tc_borders.append(b)
    tc_pr.append(tc_borders)


def _set_cell_shading(cell, hex_color: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _heading(doc, text: str, level: int):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18 if level == 1 else 12)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    run.bold = True
    run.font.color.rgb = BRAND_COLOR
    run.font.size = Pt(20 if level == 1 else 14)
    return p


def _para(doc, text: str, italic=False, bold=False, size=11, space_after=6):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.italic = italic
    run.bold = bold
    run.font.size = Pt(size)
    p.paragraph_format.space_after = Pt(space_after)
    return p


def _example_box(doc, submitter: str, description: str):
    """Single-cell borderless-looking table with the example."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.autofit = False
    cell = tbl.cell(0, 0)
    _set_cell_border(cell)
    cell.width = Cm(16)
    # Add submitter bold + description italic
    p1 = cell.paragraphs[0]
    r1 = p1.add_run(submitter)
    r1.bold = True
    r1.font.size = Pt(11)
    p2 = cell.add_paragraph()
    r2 = p2.add_run(description)
    r2.italic = True
    r2.font.size = Pt(11)
    # Spacing after the table
    doc.add_paragraph()


def build_document(
    output_path: Path,
    inquiry_title: str,
    committee: str,
    analyses: list[SubmissionAnalysis],
    total_unique_submissions: int,
    missing_numbers: list[str],
    unreadable_files: list[Path],
    duplicate_groups: list[list[str]] | None = None,
    top_n_themes: int = 10,
    examples_per_theme: int = 4,
):
    """Write the summary docx to `output_path`."""
    doc = Document()

    # Page setup — A4
    for section in doc.sections:
        section.left_margin = Cm(2.54)
        section.right_margin = Cm(2.54)
        section.top_margin = Cm(2.54)
        section.bottom_margin = Cm(2.54)

    # --- Title page-style header ---
    _heading(doc, committee.upper(), 2)
    _heading(doc, inquiry_title, 1)
    _para(doc, f"Key themes across {total_unique_submissions} submissions", size=14, space_after=12)
    _para(doc, f"Analysis prepared {_dt.date.today().strftime('%B %Y')}  |  Parliament of Australia",
          italic=True, size=11, space_after=18)

    # --- About this analysis ---
    _heading(doc, "About this analysis", 1)
    _para(doc,
          f"This analysis synthesises {total_unique_submissions} unique public submissions to the {committee}'s {inquiry_title}. "
          "Submissions include personal testimonies from Aboriginal and Torres Strait Islander individuals, peak bodies, Aboriginal community-controlled organisations (ACCOs), "
          "legal services, universities, faith communities, multicultural organisations, statutory bodies, trade unions, government agencies, and non-Indigenous allies and academics.")
    _para(doc,
          "Each submission was analysed for recurring arguments, evidence, and recommendations. Ten dominant themes were identified, ranked by the proportion of submissions in which they appear.")
    _para(doc,
          "Duplicate PDF files with identical content have been removed from the analysis, so the totals below reflect unique submissions rather than PDF files.")

    # --- Theme counts ---
    theme_counter: Counter[str] = Counter()
    theme_to_analyses: dict[str, list[SubmissionAnalysis]] = {}
    for a in analyses:
        for t in a.themes:
            theme_counter[t] += 1
            theme_to_analyses.setdefault(t, []).append(a)

    # Order themes: known list first (by count), then new themes
    known_ordered = sorted(
        [(t, theme_counter[t]) for t in THEMES if theme_counter[t] > 0],
        key=lambda kv: -kv[1],
    )
    top_known = known_ordered[:top_n_themes]
    new_themes = [(t, c) for t, c in theme_counter.most_common()
                  if t not in set(THEMES) and c > 0]

    # --- Themes at a glance ---
    _heading(doc, "Themes at a glance", 1)
    tbl = doc.add_table(rows=1, cols=4)
    hdr = tbl.rows[0].cells
    for i, txt in enumerate(["#", "Theme", "Submissions", "Coverage"]):
        _set_cell_shading(hdr[i], TABLE_HEADER_FILL)
        _set_cell_border(hdr[i])
        p = hdr[i].paragraphs[0]
        r = p.add_run(txt)
        r.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        r.font.size = Pt(11)
    for i, (theme, count) in enumerate(top_known, start=1):
        cells = tbl.add_row().cells
        cells[0].text = str(i)
        cells[1].text = theme
        cells[2].text = f"{count} / {total_unique_submissions}"
        pct = round(100 * count / total_unique_submissions)
        cells[3].text = f"{pct}%"
        for c in cells:
            _set_cell_border(c)

    doc.add_paragraph()

    # --- Theme detail ---
    _heading(doc, "Theme detail", 1)
    for i, (theme, count) in enumerate(top_known, start=1):
        _heading(doc, f"Theme {i}: {theme}", 2)
        pct = round(100 * count / total_unique_submissions)
        _para(doc, f"{count} of {total_unique_submissions} submissions ({pct}%)", italic=True, space_after=8)
        for intro in THEME_INTROS.get(theme, []):
            _para(doc, intro)
        # Pick example submissions — prefer organisations (heuristic:
        # submitter has spaces & no "withheld"/"anonymous"/"individual")
        examples = theme_to_analyses.get(theme, [])
        def _example_score(a: SubmissionAnalysis) -> tuple:
            s = a.submitter.lower()
            is_org = not any(k in s for k in ("name withheld", "anonymous", "individual", "unparseable", "unreadable", "api-error"))
            return (is_org, -len(a.description))
        examples = sorted(examples, key=_example_score, reverse=True)[:examples_per_theme]
        for a in examples:
            _example_box(doc, a.submitter, a.description)

    # --- New themes not in the canonical list ---
    if new_themes:
        _heading(doc, "Additional themes surfaced (not in default list)", 1)
        _para(doc,
              "Claude identified the following themes in submissions that are not part of the default theme list. Review to decide whether they should be promoted for future summaries.")
        for theme, count in new_themes[:20]:
            _para(doc, f"{theme} — {count} submissions", bold=True, space_after=2)

    # --- Notes on coverage ---
    _heading(doc, "Notes on coverage", 1)
    if missing_numbers:
        _para(doc,
              f"The following submission numbers were not present in the folder at time of analysis and are therefore not included: "
              f"{', '.join(missing_numbers)}.")
    if unreadable_files:
        _para(doc,
              "The following PDFs could not be text-extracted (possibly scanned images) and are not included: "
              f"{', '.join(p.name for p in unreadable_files)}.")
    if duplicate_groups:
        _para(doc,
              "Duplicate PDF files were detected and deduplicated by content hash. Groups of duplicates:")
        for group in duplicate_groups:
            _para(doc, "  - " + ", ".join(group))

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
