# ductus

Gauge which parts of a text read as machine-written, and say why — with every finding anchored to the exact characters that carry it.

```python
from ductus import gauge

report = gauge(open("draft.md").read())
report.document.label  # 'mixed-signals'
report.segments[3].lean  # +0.62  (-1 human … +1 machine)
report.segments[3].signals[0].note
# "a colon introducing a three-part parallel enumeration -- a textbook assistant construction"
```

```bash
pip install ductus
ductus gauge draft.md                                  # a readable diagnosis
ductus gauge draft.md --format html --out report.html  # shaded, hover for the reason
ductus gauge draft.md --format json                    # for a program
```

In palaeography the *ductus* is the characteristic manner and sequence of strokes by which a scribe’s hand is recognised. This package looks for the equivalent in prose.

## There is no percentage in this package, and that is the point

Every detector on the market emits a number like “87% AI”. That number reads as a calibrated probability, is not one, and is how people get falsely accused. What you get here instead is three things you can argue with: a **lean** in [-1, +1], an **evidence strength**, and a coarse **label**. Behind each of them is a list of signals, each with a direction, a weight, the detector that produced it, a plain-language reason, and the exact span it came from.

Four things are true and belong in any report you make from this:

- **Heavily-edited human writing and model-assisted writing look the same.** Re-reading a hard message ten times sands off exactly the irregularity that marks it as human.
- **Detectors over-flag non-native English writers** — 61.3% false positives across seven commercial detectors on non-native TOEFL essays, against near-zero on native-speaker controls [1].
- **Register contamination is real**: people who read model output all day start writing like it, unassisted.
- **No detector survives a motivated adversary**, and that is a proven result rather than a gap in current tooling [2].

So this package describes *text*. It does not make claims about *people*, and it should not be used to.

### And this package’s own false-positive rate is measured

It would be cheap to quote other people’s numbers and not measure our own. Across 350 human-written texts with known proficiency levels, the shipped defaults call a document `leans-machine` — always wrongly, every text in that corpus was written by a person — this often:

|                                         | beginner    | intermediate   | advanced    | native control   |
|-----------------------------------------|-------------|----------------|-------------|------------------|
| **per document** (paragraph / sentence) | 0.0% / 0.0% | 2.0% / 1.0%    | 0.0% / 0.0% | 0.0% / 0.0%      |
| per sentence                            | 0.4%        | 1.6%           | 2.0%        | 0.4%             |

On 1,500 further non-native essays held out from the calibration, the document rate is 0.8% (paragraph) and 0.3% (sentence). **It was bought with recall, and the price is steep**: the document verdict now calls 2 of 100 machine-written essays `leans-machine` where it called 25, so a document label is rare in both directions and the flagged *sentences*, which did not change, are where the evidence is. [`non-native-calibration.md`](misc/docs/non-native-calibration.md) has the pre-registered procedure and every number.

The document verdict is **conservative by design**: it rarely fires, in either direction, so absence of a document label is not evidence that a text is human-written. It is kept for now and will be revisited when a new calibration run exists; the span-level findings are the evidence to read.

That is down from 20.6% overall, then 6.0%, and the way it came down is worth knowing. Three rules were found to be matching **nothing** in machine-written text while implicating 86 human documents between them — two of them were simply broken, catching ordinary negation (“I did not eat from the tree but from the bush”) and the everyday correlative (“not only fast, but also simple”). And the document-level verdict was rebuilt so that it stops treating *accumulation* as *corroboration*: a long document used to be more likely to be accused for being long. [`reducing-false-accusations.md`](misc/docs/reducing-false-accusations.md) has the per-rule table and what it cost (nothing: not one correctly-flagged machine segment was lost).

