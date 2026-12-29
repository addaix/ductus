# ductus as a facade over AI-text detectors

**Status:** accepted, 29 December 2026. **Seam:** `detectors=` (unchanged), with outside services in `ductus.services`, one file each.

## Context

`ductus` started as one reader of a text: its own deterministic detectors, with evidence anchored to characters. The aim is a facade over the AI-text detectors on the market, so that one call can put a text to several of them. Concrete adapters are built for a few providers only (the free ones that are fairly good, and the best or most used paid ones), and the interface is designed from all of them, so that the rest can be added without changing it.

Two things were already in place. `detectors=` takes any `(text, span) -> Iterator[Signal]`, so a local model is one more function. And `ductus.outside` (addaix/ductus#40) already asked Pangram, with a permission rule, a time limit, disclosure of what left the machine, and a translation of labels into signals. This decision generalises that rather than replacing it.

## What the providers look like

The design was drawn from every provider in the benchmarks gathered for this decision: the independent tests by Epoch AI [1], Jabarian and Imas at Chicago Booth [2], Karr et al. at Notre Dame [3] and Van Vlasselaer et al. at VUB [4]; the RAID leaderboard and paper [5, 6], with 69 submitted detectors; and two vendor reports [7, 8]. Their APIs, where one exists, differ along these lines:

| Dimension | Range found | Where the facade puts it |
|---|---|---|
| Input | plain text; some take a file or a URL; limits from 300 characters minimum (Winston AI) to 150,000 maximum (GPTZero, Winston AI); some detect language, some take it | `Service.request(text)`; `min_words`, `max_chars` (also the user's spending guard); a URL or file input is not offered, because ductus always sends exactly the text it reads |
| Output, whole text | a class (`human`/`ai`/`mixed`), a confidence category, a human or AI score from 0 to 100, fractions per class | `Answer.document`: the service's own words, disclosed beside the reading and **never part of the verdict** |
| Output, passages | labelled windows with offsets (Pangram); highlighted sentences without offsets (GPTZero); scored sentences (Winston AI, Sapling, Originality.ai); labelled sections with offsets (Copyleaks) | `Passage(quote, start, end, said, direction, band)`; offsets are checked against the text and the words searched for when they do not hold |
| Confidence | coarse words (`High`/`Medium`/`Low`, `high`/…/`reject`), or numbers only | `band`: `strong`, `moderate` or `weak`. A number may become a band only at a cut **the vendor itself publishes** |
| Model attribution | some name a model family or a sub-class (`pure_ai`, `ai_paraphrased`) | left in `Answer.raw` (below); not read yet |
| Auth | a key in a header (`x-api-key`), a bearer token, a key in the body | `Service.auth`, default `in_header("x-api-key")`; `as_bearer` ships; a body field is kept open |
| Jobs | at once (GPTZero), a task to poll (Pangram), webhooks (some enterprise APIs) | `read(first, call, wait)`: polling within the one time limit; webhooks kept open |
| Cost and limits | per word, per character, per credit, by monthly plan; hourly limits | `cost_usd(text)` and `price`: shown by `ductus would-send` before anything is sent, and disclosed in the report after; `max_cost_usd` in the user's file refuses a text estimated to cost more; a refused or rate-limited call is a failure the report states |
| Escape hatches | model versions, dashboard links, storage switches, language | `options`: request fields a service declares, set in the user's own file, plain words only; `consult()` returns `Answer.raw` to a Python caller |

Local models fit the same seam without the outside machinery: a fine-tuned classifier or a zero-shot statistic is a detector function, under the `[local]` extra.

## Decision

1. **The seam stays `detectors=`.** A provider is named there like any detector: `detectors=["default", "pangram", "gptzero", "classifier"]`. There is no second argument and no second registry for callers to learn.
2. **Outside services are records, one file each** (`ductus/services/<name>.py` defines `SERVICE`), in `SERVICES`, never in `DETECTORS` or `DEFAULT_DETECTORS`. Everything that is the same for all of them stays in `ductus.outside`: the permission rule (named in the call **and** switched on in the user's own file, plus `allow_from` over MCP or HTTP), the deadline, anchoring, failure, and what the report discloses. Adding a provider is a file and one line in `ductus/services/__init__.py`.
3. **An adapter reads words, not numbers.** A label and a band per passage, and a word for the whole text. Where a service only gives numbers, the band comes from the vendor's own published cut, or the service is not adapted. No number crosses into a report.
4. **One cost matrix for every opinion nobody can inspect** (`outside.WEIGHTS`), and one for each local model (`classifier.MACHINE_BANDS` / `HUMAN_BANDS`, `curvature.BANDS`). Their status is below.
5. **Side by side is its own verb**, `ductus compare`, because combining the readers into one verdict would let an unmeasured service decide it. Each row is one reader's call; ductus's own reading is the first row and the only verdict.
6. **Switching a service on is the user's act.** `ductus switch-on <service>` writes `enabled: true` into the user's own file, from their command line or their own Python only; it is a host-changing verb, so MCP and HTTP never offer it. An API key is still not consent.
7. **Two narrow escape hatches.** `options` (declared request fields, plain words, so nothing can redirect or publish the text) and `consult(service, text)`, which returns the service's raw answer to Python and to nobody else.

## The providers chosen

| Provider | Kind | Why |
|---|---|---|
| **Pangram** (`pangram`) | paid, outside | Fewest false accusations, or tied for fewest, in every independent test: 0 of 495 human passages in Epoch AI's test [1], 0% on pre-ChatGPT abstracts at Notre Dame [3], 0% on VUB's human texts [4]; it also found by far the most machine text in VUB's fully generated documents (86%, against 14% for GPTZero and Copyleaks and 0% for Turnitin) [4]. Labels and bands per window, with offsets; an individual can buy prepaid credit. |
| **GPTZero** (`gptzero`) | paid, outside | The most widely used dedicated detector, and as careful as Pangram in Epoch AI's test (0 of 495) [1] and on Notre Dame's pre-ChatGPT abstracts (0%) [3]. Its answer is words, not only numbers: a call with a confidence category, and highlighted sentences. Costs: it missed 44% of model rewrites in two tests (44.2% at Notre Dame [3]; it detected 56.3% in Vals AI's [9]), it has no free API tier, and its own pages currently disagree about whether API text is used for training ([research note](research/outside-detectors.md), refs 7–10). |
| **Open classifier** (`classifier`) | free, local | Nothing leaves the machine and nothing is paid. `MayZhou/e5-small-lora-ai-generated-detector` (MIT, 33M parameters) finds 94% of RAID's machine text at a 5% false-positive rate [5], next to 95% for Desklib at twelve times the size. Measured here it cannot accuse safely (below), so it speaks only for the writer. |
| Fast-DetectGPT, Binoculars | free, local | Already shipped; Binoculars is on RAID at 79% [5]. Unchanged. |

Sapling has the cheapest API and the best retention switch, and was not chosen: about 18% false accusations in the one large independent test [9].

### What the free classifier was found to do

Its machine-class score on 588 human-written paragraphs (Write & Improve and LOCNESS, non-native and native) and 492 machine-written ones (the local synthetic-machine essays), 29 December 2026:

| Cut on the score | Human paragraphs past it | Machine paragraphs past it |
|---|---|---|
| ≥ 0.95 (would accuse) | 6 | 0 |
| ≥ 0.90 | 137 | 304 |
| ≤ 0.10 (would clear) | 1 | 0 |
| ≤ 0.30 | 55 | 0 |
| ≤ 0.50 | 106 | 2 |

On the machine side, every cut catches human writers before it finds machine text: the highest human scores sit above the highest machine scores. So it gets **no machine band**, and a human band at ≤ 0.30 (moderate) and ≤ 0.10 (strong). With those cuts it makes no false accusation on the 350-text false-accusation corpus, by construction, and both of the human-side calls it made on the two ground-truth fixtures were right. The cuts were set on the same paragraphs they are shown on (in-sample), so they are a property of the instrument, not a verdict; a different `model=` needs its own. One independent study found an open classifier of this kind worse than chance on current models' text [2], which is why this one was measured before it was allowed to say anything.

## The cost matrices

Both directions of error cost something, and they do not cost the same: calling a person's writing a machine's is the expensive one. The weights are therefore not flat, and are data.

| Evidence | machine, strong | machine, moderate | human, strong | human, moderate | neutral, strong | weak |
|---|---|---|---|---|---|---|
| an outside label (`outside.WEIGHTS`) | 0.45 | 0.20 | 0.45 | 0.30 | 0.20 | nothing |
| the open classifier | none | none | 0.45 | 0.30 | — | nothing |

Ceiling: 0.45, the model-based detectors' highest weight, so an opinion nobody can inspect never outweighs evidence that can be. **Status: proposed.** The outside weights are judgments, not fitted, because no service has been measured on this package's corpora (doing so means sending them out, at about $0.50 per 1,000 words for Pangram). The classifier's cuts are measured, in-sample. The recommendation, for whoever owns these weights, is to keep the asymmetry: a false accusation costs more than a miss, the document verdict already never takes an outside label, and nothing downstream catches a false accusation once it is in a report.

## Kept open

Each of these fits the interface above; what it would need is stated.

| Provider | Why not now | What it would need |
|---|---|---|
| Originality.ai | 3.8% false accusations in Epoch AI's test [1]; may train on scanned text unless you opt out ([research note](research/outside-detectors.md), ref 17); $179 a month for the API | a service file; its passage scores need its own published cuts |
| Winston AI | first on RAID [5], but self-submitted, no independent test found, and its API gives only numbers (a 0–100 *human* score, per sentence without offsets) | its published cuts for the score; `as_bearer` auth (already shipped); a 300-character minimum |
| Copyleaks | found 14% of VUB's fully generated text [4] and scored lowest in Vals AI's test [9]; prices and retention could not be read | **no seam yet**: it logs in with an email and a key to get a token that lasts about 48 hours, and wants a new scan id in each address. That needs an optional `Service.prepare(key, call)` step inside the same deadline, and credentials from more than one variable: additions with defaults, so existing services and callers are untouched, but a design of their own. Its answer (labelled sections with offsets) fits as is. The only EU-hosted option found |
| Sapling | about 18% false accusations [9] | an `in_body("key")` auth helper; `Request` already keeps its body out of its `repr` |
| Turnitin, Grammarly, QuillBot | no public API for individuals | — |
| Hugging Face hosted models | sends the text out to run an open model that runs here anyway | **no seam**: the answer is a bare score with no vendor cut, which an adapter may not band; run the model locally with `classifier(model=…)` and its own measured cuts instead |
| Other open classifiers (Desklib, SuperAnnotate, ModernBERT-based, GPTTrace) | custom model classes or unclear licences; e5-small is as good on RAID and loads with the standard classes | `classifier(model=…, ai_label=…)` for a standard one; a loader seam for a custom class; each needs its own cuts measured |
| Model attribution | no implemented provider returns it in words | read from `Answer.raw` into a new `Answer` field when one does |
| Webhook-only jobs | none of the chosen providers needs them | **no seam**: a callback needs a listener, which `read(first, call, wait)` cannot be; its own design |

## Consequences

- `ductus compare draft.md pangram,gptzero,classifier,binoculars` shows each reader's call beside ductus's own, and asks each outside service only if it is switched on.
- `ductus providers` lists every reader, where it runs, its price and terms, whether it is switched on, and whether a key is set (never the key).
- `Service(key_header=…)` became `Service(auth=in_header(…))`, and `auth` now comes after `keeps`, so a `Service` built with positional arguments past `key_env` must name them. One test changed with it; no caller outside this repository builds one.
- The classifier is pinned to the revision that was measured (`CLASSIFIER_REVISION`), and its cuts are keyed by model and revision (`MEASURED_CUTS`): another model gets none until it is measured.
- One ceiling for opaque evidence, `ductus.base.OPAQUE_WEIGHT_CEILING`, held by a test over every such table.

## Prior art

The fleet was searched before writing. The consent file stays ductus's own reader rather than `config2py`, because `config2py` resolves values from environment variables, which the consent rule forbids. The classifier loads through `transformers`' own cache, as `curvature.py` already does, rather than `hfdol`. Splitting the consent mechanism (file, surfaces, `missing_for`, `switch`, the transport) out of `outside.py` into a module of its own is a later step, tracked in an issue.
- The invariants in `CLAUDE.md` are unchanged in substance. One is sharpened: an adapter reads words, or numbers only at the vendor's own published cut.

## REFERENCES

[1] [Lee J. AI detectors vs human writing and style-imitating AI. Epoch AI, July 2026](https://epoch.ai/data-insights/ai-detectors-false-negatives); data: [jaeholee-brown/ai-text-detectors](https://github.com/jaeholee-brown/ai-text-detectors).

[2] [Jabarian B, Imas A. Artificial Writing and Automated Detection. NBER w34223, 2025](https://www.nber.org/papers/w34223); data: [brianjabarian/DetectionAI](https://github.com/brianjabarian/DetectionAI).

[3] [Karr J, et al. Why AI Detection Fails for Academic Integrity. arXiv:2608.11256, 2026](https://arxiv.org/abs/2608.11256). Pangram provided API access to the authors.

[4] [Van Vlasselaer et al. Who wrote this? International Journal for Educational Integrity, 2026](https://link.springer.com/article/10.1007/s40979-026-00226-w). Figures as tabulated from the paper; the publisher's page could not be re-read on 29 December 2026.

[5] [RAID leaderboard submissions](https://github.com/liamdugan/raid/tree/main/leaderboard/submissions). Results are submitted by the detectors' makers; the machine text is from older generators.

[6] [Dugan L, et al. RAID: A Shared Benchmark for Robust Evaluation of Machine-Generated Text Detectors. ACL 2024](https://aclanthology.org/2024.acl-long.674).

[7] [GPTZero. Re-run of the Chicago Booth benchmark, 2026](https://gptzero.me/news/chicago-booth-2026/). Vendor.

[8] [Emi B, Spero M. Technical Report on the Pangram AI-Generated Text Classifier. arXiv:2402.14873](https://arxiv.org/abs/2402.14873). Vendor.

[9] [Vals AI. AI detection benchmark, September 2026](https://www.vals.ai/research/ai-detection-benchmark).

API references read on 29 December 2026: [Pangram](https://docs.pangram.com/api-reference/ai-detection), [GPTZero](https://docs.gptzero.me/api-reference/), [Winston AI](https://docs.gowinston.ai), and the model cards of [e5-small-lora](https://huggingface.co/MayZhou/e5-small-lora-ai-generated-detector) and [Desklib](https://huggingface.co/desklib/ai-text-detector-v1.01).
