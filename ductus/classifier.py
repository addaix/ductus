"""An open, fine-tuned classifier, run on this machine: the free provider. ``[local]`` extra.

:func:`classifier` is a detector like every other, ``(text, span) -> Iterator[Signal]``.
It asks a small open model trained to tell human from machine text what it makes of the
span, and turns its answer into a signal only when that answer is far from the middle.
Nothing leaves the machine; the model is downloaded once.

**The default model** is ``MayZhou/e5-small-lora-ai-generated-detector`` (MIT licence,
33M parameters, loads with the standard ``transformers`` classes). On the RAID
leaderboard it finds 94% of machine text at a 5% false-positive rate with no attack,
next to 95% for ``desklib/ai-text-detector-v1.01`` at twelve times the size. Pass
``model=`` for any ``AutoModelForSequenceClassification`` and ``ai_label=`` for the
index of its machine class. RAID's machine text comes from older generators; one
independent study found an open classifier of this kind *worse than chance* on text
from current models, so this one is opt-in and its own numbers are in
``misc/docs/provider-facade-decision.md``.

**It speaks for the writer only.** The model's output is a number, so ductus chooses
the cut, by the cost of each error (``error-costs``). Measured on 588 human-written
paragraphs and 492 machine-written ones, there is no cut on the machine side that does
not catch human writing first: the highest human scores sit above the highest machine
scores. On the human side the lowest scores are clean: at or below 0.30, 55 human
paragraphs and no machine one. So :data:`MACHINE_BANDS` is empty and the detector can
only argue *human*, which is still evidence (``CLAUDE.md``: a detector that can only
accuse is not a measuring instrument, and one that can only clear is a useful witness).
The cuts are data, set from that measurement, which is in-sample
(``misc/docs/provider-facade-decision.md`` has the table); a different ``model=`` needs
its own, and ``machine_bands=`` is there for one that earns them. No weight exceeds the
other model-based detectors' ceiling (:data:`ductus.curvature.BANDS`), and the model's
number never reaches a report.

>>> band_for(0.999), band_for(0.5), band_for(0.25), band_for(0.08)
(None, None, ('human', 'moderate', 0.3), ('human', 'strong', 0.45))
"""

from __future__ import annotations

import hashlib
from collections import OrderedDict
from collections.abc import Iterator, Sequence
from functools import lru_cache

from ductus.base import Signal, Span

__all__ = [
    "AI_LABEL",
    "CLASSIFIER_MODEL",
    "CLASSIFIER_REVISION",
    "HUMAN_BANDS",
    "MACHINE_BANDS",
    "MAX_TOKENS",
    "MEASURED_CUTS",
    "MIN_WORDS",
    "band_for",
    "classifier",
    "machine_score",
]

CLASSIFIER_MODEL = "MayZhou/e5-small-lora-ai-generated-detector"
#: The exact weights that were measured (the model card read 29 Dec 2026: MIT). Pinned,
#: because cuts measured on one set of weights say nothing about the next push.
CLASSIFIER_REVISION = "483fc4969592dc20e00e5130e7187b5dd25dbcc7"
#: The index of the machine class in the default model's output (its card: LABEL_1).
AI_LABEL = 1
#: The model reads at most this many tokens at once; a longer span is read in windows
#: and the windows' answers averaged, weighted by length.
MAX_TOKENS = 512
#: Fewer words than this and the model's answer is not worth a signal.
MIN_WORDS = 25

#: ``(lowest score, band, weight)`` for the machine side, strongest first. A score is
#: the model's share for its machine class. **Empty**: for the default model, every cut
#: measured would accuse human writers before it found machine text (29 Dec 2026, 588
#: human and 492 machine paragraphs). Status: proposed, set by that measurement.
MACHINE_BANDS: tuple[tuple[float, str, float], ...] = ()
#: ``(highest score, band, weight)`` for the human side, strongest first. At or below
#: 0.30: 55 of 588 human paragraphs, 0 of 492 machine ones; at or below 0.10: 1 and 0.
#: Status: proposed, set by that measurement (in-sample).
HUMAN_BANDS: tuple[tuple[float, str, float], ...] = (
    (0.10, "strong", 0.45),
    (0.30, "moderate", 0.30),
)

#: Cuts that were measured, by ``(model, revision)``. A model that is not here gets no
#: cuts from ductus: pass ``machine_bands=`` and ``human_bands=`` measured for it.
MEASURED_CUTS: dict[tuple[str, str], tuple[tuple, tuple]] = {
    (CLASSIFIER_MODEL, CLASSIFIER_REVISION): (MACHINE_BANDS, HUMAN_BANDS),
}


