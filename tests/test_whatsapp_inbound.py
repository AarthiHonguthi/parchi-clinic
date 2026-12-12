"""WhatsApp replies coming in through the webhook. Real SQLite, real handler, signed like Meta
signs them. Meta is never called: media downloads point at a closed local port."""

import hashlib
import hmac
import json

import pytest

from app import db
from app.providers import whatsapp
from app.worker import outbox

SIGNING_KEY = "made-up-key-for-tests"
VERIFY = "verify-me-123"
DEAD_URL = "http://127.0.0.1:9"
PHONE = "9876500088"


@pytest.fixture
def hook(client, monkeypatch):
    monkeypatch.setenv("WA_APP_SECRET", SIGNING_KEY)
    monkeypatch.setenv("WA_VERIFY_TOKEN", VERIFY)
    return client


def signed(body: bytes) -> dict:
    sig = hmac.new(SIGNING_KEY.encode(), body, hashlib.sha256).hexdigest()
    return {"X-Hub-Signature-256": f"sha256={sig}", "Content-Type": "application/json"}


def post(client, messages=(), statuses=()):
    data = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {"messages": list(messages), "statuses": list(statuses)},
                    }
                ]
            }
        ],
    }
    body = json.dumps(data).encode()
    return client.post("/api/whatsapp/webhook", content=body, headers=signed(body))


def text(wamid, body, frm="91" + PHONE):
    return {"id": wamid, "from": frm, "type": "text", "text": {"body": body}}


def register(client, phone=PHONE):
    pid = client.post("/api/patients/register", json={"phone": phone, "name": "Geeta"}).json()[
        "patient"
    ]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    return pid


def replies(client, pid):
    msgs = client.get(f"/api/messages/{pid}").json()["messages"]
    return [m for m in msgs if m["direction"] == "in"]


def approved_with_checkin(client, pid):
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(
        f"/api/visits/{vid}/lines",
        json={"speaker": "Doctor", "text": "Dolo 650 subah shaam paanch din"},
    )
    client.post(f"/api/visits/{vid}/end")
    assert client.post(f"/api/visits/{vid}/approve").json()["state"] == "approved"
    rid = next(
        c["reminder_id"]
        for c in client.get("/api/followups").json()["upcoming_checkins"]
        if c["visit_id"] == vid
    )
    client.post(f"/api/checkins/{rid}/send-now")
    return vid, rid


# Verify handshake


def test_verify_handshake(hook):
    ok = hook.get(
        "/api/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "42"},
    )
    assert ok.status_code == 200 and ok.text == "42"
    bad = hook.get(
        "/api/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"},
    )
    assert bad.status_code == 403


# Signature


def test_unsigned_or_wrongly_signed_is_refused(hook):
    pid = register(hook)
    body = json.dumps({"entry": []}).encode()
    assert hook.post("/api/whatsapp/webhook", content=body).status_code == 401
    bad = {"X-Hub-Signature-256": "sha256=" + "0" * 64}
    assert hook.post("/api/whatsapp/webhook", content=body, headers=bad).status_code == 401
    assert replies(hook, pid) == []


def test_without_secret_the_webhook_is_off(client, monkeypatch):
    monkeypatch.setenv("WA_VERIFY_TOKEN", VERIFY)
    monkeypatch.delenv("WA_APP_SECRET", raising=False)
    assert client.post("/api/whatsapp/webhook", content=b"{}").status_code == 503


# Replies


def test_text_reply_reaches_the_doctor(hook):
    pid = register(hook)
    assert post(hook, [text("wamid.1", "abhi bhi bukhar hai")]).status_code == 200
    got = replies(hook, pid)
    assert [m["text"] for m in got] == ["abhi bhi bukhar hai"]
    assert got[0]["payload"]["via"] == "whatsapp"


def test_same_message_twice_counts_once(hook):
    pid = register(hook)
    post(hook, [text("wamid.dup", "dard hai")])
    post(hook, [text("wamid.dup", "dard hai")])
    assert len(replies(hook, pid)) == 1


def test_unknown_number_is_ignored(hook):
    pid = register(hook)
    post(hook, [text("wamid.x", "hello", frm="919999999999")])
    assert replies(hook, pid) == []


