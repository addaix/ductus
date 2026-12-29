"""The provider facade: GPTZero, Pangram's whole-text word, options, the escape hatch,
switching a service on, the side-by-side view, and the open classifier.

As in ``test_outside.py``, nothing touches a network, a real configuration file or a
real key. The answers below follow the shapes in each vendor's API reference (read
29 Dec 2026); their texts are invented. The probabilities in them are there to prove
that none of them comes back out.
"""

import json
import os

import pytest

import ductus
from ductus import classifier as classifier_module
from ductus import outside, tools
from ductus.outside import SERVICES, OutsideRefused, Request, consult, preview
from ductus.services import gptzero, pangram

KEY = "made-up-for-these-tests"
SCORE = 0.8731942

PLAIN = (
    "The ferry to the island leaves at seven, and the man who sells the tickets has a "
    "dog that sleeps across the doorway. Everyone steps over it with their bags."
)
SLICK = (
    "In conclusion, a robust framework can empower stakeholders to delve into a rich "
    "tapestry of opportunities. It fosters innovation and unlocks seamless growth."
)
TEXT = f"{PLAIN}\n\n{SLICK}"
PLAIN_SENTENCES = [
    (
        "The ferry to the island leaves at seven, and the man who sells the tickets "
        "has a dog that sleeps across the doorway."
    ),
    "Everyone steps over it with their bags.",
]
SLICK_SENTENCES = [
    (
        "In conclusion, a robust framework can empower stakeholders to delve into a "
        "rich tapestry of opportunities."
    ),
    "It fosters innovation and unlocks seamless growth.",
]


def gptzero_answer(predicted_class, confidence, highlighted, *, masked=()):
    """A ``/v2/predict/text`` answer for TEXT, highlighting the sentences given."""
    sentences = [
        {
            "sentence": s,
            "generated_prob": SCORE,
            "perplexity": 12,
            "class_probabilities": {"ai": SCORE, "human": 1 - SCORE, "paraphrased": 0},
            "highlight_sentence_for_ai": s in highlighted,
            "should_mask": s in masked,
        }
        for s in PLAIN_SENTENCES + SLICK_SENTENCES
    ]
    return {
        "version": "2026-10-07-base",
        "neatVersion": "4.1o",
        "scanId": None,
        "documents": [
            {
                "predicted_class": predicted_class,
                "confidence_category": confidence,
                "class_probabilities": {"ai": SCORE, "human": 0.1, "mixed": 0.02},
                "completely_generated_prob": SCORE,
                "document_classification": "MIXED",
                "result_message": "invented",
                "sentences": sentences,
                "paragraphs": [],
                "excluded_spans": [],
            }
        ],
    }


class Fake:
    """Records every request; answers GPTZero at once and Pangram by task."""

    def __init__(self, gptzero=None, pangram=None):
        self.gptzero = gptzero or gptzero_answer("mixed", "high", SLICK_SENTENCES)
        self.pangram = pangram or {
            "stage": "STAGE_SUCCESS",
            "version": "4.1",
            "prediction_short": "Mixed",
            "fraction_ai": SCORE,
            "windows": [
                {
                    "text": SLICK,
                    "label": "AI-Generated",
                    "confidence": "High",
                    "start_index": TEXT.index(SLICK),
                    "end_index": len(TEXT),
                    "ai_assistance_score": SCORE,
                }
            ],
        }
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        if "gptzero" in request.url:
            return self.gptzero
        return {"task_id": "task-1"} if request.method == "POST" else self.pangram

    def to(self, host):
        return [r for r in self.requests if host in r.url]


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    """An isolated configuration file; call it to write one. No key in the environment."""
    path = tmp_path / "config.yaml"
    monkeypatch.setattr(outside, "config_path", lambda: str(path))
    for s in SERVICES.values():
        monkeypatch.delenv(s.key_env, raising=False)

    def write(content):
        text = content if isinstance(content, str) else json.dumps(content)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o600)
        return path

    write.path = path
    return write


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(outside, "http_transport", f)
    return f


@pytest.fixture
def allowed(config, monkeypatch):
    config({"outside": {"gptzero": {"enabled": True}, "pangram": {"enabled": True}}})
    monkeypatch.setenv("GPTZERO_API_KEY", KEY)
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)


def cli():
    """As the ``ductus`` command calls a verb. A verb called bare is an undeclared surface."""
    return outside.calling_from("cli")


def own_python():
    """As the user's own Python calls a verb."""
    return outside.calling_from("python")


def signals_of(report, detector):
    return [(s.direction, s.span.quote) for s in report.signals if s.detector == detector]


