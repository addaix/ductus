"""Outside services: who may send text, what is said about it, and what happens on failure.

Nothing here touches a network, a real configuration file or a real key. The transport is
replaced for every test, and what it was asked to send is recorded, so "refused" always
means *nothing reached the transport*, not merely "an error was raised". The matrix is
driven through the real surfaces (the CLI entry point, an MCP client, an HTTP client),
because a rule that holds only in the function that states it protects nobody.
"""

import asyncio
import contextlib
import email.message
import io
import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import replace

import pytest

import ductus
from ductus import outside
from ductus.detect import DEFAULT_DETECTORS, DETECTORS
from ductus.outside import (
    CONFIG_SHOWN,
    SERVICES,
    Answer,
    OutsideRefused,
    Passage,
    Request,
    Service,
    ServiceFailed,
    outside_detector,
    preview,
)

REAL_TRANSPORT = outside.http_transport
KEY = "made-up-for-these-tests"
SCORE = 0.8731942

FIRST = (
    "The ferry to the island leaves at seven, and the man who sells the tickets has a "
    "dog that sleeps across the doorway, so everyone steps over it with their bags."
)
SECOND = (
    "In conclusion, a robust framework can empower stakeholders to delve into a rich "
    "tapestry of opportunities, fostering innovation and unlocking seamless growth."
)
TEXT = f"{FIRST}\n\n{SECOND}"


def window(quote, *, label="AI-Generated", confidence="High", text=TEXT, start=None):
    start = text.find(quote) if start is None else start
    return {
        "text": quote,
        "label": label,
        "confidence": confidence,
        "ai_assistance_score": SCORE,
        "start_index": start,
        "end_index": start + len(quote),
        "class_probabilities": {"ai": SCORE},
    }


def success(*windows, **more):
    return {
        "stage": "STAGE_SUCCESS",
        "version": "4.1",
        "fraction_ai": SCORE,
        "windows": list(windows),
        **more,
    }


HUMAN_THEN_MACHINE = success(window(FIRST, label="Human Written"), window(SECOND))


class FakePangram:
    """Records every request; answers the task, then each of ``results`` in turn."""

    def __init__(self, *results):
        self.results = list(results) or [HUMAN_THEN_MACHINE]
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        if request.method == "POST":
            return {"task_id": "task-1"}
        result = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if isinstance(result, Exception):
            raise result
        return result

    @property
    def texts(self):
        return [r.body["text"] for r in self.requests if r.body]


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    """An isolated configuration file; call it to write one. No key in the environment."""
    path = tmp_path / "config.yaml"
    monkeypatch.setattr(outside, "config_path", lambda: str(path))
    monkeypatch.delenv("PANGRAM_API_KEY", raising=False)

    def write(content):
        text = content if isinstance(content, str) else json.dumps(content)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o600)  # whatever the umask of the machine running this
        return path

    return write


@pytest.fixture(autouse=True)
def service(monkeypatch):
    """The only transport any test can reach by default."""
    fake = FakePangram()
    monkeypatch.setattr(outside, "http_transport", fake)
    return fake


@pytest.fixture
def allowed(config, monkeypatch):
    config({"outside": {"pangram": {"enabled": True}}})
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)


def local_part(report):
    """A report's segments as the local detectors alone left them."""
    return [
        (s.span, [x for x in s.signals if x.detector != "pangram"])
        for s in report.segments
    ]


# ------------------------------------------------------------------------- the surfaces


def via_python(names):
    return ductus.gauge(TEXT, detectors=names)


def via_undeclared(names):
    """The verb called directly, as a hand-built server would."""
    from ductus.tools import gauge

    return gauge(TEXT, detectors=names)


def via_cli(names):
    from ductus.__main__ import main

    argv = ["ductus", "gauge", TEXT]
    if names is not None:
        argv += ["--detectors", ",".join(names)]
    with pytest.MonkeyPatch.context() as m:
        m.setattr(sys, "argv", argv)
        return main()


@pytest.fixture(scope="module")
def mcp_server():
    pytest.importorskip("py2mcp", reason="the [mcp] extra is not installed")
    pytest.importorskip("fastmcp", reason="the [mcp] extra is not installed")
    from ductus.mcp import mk_mcp

    return mk_mcp()


@pytest.fixture(scope="module")
def http_clients():
    pytest.importorskip("qh", reason="the [http] extra is not installed")
    from fastapi.testclient import TestClient

    from ductus.http import mk_app

    return [
        TestClient(mk_app(guard_host_paths=guard), raise_server_exceptions=False)
        for guard in (True, False)
    ]


def mcp_call(server, tool, args):
    from fastmcp import Client

    async def go():
        async with Client(server) as client:
            return (await client.call_tool(tool, args)).content[0].text

    return asyncio.run(go())


@pytest.fixture
def call(request):
    """``call(surface, names)``: run gauge through that surface, whatever it raises."""

    def go(surface, names):
        if surface == "mcp":
            server = request.getfixturevalue("mcp_server")
            args = {"source": TEXT} | ({"detectors": names} if names else {})
            return mcp_call(server, "gauge", args)
        if surface.startswith("http"):
            client = request.getfixturevalue("http_clients")[surface == "http-unguarded"]
            args = {"source": TEXT} | ({"detectors": names} if names else {})
            return client.post("/gauge", json=args)
        fn = {
            "python": via_python,
            "cli": via_cli,
            "undeclared": via_undeclared,
        }[surface]
        return fn(names)

    return go


