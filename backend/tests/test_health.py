"""Tests for GET /health endpoint."""

from fastapi.testclient import TestClient

from app import main


def test_health_ok(monkeypatch) -> None:
    monkeypatch.setattr(main, "check_db_health", lambda: "ok")
    monkeypatch.setattr(main, "check_storage_health", lambda: "ok")

    client = TestClient(main.app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok", "storage": "ok"}


def test_health_degraded_when_db_down(monkeypatch) -> None:
    monkeypatch.setattr(main, "check_db_health", lambda: "error: OperationalError")
    monkeypatch.setattr(main, "check_storage_health", lambda: "ok")

    client = TestClient(main.app)
    resp = client.get("/health")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["db"].startswith("error:")
    assert data["storage"] == "ok"


def test_health_degraded_when_storage_down(monkeypatch) -> None:
    monkeypatch.setattr(main, "check_db_health", lambda: "ok")
    monkeypatch.setattr(main, "check_storage_health", lambda: "error: EndpointConnectionError")

    client = TestClient(main.app)
    resp = client.get("/health")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["db"] == "ok"
    assert data["storage"].startswith("error:")
