from pydantic import BaseModel


class KnowledgeSource(BaseModel):
    document_id: str
    document_name: str
    version: str
    category: str
    section: str | None = None
    page: int | None = None
    text: str
    relevance: float | None = None
