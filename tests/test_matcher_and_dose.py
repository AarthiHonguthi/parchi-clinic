"""The safety-critical pure functions. No I/O, no mocks."""

import json
from pathlib import Path

import pytest

from app.modules.extraction import dose, rules, words
from app.modules.shelf.matcher import candidate, match

SEED = json.loads(
    (Path(__file__).parent.parent / "seed" / "shelf.json").read_text(encoding="utf-8")
)
SHELF = [
    candidate(i, m["brand"], m["salt"], m["aliases"]) for i, m in enumerate(SEED["medicines"], 1)
]


def m(heard):
    return match(heard, SHELF)


@pytest.mark.parametrize(
    ("heard", "brand"),
    [
        ("Dolo", "Dolo 650"),
        ("dolo 650", "Dolo 650"),
        ("Azee thral", "Azithral 500"),
        ("azithromycin", "Azithral 500"),
        ("Pan 40", "Pan 40"),
        ("pan d", "Pan-D"),
        ("crosin", "Crocin 500"),
        ("sets in", "Cetzine 10"),
    ],
)
def test_green_matches(heard, brand):
    r = m(heard)
    assert r.status == "green"
    assert r.brand == brand


def test_sound_alike_pair_asks_instead_of_guessing():
    r = m("pan")
    assert r.status == "yellow"
    assert r.medicine_id is None
    assert {o["brand"] for o in r.options} == {"Pan 40", "Pan-D"}


def test_shared_salt_asks():
    r = m("paracetamol")
    assert r.status == "yellow"
    assert {o["brand"] for o in r.options} == {"Dolo 650", "Crocin 500"}


@pytest.mark.parametrize("heard", ["Combiflam", "shaam", "dal", "garam paani", ""])
def test_never_returns_a_medicine_that_is_not_there(heard):
    r = m(heard)
    assert r.medicine_id is None
    assert r.status in ("red", "yellow")


@pytest.mark.parametrize(
    ("text", "code", "timing", "days"),
    [
        ("subah shaam khane ke baad paanch din", "1-0-1", "after food", 5),
        ("teeno time", "1-1-1", None, None),
        ("raat ko ek", "0-0-1", None, None),
        ("five days", None, None, 5),
        ("ek subah teen din", "1-0-0", None, 3),
        ("do hafte", None, None, 14),
        ("khali pet subah", "1-0-0", "empty stomach", None),
        ("sos", "SOS", None, None),
    ],
)
def test_dose_words(text, code, timing, days):
    assert dose.parse(text) == dose.Dose(code, timing, days)


def test_missing_days_stays_empty():
    assert dose.parse("Dolo subah shaam").days is None
    assert dose.quantity("1-0-1", None) is None


def test_quantity():
    assert dose.quantity("1-0-1", 5) == 10
    assert dose.quantity("SOS", 3) == 3


@pytest.mark.parametrize(
    ("said", "phone"),
    [
        ("nau aath saat chhe paanch zero zero zero zero do", "9876500002"),
        ("98765 00002", "9876500002"),
        ("+91 98765 00002", "9876500002"),
        ("09876500002", "9876500002"),
        ("098765-00002", "9876500002"),
        ("01234567890", None),
        ("nau aath double zero", None),
    ],
)
def test_spoken_phone(said, phone):
    assert words.spoken_phone(said) == phone


def test_rule_parser_on_a_visit():
    lines = [
        {"speaker": "Patient", "text": "Main Combiflam le raha tha"},
        {"speaker": "Doctor", "text": "Azee thral 500 ek subah, teen din."},
        {"speaker": "Doctor", "text": "Dolo 650 subah shaam khane ke baad, paanch din."},
        {"speaker": "Doctor", "text": "Pan bhi le lena subah khali pet"},
    ]
    d = rules.extract(lines, m)
    heard = [(i.heard.lower(), i.dose, i.days) for i in d.items]
    assert heard == [
        ("azee thral 500", "1-0-0", 3),
        ("dolo 650", "1-0-1", 5),
        ("pan", "1-0-0", None),
    ]
    assert d.patient_mentioned == ["Combiflam"]  # wrong speaker: never in the prescription


def test_unclear_lines_are_ignored():
    d = rules.extract([{"speaker": "Doctor", "text": "Dolo 650 paanch din", "unclear": True}], m)
    assert d.items == []


