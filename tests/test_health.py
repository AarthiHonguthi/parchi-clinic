def test_health_with_no_keys(client, monkeypatch):
    for k in ("SARVAM_API_KEY", "ANTHROPIC_API_KEY", "WA_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    body = client.get("/api/health").json()
    assert body["db"] is True
    assert not any(body["keys"].values())


def test_index_loads(client):
    assert client.get("/").status_code == 200