def band_for(
    score: float,
    *,
    machine_bands: Sequence[tuple[float, str, float]] = MACHINE_BANDS,
    human_bands: Sequence[tuple[float, str, float]] = HUMAN_BANDS,
) -> tuple[str, str, float] | None:
    """``(direction, band, weight)`` for a machine-class score, or ``None`` in the middle."""
    for lowest, band, weight in machine_bands:
        if score >= lowest:
            return "machine", band, weight
    for highest, band, weight in human_bands:
        if score <= highest:
            return "human", band, weight
    return None


@lru_cache(maxsize=2)
def _load(model_id: str, revision: str | None, device: str):
    """Tokenizer and model, loaded once per id and revision and kept warm."""
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision)
    model = AutoModelForSequenceClassification.from_pretrained(
        model_id, revision=revision, use_safetensors=True
    ).to(device)
    model.eval()
    return tokenizer, model


#: The inputs a sequence classifier takes; a tokenizer may return more.
_MODEL_INPUTS = ("input_ids", "attention_mask", "token_type_ids")


#: Scores already computed, by a digest of the passage and the model: bounded, and
#: holding no text, whatever the size of the passages.
_SCORES: OrderedDict[tuple, float] = OrderedDict()
_SCORES_KEPT = 4096


def machine_score(
    quote: str,
    *,
    model: str = CLASSIFIER_MODEL,
    revision: str | None = CLASSIFIER_REVISION,
    ai_label: int = AI_LABEL,
    device: str = "cpu",
) -> float:
    """The model's share for its machine class, over windows of :data:`MAX_TOKENS`."""
    digest = hashlib.sha256(quote.encode("utf-8", "surrogatepass")).digest()
    key = (digest, model, revision, ai_label, device)
    if key in _SCORES:
        _SCORES.move_to_end(key)
        return _SCORES[key]
    score = _score(quote, model, revision, ai_label, device)
    _SCORES[key] = score
    if len(_SCORES) > _SCORES_KEPT:
        _SCORES.popitem(last=False)
    return score


def _score(
    quote: str, model: str, revision: str | None, ai_label: int, device: str
) -> float:
    from ductus.curvature import require_torch

    torch = require_torch()
    tokenizer, loaded = _load(model, revision, device)
    enc = tokenizer(
        quote,
        truncation=True,
        max_length=MAX_TOKENS,
        return_overflowing_tokens=True,
        padding=True,
        return_tensors="pt",
    )
    inputs = {k: enc[k].to(device) for k in _MODEL_INPUTS if k in enc}
    with torch.no_grad():
        logits = loaded(**inputs).logits
    shares = torch.softmax(logits, dim=-1)[:, ai_label]
    lengths = inputs["attention_mask"].sum(dim=1).to(shares.dtype)
    return float((shares * lengths).sum() / lengths.sum())


def classifier(
    text: str,
    span: Span,
    *,
    model: str = CLASSIFIER_MODEL,
    revision: str | None = CLASSIFIER_REVISION,
    ai_label: int = AI_LABEL,
    device: str | None = None,
    min_words: int = MIN_WORDS,
    machine_bands: Sequence[tuple[float, str, float]] | None = None,
    human_bands: Sequence[tuple[float, str, float]] | None = None,
) -> Iterator[Signal]:
    """An open classifier's reading of the span, banded; nothing in the middle.

    The cuts are the ones measured for ``(model, revision)`` (:data:`MEASURED_CUTS`). A
    model with none measured must be given ``machine_bands=`` and ``human_bands=``;
    ductus does not lend one model's cuts to another.
    """
    from ductus.curvature import pick_device

    if machine_bands is None or human_bands is None:
        measured = MEASURED_CUTS.get((model, revision))
        if measured is None:
            raise ValueError(
                f"no cuts were measured for {model} at revision {revision}; measure "
                "them (misc/measure_false_positives.py --classifier) and pass "
                "machine_bands= and human_bands="
            )
        machine_bands = measured[0] if machine_bands is None else machine_bands
        human_bands = measured[1] if human_bands is None else human_bands
    quote = text[span.start : span.end]
    if len(quote.split()) < min_words:
        return
    score = machine_score(
        quote,
        model=model,
        revision=revision,
        ai_label=ai_label,
        device=pick_device(device),
    )
    found = band_for(score, machine_bands=machine_bands, human_bands=human_bands)
    if found is None:
        return
    direction, band, weight = found
    yield Signal(
        name="open-classifier",
        direction=direction,
        weight=weight,
        detector="classifier",
        value=band,
        note=(
            f"an open classifier ({model}), run on this machine, put this passage in its "
            f"{band} band for {direction}-written text. It gives no reason, and it is "
            "used only to argue for a human writer, because on ductus's measurement its "
            "machine side accused people before it found machine text"
        ),
        span=span,
    )


# Declared at the definition, so a surface listing the providers reads it from here.
classifier.extra = "local"  # type: ignore[attr-defined]
