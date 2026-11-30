"""Approve and send: the doctor's choices, the parchi PDF, and the closing note."""

import json


def approved_visit(client, phone, **choices):
    pid = client.post("/api/patients/register", json={"phone": phone, "name": "Meena"}).json()[
        "patient"
    ]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(
        f"/api/visits/{vid}/lines",
        json={"speaker": "Doctor", "text": "Dolo 650 subah shaam khane ke baad paanch din"},
    )
    client.post(f"/api/visits/{vid}/end")
    r = client.post(f"/api/visits/{vid}/approve", json=choices or None)
    assert r.status_code == 200, r.text
    return pid, vid, r.json()


def give(client, vid):
    assert (
        client.post(f"/api/pharmacy/{vid}/give", json={"request_id": f"g-{vid}"}).status_code == 200
    )


def test_closing_note_and_pdf_reach_the_patient(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://clinic.example.org")
    note = "Thank you for visiting. Take care, we are here for you."
    pid, vid, v = approved_visit(client, "9812300101", closing_note=note)
    assert (v["send_patient"], v["checkin"], v["closing_note"]) == (1, 1, note)
    give(client, vid)
    texts = [m["text"] for m in client.get(f"/api/messages/{pid}").json()["messages"]]
    assert texts[-1] == note

    from app.db import session

    with session() as conn:
        payload = json.loads(
            conn.execute(
                "SELECT payload FROM outbox WHERE dedupe_key = ?", (f"rx-{vid}",)
            ).fetchone()[0]
        )
    assert payload["closing"] == note
    assert payload["pdf_url"].startswith("https://clinic.example.org/p/")
    assert payload["pdf_url"].endswith("/parchi.pdf")

    # The PDF itself: a real PDF, from the signed link, with no sign-in.
    path = payload["pdf_url"].removeprefix("https://clinic.example.org")
    r = client.get(path)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert client.get(path.replace("/p/", "/p/9")).status_code == 404  # tampered token


def test_doctor_can_choose_not_to_message_the_patient(client):
    pid, vid, v = approved_visit(client, "9812300102", send_patient=False, checkin=False)
    assert (v["send_patient"], v["checkin"]) == (0, 0)
    give(client, vid)
    assert client.get(f"/api/messages/{pid}").json()["messages"] == []
    upcoming = client.get("/api/followups").json()["upcoming_checkins"]
    assert all(c.get("visit_id") != vid for c in upcoming)


def test_approve_without_a_body_keeps_the_old_behaviour(client):
    pid, vid, v = approved_visit(client, "9812300103")
    assert (v["send_patient"], v["checkin"], v["closing_note"]) == (1, 1, None)


def test_closing_note_is_limited(client):
    pid = client.post("/api/patients/register", json={"phone": "9812300104", "name": "X"}).json()[
        "patient"
    ]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    r = client.post(f"/api/visits/{vid}/approve", json={"closing_note": "x" * 301})
    assert r.status_code == 422


def test_a_pasted_command_is_not_used_as_the_public_address(monkeypatch):
    from app import config

    monkeypatch.setenv("PUBLIC_URL", "cloudflared tunnel --url localhost:8000")
    assert config.public_url("/p/x/parchi.pdf") is None
    monkeypatch.setenv("PUBLIC_URL", "https://abc-def.trycloudflare.com/")
    assert config.public_url("/p/x") == "https://abc-def.trycloudflare.com/p/x"


def test_messages_follow_the_patients_language(client):
    def visit_for(phone, language):
        pid = client.post(
            "/api/patients/register",
            json={"phone": phone, "name": "Lakshmi", "language": language},
        ).json()["patient"]["id"]
        client.post(f"/api/patients/{pid}/consent", json={"yes": True})
        vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
        client.post(f"/api/visits/{vid}/start")
        client.post(
            f"/api/visits/{vid}/lines",
            json={"speaker": "Doctor", "text": "Dolo 650 subah shaam khane ke baad paanch din"},
        )
        client.post(f"/api/visits/{vid}/end")
        client.post(f"/api/visits/{vid}/approve")
        give(client, vid)
        return {m["kind"]: m for m in client.get(f"/api/messages/{pid}").json()["messages"]}

    te = visit_for("9812300111", "te")
    assert te["text"]["text"].startswith("నమస్తే Lakshmi")
    assert "ఉదయం, రాత్రి" in te["voice"]["text"] and "5 రోజులు" in te["voice"]["text"]
    assert te["voice"]["payload"]["language"] == "te-IN"

    hi = visit_for("9812300112", "hi")
    assert "subah aur raat" in hi["voice"]["text"]
    assert hi["voice"]["payload"]["language"] == "hi-IN"

    bad = client.post("/api/patients/register", json={"phone": "9812300113", "language": "fr"})
    assert bad.status_code == 422


def test_demo_patient_phone_comes_from_a_setting_not_the_repo(monkeypatch):
    from app import seed

    p = {"phone": "9812300077", "phone_env": "DEMO_PHONE_TRISHNA"}
    monkeypatch.delenv("DEMO_PHONE_TRISHNA", raising=False)
    assert seed._phone(p) == "9812300077"  # the dummy in the repo
    monkeypatch.setenv("DEMO_PHONE_TRISHNA", "98123 45678")
    assert seed._phone(p) == "9812345678"
    monkeypatch.setenv("DEMO_PHONE_TRISHNA", "12345")  # not a phone number: ignored
    assert seed._phone(p) == "9812300077"
