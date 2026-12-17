"""The patient's always-current history link: sent with every parchi, signed, its own kind."""

import json

from app.db import session
from app.modules.documents import service as documents
from app.worker import outbox

PUBLIC = "https://clinic.example.org"


def approved_visit(
    client, phone="9876533301", name="Kamla", said="Dolo 650 subah shaam khane ke baad paanch din"
):
    pid = client.post("/api/patients/register", json={"phone": phone, "name": name}).json()[
        "patient"
    ]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(f"/api/visits/{vid}/lines", json={"speaker": "Doctor", "text": said})
    client.post(f"/api/visits/{vid}/end")
    assert client.post(f"/api/visits/{vid}/approve").json()["state"] == "approved"
    return pid, vid


def rx_payload(vid):
    with session() as conn:
        row = conn.execute(
            "SELECT kind, payload FROM outbox WHERE dedupe_key = ?", (f"rx-{vid}",)
        ).fetchone()
    return row, json.loads(row["payload"])


def test_approval_sends_the_history_link_after_the_parchi(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", PUBLIC)
    pid, vid = approved_visit(client)
    row, payload = rx_payload(vid)
    assert payload["history_url"].startswith(f"{PUBLIC}/h/")
    assert payload["history_url"] in payload["history_text"]
    assert outbox.steps_for(row) == ("document", "voice", "history")
    phone = client.get(f"/api/messages/{pid}").json()["messages"]
    link = next(m for m in phone if m["kind"] == "history")
    assert link["payload"]["url"].startswith("/h/")


def test_no_public_address_means_no_history_step(client):
    pid, vid = approved_visit(client, phone="9876533302")
    _row, payload = rx_payload(vid)
    assert "history_url" not in payload
    # The in-app phone still gets the link (it opens on the same server).
    kinds = [m["kind"] for m in client.get(f"/api/messages/{pid}").json()["messages"]]
    assert "history" in kinds


def test_page_shows_every_approved_visit_and_updates_by_itself(client):
    pid, first = approved_visit(client, phone="9876533303")
    url = client.get(f"/api/patients/{pid}/history-link").json()["url"]
    page = client.get(url)
    assert page.status_code == 200
    assert "Dolo 650" in page.text and f"Parchi #{first}" in page.text
    assert "Medicines now" in page.text

    # A second visit is approved: the same link shows it, no new link needed.
    _pid, second = approved_visit(
        client, phone="9876533303", said="Pan 40 subah khali pet teen din"
    )
    again = client.get(url).text
    assert f"Parchi #{first}" in again and f"Parchi #{second}" in again
    assert again.index(f"Parchi #{second}") < again.index(f"Parchi #{first}")  # newest first


def test_drafts_never_show_on_the_patient_page(client):
    pid, _vid = approved_visit(client, phone="9876533304")
    draft = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{draft}/start")
    client.post(f"/api/visits/{draft}/lines", json={"speaker": "Doctor", "text": "Crocin do din"})
    url = client.get(f"/api/patients/{pid}/history-link").json()["url"]
    assert f"Parchi #{draft}" not in client.get(url).text


def test_link_is_signed_and_its_own_kind(client):
    pid, vid = approved_visit(client, phone="9876533305")
    url = client.get(f"/api/patients/{pid}/history-link").json()["url"]
    assert client.get(url.replace("/h/", "/h/9")).status_code == 404  # tampered
    # A parchi token never opens a history page, and a history token never opens a parchi.
    assert client.get(f"/h/{documents.link_token(vid)}").status_code == 404
    assert client.get(url.replace("/h/", "/p/")).status_code == 404
    expired = documents.history_token(pid, days=-1)
    assert client.get(f"/h/{expired}").status_code == 404


def test_history_link_for_staff_needs_a_doctor_or_pharmacist(anon):
    assert anon.get("/api/patients/1/history-link").status_code == 401
    anon.post(
        "/api/auth/login",
        json={"role": "compounder", "staff_id": "CMP-001", "password": "demo1234"},
    )
    assert anon.get("/api/patients/1/history-link").status_code == 403


def test_medicines_now_lists_only_courses_still_running(client):
    from datetime import date

    from app import tenant

    pid, vid = approved_visit(client, phone="9876533306")
    with session() as conn, tenant.use(1):
        from app.modules.visits import interfaces as visits

        done = visits.history(conn, pid)
        approved = date.fromisoformat(done[0]["approved_at"][:10])
        during = documents.render_history(conn, done[0]["patient"], done, {}, {}, approved)
        after = documents.render_history(
            conn, done[0]["patient"], done, {}, {}, date.fromordinal(approved.toordinal() + 30)
        )
    now = lambda page: page.split("Medicines now")[1].split("All visits")[0]  # noqa: E731 - test helper
    assert "Dolo 650" in now(during)
    assert "Dolo 650" not in now(after) and "No course running today" in now(after)
    assert "Dolo 650" in after  # still in the visit list below


def test_a_medicine_given_again_is_listed_once_as_last_prescribed(client):
    pid, first = approved_visit(
        client, phone="9876533307", said="Dolo 650 subah khane ke baad paanch din"
    )
    _pid, second = approved_visit(
        client, phone="9876533307", said="Dolo 650 subah shaam khane ke baad das din"
    )
    url = client.get(f"/api/patients/{pid}/history-link").json()["url"]
    now = client.get(url).text.split("Medicines now")[1].split("All visits")[0]
    assert now.count("Dolo 650") == 1
    # The later prescription (10 days), not the earlier one (5 days): its course ends later.
    from datetime import UTC, datetime, timedelta

    ten_days = (datetime.now(UTC) + timedelta(hours=5, minutes=30, days=9)).date()
    assert f"till {ten_days:%d %b}" in now
