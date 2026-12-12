"""Sign-in and role-based access. Real endpoints, real cookies, no mocks."""

import pytest


def sign_in(c, role, staff_id, password="demo1234"):
    return c.post(
        "/api/auth/login", json={"role": role, "staff_id": staff_id, "password": password}
    )


def test_closed_without_sign_in(anon):
    for method, path in [
        ("get", "/api/queue"),
        ("post", "/api/patients/register"),
        ("post", "/api/visits/1/approve"),
        ("get", "/api/pharmacy/packing"),
        ("get", "/api/shelf"),
        ("get", "/api/followups"),
        ("post", "/api/followups/1/book"),
        ("post", "/api/checkins/1/send-now"),
        ("post", "/api/visits/1/correct"),
        ("get", "/api/referrals"),
        ("post", "/api/referrals"),
        ("post", "/api/referrals/1/consent"),
    ]:
        assert getattr(anon, method)(path).status_code == 401, path


def test_public_pages_stay_open(anon):
    assert anon.get("/api/health").status_code == 200
    assert anon.get("/login").status_code == 200
    assert anon.get("/api/auth/staff").status_code == 200


def test_dashboard_page_sends_strangers_to_sign_in(anon):
    r = anon.get("/clinic", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"
    sign_in(anon, "compounder", "CMP-001")
    assert anon.get("/clinic", follow_redirects=False).status_code == 200


def test_sign_in_needs_the_right_password_staff_and_role(anon):
    assert sign_in(anon, "doctor", "DR-001").status_code == 200
    assert anon.get("/api/auth/me").json()["role"] == "doctor"
    assert sign_in(anon, "doctor", "dr-001").status_code == 200  # ID is case-insensitive
    assert sign_in(anon, "doctor", "DR-001", "anything").status_code == 401
    assert sign_in(anon, "doctor", "NOPE-1").status_code == 401
    assert sign_in(anon, "pharmacist", "DR-001").status_code == 403  # wrong role for that ID
    assert sign_in(anon, "doctor", "DR-001", "").status_code == 400


@pytest.mark.parametrize(
    ("role", "staff_id", "method", "path", "allowed"),
    [
        ("compounder", "CMP-001", "post", "/api/visits/1/approve", False),
        ("compounder", "CMP-001", "get", "/api/pharmacy/packing", False),
        ("pharmacist", "PH-001", "post", "/api/patients/register", False),
        ("pharmacist", "PH-001", "post", "/api/visits/1/approve", False),
        ("doctor", "DR-001", "post", "/api/pharmacy/1/give", False),
        ("doctor", "DR-001", "get", "/api/queue", True),
        ("compounder", "CMP-001", "get", "/api/queue", True),
        ("pharmacist", "PH-001", "get", "/api/pharmacy/packing", True),
    ],
)
def test_role_rules_are_enforced_on_the_server(anon, role, staff_id, method, path, allowed):
    sign_in(anon, role, staff_id)
    kwargs = {"json": {}} if method == "post" else {}
    status = getattr(anon, method)(path, **kwargs).status_code
    assert (status != 403) is allowed, (role, path, status)


def test_logout_closes_the_session(anon):
    sign_in(anon, "doctor", "DR-001")
    assert anon.get("/api/queue").status_code == 200
    anon.post("/api/auth/logout")
    assert anon.get("/api/queue").status_code == 401


def test_forged_cookie_is_rejected(anon):
    anon.cookies.set(
        "parchi_session", "eyJpZCI6MSwicm9sZSI6ImRvY3RvciIsImV4cCI6OTk5OTk5OTk5OX0.bad"
    )
    assert anon.get("/api/queue").status_code == 401


def test_sign_in_is_audited(anon):
    from app import db

    sign_in(anon, "pharmacist", "PH-001")
    with db.session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM audit WHERE action = 'login'").fetchone()[0] == 1
