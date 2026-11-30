from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    text: str = Field(
        description=(
            "One statement supported by the supplied passages. "
            "Do not invent owners, dates, decisions, or results."
        )
    )
    source_passage_ids: list[str] = Field(
        description="Passage ids that support the statement. Use an empty list only when the statement itself is empty."
    )
    uncertainty_note: str = Field(
        description="Uncertainty, proposal-versus-completion distinction, or scope limit from the source. Empty string if none."
    )


class SummaryExtraction(BaseModel):
    overview: str = Field(description="Short overview using only supported information. Empty string if the passages have no substance.")
    overview_passage_ids: list[str] = Field(description="Passage ids supporting the overview.")
    key_learnings: list[EvidenceItem]
    decisions: list[EvidenceItem]
    completed_work: list[EvidenceItem] = Field(
        description="Work the source reports as already completed. Do not place proposals here."
    )
    open_tasks: list[EvidenceItem]
    blockers: list[EvidenceItem]
    next_steps: list[EvidenceItem] = Field(
        description="Proposed or planned next steps. Keep these separate from completed work."
    )


class CitationExtraction(BaseModel):
    passage_id: str
    excerpt: str = Field(description="A short quote copied from the cited passage. Empty string if you cannot quote it.")


class AnswerExtraction(BaseModel):
    answer: str
    insufficient_evidence: bool = Field(
        description="True when the supplied passages do not support a reliable answer."
    )
    citations: list[CitationExtraction]


SECTION_FIELDS = (
    "key_learnings",
    "decisions",
    "completed_work",
    "open_tasks",
    "blockers",
    "next_steps",
)
