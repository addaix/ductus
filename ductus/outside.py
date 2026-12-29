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

**Adding a service** is one file in :mod:`ductus.services`: a :class:`Service` record
with a function from the text to a :class:`Request`, a function from the answer to an
:class:`Answer`, and the facts a user needs before agreeing (host, price, what is kept).
Permission, limits, anchoring, failure and disclosure are already here and are the same
for all of them. The design, the providers chosen and the ones left open is
``misc/docs/provider-facade-decision.md``.

**Escape hatches**, both narrow. A user may set the request fields a service declares in
its ``options`` (``options: {model: pangram-4}`` in the same configuration), and nothing
else. And :func:`consult` returns a service's :class:`Answer` with the answer as it came
(``raw``, probabilities included) to a Python caller who asks for it; no report, renderer
or surface reads it.

>>> sorted(SERVICES)
['gptzero', 'pangram']
>>> from ductus.detect import DEFAULT_DETECTORS, DETECTORS
>>> set(SERVICES) & (set(DETECTORS) | set(DEFAULT_DETECTORS))
set()
"""

from __future__ import annotations

import functools
import hashlib
import os
import re
import stat
import sys
import threading
import time
import warnings
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import Any

from ductus.base import DIRECTIONS, Signal, Span
from ductus.services import PROVIDED
from ductus.services.base import (
    Answer,
    Passage,
    Request,
    Service,
    ServiceFailed,
    as_bearer,
    in_header,
)
from ductus.services.base import words as _words

__all__ = [
    "CONFIG_SHOWN",
    "REMOTE_SURFACES",
    "SERVICES",
    "WEIGHTS",
    "Answer",
    "OutsideRefused",
    "Passage",
    "Request",
    "SentThenFailed",
    "Service",
    "ServiceFailed",
    "as_bearer",
    "called_over",
    "calling_from",
    "consult",
    "in_header",
    "missing_for",
    "outside_detector",
    "preview",
    "standing",
    "switch",
]


class OutsideRefused(ValueError):
    """An outside service was named, and something it needs from the user is missing."""


def who_has_it(facts: Iterable[dict[str, Any]]) -> str:
    """Who was sent the text, or may have been, as one sentence without a full stop.

    >>> pangram = {"title": "Pangram", "host": "p.example", "estimated_cost_usd": 0.05}
    >>> who_has_it([{**pangram, "text_left": "maybe"}])
    'the text may already have been sent to Pangram at p.example (estimated cost $0.05)'
    """
    how = {"yes": "was already sent", "maybe": "may already have been sent"}
    return "; ".join(
        f"the text {how[o['text_left']]} to {o['title']} at {o['host']} "
        f"(estimated cost ${o['estimated_cost_usd']:.2f})"
        for o in facts
        if o["text_left"] in how
    )


class SentThenFailed(RuntimeError):
    """Something failed after the text had left. The message says so, and to whom.

    Whoever sees the error has no report to read it in, and has still been billed.
    ``outside`` holds the same facts ``report.meta["outside"]`` would have.
    """

    def __init__(self, facts: list[dict[str, Any]], error: Exception):
        self.outside = facts
        super().__init__(
            f"{who_has_it(facts)}, and then this failed: {type(error).__name__}: {error}"
        )


@contextmanager
def saying_it_was_sent(facts: Iterable[dict[str, Any]]) -> Iterator[None]:
    """Whatever ends the block early, say so if any text had left by then.

    An error becomes a :class:`SentThenFailed`. An interruption (Ctrl-C, or anything else
    that is not an ``Exception``) stays what it is, since programs act on its type, and
    carries the facts as ``outside``: a ``KeyboardInterrupt`` gets the sentence as its
    message, and for any other it is a warning.

    ``facts`` are disclosures, read when the block ends, so they may still be changing
    inside it.
    """
    try:
        yield
    except BaseException as e:
        before = getattr(e, "outside", [])  # from a block inside this one
        sent = [o for o in facts if o["text_left"] != "no" and o not in before] + before
        if not sent or isinstance(e, SentThenFailed):
            raise
        if isinstance(e, Exception):
            raise SentThenFailed(sent, e) from e
        e.outside = sent  # type: ignore[attr-defined]
        if isinstance(e, KeyboardInterrupt):
            e.args = (who_has_it(sent),)
        elif not before:
            warnings.warn(who_has_it(sent), stacklevel=3)
        raise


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
    """The declared surface; else ``mcp`` inside an MCP request; else ``default``.

    A tool somebody wrote around :func:`ductus.gauge` declares nothing. Over MCP that is
    noticed, and the MCP rule applies. There are two cases where it **cannot be noticed**,
    and the call counts as the author's own Python, which may send once the service is
    switched on:

    - an HTTP endpoint, because no web framework says that a request is being served;
    - an MCP tool that calls ``ductus.gauge`` in a thread pool of its own, because a new
      thread does not know which request it is working for.

    The author should wrap what runs there in ``called_over("http")`` or
    ``called_over("mcp")``: in the second case the function handed to the pool, not the
    tool, since a declaration does not follow into a new thread either.
    """
    return _surface.get() or ("mcp" if _serving_mcp() else default)


def _serving_mcp() -> bool:
    """Whether this call is part of an MCP request, without importing MCP to find out."""
    server = sys.modules.get("mcp.server.lowlevel.server")
    request = getattr(server, "request_ctx", None)
    return isinstance(request, ContextVar) and request.get(None) is not None


# ---------------------------------------------------------------------- configuration

#: The configuration file as shown to people. Error messages reach remote callers, so
#: they carry this and never the expanded path, which has a user name in it.
CONFIG_SHOWN = "~/.config/ductus/config.yaml"


def config_path() -> str | None:
    """Where the user's configuration is, found without asking the environment.

    ``HOME`` and ``XDG_CONFIG_HOME`` are environment variables, and one that could
    redirect this file could switch a service on. The home directory therefore comes
    from the system's user database. ``None`` when that has no entry for this user,
    which leaves every service off. **Windows is the exception**: it has no such
    database, so there the home directory is the one ``USERPROFILE`` names.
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
    max_cost_usd: float | None = None
    options: tuple[tuple[str, str], ...] = ()


