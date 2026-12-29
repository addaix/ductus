# ductus.outside

Outside AI-text detection services: off by default, and never on by accident.

Every other detector in this package runs on the machine that calls it. The ones here
send the text to somebody else’s, so the module is mostly about *permission*, and the
adapter itself is a small part of it.

**Two separate conditions must both hold before any text leaves:**

1. the service is **named in the call** (`detectors=["default", "pangram"]`), and
2. the user has **switched it on in their own configuration file**
   ([`CONFIG_SHOWN`](#ductus.outside.CONFIG_SHOWN)):
   ```default
   outside:
     pangram:
       enabled: true
   ```

Having an API key is not consent. No environment variable switches a service on or
points at another configuration file, no default list or wildcard contains one
([`SERVICES`](#ductus.outside.SERVICES) is deliberately not part of [`ductus.detect.DETECTORS`](ductus.detect.html.md#ductus.detect.DETECTORS)), and a
caller over MCP or HTTP is refused unless that same file also says
`allow_from: [mcp]` or `allow_from: [http]`. [`missing_for()`](#ductus.outside.missing_for) is the whole
rule, in one place; the README has it as a table, and `tests/test_outside.py` checks
every cell.

[`preview()`](#ductus.outside.preview) shows exactly what would be sent, where, and the estimated cost. It
builds the request with the same function the real call uses, and sends nothing.

**What comes back is translated, not passed on.** A service answers in probabilities.
This package never reports one (`misc/docs/why-no-percentage.md`), so an adapter
reads only the service’s own words for a passage – its label, and which of its coarse
bands the label is in – and [`WEIGHTS`](#ductus.outside.WEIGHTS) turns those into an ordinary
[`Signal`](ductus.base.html.md#ductus.base.Signal). The scores are never read, so they cannot leak.

**Adding a service** is one file in [`ductus.services`](ductus.services.html.md#module-ductus.services): a [`Service`](#ductus.outside.Service) record
with a function from the text to a [`Request`](#ductus.outside.Request), a function from the answer to an
[`Answer`](#ductus.outside.Answer), and the facts a user needs before agreeing (host, price, what is kept).
Permission, limits, anchoring, failure and disclosure are already here and are the same
for all of them. The design, the providers chosen and the ones left open is
`misc/docs/provider-facade-decision.md`.

**Escape hatches**, both narrow. A user may set the request fields a service declares in
its `options` (`options: {model: pangram-4}` in the same configuration), and nothing
else. And [`consult()`](#ductus.outside.consult) returns a service’s [`Answer`](#ductus.outside.Answer) with the answer as it came
(`raw`, probabilities included) to a Python caller who asks for it; no report, renderer
or surface reads it.

```pycon
>>> sorted(SERVICES)
['gptzero', 'pangram']
>>> from ductus.detect import DEFAULT_DETECTORS, DETECTORS
>>> set(SERVICES) & (set(DETECTORS) | set(DEFAULT_DETECTORS))
set()
```

### Module Attributes

| [`REMOTE_SURFACES`](#ductus.outside.REMOTE_SURFACES)   | Surfaces whose caller is not necessarily the person whose configuration this is.                                                                                                |
|--------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`CONFIG_SHOWN`](#ductus.outside.CONFIG_SHOWN)      | The configuration file as shown to people.                                                                                                                                      |
| [`SERVICES`](#ductus.outside.SERVICES)          | Every outside service ductus can ask, one file each in [`ductus.services`](ductus.services.html.md#module-ductus.services).                                 |
| [`WEIGHTS`](#ductus.outside.WEIGHTS)           | calling a person's writing a machine's is the expensive mistake, so a *moderate* machine label weighs less than a moderate human one, and a `weak` one says nothing either way. |

### Functions

| [`as_bearer`](#ductus.outside.as_bearer)(request, key)                         | Send the key as `Authorization: Bearer <key>`.                                                                        |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------|
| [`called_over`](#ductus.outside.called_over)(surface)                            | Decorate a verb so that calls to it are known to come through `surface`.                                              |
| [`calling_from`](#ductus.outside.calling_from)(surface)                           | Declare the surface for everything called inside the block.                                                           |
| [`consult`](#ductus.outside.consult)(service, text, \*[, transport])         | Ask `service` about `text` and return its [`Answer`](#ductus.outside.Answer) and the disclosure. |
| [`in_header`](#ductus.outside.in_header)(name)                                 | Send the key in the header `name`, as it is.                                                                          |
| [`missing_for`](#ductus.outside.missing_for)(service, \*, surface)               | What still stands between a call from `surface` and sending text.                                                     |
| [`outside_detector`](#ductus.outside.outside_detector)(service, \*[, transport, ...]) | A detector, `(text, span) -> Iterator[Signal]`, that asks `service`.                                                  |
| [`preview`](#ductus.outside.preview)(service, text, \*[, surface])           | Exactly what would be sent, to where, and the estimated cost.                                                         |
| [`standing`](#ductus.outside.standing)(service)                               | Whether the user has switched `service` on, and whether a key is there.                                               |
| [`switch`](#ductus.outside.switch)(service, \*, on, surface[, interactive]) | Set `enabled` for `service` in the user's own file.                                                                   |

### Classes

| [`Answer`](#ductus.outside.Answer)(passages[, version, unread, ...])          | A service's reading of a whole text.                                            |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`Passage`](#ductus.outside.Passage)(quote, start, end, said, direction, band) | What a service said about one stretch, in its words and then in ductus's.       |
| [`Request`](#ductus.outside.Request)(method, url[, body, headers, note_left])  | One HTTP request.                                                               |
| [`Service`](#ductus.outside.Service)(name, title, request, read, key_env, ...) | An outside service: how to ask it, and what a user should know before agreeing. |

### Exceptions

| [`OutsideRefused`](#ductus.outside.OutsideRefused)               | An outside service was named, and something it needs from the user is missing.   |
|-------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`SentThenFailed`](#ductus.outside.SentThenFailed)(facts, error) | Something failed after the text had left.                                        |
| [`ServiceFailed`](#ductus.outside.ServiceFailed)                | A service did not give a usable answer.                                          |

### *class* ductus.outside.Answer(passages, version='', unread=0, document='', raw=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A service’s reading of a whole text.

`passages` are its statements about stretches of the text. `document` is what it
called the whole text, in its own words (`"Mixed"`, `"human, high confidence"`):
disclosed beside the reading and never part of any verdict. `unread` counts the
labels that were not understood. `raw` is the answer as it came, probabilities and
all; it is the escape hatch for a caller who wants what ductus does not read, and
nothing in ductus reads it.

### ductus.outside.CONFIG_SHOWN *= '~/.config/ductus/config.yaml'*

The configuration file as shown to people. Error messages reach remote callers, so
they carry this and never the expanded path, which has a user name in it.

### *exception* ductus.outside.OutsideRefused

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

An outside service was named, and something it needs from the user is missing.

### *class* ductus.outside.Passage(quote, start, end, said, direction, band)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a service said about one stretch, in its words and then in ductus’s.

`said` is the service’s label. `direction` is one of
[`ductus.base.DIRECTIONS`](ductus.base.html.md#ductus.base.DIRECTIONS). `band` is `strong`, `moderate` or `weak`:
how firmly the service itself put it, never a number. `quote`, `start` and
`end` may be handed over as the service gave them, wrong or missing (`-1` for
a service that gives no offsets): they are checked against the text before anything
rests on them, and the words are searched for when the offsets do not hold.

### ductus.outside.REMOTE_SURFACES *= ('mcp', 'http')*

Surfaces whose caller is not necessarily the person whose configuration this is.
Each needs its own entry in `allow_from`.

### *class* ductus.outside.Request(method, url, body=None, headers=dict(), note_left=<function Request.<lambda>>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One HTTP request. `body` and `headers` stay out of `repr`: the text is in
one and the key in the other, and a `repr` ends up in tracebacks and logs.

`note_left` is for the transport to say whether the body has gone out: `no`,
`maybe` (just before writing it) or `yes` (once written). One that never calls it
is taken to have sent the text if it returns, and maybe if it does not.

### ductus.outside.SERVICES *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Service](ductus.services.base.html.md#ductus.services.base.Service)]* *= {'gptzero': Service(name='gptzero', title='GPTZero', request=<function request>, read=<function read>, key_env='GPTZERO_API_KEY', cost_usd=<function cost>, price="sold by monthly plan; about $0.15 per 1,000 words (a third party's figure, 3 Dec 2026)", keeps="GPTZero's developer page says API documents are not stored and never used for training, while the policy of its new owner, Superhuman, says content trains models unless that is switched off in the account; check the account setting (their pages, 23 Dec 2026)", auth=<function in_header.<locals>.authorize>, options=(('modelVersion', 'which GPTZero model reads the text (default: its latest)'),), min_words=1, max_chars=20000, timeout=60.0, returns='one call on the whole text with a confidence category, and which sentences it highlights as AI, without offsets'), 'pangram': Service(name='pangram', title='Pangram', request=<function request>, read=<function read>, key_env='PANGRAM_API_KEY', cost_usd=<function cost>, price="$0.05 per started 100 words (vendor's price page, 23 Dec 2026)", keeps='Pangram stores submitted text in the United States until you ask for its deletion or 365 days after your license expires, whichever comes first, and says it does not train on it (its own pages, 23 Dec 2026)', auth=<function in_header.<locals>.authorize>, options=(('model', 'which Pangram model reads the text (default pangram-4)'),), min_words=50, max_chars=20000, timeout=60.0, returns='a label and a coarse confidence band for each window, with offsets, and one word for the whole text')}*

Every outside service ductus can ask, one file each in [`ductus.services`](ductus.services.html.md#module-ductus.services).
Separate from `DETECTORS` so that code which runs “all the detectors” can never
include one.

### *exception* ductus.outside.SentThenFailed(facts, error)

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Something failed after the text had left. The message says so, and to whom.

Whoever sees the error has no report to read it in, and has still been billed.
`outside` holds the same facts `report.meta["outside"]` would have.

### *class* ductus.outside.Service(name, title, request, read, key_env, cost_usd, price, keeps, auth=<function in_header.<locals>.authorize>, options=(), min_words=1, max_chars=20000, timeout=60.0, returns='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An outside service: how to ask it, and what a user should know before agreeing.

`request(text)` builds the one request that carries the text. `read(first, call,
wait)` turns its parsed JSON answer into an [`Answer`](#ductus.outside.Answer); `call(request)` makes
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

### *exception* ductus.outside.ServiceFailed

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

A service did not give a usable answer. The message is safe to show anyone.

Adapters raise it with their own words, never with the service’s response or a
transport’s error text, either of which could carry the text or the key.

### ductus.outside.WEIGHTS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)], [float](https://docs.python.org/3/builtins/functions.html#float)]* *= {('human', 'moderate'): 0.3, ('human', 'strong'): 0.45, ('machine', 'moderate'): 0.2, ('machine', 'strong'): 0.45, ('neutral', 'moderate'): 0.1, ('neutral', 'strong'): 0.2}*

calling a
person’s writing a machine’s is the expensive mistake, so a *moderate* machine label
weighs less than a moderate human one, and a `weak` one says nothing either way.
No entry exceeds the model-based detectors’ ceiling ([`ductus.curvature.BANDS`](ductus.curvature.html.md#ductus.curvature.BANDS)):
an opinion nobody can inspect does not outvote evidence that can be. These are
judgments, not measurements; nothing here has been fitted.

* **Type:**
  `(direction, band) -> weight`. The error costs are explicit and not flat

### ductus.outside.as_bearer(request, key)

Send the key as `Authorization: Bearer <key>`.

* **Return type:**
  [`Request`](ductus.services.base.html.md#ductus.services.base.Request)

### ductus.outside.called_over(surface)

Decorate a verb so that calls to it are known to come through `surface`.

```pycon
>>> called_over("mcp")(current_surface)()
'mcp'
>>> current_surface()
'python'
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### ductus.outside.calling_from(surface)

Declare the surface for everything called inside the block.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

### ductus.outside.consult(service, text, `*`, transport=None)

Ask `service` about `text` and return its [`Answer`](#ductus.outside.Answer) and the disclosure.

The escape hatch, for Python callers only: `answer.raw` is the service’s answer as
it came, probabilities included, for whoever needs what ductus does not read. It goes
to the caller and nowhere else: no report, renderer or surface reads it, so it never
becomes one of ductus’s findings. `answer` is `None` when nothing usable came
back, and the disclosure says why, and whether the text left.

The permission is the same as for [`ductus.gauge()`](ductus.html.md#ductus.gauge): the service must be switched
on in the user’s own file, and this call names it.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Answer`](ductus.services.base.html.md#ductus.services.base.Answer) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### ductus.outside.in_header(name)

Send the key in the header `name`, as it is. The default way.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`Request`](ductus.services.base.html.md#ductus.services.base.Request), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Request`](ductus.services.base.html.md#ductus.services.base.Request)]

### ductus.outside.missing_for(service, `*`, surface)

What still stands between a call from `surface` and sending text. Empty: nothing.

This is the whole permission rule. Naming the service is the caller’s half and is
already done by the time anything calls this; the rest is the user’s.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### ductus.outside.outside_detector(service, \*, transport=None, clock=<built-in function monotonic>, sleep=<built-in function sleep>)

A detector, `(text, span) -> Iterator[Signal]`, that asks `service`.

Raises [`OutsideRefused`](#ductus.outside.OutsideRefused), saying what to do, unless [`missing_for()`](#ductus.outside.missing_for) finds
nothing missing. There is no argument that grants permission: only the user’s file
does, and it is read again just before each text is sent, so switching the service
off also stops a detector that already exists.

Each text is sent once, however many spans are asked about and in whatever order. A
service that fails yields no signals and never raises, so the rest of the reading
stands. `detector.disclosure(text)` says what was sent and what came of it, and
[`ductus.gauge()`](ductus.html.md#ductus.gauge) puts that in `report.meta["outside"]`; its `text_left` is
`yes`, `no`, or `maybe` when the connection broke while the text was going out.

`transport(request, timeout)` returns the parsed JSON (default
`http_transport()`).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Span`](ductus.base.html.md#ductus.base.Span)], [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`Signal`](ductus.base.html.md#ductus.base.Signal)]]

### ductus.outside.preview(service, text, `*`, surface=None)

Exactly what would be sent, to where, and the estimated cost. Sends nothing.

`missing` lists what still stops it: permission, a key, or the size of the text.
The request is built by the function the real call uses.

```pycon
>>> p = preview("pangram", "word " * 120)
>>> p["sent"], p["url"], p["estimated_cost_usd"]
(False, 'https://text.external-api.pangram.com/task', 0.1)
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### ductus.outside.standing(service)

Whether the user has switched `service` on, and whether a key is there.

Says *that* a key is set, never which. A configuration that cannot be read is
reported, not raised, so that a listing of every provider still works.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### ductus.outside.switch(service, \*, on, surface, interactive=<function <lambda>>)

Set `enabled` for `service` in the user’s own file. The consent, written down.

This is what editing [`CONFIG_SHOWN`](#ductus.outside.CONFIG_SHOWN) by hand does, and nothing more: it changes
`enabled` and leaves every other setting as it was. It works only from the user’s
own Python (`surface="python"`) or their own command line (`"cli"`), and there
only in a terminal, so a program running the command without one (an agent’s shell)
is refused; over MCP or HTTP it is refused, since a caller there is not necessarily
the person the file speaks for. A file with comments is refused rather than
rewritten, because rewriting would lose them; the message says what to add by hand.
A configuration that is a link is written through to the file it points at. The
file is written whole or not at all, readable only by the user.

The answer repeats where the text would go, the price and what is kept, and says
what, if anything, still stops a text from being sent (a key, typically).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]