# ----------------------------------------------------------------------------- gptzero


def test_gptzero_is_off_until_switched_on(fake):
    with pytest.raises(OutsideRefused, match="GPTZero is not switched on"):
        ductus.gauge(TEXT, detectors=["gptzero"])
    assert fake.requests == []


def test_gptzero_sends_the_text_once_with_its_key_in_its_header(allowed, fake):
    ductus.gauge(TEXT, detectors=["gptzero"], segmenter="sentence")
    [sent] = fake.to("gptzero")
    assert sent.url == "https://api.gptzero.me/v2/predict/text"
    assert sent.body == {"document": TEXT}
    assert sent.headers["x-api-key"] == KEY


def test_a_mixed_call_backs_only_the_highlighted_sentences(allowed):
    report = ductus.gauge(TEXT, detectors=["gptzero"], segmenter="sentence")
    assert signals_of(report, "gptzero") == [("machine", s) for s in SLICK_SENTENCES]
    [o] = report.meta["outside"]
    assert o["document_said"] == "mixed, high confidence"
    assert o["version"] == "4.1o"


def test_a_human_call_speaks_for_the_sentences_it_did_not_highlight(allowed, fake):
    fake.gptzero = gptzero_answer("human", "medium", [])
    report = ductus.gauge(TEXT, detectors=["gptzero"], segmenter="sentence")
    assert {d for d, _ in signals_of(report, "gptzero")} == {"human"}
    assert len(signals_of(report, "gptzero")) == 4


def test_a_highlight_under_a_human_call_says_nothing(allowed, fake):
    fake.gptzero = gptzero_answer("human", "high", SLICK_SENTENCES[:1])
    report = ductus.gauge(TEXT, detectors=["gptzero"], segmenter="sentence")
    assert ("machine", SLICK_SENTENCES[0]) not in signals_of(report, "gptzero")


@pytest.mark.parametrize("confidence", ["reject", "low", "something new"])
def test_too_uncertain_to_call_is_no_signal(confidence, allowed, fake):
    fake.gptzero = gptzero_answer("ai", confidence, SLICK_SENTENCES)
    report = ductus.gauge(TEXT, detectors=["gptzero"], segmenter="sentence")
    assert signals_of(report, "gptzero") == []


def test_a_sentence_it_did_not_read_is_not_read_here(allowed, fake):
    fake.gptzero = gptzero_answer(
        "ai", "high", SLICK_SENTENCES, masked=SLICK_SENTENCES[:1]
    )
    report = ductus.gauge(TEXT, detectors=["gptzero"], segmenter="sentence")
    assert signals_of(report, "gptzero") == [("machine", SLICK_SENTENCES[1])]


def test_an_answer_of_the_wrong_shape_fails_without_harm(allowed, fake):
    fake.gptzero = {"documents": []}
    report = ductus.gauge(TEXT, detectors=["default", "gptzero"])
    [o] = report.meta["outside"]
    assert o["status"] == "failed" and o["text_left"] == "yes"
    assert signals_of(report, "gptzero") == []


def test_no_probability_comes_back_out_of_gptzero(allowed):
    report = ductus.gauge(TEXT, detectors=["gptzero"], segmenter="sentence")
    for rendered in (ductus.to_json(report), ductus.to_markdown(report, text=TEXT)):
        assert str(SCORE) not in rendered and "87" not in rendered


# ------------------------------------------------------- pangram's word for the text


def test_pangrams_word_for_the_whole_text_is_shown_and_not_counted(allowed):
    report = ductus.gauge(TEXT, detectors=["default", "pangram"])
    [o] = report.meta["outside"]
    assert o["document_said"] == "Mixed"
    assert report.document == ductus.gauge(TEXT).document
    assert "called the whole text 'Mixed'" in ductus.to_markdown(report, text=TEXT)


# ----------------------------------------------------------------------------- options


def test_an_option_the_service_declares_is_set_in_the_request(config, fake, monkeypatch):
    config({"outside": {"pangram": {"enabled": True, "options": {"model": "pangram-5"}}}})
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    ductus.gauge(TEXT, detectors=["pangram"])
    assert fake.requests[0].body["model"] == "pangram-5"
    assert preview("pangram", TEXT)["body"]["model"] == "pangram-5"


@pytest.mark.parametrize(
    "options, says",
    [
        ({"public_dashboard_link": "true"}, "does not take"),
        ({"text": "something-else"}, "does not take"),
        ({"model": "https://elsewhere.invalid/x"}, "short plain words"),
        ({"model": 4}, "short plain words"),
    ],
)
def test_no_option_can_publish_redirect_or_replace_the_text(
    options, says, config, fake, monkeypatch
):
    config({"outside": {"pangram": {"enabled": True, "options": options}}})
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    with pytest.raises(OutsideRefused, match=says):
        ductus.gauge(TEXT, detectors=["pangram"])
    assert fake.requests == []


