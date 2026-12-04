from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import current_user
from app.api.v1 import auth
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Audit, Call, ComplianceFlag, KnowledgeDocument, ProcessingJob, ReviewEvent, Scorecard, User


def _database():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_registration_creates_account_and_private_starter_scorecard(monkeypatch):
    engine, Session = _database()
    calls = []
    monkeypatch.setattr(auth, "consume_rate_limit", lambda *args: calls.append(args))

    def override_db():
        with Session() as db:
            yield db

    old = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    try:
        response = TestClient(app).post("/api/v1/auth/register", json={
            "email": "User@example.com", "name": "A User", "password": "long-enough-pass"})
        assert response.status_code == 201
        with Session() as db:
            user = db.scalar(select(User).where(User.email == "user@example.com"))
            card = db.scalar(select(Scorecard).where(Scorecard.owner_id == user.id))
            assert card is not None
            assert card.name
        assert calls and calls[0] == ("register", "testclient", 5, 3600)
        assert response.json()["access_token"]
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(old)
        Base.metadata.drop_all(engine); engine.dispose()


def test_registration_rejects_short_password(monkeypatch):
    monkeypatch.setattr(auth, "consume_rate_limit", lambda *args: None)
    response = TestClient(app).post("/api/v1/auth/register", json={
        "email": "short@example.test", "name": "Short", "password": "short"})
    assert response.status_code == 422


def test_login_uses_ip_and_email_rate_limit(monkeypatch):
    engine, Session = _database()
    calls = []
    monkeypatch.setattr(auth, "consume_rate_limit", lambda *args: calls.append(args))

    def override_db():
        with Session() as db:
            yield db

    old = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    try:
        response = TestClient(app).post("/api/v1/auth/login", data={
            "username": "NoSuchUser@example.test", "password": "not-a-real-password"})
        assert response.status_code == 401
        assert calls and calls[0] == ("login", "testclient:nosuchuser@example.test", 10, 900)
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(old)
        Base.metadata.drop_all(engine); engine.dispose()


def test_account_deletion_removes_owned_rows_files_and_vectors(monkeypatch, tmp_path):
    engine, Session = _database()
    db = Session()
    user = User(email="owner@example.test", full_name="Owner", password_hash=auth.password_hash.hash("a-secure-test-password"))
    db.add(user); db.flush()
    call_file, doc_file = tmp_path / "call.wav", tmp_path / "doc.txt"
    call_file.write_bytes(b"audio"); doc_file.write_text("private knowledge")
    call = Call(owner_id=user.id, source_type="audio", source_path=str(call_file))
    card = Scorecard(owner_id=user.id, name="Card", definition_json="{}")
    document = KnowledgeDocument(owner_id=user.id, name="doc.txt", category="qa", version="1", source_path=str(doc_file))
    db.add_all([call, card, document]); db.flush()
    job = ProcessingJob(owner_id=user.id, call_id=call.id, status="completed")
    db.add(job); db.flush()
    audit = Audit(owner_id=user.id, call_id=call.id, scorecard_id=card.id, scorecard_version=1, result_json="{}")
    db.add(audit); db.flush()
    db.add_all([ComplianceFlag(audit_id=audit.id, severity="low", evidence_json="{}"),
                ReviewEvent(audit_id=audit.id, reviewer_id=user.id, event_type="approved")])
    db.commit()
    vector_owners = []
    monkeypatch.setattr(auth, "delete_owner", lambda owner_id: vector_owners.append(owner_id))
    old = app.dependency_overrides.copy()
    app.dependency_overrides[current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db
    try:
        response = TestClient(app).request("DELETE", "/api/v1/auth/me", json={"password": "a-secure-test-password"})
        assert response.status_code == 204
        assert vector_owners == [user.id]
        assert not call_file.exists() and not doc_file.exists()
        assert db.get(User, user.id) is None
        assert db.get(Call, call.id) is None
        assert db.get(Scorecard, card.id) is None
        assert db.get(KnowledgeDocument, document.id) is None
        assert db.get(ProcessingJob, job.id) is None
        assert db.get(Audit, audit.id) is None
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(old)
        db.close(); Base.metadata.drop_all(engine); engine.dispose()
