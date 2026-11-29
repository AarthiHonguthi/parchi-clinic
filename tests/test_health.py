from pathlib import Path

import pytest


def test_health_with_no_keys(client, monkeypatch):
    for k in ("GROQ_API_KEY", "WA_TOKEN", "WA_PHONE_NUMBER_ID"):
        monkeypatch.delenv(k, raising=False)
    body = client.get("/api/health").json()
    assert body["db"] is True
    assert not any(body["keys"].values())


def test_placeholder_keys_count_as_not_set(client, monkeypatch):
    # Copying .env.example to .env must not make the screen say "Voice and AI live".
    for k in ("GROQ_API_KEY", "WA_TOKEN", "WA_PHONE_NUMBER_ID"):
        monkeypatch.setenv(k, f"your-{k.lower().replace('_', '-')}-here")
    assert not any(client.get("/api/health").json()["keys"].values())


def test_wa_template_none_is_kept(monkeypatch):
    # "none" is a real setting (skip the template), not a placeholder.
    from app import config

    monkeypatch.setenv("WA_TEMPLATE", "none")
    assert config.env("WA_TEMPLATE") == "none"


@pytest.mark.parametrize("value", ["", "  ", '""', "changeme", "xxx", "<key>", "your_key", "..."])
def test_env_rejects_filler(monkeypatch, value):
    from app import config

    monkeypatch.setenv("GROQ_API_KEY", value)
    assert config.env("GROQ_API_KEY") == ""


def test_env_keeps_a_real_looking_key(monkeypatch):
    from app import config

    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key-1234")
    assert config.env("GROQ_API_KEY") == "test-groq-key-1234"


def test_example_env_and_compose_list_the_same_settings():
    # Every setting in .env.example reaches the container; compose never needs a .env file.
    root = Path(__file__).resolve().parent.parent
    example = {
        ln.split("=", 1)[0]
        for ln in (root / ".env.example").read_text().splitlines()
        if ln and not ln.startswith("#")
    }
    compose = (root / "docker-compose.yml").read_text()
    assert not any(ln.strip().startswith("env_file:") for ln in compose.splitlines())
    for name in example - {"DATA_DIR"}:
        assert f"{name}: ${{{name}:-}}" in compose, name
    assert "DATA_DIR: /data" in compose


def test_index_loads(client):
    assert client.get("/").status_code == 200


def test_pages_load(client):
    for path in ("/clinic", "/phone", "/static/js/clinic.js", "/static/js/common.js"):
        assert client.get(path).status_code == 200


def test_empty_model_env_falls_back_to_default(monkeypatch):
    import importlib

    from app import config

    monkeypatch.setenv("GROQ_LLM_MODEL", "")
    monkeypatch.setenv("GROQ_STT_MODEL", "  ")
    importlib.reload(config)
    assert config.GROQ_LLM_MODEL == "qwen/qwen3.8-27b"
    assert config.GROQ_STT_MODEL == "whisper-large-v3-turbo"
    monkeypatch.undo()
    importlib.reload(config)


def test_demo_data_is_not_empty(client):
    assert len(client.get("/api/queue").json()) == 3  # Shanti, Ramesh, Trishna (Telugu)
    assert len(client.get("/api/pharmacy/packing").json()) == 1
