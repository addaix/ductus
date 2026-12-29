"""One HTTPS request that stops when it is told to: the default transport of
:mod:`ductus.outside`.

It has two promises to keep that an ordinary HTTP call does not make:

**Nothing is sent after the deadline.** A socket's own timeout starts again with every
byte that arrives, and does not cover looking up the name at all, so the exchange runs in
a worker thread and the caller waits only so long. Giving up on a thread does not stop
it, though: a name that resolves late would still be connected to, and the text sent, long
after the caller was told that nothing had come of it. So everything the worker does goes
through a :class:`Line`, which the caller cuts when the time is up (or when it is
interrupted). A cut line lets nothing more be written, and hangs up.

**It is known whether the text got out.** The line notes ``maybe`` just before the body is
written and ``yes`` once it has been; until then the answer is ``no``.

Imported only when a request is made, so that ``import ductus`` loads no HTTP client.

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
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

from ductus.services.base import Request, ServiceFailed

__all__ = ["Line", "exchange"]

#: No answer worth reading is larger than this.
MAX_ANSWER_BYTES = 20_000_000
_CHUNK = 65_536

_STATUS = {
    401: "it refused the API key (HTTP 401)",
    402: "the account has no credit left (HTTP 402)",
    403: "it refused the API key or the model (HTTP 403)",
    429: "too many requests, or the plan's limit is reached (HTTP 429)",
}


class Line:
    """The connection of one exchange, and the switch that ends it from another thread."""

    def __init__(self, *, timeout: float, note_left: Callable[[str], None]):
        self.wrote = False
        self._deadline = time.monotonic() + timeout
        self._note_left = note_left
        self._lock = threading.Lock()
        self._is_cut = False
        self._sock: socket.socket | None = None

    def left(self) -> float:
        """Seconds until the deadline. Raises ``TimeoutError`` when there are none."""
        left = self._deadline - time.monotonic()
        if self._is_cut or left <= 0:
            raise TimeoutError
        return left

    def hold(self, sock: socket.socket) -> None:
        """Make ``sock`` the one that :meth:`cut` hangs up."""
        with self._lock:
            self._sock = sock
            if self._is_cut:
                _hang_up(sock)
                raise TimeoutError

    @contextlib.contextmanager
    def writing(self) -> Iterator[None]:
        """Around writing the request. Not entered at all once the line is cut."""
        with self._lock:
            self.left()
            self.wrote = True
            self._note_left("maybe")
        yield
        with self._lock:
            if not self._is_cut:  # afterwards the caller has already drawn conclusions
                self._note_left("yes")

    def cut(self) -> None:
        """Let nothing more be written, and hang up."""
        with self._lock:
            self._is_cut = True
            if self._sock is not None:
                _hang_up(self._sock)

    def dial(self, address: tuple[str, int], *_: Any) -> socket.socket:
        """``socket.create_connection``, looking at the time after the name lookup."""
        error: OSError = OSError("the name has no address")
        for *_, where in socket.getaddrinfo(*address, 0, socket.SOCK_STREAM):
            try:
                sock = socket.create_connection(where[:2], self.left())
            except TimeoutError:
                raise
            except OSError as e:
                error = e
                continue
            self.hold(sock)
            return sock
        raise error


def _hang_up(sock: socket.socket) -> None:
    """End the connection now, dropping what is still queued.

    The file descriptor is left for the worker to close. Closing it here could hand its
    number to another connection while the worker is still using it.
    """
    with contextlib.suppress(OSError):
        linger = struct.pack("hh" if os.name == "nt" else "ii", 1, 0)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
    with contextlib.suppress(OSError):
        # The plain socket's shutdown: the TLS one also discards state the worker is using.
        socket.socket.shutdown(sock, socket.SHUT_RDWR)


def _connection_on(line: Line, context: ssl.SSLContext) -> type:
    """The connection class that ``urllib`` should use, with every step on ``line``."""

    class Connection(http.client.HTTPSConnection):
        def __init__(self, *args: Any, **kwargs: Any):
            super().__init__(*args, **kwargs)
            self._create_connection = line.dial

        def connect(self) -> None:
            http.client.HTTPConnection.connect(self)  # and through a proxy, if any
            self.sock = context.wrap_socket(
                self.sock,
                server_hostname=self._tunnel_host or self.host,
                do_handshake_on_connect=False,  # so that it can be cut short as well
            )
            line.hold(self.sock)
            self.sock.do_handshake()

        def endheaders(self, *args: Any, **kwargs: Any) -> None:
            if self.sock is None:
                self.connect()
            with line.writing():
                super().endheaders(*args, **kwargs)

    return Connection


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _read(request: Request, line: Line) -> bytes:
    """The worker's part: make the request on ``line`` and return the body."""
    context = ssl.create_default_context()
    context.set_alpn_protocols(["http/1.1"])

    class OnTheLine(urllib.request.HTTPSHandler):
        def https_open(self, outgoing: urllib.request.Request) -> Any:
            return self.do_open(_connection_on(line, context), outgoing)

    outgoing = urllib.request.Request(
        request.url,
        method=request.method,
        data=None if request.body is None else json.dumps(request.body).encode(),
        headers={"content-type": "application/json", **request.headers},
    )
    chunks, size = [], 0
    opener = urllib.request.build_opener(_NoRedirect, OnTheLine)
    with opener.open(outgoing, timeout=line.left()) as response:
        while chunk := response.read(_CHUNK):
            line.left()
            chunks.append(chunk)
            size += len(chunk)
            if size > MAX_ANSWER_BYTES:
                raise ServiceFailed("its answer was too large")
    return b"".join(chunks)


def exchange(request: Request, timeout: float) -> Any:
    """Make ``request`` within ``timeout`` seconds and return the parsed JSON.

    Raises :class:`~ductus.outside.ServiceFailed` in words of its own. Redirects are not
    followed, because the key and the text would go along to whatever host they name.
    """
    request.note_left("no")
    if not request.url.startswith("https://"):
        raise ServiceFailed("its address is not https")
    line = Line(timeout=timeout, note_left=request.note_left)
    outcome: list[tuple[bytes, Exception | None]] = []

    def work() -> None:
        try:
            outcome.append((_read(request, line), None))
        except Exception as e:  # noqa: BLE001 -- raised again below, in the caller
            outcome.append((b"", e))

    worker = threading.Thread(target=work, name="ductus-outside", daemon=True)
    try:
        worker.start()
        worker.join(timeout)
        finished = list(outcome)  # before the cut, which makes the worker fail
    finally:
        line.cut()  # also when interrupted: from here on nothing more goes out

    what = "answer" if line.wrote else "connection"
    too_slow = ServiceFailed(f"no {what} within {timeout:.0f} seconds")
    if not finished:
        raise too_slow
    body, error = finished[0]
    if isinstance(error, urllib.error.HTTPError):
        raise ServiceFailed(_STATUS.get(error.code, f"it answered HTTP {error.code}"))
    if isinstance(error, TimeoutError) or isinstance(
        getattr(error, "reason", None),
        TimeoutError,  # how urllib wraps it
    ):
        raise too_slow
    if isinstance(error, OSError):
        raise ServiceFailed("it could not be reached")
    if error is not None:
        raise error
    return json.loads(body)
