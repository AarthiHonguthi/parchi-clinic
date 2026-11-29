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


def test_medicines_from_the_telugu_visit_are_on_the_shelf_and_syrup_is_one_bottle(client):
    from app.db import session
    from app.modules.extraction.service import check

    with session() as conn:
        ids = dict(conn.execute("SELECT brand, id FROM medicine").fetchall())
        status, flag, qty = check(conn, ids["Alex Syrup"], "1-1-1", 3, "green", 10, "ml")
        assert (status, flag, qty) == ("green", None, 1)  # 9 spoonfuls, one bottle
        # A syrup with no ml per dose is never guessed.
        assert check(conn, ids["Alex Syrup"], "1-1-1", 3)[:2] == ("yellow", "Missing ml per dose")
        # Two tablets a dose doubles what leaves the shelf.
        assert check(conn, ids["Aspirin 325"], "1-0-1", 3, "green", 2, "tab")[2] == 12
        assert check(conn, ids["Aspirin 325"], "1-0-1", 3)[2] == 6
        assert check(conn, None, "1-0-1", 3)[:2] == ("red", "Not on shelf")
    assert match("aspirin", SHELF).brand == "Aspirin 325"
    assert match("alex syrup", SHELF).brand == "Alex Syrup"


def test_doctor_adds_a_medicine_the_shelf_does_not_have(client, anon):
    # Not signed in: closed. Compounder: not allowed. Doctor: added with zero stock.
    assert anon.post("/api/shelf/medicines", json={"brand": "Combiflam"}).status_code == 401
    r = client.post("/api/shelf/medicines", json={"brand": "  Combiflam  ", "form": "tablet"})
    assert r.status_code == 200, r.text
    med = r.json()
    assert (med["brand"], med["stock"], med["low"]) == ("Combiflam", 0, True)  # shows as "to order"
    dup = client.post("/api/shelf/medicines", json={"brand": "combiflam"})
    assert dup.status_code == 409
    assert client.post("/api/shelf/medicines", json={"brand": "X"}).status_code == 422

    from app.db import session
    from app.modules.extraction.service import check

    with session() as conn:
        # Zero stock is not a reason to block the doctor: it is "rest pending", all of it.
        assert check(conn, med["id"], "1-0-1", 3) == ("green", "None in stock, to be ordered", 6)
        assert check(conn, med["id"], "1-0-1", None)[0] == "yellow"  # days still required
        audit = conn.execute(
            "SELECT actor FROM audit WHERE action = 'add_medicine' AND entity = ?",
            (f"medicine:{med['id']}",),
        ).fetchone()
        assert audit["actor"] == "doctor"


@pytest.mark.parametrize(
    ("text", "ml"),
    [
        ("alex syrup 10 ml 3 times", 10.0),
        ("syrup 2.5ml raat ko", 2.5),
        ("paanch ml subah", 5.0),
        ("dolo 650 subah shaam", None),
        ("crocin 500 mg", None),
    ],
)
def test_ml_per_dose_is_read_from_the_words(text, ml):
    assert dose.amount_ml(text) == ml


def test_doctor_sets_ml_on_a_syrup_row(client):
    pid = client.post(
        "/api/patients/register", json={"phone": "9812300088", "name": "Ravi"}
    ).json()["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(
        f"/api/visits/{vid}/lines",
        json={"speaker": "Doctor", "text": "Alex syrup teeno time teen din"},
    )
    v = client.post(f"/api/visits/{vid}/end").json()
    v = client.get(f"/api/visits/{vid}").json()
    row = next(i for i in v["items"] if i["brand"] == "Alex Syrup")
    assert (row["status"], row["flag_reason"]) == ("yellow", "Missing ml per dose")
    r = client.patch(f"/api/visits/{vid}/items/{row['id']}", json={"amount": 10, "unit": "ml"})
    row = next(i for i in r.json()["items"] if i["id"] == row["id"])
    assert (row["status"], row["qty"], row["amount"], row["unit"]) == ("green", 1, 10, "ml")
    assert "10 ml" in row["voice_line"]
    assert (
        client.patch(f"/api/visits/{vid}/items/{row['id']}", json={"unit": "spoon"}).status_code
        == 422
    )


def test_sample_visit_is_doctor_only_and_only_for_shared_recordings(client, anon):
    assert anon.post("/api/samples/Trishna/visit").status_code == 401
    # A patient without a shared recording cannot be queued this way.
    assert client.post("/api/samples/Ramesh%20Kumar/visit").status_code == 404
