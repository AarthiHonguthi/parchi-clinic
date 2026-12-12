"""Hospitals as the top entity, the appointment slip on WhatsApp, and referrals between
hospitals (plan 0013). Real endpoints, real temp database."""

from fastapi.testclient import TestClient

from app import db

DEMO = {"mode": "join", "code": "HSP-1001", "join_code": "246810"}


def new_hospital(c, name="Sunrise Hospital", phone="9000000011", role="doctor"):
    r = c.post(
        "/api/auth/signup",
        json={
            "name": "Dr. Kiran Shah",
            "role": role,
            "phone": phone,
            "password": "kiran123",
            "specialization": "Pediatrician",
            "fee_rupees": 400,
            "hospital": {"mode": "new", "name": name, "address": "MG Road"},
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


def register_and_queue(c, phone, doctor_id, reason="fever"):
    p = c.post("/api/patients/register", json={"phone": phone, "name": "Asha"}).json()
    pid = p["patient"]["id"]
    c.post(f"/api/patients/{pid}/consent", json={"yes": True})
    r = c.post(f"/api/patients/{pid}/queue", json={"doctor_id": doctor_id, "reason": reason})
    assert r.status_code == 200, r.text
    return r.json()


def test_new_hospital_gets_an_id_a_join_code_and_the_demo_shelf(anon):
    me = new_hospital(anon)
    h = me["hospital"]
    assert h["id"] == "HSP-1002" and h["created"] is True
    assert len(h["join_code"]) == 6 and h["join_code"].isdigit()
    shelf = anon.get("/api/shelf").json()
    assert len(shelf) >= 12  # the demo shelf, copied
    assert anon.get("/api/auth/hospital").json()["join_code"] == h["join_code"]


def test_joining_needs_the_right_code(anon):
    h = new_hospital(anon)["hospital"]
    anon.post("/api/auth/logout")
    base = {"name": "Ravi", "role": "compounder", "phone": "9000000012", "password": "ravi123"}
    wrong = anon.post(
        "/api/auth/signup",
        json=base | {"hospital": {"mode": "join", "code": h["id"], "join_code": "000000"}},
    )
    assert wrong.status_code == 403
    missing = anon.post(
        "/api/auth/signup", json=base | {"hospital": {"mode": "join", "code": "HSP-9999"}}
    )
    assert missing.status_code == 404
    ok = anon.post(
        "/api/auth/signup",
        json=base | {"hospital": {"mode": "join", "code": "1002", "join_code": h["join_code"]}},
    )
    assert ok.status_code == 200 and ok.json()["hospital"]["name"] == "Sunrise Hospital"


def test_hospitals_never_see_each_other(client, anon):
    # Demo hospital (client signs in as DR-001 / CMP-001) has a patient in the queue.
    demo_queue = client.get("/api/queue").json()
    demo_visit = demo_queue[0]["id"]
    new_hospital(anon)
    assert anon.get("/api/queue").json() == []
    assert anon.get("/api/patients").json() == []
    assert anon.get(f"/api/visits/{demo_visit}").status_code == 404
    assert anon.get("/api/stats").json()["patients"] == 0
    assert [d["name"] for d in anon.get("/api/doctors").json()] == ["Dr. Kiran Shah"]


def test_staff_ids_are_unique_across_hospitals(anon):
    me = new_hospital(anon)
    assert me["staff_id"] == "DR-002"  # DR-001 is the demo hospital's
    anon.post("/api/auth/logout")
    r = anon.post(
        "/api/auth/login", json={"role": "doctor", "staff_id": "DR-002", "password": "kiran123"}
    )
    assert r.status_code == 200 and r.json()["hospital"]["id"] == "HSP-1002"


def test_appointment_slip_goes_to_the_patients_whatsapp(client):
    v1 = register_and_queue(client, "9123400001", 1, "fever since 2 days")
    v2 = register_and_queue(client, "9123400002", 1)
    assert (v1["token"], v2["token"]) == (1, 2)
    assert v1["fee_paise"] == 20000

    with db.session() as conn:
        out = conn.execute(
            "SELECT kind, to_phone, payload FROM outbox WHERE dedupe_key = ?",
            (f"appt-{v1['id']}",),
        ).fetchone()
    assert out["kind"] == "appointment" and out["to_phone"] == "9123400001"
    msgs = client.get(f"/api/messages/{v1['patient_id']}").json()["messages"]
    slip = next(m for m in msgs if m["kind"] == "appointment")
    assert "Token: 1" in slip["text"] and "Dr. Ashok" in slip["text"]
    assert "Rs 200" in slip["text"]

    pdf = client.get(slip["payload"]["url"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(slip["payload"]["url"].replace("/a/", "/a/x")).status_code == 404


def test_slip_link_is_not_a_parchi_link(client):
    v = register_and_queue(client, "9123400003", 1)
    msgs = client.get(f"/api/messages/{v['patient_id']}").json()["messages"]
    token = next(m for m in msgs if m["kind"] == "appointment")["payload"]["url"].split("/")[2]
    assert client.get(f"/p/{token}/parchi.pdf").status_code == 404


def test_referral_to_another_hospital_by_id(client, anon, tmp_path):
    new_hospital(anon)  # HSP-1002, Sunrise Hospital
    v = client.get("/api/queue").json()[0]
    r = client.post(
        "/api/referrals",
        json={"visit_id": v["id"], "reason": "needs a paediatrician", "to_hospital": "HSP-1002"},
    )
    assert r.status_code == 200, r.text
    ref = r.json()
    assert ref["to_place"] == "Sunrise Hospital (HSP-1002)"
    assert anon.get("/api/referrals/incoming").json() == []  # not before the patient agrees

    shared = client.post(f"/api/referrals/{ref['id']}/consent", json={"yes": True}).json()
    assert shared["status"] == "shared"
    incoming = anon.get("/api/referrals/incoming").json()
    assert len(incoming) == 1
    assert (
        incoming[0]["from_name"] == "Ashok Clinic & Medical"
        and incoming[0]["from_code"] == "HSP-1001"
    )
    msgs = client.get(f"/api/messages/{v['patient_id']}").json()["messages"]
    assert any(m["kind"] == "referral" and "Sunrise Hospital" in m["text"] for m in msgs)


def test_referral_to_unknown_or_own_hospital_is_refused(client):
    v = client.get("/api/queue").json()[0]
    body = {"visit_id": v["id"], "reason": "x"}
    assert client.post("/api/referrals", json=body | {"to_hospital": "HSP-4242"}).status_code == 404
    assert client.post("/api/referrals", json=body | {"to_hospital": "HSP-1001"}).status_code == 422


def test_public_links_work_for_a_second_hospital(anon, tmp_path, monkeypatch):
    """A patient of hospital 2 opens their slip with no one signed in."""
    me = new_hospital(anon, role="doctor")
    anon.post("/api/auth/logout")
    anon.post(
        "/api/auth/signup",
        json={
            "name": "Ravi",
            "role": "compounder",
            "phone": "9000000013",
            "password": "ravi123",
            "hospital": {
                "mode": "join",
                "code": "HSP-1002",
                "join_code": me["hospital"]["join_code"],
            },
        },
    )
    with db.session() as conn:
        kiran = conn.execute("SELECT id FROM staff WHERE login = 'DR-002'").fetchone()[0]
    v = register_and_queue(anon, "9123400009", kiran)
    assert v["token"] == 1 and v["fee_paise"] == 40000
    url = next(
        m
        for m in anon.get(f"/api/messages/{v['patient_id']}").json()["messages"]
        if m["kind"] == "appointment"
    )["payload"]["url"]
    from app.main import app

    with TestClient(app) as stranger:
        r = stranger.get(url)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_waiting_patient_without_doctor_gets_doctor_token_and_slip(client):
    """Trishna is seeded waiting with no doctor. Sending her to a doctor must assign him, give a
    token and send the slip, not fail with 'This visit has no doctor yet'."""
    pid = next(p["id"] for p in client.get("/api/patients").json() if p["name"] == "Trishna")
    r = client.post(f"/api/patients/{pid}/queue", json={"doctor_id": 1, "reason": "bukhar"})
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["doctor_id"] == 1 and v["token"] >= 1 and v["slip"]
    again = client.post(f"/api/patients/{pid}/queue", json={"doctor_id": 1}).json()
    assert again["id"] == v["id"] and again["token"] == v["token"]  # no second token
