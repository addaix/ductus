# ductus.services.gptzero

GPTZero: a call on the whole text, with a confidence category, and highlighted sentences.

The runner-up in `misc/docs/research/outside-detectors.md`: as careful as Pangram in
two of the four independent tests, and the most widely used of the dedicated detectors.
The API answers at once (no job to poll).

Read from GPTZero’s API reference (`docs.gptzero.me`, 29 Dec 2026):
`POST https://api.gptzero.me/v2/predict/text` with `document`; the key in
`x-api-key`. Each of `documents[]` has `predicted_class` (`human`, `ai`,
`mixed`), `confidence_category` (`high`, `medium`, `low`, `reject`) and
`sentences[]`, each with `sentence` and `highlight_sentence_for_ai`. Sentences
carry no offsets, so they are found by their words. The probabilities beside them are
not read.

**How its words become passages.** GPTZero states a confidence for its call on the
whole text, and only a yes or no for each sentence. So a sentence weighs only as firmly
as the document call that agrees with it, and never more than `moderate`: the vendor
rates its confidence for the document, not for any one sentence, and ductus does not
invent a sentence-level band it never published.

- a highlighted sentence argues *machine*, in the band of the call (at most moderate),
  when the call is `ai` or `mixed`; under a `human` call it stands alone and is
  weak, which says nothing;
- under a `human` call, a sentence it did not highlight argues *human*, in the band
  of the call (at most moderate);
- under an `ai` or `mixed` call, a sentence it did not highlight gets no statement:
  not being highlighted is not being called human;
- `reject` (its own “too uncertain to call”) means no statement about anything, and
  no word for the whole text either. A class or category it has not documented is the
  same, and every sentence counts as unread.

```pycon
>>> SERVICE.host
'api.gptzero.me'
>>> read({"documents": [{"predicted_class": "ai", "confidence_category": "high",
...   "sentences": [{"sentence": "One.", "highlight_sentence_for_ai": True},
...                 {"sentence": "Two.", "highlight_sentence_for_ai": False}]}]},
...   None, None).passages[0].direction
'machine'
```

### Module Attributes

| [`BANDS`](#ductus.services.gptzero.BANDS)         | capped at moderate, because the category is about the whole text.   |
|----------------------------------------------------------------|---------------------------------------------------------------------|
| [`CALLS`](#ductus.services.gptzero.CALLS)         | The document classes it documents.                                  |
| [`MACHINE_CALLS`](#ductus.services.gptzero.MACHINE_CALLS) | Its document classes that involve a machine.                        |

### Functions

| [`cost`](#ductus.services.gptzero.cost)(text)   | About $0.15 per 1,000 words, the third-party figure in the research note.   |
|---------------------------------------------------------------|-----------------------------------------------------------------------------|
| `read`(first, call, wait)                                     |                                                                             |
| `request`(text)                                               |                                                                             |

### ductus.services.gptzero.BANDS *= {'high': 'moderate', 'low': 'weak', 'medium': 'moderate'}*

capped at
moderate, because the category is about the whole text. `reject` is absent on purpose.

* **Type:**
  GPTZero’s confidence categories, in ductus’s bands for a *sentence*

### ductus.services.gptzero.CALLS *= ('human', 'ai', 'mixed')*

The document classes it documents.

### ductus.services.gptzero.MACHINE_CALLS *= ('ai', 'mixed')*

Its document classes that involve a machine. A highlight under one of them is backed.

### ductus.services.gptzero.cost(text)

About $0.15 per 1,000 words, the third-party figure in the research note.

GPTZero sells the API by monthly plan, so this is what the words would cost at that
rate, not what a call is billed. At least one cent.

```pycon
>>> cost("word " * 1000), cost("word")
(0.15, 0.01)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