# ------------------------------------------------------------------------ escape hatch


def test_consult_returns_the_raw_answer_to_python_only(allowed):
    answer, facts = consult("pangram", TEXT)
    assert answer.raw["fraction_ai"] == SCORE
    assert answer.document == "Mixed"
    assert facts["text_left"] == "yes"
    report = ductus.gauge(TEXT, detectors=["pangram"])
    assert "raw" not in json.dumps(report.meta) and str(SCORE) not in ductus.to_json(
        report
    )


def test_consult_needs_the_same_permission(fake):
    with pytest.raises(OutsideRefused):
        consult("gptzero", TEXT)
    assert fake.requests == []


# ------------------------------------------------------------------------------- auth


def test_a_bearer_service_gets_its_key_as_a_bearer(config, fake, monkeypatch):
    from dataclasses import replace

    bearer = replace(gptzero.SERVICE, name="bearer", auth=outside.as_bearer)
    monkeypatch.setitem(SERVICES, "bearer", bearer)
    monkeypatch.setenv("GPTZERO_API_KEY", KEY)
    config({"outside": {"bearer": {"enabled": True}}})
    ductus.gauge(TEXT, detectors=["bearer"])
    assert fake.requests[0].headers["authorization"] == f"Bearer {KEY}"
    shown = preview("bearer", TEXT)["headers"]["authorization"]
    assert shown.startswith("Bearer <your key") and KEY not in shown


# ------------------------------------------------------------------------- switch on


def test_switching_on_writes_the_users_own_file_and_nothing_else(config):
    config({"outside": {"pangram": {"max_chars": 500}}})
    with own_python():
        done = tools.switch_on("pangram")
    assert done["changed"] and done["enabled"]
    assert any("no API key" in m for m in done["missing"])
    saved = outside._settings_for("pangram")
    assert saved.enabled and saved.max_chars == 500
    if os.name == "posix":  # Windows has no owner-only mode bits to check
        assert oct(os.stat(config.path).st_mode & 0o777) == "0o600"
    with own_python():
        assert tools.switch_on("pangram")["changed"] is False
        assert tools.switch_off("pangram")["changed"] is True
    assert outside._settings_for("pangram").enabled is False


def test_switching_on_creates_the_file_when_there_is_none(config):
    assert not config.path.exists()
    with own_python():
        tools.switch_on("gptzero")
    if os.name == "posix":  # Windows has no owner-only mode bits to check
        assert oct(os.stat(config.path).st_mode & 0o777) == "0o600"
    assert outside._settings_for("gptzero").enabled


def test_a_file_with_comments_is_not_rewritten(config):
    config("# mine\noutside:\n  pangram:\n    max_chars: 500\n")
    with own_python(), pytest.raises(OutsideRefused, match="comments"):
        tools.switch_on("pangram")
    assert "# mine" in config.path.read_text()


@pytest.mark.parametrize("surface", ["mcp", "http", "undeclared"])
def test_only_the_users_own_command_line_or_python_can_switch(surface, config):
    with outside.calling_from(surface), pytest.raises(OutsideRefused):
        tools.switch_on("pangram")
    assert not config.path.exists()


def test_a_verb_called_bare_cannot_switch_either(config):
    with pytest.raises(OutsideRefused, match="only from your own command line"):
        tools.switch_on("pangram")


def test_the_switches_are_on_no_remote_surface():
    from ductus.http import ROUTED_FUNCS
    from ductus.mcp import TOOL_REFS

    for fn in (tools.switch_on, tools.switch_off):
        assert fn.mutates_host
        assert fn not in ROUTED_FUNCS
        assert f"ductus.tools:{fn.__name__}" not in TOOL_REFS


# -------------------------------------------------------------------------- providers


def test_providers_lists_every_reader_and_never_a_key(allowed):
    with cli():
        listed = {p["name"]: p for p in tools.providers()}
    assert set(listed) >= {"tells", "classifier", "pangram", "gptzero"}
    assert listed["pangram"]["switched_on"] and listed["pangram"]["key"] == "set"
    assert KEY not in json.dumps(listed)


def test_providers_survives_a_broken_configuration(config):
    config("outside: [")
    with cli():
        listed = {p["name"]: p for p in tools.providers()}
    assert listed["pangram"]["switched_on"] is False and "problem" in listed["pangram"]


