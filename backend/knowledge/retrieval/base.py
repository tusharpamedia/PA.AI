from dataclasses import dataclass
from datetime import datetime


@dataclass
class Passage:
    passage_id: str
    document_id: int
    filename: str
    heading: str
    text: str
    start_line: int
    end_line: int
    project_id: int | None = None
    uploaded_at: datetime | None = None
    snippet: str = ""
    score: float = 0.0


@dataclass
class SearchHit:
    kind: str
    passage_id: str | None
    document_id: int
    project_id: int
    filename: str
    heading: str
    snippet: str
    start_line: int | None
    end_line: int | None
    uploaded_at: datetime | None
    score: float


class Retriever:
    """Keyword retrieval today. A semantic retriever can implement the same methods later."""

    def search(self, *, user, query: str, project_id: int | None, limit: int) -> list[SearchHit]:
        raise NotImplementedError

    def search_passages(self, *, user, query: str, project_id: int | None, limit: int) -> list[Passage]:
        raise NotImplementedError
