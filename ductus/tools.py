"""The verb SSOT: plain functions, JSON-ready in, JSON-ready out.

Deliberately surface-agnostic. Nothing here prints, exits, or knows what a CLI,
an MCP server or an HTTP request is -- ``__main__`` runs these through ``cw``,
``py2mcp.mk_mcp_from_refs(['ductus.tools:gauge', ...])`` would expose the same
functions as MCP tools, and ``qh.mk_app`` would serve them over HTTP, all from
this one list. Adding a surface never means writing a second implementation.

A surface does have to say what it is, by wrapping the verbs in
:func:`ductus.outside.called_over`; ``__main__``, :mod:`ductus.mcp` and
:mod:`ductus.http` do. One that does not still works, except that no outside service can
be used through it.

>>> out = gauge("Great question! Let's delve in.", format="json")
>>> import json; json.loads(out)["document"]["label"]
'leans-machine'
>>> [d["name"] for d in detectors()][:2]
['tells', 'forensic']

Several readers' judgments go to the same ``judgments`` argument, one source each; what
enters the report is then the sentences at least ``k`` of them agree on, with the
per-reader counts beside it (:mod:`ductus.consensus`). :func:`baseline` takes the same
measure on reference texts, and ``gauge(baseline=...)`` sets the two side by side.
"""

from __future__ import annotations

import dataclasses
import json
import os
from collections.abc import Sequence
from typing import Any

from ductus.base import Report, Signal, Span
from ductus.consensus import DEFAULT_K, anchor_judgment, consensus, consensus_signals
from ductus.consensus import pooled as _pooled
from ductus.core import gauge as _gauge
from ductus.detect import DETECTORS
from ductus.outside import (
    SERVICES,
    UNDECLARED,
    calling_from,
    current_surface,
    missing_for,
    saying_it_was_sent,
    standing,
    switch,
    who_has_it,
)
from ductus.outside import preview as _preview
from ductus.render import outside_facts, to_html, to_json, to_markdown
from ductus.segment import SEGMENTERS

__all__ = [
    "_dispatch_funcs",
    "baseline",
    "compare",
    "detectors",
    "gauge",
    "host_mutating",
    "host_paths",
    "install_skills",
    "providers",
    "segmenters",
    "switch_off",
    "switch_on",
    "tells",
    "would_send",
]

FORMATS = ("markdown", "json", "html")


def host_mutating(fn):
    """Mark a verb that changes the machine it runs on, rather than only reading.

    Declared at the definition site so surfaces can filter on it without anyone
    writing a second list of verbs. A CLI user invoking one of these chose to; a
    remote MCP caller did not necessarily, so :mod:`ductus.mcp` leaves them out.

    >>> host_mutating(lambda: None).mutates_host
    True
    >>> getattr(segmenters, "mutates_host", False)
    False
    """
    fn.mutates_host = True
    return fn


def host_paths(**roles: str):
    """Declare which parameters of a verb address the machine's own filesystem.

    A sibling of :func:`host_mutating`, and the same idea: the fact is stated once,
    at the verb's own definition, and every surface reads it from there. A surface
    that never writes a second verb list also never writes a second list of which
    arguments are dangerous on it.

    ``role`` is ``"read"`` for a parameter the verb may read a file from, and
    ``"write"`` for one it may write a file to. Both are ordinary, correct behaviour
    at a CLI, where the caller and the filesystem belong to the same person. They are
    an arbitrary file read and an arbitrary file write on a surface where they do not
    -- so :mod:`ductus.http` refuses them, driven by this declaration rather than by
    knowing anything about ``gauge``.

    >>> sorted(gauge.host_paths.items())
    [('baseline', 'read'), ('judgments', 'read'), ('out', 'write'), ('source', 'read')]
    >>> getattr(segmenters, "host_paths", {})
    {}
    """
    unknown = set(roles.values()) - {"read", "write"}
    if unknown:
        raise ValueError(f"role must be 'read' or 'write', got {sorted(unknown)}")

    def decorate(fn):
        fn.host_paths = dict(roles)
        return fn

    return decorate


