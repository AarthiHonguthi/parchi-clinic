"""WhatsApp delivery through the outbox. Real SQLite, real worker code, no mocks.

The real Meta API is never called: the "configured" case points WA_API_BASE at a closed local
port, so the provider is unreachable and the row must retry instead of being lost.
"""

import json

from app import config, db
from app.modules.messaging.service import medicine_line, outbox_payload
from app.providers import whatsapp
from app.worker import outbox

DEAD_URL = "http://127.0.0.1:9"  # discard port, nothing listens


def given_visit(client, phone="9876500077"):
    pid = client.post(
        "/api/patients/register", json={"phone": phone, "name": "Ravi", "age": 40}
    ).json()["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(
        f"/api/visits/{vid}/lines",
        json={"speaker": "Doctor", "text": "Dolo 650 subah shaam khane ke baad paanch din"},
    )
    client.post(f"/api/visits/{vid}/end")
    assert client.post(f"/api/visits/{vid}/approve").json()["state"] == "approved"
    client.post(f"/api/pharmacy/{vid}/give", json={"request_id": f"wa-{vid}"})
    return vid


def outbox_row(vid):
    with db.session() as conn:
        return dict(
            conn.execute("SELECT * FROM outbox WHERE dedupe_key = ?", (f"rx-{vid}",)).fetchone()
        )


def wa_env(monkeypatch):
    monkeypatch.setenv("WA_TOKEN", "test-token")
    monkeypatch.setenv("WA_PHONE_NUMBER_ID", "123")
    monkeypatch.setenv("WA_API_BASE", DEAD_URL)


def test_phone_number_format():
    assert whatsapp.wa_number("9876500011") == "919876500011"
    assert whatsapp.wa_number("09876500011") == "919876500011"
    assert whatsapp.wa_number("+91 98765 00011") == "919876500011"


def test_message_payloads():
    assert whatsapp.text_message("91987", "hi") == {
        "messaging_product": "whatsapp",
        "to": "91987",
        "type": "text",
        "text": {"body": "hi", "preview_url": False},
    }
    tpl = whatsapp.template_message("91987", "hello_world", "en_US")
    assert tpl["template"] == {"name": "hello_world", "language": {"code": "en_US"}}
    assert whatsapp.audio_message("91987", "m1")["audio"] == {"id": "m1"}


def test_template_default_and_skip(monkeypatch):
    monkeypatch.delenv("WA_TEMPLATE", raising=False)
    monkeypatch.delenv("WA_TEMPLATE_LANG", raising=False)
    assert whatsapp.template() == ("hello_world", "en_US")
    monkeypatch.setenv("WA_TEMPLATE", "none")
    assert whatsapp.template() is None


def test_medicine_list_payload():
    items = [
        {"packet_no": 1, "brand": "Dolo 650", "dose": "1-0-1", "timing": "after food", "days": 5},
        {"packet_no": 2, "brand": "Pan 40", "dose": None, "timing": None, "days": None},
    ]
    assert medicine_line(items[0]) == "Packet 1: Dolo 650 (1-0-1, after food, 5 din)"
    assert medicine_line(items[1]) == "Packet 2: Pan 40"
    p = outbox_payload(7, "Namaste", "Dolo lijiye", items)
    assert p["visit_id"] == 7 and p["voice_text"] == "Dolo lijiye"
    assert p["medicines_text"].splitlines()[1:] == p["medicines"]


def test_whatsapp_needs_token_and_phone_id(monkeypatch):
    monkeypatch.setenv("WA_TOKEN", "t")
    monkeypatch.delenv("WA_PHONE_NUMBER_ID", raising=False)
    assert config.key_status()["whatsapp"] is False
    monkeypatch.setenv("WA_PHONE_NUMBER_ID", "123")
    assert config.key_status()["whatsapp"] is True


def test_backoff_grows_and_caps():
    assert [outbox.backoff_seconds(t) for t in (1, 2, 3)] == [30, 60, 120]
    assert outbox.backoff_seconds(20) == 1800


def test_no_keys_stays_in_app_and_nothing_sent(client, monkeypatch):
    monkeypatch.delenv("WA_PHONE_NUMBER_ID", raising=False)
    vid = given_visit(client)
    row = outbox_row(vid)
    assert row["status"] == "in_app"
    assert json.loads(row["payload"])["medicines"][0].startswith("Packet 1: Dolo 650")
    assert outbox.run_once() == {}
    assert outbox_row(vid)["status"] == "in_app"
    assert client.get(f"/api/messages/outbox/{vid}").json()["channel"] == "in_app"


def test_unreachable_whatsapp_retries_then_fails(client, monkeypatch):
    wa_env(monkeypatch)  # set after startup, so the background loop is not running
    vid = given_visit(client, "9876500078")
    row = outbox_row(vid)
    assert row["status"] == "pending"

    assert outbox.run_once() == {row["id"]: "pending"}
    after = outbox_row(vid)
    assert after["tries"] == 1
    assert json.loads(after["payload"])["done"] == []  # nothing marked sent
    assert "unreachable" in client.get(f"/api/messages/outbox/{vid}").json()["error"]

    # Backoff: not due again straight away.
    assert outbox.run_once() == {}

    # Last allowed try: the row is marked failed, not dropped.
    with db.session() as conn:
        conn.execute(
            "UPDATE outbox SET tries = ?, next_try_at = datetime('now', '-1 seconds') WHERE id = ?",
            (outbox.MAX_TRIES - 1, row["id"]),
        )
    assert outbox.run_once() == {row["id"]: "failed"}
    assert outbox_row(vid)["tries"] == outbox.MAX_TRIES


def test_a_row_is_claimed_once(client, monkeypatch):
    wa_env(monkeypatch)
    vid = given_visit(client, "9876500079")
    row_id = outbox_row(vid)["id"]
    with db.session() as conn:
        assert outbox.claim(conn, row_id) is True
        assert outbox.claim(conn, row_id) is False
        assert outbox.due(conn) == []


def test_checkin_goes_to_whatsapp_as_text(client, monkeypatch):
    # Follow-up rows (check-in, booking, referral) carry their own text; the worker must send
    # them, not trip over the prescription-only payload keys.
    vid = given_visit(client, phone="9876500078")
    wa_env(monkeypatch)
    rid = next(
        c["reminder_id"]
        for c in client.get("/api/followups").json()["upcoming_checkins"]
        if c["visit_id"] == vid
    )
    client.post(f"/api/checkins/{rid}/send-now")
    with db.session() as conn:
        row = dict(
            conn.execute(
                "SELECT * FROM outbox WHERE dedupe_key = ?", (f"checkin-{rid}",)
            ).fetchone()
        )
    assert row["kind"] == "checkin" and row["status"] == "pending"
    assert "Ab kaisa lag raha hai?" in json.loads(row["payload"])["text"]
    results = outbox.run_once()
    assert results[row["id"]] == "pending"  # provider unreachable: kept for retry, not lost