# --------------------------------------------------------------------------- the matrix

#: surface -> the ``allow_from`` entry it needs; ``None`` needs none, ``False`` never may.
SURFACES = {
    "python": None,
    "cli": None,
    "mcp": "mcp",
    "http": "http",
    "http-unguarded": "http",
    "undeclared": False,
}
#: What a caller may ask for, and whether that names the service.
ASKED = {
    "nothing": (None, False),
    "default": (["default"], False),
    "every local one": (["tells", "forensic", "rhetoric", "rhythm"], False),
    "all": (["all"], False),
    "*": (["*"], False),
    "by name": (["default", "pangram"], True),
}


@pytest.mark.parametrize("allow_from", [[], ["mcp"], ["http"], ["mcp", "http"]], ids=str)
@pytest.mark.parametrize("enabled", [None, False, True], ids=lambda e: f"enabled={e}")
@pytest.mark.parametrize("asked", ASKED)
@pytest.mark.parametrize("surface", SURFACES)
def test_every_cell_of_the_matrix(
    surface, asked, enabled, allow_from, call, config, service, monkeypatch
):
    """Text leaves only when named AND switched on AND allowed from there."""
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)  # present throughout: it is not consent
    settings = {"allow_from": allow_from} | (
        {} if enabled is None else {"enabled": enabled}
    )
    config({"outside": {"pangram": settings}})
    names, named = ASKED[asked]
    needs = SURFACES[surface]
    may = needs is None or (needs is not False and needs in allow_from)

    with contextlib.suppress(Exception, SystemExit):  # how it refuses is tested below
        call(surface, names)

    assert service.texts == ([TEXT] if named and enabled is True and may else [])


@pytest.mark.parametrize("surface", ["python", "cli", "mcp", "http", "undeclared"])
def test_no_configuration_file_means_off(surface, call, service, monkeypatch):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    with contextlib.suppress(Exception, SystemExit):
        call(surface, ["pangram"])
    assert service.requests == []


def test_running_the_whole_registry_sends_nothing(allowed, service):
    """``list(DETECTORS)`` is how "all of them" is written in code."""
    assert "pangram" not in DETECTORS
    assert "pangram" not in DEFAULT_DETECTORS
    assert "pangram" not in ductus.tools.detectors()
    ductus.gauge(TEXT)
    assert service.requests == []


def test_no_environment_variable_can_switch_it_on(tmp_path, monkeypatch):
    """Nor move the configuration file to one that does."""
    monkeypatch.undo()  # the real config_path, which is what is under test
    before = outside.config_path()
    for name in (
        "HOME",
        "XDG_CONFIG_HOME",
        "DUCTUS_CONFIG",
        "DUCTUS_HOME",
        "USERPROFILE",
    ):
        monkeypatch.setenv(name, str(tmp_path))
    if sys.platform != "win32":
        assert outside.config_path() == before
    assert "environ" not in str(outside._settings_for.__code__.co_names)


@pytest.mark.parametrize("value", ["true", "yes", 1, "on", [True], {"mcp": True}])
def test_only_a_real_true_switches_it_on(value, config, service, monkeypatch):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config({"outside": {"pangram": {"enabled": value}}})
    with pytest.raises(OutsideRefused, match="enabled must be true or false"):
        ductus.gauge(TEXT, detectors=["pangram"])
    assert service.requests == []


@pytest.mark.parametrize("group", ["all", "*", "default"])
def test_a_wildcard_in_the_configuration_switches_nothing_on(
    group, config, service, monkeypatch
):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config({"outside": {group: {"enabled": True}}})
    with pytest.raises(OutsideRefused, match="not switched on"):
        ductus.gauge(TEXT, detectors=["pangram"])
    config({"outside": {"pangram": {"enabled": True, "allow_from": [group]}}})
    with pytest.raises(OutsideRefused, match="allow_from must be"):
        ductus.gauge(TEXT, detectors=["pangram"])
    assert service.requests == []


# ----------------------------------------------------------------- how a refusal reads


def test_a_refusal_says_every_step_that_is_missing(service):
    with pytest.raises(OutsideRefused) as e:
        ductus.gauge(TEXT, detectors=["pangram"])
    for needed in (
        "nothing was sent",
        "`enabled: true`",
        CONFIG_SHOWN,
        "PANGRAM_API_KEY",
    ):
        assert needed in str(e.value)


def test_the_refusal_reaches_each_surface(call, config, monkeypatch):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config({"outside": {"pangram": {"enabled": True}}})
    response = call("http", ["pangram"])
    assert response.status_code == 403
    assert "allow_from: [http]" in response.json()["detail"]
    with pytest.raises(Exception, match=r"allow_from: \[mcp\]"):
        call("mcp", ["pangram"])
    config({})
    with pytest.raises(SystemExit, match="enabled: true"):
        call("cli", ["pangram"])