def _read_source(source: str) -> str:
    """``source`` is a path if one exists, otherwise the text itself. ``-`` is stdin.

    >>> _read_source("not a path, just words")
    'not a path, just words'
    """
    if source == "-":
        import sys

        return sys.stdin.read()
    if len(source) < 4096 and os.path.isfile(source):
        with open(source, encoding="utf-8") as f:
            return f.read()
    return source


def _is_record(x: Any) -> bool:
    """A single judgment: a dict that says which way it argues."""
    return isinstance(x, dict) and "direction" in x


def _parsed(source: Any) -> Any:
    """A path or JSON text, parsed; anything else as it came."""
    return json.loads(_read_source(source)) if isinstance(source, str) else source


def _load_judgments(judgments: Any) -> list[dict[str, Any]]:
    """One reader's judgment records, from a path, JSON text, a wrapper dict or a list.

    Anything else is refused by name rather than read as a reader who found nothing --
    an empty reader silently changes the reader count, and with it the consensus.

    >>> _load_judgments('{"judgments": [{"quote": "x", "direction": "human"}]}')
    [{'quote': 'x', 'direction': 'human'}]
    >>> _load_judgments('{"k": 2, "texts": []}')
    Traceback (most recent call last):
        ...
    ValueError: not a reader's judgments: expected a list of {"quote", "direction", ...} records, or {"judgments": [...]}
    """
    judgments = _parsed(judgments)
    if isinstance(judgments, dict):
        key = next((k for k in ("judgments", "findings") if k in judgments), None)
        judgments = judgments[key] if key else None
    if not isinstance(judgments, list) or not all(map(_is_record, judgments)):
        raise ValueError(
            "not a reader's judgments: expected a list of "
            '{"quote", "direction", ...} records, or {"judgments": [...]}'
        )
    return judgments


def _readers(judgments: Any) -> list[tuple[str, list[dict[str, Any]]]]:
    """Split a ``judgments`` argument into named readers.

    One reader is a path or JSON text holding one reader's records, a wrapper dict, or
    a list of records -- the original single-reader shape. Several readers is a list of
    those (or a path / JSON text holding such a list), each named after its file. A list
    mixing records with readers is refused: there is no reading of it that is not a
    guess.

    >>> [n for n, _ in _readers('[]')], [n for n, _ in _readers(['[]', '[]'])]
    (['reader 1'], ['reader 1', 'reader 2'])
    >>> len(_readers([{"quote": "x", "direction": "human"}]))
    1
    >>> len(_readers('[[], {"judgments": []}]'))
    2
    """
    if judgments is None or (isinstance(judgments, (list, tuple)) and not judgments):
        return []

    def name(i: int, source: Any) -> str:
        if isinstance(source, str) and len(source) < 4096 and os.path.isfile(source):
            return os.path.splitext(os.path.basename(source))[0]
        return f"reader {i + 1}"

    def load(label: str, source: Any) -> tuple[str, list[dict[str, Any]]]:
        try:
            return label, _load_judgments(source)
        except ValueError as e:
            raise ValueError(f"{label}: {e}") from e

    top = _parsed(judgments)
    if isinstance(top, dict) or (isinstance(top, list) and all(map(_is_record, top))):
        return [load(name(0, judgments), top)]
    if isinstance(top, list) and not any(map(_is_record, top)):
        return [load(name(i, src), src) for i, src in enumerate(top)]
    raise ValueError(
        "judgments mixes single records with whole readers; give either one reader's "
        "records, or one entry (a path, JSON text, or list of records) per reader"
    )


