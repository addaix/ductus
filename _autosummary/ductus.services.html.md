# ductus.services

The outside detection services ductus can ask, one file each.

A provider file defines `SERVICE`, a [`ductus.services.base.Service`](ductus.services.base.html.md#ductus.services.base.Service), and
nothing else is needed: [`ductus.outside.SERVICES`](ductus.outside.html.md#ductus.outside.SERVICES) is built from [`PROVIDED`](#ductus.services.PROVIDED).
Adding a provider is a new file here and one line below. Permission, limits, anchoring,
failure and disclosure are in [`ductus.outside`](ductus.outside.html.md#module-ductus.outside), the same for all of them; the
design, and the providers left open with what each would need, is
`misc/docs/provider-facade-decision.md`.

Importing this package imports no HTTP client: a request is only built, never sent,
until [`ductus.outside`](ductus.outside.html.md#module-ductus.outside) hands it to a transport.

```pycon
>>> [s.name for s in PROVIDED]
['pangram', 'gptzero']
```

### Module Attributes

| [`PROVIDED`](#ductus.services.PROVIDED)   | the one ductus recommends first.   |
|-------------------------------------------------------------|------------------------------------|

### ductus.services.PROVIDED *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Service](ductus.services.base.html.md#ductus.services.base.Service), ...]* *= (Service(name='pangram', title='Pangram', request=<function request>, read=<function read>, key_env='PANGRAM_API_KEY', cost_usd=<function cost>, price="$0.05 per started 100 words (vendor's price page, 23 Dec 2026)", keeps='Pangram stores submitted text in the United States until you ask for its deletion or 365 days after your license expires, whichever comes first, and says it does not train on it (its own pages, 23 Dec 2026)', auth=<function in_header.<locals>.authorize>, options=(('model', 'which Pangram model reads the text (default pangram-4)'),), min_words=50, max_chars=20000, timeout=60.0, returns='a label and a coarse confidence band for each window, with offsets, and one word for the whole text'), Service(name='gptzero', title='GPTZero', request=<function request>, read=<function read>, key_env='GPTZERO_API_KEY', cost_usd=<function cost>, price="sold by monthly plan; about $0.15 per 1,000 words (a third party's figure, 3 Dec 2026)", keeps="GPTZero's developer page says API documents are not stored and never used for training, while the policy of its new owner, Superhuman, says content trains models unless that is switched off in the account; check the account setting (their pages, 23 Dec 2026)", auth=<function in_header.<locals>.authorize>, options=(('modelVersion', 'which GPTZero model reads the text (default: its latest)'),), min_words=1, max_chars=20000, timeout=60.0, returns='one call on the whole text with a confidence category, and which sentences it highlights as AI, without offsets'))*

the one ductus recommends first.

* **Type:**
  In the order they are offered

### Modules

| [`base`](ductus.services.base.html.md#module-ductus.services.base)       | What an outside detection service is: the contract every provider file fills in.          |
|-----------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`gptzero`](ductus.services.gptzero.html.md#module-ductus.services.gptzero) | GPTZero: a call on the whole text, with a confidence category, and highlighted sentences. |
| [`pangram`](ductus.services.pangram.html.md#module-ductus.services.pangram) | Pangram: a label and a coarse confidence band for each window, with offsets.              |
