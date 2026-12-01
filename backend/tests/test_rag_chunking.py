from app.rag.ingestion import chunk_text


def test_chunking_preserves_content_and_uses_overlap():
    text = "word " * 500
    chunks = chunk_text(text, size=300, overlap=40)
    assert len(chunks) > 1
    assert chunks[0][:20] == "word word word word "
    assert set(chunks[0].split()) == {"word"}