#: An option's value: a short plain word, so that no option can carry an address, a
#: second text, or anything else that would change where the text goes.
_OPTION_VALUE = re.compile(r"[\w.:-]{1,64}")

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
        lambda v: type(v) in (int, float) and 0 < v <= 3600,
        "a number of seconds, above 0 and at most 3600",
    ),
    "max_cost_usd": (
        lambda v: type(v) in (int, float) and v > 0,
        "a number of dollars above 0: a text estimated to cost more is not sent",
    ),
    "options": (
        lambda v: (
            isinstance(v, dict)
            and all(
                isinstance(k, str) and isinstance(x, str) and _OPTION_VALUE.fullmatch(x)
                for k, x in v.items()
            )
        ),
        (
            "a mapping of option names to short plain words (letters, digits, . : - _), "
            "each in quotes so YAML does not read it as a number or a date"
        ),
    ),
}


def _settings_for(service: str | Service) -> _Settings:
    """Read the user's settings for ``service``. No file, or no entry, means off.

    Its options are checked against the ones ``service`` declares; a name is looked up
    in :data:`SERVICES` for that, and a service that is not there takes none.

    A file that cannot be understood is refused rather than skipped, and the message
    never quotes it: the line with the mistake may be the one with the key. So is a file
    that somebody else owns or could have written, since it speaks for the user.
    """
    name = service.name if isinstance(service, Service) else service
    found = service if isinstance(service, Service) else SERVICES.get(name)
    path = config_path()
    if path is None or not os.path.isfile(path):
        return _Settings()
    import yaml

    try:
        with open(path, encoding="utf-8") as f:
            _refuse_if_not_the_users_own(os.fstat(f.fileno()))
            block: Any = yaml.safe_load(f) or {}
    except OutsideRefused:
        raise
    except Exception as e:  # noqa: BLE001 -- any of them may quote the file, so the key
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
    declared = dict(found.options) if found else {}
    if unknown := sorted(set(block.get("options", {})) - set(declared)):
        raise OutsideRefused(
            f"{CONFIG_SHOWN}: outside.{name}.options has {unknown}, which "
            f"{name} does not take; it takes {sorted(declared) or 'none'}"
        )
    return _Settings(
        **{
            **block,
            "allow_from": tuple(block.get("allow_from", ())),
            "options": tuple(sorted(block.get("options", {}).items())),
        }
    )


