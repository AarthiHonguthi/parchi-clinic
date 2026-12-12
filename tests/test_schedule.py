"""The clinic calendar: booking, roles, arrival into the doctor's queue."""

from datetime import UTC, datetime, timedelta


def week(client):
    start = datetime.now(UTC) - timedelta(days=2)
    end = start + timedelta(days=9)
    return client.get(f"/api/schedule?start={start.isoformat()}&end={end.isoformat()}").json()


def test_demo_week_has_appointments(client):
    assert len(week(client)) >= 8


def test_book_then_arrive_puts_patient_in_queue(client):
    when = (datetime.now(UTC) + timedelta(days=5)).replace(hour=6, minute=5, second=0)
    b = client.post(
        "/api/schedule",
        json={"patient_id": 1, "starts_at": when.isoformat(), "minutes": 15, "kind": "review"},
    ).json()
    assert b["status"] == "booked" and b["name"] == "Shanti Devi"
    clash = client.post("/api/schedule", json={"patient_id": 2, "starts_at": when.isoformat()})
    assert clash.status_code == 409
    arrived = client.post(f"/api/schedule/{b['id']}/status", json={"status": "arrived"}).json()
    assert arrived["status"] == "arrived" and arrived["visit_id"]
    queue_ids = [v["id"] for v in client.get("/api/queue").json()]
    assert arrived["visit_id"] in queue_ids


def test_doctor_reads_but_cannot_book_and_pharmacist_cannot_see(anon):
    def sign_in(role, sid):
        anon.post("/api/auth/login", json={"role": role, "staff_id": sid, "password": "demo1234"})

    now = datetime.now(UTC)
    rng = f"start={now.isoformat()}&end={(now + timedelta(days=1)).isoformat()}"
    sign_in("doctor", "DR-001")
    assert anon.get(f"/api/schedule?{rng}").status_code == 200
    assert (
        anon.post("/api/schedule", json={"patient_id": 1, "starts_at": now.isoformat()}).status_code
        == 403
    )
    sign_in("pharmacist", "PH-001")
    assert anon.get(f"/api/schedule?{rng}").status_code == 403