def test_voice_note_without_speech_to_text_is_marked(hook, monkeypatch):
    monkeypatch.setenv("WA_TOKEN", "test-token")
    monkeypatch.setenv("WA_PHONE_NUMBER_ID", "123")
    monkeypatch.setenv("WA_API_BASE", DEAD_URL)
    pid = register(hook)
    audio = {"id": "wamid.v", "from": "91" + PHONE, "type": "audio", "audio": {"id": "m1"}}
    post(hook, [audio])
    got = replies(hook, pid)
    assert [m["text"] for m in got] == ["(Voice note received, could not hear it clearly)"]
    assert got[0]["payload"]["via"] == "whatsapp_voice"


# Check-in answers


def test_checkin_button_answers_and_lists_for_booking(hook):
    pid = register(hook)
    vid, rid = approved_with_checkin(hook, pid)
    button = {
        "id": "wamid.b",
        "from": "91" + PHONE,
        "type": "interactive",
        "interactive": {
            "type": "button_reply",
            "button_reply": {"id": f"checkin:{rid}:not_ok", "title": "Abhi theek nahi"},
        },
    }
    post(hook, [button])
    assert hook.get(f"/api/visits/{vid}").json()["feeling"] == "not_ok"
    assert [n["visit_id"] for n in hook.get("/api/followups").json()["needs_booking"]] == [vid]


def test_template_quick_reply_answers_too(hook):
    pid = register(hook)
    vid, rid = approved_with_checkin(hook, pid)
    quick = {
        "id": "wamid.q",
        "from": "91" + PHONE,
        "type": "button",
        "button": {"text": "Theek hoon", "payload": f"checkin:{rid}:ok"},
    }
    post(hook, [quick])
    assert hook.get(f"/api/visits/{vid}").json()["feeling"] == "ok"


def test_typed_answer_keeps_the_patients_words(hook):
    pid = register(hook)
    vid, _ = approved_with_checkin(hook, pid)
    post(hook, [text("wamid.t", "abhi bhi bukhar hai, theek nahi hua")])
    assert hook.get(f"/api/visits/{vid}").json()["feeling"] == "not_ok"
    assert "abhi bhi bukhar hai, theek nahi hua" in [m["text"] for m in replies(hook, pid)]


def test_someone_elses_checkin_cannot_be_answered(hook):
    owner = register(hook)
    vid, rid = approved_with_checkin(hook, owner)
    register(hook, phone="9876500089")
    other = {
        "id": "wamid.o",
        "from": "919876500089",
        "type": "interactive",
        "interactive": {
            "type": "button_reply",
            "button_reply": {"id": f"checkin:{rid}:ok", "title": "Theek hoon"},
        },
    }
    post(hook, [other])
    assert hook.get(f"/api/visits/{vid}").json()["feeling"] is None


# Delivery failures and outgoing shapes


def test_failed_delivery_marks_the_outbox_row(hook):
    pid = register(hook)
    approved_with_checkin(hook, pid)
    with db.session() as conn:
        row = conn.execute("SELECT id, payload FROM outbox WHERE kind = 'checkin'").fetchone()
        payload = json.loads(row["payload"]) | {"wamids": ["wamid.sent1"]}
        conn.execute(
            "UPDATE outbox SET status = 'sent', payload = ? WHERE id = ?",
            (json.dumps(payload), row["id"]),
        )
    status = {
        "id": "wamid.sent1",
        "status": "failed",
        "errors": [{"code": 131047, "title": "Re-engagement message"}],
    }
    post(hook, statuses=[status])
    with db.session() as conn:
        after = conn.execute("SELECT status, payload FROM outbox WHERE id = ?", (row["id"],))
        after = after.fetchone()
    assert after["status"] == "failed"
    assert "131047" in json.loads(after["payload"])["error"]