def _signals_from_judgments(text: str, judgments: Any) -> list[Signal]:
    """Turn one reader's judgment records into signals anchored in ``text``.

    A judgment is a dict with ``direction`` and one of ``quote`` or
    ``start``/``end``, plus optional ``name``, ``weight`` and ``note``. This is
    how an agent's reading of the text gets folded in beside the deterministic
    detectors -- the shipped skills write this file.

    >>> t = "The cat sat on the mat."
    >>> s = _signals_from_judgments(t, [{"quote": "cat", "direction": "machine",
    ...                                  "note": "an example", "weight": 0.4}])
    >>> s[0].span.quote, s[0].detector
    ('cat', 'judge')
    """
    out: list[Signal] = []
    for j in _load_judgments(judgments):
        where = anchor_judgment(text, j)
        if where is None:
            continue  # the quote no longer occurs: drop it rather than mis-anchor
        start, end = where
        out.append(
            Signal(
                name=j.get("name", "judgment"),
                direction=j["direction"],
                weight=float(j.get("weight", 0.35)),
                detector=j.get("detector", "judge"),
                value=j.get("value"),
                note=j.get("note", ""),
                span=Span.of(text, start, end, level="token"),
            )
        )
    return out


def _as_reference(reference: Any) -> dict[str, Any]:
    """A baseline, from :func:`baseline`'s JSON, or a single earlier reading.

    A previous report's ``meta["readers"]`` is accepted as a one-text baseline, so
    comparing a rewrite with the version before it needs nothing new.
    """
    if isinstance(reference, str):
        try:
            reference = json.loads(_read_source(reference))
        except json.JSONDecodeError as e:
            raise ValueError(
                "baseline must be the JSON from `ductus baseline` (its default format), "
                "or a previous reading's meta['readers']"
            ) from e
    if isinstance(reference, dict) and "n_texts" in reference:
        return reference
    if isinstance(reference, dict) and "n_units" in reference:
        return _pooled([reference])
    raise ValueError("baseline is neither `ductus baseline` output nor a reading")


def _compared(reading: dict[str, Any], reference: Any) -> dict[str, Any]:
    """The reference measure, plus whatever makes it not like-for-like with ``reading``.

    More readers at the same ``k`` agree more often by chance, and a different ``k`` is
    a different measure, so either is said out loud rather than silently compared.
    """
    reference = _as_reference(reference)
    caveats = []
    if reference["k"] != reading["k"]:
        caveats.append(
            f"the reference texts were read at k={reference['k']}, this one at "
            f"k={reading['k']}: different measures"
        )
    if set(reference["n_readers"]) != {reading["n_readers"]}:
        each = ", ".join(map(str, reference["n_readers"]))
        caveats.append(
            f"the reference texts had {each} readers each, this one "
            f"{reading['n_readers']}: more readers agree more often by chance"
        )
    return {**reference, "caveats": caveats}