def _refuse_if_not_the_users_own(found: os.stat_result) -> None:
    """Refuse a configuration file that somebody other than the user could have written."""
    if not hasattr(os, "getuid"):  # pragma: no cover - Windows
        return
    if found.st_uid != os.getuid():
        raise OutsideRefused(
            f"{CONFIG_SHOWN} belongs to another user, so it cannot give your permission"
        )
    if found.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise OutsideRefused(
            f"{CONFIG_SHOWN} can be changed by other users, so it cannot give your "
            f"permission. Run `chmod 600 {CONFIG_SHOWN}`"
        )


def standing(service: str | Service) -> dict[str, Any]:
    """Whether the user has switched ``service`` on, and whether a key is there.

    Says *that* a key is set, never which. A configuration that cannot be read is
    reported, not raised, so that a listing of every provider still works.
    """
    service = _service(service)
    try:
        settings = _settings_for(service)
    except OutsideRefused as e:
        return {
            "switched_on": False,
            "key": "unknown",
            "allow_from": [],
            "problem": str(e),
        }
    return {
        "switched_on": settings.enabled,
        "key": "set" if _key(service, settings) else "missing",
        "allow_from": list(settings.allow_from),
    }


#: A YAML comment: a ``#`` at the start of a line or after white space.
_COMMENT = re.compile(r"(^|\s)#", re.MULTILINE)


def switch(
    service: str | Service,
    *,
    on: bool,
    surface: str,
    interactive: Callable[[], bool] = lambda: sys.stdin.isatty(),
) -> dict[str, Any]:
    """Set ``enabled`` for ``service`` in the user's own file. The consent, written down.

    This is what editing :data:`CONFIG_SHOWN` by hand does, and nothing more: it changes
    ``enabled`` and leaves every other setting as it was. It works only from the user's
    own Python (``surface="python"``) or their own command line (``"cli"``), and there
    only in a terminal, so a program running the command without one (an agent's shell)
    is refused; over MCP or HTTP it is refused, since a caller there is not necessarily
    the person the file speaks for. A file with comments is refused rather than
    rewritten, because rewriting would lose them; the message says what to add by hand.
    A configuration that is a link is written through to the file it points at. The
    file is written whole or not at all, readable only by the user.

    The answer repeats where the text would go, the price and what is kept, and says
    what, if anything, still stops a text from being sent (a key, typically).
    """
    import tempfile

    import yaml

    service = _service(service)
    if surface not in LOCAL_SURFACES:
        raise OutsideRefused(
            f"{service.title} can be switched on or off only from your own command line "
            f"or Python, or by editing {CONFIG_SHOWN}"
        )
    if surface == "cli" and not interactive():
        raise OutsideRefused(
            f"switching {service.title} on or off is your decision, so it is done in your "
            f"own terminal, not by a program; or edit {CONFIG_SHOWN} yourself"
        )
    path = config_path()
    if path is None:
        raise OutsideRefused("this user has no home folder, so there is nowhere to write")
    path = os.path.realpath(path)
    by_hand = (
        f"set `enabled: {str(on).lower()}` under `outside: {service.name}:` in "
        f"{CONFIG_SHOWN} yourself"
    )
    data: Any = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            _refuse_if_not_the_users_own(os.fstat(f.fileno()))
            content = f.read()
        if _COMMENT.search(content):
            raise OutsideRefused(
                f"{CONFIG_SHOWN} has comments, which rewriting it would lose; {by_hand}"
            )
        _settings_for(service)  # refuses a file it could not read back
        data = yaml.safe_load(content) or {}
    if isinstance(data, dict) and data.get("outside") is None:
        data["outside"] = {}
    if not isinstance(data, dict) or not isinstance(data["outside"], dict):
        raise OutsideRefused(f"{CONFIG_SHOWN} has an unexpected shape; {by_hand}")
    entry = data["outside"].get(service.name) or {}
    data["outside"][service.name] = entry
    changed = entry.get("enabled", False) is not on
    entry["enabled"] = on
    if changed:
        folder = os.path.dirname(path)
        os.makedirs(folder, mode=0o700, exist_ok=True)
        fd, fresh = tempfile.mkstemp(dir=folder, prefix=".config.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                yaml.safe_dump(data, f, sort_keys=False)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(fresh, 0o600)
            os.replace(fresh, path)
        finally:
            if os.path.exists(fresh):
                os.unlink(fresh)
    return {
        "service": service.name,
        "enabled": on,
        "changed": changed,
        "config": CONFIG_SHOWN,
        "host": service.host,
        "price": service.price,
        "keeps": service.keeps,
        "missing": missing_for(service, surface=surface) if on else [],
    }


# ------------------------------------------------------------------- the providers

#: Every outside service ductus can ask, one file each in :mod:`ductus.services`.
#: Separate from ``DETECTORS`` so that code which runs "all the detectors" can never
#: include one.
SERVICES: dict[str, Service] = {s.name: s for s in PROVIDED}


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
    """The key: the one in the user's file, or failing that the environment's.

    The file wins because it is deliberate. A variable may have been set by a project the
    user only happens to be in, and would bill (and show the text to) that key's owner.
    """
    return (settings.api_key or os.environ.get(service.key_env) or "").strip() or None


def missing_for(service: str | Service, *, surface: str) -> list[str]:
    """What still stands between a call from ``surface`` and sending text. Empty: nothing.

    This is the whole permission rule. Naming the service is the caller's half and is
    already done by the time anything calls this; the rest is the user's.
    """
    service = _service(service)
    settings = _settings_for(service)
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
            f"there is no API key. Set `api_key` under `outside: {service.name}:` in "
            f"{CONFIG_SHOWN}, or {service.key_env} in the environment"
        )
    return missing


