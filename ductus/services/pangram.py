"""Pangram: a label and a coarse confidence band for each window, with offsets.

The first outside service ductus supports, chosen because it makes the fewest false
accusations, or ties for the fewest, in every independent test found
(``misc/docs/research/outside-detectors.md``). The API is asynchronous: one request
starts a task, then the task is polled until it has an answer.

Read from Pangram's API reference (``docs.pangram.com/api-reference/ai-detection``,
29 Dec 2026): ``POST /task`` with ``text`` and ``model``, then ``GET /task/{id}`` until
``stage`` is ``STAGE_SUCCESS``; each window has ``label``, ``confidence``,
``start_index``/``end_index`` (into the text Pangram returns, which it may have
normalised) and numbers ductus does not read.

>>> SERVICE.host
'text.external-api.pangram.com'
>>> cost("word " * 250), cost("word")
(0.15, 0.05)
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Any

from ductus.services.base import Answer, Passage, Request, Service, ServiceFailed, words

BASE = "https://text.external-api.pangram.com"
POLL_SECONDS = 1.0

#: Pangram's three labels. ``AI-Assisted`` is neutral on purpose: an independent check
#: on essays that predate ChatGPT found many more false accusations once its "mixed"
#: verdicts were counted as accusations (``misc/docs/research/outside-detectors.md``).
LABELS = {
    "AI-Generated": "machine",
    "AI-Assisted": "neutral",
    "Human Written": "human",
}
BANDS = {"High": "strong", "Medium": "moderate", "Low": "weak"}
#: What it may call the whole text (``prediction_short``). Any other word is dropped.
WHOLE_TEXT_WORDS = ("AI", "Human", "Mixed", "AI-Assisted")


def request(text: str) -> Request:
    return Request(
        "POST",
        f"{BASE}/task",
        {"text": text, "model": "pangram-4", "public_dashboard_link": False},
    )


def cost(text: str) -> float:
    """$0.05 for each started block of 100 words, and at least one block."""
    return round(0.05 * max(1, math.ceil(words(text) / 100)), 2)


def read(first: Any, call: Callable, wait: Callable) -> Answer:
    task = first["task_id"]
    if not (isinstance(task, str) and re.fullmatch(r"[\w-]{1,100}", task)):
        raise ServiceFailed("it answered with something ductus does not understand")
    while True:
        result = call(Request("GET", f"{BASE}/task/{task}"))
        if result["stage"] == "STAGE_SUCCESS":
            break
        if result["stage"] == "STAGE_FAILED":
            raise ServiceFailed("it reported that it could not analyse the text")
        wait(POLL_SECONDS)

    windows = result["windows"]
    passages = tuple(
        Passage(
            quote=w.get("text"),
            start=w.get("start_index"),
            end=w.get("end_index"),
            said=w["label"],
            direction=LABELS[w["label"]],
            band=BANDS[w["confidence"]],
        )
        for w in windows
        if w.get("label") in LABELS and w.get("confidence") in BANDS
    )
    return Answer(
        passages,
        version=str(result["version"]),
        unread=len(windows) - len(passages),
        document=word
        if (word := result.get("prediction_short")) in WHOLE_TEXT_WORDS
        else "",
        raw=result,
    )


SERVICE = Service(
    name="pangram",
    title="Pangram",
    request=request,
    read=read,
    key_env="PANGRAM_API_KEY",
    cost_usd=cost,
    price="$0.05 per started 100 words (vendor's price page, 23 Dec 2026)",
    keeps=(
        "Pangram stores submitted text in the United States until you ask for its "
        "deletion or 365 days after your license expires, whichever comes first, and "
        "says it does not train on it (its own pages, 23 Dec 2026)"
    ),
    options=(("model", "which Pangram model reads the text (default pangram-4)"),),
    min_words=50,
    returns=(
        "a label and a coarse confidence band for each window, with offsets, and one "
        "word for the whole text"
    ),
)
