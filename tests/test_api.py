import time

from fastapi.testclient import TestClient

import app.api as api
from app.api import app

client = TestClient(app)


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_uv_latest_no_reading(monkeypatch):
    monkeypatch.setattr(api, "get_state", lambda: None)
    resp = client.get("/uv/latest")
    assert resp.status_code == 503


def test_uv_latest_with_reading(monkeypatch):
    reading = {"uv_index": 2.5, "illuminance_lux": 500, "timestamp": time.time()}
    monkeypatch.setattr(api, "get_state", lambda: reading)
    resp = client.get("/uv/latest")
    assert resp.status_code == 200
    assert resp.json()["uv_index"] == 2.5
