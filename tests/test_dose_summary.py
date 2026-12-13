"""Check-in answer sends the medicine summary; the doctor's Patients tab links to it."""

from app import db
from tests.test_followups import approved_visit, checkin_sent


def add_doses(vid, pid, outcomes):
    with db.session() as conn:
        item = conn.execute("SELECT id FROM rx_item WHERE visit_id = ?", (vid,)).fetchone()["id"]
        for n, outcome in enumerate(outcomes):
            rid = conn.execute(
                "INSERT INTO reminder (clinic_id, visit_id, due_at, slot, kind) "
                "VALUES (1, ?, ?, 'morning', 'dose') RETURNING id",
                (vid, f"2026-12-1{n} 03:30:00"),
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO dose_event (clinic_id, patient_id, visit_id, rx_item_id, "
                "reminder_id, outcome, source) VALUES (1, ?, ?, ?, ?, ?, 'call')",
                (pid, vid, item, rid, outcome),
            )


def texts(client, pid):
    return [m["text"] for m in client.get(f"/api/messages/{pid}").json()["messages"]]


def test_answer_sends_taken_and_missed_summary(client):
    pid, vid = approved_visit(client, "9876500051", "Seema")
    add_doses(vid, pid, ["taken", "taken", "taken", "not_answered", "not_taken"])
    rid = checkin_sent(client, vid)
    client.post(f"/api/checkins/{rid}/answer", json={"ok": True})
    summary = [t for t in texts(client, pid) if "dawai ka hisaab" in t]
    assert len(summary) == 1
    assert "Dolo 650: 3 li, 2 chhooti" in summary[0]
    assert "Kul 5 dose mein se 3 li, 2 chhooti" in summary[0]


def test_not_ok_says_free_revisit_on_same_parchi(client):
    pid, vid = approved_visit(client, "9876500052", "Anil")
    rid = checkin_sent(client, vid)
    client.post(f"/api/checkins/{rid}/answer", json={"ok": False})
    said = texts(client, pid)
    assert any("muft revisit" in t and "koi extra paisa nahi" in t for t in said)
    assert any("koi jawab record nahi" in t for t in said)  # no reminders were answered
    client.post(f"/api/checkins/{rid}/answer", json={"ok": False})  # double tap sends nothing new
    assert sum("dawai ka hisaab" in t or "koi jawab record" in t for t in texts(client, pid)) == 1


def test_doctor_patients_tab_link_opens_the_summary(client):
    pid, vid = approved_visit(client, "9876500053", "Geeta")
    add_doses(vid, pid, ["taken", "not_answered"])
    links = client.get("/api/patient-summaries").json()
    link = links[str(pid)]
    assert link.startswith("/s/")
    page = client.get(link)
    assert page.status_code == 200
    assert "Dolo 650" in page.text and "Geeta" in page.text
    assert client.get(link[:-3] + "abc").status_code == 404


def test_summary_link_is_its_own_kind(client):
    _, vid = approved_visit(client, "9876500054", "Ravi")
    from app.modules.documents import interfaces as documents

    assert client.get(documents.prescription_link(vid).replace("/p/", "/s/")).status_code == 404
