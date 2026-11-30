import re

from django.contrib.postgres.search import SearchHeadline, SearchQuery, SearchRank
from django.db.models import F, Q
from django.db.utils import Error as DatabaseError

from knowledge.access import accessible_projects, get_accessible_project
from knowledge.models import DocumentChunk, DocumentSummary
from knowledge.retrieval.base import Passage, Retriever, SearchHit


def snippet_around(text: str, query: str, radius: int = 90) -> str:
    compact = " ".join(text.split())
    if not compact:
        return ""
    words = [word for word in re.findall(r"\w+", query.lower()) if len(word) > 1]
    haystack = compact.lower()
    index = -1
    for word in words:
        index = haystack.find(word)
        if index >= 0:
            break
    if index < 0:
        return compact[: radius * 2]
    start = max(0, index - radius)
    end = min(len(compact), index + radius)
    prefix = "" if start == 0 else "..."
    suffix = "" if end == len(compact) else "..."
    return f"{prefix}{compact[start:end]}{suffix}"


class KeywordRetriever(Retriever):
    """PostgreSQL full-text search, with a plain text match when FTS returns nothing.

    This is keyword retrieval. It does not embed text or perform semantic search.
    """

    def search(self, *, user, query: str, project_id: int | None, limit: int) -> list[SearchHit]:
        project_ids = self._project_ids(user, project_id)
        passage_hits = [
            self._hit_from_passage(passage)
            for passage in self._passage_query(project_ids, query, limit)
        ]
        summary_hits = self._summary_hits(project_ids, query, limit)
        combined = passage_hits + summary_hits
        combined.sort(key=lambda hit: (-hit.score, hit.filename, hit.passage_id or ""))
        return combined[:limit]

    def search_passages(self, *, user, query: str, project_id: int | None, limit: int) -> list[Passage]:
        project_ids = self._project_ids(user, project_id)
        return self._passage_query(project_ids, query, limit)

    def search_summary_passages(self, *, user, query: str, project_id: int | None, limit: int) -> list[Passage]:
        project_ids = self._project_ids(user, project_id)
        return [self._passage_from_summary(summary, score) for summary, score in self._matching_summaries(project_ids, query, limit)]

    def _project_ids(self, user, project_id: int | None) -> list[int]:
        if project_id is not None:
            project = get_accessible_project(user, project_id)
            return [project.id]
        return list(accessible_projects(user).values_list("id", flat=True))

    def _passage_query(self, project_ids: list[int], query: str, limit: int) -> list[Passage]:
        if not project_ids or not query.strip():
            return []
        base = DocumentChunk.objects.select_related("document").filter(document__project_id__in=project_ids)
        try:
            search_query = SearchQuery(query, config="english", search_type="plain")
            ranked = list(
                base.annotate(
                    rank=SearchRank(F("search_vector"), search_query),
                    headline=SearchHeadline(
                        "text",
                        search_query,
                        config="english",
                        start_sel="",
                        stop_sel="",
                        max_words=28,
                        min_words=8,
                    ),
                )
                .filter(rank__gt=0)
                .order_by("-rank", "document_id", "chunk_index")[:limit]
            )
        except DatabaseError:
            ranked = []
        if ranked:
            return [self._passage_from_chunk(chunk, score=float(chunk.rank or 0)) for chunk in ranked]
        return self._fallback_passages(base, query, limit)

    def _fallback_passages(self, base, query: str, limit: int) -> list[Passage]:
        words = [word for word in re.findall(r"\w+", query) if len(word) > 1][:6]
        if not words:
            return []
        condition = Q()
        for word in words:
            condition |= Q(text__icontains=word)
            condition |= Q(heading__icontains=word)
            condition |= Q(document__filename__icontains=word)
        matches = list(base.filter(condition).order_by("-document__uploaded_at", "chunk_index")[:limit])
        return [self._passage_from_chunk(chunk, score=0.01, query=query) for chunk in matches]

    def _summary_hits(self, project_ids: list[int], query: str, limit: int) -> list[SearchHit]:
        hits = []
        for summary, score in self._matching_summaries(project_ids, query, limit):
            snippet = getattr(summary, "headline", None) or snippet_around(summary.search_text, query)
            hits.append(self._hit_from_summary(summary, snippet=snippet or "", score=score))
        return hits

    def _matching_summaries(self, project_ids: list[int], query: str, limit: int):
        if not project_ids or not query.strip():
            return []
        base = DocumentSummary.objects.select_related("document__project").filter(document__project_id__in=project_ids)
        try:
            search_query = SearchQuery(query, config="english", search_type="plain")
            ranked = list(
                base.annotate(
                    rank=SearchRank(F("search_vector"), search_query),
                    headline=SearchHeadline(
                        "search_text",
                        search_query,
                        config="english",
                        start_sel="",
                        stop_sel="",
                        max_words=28,
                        min_words=8,
                    ),
                )
                .filter(rank__gt=0)
                .order_by("-rank")[:limit]
            )
        except DatabaseError:
            ranked = []
        if ranked:
            return [(summary, float(summary.rank or 0)) for summary in ranked]
        words = [word for word in re.findall(r"\w+", query) if len(word) > 1][:6]
        if not words:
            return []
        condition = Q()
        for word in words:
            condition |= Q(search_text__icontains=word) | Q(document__filename__icontains=word)
        return [(summary, 0.01) for summary in base.filter(condition).order_by("-document__uploaded_at")[:limit]]

    def _passage_from_summary(self, summary, score: float) -> Passage:
        document = summary.document
        reference = (summary.source_references or [{}])[0] if summary.source_references else {}
        text = (summary.search_text or summary.overview or "").strip()
        if len(text) > 4000:
            text = text[:3997].rsplit(" ", 1)[0].rstrip() + "…"
        return Passage(
            passage_id=f"summary-{document.id}",
            document_id=document.id,
            project_id=document.project_id,
            filename=document.filename,
            heading=f"{document.project.name} summary",
            text=text,
            start_line=int(reference.get("start_line") or 1),
            end_line=int(reference.get("end_line") or 1),
            uploaded_at=document.uploaded_at,
            snippet=getattr(summary, "headline", None) or snippet_around(text, ""),
            score=score,
        )

    def _passage_from_chunk(self, chunk, score: float, query: str = "") -> Passage:
        document = chunk.document
        snippet = getattr(chunk, "headline", None) or snippet_around(chunk.text, query)
        return Passage(
            passage_id=chunk.passage_id,
            document_id=document.id,
            project_id=document.project_id,
            filename=document.filename,
            heading=chunk.heading,
            text=chunk.text,
            start_line=chunk.start_line,
            end_line=chunk.end_line,
            uploaded_at=document.uploaded_at,
            snippet=snippet or "",
            score=score,
        )

    def _hit_from_passage(self, passage: Passage) -> SearchHit:
        return SearchHit(
            kind="passage",
            passage_id=passage.passage_id,
            document_id=passage.document_id,
            project_id=passage.project_id or 0,
            filename=passage.filename,
            heading=passage.heading,
            snippet=passage.snippet,
            start_line=passage.start_line,
            end_line=passage.end_line,
            uploaded_at=passage.uploaded_at,
            score=passage.score,
        )

    def _hit_from_summary(self, summary, snippet: str, score: float) -> SearchHit:
        document = summary.document
        reference = (summary.source_references or [{}])[0] if summary.source_references else {}
        return SearchHit(
            kind="summary",
            passage_id=reference.get("passage_id"),
            document_id=document.id,
            project_id=document.project_id,
            filename=document.filename,
            heading=reference.get("heading") or "Summary",
            snippet=snippet or snippet_around(summary.overview, ""),
            start_line=reference.get("start_line"),
            end_line=reference.get("end_line"),
            uploaded_at=document.uploaded_at,
            score=score,
        )
