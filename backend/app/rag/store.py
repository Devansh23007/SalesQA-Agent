from datetime import datetime, timezone
from functools import lru_cache
import re
from urllib.parse import urlsplit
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


@lru_cache(maxsize=8)
def _cached_collection(chroma_url: str, collection_name: str):
    import chromadb
    parsed = urlsplit(chroma_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("CHROMA_URL must be an http(s) URL with a host")
    client = chromadb.HttpClient(host=parsed.hostname,
        port=parsed.port or (443 if parsed.scheme == "https" else 8000), ssl=parsed.scheme == "https")
    return client.get_or_create_collection(collection_name)


def _collection():
    return _cached_collection(settings.chroma_url, settings.chroma_collection)


def _embedder():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _model


def index_document(document: KnowledgeDocument) -> int:
    collection = _collection()
    collection.delete(where={"$and": [{"document_id": document.id}, {"owner_id": document.owner_id}]})
    pieces, metas, ids = [], [], []
    for page_text, page_no in extract_text(document.source_path):
        for index, chunk in enumerate(chunk_text(page_text)):
            pieces.append(chunk)
            ids.append(f"{document.id}:{page_no or 0}:{index}:{uuid4().hex[:6]}")
            metas.append({"document_id": document.id, "owner_id": document.owner_id, "document_name": document.name,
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


def delete_document(document_id: str, owner_id: str) -> None:
    _collection().delete(where={"$and": [{"document_id": document_id}, {"owner_id": owner_id}]})


def delete_owner(owner_id: str) -> None:
    _collection().delete(where={"owner_id": owner_id})


def retrieve(query: str, owner_id: str, limit: int = 5) -> list[dict]:
    if limit <= 0:
        return []
    collection = _collection()
    total = collection.count() if hasattr(collection, "count") else None
    if total == 0:
        return []
    fetch_limit = max(limit * 4, limit)
    if isinstance(total, int) and total > 0:
        fetch_limit = min(total, fetch_limit)
    words = query.split()
    query_variants = [" ".join(words[index:index + 140]) for index in range(0, max(len(words), 1), 110)]
    query_variants = [variant for variant in query_variants if variant] or [query]
    vectors = _embedder().encode(query_variants).tolist()
    result = collection.query(query_embeddings=vectors, n_results=fetch_limit,
                              where={"$and": [{"status": "approved"}, {"owner_id": owner_id}]})
    now = datetime.now(timezone.utc)
    best: dict[tuple, dict] = {}
    for query_index, variant in enumerate(query_variants):
        docs = result.get("documents", [[]])[query_index]
        metas = result.get("metadatas", [[]])[query_index]
        distances = result.get("distances", [[]])[query_index]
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
            lexical_score = _lexical_overlap(variant, text)
            blended = round(0.7 * vector_score + 0.3 * lexical_score, 4)
            if blended < settings.rag_min_relevance:
                continue
            document_id = meta.get("document_id")
            if not document_id:
                continue
            key = (document_id, meta.get("page"), text)
            candidate = {**meta, "source_id": document_id, "text": text, "relevance": blended}
            if key not in best or blended > best[key]["relevance"]:
                best[key] = candidate
    results = list(best.values())
    results.sort(key=lambda item: item["relevance"], reverse=True)
    return results[:limit]
