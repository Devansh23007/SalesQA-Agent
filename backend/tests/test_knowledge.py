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
from app.models import KnowledgeDocument, User, UserRole


def _setup(monkeypatch, tmp_path, role=UserRole.admin):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = Session()
    user = User(email="admin@example.test", full_name="Admin", password_hash="x", role=role)
    db.add(user)
    db.commit()
    file_path = tmp_path / "doc.txt"
    file_path.write_text("Approved policy text.", encoding="utf-8")
    doc = KnowledgeDocument(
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


def test_admin_can_remove_knowledge_document(monkeypatch, tmp_path):
    db, doc, file_path = _setup(monkeypatch, tmp_path, UserRole.admin)
    deleted_ids = []
    monkeypatch.setattr(knowledge, "delete_document", lambda doc_id: deleted_ids.append(doc_id))
    try:
        client = TestClient(app)
        response = client.delete(f"/api/v1/knowledge/documents/{doc.id}")
        assert response.status_code == 204
        assert deleted_ids == [doc.id]
        assert not file_path.exists()
        assert db.get(KnowledgeDocument, doc.id) is None
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_non_admin_cannot_remove_knowledge_document(monkeypatch, tmp_path):
    db, doc, file_path = _setup(monkeypatch, tmp_path, UserRole.qa_analyst)
    try:
        client = TestClient(app)
        response = client.delete(f"/api/v1/knowledge/documents/{doc.id}")
        assert response.status_code == 403
        assert file_path.exists()
        assert db.get(KnowledgeDocument, doc.id) is not None
    finally:
        app.dependency_overrides.clear()
        db.close()
