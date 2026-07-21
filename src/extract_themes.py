"""
Extract free-text theme phrases from each submission, with no fixed
theme list. Used as the first stage of theme discovery.
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Iterable

import anthropic
from anthropic.types.messages.batch_create_params import Request

from extract_pdf import Submission

log = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"
MAX_INPUT_CHARS = 60_000
POLL_INTERVAL_SEC = 60

SYSTEM_PROMPT = """You are a policy analyst reading a submission to a parliamentary inquiry.

Extract 2-4 short phrases (3-6 words each) describing the main themes or
arguments in this submission. Phrases should be specific enough to be
meaningful but general enough that similar submissions would use similar
wording.

Output ONLY a JSON object of this shape:
{"phrases": ["phrase one", "phrase two", "phrase three"]}

Do not include commentary before or after the JSON."""


def _prompt_for(sub: Submission) -> str:
    text = sub.text[:MAX_INPUT_CHARS]
    return f"Submission text (may be truncated):\n---\n{text}\n---\n\nReturn the JSON object now."


def _parse_response(raw: str, sub_number: str) -> list[str]:
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        log.warning("No JSON found for sub %s", sub_number)
        return []
    try:
        data = json.loads(m.group(0))
        return [str(p).strip() for p in data.get("phrases", [])]
    except Exception as exc:
        log.warning("Parse failed for sub %s: %s", sub_number, exc)
        return []


def extract_phrases(submissions: Iterable[Submission],
                     client: anthropic.Anthropic | None = None) -> dict[str, list[str]]:
    """Returns {sub_number: [phrase, phrase, ...]} for every submission."""
    client = client or anthropic.Anthropic()
    submissions = list(submissions)

    requests: list[Request] = [
        Request(
            custom_id=f"sub-{s.sub_number}",
            params={
                "model": MODEL,
                "max_tokens": 300,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": _prompt_for(s)}],
            },
        )
        for s in submissions
    ]

    log.info("Submitting phrase-extraction batch: %d requests", len(requests))
    batch = client.messages.batches.create(requests=requests)

    while True:
        batch = client.messages.batches.retrieve(batch.id)
        if batch.processing_status == "ended":
            break
        time.sleep(POLL_INTERVAL_SEC)

    results: dict[str, list[str]] = {}
    for item in client.messages.batches.results(batch.id):
        sub_number = item.custom_id.removeprefix("sub-")
        if item.result.type == "succeeded":
            text = "".join(b.text for b in item.result.message.content if b.type == "text")
            results[sub_number] = _parse_response(text, sub_number)
        else:
            results[sub_number] = []

    return results