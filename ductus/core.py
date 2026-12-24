"""The core: stream segments, or take the whole report. Everything else is a surface.

Two entry points, and the second is a facade over the first:

:func:`iter_segments` yields one :class:`~ductus.base.Segment` at a time as it
scores them -- the streaming surface, for long documents and for a UI that wants
to paint as results arrive.

:func:`gauge` collects them into a :class:`~ductus.base.Report`.

The three seams are keyword arguments, each defaulting to something that
genuinely works rather than to a stub. The ``aggregate=`` default normalises evidence
by how much text produced it; the length-blind :func:`ductus.score.aggregate` is still
there, and ``misc/docs/phase-2-results.md`` has the measurement that chose between
them -- on human-written text the length-blind scorer's false-accusation rate ran from
11% to 74% with document length alone.

===============  ==========================================  ==========================
seam             v1 default                                  swap in
===============  ==========================================  ==========================
``segmenter=``   ``"paragraph"``                             ``"sentence"``, a callable
``detectors=``   all four deterministic detectors            a model-based detector
``aggregate=``   :func:`ductus.score.density_aggregate`      :func:`ductus.score.aggregate`
===============  ==========================================  ==========================

``extra_signals=`` is not a seam but an input: evidence produced elsewhere,
such as an agent's reading of the text, attached to the segment that contains it. It is
how the shipped skills feed a model's reading back in.

A detector that asks an outside service (:mod:`ductus.outside`) also has something to
disclose: what left the machine, and what came of it. :func:`gauge` puts that in
``report.meta["outside"]``. :func:`iter_segments` has no report to put it in, so it warns
when a service it was asked for by name gave no answer.

>>> report = gauge("Great question! Let's delve into this robust tapestry.")
>>> report.document.label
'leans-machine'
>>> report = gauge("Sent the export Friday. Two sites, not five. Call if it breaks.")
>>> report.document.label
'no-evidence'
"""

from __future__ import annotations

import hashlib
import warnings
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import replace

from ductus.base import Report, Segment, Signal, Span
from ductus.detect import detectors_from, one_per_phrase
from ductus.outside import saying_it_was_sent, who_has_it
from ductus.score import density_aggregate as default_aggregate
from ductus.score import roll_up
from ductus.segment import spans_of

__all__ = ["gauge", "iter_segments"]

#: The ``aggregate=`` seam. ``n_chars`` is passed by keyword so a scorer can reason
#: about how much text produced the evidence -- a rate rather than a total. The
#: default scorer ignores it; :func:`ductus.score.density_aggregate` does not.
Aggregator = Callable[..., "tuple[float, float, str]"]


def iter_segments(
    text: str,
    *,
    segmenter: str | Callable[[str], Iterator[Span]] = "paragraph",
    detectors: Sequence | None = None,
    aggregate: Aggregator = default_aggregate,
    extra_signals: Iterable[Signal] = (),
) -> Iterator[Segment]:
    """Yield one scored segment at a time.

    With an outside service among the ``detectors``, everything is read first and the
    segments follow. There is no report here to say that the text was sent, so a warning
    says it, whether or not the service answered.

    >>> segs = list(iter_segments("Let's delve in.\\n\\nSent it Friday."))
    >>> len(segs), segs[0].label
    (2, 'leans-machine')
    """
    fns, _ = detectors_from(detectors)
    here, elsewhere = _split(fns)
    segments = _local_segments(
        text,
        segmenter=segmenter,
        detectors=here,
        aggregate=aggregate,
        extra_signals=extra_signals,
    )
    if not elsewhere:
        yield from segments
        return
    segments, disclosed = _with_outside(
        text, tuple(segments), detectors=elsewhere, aggregate=aggregate
    )
    # The text is named by its hash because Python shows a repeated warning only once,
    # and each text sent has to be told.
    sha256 = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
    for facts in disclosed:
        came_of_it = (
            f"its labels are in these segments of text {sha256[:8]}"
            if facts["status"] == "answered"
            else f"nothing from {facts['title']} is in these segments of text "
            f"{sha256[:8]}: {facts['why']}"
        )
        sent = who_has_it([facts]) or f"the text was not sent to {facts['title']}"
        warnings.warn(f"{sent}; {came_of_it}", stacklevel=2)
    yield from segments


def _split(fns: Iterable[Callable]) -> tuple[list[Callable], list[Callable]]:
    """The detectors that run here, and the ones that send the text elsewhere."""
    here, elsewhere = [], []
    for fn in fns:
        (elsewhere if hasattr(fn, "disclosure") else here).append(fn)
    return here, elsewhere


def _in_order(signals: Iterable[Signal], span: Span) -> tuple[Signal, ...]:
    return tuple(
        sorted(signals, key=lambda s: (s.span.start if s.span else span.start, s.name))
    )


def _local_segments(
    text: str,
    *,
    segmenter: str | Callable[[str], Iterator[Span]],
    detectors: Sequence[Callable],
    aggregate: Aggregator,
    extra_signals: Iterable[Signal],
) -> Iterator[Segment]:
    """The segments, scored on the evidence gathered on this machine."""
    injected = tuple(extra_signals)
    for span in spans_of(text, segmenter):
        found: list[Signal] = []
        for fn in detectors:
            found.extend(fn(text, span))
        found = one_per_phrase(found)
        found += [s for s in injected if s.span is None or span.contains(s.span)]
        signals = _in_order(found, span)
        lean, strength, label = aggregate(signals, n_chars=span.length)
        yield Segment(
            span=span, signals=signals, lean=lean, strength=strength, label=label
        )


