# ductus — dev notes for the agent working on this repo

`ductus` gauges which parts of a text read as machine-written, and says why, with every finding anchored to exact characters. The *ductus* is the palaeographer's term for the stroke-manner that identifies a scribe's hand.

## Seams, defaults, surfaces (read this before adding anything)

| Seam | Current default | Built surfaces |
|---|---|---|
| `segmenter=` | `"paragraph"` (also `"sentence"`, `"document"`, or any callable) | **CLI** (`cw` over `tools._dispatch_funcs`), **agent skills** (`ductus/data/skills/`), **MCP** (`py2mcp` over the same list) |
| `detectors=` | `tells`, `forensic`, `rhetoric`, `rhythm` — all deterministic, zero extra deps. `fast-detect-gpt`, `binoculars` and `classifier` (an open fine-tuned model, human side only) ship in the `[local]` extra: registered, **opt-in**, off by default — see `misc/docs/phase-1-results.md` and `misc/docs/provider-facade-decision.md`. `pangram` and `gptzero` send the text out and are not registered here at all: they are `outside.SERVICES`, one file each in `ductus/services/`; see the outside-services invariant. The facade's design and the providers kept open: `misc/docs/provider-facade-decision.md` | MCP / HTTP / frontend: **questions answered, not built** — see `misc/docs/roadmap.md` |
| `aggregate=` | `score.density_aggregate` — scores a **segment**. `score.aggregate` is the length-blind original, still exported. The **document** verdict is `score.roll_up` over the segment verdicts and is deliberately *not* a seam: replace it by rolling up `iter_segments()` yourself, **with local detectors only**: an outside service's signals weigh in those segments, so rolling them up would let it count in your document verdict, which `gauge()` never allows | |

**NOT seams**, on purpose: report templates, arg parsing, the four dataclasses, the colour ramp, the tier→weight map.

## Shape

```
base.py      Span / Signal / Segment / Report -- the contract every module speaks
segment.py   segmenters (the `segmenter=` seam); pure generators over exact offsets
tells.py     the catalogue: load_rules, iter_tell_matches, metrics  <- acquaint imports these
detect.py    the four deterministic detectors (the `detectors=` seam) + the registry
curvature.py Fast-DetectGPT and Binoculars ([local] extra, deferred torch import)
classifier.py an open fine-tuned classifier ([local] extra); human side only, by measurement
services/    one file per outside service (pangram.py, gptzero.py) + base.py, the contract
outside.py   outside services: permission, switch-on, preview, transport, disclosure, consult()
wire.py      the HTTPS request behind outside.py: one deadline, a line that can be cut, and whether the text got out
score.py     (density_)aggregate() per segment; roll_up() per document. No percentage. Ever.
core.py      iter_segments() streams, gauge() batches over it
consensus.py several readers' judgments -> sentences >= k agree on, per 1,000 words; pooled() baselines
render.py    to_json / to_markdown / to_html (self-contained, no CDN, two-channel highlighting)
tools.py     the verb SSOT: JSON in, JSON out, never prints or exits
mcp.py       the MCP surface ([mcp] extra); TOOL_REFS is DERIVED from _dispatch_funcs
__main__.py  cw.dispatch over tools._dispatch_funcs -- one line, no adapter
data/        tells.yaml, skills/, agents/
```

## Invariants (each one is load-bearing)

