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

**Adding a second service** is one [`Service`](#ductus.outside.Service) record: a function from the text to
a [`Request`](#ductus.outside.Request), a function from the answer to an [`Answer`](#ductus.outside.Answer), and the facts a
user needs before agreeing (host, price, what is kept). Permission, limits, anchoring,
failure and disclosure are already here and are the same for all of them.

```pycon
>>> sorted(SERVICES)
['pangram']
>>> from ductus.detect import DEFAULT_DETECTORS, DETECTORS
>>> set(SERVICES) & (set(DETECTORS) | set(DEFAULT_DETECTORS))
set()
```

### Module Attributes

| [`REMOTE_SURFACES`](#ductus.outside.REMOTE_SURFACES)   | Surfaces whose caller is not necessarily the person whose configuration this is.                                                                                                |
|--------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`CONFIG_SHOWN`](#ductus.outside.CONFIG_SHOWN)      | The configuration file as shown to people.                                                                                                                                      |
| [`SERVICES`](#ductus.outside.SERVICES)          | Every outside service ductus can ask.                                                                                                                                           |
| [`WEIGHTS`](#ductus.outside.WEIGHTS)           | calling a person's writing a machine's is the expensive mistake, so a *moderate* machine label weighs less than a moderate human one, and a `weak` one says nothing either way. |

### Functions

| [`called_over`](#ductus.outside.called_over)(surface)                            | Decorate a verb so that calls to it are known to come through `surface`.   |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`calling_from`](#ductus.outside.calling_from)(surface)                           | Declare the surface for everything called inside the block.                |
| [`missing_for`](#ductus.outside.missing_for)(service, \*, surface)               | What still stands between a call from `surface` and sending text.          |
| [`outside_detector`](#ductus.outside.outside_detector)(service, \*[, transport, ...]) | A detector, `(text, span) -> Iterator[Signal]`, that asks `service`.       |
| [`preview`](#ductus.outside.preview)(service, text, \*[, surface])           | Exactly what would be sent, to where, and the estimated cost.              |

### Classes

| [`Answer`](#ductus.outside.Answer)(passages[, version, unread])               | A service's reading of a whole text.                                            |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`Passage`](#ductus.outside.Passage)(quote, start, end, said, direction, band) | What a service said about one stretch, in its words and then in ductus's.       |
| [`Request`](#ductus.outside.Request)(method, url[, body, headers, note_left])  | One HTTP request.                                                               |
| [`Service`](#ductus.outside.Service)(name, title, request, read, key_env, ...) | An outside service: how to ask it, and what a user should know before agreeing. |

### Exceptions

| [`OutsideRefused`](#ductus.outside.OutsideRefused)               | An outside service was named, and something it needs from the user is missing.   |
|-------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`SentThenFailed`](#ductus.outside.SentThenFailed)(facts, error) | Something failed after the text had left.                                        |
| [`ServiceFailed`](#ductus.outside.ServiceFailed)                | A service did not give a usable answer.                                          |

### *class* ductus.outside.Answer(passages, version='', unread=0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A service’s reading of a whole text. `unread` counts labels not understood.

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
`end` may be handed over as the service gave them, wrong or missing: they are
checked against the text before anything rests on them.

### ductus.outside.REMOTE_SURFACES *= ('mcp', 'http')*

Surfaces whose caller is not necessarily the person whose configuration this is.
Each needs its own entry in `allow_from`.

### *class* ductus.outside.Request(method, url, body=None, headers=dict(), note_left=<function Request.<lambda>>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One HTTP request. `headers` stays out of `repr`: the key ends up there.

`note_left` is for the transport to say whether the body has gone out: `no`,
`maybe` (just before writing it) or `yes` (once written). One that never calls it
is taken to have sent the text if it returns, and maybe if it does not.

### ductus.outside.SERVICES *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Service](#ductus.outside.Service)]* *= {'pangram': Service(name='pangram', title='Pangram', request=<function \_pangram_request>, read=<function \_pangram_read>, key_env='PANGRAM_API_KEY', key_header='x-api-key', cost_usd=<function \_pangram_cost>, price="$0.05 per started 100 words (vendor's price page, 23 Dec 2026)", keeps='Pangram stores submitted text in the United States until you ask for its deletion or 365 days after your license expires, whichever comes first, and says it does not train on it (its own pages, 23 Dec 2026)', min_words=50, max_chars=20000, timeout=60.0)}*

Every outside service ductus can ask. Separate from `DETECTORS` so that code which
runs “all the detectors” can never include one.

### *exception* ductus.outside.SentThenFailed(facts, error)

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

Something failed after the text had left. The message says so, and to whom.

Whoever sees the error has no report to read it in, and has still been billed.
`outside` holds the same facts `report.meta["outside"]` would have.

### *class* ductus.outside.Service(name, title, request, read, key_env, key_header, cost_usd, price, keeps, min_words=1, max_chars=20000, timeout=60.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An outside service: how to ask it, and what a user should know before agreeing.

`request(text)` builds the one request that carries the text. `read(first, call,
wait)` turns its parsed JSON answer into an [`Answer`](#ductus.outside.Answer); `call(request)` makes
a follow-up request and `wait(seconds)` pauses, both within the time limit, for a
service that has to be polled.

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
