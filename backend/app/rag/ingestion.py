from pathlib import Path


def extract_text(path: str) -> list[tuple[str, int | None]]:
    file = Path(path)
    suffix = file.suffix.lower()
    if suffix == ".txt":
        return [(file.read_text(encoding="utf-8-sig"), None)]
    if suffix == ".pdf":
        from pypdf import PdfReader
        return [(page.extract_text() or "", i + 1) for i, page in enumerate(PdfReader(path).pages)]
    if suffix == ".docx":
        from docx import Document
        doc = Document(path)
        return [("\n".join(p.text for p in doc.paragraphs), None)]
    raise ValueError("Supported knowledge formats are PDF, DOCX, and TXT")


def chunk_text(text: str, size: int = 900, overlap: int = 120) -> list[str]:
    clean = " ".join(text.split())
    if not clean:
        return []
    chunks, start = [], 0
    while start < len(clean):
        end = min(len(clean), start + size)
        if end < len(clean):
            boundary = clean.rfind(" ", start, end)
            if boundary > start + size // 2:
                end = boundary
        chunks.append(clean[start:end])
        if end >= len(clean):
            break
        start = end - overlap
    return chunks
