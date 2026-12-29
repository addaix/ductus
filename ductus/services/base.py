"""What an outside detection service is: the contract every provider file fills in.

A provider is one :class:`Service` record: how to build the one request that carries
the text, how to read the answer into an :class:`Answer`, how the key travels, and the
facts a person needs before agreeing (host, price, what is kept). Everything else
(permission, limits, the time limit, anchoring, failure and disclosure) lives in
:mod:`ductus.outside` and is the same for all of them.

This module imports nothing from the rest of ``ductus`` on purpose: provider files
import from here, and :mod:`ductus.outside` imports the providers, so there is no cycle.

**What an adapter may read.** A service's own words about a stretch of text: its label,
and which of its coarse bands the label is in. If a service answers only in numbers, an
adapter may turn a number into a band **only at a cut the vendor itself publishes**;
ductus never picks a threshold on a vendor's score. Whatever it reads stops at the
:class:`Answer`: no number crosses into a report (``misc/docs/why-no-percentage.md``).
The one exception is :attr:`Answer.raw`, the service's answer as it came, which no
report, renderer or surface ever reads (see :func:`ductus.outside.consult`).

>>> r = in_header("x-api-key")(Request("POST", "https://x.invalid"), "k")
>>> dict(r.headers)
{'x-api-key': 'k'}
>>> dict(as_bearer(Request("POST", "https://x.invalid"), "k").headers)
{'authorization': 'Bearer k'}
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

__all__ = [
    "Answer",
    "Passage",
    "Request",
    "Service",
    "ServiceFailed",
    "as_bearer",
    "in_header",
    "words",
]


class ServiceFailed(Exception):
    """A service did not give a usable answer. The message is safe to show anyone.

    Adapters raise it with their own words, never with the service's response or a
    transport's error text, either of which could carry the text or the key.
    """


@dataclass(frozen=True)
class Request:
    """One HTTP request. ``body`` and ``headers`` stay out of ``repr``: the text is in
    one and the key in the other, and a ``repr`` ends up in tracebacks and logs.

    ``note_left`` is for the transport to say whether the body has gone out: ``no``,
    ``maybe`` (just before writing it) or ``yes`` (once written). One that never calls it
    is taken to have sent the text if it returns, and maybe if it does not.
    """

    method: str
    url: str
    body: Mapping[str, Any] | None = field(default=None, repr=False)
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)
    note_left: Callable[[str], None] = field(
        default=lambda left: None, repr=False, compare=False
    )


@dataclass(frozen=True)
class Passage:
    """What a service said about one stretch, in its words and then in ductus's.

    ``said`` is the service's label. ``direction`` is one of
    :data:`ductus.base.DIRECTIONS`. ``band`` is ``strong``, ``moderate`` or ``weak``:
    how firmly the service itself put it, never a number. ``quote``, ``start`` and
    ``end`` may be handed over as the service gave them, wrong or missing (``-1`` for
    a service that gives no offsets): they are checked against the text before anything
    rests on them, and the words are searched for when the offsets do not hold.
    """

    quote: str
    start: int
    end: int
    said: str
    direction: str
    band: str


@dataclass(frozen=True)
class Answer:
    """A service's reading of a whole text.

    ``passages`` are its statements about stretches of the text. ``document`` is what it
    called the whole text, in its own words (``"Mixed"``, ``"human, high confidence"``):
    disclosed beside the reading and never part of any verdict. ``unread`` counts the
    labels that were not understood. ``raw`` is the answer as it came, probabilities and
    all; it is the escape hatch for a caller who wants what ductus does not read, and
    nothing in ductus reads it.
    """

    passages: tuple[Passage, ...]
    version: str = ""
    unread: int = 0
    document: str = ""
    raw: Any = field(default=None, repr=False, compare=False)


def in_header(name: str) -> Callable[[Request, str], Request]:
    """Send the key in the header ``name``, as it is. The default way."""

    def authorize(request: Request, key: str) -> Request:
        return replace(request, headers={**request.headers, name: key})

    authorize.__name__ = f"in_header({name!r})"
    return authorize


#: The default: the key in the ``x-api-key`` header, which both shipped services use.
X_API_KEY = in_header("x-api-key")


def as_bearer(request: Request, key: str) -> Request:
    """Send the key as ``Authorization: Bearer <key>``."""
    return replace(request, headers={**request.headers, "authorization": f"Bearer {key}"})


@dataclass(frozen=True)
class Service:
    """An outside service: how to ask it, and what a user should know before agreeing.

    ``request(text)`` builds the one request that carries the text. ``read(first, call,
    wait)`` turns its parsed JSON answer into an :class:`Answer`; ``call(request)`` makes
    a follow-up request and ``wait(seconds)`` pauses, both within the time limit, for a
    service that has to be polled (an asynchronous job).

    ``auth(request, key)`` puts the key where the service wants it (default: the
    ``x-api-key`` header). ``options`` names the request fields a user may set in their
    own configuration (``options: {model: ...}``), each with what it does; nothing else
    in the request can be changed, so no option can redirect the text or publish it. A
    service that declares an option naming the field that carries the text, or a field
    that is not a plain string (a switch such as ``public_dashboard_link``), is refused
    when it is built.

    ``returns`` says in a line what the service answers. Whatever it calls the whole
    text is a word from a fixed vocabulary, chosen by its adapter; any other word is
    dropped, so a format change on the vendor's side cannot put a number in a report.
    """

    name: str
    title: str
    request: Callable[[str], Request]
    read: Callable[[Any, Callable[[Request], Any], Callable[[float], None]], Answer]
    key_env: str
    cost_usd: Callable[[str], float]
    price: str
    keeps: str
    auth: Callable[[Request, str], Request] = X_API_KEY
    options: tuple[tuple[str, str], ...] = ()
    min_words: int = 1
    max_chars: int = 20_000
    timeout: float = 60.0
    returns: str = ""

    def __post_init__(self) -> None:
        sentinel = "\x00the text\x00"
        body = dict(self.request(sentinel).body or {})
        for name, _ in self.options:
            if name in body and (
                body[name] == sentinel or not isinstance(body[name], str)
            ):
                raise ValueError(
                    f"{self.name}: option {name!r} would change the text or a switch "
                    "in the request; only plain-word fields can be options"
                )

    @property
    def host(self) -> str:
        from urllib.parse import urlsplit

        return urlsplit(self.request("").url).hostname or ""


def words(text: str) -> int:
    """How many words, as every service here counts them: runs of non-space.

    >>> words("  two\\nwords ")
    2
    """
    return len(text.split())
