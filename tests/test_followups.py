"""Course-end check-in and free follow-up, through the API on a real SQLite file. No mocks."""

from datetime import date, timedelta

from app import config, db
from app.modules.followups import service as followups


def approved_visit(client, phone="9876500021", name="Ravi"):
    pid = client.post("/api/patients/register", json={"phone": phone, "name": name}).json()[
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
    v = client.post(f"/api/visits/{vid}/approve").json()
    assert v["state"] == "approved"
    return pid, vid


def upcoming(client, vid):
    return next(
        (
            c
            for c in client.get("/api/followups").json()["upcoming_checkins"]
            if c["visit_id"] == vid
        ),
        None,
    )


def checkin_sent(client, vid):
    c = upcoming(client, vid)
    assert client.post(f"/api/checkins/{c['reminder_id']}/send-now").status_code == 200
    return c["reminder_id"]


def test_approve_schedules_one_checkin_after_the_course(client):
    _, vid = approved_visit(client)
    c = upcoming(client, vid)
    assert c is not None
    assert c["due_at"] == f"{(config.today() + timedelta(days=5)).isoformat()} 03:30:00"
    client.post(f"/api/visits/{vid}/approve")  # double tap
    with db.session() as conn:
        n = conn.execute(
            "SELECT COUNT(*) FROM reminder WHERE visit_id = ? AND kind = 'checkin'", (vid,)
        ).fetchone()[0]
    assert n == 1


def test_checkin_reaches_the_phone_once(client):
    pid, vid = approved_visit(client)
    rid = checkin_sent(client, vid)
    msgs = client.get(f"/api/messages/{pid}").json()["messages"]
    ask = [m for m in msgs if m["kind"] == "checkin"]
    assert len(ask) == 1
    assert "Ab kaisa lag raha hai?" in ask[0]["text"]
    assert ask[0]["payload"]["options"] == ["Theek hoon", "Abhi theek nahi"]
    assert client.post(f"/api/checkins/{rid}/send-now").status_code == 409


def test_worker_sends_when_due_and_closes_unanswered(client):
    _, vid = approved_visit(client)
    with db.session() as conn:
        assert followups.sweep(conn)["sent"] == 0
        later = config.now() + timedelta(days=6)
        assert followups.sweep(conn, later) == {"sent": 1, "closed": 0}
        assert followups.sweep(conn, later) == {"sent": 0, "closed": 0}
        done = followups.sweep(conn, later + timedelta(days=3))
        assert done["closed"] == 1
        feeling = conn.execute("SELECT feeling FROM visit WHERE id = ?", (vid,)).fetchone()[0]
    assert feeling == "no_reply"


def test_theek_hoon_needs_no_booking(client):
    _, vid = approved_visit(client)
    rid = checkin_sent(client, vid)
    client.post(f"/api/checkins/{rid}/answer", json={"ok": True})
    assert client.get(f"/api/visits/{vid}").json()["feeling"] == "ok"
    assert client.get("/api/followups").json()["needs_booking"] == []
    r = client.post(
        f"/api/followups/{vid}/book",
        json={"slot_date": (date.today() + timedelta(days=1)).isoformat(), "session": "subah"},
    )
    assert r.status_code == 409


def test_not_ok_then_compounder_books_once(client):
    pid, vid = approved_visit(client)
    rid = checkin_sent(client, vid)
    client.post(f"/api/checkins/{rid}/answer", json={"ok": False})
    assert client.get(f"/api/visits/{vid}").json()["feeling"] == "not_ok"
    needs = client.get("/api/followups").json()["needs_booking"]
    assert [n["visit_id"] for n in needs] == [vid]

    tomorrow = (config.today() + timedelta(days=1)).isoformat()
    a = client.post(
        f"/api/followups/{vid}/book", json={"slot_date": tomorrow, "session": "shaam"}
    ).json()
    assert (a["token_no"], a["fee_paise"], a["status"]) == (1, 0, "booked")
    again = client.post(
        f"/api/followups/{vid}/book", json={"slot_date": tomorrow, "session": "shaam"}
    )
    assert again.status_code == 409

    msgs = client.get(f"/api/messages/{pid}").json()["messages"]
    assert any(m["direction"] == "in" and m["text"] == "Abhi theek nahi" for m in msgs)
    assert any("token number 1" in (m["text"] or "").lower() for m in msgs)


def test_booking_outside_window_is_refused(client):
    _, vid = approved_visit(client)
    rid = checkin_sent(client, vid)
    client.post(f"/api/checkins/{rid}/answer", json={"ok": False})
    late = (config.today() + timedelta(days=5 + followups.WINDOW_DAYS + 1)).isoformat()
    r = client.post(f"/api/followups/{vid}/book", json={"slot_date": late, "session": "subah"})
    assert r.status_code == 422


def test_followup_visit_links_to_old_parchi(client):
    pid, vid = approved_visit(client)
    rid = checkin_sent(client, vid)
    client.post(f"/api/checkins/{rid}/answer", json={"ok": False})
    tomorrow = (config.today() + timedelta(days=1)).isoformat()
    client.post(f"/api/followups/{vid}/book", json={"slot_date": tomorrow, "session": "subah"})

    new = client.post(f"/api/patients/{pid}/queue").json()
    assert new["parent_visit_id"] == vid
    row = next(q for q in client.get("/api/queue").json() if q["id"] == new["id"])
    assert row["followup"]["free"] is True
    assert row["followup"]["visit_id"] == vid
    assert "Abhi theek nahi" in row["followup"]["replies"]
    assert client.get("/api/followups").json()["booked"] == []  # arrived, no longer waiting
