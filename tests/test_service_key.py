import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
ROUTES = ["/ask", "/chat", "/research", "/quiz"]


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("headers", [{}, {"X-Valency-Key": "wrong"}])
def test_questions_need_the_key_when_one_is_set(monkeypatch, route, headers):
    monkeypatch.setenv("AI_SERVICE_KEY", "test-key")
    assert client.post(route, json={}, headers=headers).status_code == 401


@pytest.mark.parametrize("route", ROUTES)
def test_right_key_reaches_the_route(monkeypatch, route):
    monkeypatch.setenv("AI_SERVICE_KEY", "test-key")
    # An empty body is rejected by the route's own checks, which shows the key was accepted.
    assert client.post(route, json={}, headers={"X-Valency-Key": "test-key"}).status_code == 422


def test_open_without_a_key(monkeypatch):
    monkeypatch.setenv("AI_SERVICE_KEY", "")
    assert client.post("/chat", json={}).status_code == 422


def test_health_never_needs_the_key(monkeypatch):
    monkeypatch.setenv("AI_SERVICE_KEY", "test-key")
    assert client.get("/health").status_code == 200