@host_paths(source="read", judgments="read", baseline="read", out="write")
def gauge(
    source: str,
    *,
    format: str = "markdown",
    segmenter: str = "paragraph",
    detectors: str | Sequence[str] | None = None,
    judgments: str | Sequence[str] | None = None,
    k: int = DEFAULT_K,
    baseline: str | dict[str, Any] | None = None,
    out: str | None = None,
    title: str | None = None,
) -> str:
    """Gauge how machine-written a text reads, and render the result.

    ``source`` is a file path, a literal string, or ``-`` for stdin.
    ``format`` is one of markdown, json, html. ``detectors`` is a comma-separated
    subset of the available detectors, where ``default`` stands for the default ones.
    Naming an outside service (``default,pangram``) sends the whole text to that company;
    it is refused unless the user has switched the service on in their own configuration,
    and :func:`would_send` shows what would go. ``title`` overrides the heading of the
    markdown and html renderings (each has its own default). ``judgments`` is a path to a
    JSON file of an agent's own readings, folded in alongside the deterministic ones. With
    ``out``, the result is written there and a one-line summary is returned.

    Give ``judgments`` several times -- one file per independent reader -- and what is
    folded in is no longer each reader's flags but the sentences at least ``k`` readers
    flag; the report shows each reader's count and that consensus per 1,000 words.
    ``baseline`` is the output of :func:`baseline` on reference texts (a path, the
    JSON text, or the parsed dict), shown beside the consensus; a previous reading's
    ``meta["readers"]`` works too, as a one-text baseline.

    >>> gauge("Sent it Friday. Two sites, not five.").splitlines()[0]
    '# Reading'
    """
    if format not in FORMATS:
        raise ValueError(f"format must be one of {FORMATS}, got {format!r}")
    if isinstance(detectors, str):
        detectors = [d.strip() for d in detectors.split(",") if d.strip()]

    if k < 1:
        raise ValueError(f"k must be at least 1, got {k}")
    text = _read_source(source)
    readers = _readers(judgments)
    reading = None
    if len(readers) > 1:
        reading = consensus(
            text, [js for _, js in readers], k=k, names=[n for n, _ in readers]
        )
        extra = consensus_signals(text, reading)
    elif readers:
        extra = _signals_from_judgments(text, readers[0][1])
    else:
        extra = ()
    if baseline is not None and reading is None:
        raise ValueError(
            "baseline compares a multi-reader consensus; give judgments at least twice"
        )
    meta = {} if reading is None else {"readers": reading}
    if baseline is not None:
        meta["baseline"] = _compared(reading, baseline)
    if out:
        _refuse_if_unwritable(out)
    # A verb does not know who called it. A surface that did not say what it is may be a
    # server somebody built from the verb list, so it gets no outside services.
    with calling_from(current_surface(UNDECLARED)):
        report = _gauge(
            text, segmenter=segmenter, detectors=detectors, extra_signals=extra
        )
    report = dataclasses.replace(report, meta={**report.meta, **meta})
    # Everything that could be checked was, above. If this fails all the same (a full
    # disk), there is no report to say that the text was sent, so the error has to.
    with saying_it_was_sent(report.meta.get("outside", ())):
        return _rendered(report, text=text, format=format, out=out, title=title)


def _refuse_if_unwritable(out: str) -> None:
    """Raise now what opening ``out`` for writing would raise later, creating nothing."""
    if os.path.exists(out):
        with open(out, "a", encoding="utf-8"):
            return
    where = os.path.dirname(out) or "."
    if not os.path.isdir(where):
        raise FileNotFoundError(f"cannot write {out}: there is no folder {where}")
    if not os.access(where, os.W_OK | os.X_OK):
        raise PermissionError(f"cannot write {out}: the folder {where} is read-only")


def _rendered(
    report: Report, *, text: str, format: str, out: str | None, title: str | None
) -> str:
    """The report as ``format``, or, with ``out``, written there and summed up."""
    # Only override when asked: each renderer owns its own default title.
    titled = {} if title is None else {"title": title}

    if format == "json":
        rendered = to_json(report)
    elif format == "html":
        rendered = to_html(
            report, text=text, subtitle=f"{report.n_chars} characters", **titled
        )
    else:
        rendered = to_markdown(report, text=text, **titled)

    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(rendered)
        return (
            f"wrote {out} ({len(rendered)} bytes) -- {report.document.label}, "
            f"lean {report.document.lean:+.2f}, {len(report.signals)} signal(s)"
            + "".join(
                f"; {who_has_it([o])} ({o['status']}), which is not part of that label"
                for o in report.meta.get("outside", ())
                if o["text_left"] != "no"
            )
        )
    return rendered


# Several readers means `--judgments a.json --judgments b.json`, so the flag appends.
# A plain attribute (cw's declared contract), so this module still never imports cw.
gauge._cw = {"params": {"judgments": {"action": "append"}}}


