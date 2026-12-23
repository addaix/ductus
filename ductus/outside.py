"""Outside AI-text detection services: off by default, and never on by accident.

Every other detector in this package runs on the machine that calls it. The ones here
send the text to somebody else's, so the module is mostly about *permission*, and the
adapter itself is a small part of it.

**Two separate conditions must both hold before any text leaves:**

1. the service is **named in the call** (``detectors=["default", "pangram"]``), and
2. the user has **switched it on in their own configuration file**
   (:data:`CONFIG_SHOWN`)::

       outside:
         pangram:
           enabled: true

Having an API key is not consent. No environment variable switches a service on or
points at another configuration file, no default list or wildcard contains one
(:data:`SERVICES` is deliberately not part of :data:`ductus.detect.DETECTORS`), and a
caller over MCP or HTTP is refused unless that same file also says
``allow_from: [mcp]`` or ``allow_from: [http]``. :func:`missing_for` is the whole
rule, in one place; the README has it as a table, and ``tests/test_outside.py`` checks
every cell.

:func:`preview` shows exactly what would be sent, where, and the estimated cost. It
builds the request with the same function the real call uses, and sends nothing.

**What comes back is translated, not passed on.** A service answers in probabilities.
This package never reports one (``misc/docs/why-no-percentage.md``), so an adapter
reads only the service's own words for a passage -- its label, and which of its coarse
bands the label is in -- and :data:`WEIGHTS` turns those into an ordinary
:class:`~ductus.base.Signal`. The scores are never read, so they cannot leak.

**Adding a second service** is one :class:`Service` record: a function from the text to
a :class:`Request`, a function from the answer to an :class:`Answer`, and the facts a
user needs before agreeing (host, price, what is kept). Permission, limits, anchoring,
failure and disclosure are already here and are the same for all of them.

>>> sorted(SERVICES)
['pangram']
>>> from ductus.detect import DEFAULT_DETECTORS, DETECTORS
>>> set(SERVICES) & (set(DETECTORS) | set(DEFAULT_DETECTORS))
set()
"""

from __future__ import annotations

import functools
import math
import os
import re
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from typing import Any

from ductus.base import Signal, Span

__all__ = [
    "CONFIG_SHOWN",
    "REMOTE_SURFACES",
    "SERVICES",
    "WEIGHTS",
    "Answer",
    "OutsideRefused",
    "Passage",
    "Request",
    "Service",
    "ServiceFailed",
    "called_over",
    "calling_from",
    "missing_for",
    "outside_detector",
    "preview",
]


class OutsideRefused(ValueError):
    """An outside service was named, and something it needs from the user is missing."""


class ServiceFailed(Exception):
    """A service did not give a usable answer. The message is safe to show anyone.

    Adapters raise it with their own words, never with the service's response or a
    transport's error text, either of which could carry the text or the key.
    """


# --------------------------------------------------------------------------- surfaces

#: Surfaces whose caller is not necessarily the person whose configuration this is.
#: Each needs its own entry in ``allow_from``.
REMOTE_SURFACES = ("mcp", "http")
#: The person's own command line, or their own Python code.
LOCAL_SURFACES = ("cli", "python")
#: A verb of :mod:`ductus.tools` reached by something that did not say what it is, such
#: as a server somebody built from the verb list by hand. Always refused.
UNDECLARED = "undeclared"

#: Which surface the current call came in through. Set by the surfaces themselves, in
#: code; it is not a parameter of any verb, so a caller cannot claim to be another one.
_surface: ContextVar[str | None] = ContextVar("ductus_surface", default=None)


@contextmanager
def calling_from(surface: str) -> Iterator[None]:
    """Declare the surface for everything called inside the block."""
    token = _surface.set(surface)
    try:
        yield
    finally:
        _surface.reset(token)


