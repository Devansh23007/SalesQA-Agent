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

    results = store.retrieve("refund", owner_id="owner-a", limit=2)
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

    results = store.retrieve("refund policy", owner_id="owner-a", limit=2)
    assert [item["source_id"] for item in results] == ["d2", "d1"]


def test_retrieve_splits_long_query_into_embedding_windows(monkeypatch):
    class FakeCollection:
        def count(self):
            return 1

        def query(self, query_embeddings, n_results, where):
            assert len(query_embeddings) == 3
            return {"documents": [["refund procedure"]] * 3,
                "metadatas": [[{"document_id": "d1", "effective_from": "", "effective_to": ""}]] * 3,
                "distances": [[0.1]] * 3}

    class FakeEmbedder:
        def encode(self, texts):
            assert len(texts) == 3
            class _Arr:
                def tolist(self):
                    return [[0.1, 0.2]] * 3
            return _Arr()

    monkeypatch.setattr(store, "_collection", lambda: FakeCollection())
    monkeypatch.setattr(store, "_embedder", lambda: FakeEmbedder())
    query = " ".join(f"word{i}" for i in range(250))
    assert len(store.retrieve(query, owner_id="owner-a", limit=1)) == 1


def test_retrieve_discards_chunks_below_relevance_cutoff(monkeypatch):
    class FakeCollection:
        def count(self):
            return 1

        def query(self, query_embeddings, n_results, where):
            return {"documents": [["unrelated text"]],
                "metadatas": [[{"document_id": "d1", "effective_from": "", "effective_to": ""}]],
                "distances": [[1.0]]}

    class FakeEmbedder:
        def encode(self, texts):
            class _Arr:
                def tolist(self): return [[0.1]]
            return _Arr()

    monkeypatch.setattr(store, "_collection", lambda: FakeCollection())
    monkeypatch.setattr(store, "_embedder", lambda: FakeEmbedder())
    monkeypatch.setattr(store.settings, "rag_min_relevance", 0.4)
    assert store.retrieve("random query", owner_id="owner-a", limit=1) == []


def test_retrieval_filters_owner_inside_chroma_query(monkeypatch):
    queried_filters = []

    class FakeCollection:
        def count(self):
            return 2

        def query(self, query_embeddings, n_results, where):
            queried_filters.append(where)
            assert where == {"$and": [{"status": "approved"}, {"owner_id": "owner-b"}]}
            # Simulate Chroma applying the owner filter before returning vectors.
            return {"documents": [["B approved policy"]],
                    "metadatas": [[{"document_id": "doc-b", "owner_id": "owner-b",
                                     "effective_from": "", "effective_to": ""}]],
                    "distances": [[0.1]]}

    class FakeEmbedder:
        def encode(self, texts):
            class Array:
                def tolist(self): return [[0.1, 0.2]]
            return Array()

    monkeypatch.setattr(store, "_collection", lambda: FakeCollection())
    monkeypatch.setattr(store, "_embedder", lambda: FakeEmbedder())
    results = store.retrieve("policy", owner_id="owner-b", limit=2)
    assert queried_filters
    assert [item["source_id"] for item in results] == ["doc-b"]