@pytest.mark.parametrize("key", [None, "", "  "])
def test_no_key_means_nothing_is_sent(key, config, service, monkeypatch):
    config({"outside": {"pangram": {"enabled": True}}})
    if key is not None:
        monkeypatch.setenv("PANGRAM_API_KEY", key)
    with pytest.raises(OutsideRefused, match="no API key"):
        ductus.gauge(TEXT, detectors=["pangram"])
    assert service.requests == []


def test_a_broken_configuration_refuses_without_quoting_it(config, service):
    """A YAML error quotes the line it stopped at, which may be the one with the key."""
    config(f"outside:\n  pangram:\n    api_key: '{KEY}\n    enabled: true\n")
    with pytest.raises(OutsideRefused) as e:
        ductus.gauge(TEXT, detectors=["pangram"])
    assert KEY not in str(e.value)
    assert e.value.__suppress_context__
    config({"outside": {"pangram": {"enabled": True, KEY: 1}}})
    with pytest.raises(OutsideRefused) as e:
        ductus.gauge(TEXT, detectors=["pangram"])
    assert KEY not in str(e.value)
    assert service.requests == []


@pytest.mark.parametrize("content", ["[]", "just words", "outside: 3", "outside: [a]"])
def test_an_unexpected_shape_is_off_or_refused(content, config, service, monkeypatch):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config(content)
    with pytest.raises(OutsideRefused):
        ductus.gauge(TEXT, detectors=["pangram"])
    assert service.requests == []


# ------------------------------------------------------------------------------ the key


def test_the_key_in_the_file_wins_over_the_environment(config, service, monkeypatch):
    """A variable may come from a project the user is only visiting."""
    monkeypatch.setenv("PANGRAM_API_KEY", "somebody-elses")
    config({"outside": {"pangram": {"enabled": True, "api_key": "from-the-file"}}})
    ductus.gauge(TEXT, detectors=["pangram"])
    assert {r.headers["x-api-key"] for r in service.requests} == {"from-the-file"}
    service.requests.clear()
    config({"outside": {"pangram": {"enabled": True}}})
    ductus.gauge(TEXT, detectors=["pangram"])
    assert {r.headers["x-api-key"] for r in service.requests} == {"somebody-elses"}


@pytest.mark.parametrize(
    "outcome",
    [
        HUMAN_THEN_MACHINE,
        RuntimeError(f"bad header x-api-key: {KEY}"),
        ValueError(KEY),
        {"stage": KEY},
        {"stage": "STAGE_FAILED", "headline": KEY},
        success(version=KEY, windows=[window(SECOND, label=KEY)]),
    ],
    ids=["ok", "error", "value-error", "odd-stage", "failed", "echoed"],
)
def test_the_key_is_in_no_output(outcome, allowed, service, capfd, caplog, monkeypatch):
    service.results = [outcome]
    ticks = iter(range(0, 10_000, 7))
    monkeypatch.setattr(outside.time, "sleep", lambda s: None)
    detector = outside_detector(
        "pangram", clock=lambda: next(ticks), sleep=lambda s: None
    )
    report = ductus.gauge(TEXT, detectors=["tells", detector])
    said = [
        repr(report),
        ductus.to_json(report),
        ductus.to_markdown(report, text=TEXT),
        ductus.to_html(report, text=TEXT),
        repr(preview("pangram", TEXT)),
        repr(service.requests),
        caplog.text,
        *capfd.readouterr(),
    ]
    assert all(KEY not in s for s in said)


# --------------------------------------------------------------------------- the preview


def test_the_preview_is_the_real_request_and_sends_nothing(allowed, service):
    shown = preview("pangram", TEXT)
    assert shown["sent"] is False
    assert shown["would_be_sent"] is True
    assert service.requests == []

    ductus.gauge(TEXT, detectors=["pangram"])
    real = service.requests[0]
    assert (shown["method"], shown["url"], shown["body"]) == (
        real.method,
        real.url,
        real.body,
    )
    assert set(shown["headers"]) == {"content-type", *real.headers}
    json.dumps(shown)  # it is served over MCP and HTTP as it is


def test_the_preview_works_before_anything_is_switched_on(service):
    shown = preview("pangram", "word " * 250)
    assert shown["estimated_cost_usd"] == 0.15
    assert shown["would_be_sent"] is False
    assert len(shown["missing"]) == 2
    assert "stores submitted text" in shown["keeps"]
    assert service.requests == []


def test_the_preview_over_each_surface(
    allowed, service, mcp_server, http_clients, monkeypatch, capsys
):
    """It says what is missing *from here*, and previews without permission."""
    from ductus.__main__ import main

    args = {"source": TEXT, "service": "pangram"}
    over_mcp = json.loads(mcp_call(mcp_server, "would_send", args))
    over_http = http_clients[0].post("/would_send", json=args).json()
    assert "allow_from: [mcp]" in over_mcp["missing"][0]
    assert "allow_from: [http]" in over_http["missing"][0]
    monkeypatch.setattr(sys, "argv", ["ductus", "would-send", TEXT, "pangram"])
    main()
    assert "'would_be_sent': True" in capsys.readouterr().out
    assert service.requests == []


def test_previewing_an_unknown_service_names_the_known_ones():
    with pytest.raises(OutsideRefused, match="pangram"):
        preview("all", TEXT)


# ---------------------------------------------------------------- what the report says


