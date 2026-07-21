# Inquiry Submission Summariser

A reusable Python tool that reads a folder of PDF submissions to a parliamentary
inquiry (or similar corpus), asks Claude to identify the submitter
and themes for each one, and produces a Word document summarising
the themes across all submissions.

Currently built and tested to run on Windows (July 2026).

Uses the **Anthropic Message Batches API**, which processes many
submissions in parallel at ~50% the standard API cost.

## What it does

1. Scans a folder for pdfs.
2. Extracts text from each PDF (`pypdf`).
3. Deduplicates by content hash so identical PDFs are analysed
   once.
4. Sends each submission's text to Claude in a Batch API job,
   which returns structured JSON: submitter, themes, one-line
   description.
5. Aggregates theme counts and generates a Word document.

Typical runtime for ~500-600 documents: **10-30 minutes** end-to-end (most of
the time is the batch queue).

## One-time setup

Python 3.10+ required.

```bash
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt
```

Copy `config.example.yaml` to `config.yaml` and fill in your own
paths. Create a `.env` file in the project root:

ANTHROPIC_API_KEY=sk-ant-...


## Running it

```bash
python src/analyse_inquiry.py \
  --folder "path/to/your/submissions" \
  --inquiry-title "Your inquiry's full title" \
  --committee "Committee name" \
  --output-name "Summary output name"
```

Produces `<output-name> - YYYY-MM-DD.docx` in the same folder as
the PDFs, plus a `.cache/analysis_cache.json` so re-runs only cost
API calls for newly-added submissions.

## Themes

Theme lists are user-supplied and specific to each inquiry — see
`config.example.yaml` for the expected format. New themes Claude
identifies beyond your supplied list are surfaced in the docx's
"New themes" section so you can decide whether to promote them.

*(Note: theme-list loading is being migrated from a Python module
to a YAML config file — see TODO.md.)*

## Duplicates

Files with the same content hash are deduplicated automatically —
catches `Sub 55.pdf` + `Sub 55[1].pdf` when identical. If two files
have DIFFERENT content but the same submission number (like `Sub
118.pdf` / `Sub 118[1].pdf` earlier — two different submissions),
both are kept and one is labelled `-alt`.

## Recurring runs

Because the cache is per-PDF-hash, running weekly only costs API
calls for NEW submissions. Old analysis is reused. Just re-run the
same command.

For full automation via Windows Task Scheduler: save the
`python analyse_inquiry.py ...` command as `run_racism_inquiry.ps1`
then Task Scheduler → Create Basic Task → weekly → Action:
Start a program → Program: `powershell.exe` → Arguments:
`-File "C:\path\to\run_racism_inquiry.ps1"`.

## Files in this project

- `src/analyse_inquiry.py` — main orchestrator
- `src/extract_pdf.py` — PDF text extraction + dedup
- `src/analyse_with_claude.py` — Batch API integration
- `src/generate_docx.py` — Word document generation
- `src/extract_themes.py` / `src/cluster_themes.py` — theme
  discovery pipeline (in progress, see TODO.md)
- `requirements.txt` — Python dependencies

## Troubleshooting

**Batch still in progress** — Batches usually finish in 10-30
minutes; SLA is 24h. Script polls every 60 seconds. Leave running
or Ctrl-C and re-run to resume from the pending batch.

**Missing ANTHROPIC_API_KEY** — check `.env` exists and
`python-dotenv` is installed.

**PDF failed to extract** — some are scanned images with no text
layer. OCR support is planned (see TODO.md); currently these are
logged as gaps.
