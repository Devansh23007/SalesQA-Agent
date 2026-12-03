from datetime import datetime
from pathlib import Path
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import current_user, require_roles
from app.core.config import settings
from app.database.session import get_db
from app.models import KnowledgeDocument, User, UserRole
from app.rag.store import delete_document, index_document
from app.services.transcript_import import read_upload

router = APIRouter(prefix="/knowledge", tags=["knowledge"])
ALLOWED = {".txt", ".pdf", ".docx"}


@router.post("/documents", status_code=201)
async def upload_document(file: UploadFile = File(...), category: str = Form(...), version: str = Form(...),
                          effective_from: datetime | None = Form(None), effective_to: datetime | None = Form(None),
                          db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin))):
    filename = Path(file.filename or "").name
    if Path(filename).suffix.lower() not in ALLOWED:
        raise HTTPException(415, "Supported knowledge formats are PDF, DOCX, and TXT")
    data = await read_upload(file, settings.max_upload_size_mb * 1024 * 1024)
    root = Path(settings.upload_dir) / "knowledge"
    root.mkdir(parents=True, exist_ok=True)
    if effective_from and effective_to and effective_from > effective_to:
        raise HTTPException(422, "effective_from must be on or before effective_to")
    doc = KnowledgeDocument(name=filename, category=category, version=version, status="pending", source_path="",
                            effective_from=effective_from, effective_to=effective_to)
    db.add(doc)
    db.flush()
    path = root / f"{doc.id}_{filename}"
    path.write_bytes(data)
    doc.source_path = str(path)
    db.commit()
    return {"document_id": doc.id, "name": doc.name, "version": doc.version, "status": doc.status}


@router.get("/documents")
def list_documents(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.name)).all()
    return [{"document_id": d.id, "name": d.name, "category": d.category, "version": d.version, "status": d.status, "indexed_at": d.indexed_at} for d in rows]


@router.post("/documents/{document_id}/approve")
def approve_document(document_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin))):
    doc = db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(404, "Knowledge document not found")
    if doc.status == "approved" and doc.indexed_at:
        raise HTTPException(409, "Document is already approved and indexed")
    doc.status = "approved"
    db.commit()
    try:
        count = index_document(doc)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(503, "Document is approved but indexing failed; retry indexing after checking the vector service.") from exc
    return {"document_id": doc.id, "status": doc.status, "chunks_indexed": count}


@router.delete("/documents/{document_id}", status_code=204)
def remove_document(document_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin))):
    doc = db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(404, "Knowledge document not found")
    if doc.indexed_at is not None:
        try:
            delete_document(doc.id)
        except Exception as exc:
            raise HTTPException(503, "Could not remove indexed chunks from the vector service; try again when it is available.") from exc
    if doc.source_path:
        Path(doc.source_path).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
    return Response(status_code=204)
