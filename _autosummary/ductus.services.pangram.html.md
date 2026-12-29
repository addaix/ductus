# ductus.services.pangram

Pangram: a label and a coarse confidence band for each window, with offsets.

The first outside service ductus supports, chosen because it makes the fewest false
accusations, or ties for the fewest, in every independent test found
(`misc/docs/research/outside-detectors.md`). The API is asynchronous: one request
starts a task, then the task is polled until it has an answer.

Read from Pangram’s API reference (`docs.pangram.com/api-reference/ai-detection`,
29 Dec 2026): `POST /task` with `text` and `model`, then `GET /task/{id}` until
`stage` is `STAGE_SUCCESS`; each window has `label`, `confidence`,
`start_index`/`end_index` (into the text Pangram returns, which it may have
normalised) and numbers ductus does not read.

```pycon
>>> SERVICE.host
'text.external-api.pangram.com'
>>> cost("word " * 250), cost("word")
(0.15, 0.05)
```

### Module Attributes

| [`LABELS`](#ductus.services.pangram.LABELS)           | an independent check on essays that predate ChatGPT found many more false accusations once its "mixed" verdicts were counted as accusations (`misc/docs/research/outside-detectors.md`).   |
|-------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`WHOLE_TEXT_WORDS`](#ductus.services.pangram.WHOLE_TEXT_WORDS) | What it may call the whole text (`prediction_short`).                                                                                                                                      |

### Functions

| [`cost`](#ductus.services.pangram.cost)(text)   | $0.05 for each started block of 100 words, and at least one block.   |
|---------------------------------------------------------------|----------------------------------------------------------------------|
| `read`(first, call, wait)                                     |                                                                      |
| `request`(text)                                               |                                                                      |

### ductus.services.pangram.LABELS *= {'AI-Assisted': 'neutral', 'AI-Generated': 'machine', 'Human Written': 'human'}*

an independent check
on essays that predate ChatGPT found many more false accusations once its “mixed”
verdicts were counted as accusations (`misc/docs/research/outside-detectors.md`).

* **Type:**
  Pangram’s three labels. `AI-Assisted` is neutral on purpose

### ductus.services.pangram.WHOLE_TEXT_WORDS *= ('AI', 'Human', 'Mixed', 'AI-Assisted')*

What it may call the whole text (`prediction_short`). Any other word is dropped.

### ductus.services.pangram.cost(text)

$0.05 for each started block of 100 words, and at least one block.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
