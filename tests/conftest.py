import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.DATA_DIR", tmp_path)
    for key in ("GROQ_API_KEY", "WA_TOKEN", "WA_PHONE_NUMBER_ID"):
        monkeypatch.delenv(key, raising=False)
    from app.main import app

    with TestClient(app) as c:
        yield c
