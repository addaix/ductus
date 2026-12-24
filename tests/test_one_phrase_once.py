"""One phrase is one signal, whichever patterns and detectors read it."""

import pytest

from ductus import gauge
from ductus.base import Signal, Span
from ductus.detect import ALSO_IN_CATALOGUE, one_per_phrase, rhetoric, tells
from ductus.tells import iter_tell_matches, load_rules


def _names(text, **kwargs):
    return [s.name for seg in gauge(text, **kwargs).segments for s in seg.signals]


@pytest.mark.parametrize(
    "text, name",
    [
        ("It is not just fast, but simple.", "contrastive-negation"),
        ("Moreover, the plan holds.", "empty-transition"),
        ("Notably, the plan holds.", "filler-adverb"),
    ],
)
def test_one_phrase_gives_one_signal(text, name):
    assert _names(text) == [name]


def test_two_phrases_of_one_rule_stay_two():
    text = "It is not just fast, but simple. It is not just cheap, but good."
    assert _names(text, segmenter="document") == ["contrastive-negation"] * 2


def test_a_merged_hit_covers_the_words_of_both_patterns():
    text = "So it is not just fast, but simple."
    (hit,) = iter_tell_matches(text, offset=10)
    assert hit.matched == "is not just fast, but"
    assert text[hit.start - 10 : hit.end - 10] == hit.matched


def test_the_rhetoric_detector_alone_still_finds_its_shapes():
    text = "Moreover, it is not just fast, but simple."
    assert _names(text, detectors=["rhetoric"]) == ["discourse-opener", "not-x-but-y"]


def test_a_shape_the_catalogue_did_not_report_there_is_kept():
    # No comma, so no `empty-transition`; the other phrase is elsewhere.
    text = "However the plan holds. Moreover, it is late."
    assert _names(text, segmenter="document") == ["discourse-opener", "empty-transition"]


def test_signals_of_other_detectors_are_left_alone():
    text = "Moreover, it holds."
    span = Span.of(text, 0, len(text))
    mine = Signal("discourse-opener", "machine", 0.2, "mine")
    found = [*tells(text, span), *rhetoric(text, span), mine]
    assert one_per_phrase(found) == [*tells(text, span), mine]


def test_the_table_names_rules_the_catalogue_has():
    assert {r for rules in ALSO_IN_CATALOGUE.values() for r in rules} <= {
        r.id for r in load_rules()
    }
