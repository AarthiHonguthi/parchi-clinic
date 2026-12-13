"""Dose reminders (plan 0015): yes/no understanding, Saathi's fixed lines, the add-only history.
Real SQLite, no mocks."""

import sqlite3

import pytest

from app import db
from app.modules.reminders import intents, lines


@pytest.mark.parametrize(
    "said",
    [
        "haan",
        "Haan, le li",
        "ji haan kha li",
        "हाँ ले ली",
        "avunu",
        "vesukunnanu",
        "అవును వేసుకున్నాను",
        "yes I took it",
        "done",
    ],
)
def test_yes(said):
    assert intents.classify(said) == "yes"


@pytest.mark.parametrize(
    "said",
    [
        "nahi",
        "nahi liya",  # has "liya" but means no: no is checked before yes
        "नहीं",
        "bhool gaya",
        "ledu",
        "vesukoledu",  # starts like a yes word, means no
        "వేసుకోలేదండి",
        "no",
        "I forgot",
    ],
)
def test_no(said):
    assert intents.classify(said) == "no"


@pytest.mark.parametrize(
    "said",
    [
        "baad mein le lungi",
        "abhi nahi, thodi der mein",  # has "nahi" but means later: later is checked first
        "अभी नहीं",
        "tarvata vesukuntanu",
        "ఇంకా లేదు",  # has "ledu" but means not yet
        "not yet",
        "I will take it later",
    ],
)
def test_later_is_not_yet(said):
    assert intents.classify(said) == "later"


@pytest.mark.parametrize("said", ["", "   ", "namaste", "kaun bol raha hai", "hello?"])
def test_unclear_is_none_never_a_guess(said):
    assert intents.classify(said) is None


