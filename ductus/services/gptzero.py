"""GPTZero: a call on the whole text, with a confidence category, and highlighted sentences.

The runner-up in ``misc/docs/research/outside-detectors.md``: as careful as Pangram in
two of the four independent tests, and the most widely used of the dedicated detectors.
The API answers at once (no job to poll).

Read from GPTZero's API reference (``docs.gptzero.me``, 29 Dec 2026):
``POST https://api.gptzero.me/v2/predict/text`` with ``document``; the key in
``x-api-key``. Each of ``documents[]`` has ``predicted_class`` (``human``, ``ai``,
``mixed``), ``confidence_category`` (``high``, ``medium``, ``low``, ``reject``) and
``sentences[]``, each with ``sentence`` and ``highlight_sentence_for_ai``. Sentences
carry no offsets, so they are found by their words. The probabilities beside them are
not read.

**How its words become passages.** GPTZero states a confidence for its call on the
whole text, and only a yes or no for each sentence. So a sentence weighs only as firmly
as the document call that agrees with it, and never more than ``moderate``: the vendor
rates its confidence for the document, not for any one sentence, and ductus does not
invent a sentence-level band it never published.

- a highlighted sentence argues *machine*, in the band of the call (at most moderate),
  when the call is ``ai`` or ``mixed``; under a ``human`` call it stands alone and is
  weak, which says nothing;
- under a ``human`` call, a sentence it did not highlight argues *human*, in the band
  of the call (at most moderate);
- under an ``ai`` or ``mixed`` call, a sentence it did not highlight gets no statement:
  not being highlighted is not being called human;
- ``reject`` (its own "too uncertain to call") means no statement about anything, and
  no word for the whole text either. A class or category it has not documented is the
  same, and every sentence counts as unread.

>>> SERVICE.host
'api.gptzero.me'
>>> read({"documents": [{"predicted_class": "ai", "confidence_category": "high",
...   "sentences": [{"sentence": "One.", "highlight_sentence_for_ai": True},
...                 {"sentence": "Two.", "highlight_sentence_for_ai": False}]}]},
...   None, None).passages[0].direction
'machine'
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ductus.services.base import Answer, Passage, Request, Service, ServiceFailed, words

BASE = "https://api.gptzero.me"

#: GPTZero's confidence categories, in ductus's bands for a *sentence*: capped at
#: moderate, because the category is about the whole text. ``reject`` is absent on purpose.
BANDS = {"high": "moderate", "medium": "moderate", "low": "weak"}
#: The document classes it documents.
CALLS = ("human", "ai", "mixed")
#: Its document classes that involve a machine. A highlight under one of them is backed.
MACHINE_CALLS = ("ai", "mixed")


def request(text: str) -> Request:
    return Request("POST", f"{BASE}/v2/predict/text", {"document": text})


def cost(text: str) -> float:
    """About $0.15 per 1,000 words, the third-party figure in the research note.

    GPTZero sells the API by monthly plan, so this is what the words would cost at that
    rate, not what a call is billed. At least one cent.

    >>> cost("word " * 1000), cost("word")
    (0.15, 0.01)
    """
    return round(max(0.01, 0.15 * words(text) / 1000), 2)


def _passage(sentence: dict, call: str, band: str) -> Passage | None:
    quote = sentence.get("sentence")
    highlighted = sentence.get("highlight_sentence_for_ai")
    if not isinstance(quote, str) or not isinstance(highlighted, bool):
        return None
    if highlighted:
        backed = band if call in MACHINE_CALLS else "weak"
        return Passage(quote, -1, -1, "highlighted as AI", "machine", backed)
    if call == "human":
        return Passage(quote, -1, -1, "in a text it calls human", "human", band)
    return None


def read(first: Any, call: Callable, wait: Callable) -> Answer:
    documents = first["documents"]
    if not (isinstance(documents, list) and len(documents) == 1):
        raise ServiceFailed("it answered with something ductus does not understand")
    [doc] = documents
    verdict, category = doc["predicted_class"], doc["confidence_category"]
    # Headers, tables, code: it did not read them, so neither does ductus.
    sentences = [s for s in doc.get("sentences") or () if not s.get("should_mask")]
    version = str(first.get("neatVersion") or first.get("version") or "")
    if category == "reject" and verdict in CALLS:
        return Answer((), version=version, raw=first)
    if verdict not in CALLS or category not in BANDS:
        return Answer((), version=version, unread=len(sentences), raw=first)
    found = [_passage(s, verdict, BANDS[category]) for s in sentences]
    passages = tuple(p for p in found if p)
    malformed = sum(
        1
        for s in sentences
        if not (
            isinstance(s.get("sentence"), str)
            and isinstance(s.get("highlight_sentence_for_ai"), bool)
        )
    )
    return Answer(
        passages,
        version=version,
        unread=malformed,
        document=f"{verdict}, {category} confidence",
        raw=first,
    )


SERVICE = Service(
    name="gptzero",
    title="GPTZero",
    request=request,
    read=read,
    key_env="GPTZERO_API_KEY",
    cost_usd=cost,
    price=(
        "sold by monthly plan; about $0.15 per 1,000 words (a third party's figure, "
        "3 Dec 2026)"
    ),
    keeps=(
        "GPTZero's developer page says API documents are not stored and never used for "
        "training, while the policy of its new owner, Superhuman, says content trains "
        "models unless that is switched off in the account; check the account setting "
        "(their pages, 23 Dec 2026)"
    ),
    options=(
        ("modelVersion", "which GPTZero model reads the text (default: its latest)"),
    ),
    returns=(
        "one call on the whole text with a confidence category, and which sentences it "
        "highlights as AI, without offsets"
    ),
)
