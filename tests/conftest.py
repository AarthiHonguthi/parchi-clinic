import re

import pytest
from fastapi.testclient import TestClient

STAFF_IDS = {"doctor": "DR-001", "compounder": "CMP-001", "pharmacist": "PH-001"}

# Which signed-in role a flow test plays for each API call. The test still goes through the real
# sign-in endpoint and the real role checks; this only saves switching roles by hand.
ROLE_FOR = [
    (
        r"^/api/patients/register|^/api/doctors/suggest|^/api/patients/\d+/(consent|queue)$|^/api/speech/phone",
        "compounder",
    ),
    (r"^/api/pharmacy/|^/api/shelf/ledger", "pharmacist"),
    (r"^/api/schedule", "compounder"),
    (r"^/api/followups|^/api/checkins/\d+/send-now|^/api/referrals/\d+/consent", "compounder"),
]


class StaffClient(TestClient):
    def __init__(self, app):
        super().__init__(app)
        self.role = None

    def sign_in(self, role: str) -> None:
        r = super().request(
            "POST",
            "/api/auth/login",
            json={"role": role, "staff_id": STAFF_IDS[role], "password": "demo1234"},
        )
        assert r.status_code == 200, r.text
        self.role = role

    def request(self, method, url, *args, **kwargs):
        path = str(url).split("?")[0]
        if path.startswith("/api/") and not path.startswith(("/api/auth/", "/api/health")):
            want = next((role for rx, role in ROLE_FOR if re.search(rx, path)), "doctor")
            if want != self.role:
                self.sign_in(want)
        return super().request(method, url, *args, **kwargs)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.DATA_DIR", tmp_path)
    for key in (
        "GROQ_API_KEY",
        "SARVAM_API_KEY",
        "WA_TOKEN",
        "WA_PHONE_NUMBER_ID",
        "SESSION_SECRET",
    ):
        monkeypatch.delenv(key, raising=False)
    # Tests never reach the internet: the voice note goes out as text (its real fallback path).
    monkeypatch.setenv("VOICE_NOTE_AUDIO", "off")
    from app.main import app

    with StaffClient(app) as c:
        yield c


@pytest.fixture
def anon(tmp_path, monkeypatch):
    """A client that never signs in on its own, for checking that routes are closed."""
    monkeypatch.setattr("app.config.DATA_DIR", tmp_path)
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    from app.main import app

    with TestClient(app) as c:
        yield c
