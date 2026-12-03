import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import current_user
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Audit, Call, Scorecard, User, UserRole


def test_criterion_analytics_returns_approved_scores():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)
    admin = User(id="admin-analytics", email="analytics@example.test", full_name="Admin",
                 password_hash="x", role=UserRole.admin)
    with testing_session() as db:
        db.add_all([
            admin,
            Call(id="analytics-call", source_type="transcript", transcript_json="{}"),
            Scorecard(id="analytics-card", name="Test", version=1, definition_json="{}"),
            Audit(id="analytics-audit", call_id="analytics-call", scorecard_id="analytics-card",
                  scorecard_version=1, status="approved", result_json="{}",
                  reviewed_result_json=json.dumps({"criteria": [{"criterion_id": "opening",
                      "name": "Opening", "status": "assessed", "score": 8, "maximum": 10}]}),
                  reviewed_overall_score=80),
        ])
        db.commit()

    def override_db():
        with testing_session() as db:
            yield db

    old_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: admin
    try:
        response = TestClient(app).get("/api/v1/analytics/criteria")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(old_overrides)
        Base.metadata.drop_all(engine)
        engine.dispose()

    assert response.status_code == 200
    assert response.json()["rows"][0]["average_percent"] == 80
