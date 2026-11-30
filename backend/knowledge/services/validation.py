"""Pure checks for model output. Invalid citations are removed, not trusted."""

from knowledge.retrieval.base import Passage
from knowledge.services.schemas import SECTION_FIELDS, AnswerExtraction, SummaryExtraction


def validate_summary(extraction: SummaryExtraction, passages: list[Passage]) -> dict:
    allowed = {passage.passage_id: passage for passage in passages}
    overview_ids = _known_ids(extraction.overview_passage_ids, allowed)
    sections = {}
    cited: list[str] = list(overview_ids)
    for field in SECTION_FIELDS:
        cleaned = []
        for item in getattr(extraction, field):
            text = item.text.strip()
            if not text:
                continue
            ids = _known_ids(item.source_passage_ids, allowed)
            if not ids:
                continue
            cleaned.append(
                {
                    "text": text,
                    "source_passage_ids": ids,
                    "uncertainty_note": item.uncertainty_note.strip(),
                }
            )
            cited.extend(ids)
        sections[field] = cleaned
    payload = {
        "overview": extraction.overview.strip(),
        "overview_passage_ids": overview_ids,
        **sections,
    }
    payload["source_references"] = source_references(cited, allowed)
    return payload


def validate_answer(extraction: AnswerExtraction, passages: list[Passage]) -> dict:
    allowed = {passage.passage_id: passage for passage in passages}
    citations = []
    seen = set()
    for item in extraction.citations:
        passage = allowed.get(item.passage_id)
        if passage is None or item.passage_id in seen:
            continue
        seen.add(item.passage_id)
        citations.append(
            {
                "passage_id": passage.passage_id,
                "document_id": passage.document_id,
                "project_id": passage.project_id,
                "filename": passage.filename,
                "heading": passage.heading,
                "start_line": passage.start_line,
                "end_line": passage.end_line,
                "excerpt": honest_excerpt(item.excerpt, passage.text),
            }
        )
    insufficient = extraction.insufficient_evidence or not citations
    if insufficient:
        answer = (
            "The uploaded material does not provide enough evidence to answer that question."
        )
        citations = []
        insufficient = True
    else:
        answer = extraction.answer.strip() or (
            "The uploaded material does not provide enough evidence to answer that question."
        )
        if answer.startswith("The uploaded material does not provide enough evidence"):
            insufficient = True
            citations = []
    return {
        "answer": answer,
        "insufficient_evidence": insufficient,
        "citations": citations,
        "retrieval": "keyword",
    }


def honest_excerpt(excerpt: str, passage_text: str) -> str:
    cleaned = " ".join(excerpt.split())
    if cleaned and cleaned in " ".join(passage_text.split()):
        return cleaned[:500]
    compact = passage_text.strip()
    if not compact:
        return ""
    return compact.split("\n", 1)[0][:240]


def source_references(passage_ids: list[str], allowed: dict[str, Passage]) -> list[dict]:
    references = []
    seen = set()
    for passage_id in passage_ids:
        if passage_id in seen or passage_id not in allowed:
            continue
        seen.add(passage_id)
        passage = allowed[passage_id]
        references.append(
            {
                "passage_id": passage.passage_id,
                "document_id": passage.document_id,
                "filename": passage.filename,
                "heading": passage.heading,
                "start_line": passage.start_line,
                "end_line": passage.end_line,
                "excerpt": honest_excerpt("", passage.text),
            }
        )
    return references


def _known_ids(passage_ids: list[str], allowed: dict[str, Passage]) -> list[str]:
    known = []
    seen = set()
    for passage_id in passage_ids:
        if passage_id in allowed and passage_id not in seen:
            known.append(passage_id)
            seen.add(passage_id)
    return known


def search_text_for(payload: dict) -> str:
    parts = [payload.get("overview", "")]
    for field in SECTION_FIELDS:
        for item in payload.get(field, []):
            parts.append(item.get("text", ""))
            note = item.get("uncertainty_note", "")
            if note:
                parts.append(note)
    return "\n".join(part for part in parts if part)