Two things still to take from it. **A single flagged sentence is much better evidence than a flagged document.** And the bias does **not** run the way the literature predicts: it tracks *formal, fluent, essayistic* writing rather than simple writing, because the deterministic detectors look for rhetorical constructions that good writers also use. Before the document threshold was calibrated (addaix/ductus#30), what remained was concentrated in intermediate and advanced non-native writers, at 10%.

## What it looks at

Four detectors run by default, all deterministic, all free, none needing a model or a key, and none sending the text anywhere.

| Detector   | Finds                                                  | Example                                                                                                    |
|------------|--------------------------------------------------------|------------------------------------------------------------------------------------------------------------|
| `tells`    | Catalogue phrases models overuse, tiered by confidence | “delve”, “it’s important to note”, “In conclusion,”                                                        |
| `forensic` | Mechanical traces of how the text was produced         | a hard line break mid-sentence, mixed straight-and-curly apostrophes, trailing whitespace, em-dash density |
| `rhetoric` | Sentence *shapes* a phrase list cannot see             | “not X but Y”, a colon introducing a three-part parallel enumeration, concession-then-pivot                |
| `rhythm`   | Burstiness — how much sentence length varies           | metronomic paragraphs                                                                                      |

Note that several of these argue *for* a human. A detector that can only ever accuse is not a measuring instrument. In practice the mechanical signals are often the most decisive thing in a file, in either direction.

The deterministic pass finds phrases, artifacts and a few shapes. **It cannot find prose that is machine-written and bland** — for that a model has to read it, which is what the shipped agent skills are for.

Two model-based detectors also ship, behind the `[local]` extra and **off by default**:

| Detector          | Finds                                                                                                                           | Cost                                    |
|-------------------|---------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------|
| `fast-detect-gpt` | Passages a language model finds markedly more predictable — or more surprising — than the rest of the same document             | one CPU pass with `gpt2`                |
| `binoculars`      | The same comparison, via the cross-perplexity of a paired observer and performer, which generalises better to unseen generators | two CPU passes with `distilgpt2`/`gpt2` |
```bash
pip install "ductus[local]"
ductus gauge draft.md --detectors fast-detect-gpt,binoculars
```

They stay opt-in because they need `torch` and a model download, which the default must not. **But if you have installed the extra, turn them on — at their default models.** Measured against a second fixture whose machine text was *not* written to blend into its surroundings, they find 12 of 75 machine-written sentences at 86% precision where the deterministic set finds 0 of 75 — and they falsely accuse human writers far *less* often than the deterministic default does (6.3% of 350 human texts for `binoculars`, against 20.6%).

Do not assume a bigger proxy model is an upgrade. A stronger Binoculars pair was measured, found more machine text on both fixtures, and **nearly doubled its false accusations on human writing** — so the defaults stayed where they were. If you change `model=`, `observer=` or `performer=`, re-run `python misc/measure_false_positives.py --pair-check` for your pair. The numbers, including the unflattering ones, are in [`phase-1-results.md`](misc/docs/phase-1-results.md) and [`phase-2-results.md`](misc/docs/phase-2-results.md); why a continuous score becomes a banded signal rather than a weight is [`curvature-as-evidence.md`](misc/docs/curvature-as-evidence.md).

Note what they do *not* do: they compare passages **within** a document and so cannot say whether a whole text is machine-written. Answering that honestly needs a calibration this package does not have yet.

A third local reader, `classifier`, asks a small open model fine-tuned to tell human from machine text (`MayZhou/e5-small-lora-ai-generated-detector`, MIT, 33M parameters; `model=` takes any Hugging Face sequence classifier). Measured here, it **can only speak for the writer**: every cut on its machine side caught human writers before it found machine text, so it has no machine side at all, while its lowest scores were clean (55 of 588 human paragraphs at or below 0.30, and no machine one). It is free, sends nothing, and is off by default. The numbers are in [`provider-facade-decision.md`](misc/docs/provider-facade-decision.md).

## What leaves your machine

**Nothing, unless you arrange it.** The detectors above run where you run them. (The `[local]` ones download a model the first time; they send nothing.) There are two ways text can leave, and both are your decision:

1. **An outside detection service**, which is off until you switch it on, as below.
2. **An agent using the shipped skills.** The agent reads the text, so whoever runs its model receives it, as with anything else you show an agent.

Two outside services have an adapter. [Pangram](https://www.pangram.com) comes first, because it makes the fewest false accusations, or ties for the fewest, in every independent test found ([the comparison](misc/docs/research/outside-detectors.md)). Using it sends the **whole text** to that company, which stores it in the United States until you ask for its deletion or 365 days after your license expires, whichever comes first, and says it does not train on it. It costs $0.05 for each started 100 words (prices and policy as of 23 December 2026). [GPTZero](https://gptzero.me) is the second: the most widely used, as careful as Pangram in two of the independent tests, and sold by monthly plan. Its developer page says API text is not stored or trained on, while the policy of its new owner says content trains models unless switched off in the account, so check that setting. Why these two, and what the others would need, is [`provider-facade-decision.md`](misc/docs/provider-facade-decision.md).

See what would be sent, where and at what cost. This sends nothing and needs no account:

```bash
ductus would-send draft.md pangram
```

To use one, **two things must both be true**. First, switch it on, which writes `enabled: true` into your own `~/.config/ductus/config.yaml` (in your own terminal only: never over MCP or HTTP, nor by a program without a terminal; `switch-off` undoes it):

```bash
ductus switch-on pangram
```

or edit the file yourself:

```yaml
outside:
  pangram:
    enabled: true
    # allow_from: [mcp, http]   # only if callers over MCP or HTTP may use it too
    # max_chars: 20000          # a longer text is not sent
    # timeout: 60               # seconds, for the whole exchange
    # max_cost_usd: 1.00        # a text estimated to cost more is not sent
    # api_key: "..."            # or leave it in PANGRAM_API_KEY
    # options: {model: pangram-4}   # only the request fields the service declares
```

The file has to be yours, and writable only by you (`chmod 600 ~/.config/ductus/config.yaml`), or it is refused. The key can be in that file or in `PANGRAM_API_KEY`; if both are set, **the file’s is used**, because a variable may come from a project you are only visiting.

Then name the service in the call:

```bash
ductus gauge draft.md --detectors default,pangram
```

GPTZero is the same, with `gptzero` and `GPTZERO_API_KEY`. `ductus providers` lists every reader, local or outside, with its price and terms, whether you have switched it on, and whether a key is set (never the key).

### Several readers, side by side

```bash
ductus compare draft.md pangram,gptzero,classifier,binoculars
```

One row per reader: what it said about the whole text, in its own words, and how many passages it leaned each way. ductus’s own reading is the first row and the only verdict; the others are shown, not combined, because a verdict built from them would be decided by readers nobody here has measured. A service you have not switched on is listed with what is missing, and nothing is sent to it. For a program, `--format json`; for the raw answer a service gave, probabilities included, `ductus.outside.consult(service, text)` returns it to your Python and nowhere else.

| The call comes from                                                      | not named in the call (default, `default`, `all`, `*`)   | named, not switched on   | named, `enabled: true`   | named, `enabled: true` and `allow_from` lists this surface   |
|--------------------------------------------------------------------------|----------------------------------------------------------|--------------------------|--------------------------|--------------------------------------------------------------|
| the `ductus` command                                                     | not sent                                                 | refused                  | **sent**                 | **sent**                                                     |
| your own Python (`ductus.gauge`)                                         | not sent                                                 | refused                  | **sent**                 | **sent**                                                     |
| MCP: `ductus-mcp`, or a tool of your own around `ductus.gauge`           | not sent                                                 | refused                  | refused                  | **sent**                                                     |
| HTTP: `ductus-http`                                                      | not sent                                                 | refused                  | refused                  | **sent**                                                     |
| an HTTP service of your own on `ductus.tools`                            | not sent                                                 | refused                  | refused                  | refused                                                      |
| an HTTP service of your own on `ductus.gauge`                            | not sent                                                 | refused                  | **sent**                 | **sent**                                                     |
| an MCP tool of your own that calls `ductus.gauge` in its own thread pool | not sent                                                 | refused                  | **sent**                 | **sent**                                                     |

Having a key is not consent: every cell is the same with the key set, and without one nothing is sent. No environment variable switches a service on or moves that file, except on Windows, where the file is looked for in the folder that `USERPROFILE` names. The last two rows are your own Python as far as `ductus` can tell: nothing marks a call as coming from a web request, and a new thread does not know which MCP request it is working for. Wrap the endpoint in `ductus.outside.called_over("http")`, or the function you hand to the pool in `ductus.outside.called_over("mcp")`, and it follows the HTTP or MCP row. A refusal says what is missing. This is a guard against accidents, not against a program that can already edit your files.

The report says that the text left, where it went, the estimated cost, and what the service labelled. The labels become signals on the passages they are about, capped at the weight of the model-based detectors, and the service’s probability is not repeated. **They never count in the document verdict**, which is what this package’s own evidence says and nothing else: one label over a whole text would otherwise decide it alone. For the same reason they show, without weight, in a segment that is the whole text. The report says so beside the verdict. If the service fails, takes too long or the text is too long, the report says so and the rest of the reading is unchanged. Everything local runs first, and if something still fails after the text has gone, or you press Ctrl-C, the message says it was sent, or may have been, and to whom. Nothing is sent after the time limit. The configuration is read again just before each text is sent, so switching the service off takes effect at once.

## How it fits together

``

The three amber boxes are the seams — each is one keyword argument. Everything below `Report` is a renderer, and renderers are pure functions of it: nothing in the analysis knows or cares which one you call, and adding a fourth changes nothing upstream.

## Renderings

One analysis, three outputs. Pick by who is reading.

| Renderer                  | CLI                               | Output                                                                                           | Reach for it when                                                                             |
|---------------------------|-----------------------------------|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| `to_markdown(report)`     | `ductus gauge draft.md`           | A synopsis, a table of flagged segments, then a *Why* section quoting each signal and its reason | A terminal, a PR comment, a document, an agent that needs to reason about the result in prose |
| `to_html(report, text=…)` | `--format html --out report.html` | One self-contained file — no build step, no CDN, no network                                      | You want to *see* where the evidence is, and read why without losing your place               |
| `to_json(report)`         | `--format json`                   | The full structure: every span, signal, weight and reason                                        | A frontend, a pipeline, a calibration run, anything that is not a person                      |

### The HTML rendering

![Hovering a highlighted span in a ductus HTML report: the reason, direction, weight and detector appear beside it](https://raw.githubusercontent.com/thorwhalen/ductus/main/misc/demo/ductus-report.gif)

Hover (or keyboard-focus) any highlight and the reason appears beside it — which detector fired, which direction it argues, and what it weighs. Paragraphs carry a left border and a lean badge; the bar under each one is its evidence, one segment per signal.

Two deliberate choices, both from the annotation-systems research in [`misc/docs/research/`](misc/docs/research/annotation-editing-ux.md):

- **Hue encodes score, and only score.** A perceptually-uniform ramp, warm for machine-leaning and cool for human-leaning, with lightness re-clamped per theme so it works in light and dark mode. Overlap is shown *structurally*, in the lane under the paragraph, never by blending colours — stacking translucent fills is what makes overlapping highlights unreadable.
- **The reason is anchored to the highlight**, not parked in a corner, so the eye does not have to leave the text to find out why. Below 640px it falls back to a bottom sheet.

The GIF above was recorded with [`walkthru`](https://github.com/thorwhalen/walkthru) driving a real browser — the script is [`misc/demo/make_gif.py`](misc/demo/make_gif.py), and it is the whole pipeline: measure where the highlights are, build a demo document whose camera zooms to them, play it against a recording page, render the capture to a GIF.

## Agent skills

The primary surface. Two skills and a subagent ship inside the package and install with one command:

```bash
ductus install-skills --write          # links them into ~/.claude/skills
```

- **`ductus`** — what may and may not be claimed from a text, and which task is which.
- **`ductus-gauge`** — the full reading: the deterministic scan, then a judgment pass with rubrics for the nine machine-leaning and six human-leaning *shapes* that regular expressions miss, then the write-up.
- **`ductus-reader`** (subagent) — does the whole reading in its own context and returns a finished diagnosis.

An agent’s own reading folds back in beside the deterministic signals, anchored by quote:

```bash
ductus gauge draft.md --judgments judgments.json --format html --out report.html
```

A quote that no longer occurs is dropped rather than mis-anchored, so re-running after an edit is safe.

### Several readers, and a baseline to read them beside

One reader’s judgments turn out to be too noisy to measure a rewrite with. Fresh, strict close readers each flagged about 40 machine-leaning shapes in every version of a 3,700-word essay across five rounds of rewrites, mostly on text the previous reader had passed, so the raw count could not tell a round that helped from one that did not. What did move was the number of **sentences that independent readers both flag**. So `--judgments` can be given once per reader:

```bash
ductus gauge essay.md --judgments essay.a.json --judgments essay.b.json --judgments essay.c.json
```

With two or more readers the report gets a **Readers** section: each reader’s count of flagged sentences (machine- and human-leaning, plus any quotes that were not found), and the **consensus** — sentences flagged by at least `k` readers (`-k`, default 2) — as a density per 1,000 words. Only the consensus is folded into the segments; a single reader’s flags are a reading, not a finding.

A density on its own is a bare number. `baseline` takes the same measure on reference texts, typically the author’s own writing from before the question arose:

```bash
ductus baseline 2019-essay.md 2020-essay.md --out baseline.json   # readers: 2019-essay.*.json, or 2019-essay/*.json
ductus gauge essay.md --judgments essay.a.json --judgments essay.b.json --baseline baseline.json
```

The baseline pools the texts by words and keeps the per-text range, because two reference essays at 2.4 and 9.3 per 1,000 words say something a pooled 5.0 hides. Its output carries counts only, never a sentence from the reference texts. When the reference texts had a different number of readers, or were read at a different `k`, the report says the comparison is not like-for-like rather than comparing silently. The prompt for spawning the independent readers is in the `ductus-gauge` skill.

None of this is a probability. It describes how a text reads to these readers next to how the author’s own writing reads to them; it says nothing about who wrote either.

## MCP

The same verbs the CLI dispatches, as MCP tools:

```bash
pip install "ductus[mcp]"
ductus-mcp                    # stdio, for a local agent host
```

`gauge`, `baseline`, `detectors`, `segmenters`, `tells` and `would_send`. An outside service is refused here unless your configuration allows it over MCP ([the table]()). `install_skills` is deliberately absent: it symlinks into an agent host’s skills directory, and a person typing that at a CLI chose to in a way a remote caller did not.

There is **no second verb list**. `ductus.mcp.TOOL_REFS` is derived from the one list the CLI already dispatches, so the two surfaces cannot drift — and a verb that changes the host declares that at its own definition rather than by appearing in some other list. `middleware=` and `auth=` pass straight through `mk_mcp()` for a deployed server.

## HTTP

The same verbs again, over HTTP:

```bash
pip install "ductus[http]"
ductus-http                   # http://127.0.0.1:8000, and /docs for the OpenAPI UI
```

```bash
curl -s localhost:8000/gauge -H 'content-type: application/json' \
  -d '{"source": "Great question! Let us delve in.", "format": "json"}'
```

Same rule as MCP, one layer further: `ductus.http.ROUTED_FUNCS` is *derived* from the CLI’s list, so a third surface still means no second implementation and no parity test. The typed TypeScript client the frontend imports is generated from this app’s own OpenAPI (`ductus.http.export_client()`), so a changed Python signature becomes a TypeScript type error rather than a runtime surprise.

**This surface found something the other two could not.** `gauge(source=...)` reads a file when the string names one, and `gauge(out=...)` writes one. That is exactly right when you typed the command yourself — and an arbitrary file read and an arbitrary file write when the caller is a stranger. Neither the CLI nor a local stdio MCP host can see it, because on those surfaces it is not a bug. The verbs now declare which of their parameters address the filesystem (`@host_paths(source="read", out="write")`, a sibling of the existing `@host_mutating`), and the HTTP adapter refuses them by reading that declaration rather than by knowing anything about `gauge`. `mk_app(guard_host_paths=False)` turns it off for a loopback service you run for yourself. It does not turn on outside services: those are refused with a 403 unless your configuration allows them over HTTP ([the table]()).

## The editor: score, edit, score again

An example frontend lives in [`frontend/`](frontend/) — paste a text, read it, edit it, read it again, with every finding anchored to the characters that carry it.

```bash
pip install 'ductus[http]'
cd frontend && npm install && npm run build
ductus-http                     # serves the UI and the API from one origin
```

Three things decide its design, and the first two are correctness rather than taste:

- **The editor does not tidy the text.** A normal rich-text editor turns `'` into `’`, trims trailing whitespace and collapses lone newlines. This package reads all three as evidence, and `mixed-apostrophes` and `trailing-whitespace` argue for a **human**. An editor that quietly normalised the text would be deleting the evidence that exonerates people. So the ProseMirror schema is one whitespace-preserving block, which also makes a plain offset `o` exactly position `o + 1`.
- **An edit invalidates, it never re-anchors.** Positions are kept exact through every keystroke (ProseMirror’s `Mapping`); validity is not inherited. A finding whose text has changed goes hatched and reads “unverified” until you read again — re-attaching an old score to new text is a false claim, not a stale cache. A finding is invalidated when the edit touches its characters *or anywhere in its segment*, because segment scores are per unit of text; the document verdict is invalidated by any edit at all.
- **The TypeScript is generated from the Python.** `frontend/src/generated/client.ts` from the service’s OpenAPI, `report.ts` from the dataclasses in `base.py`. `tests/test_generated_sources.py` fails if they drift, so a renamed field is a failing `pytest` run rather than an `undefined` in a browser.

The stack is Vite + TypeScript + ProseMirror and deliberately no framework, no state library and no persistence. Why, and what each of those costs, is in [`misc/docs/frontend-stack-decision.md`](misc/docs/frontend-stack-decision.md).

**The interface holds the same line the reports do.** No percentage anywhere. The measured false-positive rate sits beside the verdict rather than in a footer, loudest in the one case where the verdict is a claim about a person — because an interface makes a verdict feel authoritative in a way a paragraph does not, and the person most likely to be wronged by this page is the careful essayist whose prose it just lit up.

## Seams

Three, each one keyword argument, each defaulting to something that genuinely works:

```python
gauge(text, segmenter="sentence")  # or "paragraph", "document", or a callable
gauge(
    text, detectors=["forensic", "rhetoric"]
)  # or your own (text, span) -> Iterator[Signal]
gauge(text, aggregate=my_scorer)  # (signals, *, n_chars) -> (lean, strength, label)
```

The `aggregate=` default is `density_aggregate`, which divides evidence by how much text produced it: two stray signals mean something different in 600 characters than in 3000. The length-blind `aggregate` it replaced is still exported, and the measurement that chose between them is in [`phase-2-results.md`](misc/docs/phase-2-results.md) — it cut false accusations on human text from 34.3% to 20.6% at no measured cost in findings.

A detector is a plain function `(text, span) -> Iterator[Signal]`. Fast-DetectGPT and Binoculars are exactly that and nothing more — `ductus/curvature.py` adds no base class, no core change and no import cost. A detector that asks an outside service has the same shape too: `ductus/outside.py` holds the permission, limits, failure handling and disclosure once, and a second service is one `Service` record with two small functions (what to ask, how to read the answer).

`DETECTORS` is the registry of everything nameable; `DEFAULT_DETECTORS` is what `detectors=None`, or the name `"default"`, means. They are deliberately different lists — a detector joins the default by beating what is already there on `tests/fixtures/mixed_authorship.json`, which `python misc/measure_detectors.py` measures.

For long documents, `iter_segments` is the streaming core and `gauge` is the batch facade over it.

## Spans survive editing

Every `Span` carries character offsets *and* the W3C Web Annotation redundant selectors (`quote`, `prefix`, `suffix`), because plain offsets do not survive an edit to the text. That is what lets a viewer re-find a finding after the document changed, and what a future edit-and-re-score UI is built on.

## Relationship to `deslop`

`ductus` is the read side: *where does this text read as machine-written, and why*. [`acquaint`](https://github.com/thorwhalen/acquaint)’s `deslop` is the write side: *make my draft not read that way, in my voice, calibrated to this reader*. They share this package’s tells catalogue — `acquaint` imports it — and compose naturally: gauge, deslop the flagged spans, gauge again.

They are separate packages because they have different inputs. `deslop` needs a model of the reader; `ductus` must work on a stranger’s text with nothing but the text.

## Install

```bash
pip install ductus              # the core: pyyaml and cw, nothing else
pip install "ductus[local]"     # + Fast-DetectGPT and Binoculars: offline, no API key, opt-in
pip install "ductus[mcp]"       # + the MCP server (`ductus-mcp`)
pip install "ductus[http]"      # + the HTTP service (`ductus-http`) and its typed client
```

## References

[1] [Liang W, Yuksekgonul M, Mao Y, Wu E, Zou J. GPT detectors are biased against non-native English writers. *Patterns* 2023.](https://arxiv.org/abs/2304.02819)

[2] [Sadasivan VS, Kumar A, Balasubramanian S, Wang W, Feizi S. Can AI-Generated Text be Reliably Detected?](https://arxiv.org/abs/2303.11156)

[3] [Sanderson R, Ciccarese P, Young B. Web Annotation Data Model. W3C Recommendation, 2017.](https://www.w3.org/TR/annotation-model/)

[4] [Tolstykh I, et al. LLMTrace: A Corpus for Classification and Fine-Grained Localization of AI-Written Text. arXiv:2509.21269.](https://arxiv.org/abs/2509.21269) — the ground-truth fixture in `tests/fixtures/` is a slice of this, Apache-2.0.