def test_the_labels_become_ordinary_signals_on_the_right_segments(allowed):
    report = ductus.gauge(TEXT, detectors=["default", "pangram"])
    assert report.detectors == (*DEFAULT_DETECTORS, "pangram")
    ours = [
        [s for s in seg.signals if s.detector == "pangram"] for seg in report.segments
    ]
    assert [[s.direction for s in signals] for signals in ours] == [
        ["human"],
        ["machine"],
    ]
    signal = ours[1][0]
    assert signal.value == "AI-Generated"
    assert signal.span.quote == SECOND
    assert "Pangram 4.1, an outside service" in signal.note
    assert signal.span.level != "token"  # an opinion of a passage is not a quotation


def test_no_probability_comes_back_out(allowed):
    """Not the number, not a rounding of it, and not a percentage."""
    report = ductus.gauge(TEXT, detectors=["pangram"])
    page = ductus.to_html(report, text=TEXT)
    for text in (ductus.to_json(report), ductus.to_markdown(report, text=TEXT), page):
        assert str(SCORE)[:4] not in text
    in_our_words = repr(report.meta) + repr([(s.note, s.value) for s in report.signals])
    for trace in ("robabilit", "%", "87"):
        assert trace not in in_our_words


def test_weights_stay_under_the_ceiling_and_false_accusation_costs_more():
    from ductus.curvature import BANDS

    ceiling = max(weight for _, weight in BANDS)
    assert max(outside.WEIGHTS.values()) <= ceiling
    assert outside.WEIGHTS["machine", "moderate"] < outside.WEIGHTS["human", "moderate"]
    assert not any(band == "weak" for _, band in outside.WEIGHTS)


@pytest.mark.parametrize("render", [ductus.to_markdown, ductus.to_html])
def test_the_report_says_the_text_left(render, allowed, service):
    sent = render(ductus.gauge(TEXT, detectors=["pangram"]), text=TEXT)
    for fact in (
        "The text left this machine.",
        "Pangram 4.1",
        "text.external-api.pangram.com",
        "$0.05",
        "stores submitted text",
        "do not cover them",
    ):
        assert fact in sent
    service.results = [ServiceFailed("it answered HTTP 500")]
    failed = render(ductus.gauge(TEXT, detectors=["pangram"]), text=TEXT)
    assert "The text left this machine." in failed
    assert "it answered HTTP 500" in failed
    assert "Outside services" not in render(ductus.gauge(TEXT), text=TEXT)


def test_the_summary_line_of_a_written_report_says_so_too(allowed, tmp_path):
    with outside.calling_from("cli"):
        line = ductus.tools.gauge(
            TEXT, detectors="tells,pangram", out=str(tmp_path / "r.md")
        )
    assert "the text was sent to Pangram (answered), which is not part of that" in line


def test_a_multi_reader_report_keeps_the_disclosure(allowed):
    """``meta`` has two owners; one must not overwrite the other."""
    judgments = [[{"quote": "delve", "direction": "machine"}]] * 2
    with outside.calling_from("cli"):
        out = ductus.tools.gauge(
            TEXT, detectors="pangram", judgments=judgments, format="json"
        )
    assert set(json.loads(out)["meta"]) == {"outside", "readers"}


# ------------------------------------------------------------------ one text, one request


@pytest.mark.parametrize("segmenter", ["paragraph", "sentence", "document"])
def test_the_text_is_sent_once_however_many_segments(segmenter, allowed, service):
    ductus.gauge(TEXT, segmenter=segmenter, detectors=["pangram", "default", "pangram"])
    assert service.texts == [TEXT]


def test_a_failure_is_not_retried_for_every_segment(allowed, service):
    service.results = [ServiceFailed("no")]
    ductus.gauge(TEXT, segmenter="sentence", detectors=["pangram"])
    assert len(service.texts) == 1


# ------------------------------------------------------------------------------- failure


@pytest.mark.parametrize(
    "outcome, why",
    [
        (ServiceFailed("it answered HTTP 500"), "it answered HTTP 500"),
        (RuntimeError("secret detail"), "RuntimeError"),
        ({"stage": "STAGE_FAILED"}, "could not analyse"),
        ({}, "KeyError"),
        (None, "TypeError"),
        ([1, 2], "TypeError"),
        ({"stage": "STAGE_SUCCESS"}, "KeyError"),
        (success("not a window"), "AttributeError"),
        (success(window(SECOND) | {"label": ["AI-Generated"]}), "TypeError"),
    ],
    ids=lambda x: type(x).__name__ if not isinstance(x, str) else "",
)
def test_a_failed_service_leaves_the_local_reading_intact(outcome, why, allowed, service):
    service.results = [outcome]
    alone = ductus.gauge(TEXT)
    report = ductus.gauge(TEXT, detectors=["default", "pangram"])
    assert report.segments == alone.segments
    assert report.document == alone.document
    [facts] = report.meta["outside"]
    assert facts["status"] == "failed"
    assert facts["text_left_this_machine"] is True
    assert why in facts["why"]
    assert "secret detail" not in facts["why"]


def test_a_bad_task_id_is_not_put_into_an_address(allowed, monkeypatch):
    seen = []

    def transport(request, timeout):
        seen.append(request.url)
        return {"task_id": "../../elsewhere?x="}

    monkeypatch.setattr(outside, "http_transport", transport)
    report = ductus.gauge(TEXT, detectors=["pangram"])
    assert report.meta["outside"][0]["status"] == "failed"
    assert len(seen) == 1


