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

from ductus.base import Report, Segment, Signal, Span
from ductus.detect import detectors_from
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

    >>> segs = list(iter_segments("Let's delve in.\\n\\nSent it Friday."))
    >>> len(segs), segs[0].label
    (2, 'leans-machine')
    """
    fns, _ = detectors_from(detectors)
    injected = tuple(extra_signals)
    for span in spans_of(text, segmenter):
        signals: list[Signal] = []
        for fn in fns:
            signals.extend(fn(text, span))
        for s in injected:
            if s.span is None or span.contains(s.span):
                signals.append(s)
        signals.sort(key=lambda s: (s.span.start if s.span else span.start, s.name))
        lean, strength, label = aggregate(signals, n_chars=span.length)
        yield Segment(
            span=span, signals=tuple(signals), lean=lean, strength=strength, label=label
        )
    for facts in _disclosures([fn for fn in fns if fn not in (detectors or ())], text):
        if facts["status"] != "answered":
            warnings.warn(
                f"nothing from {facts['title']} is in these segments: {facts['why']}",
                stacklevel=2,
            )


def _disclosures(fns: Iterable[Callable], text: str) -> list[dict]:
    """What each detector that sends text elsewhere has to say about having done so."""
    return [fn.disclosure(text) for fn in fns if hasattr(fn, "disclosure")]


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

    >>> r = gauge("It is important to note that this is a robust tapestry.")
    >>> r.document.lean > 0 and r.n_chars == 55
    True
    >>> r.segmenter, len(r.detectors)
    ('paragraph', 4)
    """
    fns, names = detectors_from(detectors)
    segments = tuple(
        iter_segments(
            text,
            segmenter=segmenter,
            detectors=fns,  # resolved once, so an outside service is asked once
            aggregate=aggregate,
            extra_signals=extra_signals,
        )
    )
    # The document verdict is a function of the SEGMENT verdicts, not of the pooled
    # signals. Pooling is what made a long human document more likely to be accused
    # for being long; see misc/docs/document-verdict-decision.md.
    lean, strength, label = roll_up(segments, n_chars=len(text))
    document = Segment(
        span=Span.of(text, 0, len(text), level="document"),
        signals=(),
        lean=lean,
        strength=strength,
        label=label,
    )
    outside = _disclosures(fns, text)
    return Report(
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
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
        meta={"outside": outside} if outside else {},
    )