# --------------------------------------------------------------------------- compare


def test_compare_shows_each_reader_and_asks_only_those_switched_on(
    config, fake, monkeypatch
):
    config({"outside": {"pangram": {"enabled": True}}})
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    with cli():
        out = json.loads(tools.compare(TEXT, "pangram,gptzero", format="json"))
    rows = {r["reader"].split()[0]: r for r in out["readers"]}
    assert rows["pangram"]["whole_text"] == "Mixed"
    assert rows["pangram"]["verdict"] == ""
    assert rows["pangram"]["machine"] == 1
    assert rows["gptzero"]["where"] == "not asked"
    assert "not switched on" in rows["gptzero"]["note"]
    assert fake.to("gptzero") == [] and len(fake.to("pangram")) == 2
    assert out["readers"][0]["verdict"] == ductus.gauge(TEXT).document.label


def test_compare_in_markdown_says_the_text_left(allowed):
    with cli():
        out = tools.compare(TEXT, "pangram,gptzero")
    assert out.startswith("# Side by side")
    assert out.count("The text left this machine") == 2
    assert str(SCORE) not in out


def test_compare_refuses_a_reader_it_does_not_know():
    with pytest.raises(ValueError, match="unknown reader"):
        tools.compare(TEXT, "nobody")


def test_compare_over_a_remote_surface_follows_the_same_rule(allowed, fake):
    with outside.calling_from("mcp"):
        out = json.loads(tools.compare(TEXT, "pangram", format="json"))
    assert out["readers"][1]["where"] == "not asked"
    assert fake.requests == []


# ------------------------------------------------------------------ open classifier


@pytest.fixture
def scored(monkeypatch):
    """The classifier with its model replaced by a table of scores, by paragraph."""
    scores = {}
    monkeypatch.setattr(
        classifier_module,
        "machine_score",
        lambda quote, **kw: scores.get(quote.strip(), 0.5),
    )
    monkeypatch.setattr("ductus.curvature.pick_device", lambda device: "cpu")
    return scores


@pytest.mark.parametrize(
    "score, expected",
    [(0.9999, []), (0.6, []), (0.25, [("human", 0.30)]), (0.05, [("human", 0.45)])],
)
def test_the_classifier_only_ever_speaks_for_the_writer(score, expected, scored):
    scored[PLAIN] = score
    report = ductus.gauge(TEXT, detectors=["classifier"])
    found = [(s.direction, s.weight) for s in report.signals]
    assert found == expected


def test_the_classifier_ignores_a_span_too_short_to_judge(scored):
    scored["Too short."] = 0.01
    assert ductus.gauge("Too short.", detectors=["classifier"]).signals == ()


def test_the_classifier_never_reports_its_number(scored):
    scored[PLAIN] = 0.2531
    report = ductus.gauge(TEXT, detectors=["classifier"])
    assert "0.2531" not in ductus.to_json(report) and "25" not in report.signals[0].note


def test_the_classifier_is_opt_in_and_needs_the_local_extra():
    from ductus.detect import DEFAULT_DETECTORS, DETECTORS

    assert "classifier" in DETECTORS and "classifier" not in DEFAULT_DETECTORS
    assert DETECTORS["classifier"].extra == "local"


def test_a_request_is_never_sent_by_building_it():
    assert isinstance(pangram.request(TEXT), Request)
    assert isinstance(gptzero.request(TEXT), Request)


# -------------------------------------------------------------- after the reviews


@pytest.mark.parametrize(
    "service, field, value",
    [
        ("gptzero", "confidence_category", "0.97"),
        ("gptzero", "predicted_class", "0.873194"),
        ("pangram", "prediction_short", "87.3 AI"),
    ],
)
def test_no_number_can_reach_a_report_through_a_whole_text_word(
    service, field, value, allowed, fake
):
    if service == "gptzero":
        fake.gptzero["documents"][0][field] = value
    else:
        fake.pangram[field] = value
    report = ductus.gauge(TEXT, detectors=[service])
    rendered = ductus.to_json(report) + ductus.to_markdown(report, text=TEXT)
    assert value not in rendered
    assert not any(c.isdigit() for c in report.meta["outside"][0]["document_said"])


def test_an_undocumented_category_counts_every_sentence_as_unread(allowed, fake):
    fake.gptzero = gptzero_answer("ai", "very high", SLICK_SENTENCES)
    report = ductus.gauge(TEXT, detectors=["gptzero"])
    [o] = report.meta["outside"]
    assert o["left_out"] == 4 and o["document_said"] == ""


