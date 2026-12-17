"""What the screens count matches what they list: queue ownership, today's numbers, accuracy,
receiving stock. Each test goes through the real routes and a real temp database."""

from app.db import session
from tests.test_history_link import approved_visit


def test_starting_an_unassigned_visit_makes_it_the_doctors(client):
    pid = client.post(
        "/api/patients/register", json={"phone": "9876544401", "name": "Asha"}
    ).json()["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    assert client.get(f"/api/visits/{vid}").json()["doctor_id"] is None
    client.post(f"/api/visits/{vid}/start")
    owner = client.get(f"/api/visits/{vid}").json()["doctor_id"]
    with session() as conn:
        role = conn.execute("SELECT role FROM staff WHERE id = ?", (owner,)).fetchone()["role"]
    assert role == "doctor"


def test_done_today_counts_the_approved_visit_for_everyone(client):
    before = client.get("/api/stats").json()["approved_today"]
    approved_visit(client, phone="9876544402")
    st = client.get("/api/stats").json()
    assert st["approved_today"] == before + 1
    client.sign_in("compounder")
    assert client.get("/api/stats").json()["approved_today"] >= st["approved_today"]


def test_accuracy_counts_each_drafted_medicine_once(client):
    approved_visit(client, phone="9876544403")
    st = client.get("/api/stats").json()
    assert st["drafted_items"] >= 1
    assert 0 <= st["drug_name_corrections"] <= st["drafted_items"]
    assert st["drug_name_error_rate"] == round(
        100 * st["drug_name_corrections"] / st["drafted_items"], 1
    )


def test_receiving_a_batch_adds_stock_through_the_ledger(client):
    shelf = client.get("/api/shelf").json()
    dolo = next(m for m in shelf if m["brand"] == "Dolo 650")
    r = client.post(
        f"/api/shelf/medicines/{dolo['id']}/batches",
        json={"batch_no": "d-new 1", "expiry": "2030-01-31", "qty": 25},
    )
    assert r.status_code == 200, r.text
    assert r.json()["stock"] == dolo["stock"] + 25
    top = client.get("/api/shelf/ledger").json()[0]
    assert (top["brand"], top["batch_no"], top["delta"], top["reason"]) == (
        "Dolo 650",
        "D-NEW 1",
        25,
        "received",
    )
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM audit WHERE action = 'receive_batch'").fetchone()[
            0
        ]


def test_receiving_refuses_expired_or_silly_batches(client):
    mid = client.get("/api/shelf").json()[0]["id"]
    url = f"/api/shelf/medicines/{mid}/batches"
    assert (
        client.post(url, json={"batch_no": "X1", "expiry": "2020-01-01", "qty": 5}).status_code
        == 422
    )
    assert (
        client.post(url, json={"batch_no": "X1", "expiry": "2030-01-01", "qty": 0}).status_code
        == 422
    )
    assert (
        client.post(url, json={"batch_no": "", "expiry": "2030-01-01", "qty": 5}).status_code == 422
    )
    assert client.post(url, json={"batch_no": "X2", "expiry": "soon", "qty": 5}).status_code == 422


def test_only_the_pharmacist_receives_stock(client):
    mid = client.get("/api/shelf").json()[0]["id"]
    client.sign_in("doctor")
    r = super(type(client), client).request(
        "POST",
        f"/api/shelf/medicines/{mid}/batches",
        json={"batch_no": "X3", "expiry": "2030-01-01", "qty": 5},
    )
    assert r.status_code == 403
