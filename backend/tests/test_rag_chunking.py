from datetime import datetime, timedelta, timezone

from app.rag import store
from app.rag.ingestion import chunk_text


def test_chunking_preserves_content_and_uses_overlap():
    text = "word " * 500
    chunks = chunk_text(text, size=300, overlap=40)
    assert len(chunks) > 1
    assert chunks[0][:20] == "word word word word "
    assert set(chunks[0].split()) == {"word"}


def test_retrieve_overfetches_before_effective_date_filtering(monkeypatch):
    now = datetime.now(timezone.utc)
    expired = (now - timedelta(days=1)).isoformat()
    active = (now + timedelta(days=5)).isoformat()

    class FakeCollection:
        def count(self):
            return 3

        def query(self, query_embeddings, n_results, where):
            assert n_results == 3
            return {
                "documents": [["expired doc", "valid doc 1", "valid doc 2"]],
                "metadatas": [[
                    {"document_id": "d1", "effective_from": "", "effective_to": expired},
                    {"document_id": "d2", "effective_from": "", "effective_to": active},
                    {"document_id": "d3", "effective_from": "", "effective_to": ""},
                ]],
                "distances": [[0.1, 0.2, 0.3]],
            }

    class FakeEmbedder:
        def encode(self, texts):
            class _Arr:
                def tolist(self):
                    return [[0.1, 0.2]]
            return _Arr()

    monkeypatch.setattr(store, "_collection", lambda: FakeCollection())
    monkeypatch.setattr(store, "_embedder", lambda: FakeEmbedder())

    results = store.retrieve("refund", limit=2)
    assert [item["source_id"] for item in results] == ["d2", "d3"]


def test_retrieve_blends_lexical_and_vector_relevance(monkeypatch):
    class FakeCollection:
        def count(self):
            return 2

        def query(self, query_embeddings, n_results, where):
            return {
                "documents": [["general greeting guide", "exact refund policy rules"]],
                "metadatas": [[
                    {"document_id": "d1", "effective_from": "", "effective_to": ""},
                    {"document_id": "d2", "effective_from": "", "effective_to": ""},
                ]],
                "distances": [[0.2, 0.25]],
            }

    class FakeEmbedder:
        def encode(self, texts):
            class _Arr:
                def tolist(self):
                    return [[0.1, 0.2]]
            return _Arr()

    monkeypatch.setattr(store, "_collection", lambda: FakeCollection())
    monkeypatch.setattr(store, "_embedder", lambda: FakeEmbedder())

    results = store.retrieve("refund policy", limit=2)
    assert [item["source_id"] for item in results] == ["d2", "d1"]
