from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import current_user
from app.api.v1 import knowledge
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import KnowledgeDocument, User


def _setup(monkeypatch, tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = Session()
    user = User(email="admin@example.test", full_name="Admin", password_hash="x")
    db.add(user)
    db.commit()
    file_path = tmp_path / "doc.txt"
    file_path.write_text("Approved policy text.", encoding="utf-8")
    doc = KnowledgeDocument(
        owner_id=user.id,
        name="doc.txt",
        category="compliance",
        version="1.0",
        status="approved",
        source_path=str(file_path),
        indexed_at=datetime.now(timezone.utc),
    )
    db.add(doc)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[current_user] = lambda: user
    return db, doc, file_path


def test_user_can_remove_owned_knowledge_document(monkeypatch, tmp_path):
    db, doc, file_path = _setup(monkeypatch, tmp_path)
    deleted_ids = []
    monkeypatch.setattr(knowledge, "delete_document", lambda doc_id, owner_id: deleted_ids.append((doc_id, owner_id)))
    try:
        client = TestClient(app)
        response = client.delete(f"/api/v1/knowledge/documents/{doc.id}")
        assert response.status_code == 204
        assert deleted_ids == [(doc.id, doc.owner_id)]
        assert not file_path.exists()
        assert db.get(KnowledgeDocument, doc.id) is None
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_knowledge_document_removal_does_not_require_a_role(monkeypatch, tmp_path):
    db, doc, file_path = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(knowledge, "delete_document", lambda document_id, owner_id: None)
    try:
        client = TestClient(app)
        response = client.delete(f"/api/v1/knowledge/documents/{doc.id}")
        assert response.status_code == 204
        assert not file_path.exists()
        assert db.get(KnowledgeDocument, doc.id) is None
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_knowledge_list_returns_effective_dates(monkeypatch, tmp_path):
    db, doc, file_path = _setup(monkeypatch, tmp_path)
    doc.effective_from = datetime(2026, 1, 1, tzinfo=timezone.utc)
    doc.effective_to = datetime(2026, 12, 31, tzinfo=timezone.utc)
    db.commit()
    try:
        response = TestClient(app).get("/api/v1/knowledge/documents")
        assert response.status_code == 200
        assert response.json()[0]["effective_from"].startswith("2026-01-01")
        assert response.json()[0]["effective_to"].startswith("2026-12-31")
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_duplicate_knowledge_name_category_version_is_rejected(monkeypatch, tmp_path):
    db, doc, file_path = _setup(monkeypatch, tmp_path)
    try:
        response = TestClient(app).post("/api/v1/knowledge/documents", data={
            "category": "compliance", "version": "1.0"}, files={"file": ("doc.txt", b"another policy", "text/plain")})
        assert response.status_code == 409
        assert "already exists" in response.json()["error"]["message"]
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_approving_new_version_supersedes_and_reindexes_old_one(monkeypatch, tmp_path):
    db, old, old_path = _setup(monkeypatch, tmp_path)
    new_path = tmp_path / "new.txt"
    new_path.write_text("Current policy", encoding="utf-8")
    new = KnowledgeDocument(owner_id=old.owner_id, name=old.name, category=old.category, version="2.0", status="pending",
                            source_path=str(new_path))
    db.add(new); db.commit(); new_id, old_id = new.id, old.id
    indexed = []
    monkeypatch.setattr(knowledge, "index_document", lambda doc: indexed.append((doc.id, doc.status)) or 1)
    try:
        response = TestClient(app).post(f"/api/v1/knowledge/documents/{new_id}/approve")
        assert response.status_code == 200
        db.expire_all()
        assert db.get(KnowledgeDocument, new_id).status == "approved"
        assert db.get(KnowledgeDocument, old_id).status == "superseded"
        assert indexed == [(new_id, "approved"), (old_id, "superseded")]
    finally:
        app.dependency_overrides.clear()
        db.close()
