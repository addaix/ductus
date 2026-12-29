# ductus.classifier

An open, fine-tuned classifier, run on this machine: the free provider. `[local]` extra.

[`classifier()`](#ductus.classifier.classifier) is a detector like every other, `(text, span) -> Iterator[Signal]`.
It asks a small open model trained to tell human from machine text what it makes of the
span, and turns its answer into a signal only when that answer is far from the middle.
Nothing leaves the machine; the model is downloaded once.

**The default model** is `MayZhou/e5-small-lora-ai-generated-detector` (MIT licence,
33M parameters, loads with the standard `transformers` classes). On the RAID
leaderboard it finds 94% of machine text at a 5% false-positive rate with no attack,
next to 95% for `desklib/ai-text-detector-v1.01` at twelve times the size. Pass
`model=` for any `AutoModelForSequenceClassification` and `ai_label=` for the
index of its machine class. RAID’s machine text comes from older generators; one
independent study found an open classifier of this kind *worse than chance* on text
from current models, so this one is opt-in and its own numbers are in
`misc/docs/provider-facade-decision.md`.

**It speaks for the writer only.** The model’s output is a number, so ductus chooses
the cut, by the cost of each error (`error-costs`). Measured on 588 human-written
paragraphs and 492 machine-written ones, there is no cut on the machine side that does
not catch human writing first: the highest human scores sit above the highest machine
scores. On the human side the lowest scores are clean: at or below 0.30, 55 human
paragraphs and no machine one. So [`MACHINE_BANDS`](#ductus.classifier.MACHINE_BANDS) is empty and the detector can
only argue *human*, which is still evidence (`CLAUDE.md`: a detector that can only
accuse is not a measuring instrument, and one that can only clear is a useful witness).
The cuts are data, set from that measurement, which is in-sample
(`misc/docs/provider-facade-decision.md` has the table); a different `model=` needs
its own, and `machine_bands=` is there for one that earns them. No weight exceeds the
other model-based detectors’ ceiling ([`ductus.curvature.BANDS`](ductus.curvature.html.md#ductus.curvature.BANDS)), and the model’s
number never reaches a report.

```pycon
>>> band_for(0.999), band_for(0.5), band_for(0.25), band_for(0.08)
(None, None, ('human', 'moderate', 0.3), ('human', 'strong', 0.45))
```

### Module Attributes

| [`CLASSIFIER_REVISION`](#ductus.classifier.CLASSIFIER_REVISION)   | MIT).                                                                                                                                     |
|------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| [`AI_LABEL`](#ductus.classifier.AI_LABEL)              | LABEL_1).                                                                                                                                 |
| [`MAX_TOKENS`](#ductus.classifier.MAX_TOKENS)            | The model reads at most this many tokens at once; a longer span is read in windows and the windows' answers averaged, weighted by length. |
| [`MIN_WORDS`](#ductus.classifier.MIN_WORDS)             | Fewer words than this and the model's answer is not worth a signal.                                                                       |
| [`MACHINE_BANDS`](#ductus.classifier.MACHINE_BANDS)         | `(lowest score, band, weight)` for the machine side, strongest first.                                                                     |
| [`HUMAN_BANDS`](#ductus.classifier.HUMAN_BANDS)           | `(highest score, band, weight)` for the human side, strongest first.                                                                      |
| [`MEASURED_CUTS`](#ductus.classifier.MEASURED_CUTS)         | Cuts that were measured, by `(model, revision)`.                                                                                          |

### Functions

| [`band_for`](#ductus.classifier.band_for)(score, \*[, machine_bands, human_bands])   | `(direction, band, weight)` for a machine-class score, or `None` in the middle.                                       |
|------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------|
| [`classifier`](#ductus.classifier.classifier)(text, span, \*[, model, revision, ...])  | An open classifier's reading of the span, banded; nothing in the middle.                                              |
| [`machine_score`](#ductus.classifier.machine_score)(quote, \*[, model, revision, ...])    | The model's share for its machine class, over windows of [`MAX_TOKENS`](#ductus.classifier.MAX_TOKENS). |

### ductus.classifier.AI_LABEL *= 1*

LABEL_1).

* **Type:**
  The index of the machine class in the default model’s output (its card

### ductus.classifier.CLASSIFIER_REVISION *= '483fc4969592dc20e00e5130e7187b5dd25dbcc7'*

MIT). Pinned,
because cuts measured on one set of weights say nothing about the next push.

* **Type:**
  The exact weights that were measured (the model card read 29 Dec 2026

### ductus.classifier.HUMAN_BANDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[float](https://docs.python.org/3/builtins/functions.html#float), [str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)], ...]* *= ((0.1, 'strong', 0.45), (0.3, 'moderate', 0.3))*

`(highest score, band, weight)` for the human side, strongest first. At or below
0.30: 55 of 588 human paragraphs, 0 of 492 machine ones; at or below 0.10: 1 and 0.
Status: proposed, set by that measurement (in-sample).

### ductus.classifier.MACHINE_BANDS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[float](https://docs.python.org/3/builtins/functions.html#float), [str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)], ...]* *= ()*

`(lowest score, band, weight)` for the machine side, strongest first. A score is
the model’s share for its machine class. **Empty**: for the default model, every cut
measured would accuse human writers before it found machine text (29 Dec 2026, 588
human and 492 machine paragraphs). Status: proposed, set by that measurement.

### ductus.classifier.MAX_TOKENS *= 512*

The model reads at most this many tokens at once; a longer span is read in windows
and the windows’ answers averaged, weighted by length.

### ductus.classifier.MEASURED_CUTS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)], [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple), [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)]]* *= {('MayZhou/e5-small-lora-ai-generated-detector', '483fc4969592dc20e00e5130e7187b5dd25dbcc7'): ((), ((0.1, 'strong', 0.45), (0.3, 'moderate', 0.3)))}*

Cuts that were measured, by `(model, revision)`. A model that is not here gets no
cuts from ductus: pass `machine_bands=` and `human_bands=` measured for it.

### ductus.classifier.MIN_WORDS *= 25*

Fewer words than this and the model’s answer is not worth a signal.

### ductus.classifier.band_for(score, `*`, machine_bands=(), human_bands=((0.1, 'strong', 0.45), (0.3, 'moderate', 0.3)))

`(direction, band, weight)` for a machine-class score, or `None` in the middle.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`float`](https://docs.python.org/3/builtins/functions.html#float)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### ductus.classifier.classifier(text, span, `*`, model='MayZhou/e5-small-lora-ai-generated-detector', revision='483fc4969592dc20e00e5130e7187b5dd25dbcc7', ai_label=1, device=None, min_words=25, machine_bands=None, human_bands=None)

An open classifier’s reading of the span, banded; nothing in the middle.

The cuts are the ones measured for `(model, revision)` ([`MEASURED_CUTS`](#ductus.classifier.MEASURED_CUTS)). A
model with none measured must be given `machine_bands=` and `human_bands=`;
ductus does not lend one model’s cuts to another.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Signal`](ductus.base.html.md#ductus.base.Signal)]

### ductus.classifier.machine_score(quote, `*`, model='MayZhou/e5-small-lora-ai-generated-detector', revision='483fc4969592dc20e00e5130e7187b5dd25dbcc7', ai_label=1, device='cpu')

The model’s share for its machine class, over windows of [`MAX_TOKENS`](#ductus.classifier.MAX_TOKENS).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
