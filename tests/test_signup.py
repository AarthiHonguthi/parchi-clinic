"""Sign up, real passwords, lockout, specialist suggestion and one queue per doctor (plan 0012).
Real endpoints on a real temp database; triage runs its no-key rule path."""

import pytest

from app.modules.extraction import triage

JOIN_DEMO = {"mode": "join", "code": "HSP-1001", "join_code": "246810"}


def signup(c, **kw):
    body = {
        "name": "Dr. Meera Rao",
        "role": "doctor",
        "phone": "9000000001",
        "password": "secret12",
        "specialization": "Dermatologist",
        "fee_rupees": 300,
        "hospital": JOIN_DEMO,
    } | kw
    return c.post("/api/auth/signup", json=body)


def login(c, role, sid, pw):
    return c.post("/api/auth/login", json={"role": role, "staff_id": sid, "password": pw})


def test_doctor_signs_up_gets_next_id_and_is_signed_in(anon):
    r = signup(anon)
    assert r.status_code == 200, r.text
    me = r.json()
    assert me["staff_id"] == "DR-002" and me["specialization"] == "Dermatologist"
    assert me["fee_rupees"] == 300
    assert me["hospital"]["id"] == "HSP-1001" and me["hospital"]["created"] is False
    assert anon.get("/api/auth/me").json()["staff_id"] == "DR-002"
    anon.post("/api/auth/logout")
    assert login(anon, "doctor", "DR-002", "secret12").status_code == 200
    assert login(anon, "doctor", "+91 90000 00001", "secret12").status_code == 200  # by phone


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"specialization": None}, 400),
        ({"specialization": "Astrologer"}, 400),
        ({"password": "123"}, 400),
        ({"phone": "12345"}, 400),
        ({"name": " "}, 400),
        ({"role": "admin"}, 400),
    ],
)
def test_signup_checks_every_field(anon, change, status):
    assert signup(anon, **change).status_code == status


def test_same_phone_cannot_sign_up_twice(anon):
    assert signup(anon).status_code == 200
    r = signup(anon, name="Someone Else", role="compounder")
    assert r.status_code == 409


def test_staff_other_than_doctors_have_no_specialization(anon):
    me = signup(anon, role="pharmacist", phone="9000000002").json()
    assert me["staff_id"] == "PH-002" and me["specialization"] is None


def test_five_wrong_passwords_lock_the_account(anon):
    for _ in range(4):
        assert login(anon, "doctor", "DR-001", "wrong").status_code == 401
    assert login(anon, "doctor", "DR-001", "wrong").status_code == 429
    # Locked: even the right password waits.
    assert login(anon, "doctor", "DR-001", "demo1234").status_code == 429


def test_password_is_stored_hashed(anon):
    from app import db

    signup(anon)
    with db.session() as conn:
        stored = conn.execute("SELECT password_hash FROM staff WHERE login = 'DR-002'").fetchone()
    assert stored[0].startswith("scrypt$") and "secret12" not in stored[0]


@pytest.mark.parametrize(
    ("problem", "first"),
    [
        ("skin rash and itching on arms", "Dermatologist"),
        ("bacche ko bukhar hai", "Pediatrician"),
        ("bacchi ko 2 din se bukhar aur khansi", "Pediatrician"),
        ("kaan me dard", "ENT Specialist"),
        ("knee pain since a month", "Orthopedic"),
        ("pregnant, 3rd month checkup", "Gynecologist"),
        ("fever and body pain", "General Physician"),
    ],
)
def test_rules_pick_the_specialization(problem, first):
    options = [
        "General Physician",
        "Pediatrician",
        "Gynecologist",
        "Dermatologist",
        "ENT Specialist",
        "Orthopedic",
    ]
    out = triage.suggest(problem, options)
    assert out["source"] == "rules"
    assert out["specialties"][0] == first
    assert "General Physician" in out["specialties"]  # never stuck


def test_short_words_match_whole_only():
    assert triage._rules("early morning fever", ["ENT Specialist", "General Physician"]) == [
        "General Physician"
    ]


def test_compounder_sees_only_matching_doctors(client, anon):
    signup(anon)  # Dr. Meera Rao, Dermatologist
    r = client.post("/api/doctors/suggest", json={"problem": "skin rash"})
    assert r.status_code == 200
    out = r.json()
    names = [d["name"] for d in out["doctors"]]
    assert names[0] == "Dr. Meera Rao"
    assert "Dr. Ashok" in names  # General Physician is always offered after the specialist
    assert out["others"] == []


def test_each_doctor_has_their_own_queue(client, anon):
    from app import db

    meera = signup(anon).json()
    with db.session() as conn:
        meera_id = conn.execute("SELECT id FROM staff WHERE login = 'DR-002'").fetchone()[0]
    p = client.post("/api/patients/register", json={"phone": "9123456780", "name": "Lata"}).json()
    pid = p["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    v = client.post(
        f"/api/patients/{pid}/queue", json={"doctor_id": meera_id, "reason": "skin rash"}
    ).json()
    assert v["doctor"]["name"] == meera["name"] and v["reason"] == "skin rash"

    # Dr. Ashok (DR-001) does not see Meera's patient and cannot open the visit.
    ashok_queue = client.get("/api/queue").json()
    assert v["id"] not in [q["id"] for q in ashok_queue]
    assert client.get(f"/api/visits/{v['id']}").status_code == 403
    assert client.post(f"/api/visits/{v['id']}/approve").status_code == 403

    # Meera sees and opens it.
    anon.post("/api/auth/logout")
    login(anon, "doctor", "DR-002", "secret12")
    assert v["id"] in [q["id"] for q in anon.get("/api/queue").json()]
    assert anon.get(f"/api/visits/{v['id']}").status_code == 200


def test_queue_refuses_a_non_doctor(client):
    p = client.post("/api/patients/register", json={"phone": "9123456781"}).json()
    pid = p["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    r = client.post(f"/api/patients/{pid}/queue", json={"doctor_id": 2})  # 2 is the compounder
    assert r.status_code == 422


def test_doctor_counts_cover_only_their_queue(client, anon):
    from app import db

    signup(anon)
    with db.session() as conn:
        meera_id = conn.execute("SELECT id FROM staff WHERE login = 'DR-002'").fetchone()[0]
    before = client.get("/api/stats").json()["waiting"]  # Dr. Ashok
    p = client.post("/api/patients/register", json={"phone": "9123456782"}).json()
    pid = p["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    client.post(f"/api/patients/{pid}/queue", json={"doctor_id": meera_id})
    assert client.get("/api/stats").json()["waiting"] == before