def _readers_beside(source: str, judgments_dir: str | None) -> list[str]:
    """The judgment files for ``source``, by convention.

    ``<stem>.<reader>.json`` in ``judgments_dir`` (default: the source's own
    directory), and every ``*.json`` in a ``<stem>/`` subdirectory of it. So
    ``essay.md`` is read by ``essay.a.json`` and ``essay.b.json`` beside it, or by
    ``essay/*.json``. ``<reader>`` has no dot, so ``essay.v2.a.json`` belongs to
    ``essay.v2.md``, not to ``essay.md``. A file found here that is not a reader's
    judgments is an error, not a reader who found nothing.
    """
    import glob

    stem = os.path.splitext(os.path.basename(source))[0]
    where = judgments_dir or os.path.dirname(os.path.abspath(source))
    esc = glob.escape
    beside = glob.glob(os.path.join(esc(where), esc(stem) + ".*.json"))
    found = [
        f for f in beside if "." not in os.path.basename(f)[len(stem) + 1 : -len(".json")]
    ]
    found += glob.glob(os.path.join(esc(where), esc(stem), "*.json"))
    return sorted(set(found))


def _baseline_markdown(result: dict[str, Any]) -> str:
    def rate(d: dict[str, Any]) -> str:
        r = d.get("per_1000_words")
        return "n/a" if r is None else f"{r:.1f}"

    m, h = result["machine"], result["human"]
    lo, hi = m["range"] or (None, None)
    spread = "" if lo is None else f", {lo:.1f}&ndash;{hi:.1f} across texts"
    out = [
        "# Baseline",
        "",
        (
            f"{result['n_texts']} reference text(s), {result['n_words']:,} words, "
            f"{result['unit']}s flagged by at least k={result['k']} readers "
            f"(readers per text: {', '.join(map(str, result['n_readers']))})."
        ),
        "",
        (
            f"**Machine-leaning consensus: {rate(m)} per 1,000 words** pooled{spread}. "
            f"Human-leaning: {rate(h)} per 1,000 words."
        ),
        "",
        "| Text | Words | Readers | Machine-leaning / 1,000 words | Human-leaning / 1,000 words |",
        "|---|---|---|---|---|",
    ]
    for t in result["texts"]:
        out.append(
            f"| {t['source']} | {t['n_words']:,} | {t['n_readers']} | "
            f"{rate(t['machine'])} | {rate(t['human'])} |"
        )
    out += [
        "",
        (
            "A description of how these texts read to these readers, so another text "
            "can be set beside it. Not a threshold, and not a statement about who wrote "
            "anything."
        ),
        "",
    ]
    return "\n".join(out)


@host_paths(sources="read", judgments_dir="read", out="write")
def baseline(
    sources: Sequence[str],
    *,
    judgments_dir: str | None = None,
    k: int = DEFAULT_K,
    format: str = "json",
    out: str | None = None,
) -> str:
    """The multi-reader consensus density on reference texts, to read a new text beside.

    ``sources`` are files -- typically the author's own writing from before the
    question arose. Each one's readers are found by name: ``<stem>.*.json`` in
    ``judgments_dir`` (default: beside the file), or ``<stem>/*.json`` under it. Every
    text needs at least ``k`` readers.

    The result pools the texts by words and keeps the per-text spread; pass the JSON to
    ``gauge(baseline=...)`` so a report can say *next to this author's own writing*
    instead of giving a bare number. ``format`` is json or markdown. Quotes from the
    reference texts are not included -- only counts.

    It works on files only, so over HTTP (which refuses server paths) it always
    refuses; it is for the CLI, a local MCP host, and the library.
    """
    if format not in ("json", "markdown"):
        raise ValueError(f"format must be json or markdown, got {format!r}")
    if isinstance(sources, str):
        sources = [sources]
    if not sources:
        raise ValueError("baseline needs at least one reference text")
    texts = []
    for src in sources:
        if not os.path.isfile(src):
            raise ValueError(f"{src!r} is not a file; baseline finds readers by filename")
        files = _readers_beside(src, judgments_dir)
        if len(files) < k:
            raise ValueError(
                f"{os.path.basename(src)}: found {len(files)} reader file(s), need at "
                f"least k={k} ({os.path.splitext(os.path.basename(src))[0]}.*.json)"
            )
        names, readers = zip(*_readers(files))
        result = consensus(_read_source(src), readers, k=k, names=names)
        texts.append(
            {
                "source": os.path.basename(src),
                "readers": list(names),
                "k": result["k"],
                "unit": result["unit"],
                "n_readers": result["n_readers"],
                "n_words": result["n_words"],
                # Counts only: the reference texts' own sentences stay out of the output.
                **{
                    d: {f: result[d][f] for f in ("count", "per_1000_words")}
                    for d in ("machine", "human")
                },
            }
        )
    result = {**_pooled(texts), "texts": texts}
    rendered = (
        json.dumps(result, indent=2, ensure_ascii=False)
        if format == "json"
        else _baseline_markdown(result)
    )
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(rendered)
        m = result["machine"]
        return (
            f"wrote {out} -- {result['n_texts']} text(s), machine-leaning consensus "
            f"{m['per_1000_words']} per 1,000 words pooled"
        )
    return rendered