def test_the_whole_exchange_has_one_time_limit(config, service, monkeypatch):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config({"outside": {"pangram": {"enabled": True, "timeout": 5}}})
    service.results = [{"stage": "STAGE_PREPROCESSING"}]
    now = [0.0]

    def sleep(seconds):
        now[0] += seconds

    detector = outside_detector("pangram", clock=lambda: now[0], sleep=sleep)
    report = ductus.gauge(TEXT, detectors=["default", detector])
    assert report.meta["outside"][0]["why"] == "no answer within 5 seconds"
    assert now[0] == 5
    assert local_part(report) == local_part(ductus.gauge(TEXT))


def test_polling_waits_for_the_answer(allowed, service):
    service.results = [{"stage": "STAGE_PREPROCESSING"}] * 3 + [HUMAN_THEN_MACHINE]
    detector = outside_detector("pangram", sleep=lambda s: None)
    report = ductus.gauge(TEXT, detectors=[detector])
    assert report.meta["outside"][0]["status"] == "answered"
    assert len(service.requests) == 5


@pytest.mark.parametrize(
    "text, limit, why",
    [
        (TEXT, 100, "the limit is 100"),
        ("Sent it Friday. Two sites, not five.", 20_000, "needs at least 50"),
        ("", 20_000, "needs at least 50"),
    ],
)
def test_a_text_of_the_wrong_size_is_not_sent(
    text, limit, why, config, service, monkeypatch
):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config({"outside": {"pangram": {"enabled": True, "max_chars": limit}}})
    report = ductus.gauge(text, detectors=["default", "pangram"])
    [facts] = report.meta["outside"]
    assert (facts["status"], facts["text_left_this_machine"]) == ("not-sent", False)
    assert why in facts["why"]
    assert service.requests == []
    assert "Nothing was sent to Pangram" in ductus.to_markdown(report, text=text)
    assert any(why in m for m in preview("pangram", text)["missing"])


def test_segments_without_a_report_warn_about_a_failure(allowed, service):
    service.results = [ServiceFailed("it answered HTTP 500")]
    with pytest.warns(UserWarning, match="nothing from Pangram.*HTTP 500"):
        list(ductus.iter_segments(TEXT, detectors=["pangram"]))


# ----------------------------------------------------------------------------- anchoring


def test_offsets_are_believed_only_where_the_words_are(allowed, service):
    """The service may tidy the text first, so its offsets can point elsewhere."""
    spaced = FIRST + "\n\n\n\n" + SECOND.replace("robust framework", "robust  framework")
    service.results = [success(window(SECOND, start=3))]
    report = ductus.gauge(spaced, detectors=["pangram"])
    [signal] = report.signals
    assert signal.span.quote == spaced[spaced.index("In conclusion") :]


def test_what_cannot_be_placed_is_left_out_and_counted(allowed, service):
    service.results = [
        success(
            window(SECOND),
            window("words that are not in the text", start=0),
            window(FIRST, label="Something New"),
            window(FIRST, confidence="Certain"),
        )
    ]
    report = ductus.gauge(TEXT, detectors=["pangram"])
    [facts] = report.meta["outside"]
    assert facts["left_out"] == 3
    assert facts["said"] == {"AI-Generated": 1}
    assert len(report.signals) == 1
    assert "with certainty: 3" in ductus.to_markdown(report, text=TEXT)