def called_over(surface: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorate a verb so that calls to it are known to come through ``surface``.

    >>> called_over("mcp")(current_surface)()
    'mcp'
    >>> current_surface()
    'python'
    """

    def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def declared(*args: Any, **kwargs: Any) -> Any:
            with calling_from(surface):
                return fn(*args, **kwargs)

        return declared

    return decorate


def current_surface(default: str = "python") -> str:
    """The declared surface, or ``default`` when nothing declared one."""
    return _surface.get() or default


# ---------------------------------------------------------------------- configuration

#: The configuration file as shown to people. Error messages reach remote callers, so
#: they carry this and never the expanded path, which has a user name in it.
CONFIG_SHOWN = "~/.config/ductus/config.yaml"


def config_path() -> str | None:
    """Where the user's configuration is, found without asking the environment.

    ``HOME`` and ``XDG_CONFIG_HOME`` are environment variables, and one that could
    redirect this file could switch a service on. The home directory therefore comes
    from the system's user database. ``None`` when that has no entry for this user,
    which leaves every service off. (Windows has no such database; there it is the
    ordinary home directory.)
    """
    try:
        import pwd
    except ImportError:  # pragma: no cover - Windows
        home = os.path.expanduser("~")
    else:
        try:
            home = pwd.getpwuid(os.getuid()).pw_dir
        except KeyError:
            return None
    return os.path.join(home, ".config", "ductus", "config.yaml")


@dataclass(frozen=True)
class _Settings:
    """What the user's configuration says about one service. The default is: nothing."""

    enabled: bool = False
    allow_from: tuple[str, ...] = ()
    api_key: str | None = field(default=None, repr=False)
    max_chars: int | None = None
    timeout: float | None = None


#: What each setting must look like. Strict on purpose: ``enabled: "false"`` is a
#: non-empty string, and a loose reading of it would switch the service on. (``type(v)``
#: rather than ``isinstance``, because ``True`` is an ``int``.)
_CHECKS: dict[str, tuple[Callable[[Any], bool], str]] = {
    "enabled": (lambda v: isinstance(v, bool), "true or false, without quotes"),
    "allow_from": (
        lambda v: isinstance(v, list) and all(s in REMOTE_SURFACES for s in v),
        f"a list drawn from {list(REMOTE_SURFACES)}",
    ),
    "api_key": (lambda v: isinstance(v, str) and bool(v.strip()), "a quoted string"),
    "max_chars": (lambda v: type(v) is int and v > 0, "a whole number above 0"),
    "timeout": (
        lambda v: type(v) in (int, float) and 0 < v < math.inf,
        "a number of seconds above 0",
    ),
}


def _settings_for(name: str) -> _Settings:
    """Read the user's settings for ``name``. No file, or no entry, means off.

    A file that cannot be understood is refused rather than skipped, and the message
    never quotes it: the line with the mistake may be the one with the key.
    """
    path = config_path()
    if path is None or not os.path.isfile(path):
        return _Settings()
    import yaml

    try:
        with open(path, encoding="utf-8") as f:
            block: Any = yaml.safe_load(f) or {}
    except (yaml.YAMLError, UnicodeDecodeError, OSError) as e:
        mark = getattr(e, "problem_mark", None)
        where = f" (near line {mark.line + 1})" if mark else ""
        raise OutsideRefused(f"{CONFIG_SHOWN} could not be read{where}") from None

    for key in ("outside", name):
        block = (block.get(key) or {}) if isinstance(block, dict) else block
    if not isinstance(block, dict):
        raise OutsideRefused(
            f"{CONFIG_SHOWN}: expected `outside:`, then `{name}:` inside it, then its "
            "settings inside that"
        )
    for key, value in block.items():
        if key not in _CHECKS:
            raise OutsideRefused(
                f"{CONFIG_SHOWN}: outside.{name} has a setting ductus does not know; "
                f"known: {sorted(_CHECKS)}"
            )
        ok, expected = _CHECKS[key]
        if not ok(value):
            raise OutsideRefused(
                f"{CONFIG_SHOWN}: outside.{name}.{key} must be {expected}"
            )
    return _Settings(**{**block, "allow_from": tuple(block.get("allow_from", ()))})


# --------------------------------------------------------------- what a service is


@dataclass(frozen=True)
class Request:
    """One HTTP request. ``headers`` stays out of ``repr``: the key ends up there."""

    method: str
    url: str
    body: Mapping[str, Any] | None = None
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class Passage:
    """What a service said about one stretch, in its words and then in ductus's.

    ``said`` is the service's label. ``direction`` is one of
    :data:`ductus.base.DIRECTIONS`. ``band`` is ``strong``, ``moderate`` or ``weak``:
    how firmly the service itself put it, never a number.
    """

    quote: str
    start: int
    end: int
    said: str
    direction: str
    band: str


@dataclass(frozen=True)
class Answer:
    """A service's reading of a whole text. ``unread`` counts labels not understood."""

    passages: tuple[Passage, ...]
    version: str = ""
    unread: int = 0


@dataclass(frozen=True)
class Service:
    """An outside service: how to ask it, and what a user should know before agreeing.

    ``request(text)`` builds the one request that carries the text. ``read(first, call,
    wait)`` turns its parsed JSON answer into an :class:`Answer`; ``call(request)`` makes
    a follow-up request and ``wait(seconds)`` pauses, both within the time limit, for a
    service that has to be polled.
    """

    name: str
    title: str
    request: Callable[[str], Request]
    read: Callable[[Any, Callable[[Request], Any], Callable[[float], None]], Answer]
    key_env: str
    key_header: str
    cost_usd: Callable[[str], float]
    price: str
    keeps: str
    min_words: int = 1
    max_chars: int = 20_000
    timeout: float = 60.0

    @property
    def host(self) -> str:
        from urllib.parse import urlsplit

        return urlsplit(self.request("").url).hostname or ""


def _words(text: str) -> int:
    return len(text.split())


# --------------------------------------------------------------------------- pangram

_PANGRAM = "https://text.external-api.pangram.com"
_PANGRAM_POLL_SECONDS = 1.0

#: Pangram's three labels. ``AI-Assisted`` is neutral on purpose: an independent check
#: on essays that predate ChatGPT found many more false accusations once its "mixed"
#: verdicts were counted as accusations (``misc/docs/research/outside-detectors.md``).
_PANGRAM_LABELS = {
    "AI-Generated": "machine",
    "AI-Assisted": "neutral",
    "Human Written": "human",
}
_PANGRAM_BANDS = {"High": "strong", "Medium": "moderate", "Low": "weak"}


def _pangram_request(text: str) -> Request:
    return Request(
        "POST",
        f"{_PANGRAM}/task",
        {"text": text, "model": "pangram-4", "public_dashboard_link": False},
    )


def _pangram_cost(text: str) -> float:
    """$0.05 for each started block of 100 words, and at least one block.

    >>> _pangram_cost("word " * 250), _pangram_cost("word")
    (0.15, 0.05)
    """
    return round(0.05 * max(1, math.ceil(_words(text) / 100)), 2)


def _pangram_read(first: Any, call: Callable, wait: Callable) -> Answer:
    task = first["task_id"]
    if not (isinstance(task, str) and re.fullmatch(r"[\w-]{1,100}", task)):
        raise ServiceFailed("it answered with something ductus does not understand")
    while True:
        result = call(Request("GET", f"{_PANGRAM}/task/{task}"))
        if result["stage"] == "STAGE_SUCCESS":
            break
        if result["stage"] == "STAGE_FAILED":
            raise ServiceFailed("it reported that it could not analyse the text")
        wait(_PANGRAM_POLL_SECONDS)

    windows = result["windows"]
    passages = tuple(
        Passage(
            quote=w["text"],
            start=w["start_index"],
            end=w["end_index"],
            said=w["label"],
            direction=_PANGRAM_LABELS[w["label"]],
            band=_PANGRAM_BANDS[w["confidence"]],
        )
        for w in windows
        if w["label"] in _PANGRAM_LABELS and w["confidence"] in _PANGRAM_BANDS
    )
    return Answer(
        passages, version=str(result["version"]), unread=len(windows) - len(passages)
    )


#: Every outside service ductus can ask. Separate from ``DETECTORS`` so that code which
#: runs "all the detectors" can never include one.
SERVICES: dict[str, Service] = {
    "pangram": Service(
        name="pangram",
        title="Pangram",
        request=_pangram_request,
        read=_pangram_read,
        key_env="PANGRAM_API_KEY",
        key_header="x-api-key",
        cost_usd=_pangram_cost,
        price="$0.05 per started 100 words (vendor's price page, 23 Dec 2026)",
        keeps=(
            "Pangram stores submitted text in the United States until you delete it from "
            "your account's history, and says it does not train on it (its own pages, "
            "23 Dec 2026)"
        ),
        min_words=50,
    )
}


# ------------------------------------------------------------------------ permission


def _service(service: str | Service) -> Service:
    if isinstance(service, Service):
        return service
    if service not in SERVICES:
        raise OutsideRefused(
            f"unknown outside service {service!r}; known: {sorted(SERVICES)}"
        )
    return SERVICES[service]


def _key(service: Service, settings: _Settings) -> str | None:
    """The key, from the environment first and the configuration second."""
    return (os.environ.get(service.key_env) or settings.api_key or "").strip() or None


def missing_for(service: str | Service, *, surface: str) -> list[str]:
    """What still stands between a call from ``surface`` and sending text. Empty: nothing.

    This is the whole permission rule. Naming the service is the caller's half and is
    already done by the time anything calls this; the rest is the user's.
    """
    service = _service(service)
    settings = _settings_for(service.name)
    missing = []
    if not settings.enabled:
        missing.append(
            f"{service.title} is not switched on. To allow it, set `enabled: true` under "
            f"`outside: {service.name}:` in {CONFIG_SHOWN}"
        )
    if surface in REMOTE_SURFACES and surface not in settings.allow_from:
        missing.append(
            f"this call came over {surface.upper()}, where outside services are refused "
            f"unless {CONFIG_SHOWN} has `allow_from: [{surface}]` under "
            f"`outside: {service.name}:`"
        )
    elif surface not in REMOTE_SURFACES + LOCAL_SURFACES:
        missing.append(
            "this call came through a surface ductus does not know, where outside "
            "services are always refused. Use the `ductus` command, or `ductus.gauge` "
            "from Python"
        )
    if not _key(service, settings):
        missing.append(
            f"there is no API key. Set {service.key_env}, or `api_key` under "
            f"`outside: {service.name}:` in {CONFIG_SHOWN}"
        )
    return missing


def _limits(service: Service, settings: _Settings) -> tuple[int, float]:
    return (
        settings.max_chars or service.max_chars,
        float(settings.timeout or service.timeout),
    )


def _unsendable(service: Service, text: str, max_chars: int) -> str:
    """Why this text would not be sent whatever the permissions, or an empty string."""
    if len(text) > max_chars:
        return (
            f"the text has {len(text):,} characters and the limit is {max_chars:,} "
            f"(`max_chars` under `outside: {service.name}:` in {CONFIG_SHOWN})"
        )
    if _words(text) < service.min_words:
        return (
            f"the text has {_words(text)} words and {service.title} needs at least "
            f"{service.min_words}"
        )
    return ""


def preview(service: str | Service, text: str, *, surface: str | None = None) -> dict:
    """Exactly what would be sent, to where, and the estimated cost. Sends nothing.

    ``missing`` lists what still stops it: permission, a key, or the size of the text.
    The request is built by the function the real call uses.

    >>> p = preview("pangram", "word " * 120)
    >>> p["sent"], p["url"], p["estimated_cost_usd"]
    (False, 'https://text.external-api.pangram.com/task', 0.1)
    """
    service = _service(service)
    max_chars, timeout = _limits(service, _settings_for(service.name))
    missing = missing_for(service, surface=surface or current_surface())
    if why := _unsendable(service, text, max_chars):
        missing.append(why)
    request = service.request(text)
    return {
        "service": service.name,
        "sent": False,
        "would_be_sent": not missing,
        "missing": missing,
        "method": request.method,
        "url": request.url,
        "headers": {
            "content-type": "application/json",
            service.key_header: f"<your key, from {service.key_env} or the configuration>",
        },
        "body": dict(request.body or {}),
        "n_chars": len(text),
        "n_words": _words(text),
        "estimated_cost_usd": service.cost_usd(text),
        "price": service.price,
        "keeps": service.keeps,
        "max_chars": max_chars,
        "timeout_seconds": timeout,
    }


# ----------------------------------------------------------------------- the transport

#: No answer worth reading is larger than this.
_MAX_ANSWER_BYTES = 20_000_000

_STATUS = {
    401: "it refused the API key (HTTP 401)",
    402: "the account has no credit left (HTTP 402)",
    403: "it refused the API key or the model (HTTP 403)",
    429: "too many requests, or the plan's limit is reached (HTTP 429)",
}


def http_transport(request: Request, timeout: float) -> Any:
    """Make one HTTPS request with the standard library and return the parsed JSON.

    The default for ``transport=``. Redirects are not followed, because the key and the
    text would go along to whatever host the redirect names.
    """
    import json
    import urllib.error
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args: Any, **kwargs: Any) -> None:
            return None

    if not request.url.startswith("https://"):
        raise ServiceFailed("its address is not https")
    deadline = time.monotonic() + timeout
    outgoing = urllib.request.Request(
        request.url,
        method=request.method,
        data=None if request.body is None else json.dumps(request.body).encode(),
        headers={"content-type": "application/json", **request.headers},
    )
    chunks, size = [], 0
    try:
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(outgoing, timeout=timeout) as response:
            while chunk := response.read(65_536):
                chunks.append(chunk)
                size += len(chunk)
                if size > _MAX_ANSWER_BYTES:
                    raise ServiceFailed("its answer was too large")
                if time.monotonic() > deadline:
                    raise TimeoutError
    except urllib.error.HTTPError as e:
        raise ServiceFailed(_STATUS.get(e.code, f"it answered HTTP {e.code}")) from None
    except TimeoutError:
        raise ServiceFailed(f"no answer within {timeout:.0f} seconds") from None
    except OSError as e:
        if isinstance(getattr(e, "reason", None), TimeoutError):  # how urllib wraps it
            raise ServiceFailed(f"no answer within {timeout:.0f} seconds") from None
        raise ServiceFailed("it could not be reached") from None
    return json.loads(b"".join(chunks))