# Several reference texts, one positional each (`ductus baseline a.md b.md`).
baseline._cw = {"params": {"sources": {"nargs": "+"}}}


def detectors() -> list[dict[str, str]]:
    """The available detectors and what each one looks at.

    >>> {d["name"] for d in detectors()} == set(DETECTORS)
    True
    """
    return [
        {"name": name, "summary": (fn.__doc__ or "").strip().splitlines()[0]}
        for name, fn in DETECTORS.items()
    ]


def segmenters() -> list[str]:
    """The available ways of cutting the text into scored units.

    >>> segmenters()
    ['paragraph', 'sentence', 'document']
    """
    return list(SEGMENTERS)


def tells(*, tier: str | None = None) -> list[dict[str, Any]]:
    """The tells catalogue, optionally filtered to one tier (E, W or S).

    >>> len(tells()) > 10
    True
    >>> {t["tier"] for t in tells(tier="E")}
    {'E'}
    """
    from ductus.tells import load_rules

    return [
        {
            "id": r.id,
            "tier": r.tier,
            "message": r.message,
            "weight": r.weight,
            "patterns": [p.pattern for p in r.patterns],
        }
        for r in load_rules()
        if tier is None or r.tier == tier
    ]


@host_paths(source="read")
def would_send(source: str, service: str) -> dict[str, Any]:
    """Show exactly what an outside service would be sent, and the cost. Sends nothing.

    ``source`` is a file path, a literal string, or ``-`` for stdin, as in :func:`gauge`.
    ``service`` is the outside service to ask about, for example ``pangram``. The answer
    has the address, the whole request body, the word count, the estimated cost, what the
    service keeps, and ``missing``: whatever still stops the text from being sent.

    >>> shown = would_send("word " * 120, "pangram")
    >>> shown["sent"], shown["n_words"], shown["estimated_cost_usd"]
    (False, 120, 0.1)
    """
    return _preview(service, _read_source(source), surface=current_surface(UNDECLARED))


def providers() -> list[dict[str, Any]]:
    """Every reader ductus can put to a text, where it runs, and what it would take.

    The facade's registry, in one list: the detectors that run here (``kind``:
    ``here``, or ``local model`` for those that need the ``[local]`` extra), and the
    outside services, with their host, price, what they keep, what they return,
    whether you have switched them on, and whether a key is set (never the key).

    >>> by_kind = {p["name"]: p["kind"] for p in providers()}
    >>> by_kind["tells"], by_kind["classifier"], by_kind["pangram"]
    ('here', 'local model', 'outside service')
    """
    from ductus.detect import DEFAULT_DETECTORS

    here = [
        {
            "name": name,
            "kind": "local model" if getattr(fn, "extra", None) else "here",
            "default": name in DEFAULT_DETECTORS,
            "needs": f"ductus[{fn.extra}]" if getattr(fn, "extra", None) else "",
            "summary": (fn.__doc__ or "").strip().splitlines()[0],
        }
        for name, fn in DETECTORS.items()
    ]
    elsewhere = [
        {
            "name": s.name,
            "kind": "outside service",
            "default": False,
            "needs": f"switched on in your configuration, and {s.key_env}",
            "summary": s.returns,
            "host": s.host,
            "price": s.price,
            "keeps": s.keeps,
            "options": dict(s.options),
            **standing(s),
        }
        for s in SERVICES.values()
    ]
    return here + elsewhere


