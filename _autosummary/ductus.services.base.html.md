# ductus.services.base

What an outside detection service is: the contract every provider file fills in.

A provider is one [`Service`](#ductus.services.base.Service) record: how to build the one request that carries
the text, how to read the answer into an [`Answer`](#ductus.services.base.Answer), how the key travels, and the
facts a person needs before agreeing (host, price, what is kept). Everything else
(permission, limits, the time limit, anchoring, failure and disclosure) lives in
[`ductus.outside`](ductus.outside.html.md#module-ductus.outside) and is the same for all of them.

This module imports nothing from the rest of `ductus` on purpose: provider files
import from here, and [`ductus.outside`](ductus.outside.html.md#module-ductus.outside) imports the providers, so there is no cycle.

**What an adapter may read.** A service’s own words about a stretch of text: its label,
and which of its coarse bands the label is in. If a service answers only in numbers, an
adapter may turn a number into a band **only at a cut the vendor itself publishes**;
ductus never picks a threshold on a vendor’s score. Whatever it reads stops at the
[`Answer`](#ductus.services.base.Answer): no number crosses into a report (`misc/docs/why-no-percentage.md`).
The one exception is `Answer.raw`, the service’s answer as it came, which no
report, renderer or surface ever reads (see [`ductus.outside.consult()`](ductus.outside.html.md#ductus.outside.consult)).

```pycon
>>> r = in_header("x-api-key")(Request("POST", "https://x.invalid"), "k")
>>> dict(r.headers)
{'x-api-key': 'k'}
>>> dict(as_bearer(Request("POST", "https://x.invalid"), "k").headers)
{'authorization': 'Bearer k'}
```

### Functions

| [`as_bearer`](#ductus.services.base.as_bearer)(request, key)   | Send the key as `Authorization: Bearer <key>`.                        |
|----------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`in_header`](#ductus.services.base.in_header)(name)           | Send the key in the header `name`, as it is.                          |
| [`words`](#ductus.services.base.words)(text)               | How many words, as every service here counts them: runs of non-space. |

### Classes

| [`Answer`](#ductus.services.base.Answer)(passages[, version, unread, ...])          | A service's reading of a whole text.                                            |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`Passage`](#ductus.services.base.Passage)(quote, start, end, said, direction, band) | What a service said about one stretch, in its words and then in ductus's.       |
| [`Request`](#ductus.services.base.Request)(method, url[, body, headers, note_left])  | One HTTP request.                                                               |
| [`Service`](#ductus.services.base.Service)(name, title, request, read, key_env, ...) | An outside service: how to ask it, and what a user should know before agreeing. |

### Exceptions

| [`ServiceFailed`](#ductus.services.base.ServiceFailed)   | A service did not give a usable answer.   |
|------------------------------------------------------------------|-------------------------------------------|

### *class* ductus.services.base.Answer(passages, version='', unread=0, document='', raw=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A service’s reading of a whole text.

`passages` are its statements about stretches of the text. `document` is what it
called the whole text, in its own words (`"Mixed"`, `"human, high confidence"`):
disclosed beside the reading and never part of any verdict. `unread` counts the
labels that were not understood. `raw` is the answer as it came, probabilities and
all; it is the escape hatch for a caller who wants what ductus does not read, and
nothing in ductus reads it.

### *class* ductus.services.base.Passage(quote, start, end, said, direction, band)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a service said about one stretch, in its words and then in ductus’s.

`said` is the service’s label. `direction` is one of
[`ductus.base.DIRECTIONS`](ductus.base.html.md#ductus.base.DIRECTIONS). `band` is `strong`, `moderate` or `weak`:
how firmly the service itself put it, never a number. `quote`, `start` and
`end` may be handed over as the service gave them, wrong or missing (`-1` for
a service that gives no offsets): they are checked against the text before anything
rests on them, and the words are searched for when the offsets do not hold.

### *class* ductus.services.base.Request(method, url, body=None, headers=dict(), note_left=<function Request.<lambda>>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One HTTP request. `body` and `headers` stay out of `repr`: the text is in
one and the key in the other, and a `repr` ends up in tracebacks and logs.

`note_left` is for the transport to say whether the body has gone out: `no`,
`maybe` (just before writing it) or `yes` (once written). One that never calls it
is taken to have sent the text if it returns, and maybe if it does not.

### *class* ductus.services.base.Service(name, title, request, read, key_env, cost_usd, price, keeps, auth=<function in_header.<locals>.authorize>, options=(), min_words=1, max_chars=20000, timeout=60.0, returns='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An outside service: how to ask it, and what a user should know before agreeing.

`request(text)` builds the one request that carries the text. `read(first, call,
wait)` turns its parsed JSON answer into an [`Answer`](#ductus.services.base.Answer); `call(request)` makes
a follow-up request and `wait(seconds)` pauses, both within the time limit, for a
service that has to be polled (an asynchronous job).

`auth(request, key)` puts the key where the service wants it (default: the
`x-api-key` header). `options` names the request fields a user may set in their
own configuration (`options: {model: ...}`), each with what it does; nothing else
in the request can be changed, so no option can redirect the text or publish it. A
service that declares an option naming the field that carries the text, or a field
that is not a plain string (a switch such as `public_dashboard_link`), is refused
when it is built.

`returns` says in a line what the service answers. Whatever it calls the whole
text is a word from a fixed vocabulary, chosen by its adapter; any other word is
dropped, so a format change on the vendor’s side cannot put a number in a report.

### *exception* ductus.services.base.ServiceFailed

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

A service did not give a usable answer. The message is safe to show anyone.

Adapters raise it with their own words, never with the service’s response or a
transport’s error text, either of which could carry the text or the key.

### ductus.services.base.as_bearer(request, key)

Send the key as `Authorization: Bearer <key>`.

* **Return type:**
  [`Request`](#ductus.services.base.Request)

### ductus.services.base.in_header(name)

Send the key in the header `name`, as it is. The default way.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Request`](#ductus.services.base.Request), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Request`](#ductus.services.base.Request)]

### ductus.services.base.words(text)

How many words, as every service here counts them: runs of non-space.

```pycon
>>> words("  two\nwords ")
2
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)
