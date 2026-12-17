"""Voice corrections on a draft, through the API on a real SQLite file. No keys, no mocks."""

import pytest

from app import db


def draft_with(client, text="Dolo 650 subah shaam paanch din, Azithral subah teen din"):
    pid = client.post("/api/patients/register", json={"phone": "9876544444"}).json()["patient"][
        "id"
    ]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(f"/api/visits/{vid}/lines", json={"speaker": "Doctor", "text": text})
    d = client.post(f"/api/visits/{vid}/end").json()
    assert [i["brand"] for i in d["items"]] == ["Dolo 650", "Azithral 500"]
    return vid


def say(client, vid, text, apply=True):
    return client.post(f"/api/visits/{vid}/correct", json={"text": text, "apply": apply}).json()


def rows(client, vid):
    items = client.get(f"/api/visits/{vid}").json()["items"]
    return [
        (i["brand"] or i["heard"], i["status"], i["dose"], i["timing"], i["days"]) for i in items
    ]


def edits(vid):
    with db.session() as conn:
        return conn.execute("SELECT field FROM draft_edit WHERE visit_id = ?", (vid,)).fetchall()


def test_preview_changes_nothing(client):
    vid = draft_with(client)
    before = rows(client, vid)
    p = say(client, vid, "Dolo nahi, Crocin", apply=False)
    assert [o["label"] for o in p["ops"]] == ["Dolo 650 → Crocin 500"]
    assert p["applied"] is False
    assert rows(client, vid) == before
    assert edits(vid) == []


def test_replace_counts_as_a_drug_name_correction(client):
    vid = draft_with(client)
    r = say(client, vid, "Dolo ki jagah Crocin")
    assert r["applied"] is True
    assert rows(client, vid)[0][:2] == ("Crocin 500", "green")
    assert rows(client, vid)[0][2] == "1-0-1"  # dose kept
    client.post(f"/api/visits/{vid}/approve")
    assert client.get("/api/stats").json()["drug_name_corrections"] == 1


@pytest.mark.parametrize(
    ("text", "row", "want"),
    [
        ("Azithral paanch din", 1, ("Azithral 500", "green", "1-0-0", None, 5)),
        ("Dolo subah khali pet", 0, ("Dolo 650", "green", "1-0-0", "empty stomach", 5)),
        ("Dolo teeno time", 0, ("Dolo 650", "green", "1-1-1", None, 5)),
    ],
)
def test_set_fields(client, text, row, want):
    vid = draft_with(client)
    say(client, vid, text)
    assert rows(client, vid)[row] == want


def test_remove(client):
    vid = draft_with(client)
    say(client, vid, "Azithral hata do")
    assert [r[0] for r in rows(client, vid)] == ["Dolo 650"]
    assert ("removed",) in [tuple(e) for e in edits(vid)]


def test_add_with_dose(client):
    vid = draft_with(client)
    say(client, vid, "ORS bhi do teeno time teen din")
    assert rows(client, vid)[2] == ("ORS", "green", "1-1-1", None, 3)


def test_sound_alike_add_stays_yellow_with_options(client):
    vid = draft_with(client)
    say(client, vid, "Pan bhi do")
    item = client.get(f"/api/visits/{vid}").json()["items"][2]
    assert item["status"] == "yellow" and item["medicine_id"] is None
    assert {o["brand"] for o in item["options"]} == {"Pan 40", "Pan-D"}


def test_replace_with_name_not_on_shelf_goes_red(client):
    vid = draft_with(client)
    say(client, vid, "Dolo nahi Augmentin")
    name, status, *_ = rows(client, vid)[0]
    assert (name, status) == ("Augmentin", "red")
    r = client.post(f"/api/visits/{vid}/approve")
    assert r.status_code == 409 and "Augmentin" in r.json()["detail"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("kal aana", "Didn't catch that"),
        ("Crocin teen din", "Crocin is not on this parchi"),
        ("Cetzine hata do", "Cetzine is not on this parchi"),
    ],
)
def test_not_understood_changes_nothing(client, text, message):
    vid = draft_with(client)
    before = rows(client, vid)
    r = say(client, vid, text)
    assert r["applied"] is False and r["ops"] == []
    assert message in r["message"]
    assert rows(client, vid) == before


def test_no_corrections_after_approve(client):
    vid = draft_with(client)
    assert client.post(f"/api/visits/{vid}/approve").json()["state"] == "approved"
    r = client.post(f"/api/visits/{vid}/correct", json={"text": "Dolo nahi Crocin", "apply": True})
    assert r.status_code == 409
