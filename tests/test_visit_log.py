"""The Patients page's day-by-day log: done visits in a date range, for any signed-in staff."""

from datetime import UTC, datetime, timedelta


def log(client, start: datetime, end: datetime):
    return client.get(f"/api/visit-log?start={start.isoformat()}&end={end.isoformat()}")


def test_log_lists_only_done_visits_newest_first(client):
    now = datetime.now(UTC)
    rows = log(client, now - timedelta(days=90), now + timedelta(minutes=1)).json()
    assert rows, "the demo data has done visits in the last 90 days"
    assert {r["state"] for r in rows} <= {"approved", "given"}
    stamps = [r["approved_at"] for r in rows]
    assert stamps == sorted(stamps, reverse=True)
    assert any(r["medicines"] for r in rows)
    waiting = {v["id"] for v in client.get("/api/queue").json()}
    assert not waiting & {r["id"] for r in rows}


def test_log_range_is_respected(client):
    now = datetime.now(UTC)
    old = log(client, now - timedelta(days=400), now - timedelta(days=399)).json()
    assert old == []
    # An IST offset in the query (the browser's own midnight) is read correctly.
    ist = datetime.now(UTC).astimezone().replace(microsecond=0)
    ok = client.get(
        "/api/visit-log",
        params={"start": (ist - timedelta(days=30)).isoformat(), "end": ist.isoformat()},
    )
    assert ok.status_code == 200


def test_log_rejects_bad_ranges(client):
    now = datetime.now(UTC)
    assert log(client, now, now - timedelta(days=1)).status_code == 422
    assert log(client, now - timedelta(days=200), now).status_code == 422
    assert client.get("/api/visit-log?start=yesterday&end=today").status_code == 422


def test_log_needs_a_signed_in_staff_member(anon):
    now = datetime.now(UTC)
    assert log(anon, now - timedelta(days=1), now).status_code == 401
    anon.post(
        "/api/auth/login",
        json={"role": "compounder", "staff_id": "CMP-001", "password": "demo1234"},
    )
    assert log(anon, now - timedelta(days=1), now).status_code == 200
