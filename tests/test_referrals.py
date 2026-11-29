"""Referral summary: approved records only, consent first, link expires. Real SQLite, no mocks."""

import pytest

from app import db
from app.modules.referrals.service import parse


def given_visit(client, phone="9876500031"):
    pid = client.post("/api/patients/register", json={"phone": phone, "name": "Sita"}).json()[
        "patient"
    ]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    for speaker, text in (
        ("Patient", "Main Combiflam le raha tha, bukhar nahi gaya"),
        ("Doctor", "Dolo 650 subah shaam khane ke baad paanch din"),
    ):
        client.post(f"/api/visits/{vid}/lines", json={"speaker": speaker, "text": text})
    client.post(f"/api/visits/{vid}/end")
    assert client.post(f"/api/visits/{vid}/approve").json()["state"] == "approved"
    client.post(f"/api/pharmacy/{vid}/give", json={"request_id": f"ref-{vid}"})
    client.post(f"/api/messages/{pid}/reply", json={"text": "abhi bhi bukhar hai"})
    return pid, vid


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (
            "isko district hospital refer kar do, sugar control nahi ho raha",
            ("district hospital", "sugar control nahi ho raha"),
        ),
        ("CHC Sitapur mein refer kar dijiye kyunki chest pain", ("CHC Sitapur", "chest pain")),
        ("refer to AIIMS for MRI", ("AIIMS", "MRI")),
        ("Dolo 650 subah shaam paanch din", None),
    ],
)
def test_parse_referral_line(text, want):
    assert parse(text) == want


def test_reason_is_required(client):
    _, vid = given_visit(client)
    r = client.post("/api/referrals", json={"visit_id": vid, "text": "inko PHC refer karo"})
    assert r.status_code == 422


def test_nothing_shared_without_yes(client):
    pid, vid = given_visit(client)
    ref = client.post(
        "/api/referrals",
        json={"visit_id": vid, "text": "isko district hospital refer kar do, bukhar nahi utra"},
    ).json()
    assert ref["status"] == "needs_consent"
    assert ref["url"] is None
    r = client.post(f"/api/referrals/{ref['id']}/consent", json={"yes": False}).json()
    assert r["status"] == "declined" and r["token"] is None
    msgs = client.get(f"/api/messages/{pid}").json()["messages"]
    assert not any(m["kind"] == "referral" for m in msgs)


def test_shared_summary_uses_approved_records_only(client):
    pid, vid = given_visit(client)
    # A second visit still in draft must not appear in the summary.
    new = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{new}/start")
    client.post(
        f"/api/visits/{new}/lines", json={"speaker": "Doctor", "text": "Cetzine raat ko ek"}
    )
    client.post(f"/api/visits/{new}/end")

    ref = client.post(
        "/api/referrals",
        json={"visit_id": new, "to_place": "District Hospital", "reason": "bukhar nahi utra"},
    ).json()
    shared = client.post(f"/api/referrals/{ref['id']}/consent", json={"yes": True}).json()
    assert shared["status"] == "shared" and shared["url"].startswith("/r/")
    s = shared["summary"]
    assert [v["date"] for v in s["visits"]] == [s["visits"][0]["date"]]  # only the approved one
    assert [m["brand"] for m in s["visits"][0]["medicines"]] == ["Dolo 650"]
    assert s["visits"][0]["medicines"][0]["qty_given"] == 10
    assert s["patient_mentioned"] == ["Combiflam"]
    assert [m["text"] for m in s["replies"]] == ["abhi bhi bukhar hai"]

    page = client.get(shared["url"])
    assert page.status_code == 200
    html = page.text
    # Complaints keep the patient's words; the medicine table must not list what they only said.
    table = html[html.index("<th>Given</th></tr>") : html.index("</table>")]
    assert "Dolo 650" in table and "Combiflam" not in table and "Cetzine" not in html
    mentioned = html[html.index("<h2>Patient mentioned</h2>") :]
    assert "Combiflam" in mentioned
    assert "bukhar nahi utra" in html

    msgs = client.get(f"/api/messages/{pid}").json()["messages"]
    link = next(m for m in msgs if m["kind"] == "referral")
    assert link["payload"]["url"] == shared["url"]


def test_link_expires(client):
    _, vid = given_visit(client)
    ref = client.post(
        "/api/referrals", json={"visit_id": vid, "to_place": "PHC", "reason": "x-ray chahiye"}
    ).json()
    url = client.post(f"/api/referrals/{ref['id']}/consent", json={"yes": True}).json()["url"]
    assert client.get(url).status_code == 200
    with db.session() as conn:
        conn.execute(
            "UPDATE referral SET expires_at = datetime('now', '-1 minute') WHERE id = ?",
            (ref["id"],),
        )
    gone = client.get(url)
    assert gone.status_code == 410 and "expired" in gone.text
    assert client.get("/r/not-a-real-token").status_code == 404


def test_page_escapes_what_was_said(client):
    _, vid = given_visit(client)
    ref = client.post(
        "/api/referrals",
        json={"visit_id": vid, "to_place": "<script>x</script>", "reason": "<b>pain</b>"},
    ).json()
    url = client.post(f"/api/referrals/{ref['id']}/consent", json={"yes": True}).json()["url"]
    html = client.get(url).text
    assert "<script>x</script>" not in html and "&lt;b&gt;pain&lt;/b&gt;" in html


def test_whatsapp_text_carries_full_link_when_public_url_set(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://clinic.example.org/")
    pid, vid = given_visit(client)
    ref = client.post(
        "/api/referrals", json={"visit_id": vid, "to_place": "PHC", "reason": "x-ray chahiye"}
    ).json()
    url = client.post(f"/api/referrals/{ref['id']}/consent", json={"yes": True}).json()["url"]
    msgs = client.get(f"/api/messages/{pid}").json()["messages"]
    sent = [m["text"] for m in msgs if "referral" in str(m.get("kind", "")) or url in m["text"]]
    assert any(f"https://clinic.example.org{url}" in t for t in sent)
