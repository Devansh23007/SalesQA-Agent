from datetime import datetime, timezone
import re
from uuid import uuid4

from app.core.config import settings
from app.models import KnowledgeDocument
from app.rag.ingestion import chunk_text, extract_text

_model = None
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def _lexical_overlap(query: str, text: str) -> float:
    q_tokens = set(_TOKEN_RE.findall(query.casefold()))
    if not q_tokens:
        return 0.0
    t_tokens = set(_TOKEN_RE.findall(text.casefold()))
    return len(q_tokens & t_tokens) / len(q_tokens)


def _collection():
    import chromadb
    client = chromadb.HttpClient(host=settings.chroma_url.split("://")[-1].split(":")[0],
                                 port=int(settings.chroma_url.rsplit(":", 1)[1].split("/")[0]))
    return client.get_or_create_collection(settings.chroma_collection)


def _embedder():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _model


def index_document(document: KnowledgeDocument) -> int:
    collection = _collection()
    collection.delete(where={"document_id": document.id})
    pieces, metas, ids = [], [], []
    for page_text, page_no in extract_text(document.source_path):
        for index, chunk in enumerate(chunk_text(page_text)):
            pieces.append(chunk)
            ids.append(f"{document.id}:{page_no or 0}:{index}:{uuid4().hex[:6]}")
            metas.append({"document_id": document.id, "document_name": document.name,
                "version": document.version, "category": document.category, "page": page_no or 0,
                "status": document.status,
                "effective_from": document.effective_from.isoformat() if document.effective_from else "",
                "effective_to": document.effective_to.isoformat() if document.effective_to else ""})
    if pieces:
        vectors = _embedder().encode(pieces).tolist()
        collection.add(ids=ids, documents=pieces, embeddings=vectors, metadatas=metas)
    document.indexed_at = datetime.now(timezone.utc)
    return len(pieces)


def approve_and_index(document: KnowledgeDocument) -> int:
    document.status = "approved"
    return index_document(document)


def delete_document(document_id: str) -> None:
    _collection().delete(where={"document_id": document_id})


def retrieve(query: str, limit: int = 5) -> list[dict]:
    if limit <= 0:
        return []
    collection = _collection()
    total = collection.count() if hasattr(collection, "count") else None
    if total == 0:
        return []
    fetch_limit = max(limit * 4, limit)
    if isinstance(total, int) and total > 0:
        fetch_limit = min(total, fetch_limit)
    vector = _embedder().encode([query]).tolist()[0]
    result = collection.query(query_embeddings=[vector], n_results=fetch_limit, where={"status": "approved"})
    docs = result.get("documents", [[]])[0]
    metas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    now = datetime.now(timezone.utc)
    results = []
    for text, meta, distance in zip(docs, metas, distances):
        starts = datetime.fromisoformat(meta["effective_from"]) if meta.get("effective_from") else None
        ends = datetime.fromisoformat(meta["effective_to"]) if meta.get("effective_to") else None
        if starts and starts.tzinfo is None:
            starts = starts.replace(tzinfo=timezone.utc)
        if ends and ends.tzinfo is None:
            ends = ends.replace(tzinfo=timezone.utc)
        if (starts and starts > now) or (ends and ends < now):
            continue
        vector_score = 1 / (1 + distance)
        lexical_score = _lexical_overlap(query, text)
        blended = round(0.7 * vector_score + 0.3 * lexical_score, 4)
        results.append({**meta, "source_id": meta["document_id"], "text": text, "relevance": blended})
    results.sort(key=lambda item: item["relevance"], reverse=True)
    return results[:limit]
