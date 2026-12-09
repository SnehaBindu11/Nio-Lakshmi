from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert set(body) == {"status", "app", "version", "ready"}  # nothing else leaks
    assert body["ready"] is False                              # no pipeline is loaded in this bare app


def test_health_exposes_no_secrets(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-value")
    r = client.get("/health")
    assert "test-secret-value" not in r.text


def test_health_rejects_post():
    assert client.post("/health").status_code == 405


def test_unknown_route_404():
    assert client.get("/nope").status_code == 404