_WEIGHS_NOTHING = (
    ". It has no weight here, because this segment is the whole text and an outside "
    "service does not count in a verdict on the whole"
)


def _is_all_of(text: str, span: Span) -> bool:
    """Whether ``span`` leaves out nothing of ``text`` but white space.

    >>> _is_all_of(" All of it. ", Span.of(" All of it. ", 1, 11))
    True
    """
    return not (text[: span.start].strip() or text[span.end :].strip())


def _with_outside(
    text: str,
    segments: tuple[Segment, ...],
    *,
    detectors: Sequence[Callable],
    aggregate: Aggregator,
) -> tuple[tuple[Segment, ...], list[dict]]:
    """``segments`` with the outside services' signals added, and what to disclose.

    It takes finished segments on purpose: whatever can fail on this machine has then had
    its chance to, before anything is sent. An error after that says what was sent.

    In a segment that is the whole text, a service's signal shows and does not weigh. That
    segment is the document under another name (a one-paragraph text, or
    ``segmenter="document"``), and the document verdict takes nothing from a service.
    """

    def rescored(segment: Segment) -> Segment:
        more = [s for fn in detectors for s in fn(text, segment.span)]
        if not more:
            return segment
        if _is_all_of(text, segment.span):
            more = [replace(s, weight=0.0, note=s.note + _WEIGHS_NOTHING) for s in more]
            return replace(
                segment, signals=_in_order((*segment.signals, *more), segment.span)
            )
        signals = _in_order((*segment.signals, *more), segment.span)
        lean, strength, label = aggregate(signals, n_chars=segment.span.length)
        return replace(
            segment, signals=signals, lean=lean, strength=strength, label=label
        )

    disclosed: list[dict] = []
    with saying_it_was_sent(disclosed):
        for fn in detectors:
            disclosed.append(fn.disclosure(text))
        return tuple(map(rescored, segments)), disclosed


def gauge(
    text: str,
    *,
    segmenter: str | Callable[[str], Iterator[Span]] = "paragraph",
    detectors: Sequence | None = None,
    aggregate: Aggregator = default_aggregate,
    extra_signals: Iterable[Signal] = (),
) -> Report:
    """Score ``text`` and roll the segments up into a report.

    The document-level verdict is computed from the **segment verdicts**, by
    :func:`ductus.score.roll_up`, not from the pooled signals. Pooling every signal in
    the document and scoring the heap is what made a long human document more likely
    to be accused for being long: with a ~3% per-segment false-flag rate, the chance
    that something fires grows with the segment count. What is asked instead is what
    *fraction* of the segments carry directional evidence and which way they point --
    length-normalised by construction. ``misc/docs/document-verdict-decision.md`` has
    the argument and what it cost.

    The segments themselves are untouched by this, and remain the better evidence: a
    flagged sentence says much more than a flagged document.

    **An outside service never counts in the document verdict** (:mod:`ductus.outside`).
    Its signals show, and weigh in the segments they are about, but one label over a whole
    text would otherwise decide the verdict alone, and how often such a service is wrong
    has not been measured here. The verdict is what this package's own evidence says.

    >>> r = gauge("It is important to note that this is a robust tapestry.")
    >>> r.document.lean > 0 and r.n_chars == 55
    True
    >>> r.segmenter, len(r.detectors)
    ('paragraph', 4)
    """
    fns, names = detectors_from(detectors)
    here, elsewhere = _split(fns)
    sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
    segments = local = tuple(
        _local_segments(
            text,
            segmenter=segmenter,
            detectors=here,
            aggregate=aggregate,
            extra_signals=extra_signals,
        )
    )
    # The document verdict is a function of the SEGMENT verdicts, not of the pooled
    # signals. Pooling is what made a long human document more likely to be accused
    # for being long; see misc/docs/document-verdict-decision.md.
    lean, strength, label = roll_up(local, n_chars=len(text))
    document = Segment(
        span=Span.of(text, 0, len(text), level="document"),
        signals=(),
        lean=lean,
        strength=strength,
        label=label,
    )
    meta = {}
    if elsewhere:  # last, so that nothing of ours can fail once the text has gone
        segments, meta["outside"] = _with_outside(
            text, local, detectors=elsewhere, aggregate=aggregate
        )
    return Report(
        text_sha256=sha256,
        n_chars=len(text),
        document=document,
        segments=segments,
        detectors=names,
        segmenter=segmenter if isinstance(segmenter, str) else "custom",
        # Which scorer produced these labels. Still "uncalibrated" -- nothing here is
        # a calibrated probability and nothing ever will be -- but since Phase 2 there
        # is more than one scorer, and two reports that do not say which one ran are
        # not comparable. See misc/docs/what-calibration-means-here.md.
        calibration=f"uncalibrated ({getattr(aggregate, '__name__', 'custom')})",
        meta=meta,
    )