def _leanings(report: Report, names: set[str]) -> tuple[int, int]:
    """How many segments the readers ``names`` lean machine, and how many human.

    A signal that weighs nothing here (a service's, in a segment that is the whole text)
    still shows which way it points: this counts what each reader said, not the verdict.
    """
    sign = {"machine": 1, "human": -1}
    machine = human = 0
    for segment in report.segments:
        net = sum(
            sign.get(s.direction, 0) * (s.weight or 1e-6)
            for s in segment.signals
            if s.detector in names
        )
        machine, human = machine + (net > 0), human + (net < 0)
    return machine, human


def _compare_markdown(result: dict[str, Any]) -> str:
    head = [
        "Reader",
        "Where it ran",
        "About the whole text",
        "Segments leaning machine",
        "Segments leaning human",
    ]
    rows = [
        [
            r["reader"],
            r["where"],
            r["whole_text"] or "—",
            "—" if r["machine"] is None else str(r["machine"]),
            "—" if r["human"] is None else str(r["human"]),
        ]
        for r in result["readers"]
    ]
    lines = [
        "# Side by side",
        "",
        (
            f"{result['segments']} segments ({result['segmenter']}). Each row is one "
            "reader's own call, shown and not combined. Only the first row is a verdict "
            "ductus stands behind; no reader's number is shown, because none is a "
            "calibrated probability."
        ),
        "",
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
        *("| " + " | ".join(row) + " |" for row in rows),
    ]
    notes = [f"- **{r['reader']}**: {r['note']}" for r in result["readers"] if r["note"]]
    if notes:
        lines += ["", *notes]
    if facts := outside_facts({"outside": result["outside"]}):
        lines += ["", *facts]
    return "\n".join(lines) + "\n"