def _ask(
    service: Service,
    text: str,
    *,
    key: str,
    timeout: float,
    transport: Callable[[Request, float], Any],
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> tuple[Answer, list[tuple[int, int, Passage]]]:
    """One question: the answer and where its passages are, or :class:`ServiceFailed`."""
    deadline = clock() + timeout

    def call(request: Request) -> Any:
        left = deadline - clock()
        if left <= 0:
            raise ServiceFailed(f"no answer within {timeout:.0f} seconds")
        headers = {**request.headers, service.key_header: key}
        return transport(replace(request, headers=headers), left)

    def wait(seconds: float) -> None:
        sleep(max(0.0, min(seconds, deadline - clock())))

    try:
        answer = service.read(call(service.request(text)), call, wait)
        found = [(_place(text, p), p) for p in answer.passages]
        return answer, [(at[0], at[1], p) for at, p in found if at]
    except ServiceFailed:
        raise
    except Exception as e:  # noqa: BLE001 -- the boundary with somebody else's machine
        # Whatever went wrong out there, the local reading must survive it. The type is
        # named and the message is not: it may quote the text, or the key.
        raise ServiceFailed(
            f"its answer could not be used ({type(e).__name__})"
        ) from None


# --------------------------------------------------------- an answer, in ductus's terms

#: ``(direction, band) -> weight``. The error costs are explicit and not flat: calling a
#: person's writing a machine's is the expensive mistake, so a *moderate* machine label
#: weighs less than a moderate human one, and a ``weak`` one says nothing either way.
#: No entry exceeds the model-based detectors' ceiling (:data:`ductus.curvature.BANDS`):
#: an opinion nobody can inspect does not outvote evidence that can be. These are
#: judgments, not measurements; nothing here has been fitted.
WEIGHTS: dict[tuple[str, str], float] = {
    ("machine", "strong"): 0.45,
    ("machine", "moderate"): 0.20,
    ("human", "strong"): 0.45,
    ("human", "moderate"): 0.30,
    ("neutral", "strong"): 0.20,
    ("neutral", "moderate"): 0.10,
}
_BAND_ORDER = ("weak", "moderate", "strong")


def _place(text: str, passage: Passage) -> tuple[int, int] | None:
    """Where ``passage`` is in ``text``, by its words; ``None`` if that is not certain.

    A service may tidy the text before reading it, so its offsets are believed only
    where they land on the very words it quoted. Otherwise the words are searched for,
    whatever the white space between them, and must occur exactly once.

    >>> p = Passage("two three", 0, 9, "AI", "machine", "strong")
    >>> _place("one two  three", p)
    (4, 14)
    >>> _place("two three, two three, two", replace(p, start=5)) is None
    True
    """
    if passage.quote and text[passage.start : passage.end] == passage.quote:
        return passage.start, passage.end
    pattern = r"\s+".join(map(re.escape, passage.quote.split()))
    found = [m.span() for m in re.finditer(pattern, text)] if pattern else []
    return found[0] if len(found) == 1 else None


def _signal(
    text: str,
    span: Span,
    *,
    service: Service,
    version: str,
    placed: list[tuple[int, int, Passage]],
) -> Signal | None:
    """The service's one opinion about ``span``, or ``None``.

    One signal at most. A service's passages may overlap, and adding them up would count
    a single opinion as several pieces of evidence. The direction that covers more than
    half of what was labelled here, and at least half of the span, is the one reported,
    in the weakest band it was given.
    """
    here = [
        (min(end, span.end) - max(start, span.start), start, end, p)
        for start, end, p in placed
        if start < span.end and end > span.start
    ]
    cover: dict[str, int] = {}
    for n, _, _, p in here:
        cover[p.direction] = cover.get(p.direction, 0) + n
    if not cover:
        return None
    direction, n = max(cover.items(), key=lambda kv: kv[1])
    if 2 * n <= sum(cover.values()) or 2 * n < span.length:
        return None
    mine = [h for h in here if h[3].direction == direction]
    band = min((h[3].band for h in mine), key=_BAND_ORDER.index)
    weight = WEIGHTS.get((direction, band))
    if weight is None:
        return None
    start = max(span.start, min(h[1] for h in mine))
    end = min(span.end, max(h[2] for h in mine))
    said = mine[0][3].said
    who = f"{service.title} {version}".strip()
    return Signal(
        name="outside-label",
        direction=direction,
        weight=weight,
        detector=service.name,
        value=said,
        note=(
            f"{who}, an outside service, labelled this passage '{said}' ({band}, in its "
            "own coarse bands). It gives no reason, ductus has not measured how often it "
            "is wrong, and one label may cover several segments, so several of these are "
            "not several opinions"
        ),
        span=Span.of(text, start, end, level=span.level),
    )


# ------------------------------------------------------------------------ the detector


def outside_detector(
    service: str | Service,
    *,
    transport: Callable[[Request, float], Any] | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Callable[[str, Span], Iterator[Signal]]:
    """A detector, ``(text, span) -> Iterator[Signal]``, that asks ``service``.

    Raises :class:`OutsideRefused`, saying what to do, unless :func:`missing_for` finds
    nothing missing. There is no argument that grants permission: only the user's file
    does.

    The text is sent once however many spans are asked about. A service that fails
    yields no signals and never raises, so the rest of the reading stands;
    ``detector.disclosure(text)`` says what was sent and what came of it, and
    :func:`ductus.gauge` puts that in ``report.meta["outside"]``.

    ``transport(request, timeout)`` returns the parsed JSON (default
    :func:`http_transport`).
    """
    service = _service(service)
    missing = missing_for(service, surface=current_surface())
    if missing:
        raise OutsideRefused(
            f"nothing was sent to {service.title}: " + "; and ".join(missing) + "."
        )
    settings = _settings_for(service.name)
    key = _key(service, settings) or ""
    max_chars, timeout = _limits(service, settings)
    lock = threading.Lock()
    last: list[tuple[str, dict[str, Any], list[tuple[int, int, Passage]]]] = []

    def ask(text: str) -> tuple[dict[str, Any], list[tuple[int, int, Passage]]]:
        why = _unsendable(service, text, max_chars)
        facts: dict[str, Any] = {
            "service": service.name,
            "title": service.title,
            "host": service.host,
            "status": "not-sent",
            "why": why,
            # An attempt that fails still counts as sent: how far the request got
            # cannot be known from this side.
            "text_left_this_machine": not why,
            "n_chars": len(text),
            "n_words": _words(text),
            "estimated_cost_usd": 0.0 if why else service.cost_usd(text),
            "keeps": service.keeps,
            "version": "",
            "said": {},
            "left_out": 0,
        }
        if why:
            return facts, []
        try:
            answer, placed = _ask(
                service,
                text,
                key=key,
                timeout=timeout,
                transport=transport or http_transport,
                clock=clock,
                sleep=sleep,
            )
        except ServiceFailed as e:
            return {**facts, "status": "failed", "why": str(e)}, []
        said: dict[str, int] = {}
        for _, _, p in placed:
            said[p.said] = said.get(p.said, 0) + 1
        return {
            **facts,
            "status": "answered",
            "version": re.sub(r"[^\w.-]", "", answer.version)[:20],
            "said": said,
            "left_out": len(answer.passages) - len(placed) + answer.unread,
        }, placed

    def ask_once(text: str) -> tuple[dict[str, Any], list[tuple[int, int, Passage]]]:
        with lock:
            if not last or last[0][0] != text:
                last[:] = [(text, *ask(text))]
            return last[0][1], last[0][2]

    def detector(text: str, span: Span) -> Iterator[Signal]:
        facts, placed = ask_once(text)
        found = _signal(
            text, span, service=service, version=facts["version"], placed=placed
        )
        if found:
            yield found

    detector.__name__ = service.name
    detector.__doc__ = f"Labels from {service.title}, an outside service."
    detector.disclosure = lambda text: ask_once(text)[0]  # type: ignore[attr-defined]
    return detector