- **No percentage, no verdict about a person.** `lean` + `strength` + a coarse label, and every number traceable to a quoted span. The full argument is `misc/docs/why-no-percentage.md`; do not weaken it without reading it.
- **Human-leaning signals are first-class.** A detector that can only accuse is not a measuring instrument. Mechanical artifacts (mid-sentence line breaks, mixed apostrophes, L2 slips) are often the most decisive evidence in a file.
- **An offset always finds the text it claims.** Every `Span` carries offsets *and* quote/prefix/suffix. `tests/test_ground_truth.py::test_every_signal_span_indexes_the_original_text` is the guard. A judgment whose quote is gone is **dropped, never re-anchored by offset** — mis-anchoring attaches a reason to text it was never about.
- **A detector is a function, not a class.** `(text, span) -> Iterator[Signal]`. If yours needs a base class or a registry, it is not a detector yet.
- **Nothing in `tools.py` prints or exits.** The CLI is `cw`; MCP is `py2mcp` string refs to the same functions.
- **A surface never gets its own verb list.** `ductus/mcp.py` *derives* `TOOL_REFS` from `tools._dispatch_funcs`, so there is nothing to keep in sync and no parity test to write — a parity test between two surfaces means there are two implementations. A verb that changes the host declares it at its own definition with `@host_mutating`, and surfaces filter on that property rather than on a second list.
- **Text leaves the machine only when the service is named in the call AND switched on in the user's own file.** Over MCP and HTTP the file must also list that surface in `allow_from`. `outside.missing_for` is the whole rule; the README has the table and `tests/test_outside.py` drives every cell through the real surfaces. So: a service goes in `outside.SERVICES`, never in `DETECTORS` or `DEFAULT_DETECTORS`; no environment variable, argument or default may grant permission or move the file; an API key is not consent; a new surface wraps its verbs in `outside.called_over(...)`, and one that does not is refused (a tool around `ductus.gauge` itself is recognised over MCP, but not over HTTP, nor in a thread pool of the tool's own). The file is read again before every send.
- **An outside service never counts in the document verdict**, only in the segments its labels are about, and in none that is the whole text: `core.gauge` rolls up the local segments before it asks. It asks last, so nothing local can fail once the text has gone, and an error or a Ctrl-C after that names who has the text, or may have it. `text_left` is `yes`, `no` or `maybe`, noted by the transport as it writes; never assume.
- **An adapter reads a service's words, never its scores**: a label and a coarse band per passage, and a word for the whole text (disclosed, never in a verdict). A service that answers only in numbers is banded at **the vendor's own published cut** or not adapted; ductus never picks a threshold on a vendor's score. So no probability can leak into a report. The raw answer reaches only a Python caller of `outside.consult()`, never a report, renderer or surface. Whatever a service or transport says when it fails is replaced by our own words: it may quote the text or the key.
- **Switching a service on is the user's act.** `ductus switch-on <service>` writes `enabled: true` into the user's own file, from the CLI or their own Python only; it is `@host_mutating`, so MCP and HTTP never list it, and it refuses any other surface. It refuses to rewrite a file with comments. A user's `options:` may set only the request fields a service declares, as plain words, so no option can redirect, publish or replace the text.
- **Side by side is not a verdict.** `ductus compare` shows each reader's own call in its own row; ductus's deterministic reading is the first row and the only verdict. Never fold the rows into one number.
- **The core stays cheap to import.** `torch`/`transformers` live in the `[local]` extra behind deferred imports. `pyyaml` and `cw` are the only hard dependencies.
- **With several readers, only their consensus enters the report.** One reader's flags vary more between readers than between rewrites (thorwhalen/ductus#20); what is scored is the sentences at least `k` readers flag, and a single `--judgments` keeps its original behaviour. A baseline is counts only -- the reference texts' sentences never leave `baseline()`.
- **"No findings" is a weak result, not a clean bill**, and the renderers say so.
- **The deterministic layer has high precision and low recall** — 7 signals across the 12 known-mixed fixture documents at sentence granularity (12 at paragraph). `tests/test_ground_truth.py` asserts that floor rather than a flattering number. Do not raise the assertion to make a change look good.
- **Calibrate the instrument, not the verdict.** Fitting may tune how much each *kind* of evidence weighs, or how evidence is normalised — properties of the tool, publishable as a table. It may never produce a per-document estimate of P(machine), however renamed. The operational test: if a reader who knows the procedure can invert the reported output back into a probability, the package is emitting one. `lean` must stay a ratio that reaches ±1.0 on a single weak signal; that jaggedness is the guardrail, not a defect. Full argument: `misc/docs/what-calibration-means-here.md`.
- **This package's own false-positive rate is measured** — at most 0.8% of human-written documents (2 of 350 in the dev set, 12 of 1,500 held-out non-native essays) are called `leans-machine` by the shipped defaults, down from 20.6% and then 6.0% (`misc/docs/non-native-calibration.md`, `misc/docs/reducing-false-accusations.md`; the original measurement is `misc/docs/phase-2-results.md`). The last step raised `DOCUMENT_STRENGTH_FLOOR` and cost most of the document verdict's recall on machine essays (25% → 2%); segment verdicts did not change. The bias runs toward *formal, fluent* writing, not simple writing, which is the opposite of the direction the literature warns about and is explained by what the deterministic detectors look for. Re-measure with `python misc/measure_false_positives.py` and `python misc/measure_document_threshold.py` after any change to rules, weights or thresholds.
- **A rule's `tier` and its `weight` answer different questions.** `acquaint` enforces by tier; `ductus` weighs by weight. A rule can be right about one and wrong about the other (`summary-closer` is: good style advice, near-worthless authorship evidence). A per-rule `weight:` in `tells.yaml` changes **this package only** — `acquaint` reads `tier` and never `weight`, verified in its source. Changing a `tier`, or a **pattern**, is a two-repo decision: run `acquaint`'s suite and land it there too.
- **A detector joins `DEFAULT_DETECTORS` by measurement, never by being new.** `DETECTORS` is the registry; `DEFAULT_DETECTORS` is what `detectors=None` means, and they are deliberately not the same list. The gate and its criterion are `misc/measure_detectors.py`; the standing result is `misc/docs/phase-1-results.md`. The model-based pair did not clear it and is off by default.

## Conventions

- Python ≥ 3.10, keyword-only from the 2nd or 3rd position, functional over OOP, dataclasses for data.
- Every module has a docstring with doctests that run (`pytest --doctest-modules ductus`).
- Tests in `tests/`; two vendored ground-truth fixtures — `mixed_authorship.json` (LLMTrace, Apache-2.0, interleaved machine spans) and `roft_boundary.json` (RoFT, MIT, one human prefix then a machine continuation). Neither may be edited to make a test pass. Their shapes differ on purpose: a detector that only works on one of them has a result about the fixture.
- Corpora that cannot be redistributed are **measured, not vendored**: `misc/measure_false_positives.py` downloads W&I+LOCNESS to `~/.local/share/ductus/corpora/` and the numbers are committed instead of the data. Never add a non-redistributable corpus to the repo.
- Conventional Commits, no AI attribution.

## Cross-package

`acquaint.deslop` imports this package's catalogue (`load_rules`, `iter_tell_matches`, `metrics`, `TIER_WEIGHT`) instead of carrying its own, and layers recipient calibration on top. `tests/test_tells_contract.py` pins that contract — breaking it breaks `acquaint`'s linter.
