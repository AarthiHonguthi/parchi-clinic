"""Telugu-English visit fixes, from a real recording. Pure functions, no I/O, no mocks."""

import json
from pathlib import Path

import pytest

from app import config
from app.modules.extraction import dose
from app.modules.extraction.rules import RawItem
from app.modules.extraction.service import missed_items
from app.modules.shelf.matcher import candidate, match
from app.providers.groq import _whisper_call

SEED = json.loads(
    (Path(__file__).parent.parent / "seed" / "shelf.json").read_text(encoding="utf-8")
)
SHELF = [
    candidate(i, m["brand"], m["salt"], m["aliases"]) for i, m in enumerate(SEED["medicines"], 1)
]


def item(heard: str) -> RawItem:
    return RawItem(heard=heard, line=0, dose=None, timing=None, days=None)


def test_strength_is_not_days_and_english_timing_words_are_read():
    # Real line: "paracetamol 500 day and night after meals" was shown as 500 days, qty 1000.
    d = dose.parse("paracetamol 500 day and night after meals")
    assert (d.dose, d.timing, d.days) == ("1-0-1", "after food", None)
    assert dose.parse("aspirin after lunch").timing == "after food"
    assert dose.parse("alex syrup 10 ml three times for 3 days").days == 3
    assert dose.parse("crocin 500 days").days is None  # longer than any course: a strength


@pytest.mark.parametrize(
    ("heard", "status", "brand"),
    [
        ("paracetamol 500", "green", "Crocin 500"),  # the only paracetamol 500 on the shelf
        ("paracetamol 650", "green", "Dolo 650"),
        ("paracetamol 250", "yellow", None),  # same salt, other strength: the doctor picks
        ("paracetamol", "yellow", None),  # two brands share the salt
    ],
)
def test_generic_name_with_strength(heard, status, brand):
    r = match(heard, SHELF)
    assert (r.status, r.brand) == (status, brand)


def test_rule_parser_does_not_repeat_a_medicine_the_model_listed():
    def by_name(heard):
        return match(heard, SHELF)

    model = [item("paracetamol 500"), item("aspirin")]
    rules_found = [item("Paracetamol"), item("aspirin"), item("Dolo")]
    left = missed_items(model, rules_found, by_name)
    # "Paracetamol" (same name without the strength) and "aspirin" are already rows. "Dolo" is a
    # different brand the doctor said, so it is added for the doctor to check.
    assert [i.heard for i in left] == ["Dolo"]


@pytest.mark.parametrize(
    ("lang", "endpoint", "language"),
    [("hi", "transcriptions", "hi"), ("en", "transcriptions", "en"), ("te", "translations", None)],
)
def test_language_picks_the_whisper_call(lang, endpoint, language):
    ep, fields = _whisper_call(config.speech_lang(lang), "whisper-large-v3-turbo", "hint")
    assert ep == endpoint
    assert fields.get("language") == language
    if ep == "translations":
        assert fields["model"] == "whisper-large-v3"  # turbo cannot translate
        assert "prompt" not in fields  # a shelf-names prompt made Whisper drop a medicine
    else:
        assert fields["prompt"] == "hint"


def test_unknown_language_falls_back_to_hindi():
    assert config.speech_lang("xx") == "hi"
    assert config.speech_lang(None) == "hi"
    assert config.speech_lang("kn") == "kn"
