from fastapi.testclient import TestClient

from app.api.dependencies import current_user
from app.main import app
from app.models import User


def test_protected_calls_reject_anonymous_request():
    response = TestClient(app).get("/api/v1/calls")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "http_401"


def test_team_and_user_management_endpoints_are_removed():
    user = User(id="owner", email="owner@example.test", full_name="Owner", password_hash="x")
    app.dependency_overrides[current_user] = lambda: user
    try:
        client = TestClient(app)
        assert client.get("/api/v1/teams").status_code == 404
        assert client.get("/api/v1/representatives").status_code == 404
        assert client.get("/api/v1/users").status_code == 404
    finally:
        app.dependency_overrides.clear()
