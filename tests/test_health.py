def test_health_with_no_keys(client, monkeypatch):
    for k in ("SARVAM_API_KEY", "ANTHROPIC_API_KEY", "WA_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    body = client.get("/api/health").json()
    assert body["db"] is True
    assert not any(body["keys"].values())


def test_index_loads(client):
    assert client.get("/").status_code == 200


def test_pages_load(client):
    for path in ("/clinic", "/phone", "/static/js/clinic.js", "/static/js/common.js"):
        assert client.get(path).status_code == 200


def test_demo_data_is_not_empty(client):
    assert len(client.get("/api/queue").json()) == 2
    assert len(client.get("/api/pharmacy/packing").json()) == 1