def test_reject_gives_no_word_for_the_whole_text(allowed, fake):
    fake.gptzero = gptzero_answer("ai", "reject", SLICK_SENTENCES)
    report = ductus.gauge(TEXT, detectors=["gptzero"])
    assert report.meta["outside"][0]["document_said"] == ""


def test_a_gptzero_sentence_never_weighs_more_than_moderate(allowed):
    report = ductus.gauge(TEXT, detectors=["gptzero"], segmenter="sentence")
    assert {s.weight for s in report.signals if s.detector == "gptzero"} == {
        outside.WEIGHTS[("machine", "moderate")]
    }


@pytest.mark.parametrize("option", ["text", "public_dashboard_link"])
def test_a_service_cannot_declare_the_text_or_a_switch_as_an_option(option):
    from dataclasses import replace

    with pytest.raises(ValueError, match="only plain-word fields"):
        replace(pangram.SERVICE, options=((option, "no"),))


def test_a_budget_stops_a_text_that_would_cost_more(config, fake, monkeypatch):
    config({"outside": {"pangram": {"enabled": True, "max_cost_usd": 0.05}}})
    monkeypatch.setenv("PANGRAM_API_KEY", KEY)
    long = " ".join(["word"] * 150)
    report = ductus.gauge(long, detectors=["pangram"])
    [o] = report.meta["outside"]
    assert o["text_left"] == "no" and "budget" in o["why"]
    assert fake.requests == []
    assert any("budget" in m for m in preview("pangram", long)["missing"])


def test_the_command_line_switch_needs_a_terminal(config):
    with pytest.raises(OutsideRefused, match="your own terminal"):
        outside.switch("pangram", on=True, surface="cli", interactive=lambda: False)
    done = outside.switch("pangram", on=True, surface="cli", interactive=lambda: True)
    assert done["changed"] and done["host"] == "text.external-api.pangram.com"
    assert "stores" in done["keeps"] and "$0.05" in done["price"]


def test_a_linked_configuration_is_written_through(config, tmp_path, monkeypatch):
    real = tmp_path / "dotfiles" / "ductus.yaml"
    real.parent.mkdir()
    real.write_text("outside:\n  pangram:\n    max_chars: 500\n")
    real.chmod(0o600)
    link = tmp_path / "linked.yaml"
    link.symlink_to(real)
    monkeypatch.setattr(outside, "config_path", lambda: str(link))
    outside.switch("pangram", on=True, surface="python")
    assert link.is_symlink() and "enabled: true" in real.read_text()


def test_an_empty_outside_block_can_be_switched(config):
    config("outside:\n")
    outside.switch("gptzero", on=True, surface="python")
    assert outside._settings_for("gptzero").enabled


def test_a_value_yaml_reads_as_a_date_gets_a_helpful_refusal(config, monkeypatch):
    config(
        "outside:\n  gptzero:\n    enabled: true\n    options:\n      modelVersion: 2025-01-09\n"
    )
    with pytest.raises(OutsideRefused, match="in quotes"):
        outside._settings_for("gptzero")


def test_providers_over_a_remote_surface_says_nothing_about_your_switches(allowed):
    with outside.calling_from("mcp"):
        listed = {p["name"]: p for p in tools.providers()}
    assert "switched_on" not in listed["pangram"] and "key" not in listed["pangram"]


def test_no_opaque_evidence_weighs_more_than_the_ceiling():
    from ductus.base import OPAQUE_WEIGHT_CEILING
    from ductus.curvature import BANDS

    weights = [
        *outside.WEIGHTS.values(),
        *(w for _, w in BANDS),
        *(w for *_, w in classifier_module.MACHINE_BANDS + classifier_module.HUMAN_BANDS),
    ]
    assert max(weights) <= OPAQUE_WEIGHT_CEILING


def test_a_model_without_measured_cuts_is_not_lent_anothers(scored):
    with pytest.raises(ValueError, match="no cuts were measured"):
        ductus.gauge(
            TEXT,
            detectors=[
                lambda t, s: classifier_module.classifier(t, s, model="someone/else")
            ],
        )


def test_the_classifier_is_pinned_to_the_measured_weights():
    assert len(classifier_module.CLASSIFIER_REVISION) == 40
    assert (
        classifier_module.CLASSIFIER_MODEL,
        classifier_module.CLASSIFIER_REVISION,
    ) in classifier_module.MEASURED_CUTS


def test_a_request_keeps_the_text_and_the_key_out_of_its_repr():
    r = outside.in_header("x-api-key")(
        Request("POST", "https://x.invalid", {"t": TEXT}), KEY
    )
    assert TEXT not in repr(r) and KEY not in repr(r)