def test_each_medicine_reads_only_its_own_words():
    """Live bug: the model gave Azithral the Dolo dose when both were in one sentence."""
    from app.modules.extraction.service import _own_words

    text = "Dolo 650 subah shaam khane ke baad paanch din, Azitral 500 ek subah teen din"
    said, shared = _own_words(text, "Azitral", m)
    assert shared is True
    assert dose.parse(said) == dose.Dose("1-0-0", None, 3)
    said, _ = _own_words(text, "Dolo", m)
    assert dose.parse(said) == dose.Dose("1-0-1", "after food", 5)


def test_single_medicine_line_is_not_shared():
    from app.modules.extraction.service import _own_words

    _, shared = _own_words("Dolo 650 do baar", "Dolo", m)
    assert shared is False


def test_devanagari_from_browser_speech():
    """Chrome's Hindi recognition returns Devanagari; it must still match and parse."""
    from app.modules.shelf.translit import to_latin

    line = to_latin("डोलो छः सौ पचास सुबह शाम खाने के बाद पाँच दिन, अजित्रल पाँच सौ एक सुबह तीन दिन")
    d = rules.extract([{"speaker": "Doctor", "text": line}], m)
    got = [(match(i.heard, SHELF).brand, i.dose, i.timing, i.days) for i in d.items]
    assert got == [("Dolo 650", "1-0-1", "after food", 5), ("Azithral 500", "1-0-0", None, 3)]


@pytest.mark.parametrize(
    ("text", "previous", "who"),
    [
        ("Haan bataiye, kya hua?", None, "Doctor"),
        ("Doctor sahab, do din se bukhar hai, gale mein dard hai", "Doctor", "Patient"),
        ("Main Combiflam le raha tha", "Patient", "Patient"),
        ("Dolo 650 subah shaam khane ke baad paanch din", "Patient", "Doctor"),
        ("Achha", "Doctor", "Doctor"),  # no cue: same person keeps talking
    ],
)
def test_speaker_is_guessed_from_words(text, previous, who):
    assert rules.guess_speaker(text, previous, m) == who


def test_auto_label_through_api(client):
    r = client.post("/api/patients/register", json={"phone": "9876500002"}).json()
    vid = client.post(f"/api/patients/{r['patient']['id']}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(f"/api/visits/{vid}/lines", json={"text": "Doctor sahab mujhe bukhar hai"})
    out = client.post(f"/api/visits/{vid}/lines", json={"text": "Dolo 650 do baar paanch din"})
    assert [ln["speaker"] for ln in out.json()["lines"]] == ["Patient", "Doctor"]


@pytest.mark.parametrize(
    ("said", "doubtful"),
    [
        ("dolo 650 subah jam khane ke baad paanch din", True),  # live: "shaam" misheard
        ("dolo 650 subah shaam khane ke baad paanch din", False),
        ("azithral 500 ek subah teen din", False),
        ("pan bhi le lena subah khali pet", False),
        ("cetzine raat ko ek paanch din", False),
    ],
)
def test_misheard_word_next_to_dose_is_flagged(said, doubtful):
    assert dose.uncertain(said) is doubtful


def test_misheard_dose_is_yellow_in_rule_parser():
    d = rules.extract([{"speaker": "Doctor", "text": "Dolo 650 subah jam, paanch din"}], m)
    assert d.items[0].doubt


@pytest.mark.parametrize(
    ("said", "fixed_dose", "changed"),
    [
        ("dolo 650 subah jam khane ke baad paanch din", "1-0-1", True),  # live: "shaam" misheard
        ("subha shaam khanne ke baad paanch din", "1-0-1", True),
        ("azithral 500 ek subah teem din", "1-0-0", True),
        ("dolo 650 subah shaam khane ke baad paanch din", "1-0-1", False),
        ("pan bhi le lena subah khali pet", "1-0-0", False),
    ],
)
def test_near_miss_dose_words_are_repaired_and_reported(said, fixed_dose, changed):
    fixed, changes = dose.repair(said)
    assert dose.parse(fixed).dose == fixed_dose
    assert bool(changes) is changed


def test_repaired_dose_is_yellow_with_the_words_shown():
    d = rules.extract([{"speaker": "Doctor", "text": "Dolo 650 subah jam, paanch din"}], m)
    item = d.items[0]
    assert item.dose == "1-0-1"
    assert "jam" in item.doubt and "shaam" in item.doubt
    assert "subah jam" in item.evidence