def _limits(service: Service, settings: _Settings) -> tuple[int, float]:
    return (
        settings.max_chars or service.max_chars,
        float(settings.timeout or service.timeout),
    )


def _unsendable(
    service: Service, text: str, max_chars: int, max_cost: float | None = None
) -> str:
    """Why this text would not be sent whatever the permissions, or an empty string."""
    if max_cost is not None and service.cost_usd(text) > max_cost:
        return (
            f"its estimated cost, ${service.cost_usd(text):.2f}, is over the budget of "
            f"${max_cost:.2f} (`max_cost_usd` under `outside: {service.name}:` in "
            f"{CONFIG_SHOWN})"
        )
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


def _request_for(service: Service, text: str, settings: _Settings) -> Request:
    """The request that carries ``text``, with the user's options set in its body.

    Only fields the service declares can be set (checked when the file is read), so an
    option can choose a model and nothing else.
    """
    request = service.request(text)
    if not settings.options:
        return request
    return replace(request, body={**(request.body or {}), **dict(settings.options)})


def preview(service: str | Service, text: str, *, surface: str | None = None) -> dict:
    """Exactly what would be sent, to where, and the estimated cost. Sends nothing.

    ``missing`` lists what still stops it: permission, a key, or the size of the text.
    The request is built by the function the real call uses.

    >>> p = preview("pangram", "word " * 120)
    >>> p["sent"], p["url"], p["estimated_cost_usd"]
    (False, 'https://text.external-api.pangram.com/task', 0.1)
    """
    service = _service(service)
    settings = _settings_for(service)
    max_chars, timeout = _limits(service, settings)
    missing = missing_for(service, surface=surface or current_surface())
    if why := _unsendable(service, text, max_chars, settings.max_cost_usd):
        missing.append(why)
    placeholder = f"<your key, from the configuration or {service.key_env}>"
    request = service.auth(_request_for(service, text, settings), placeholder)
    return {
        "service": service.name,
        "sent": False,
        "would_be_sent": not missing,
        "missing": missing,
        "method": request.method,
        "url": request.url,
        "headers": {"content-type": "application/json", **request.headers},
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


def http_transport(request: Request, timeout: float) -> Any:
    """Make one HTTPS request with the standard library and return the parsed JSON.

    The default for ``transport=``. ``timeout`` bounds the whole exchange, looking up the
    name included, and nothing is sent once it has passed. See :mod:`ductus.wire`.
    """
    from ductus.wire import exchange  # an HTTP client, so only when one is needed

    return exchange(request, timeout)


def _too_slow(timeout: float) -> str:
    return f"no answer within {timeout:.0f} seconds"


def _ask(
    service: Service,
    text: str,
    *,
    key: str,
    settings: _Settings,
    timeout: float,
    transport: Callable[[Request, float], Any],
    clock: Callable[[], float],
    sleep: Callable[[float], None],
    note_left: Callable[[str], None],
) -> tuple[dict[str, Any], list[tuple[int, int, Passage]], Answer]:
    """One question: what to disclose, the passages placed in ``text``, and the answer.

    ``note_left`` is told whether the text has left, as :class:`Request` describes. Only
    the first request carries it.

    Everything that reads the answer happens in here, so that whatever is wrong with it
    comes out as a :class:`ServiceFailed`.
    """
    deadline = clock() + timeout

    def call(request: Request) -> Any:
        left = deadline - clock()
        if left <= 0:
            raise ServiceFailed(_too_slow(timeout))
        return transport(service.auth(request, key), left)

    def wait(seconds: float) -> None:
        sleep(max(0.0, min(seconds, deadline - clock())))

    try:
        asking = replace(_request_for(service, text, settings), note_left=note_left)
        note_left("maybe")  # unless the transport knows better
        first = call(asking)
        note_left("yes")
        answer = service.read(first, call, wait)
        found = [(_place(text, p), p) for p in answer.passages]
        placed = [(at[0], at[1], p) for at, p in found if at]
        said: dict[str, int] = {}
        for _, _, p in placed:
            said[p.said] = said.get(p.said, 0) + 1
        learned = {
            "status": "answered",
            "version": re.sub(r"[^\w.-]", "", str(answer.version))[:20],
            # Adapters already keep to a fixed vocabulary; no digit gets through here
            # either, so no number can reach a report by this road.
            "document_said": re.sub(r"[^A-Za-z ,-]", "", str(answer.document))[:60],
            "said": said,
            "left_out": len(found) - len(placed) + answer.unread,
        }
        return learned, placed, answer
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
    where they are real offsets and land on the very words it quoted. Otherwise the words
    are searched for, whatever the white space between them, and must occur exactly once.

    >>> p = Passage("two three", 0, 9, "AI", "machine", "strong")
    >>> _place("one two  three", p)
    (4, 14)
    >>> _place("two three, two three, two", replace(p, start=5)) is None
    True
    """
    quote, start, end = passage.quote, passage.start, passage.end
    if not isinstance(quote, str) or not isinstance(passage.said, str):
        return None
    if passage.direction not in DIRECTIONS or passage.band not in _BAND_ORDER:
        return None
    offsets = type(start) is int and type(end) is int and 0 <= start < end <= len(text)
    if offsets and text[start:end] == quote:
        return start, end
    pattern = r"\s+".join(map(re.escape, quote.split()))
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

    One signal at most: a service's passages may overlap, and adding them up would count
    a single opinion as several pieces of evidence. So the span is cut wherever a passage
    starts or ends, and each piece counts once, for the direction it was given. A piece
    given two directions counts for neither.

    The direction reported covers more than half of what was labelled here, and at least
    half of the span, in the weakest band it was given. The signal is anchored to its
    longest unbroken stretch, so it never quotes words the service said something else
    about.
    """
    here = [
        (max(start, span.start), min(end, span.end), p)
        for start, end, p in placed
        if start < span.end and end > span.start
    ]
    cuts = sorted({at for start, end, _ in here for at in (start, end)})
    labelled = 0
    cover: dict[str, int] = {}
    runs: dict[str, list[tuple[int, int]]] = {}
    for start, end in pairwise(cuts):
        given = {p.direction for s, e, p in here if s <= start and end <= e}
        labelled += (end - start) if given else 0
        if len(given) != 1:
            continue
        [direction] = given
        cover[direction] = cover.get(direction, 0) + end - start
        found = runs.setdefault(direction, [])
        if found and not text[found[-1][1] : start].strip():
            found[-1] = (found[-1][0], end)  # nothing but white space in between
        else:
            found.append((start, end))
    if not cover:
        return None
    direction, n = max(cover.items(), key=lambda kv: kv[1])
    if 2 * n <= labelled or 2 * n < span.length:
        return None
    mine = [h for h in here if h[2].direction == direction]
    band = min((p.band for _, _, p in mine), key=_BAND_ORDER.index)
    weight = WEIGHTS.get((direction, band))
    if weight is None:
        return None
    start, end = max(runs[direction], key=lambda run: run[1] - run[0])
    said = next(p.said for s, e, p in mine if s < end and e > start)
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
    does, and it is read again just before each text is sent, so switching the service
    off also stops a detector that already exists.

    Each text is sent once, however many spans are asked about and in whatever order. A
    service that fails yields no signals and never raises, so the rest of the reading
    stands. ``detector.disclosure(text)`` says what was sent and what came of it, and
    :func:`ductus.gauge` puts that in ``report.meta["outside"]``; its ``text_left`` is
    ``yes``, ``no``, or ``maybe`` when the connection broke while the text was going out.

    ``transport(request, timeout)`` returns the parsed JSON (default
    :func:`http_transport`).
    """
    service = _service(service)
    made_for = current_surface()
    lock = threading.Lock()
    asked: dict[
        bytes, tuple[dict[str, Any], list[tuple[int, int, Passage]], Answer | None]
    ] = {}

    def refuse_unless_allowed() -> _Settings:
        for surface in dict.fromkeys((made_for, current_surface())):
            if missing := missing_for(service, surface=surface):
                raise OutsideRefused(
                    f"nothing was sent to {service.title}: "
                    + "; and ".join(missing)
                    + "."
                )
        return _settings_for(service)

    def ask(text: str, key_of: bytes) -> None:
        settings = refuse_unless_allowed()
        max_chars, timeout = _limits(service, settings)
        why = _unsendable(service, text, max_chars, settings.max_cost_usd)
        facts: dict[str, Any] = {
            "service": service.name,
            "title": service.title,
            "host": service.host,
            "status": "not-sent",
            "why": why or "it was interrupted before it answered",
            "text_left": "no",
            "n_chars": len(text),
            "n_words": _words(text),
            "estimated_cost_usd": 0.0,
            "keeps": service.keeps,
            "version": "",
            "document_said": "",
            "said": {},
            "left_out": 0,
            "in_document_verdict": False,
        }
        cost = service.cost_usd(text)

        def note_left(left: str) -> None:
            facts.update(
                text_left=left,
                status="not-sent" if left == "no" else "failed",
                estimated_cost_usd=0.0 if left == "no" else cost,
            )

        # Kept before anything is sent and changed as it goes, so that an interruption
        # finds the truth here, and asking again does not send the text again.
        asked[key_of] = (facts, [], None)
        if why:
            return
        with saying_it_was_sent([facts]):
            try:
                learned, placed, answer = _ask(
                    service,
                    text,
                    key=_key(service, settings) or "",
                    settings=settings,
                    timeout=timeout,
                    transport=transport or http_transport,
                    clock=clock,
                    sleep=sleep,
                    note_left=note_left,
                )
            except ServiceFailed as e:
                facts["why"] = str(e)
            else:
                facts.update(learned, why="")
                asked[key_of] = (facts, placed, answer)

    def ask_once(
        text: str,
    ) -> tuple[dict[str, Any], list[tuple[int, int, Passage]], Answer | None]:
        key_of = hashlib.sha256(text.encode("utf-8", "surrogatepass")).digest()
        with lock:
            if key_of not in asked:
                ask(text, key_of)
            return asked[key_of]

    refuse_unless_allowed()

    def detector(text: str, span: Span) -> Iterator[Signal]:
        facts, placed, _ = ask_once(text)
        found = _signal(
            text, span, service=service, version=facts["version"], placed=placed
        )
        if found:
            yield found

    detector.__name__ = service.name
    detector.__doc__ = f"Labels from {service.title}, an outside service."
    detector.service = service.name  # type: ignore[attr-defined]
    detector.disclosure = lambda text: ask_once(text)[0]  # type: ignore[attr-defined]
    detector.answer = lambda text: ask_once(text)[2]  # type: ignore[attr-defined]
    return detector


def consult(
    service: str | Service,
    text: str,
    *,
    transport: Callable[[Request, float], Any] | None = None,
) -> tuple[Answer | None, dict[str, Any]]:
    """Ask ``service`` about ``text`` and return its :class:`Answer` and the disclosure.

    The escape hatch, for Python callers only: ``answer.raw`` is the service's answer as
    it came, probabilities included, for whoever needs what ductus does not read. It goes
    to the caller and nowhere else: no report, renderer or surface reads it, so it never
    becomes one of ductus's findings. ``answer`` is ``None`` when nothing usable came
    back, and the disclosure says why, and whether the text left.

    The permission is the same as for :func:`ductus.gauge`: the service must be switched
    on in the user's own file, and this call names it.
    """
    detector = outside_detector(service, transport=transport)
    return detector.answer(text), detector.disclosure(text)
