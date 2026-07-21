# distill — backlog

## Architecture / tech debt
- [ ] `cluster_themes.py`: `n_clusters=20` is a guess, not derived. Replace with
      elbow method or silhouette score to choose cluster count empirically.
- [ ] Refactor duplicated batch-submit-and-poll logic in `analyse_with_claude.py`
      and `extract_themes.py` into one shared helper, once both are working
      end-to-end.
- [ ] Add `python-dotenv` + a two-line `.env` load to the main entry scripts
      (nothing currently loads `.env` into the environment).
- [x ] Consolidate duplicate `requirements.txt` (one at repo root, one in `src/`)
      into a single root-level file.
- [ ] Add OCR fallback (e.g. `pytesseract`) for scanned-image submissions.
      Currently 2/568 submissions (353, 359) extract as near-empty text
      because they're scanned letters, not text-based PDFs. Low priority
      given small numbers, but flagged for full-corpus completeness later.

## Open questions
- [ ] Unresolved: did the original 20 racism-inquiry themes (in the old
      `themes.py`) come from a sample or the full 400-submission corpus?
      Check the original Cowork conversation if this needs settling.

## Future features
- [ ] `discover_themes.py` orchestrator (Step 3) — ties `extract_themes.py`
      and `cluster_themes.py` together, writes `draft_themes.yaml`.