def test_checkin_goes_out_with_buttons_or_template(monkeypatch):
    row = {"kind": "checkin"}
    monkeypatch.delenv("WA_CHECKIN_TEMPLATE", raising=False)
    assert outbox.steps_for(row) == ("template", "buttons")
    monkeypatch.setenv("WA_CHECKIN_TEMPLATE", "parchi_checkin")
    assert outbox.steps_for(row) == ("checkin_template",)

    b = whatsapp.buttons_message("91987", "Ab kaisa?", [("checkin:1:ok", "Theek hoon")])
    assert b["interactive"]["action"]["buttons"][0]["reply"] == {
        "id": "checkin:1:ok",
        "title": "Theek hoon",
    }
    t = whatsapp.checkin_template_message("91987", "parchi_checkin", "Geeta", ["a", "b"])
    comps = t["template"]["components"]
    assert comps[0]["parameters"][0]["text"] == "Geeta"
    assert [c["parameters"][0]["payload"] for c in comps[1:]] == ["a", "b"]


def test_local_number():
    assert whatsapp.local_number("919876500088") == "9876500088"
    assert whatsapp.local_number("+91 98765 00088") == "9876500088"


# Dose reminders on real WhatsApp (plan 0015)


def dose_sent(client, pid):
    approved_with_checkin(client, pid)
    client.put(f"/api/patients/{pid}/reminders", json={"mode": "whatsapp"})
    assert client.post(f"/api/reminders/patient/{pid}/send-now").json()["status"] == "sent"
    msgs = client.get(f"/api/messages/{pid}").json()["messages"]
    return next(m for m in msgs if m["kind"] == "dose_reminder")["payload"]["reminder_id"]


def dose_outcomes(client, pid):
    return [e["outcome"] for e in client.get(f"/api/reminders/patient/{pid}").json()["events"]]


def test_dose_button_on_whatsapp_answers_the_reminder(hook):
    pid = register(hook)
    rid = dose_sent(hook, pid)
    button = {
        "id": "wamid.d1",
        "from": "91" + PHONE,
        "type": "interactive",
        "interactive": {
            "type": "button_reply",
            "button_reply": {"id": f"dose:{rid}:later", "title": "Baad mein"},
        },
    }
    post(hook, [button])
    assert dose_outcomes(hook, pid) == ["not_yet"]


def test_typed_dose_answer_on_whatsapp(hook):
    pid = register(hook)
    dose_sent(hook, pid)
    post(hook, [text("wamid.d2", "haan le li")])
    assert dose_outcomes(hook, pid) == ["taken"]
    assert "haan le li" in [m["text"] for m in replies(hook, pid)]


def test_dose_button_for_someone_else_does_nothing(hook):
    pid = register(hook)
    rid = dose_sent(hook, pid)
    register(hook, phone="9876500089")
    button = {
        "id": "wamid.d3",
        "from": "919876500089",
        "type": "interactive",
        "interactive": {"type": "button_reply", "button_reply": {"id": f"dose:{rid}:yes"}},
    }
    post(hook, [button])
    assert dose_outcomes(hook, pid) == []


# A failed 24-hour message is retried once the patient writes


def failed_row(phone, key, error, payload=None):
    body = {"text": "slip", "error": error, **(payload or {})}
    with db.session() as conn:
        conn.execute(
            """INSERT INTO outbox (clinic_id, kind, to_phone, payload, status, tries, dedupe_key)
               VALUES (1, 'appointment', ?, ?, 'failed', 1, ?)""",
            (phone, json.dumps(body), key),
        )


def outbox_state(key):
    with db.session() as conn:
        r = conn.execute(
            "SELECT status, tries, payload FROM outbox WHERE dedupe_key = ?", (key,)
        ).fetchone()
    return r["status"], r["tries"], json.loads(r["payload"])


def test_reply_requeues_failed_24h_message(hook):
    register(hook)
    failed_row(PHONE, "k-24h", "whatsapp 400 code 131047: re-engage", {"done": ["template"]})
    post(hook, [text("wamid.R1", "hi")])
    status, tries, payload = outbox_state("k-24h")
    assert (status, tries) == ("pending", 0)
    assert "error" not in payload and payload["done"] == ["template"]


def test_reply_leaves_other_failures_and_other_patients(hook):
    register(hook)
    failed_row(PHONE, "k-other", "whatsapp 400 code 131026: not on WhatsApp")
    failed_row("9876500099", "k-else", "whatsapp 400 code 131047: re-engage")
    post(hook, [text("wamid.R2", "hi")])
    assert outbox_state("k-other")[0] == "failed"
    assert outbox_state("k-else")[0] == "failed"
