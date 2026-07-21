"""
Send submission texts to Claude via the Message Batches API and
parse the returned JSON.

Batches API: https://docs.claude.com/en/api/messages-batches
- Submit up to 100,000 requests per batch, up to 256 MB total
- Runs asynchronously, typically 10-30 minutes
- ~50% cheaper than standard messages
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import anthropic
from anthropic.types.messages.batch_create_params import Request

from extract_pdf import Submission
from themes import THEMES

log = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"      # or claude-haiku-4-5-20251001 for cheaper
MAX_INPUT_CHARS = 60_000          # trim very long submissions
POLL_INTERVAL_SEC = 60


@dataclass
class SubmissionAnalysis:
    sub_number: str
    submitter: str
    themes: list[str]
    description: str

    def to_dict(self) -> dict:
        return {
            "sub": self.sub_number,
            "submitter": self.submitter,
            "themes": self.themes,
            "description": self.description,
        }


SYSTEM_PROMPT = """You are a policy analyst reading submissions to an Australian parliamentary inquiry.

For each submission you are asked to analyse, extract:
1. The submitter (individual's name OR organisation name; "Name withheld" if anonymous)
2. Up to 6 main themes from the provided theme list
3. A single 1-2 sentence description of the submitter's central argument

Output ONLY a JSON object of exactly this shape:
{"submitter": "...", "themes": ["Theme A", "Theme B"], "description": "..."}

Use EXACTLY the theme labels from the list. If a major theme in the submission is not in the list, include it verbatim as a new label — don't force-fit to an existing one.

Do not include commentary before or after the JSON."""


def _prompt_for(sub: Submission) -> str:
    themes_bullets = "\n".join(f"- {t}" for t in THEMES)
    text = sub.text[:MAX_INPUT_CHARS]
    return (
        f"Theme list (use these exact labels; add new ones if genuinely needed):\n{themes_bullets}\n\n"
        f"Submission text (may be truncated):\n---\n{text}\n---\n\n"
        f"Return the JSON object now."
    )


def _parse_response(raw: str, sub_number: str) -> SubmissionAnalysis:
    # Find the first {...} block
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        log.warning("No JSON found in response for sub %s: %r", sub_number, raw[:200])
        return SubmissionAnalysis(sub_number, "unparseable", [], raw[:200])
    try:
        data = json.loads(m.group(0))
    except Exception as exc:
        log.warning("JSON parse failed for sub %s: %s", sub_number, exc)
        return SubmissionAnalysis(sub_number, "unparseable", [], m.group(0)[:200])
    return SubmissionAnalysis(
        sub_number=sub_number,
        submitter=str(data.get("submitter", "unknown")).strip(),
        themes=[str(t).strip() for t in data.get("themes", [])],
        description=str(data.get("description", "")).strip(),
    )


def analyse(submissions: Iterable[Submission],
            cache: dict[str, dict],
            client: anthropic.Anthropic | None = None) -> list[SubmissionAnalysis]:
    """
    Analyse all submissions using the Batches API.

    `cache` is a dict mapping content_hash -> analysis dict. Any
    submission already in the cache is not sent to the API. Newly
    computed analyses are added to `cache` in place — the caller is
    responsible for persisting it.
    """
    client = client or anthropic.Anthropic()

    submissions = list(submissions)
    to_send = [s for s in submissions if s.content_hash not in cache]
    log.info("Total submissions: %d; already cached: %d; to send: %d",
             len(submissions), len(submissions) - len(to_send), len(to_send))

    # Assemble results from cache first
    results: list[SubmissionAnalysis] = []
    for s in submissions:
        if s.content_hash in cache:
            d = cache[s.content_hash]
            results.append(SubmissionAnalysis(
                sub_number=s.sub_number,
                submitter=d.get("submitter", "unknown"),
                themes=d.get("themes", []),
                description=d.get("description", ""),
            ))

    if not to_send:
        return results

    # Build batch requests
    requests: list[Request] = []
    for s in to_send:
        requests.append(Request(
            custom_id=f"sub-{s.sub_number}",
            params={
                "model": MODEL,
                "max_tokens": 700,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": _prompt_for(s)}],
            },
        ))

    # Submit batch
    log.info("Submitting batch with %d requests to model %s", len(requests), MODEL)
    batch = client.messages.batches.create(requests=requests)
    log.info("Batch id: %s", batch.id)

    # Poll until complete
    while True:
        batch = client.messages.batches.retrieve(batch.id)
        counts = batch.request_counts
        log.info("Batch %s: status=%s processing=%d succeeded=%d errored=%d canceled=%d expired=%d",
                 batch.id, batch.processing_status,
                 counts.processing, counts.succeeded, counts.errored,
                 counts.canceled, counts.expired)
        if batch.processing_status == "ended":
            break
        time.sleep(POLL_INTERVAL_SEC)

    # Retrieve results (streamed as JSONL)
    hash_by_sub = {s.sub_number: s.content_hash for s in to_send}
    for result_item in client.messages.batches.results(batch.id):
        custom_id = result_item.custom_id
        sub_number = custom_id.removeprefix("sub-")
        content_hash = hash_by_sub.get(sub_number, "")
        if result_item.result.type != "succeeded":
            log.warning("Request %s did not succeed: %s", custom_id, result_item.result.type)
            analysis = SubmissionAnalysis(sub_number, "api-error", [],
                                          f"API status: {result_item.result.type}")
        else:
            msg = result_item.result.message
            text = "".join(block.text for block in msg.content if block.type == "text")
            analysis = _parse_response(text, sub_number)

        results.append(analysis)
        if content_hash:
            cache[content_hash] = analysis.to_dict()

    return results


# --- Cache helpers ---
def load_cache(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        log.warning("Could not read cache %s: %s", path, exc)
        return {}


def save_cache(cache: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, indent=2), encoding="utf-8")