def test_fallback_without_key_stays_unclear(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert intents.classify_with_fallback("mujhe yaad nahi aa raha kya hua") == "no"
    assert intents.classify_with_fallback("kaun bol raha hai") is None


def test_lines_are_fixed_and_filled():
    med = "Ye safed goli, Azithral 500, khane ke baad."
    greet = lines.say("greet", "hi", 0, name="Lakshmi", clinic="Sai Clinic", slot="Subah")
    assert greet.startswith("Namaste Lakshmi ji, main Sai Clinic se Saathi bol rahi hoon.")
    assert lines.say("ask", "hi", 0, drug="Azithral 500") == "Azithral 500 le li?"
    assert lines.say("yes", "te", 0) == "చాలా మంచిది."
    assert med in lines.say("no", "en", 0, med=med)
    # Same seed, same words: the call never changes between runs.
    assert lines.say("bye", "te", 7) == lines.say("bye", "te", 7)


def test_every_language_has_every_line():
    keys = set(lines.LINES["hi"])
    for lang in ("te", "en"):
        assert set(lines.LINES[lang]) == keys
    for lang in ("te", "hi", "en"):
        for key in ("took", "not_yet", "not_taken"):
            assert len(lines.say(key, lang)) <= 20  # WhatsApp button title limit


def test_unknown_language_falls_back():
    assert lines.lang_of("kn") == "en"
    assert lines.lang_of(None) == "hi"
    assert lines.slot_name("night", "te") == "రాత్రి"


def test_dose_history_is_add_only(client):
    pid = client.post(
        "/api/patients/register", json={"phone": "9876500031", "name": "Lakshmi"}
    ).json()["patient"]["id"]
    with db.session() as conn:
        row = conn.execute("SELECT reminder_mode FROM patient WHERE id = ?", (pid,)).fetchone()
        assert row["reminder_mode"] == "none"  # nobody gets reminders until they choose
        vid = conn.execute(
            "INSERT INTO visit (clinic_id, patient_id) VALUES (1, ?) RETURNING id", (pid,)
        ).fetchone()[0]
        item = conn.execute(
            "INSERT INTO rx_item (clinic_id, visit_id, heard) VALUES (1, ?, 'x') RETURNING id",
            (vid,),
        ).fetchone()[0]
        rid = conn.execute(
            "INSERT INTO reminder (clinic_id, visit_id, due_at, slot, kind) "
            "VALUES (1, ?, '2026-12-13 02:30:00', 'morning', 'dose') RETURNING id",
            (vid,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO dose_event (clinic_id, patient_id, visit_id, rx_item_id, reminder_id, "
            "outcome, source) VALUES (1, ?, ?, ?, ?, 'taken', 'call')",
            (pid, vid, item, rid),
        )
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("UPDATE dose_event SET outcome = 'missed'")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("DELETE FROM dose_event")
        conn.execute(
            "INSERT INTO call_attempt (clinic_id, reminder_id, patient_id, attempt) "
            "VALUES (1, ?, ?, 1)",
            (rid, pid),
        )
        with pytest.raises(sqlite3.IntegrityError):  # never a second "call 1"
            conn.execute(
                "INSERT INTO call_attempt (clinic_id, reminder_id, patient_id, attempt) "
                "VALUES (1, ?, ?, 1)",
                (rid, pid),
            )
        with pytest.raises(sqlite3.IntegrityError):  # never a third call
            conn.execute(
                "INSERT INTO call_attempt (clinic_id, reminder_id, patient_id, attempt) "
                "VALUES (1, ?, ?, 3)",
                (rid, pid),
            )


# ---------- end to end (plan 0015) ----------

from datetime import timedelta  # noqa: E402 - grouped with the flow tests below

from app import config  # noqa: E402
from app.modules.reminders import agent  # noqa: E402
from app.modules.reminders import service as reminders  # noqa: E402


def approved(client, phone="9876500041", name="Lakshmi", mode="call", language="hi", two=False):
    pid = client.post(
        "/api/patients/register", json={"phone": phone, "name": name, "language": language}
    ).json()["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(
        f"/api/visits/{vid}/lines",
        json={"speaker": "Doctor", "text": "Dolo 650 subah shaam khane ke baad paanch din"},
    )
    if two:
        client.post(
            f"/api/visits/{vid}/lines",
            json={"speaker": "Doctor", "text": "Pan 40 subah shaam khane se pehle paanch din"},
        )
    client.post(f"/api/visits/{vid}/end")
    assert client.post(f"/api/visits/{vid}/approve").json()["state"] == "approved"
    if mode:
        r = client.put(f"/api/patients/{pid}/reminders", json={"mode": mode})
        assert r.status_code == 200, r.text
        assert r.json()["reminder_mode_at"]  # the choice time is the consent record
    return pid, vid


def sweep_at(seconds):
    with db.session() as conn:
        return reminders.sweep(conn, config.now() + timedelta(seconds=seconds))


def attempts(pid):
    with db.session() as conn:
        rows = conn.execute(
            "SELECT attempt, status FROM call_attempt WHERE patient_id = ? ORDER BY attempt",
            (pid,),
        ).fetchall()
    return [(r["attempt"], r["status"]) for r in rows]


def test_approve_schedules_dose_times_but_nothing_rings_without_a_choice(client):
    pid, vid = approved(client, mode=None)
    with db.session() as conn:
        rows = conn.execute(
            "SELECT slot, item_ids FROM reminder WHERE visit_id = ? AND kind = 'dose'", (vid,)
        ).fetchall()
    assert rows and {r["slot"] for r in rows} <= {"morning", "night"}  # subah shaam
    assert client.post(f"/api/reminders/patient/{pid}/send-now").status_code == 409
    assert client.get(f"/api/calls/incoming/{pid}").json()["call"] is None


def ring_and_pick_up(client, pid):
    client.post(f"/api/reminders/patient/{pid}/send-now")
    call = client.get(f"/api/calls/incoming/{pid}").json()["call"]
    first = client.post(f"/api/calls/{call['call_id']}/pickup").json()
    return call, first


def say_(client, cid, text=None, answer=None):
    body = {"answer": answer} if answer else {"text": text}
    return client.post(f"/api/calls/{cid}/reply", json=body).json()


def outcomes(client, pid):
    h = client.get(f"/api/reminders/patient/{pid}").json()
    return {e["medicine"]: e["outcome"] for e in h["events"]}


def test_clear_answer_is_saved_at_once_without_asking_again(client):
    """12 Dec phone test: after a clear 'haan le li' Saathi must not read it back and ask
    'sahi hai?'. She thanks the patient and the call ends."""
    pid, _ = approved(client)
    call, first = ring_and_pick_up(client, pid)
    assert call["caller"].startswith("Saathi") and call["lang"] == "hi"
    assert first["lines"][0]["text"].startswith("Namaste Lakshmi ji")
    assert "Dolo" in first["lines"][1]["text"]
    cid = call["call_id"]
    out = say_(client, cid, "haan le li na")  # the Hindi tag "na" is not a no
    assert out["done"] is True
    said = [x["text"] for x in out["lines"]]
    assert said[0].startswith(("Bahut achha", "Bahut badhiya", "Shabaash"))
    assert "sahi" not in " ".join(said).lower()
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert [e["outcome"] for e in h["events"]] == ["taken"]
    assert h["events"][0]["said_text"] == "haan le li na"
    assert attempts(pid) == [(1, "ended")]  # answered: no second call
    sweep_at(1000)
    assert attempts(pid) == [(1, "ended")]


def test_two_medicines_in_one_sentence(client):
    pid, _ = approved(client, phone="9876500048", two=True)
    call, first = ring_and_pick_up(client, pid)
    assert "Dolo" in first["lines"][1]["text"] and "Pan 40" in first["lines"][1]["text"]
    assert first["lines"][1]["text"] == "Dolo 650 aur Pan 40. Ye dawaiyan le li?"  # short
    cid = call["call_id"]
    out = say_(client, cid, "dolo le li, pan baad mein")
    assert out["done"] is True
    said = " ".join(x["text"] for x in out["lines"])
    assert "Dolo 650 le li, achha." in said  # a word for the one taken
    assert "Pan 40" in said and "bhooliyega" in said  # gentle reminder
    assert outcomes(client, pid) == {"Dolo 650": "taken", "Pan 40": "not_yet"}


def test_short_answer_covers_all_medicines(client):
    pid, _ = approved(client, phone="9876500049", two=True)
    call, _ = ring_and_pick_up(client, pid)
    out = say_(client, call["call_id"], "sab baad mein lungi")
    assert out["done"] is True
    assert outcomes(client, pid) == {"Dolo 650": "not_yet", "Pan 40": "not_yet"}
    assert "Dolo" in " ".join(x["text"] for x in out["lines"])  # repeats how to take it


def test_keypad_or_button_answer_ends_the_call(client):
    pid, _ = approved(client, phone="9876500051", two=True)
    call, _ = ring_and_pick_up(client, pid)
    out = say_(client, call["call_id"], answer="yes")
    assert out["done"] is True
    assert outcomes(client, pid) == {"Dolo 650": "taken", "Pan 40": "taken"}


def test_one_medicine_named_asks_about_the_other(client):
    pid, _ = approved(client, phone="9876500050", two=True)
    call, _ = ring_and_pick_up(client, pid)
    cid = call["call_id"]
    out = say_(client, cid, "dolo le li")
    assert out["done"] is False and "Pan 40" in out["lines"][0]["text"]
    assert out["medicines"][0]["outcome"] == "taken" and out["medicines"][1]["outcome"] is None
    out = say_(client, cid, "nahi")
    assert out["done"] is True
    said = " ".join(x["text"] for x in out["lines"])
    assert said.count("Koi baat nahi") == 1 and "aage badhte" not in said
    assert outcomes(client, pid) == {"Dolo 650": "taken", "Pan 40": "not_taken"}


def test_agent_asks_once_more_then_marks_unclear():
    state, _ = agent.opening(1)
    out = agent.step(state, 1, {})
    assert out["say"] == [("again", None), ("ask_all", None)] and out["record"] is None
    out = agent.step(out["state"], 1, {})
    assert out["record"] == {0: "unclear"} and out["done"] is True
    assert out["say"] == [("skip", None), ("bye", None)]


def test_agent_keeps_clear_answers_when_the_rest_stays_unclear():
    state, _ = agent.opening(2)
    out = agent.step(state, 2, {"items": {0: "yes"}})
    assert out["say"] == [("ask_some", [1])]
    out = agent.step(out["state"], 2, {})
    out = agent.step(out["state"], 2, {})
    assert out["done"] is True and out["record"] == {0: "taken", 1: "unclear"}
    assert out["say"] == [("said_taken", 0), ("skip", None), ("bye", None)]


def test_a_question_is_explained_never_recorded():
    """'kaunsi dawai?' is not an answer: Saathi says it again and nothing is saved."""
    state, _ = agent.opening(1)
    out = agent.step(state, 1, {"items": {}, "question": True})
    assert out["say"] == [("explain", None), ("ask_all", None)] and out["record"] is None
    assert out["state"]["tries"] == 0  # asking is not a failed answer
    out = agent.step(out["state"], 1, {"items": {0: "yes"}})
    assert out["done"] is True and out["record"] == {0: "taken"}


def test_understanding_without_a_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    names = ["Crocin 500", "Aspirin 325"]

    def heard(text):
        return intents.understand(text, names, [0, 1])

    assert heard("crocin aur aspirin le li")["items"] == {0: "yes", 1: "yes"}
    assert heard("crocin li, aspirin baad mein")["items"] == {0: "yes", 1: "later"}
    assert heard("aspirin nahi li")["items"] == {1: "no"}
    assert heard("avunu")["items"] == {0: "yes", 1: "yes"}
    assert heard("rendu vesukunnanu")["items"] == {0: "yes", 1: "yes"}
    # A long sentence with no medicine named and no "all": not read, asked again.
    assert heard("ek li thi subah mein phir dopahar ko yaad nahi")["items"] == {}
    assert heard("hello?")["items"] == {}


def test_missed_call_rings_once_more_after_the_gap_then_not_answered(client, monkeypatch):
    monkeypatch.setenv("REMINDER_RING_SECONDS", "30")
    monkeypatch.setenv("REMINDER_RETRY_SECONDS", "300")
    pid, _ = approved(client, phone="9876500043")
    client.post(f"/api/reminders/patient/{pid}/send-now")
    assert attempts(pid) == [(1, "ringing")]
    sweep_at(31)
    assert attempts(pid) == [(1, "no_answer")]
    sweep_at(31 + 200)  # gap not over yet
    assert attempts(pid) == [(1, "no_answer")]
    sweep_at(31 + 301)
    assert attempts(pid) == [(1, "no_answer"), (2, "ringing")]
    sweep_at(31 + 301 + 31)
    sweep_at(31 + 301 + 32)
    assert attempts(pid) == [(1, "no_answer"), (2, "no_answer")]
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert [e["outcome"] for e in h["events"]] == ["not_answered"]
    first = h["events"][0]["reminder_id"]
    for s in (2000, 4000, 9000):  # never a third call, however often the worker runs
        sweep_at(s)
    with db.session() as conn:  # only this reminder: a later dose time may ring on its own
        n = conn.execute("SELECT COUNT(*) FROM call_attempt WHERE reminder_id = ?", (first,))
        assert n.fetchone()[0] == 2


def test_declined_call_counts_as_missed(client, monkeypatch):
    monkeypatch.setenv("REMINDER_RETRY_SECONDS", "20")
    pid, _ = approved(client, phone="9876500044")
    client.post(f"/api/reminders/patient/{pid}/send-now")
    cid = client.get(f"/api/calls/incoming/{pid}").json()["call"]["call_id"]
    client.post(f"/api/calls/{cid}/decline")
    sweep_at(21)
    assert attempts(pid) == [(1, "no_answer"), (2, "ringing")]


def test_both_mode_sends_whatsapp_after_two_missed_calls(client, monkeypatch):
    monkeypatch.setenv("REMINDER_RETRY_SECONDS", "20")
    pid, _ = approved(client, phone="9876500045", mode="both")
    client.post(f"/api/reminders/patient/{pid}/send-now")
    sweep_at(31)
    sweep_at(52)
    sweep_at(84)
    sweep_at(85)
    thread = client.get(f"/api/messages/{pid}").json()
    msg = next(m for m in thread["messages"] if m["kind"] == "dose_reminder")
    assert msg["payload"]["options"] == ["Le li ✓", "Baad mein", "Nahi li"]
    rid = msg["payload"]["reminder_id"]
    r = client.post(f"/api/doses/{rid}/answer", json={"patient_id": pid, "answer": "later"})
    assert r.json()["heard"] == "later"
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert [e["outcome"] for e in h["events"]] == ["not_yet"]
    again = client.post(f"/api/doses/{rid}/answer", json={"patient_id": pid, "answer": "yes"})
    assert again.status_code == 409  # first answer wins, history never rewritten


def test_whatsapp_mode_typed_reply_and_no_reply(client, monkeypatch):
    pid, _ = approved(client, phone="9876500046", mode="whatsapp", language="te")
    client.post(f"/api/reminders/patient/{pid}/send-now")
    assert attempts(pid) == []  # WhatsApp only: no call
    thread = client.get(f"/api/messages/{pid}").json()
    msg = next(m for m in thread["messages"] if m["kind"] == "dose_reminder")
    assert msg["text"].startswith("నమస్తే Lakshmi గారు")
    rid = msg["payload"]["reminder_id"]
    other = client.post(f"/api/doses/{rid}/answer", json={"patient_id": pid + 99, "text": "avunu"})
    assert other.status_code == 404  # not this patient's reminder
    unread = client.post(f"/api/doses/{rid}/answer", json={"patient_id": pid, "text": "hmm"})
    assert unread.json()["heard"] is None  # never guessed, stays open
    ok = client.post(f"/api/doses/{rid}/answer", json={"patient_id": pid, "text": "అవును"})
    assert ok.json()["heard"] == "yes"
    # A second reminder nobody answers closes as not_answered after the reply window.
    monkeypatch.setenv("REMINDER_REPLY_MINUTES", "1")
    client.post(f"/api/reminders/patient/{pid}/send-now")
    sweep_at(61)
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert sorted(e["outcome"] for e in h["events"]) == ["not_answered", "taken"]


def test_hang_up_mid_call_is_not_answered(client):
    pid, _ = approved(client, phone="9876500047")
    client.post(f"/api/reminders/patient/{pid}/send-now")
    cid = client.get(f"/api/calls/incoming/{pid}").json()["call"]["call_id"]
    client.post(f"/api/calls/{cid}/pickup")
    client.post(f"/api/calls/{cid}/hangup")
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert [e["outcome"] for e in h["events"]] == ["not_answered"]
    assert client.post(f"/api/calls/{cid}/reply", json={"text": "haan"}).status_code == 409


def test_staff_reminder_routes_need_sign_in(anon):
    for method, path in [
        ("put", "/api/patients/1/reminders"),
        ("get", "/api/reminders/live"),
        ("get", "/api/reminders/patient/1"),
        ("post", "/api/reminders/patient/1/send-now"),
    ]:
        assert getattr(anon, method)(path).status_code == 401, path


# ---------- real calls through Twilio (webhooks only; no network in tests) ----------

import base64  # noqa: E402
import hashlib  # noqa: E402
import hmac  # noqa: E402

PUBLIC = "https://demo.example.com"


def signed(client, path, params):
    """POST like Twilio does: form body plus X-Twilio-Signature over the public URL."""
    payload = PUBLIC + path + "".join(k + params[k] for k in sorted(params))
    sig = base64.b64encode(hmac.new(b"test-token", payload.encode(), hashlib.sha1).digest())
    return client.post(path, data=params, headers={"X-Twilio-Signature": sig.decode()})


def real_call(client, monkeypatch, phone):
    pid, _ = approved(client, phone=phone)
    client.post(f"/api/reminders/patient/{pid}/send-now")  # no keys yet: rings in the app
    with db.session() as conn:  # pretend Twilio dialled it
        conn.execute("UPDATE call_attempt SET transport = 'twilio', ext_id = 'CA1'")
        cid = conn.execute("SELECT id FROM call_attempt WHERE patient_id = ?", (pid,)).fetchone()[0]
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "test-token")
    monkeypatch.setenv("PUBLIC_URL", PUBLIC)
    return pid, cid


def test_twilio_webhooks_need_twilio_signature(client, monkeypatch):
    _, cid = real_call(client, monkeypatch, "9876500051")
    r = client.post(f"/api/voice/{cid}/answer", data={"CallStatus": "in-progress"})
    assert r.status_code == 401
    r = client.post(
        f"/api/voice/{cid}/answer", data={"A": "1"}, headers={"X-Twilio-Signature": "forged"}
    )
    assert r.status_code == 401


def test_real_call_answered_with_keypad(client, monkeypatch):
    pid, cid = real_call(client, monkeypatch, "9876500052")
    assert client.get(f"/api/calls/incoming/{pid}").json()["call"] is None  # not on the web page
    r = signed(client, f"/api/voice/{cid}/answer", {"CallSid": "CA1"})
    assert r.status_code == 200
    assert "Namaste Lakshmi ji" in r.text and "<Gather" in r.text
    assert f"{PUBLIC}/api/voice/{cid}/listen" in r.text
    assert "3 dabaiye" not in r.text  # speech first, no keypad menu
    r = signed(client, f"/api/voice/{cid}/listen", {"CallSid": "CA1", "Digits": "2"})
    assert "Dolo" in r.text and "<Hangup/>" in r.text  # later: a gentle reminder, then bye
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert [e["outcome"] for e in h["events"]] == ["not_yet"]
    signed(client, f"/api/voice/{cid}/status", {"CallSid": "CA1", "CallStatus": "completed"})
    assert attempts(pid) == [(1, "ended")]


def test_real_call_speech_answer_and_silence(client, monkeypatch):
    monkeypatch.setenv("TWILIO_SPEECH_LANGS", "hi")
    pid, cid = real_call(client, monkeypatch, "9876500053")
    r = signed(client, f"/api/voice/{cid}/answer", {"CallSid": "CA1"})
    assert 'hints="Dolo 650"' in r.text  # medicine names help Twilio hear them
    r = signed(client, f"/api/voice/{cid}/listen", {"CallSid": "CA1"})  # silence
    again = [x.lower() for x in lines.LINES["hi"]["again"]]
    assert any(x in r.text.lower() for x in again) and "<Gather" in r.text  # asks once more
    assert "3 dabaiye" in r.text  # now the keypad is offered too
    r = signed(client, f"/api/voice/{cid}/listen", {"CallSid": "CA1", "SpeechResult": "हाँ"})
    assert "<Hangup/>" in r.text  # a clear answer: no read-back, no second question
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert [e["outcome"] for e in h["events"]] == ["taken"]


def test_real_call_not_picked_up_retries(client, monkeypatch):
    monkeypatch.setenv("REMINDER_RETRY_SECONDS", "20")
    pid, cid = real_call(client, monkeypatch, "9876500054")
    signed(client, f"/api/voice/{cid}/status", {"CallSid": "CA1", "CallStatus": "no-answer"})
    assert attempts(pid) == [(1, "no_answer")]
    sweep_at(21)  # call 2; Twilio is not configured in tests, so it rings in the app
    assert attempts(pid) == [(1, "no_answer"), (2, "ringing")]


def test_trial_key_never_pressed_counts_as_missed(client, monkeypatch):
    pid, cid = real_call(client, monkeypatch, "9876500055")
    signed(client, f"/api/voice/{cid}/status", {"CallSid": "CA1", "CallStatus": "completed"})
    assert attempts(pid) == [(1, "no_answer")]


# ---------- the patient's own times (asked at registration) ----------


def due_times(pid):
    with db.session() as conn:
        rows = conn.execute(
            "SELECT slot, due_at FROM reminder WHERE patient_id = ? AND kind = 'dose' "
            "AND status = 'pending'",
            (pid,),
        ).fetchall()
    return {(r["slot"], r["due_at"][11:]) for r in rows}


def test_default_times_are_9am_and_9pm(client):
    pid, _ = approved(client, phone="9876500061", mode=None)
    assert due_times(pid) <= {("morning", "03:30:00"), ("night", "15:30:00")}  # IST 9 am, 9 pm
    assert due_times(pid)


def test_chosen_times_are_used_and_changes_move_planned_reminders(client):
    pid = client.post(
        "/api/patients/register", json={"phone": "9876500062", "name": "Meena"}
    ).json()["patient"]["id"]
    r = client.put(
        f"/api/patients/{pid}/reminders",
        json={
            "mode": "call",
            "times": {"morning": "07:30", "afternoon": "14:00", "night": "22:00"},
        },
    )
    assert r.status_code == 200
    assert (r.json()["remind_morning"], r.json()["remind_night"]) == ("07:30", "22:00")
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(
        f"/api/visits/{vid}/lines",
        json={"speaker": "Doctor", "text": "Dolo 650 subah shaam khane ke baad paanch din"},
    )
    client.post(f"/api/visits/{vid}/end")
    client.post(f"/api/visits/{vid}/approve")
    assert due_times(pid) <= {("morning", "02:00:00"), ("night", "16:30:00")}  # 7:30 am, 10 pm
    client.put(f"/api/patients/{pid}/reminders", json={"mode": "call", "times": {"night": "20:15"}})
    assert ("night", "14:45:00") in due_times(pid)  # moved to 8:15 pm
    assert ("night", "16:30:00") not in due_times(pid)
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert h["times"] == {"morning": "07:30", "afternoon": "14:00", "night": "20:15"}


@pytest.mark.parametrize(
    "times", [{"night": "25:00"}, {"morning": "09:75"}, {"night": "9pm"}, {"lunch": "13:00"}]
)
def test_only_real_clock_times_are_refused(client, times):
    pid = client.post(
        "/api/patients/register", json={"phone": "9876500063", "name": "Kavya"}
    ).json()["patient"]["id"]
    r = client.put(f"/api/patients/{pid}/reminders", json={"mode": "call", "times": times})
    assert r.status_code == 400


def test_any_clock_time_is_allowed_for_any_dose(client):
    """The patient's routine decides, not our idea of 'afternoon' (5 pm lunch, night shifts)."""
    pid = client.post(
        "/api/patients/register", json={"phone": "9876500064", "name": "Kavya"}
    ).json()["patient"]["id"]
    times = {"morning": "04:30", "afternoon": "17:00", "night": "23:45"}
    r = client.put(f"/api/patients/{pid}/reminders", json={"mode": "call", "times": times})
    assert r.status_code == 200, r.text


def test_trial_webhook_without_matching_signature_needs_the_real_call_id(client, monkeypatch):
    pid, cid = real_call(client, monkeypatch, "9876500056")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC123")
    path = f"/api/voice/{cid}/answer"
    assert client.post(path, data={"CallSid": "CA-guess", "AccountSid": "AC123"}).status_code == 401
    assert client.post(path, data={"CallSid": "CA1", "AccountSid": "AC999"}).status_code == 401
    ok = client.post(path, data={"CallSid": "CA1", "AccountSid": "AC123"})
    assert ok.status_code == 200 and "<Gather" in ok.text


def test_send_now_replaces_a_whatsapp_reminder_still_waiting(client):
    pid, _ = approved(client, phone="9876500064", mode="whatsapp")
    first = client.post(f"/api/reminders/patient/{pid}/send-now").json()
    second = client.post(f"/api/reminders/patient/{pid}/send-now").json()
    assert second["id"] != first["id"] and second["status"] == "sent"
    h = client.get(f"/api/reminders/patient/{pid}").json()
    assert [e["outcome"] for e in h["events"]] == ["not_answered"]  # the first one, closed


def test_live_list_is_newest_dose_time_first_not_insert_order(client):
    """13 Dec: seeded reminders with higher ids but older dose times filled the 20-row panel and
    hid the call that had just happened. The panel orders by dose time."""
    pid, _ = approved(client, phone="9876500077", name="Order")
    client.post(f"/api/reminders/patient/{pid}/send-now")
    with db.session() as conn:
        vid = conn.execute("SELECT visit_id FROM reminder WHERE patient_id = ?", (pid,)).fetchone()
        for days_ago in range(1, 25):  # inserted after, so higher ids, but days older
            conn.execute(
                """INSERT INTO reminder (clinic_id, visit_id, patient_id, due_at, slot, kind,
                   item_ids, status) VALUES (1, ?, ?, datetime('now', ?), 'morning', 'dose',
                   '[]', 'done')""",
                (vid["visit_id"], pid, f"-{days_ago} days"),
            )
    live = client.get("/api/reminders/live").json()
    assert len(live) == 20
    assert live[0]["status"] == "calling"  # the one just started is on top
    dues = [r["due_at"] for r in live]
    assert dues == sorted(dues, reverse=True)
