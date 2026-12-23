# ductus.wire

One HTTPS request that stops when it is told to: the default transport of
[`ductus.outside`](ductus.outside.html.md#module-ductus.outside).

It has two promises to keep that an ordinary HTTP call does not make:

**Nothing is sent after the deadline.** A socket’s own timeout starts again with every
byte that arrives, and does not cover looking up the name at all, so the exchange runs in
a worker thread and the caller waits only so long. Giving up on a thread does not stop
it, though: a name that resolves late would still be connected to, and the text sent, long
after the caller was told that nothing had come of it. So everything the worker does goes
through a [`Line`](#ductus.wire.Line), which the caller cuts when the time is up (or when it is
interrupted). A cut line lets nothing more be written, and hangs up.

**It is known whether the text got out.** The line notes `maybe` just before the body is
written and `yes` once it has been; until then the answer is `no`.

Imported only when a request is made, so that `import ductus` loads no HTTP client.

```pycon
>>> line = Line(timeout=5, note_left=print)
>>> with line.writing():
...     pass
maybe
yes
>>> line.cut()
>>> with line.writing():
...     print("never reached")
Traceback (most recent call last):
    ...
TimeoutError
```

### Functions

| [`exchange`](#ductus.wire.exchange)(request, timeout)   | Make `request` within `timeout` seconds and return the parsed JSON.   |
|-------------------------------------------------------------------------------|-----------------------------------------------------------------------|

### Classes

| [`Line`](#ductus.wire.Line)(\*, timeout, note_left)   | The connection of one exchange, and the switch that ends it from another thread.   |
|---------------------------------------------------------------------------------|------------------------------------------------------------------------------------|

### *class* ductus.wire.Line(`*`, timeout, note_left)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The connection of one exchange, and the switch that ends it from another thread.

#### cut()

Let nothing more be written, and hang up.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### dial(address, \*\_)

`socket.create_connection`, looking at the time after the name lookup.

* **Return type:**
  [`socket`](https://docs.python.org/3/library/socket.html#socket.socket)

#### hold(sock)

Make `sock` the one that [`cut()`](#ductus.wire.Line.cut) hangs up.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### left()

Seconds until the deadline. Raises `TimeoutError` when there are none.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

#### writing()

Around writing the request. Not entered at all once the line is cut.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

### ductus.wire.exchange(request, timeout)

Make `request` within `timeout` seconds and return the parsed JSON.

Raises [`ServiceFailed`](ductus.outside.html.md#ductus.outside.ServiceFailed) in words of its own. Redirects are not
followed, because the key and the text would go along to whatever host they name.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)
