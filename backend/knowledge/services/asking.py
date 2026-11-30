"""Evidence for a question asked across every project the user can open."""

from knowledge.access import accessible_projects
from knowledge.retrieval.base import Passage
from knowledge.retrieval import get_retriever
from knowledge.serializers import annotate_projects, project_summary_excerpt

_SKIPPED_EXCERPTS = (
    "A summary is still being prepared",
    "The uploaded Markdown does not have a summary",
    "No Markdown has been uploaded",
)


def desk_evidence(user, question: str, limit: int) -> list[Passage]:
    """Project summaries first, then file and summary passages that match the question."""
    overviews = _project_overviews(user)
    retriever = get_retriever()
    matched = retriever.search_summary_passages(user=user, query=question, project_id=None, limit=limit)
    matched += retriever.search_passages(user=user, query=question, project_id=None, limit=limit)
    seen = set()
    ordered: list[Passage] = []
    for passage in overviews + matched:
        if not passage.text.strip() or passage.passage_id in seen:
            continue
        seen.add(passage.passage_id)
        ordered.append(passage)
    return ordered[: limit + len(overviews)]


def _project_overviews(user) -> list[Passage]:
    projects = annotate_projects(accessible_projects(user)).order_by("-updated_at", "-id")[:8]
    passages = []
    for project in projects:
        text = project_summary_excerpt(project)
        if not text or text.startswith(_SKIPPED_EXCERPTS):
            continue
        document = next(
            (item for item in project.documents.all() if getattr(item, "summary", None) is not None),
            None,
        )
        if document is None:
            continue
        passages.append(
            Passage(
                passage_id=f"project-{project.id}",
                document_id=document.id,
                project_id=project.id,
                filename=project.name,
                heading="Summary",
                text=text,
                start_line=1,
                end_line=1,
                score=0.2,
            )
        )
    return passages