def test_overlapping_passages_are_one_opinion_in_its_weakest_band(allowed, service):
    half = SECOND[: len(SECOND) // 2]
    service.results = [success(window(SECOND, confidence="Medium"), window(half))]
    report = ductus.gauge(TEXT, detectors=["pangram"])
    [signal] = report.signals
    assert signal.weight == outside.WEIGHTS["machine", "moderate"]


@pytest.mark.parametrize(
    "windows",
    [
        [window(SECOND, confidence="Low")],
        [window(SECOND), window(SECOND, label="Human Written")],
        [window(SECOND[:20])],
    ],
    ids=["low confidence", "evenly split", "covers little"],
)
def test_an_unclear_opinion_is_no_signal(windows, allowed, service):
    service.results = [success(*windows)]
    assert ductus.gauge(TEXT, detectors=["pangram"]).signals == ()


def test_assisted_is_not_an_accusation(allowed, service):
    service.results = [success(window(SECOND, label="AI-Assisted"))]
    report = ductus.gauge(TEXT, detectors=["pangram"])
    assert [s.direction for s in report.signals] == ["neutral"]
    assert report.segments[1].lean == 0


# --------------------------------------------------------- after the text has been sent


def test_everything_local_runs_before_anything_is_sent(allowed, service, tmp_path):
    """An error that could have come first must not cost the user a request."""

    def broken(text, span):
        raise RuntimeError("a local detector broke")

    def bad_score(signals, *, n_chars):
        raise ZeroDivisionError

    for order in (["pangram", broken], [broken, "pangram"]):
        with pytest.raises(RuntimeError, match="a local detector broke"):
            ductus.gauge(TEXT, detectors=order)
        with pytest.raises(RuntimeError, match="a local detector broke"):
            list(ductus.iter_segments(TEXT, detectors=order))
    with pytest.raises(ZeroDivisionError):
        ductus.gauge(TEXT, detectors=["pangram"], aggregate=bad_score)
    with pytest.raises(UnicodeEncodeError):
        ductus.gauge(TEXT + " \ud800", detectors=["pangram"])
    with outside.calling_from("cli"):
        with pytest.raises(FileNotFoundError):
            ductus.tools.gauge(
                TEXT, detectors="pangram", out=str(tmp_path / "missing" / "r.md")
            )
        with pytest.raises(ValueError, match="baseline must be"):
            ductus.tools.gauge(
                TEXT, detectors="pangram", judgments=["[]", "[]"], baseline="junk"
            )
    assert service.requests == []


def test_checking_the_output_leaves_nothing_behind(tmp_path):
    out = tmp_path / "r.md"
    with pytest.raises(KeyError):
        ductus.tools.gauge(TEXT, detectors="no-such-detector", out=str(out))
    assert not out.exists()
    out.write_text("an earlier report")
    with pytest.raises(KeyError):
        ductus.tools.gauge(TEXT, detectors="no-such-detector", out=str(out))
    assert out.read_text() == "an earlier report"


def test_an_error_after_sending_says_the_text_was_sent(allowed, service, monkeypatch):
    from ductus import tools
    from ductus.outside import SentThenFailed

    def breaks_on_a_service(signals, *, n_chars):
        if any(s.detector == "pangram" for s in signals):
            raise ZeroDivisionError("too late")
        return 0.0, 0.0, "no-evidence"

    already = "already sent to Pangram at text.external-api.pangram.com .*too late"
    with pytest.raises(SentThenFailed, match=already) as e:
        ductus.gauge(TEXT, detectors=["pangram"], aggregate=breaks_on_a_service)
    assert e.value.outside[0]["estimated_cost_usd"] == 0.05
    assert isinstance(e.value.__cause__, ZeroDivisionError)

    def full_disk(*args, **kwargs):
        raise OSError("too late")

    monkeypatch.setattr(tools, "to_markdown", full_disk)
    with outside.calling_from("cli"):
        with pytest.raises(SentThenFailed, match=already):
            tools.gauge(TEXT, detectors="pangram")
        with pytest.raises(OSError, match="^too late$"):
            tools.gauge(TEXT)  # nothing was sent, so nothing to add


def test_that_error_reaches_the_command_line_and_http(call, config, monkeypatch):
    from ductus import tools

    def broken(*args, **kwargs):
        raise OSError("too late")

    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config({"outside": {"pangram": {"enabled": True, "allow_from": ["http"]}}})
    monkeypatch.setattr(tools, "to_markdown", broken)
    with pytest.raises(SystemExit, match="already sent to Pangram"):
        call("cli", ["pangram"])
    response = call("http", ["pangram"])
    assert response.status_code == 500
    assert "already sent to Pangram" in response.json()["detail"]


# --------------------------------------------------- malformed offsets and mixed labels


@pytest.mark.parametrize(
    "offsets",
    [
        {"start_index": None, "end_index": None},
        {"end_index": None},
        {"start_index": -len(SECOND)},
        {"start_index": "161"},
        {"start_index": 161.0},
        {"start_index": True},
        {"start_index": 300, "end_index": 200},
        {"end_index": 10**9},
    ],
    ids=str,
)
def test_bad_offsets_fall_back_to_the_words(offsets, allowed, service):
    service.results = [success(window(SECOND) | offsets)]
    report = ductus.gauge(TEXT, detectors=["pangram"])
    [signal] = report.signals
    assert (signal.span.start, signal.span.end) == (TEXT.index(SECOND), len(TEXT))
    assert report.meta["outside"][0]["left_out"] == 0


@pytest.mark.parametrize("offset", [None, -5, 0])
def test_a_window_over_the_whole_text_needs_no_offsets(offset, allowed, service):
    service.results = [success(window(TEXT) | {"start_index": offset, "end_index": None})]
    report = ductus.gauge(TEXT, detectors=["pangram"])
    assert [s.span.quote for s in report.signals] == [FIRST, SECOND]


@pytest.mark.parametrize("quote", [None, "", 7, ["a"]], ids=str)
def test_a_window_without_words_is_left_out(quote, allowed, service):
    service.results = [success(window(SECOND), window(FIRST) | {"text": quote})]
    report = ductus.gauge(TEXT, detectors=["default", "pangram"])
    [facts] = report.meta["outside"]
    assert (facts["status"], facts["left_out"]) == ("answered", 1)


def test_a_signal_never_quotes_what_was_labelled_otherwise(allowed, service):
    """Machine, human, machine: the ends are not one stretch around the middle."""
    text = " ".join(f"word{i}" for i in range(60))
    a, b = text[:180], text[-150:]
    middle = text[180:-150]
    service.results = [
        success(
            window(a, text=text),
            window(middle, label="Human Written", text=text),
            window(b, text=text),
        )
    ]
    [signal] = ductus.gauge(text, detectors=["pangram"]).signals
    assert signal.direction == "machine"
    assert signal.span.quote == a


def test_the_same_passage_twice_covers_it_once(allowed, service):
    """150 of 409 characters, said twice, is not most of the segment."""
    text = " ".join(f"word{i}" for i in range(60))
    twice = window(text[:150], text=text)
    service.results = [success(twice, twice)]
    assert ductus.gauge(text, detectors=["pangram"]).signals == ()


def test_adjoining_passages_are_one_stretch(allowed, service):
    cut = SECOND.index("fostering")
    parts = [SECOND[:cut].strip(), SECOND[cut:]]
    service.results = [success(*map(window, parts))]
    [signal] = ductus.gauge(TEXT, detectors=["pangram"]).signals
    assert signal.span.quote == SECOND


# ----------------------------------------------------------------- the document verdict


@pytest.mark.parametrize("label", ["AI-Generated", "Human Written", "AI-Assisted"])
@pytest.mark.parametrize("segmenter", ["paragraph", "sentence", "document"])
def test_a_service_never_counts_in_the_document_verdict(
    segmenter, label, allowed, service
):
    """One label over a whole text would decide it alone."""
    for text in (TEXT, "\n\n".join(f"{FIRST} Item {i}." for i in range(8))):
        service.results = [success(window(text, label=label, text=text))]
        alone = ductus.gauge(text, segmenter=segmenter)
        report = ductus.gauge(text, segmenter=segmenter, detectors=["default", "pangram"])
        assert report.document == alone.document
        assert any(s.detector == "pangram" for s in report.signals)
        assert report.meta["outside"][0]["in_document_verdict"] is False


@pytest.mark.parametrize("render", [ductus.to_markdown, ductus.to_html])
def test_the_report_says_so_beside_the_verdict(render, allowed):
    page = render(ductus.gauge(TEXT, detectors=["default", "pangram"]), text=TEXT)
    said = page.index("Pangram is not part of this verdict.")
    assert said < page.index("Outside services")
    assert "'AI-Generated'" in page[said:].replace("&#x27;", "'")[:160]


def test_the_weights_beside_the_verdict_are_the_ones_behind_it(allowed):
    page = ductus.to_markdown(ductus.gauge(TEXT, detectors=["pangram"]), text=TEXT)
    assert "Weight by direction: ." in page


# --------------------------------------------------------- the configuration file itself


@pytest.mark.skipif(not hasattr(os, "getuid"), reason="POSIX ownership")
@pytest.mark.parametrize("mode", [0o620, 0o602, 0o666, 0o664])
def test_a_file_others_can_write_gives_no_permission(mode, config, service, monkeypatch):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config({"outside": {"pangram": {"enabled": True}}}).chmod(mode)
    with pytest.raises(OutsideRefused, match="chmod 600"):
        ductus.gauge(TEXT, detectors=["pangram"])
    assert service.requests == []


@pytest.mark.skipif(not hasattr(os, "getuid"), reason="POSIX ownership")
def test_a_file_of_somebody_elses_gives_no_permission(config, service, monkeypatch):
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    config({"outside": {"pangram": {"enabled": True}}})
    monkeypatch.setattr(os, "getuid", lambda: -7)
    with pytest.raises(OutsideRefused, match="another user"):
        ductus.gauge(TEXT, detectors=["pangram"])
    assert service.requests == []


@pytest.mark.parametrize(
    "content",
    [
        f'outside: {{pangram: {{enabled: true, api_key: !!int "{KEY}"}}}}',
        f'outside: {{pangram: {{enabled: true, api_key: !!timestamp "{KEY}"}}}}',
        "[" * 5000 + KEY,
    ],
    ids=["int", "timestamp", "nested"],
)
def test_no_way_of_failing_to_read_the_file_quotes_it(content, config, service):
    config(content)
    with pytest.raises(OutsideRefused, match="could not be read") as e:
        ductus.gauge(TEXT, detectors=["pangram"])
    assert KEY not in str(e.value)
    assert e.value.__suppress_context__


# ------------------------------------------------------- a service built around the core


def test_a_hand_built_mcp_tool_counts_as_mcp(mcp_server, allowed, service, config):
    """It wraps the core function and declares nothing, so the request gives it away."""
    from py2mcp import mk_mcp_server

    def check(text: str, detectors: list[str]) -> str:
        return ductus.to_json(ductus.gauge(text, detectors=detectors))

    args = {"text": TEXT, "detectors": ["pangram"]}
    with pytest.raises(Exception, match=r"allow_from: \[mcp\]"):
        mcp_call(mk_mcp_server([check]), "check", args)
    assert service.requests == []
    config({"outside": {"pangram": {"enabled": True, "allow_from": ["mcp"]}}})
    mcp_call(mk_mcp_server([check]), "check", args)
    assert service.texts == [TEXT]


def test_one_detector_keeps_its_answers_to_several_texts_apart(allowed, service):
    detector = outside_detector("pangram")
    other = TEXT + " And a last remark."
    for text in (TEXT, other, TEXT, other):
        detector.disclosure(text)
    assert service.texts == [TEXT, other]


# ------------------------------------------------------------------------- the transport


@pytest.fixture
def https(monkeypatch):
    """Answer urllib's HTTPS requests from a function, one layer above the socket."""
    import urllib.request
    import urllib.response

    seen = []

    def install(status=200, body=b"{}", headers=(), error=None):
        def https_open(self, request):
            seen.append(request)
            if error:
                raise error
            message = email.message.Message()
            for k, v in headers:
                message[k] = v
            response = urllib.response.addinfourl(
                io.BytesIO(body), message, request.full_url, status
            )
            response.msg = "invented"
            return response

        monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", https_open)
        return seen

    return install


ASK = Request("POST", "https://service.invalid/x", {"text": "é"}, {"x-api-key": KEY})


def test_the_transport_posts_json(https):
    seen = https(body=b'{"task_id": "t"}')
    assert REAL_TRANSPORT(ASK, 5) == {"task_id": "t"}
    assert json.loads(seen[0].data) == {"text": "é"}
    assert seen[0].get_header("X-api-key") == KEY


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_not_followed(status, https):
    """The key and the text would follow it to another host."""
    seen = https(status=status, headers=[("Location", "https://elsewhere.invalid/")])
    with pytest.raises(ServiceFailed, match=str(status)):
        REAL_TRANSPORT(ASK, 5)
    assert len(seen) == 1


@pytest.mark.parametrize("where", ["name lookup", "headers", "body"])
def test_the_time_limit_covers_the_whole_exchange(where, https, monkeypatch):
    """A socket's own timeout starts again with every byte, and skips the name lookup."""
    import socket
    import urllib.request

    released = threading.Event()

    def stall(*args, **kwargs):
        released.wait(5)
        raise OSError

    class Drip(io.BytesIO):
        def read(self, *args):
            released.wait(5)
            return b""

    https()
    if where == "name lookup":
        monkeypatch.undo()  # the real https_open, which looks the name up first
        monkeypatch.setattr(socket, "getaddrinfo", stall)
    elif where == "headers":
        monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", stall)
    else:
        monkeypatch.setattr(io, "BytesIO", Drip)
    started = time.monotonic()
    try:
        with pytest.raises(ServiceFailed, match="no answer within"):
            REAL_TRANSPORT(ASK, 0.2)
        assert time.monotonic() - started < 2
    finally:
        released.set()


def test_plain_http_is_refused():
    with pytest.raises(ServiceFailed, match="not https"):
        REAL_TRANSPORT(replace(ASK, url="http://service.invalid/x"), 5)


@pytest.mark.parametrize(
    "how, why",
    [
        ({"status": 401, "body": KEY.encode()}, "refused the API key"),
        ({"status": 429}, "too many requests"),
        ({"status": 500}, "HTTP 500"),
        ({"error": TimeoutError(KEY)}, "no answer within 5 seconds"),
        ({"error": ConnectionRefusedError(KEY)}, "could not be reached"),
    ],
    ids=["401", "429", "500", "timeout", "unreachable"],
)
def test_transport_failures_are_short_and_carry_nothing(how, why, https):
    https(**how)
    with pytest.raises(ServiceFailed, match=why) as e:
        REAL_TRANSPORT(ASK, 5)
    assert KEY not in str(e.value)
    assert e.value.__suppress_context__


def test_an_enormous_answer_is_abandoned(https, monkeypatch):
    monkeypatch.setattr(outside, "_MAX_ANSWER_BYTES", 1000)
    https(body=b"x" * 5000)
    with pytest.raises(ServiceFailed, match="too large"):
        REAL_TRANSPORT(ASK, 5)


# --------------------------------------------------------- a second service is this small


def sentence_service_request(text):
    return Request("POST", "https://sentences.invalid/predict", {"document": text})


def sentence_service_read(first, call, wait):
    """A service that answers at once, sentence by sentence, without offsets."""
    return Answer(
        tuple(
            Passage(s["sentence"], 0, 0, s["class"], s["class"], "strong")
            for s in first["sentences"]
        )
    )


SENTENCES = Service(
    name="sentences",
    title="Sentences",
    request=sentence_service_request,
    read=sentence_service_read,
    key_env="SENTENCES_API_KEY",
    key_header="authorization",
    cost_usd=lambda text: 0.01,
    price="invented",
    keeps="Sentences keeps nothing",
)


def test_a_second_service_is_a_record_and_two_small_functions(
    config, service, monkeypatch
):
    monkeypatch.setitem(SERVICES, "sentences", SENTENCES)
    monkeypatch.setenv("SENTENCES_API_KEY", KEY)
    config({"outside": {"pangram": {"enabled": True}}})
    with pytest.raises(OutsideRefused, match="Sentences is not switched on"):
        ductus.gauge(TEXT, detectors=["sentences"])

    config({"outside": {"sentences": {"enabled": True}}})
    answer = {"sentences": [{"sentence": SECOND, "class": "machine"}]}
    monkeypatch.setattr(outside, "http_transport", lambda request, timeout: answer)
    report = ductus.gauge(TEXT, detectors=["sentences"])
    assert [(s.detector, s.span.quote) for s in report.signals] == [("sentences", SECOND)]
    assert report.meta["outside"][0]["host"] == "sentences.invalid"


# ------------------------------------------------------------------------------- the core


def test_importing_ductus_loads_no_http_client():
    code = (
        "import sys; before = set(sys.modules); import ductus, ductus.tools; "
        "new = set(sys.modules) - before; "
        "assert not new & {'urllib.request', 'http.client', 'ssl', 'httpx'}, new"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
