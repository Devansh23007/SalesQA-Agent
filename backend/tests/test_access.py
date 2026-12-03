from fastapi.testclient import TestClient

from app.api.dependencies import current_user
from app.main import app
from app.models import User, UserRole


def test_protected_calls_reject_anonymous_request():
    response = TestClient(app).get("/api/v1/calls")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "http_401"


def test_sales_manager_cannot_create_admin_team():
    app.dependency_overrides[current_user] = lambda: User(id="manager", email="manager@example.test", full_name="Manager", password_hash="x", role=UserRole.sales_manager, team_id="team-1")
    try:
        response = TestClient(app).post("/api/v1/teams", json={"name":"Unauthorized"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 403