@host_paths(source="read")
def compare(
    source: str,
    readers: str | Sequence[str],
    *,
    format: str = "markdown",
    segmenter: str = "paragraph",
) -> str:
    """Put one text to several readers and show what each said, side by side.

    ``readers`` is a comma-separated list of providers (see :func:`providers`): outside
    services such as ``pangram`` or ``gptzero``, and detectors such as ``classifier`` or
    ``binoculars``. ductus's own deterministic reading is always the first row, and the
    only one that is a verdict. An outside service is asked only if you have switched
    it on, exactly as in :func:`gauge`; one that is not is listed with what is missing,
    and nothing is sent to it. ``format`` is markdown or json.

    >>> print(compare("Sent it Friday. Two sites, not five.", "").splitlines()[0])
    # Side by side
    """
    if format not in ("markdown", "json"):
        raise ValueError(f"format must be markdown or json, got {format!r}")
    if isinstance(readers, str):
        readers = [r.strip() for r in readers.split(",") if r.strip()]
    unknown = [r for r in readers if r not in DETECTORS and r not in SERVICES]
    if unknown:
        raise KeyError(
            f"unknown reader(s) {unknown}; known: {sorted(DETECTORS)} and the outside "
            f"services {sorted(SERVICES)}"
        )
    text = _read_source(source)
    surface = current_surface(UNDECLARED)
    refused = {
        name: missing
        for name in readers
        if name in SERVICES and (missing := missing_for(name, surface=surface))
    }
    asked = [r for r in dict.fromkeys(readers) if r not in refused]
    with calling_from(surface):
        own = _gauge(text, segmenter=segmenter)
        report = _gauge(text, segmenter=segmenter, detectors=["default", *asked])
    facts = {o["service"]: o for o in report.meta.get("outside", ())}

    def row(name: str) -> dict[str, Any]:
        if name in refused:
            return {
                "reader": name,
                "where": "not asked",
                "whole_text": "",
                "machine": None,
                "human": None,
                "note": "nothing was sent: " + "; and ".join(refused[name]),
            }
        machine, human = _leanings(report, {name})
        if name not in SERVICES:
            fn = DETECTORS[name]
            where = "this machine (model)" if getattr(fn, "extra", None) else "this machine"
            return {
                "reader": name,
                "where": where,
                "whole_text": "",
                "machine": machine,
                "human": human,
                "note": "",
            }
        o = facts[name]
        where = {
            "yes": f"sent to {o['title']}, about ${o['estimated_cost_usd']:.2f}",
            "maybe": f"may have reached {o['title']}",
            "no": "not sent",
        }[o["text_left"]]
        answered = o["status"] == "answered"
        return {
            "reader": f"{name} {o['version']}".strip(),
            "where": where,
            "whole_text": f"'{o['document_said']}' (its words)" if o["document_said"] else "",
            "machine": machine if answered else None,
            "human": human if answered else None,
            "note": "" if answered else o["why"],
        }

    from ductus.detect import DEFAULT_DETECTORS

    ours = set(DEFAULT_DETECTORS)
    machine, human = _leanings(own, ours)
    result = {
        "segments": len(report.segments),
        "segmenter": segmenter,
        "readers": [
            {
                "reader": "ductus (" + ", ".join(DEFAULT_DETECTORS) + ")",
                "where": "this machine",
                "whole_text": own.document.label,
                "machine": machine,
                "human": human,
                "note": "",
            },
            *(row(name) for name in dict.fromkeys(readers)),
        ],
        "outside": list(report.meta.get("outside", ())),
    }
    with saying_it_was_sent(result["outside"]):
        if format == "json":
            return json.dumps(result, indent=2)
        return _compare_markdown(result)


@host_mutating
def switch_on(service: str) -> dict[str, Any]:
    """Switch an outside service on, in your own configuration file. This is consent.

    The same as setting ``enabled: true`` under ``outside: <service>:`` in
    ``~/.config/ductus/config.yaml`` by hand, which is what it writes. Only from your
    own command line or Python; never over MCP or HTTP. The answer says what, if
    anything, still stops a text from being sent (a missing key, typically).
    """
    return switch(service, on=True, surface=current_surface(UNDECLARED))


@host_mutating
def switch_off(service: str) -> dict[str, Any]:
    """Switch an outside service off again. Takes effect before the next text is sent."""
    return switch(service, on=False, surface=current_surface(UNDECLARED))


@host_mutating
@host_paths(target="write")
def install_skills(*, target: str | None = None, write: bool = False) -> dict[str, Any]:
    """Link this package's shipped skills into an agent host's skills directory.

    Defaults to ``~/.claude/skills``. Dry-run unless ``write`` is passed.

    >>> r = install_skills()
    >>> r["dry_run"], len(r["skills"]) > 0
    (True, True)
    """
    from importlib.resources import files
    from pathlib import Path

    src = Path(str(files("ductus.data") / "skills"))
    dst = Path(target).expanduser() if target else Path.home() / ".claude" / "skills"
    names = sorted(p.name for p in src.iterdir() if (p / "SKILL.md").is_file())

    actions = []
    for name in names:
        link = dst / name
        state = "exists" if link.exists() else "new"
        actions.append({"skill": name, "link": str(link), "state": state})
        if write and not link.exists():
            dst.mkdir(parents=True, exist_ok=True)
            link.symlink_to(src / name)
    return {
        "source": str(src),
        "target": str(dst),
        "dry_run": not write,
        "skills": actions,
    }


#: The SSOT the CLI, an MCP server and an HTTP app would all dispatch from.
_dispatch_funcs = [
    gauge,
    baseline,
    compare,
    detectors,
    providers,
    segmenters,
    tells,
    would_send,
    switch_on,
    switch_off,
    install_skills,
]
