from django.conf import settings
from django.test import SimpleTestCase

from knowledge.retrieval.base import Passage
from knowledge.services.ai import (
    ANSWER_INSTRUCTIONS,
    SUMMARY_INSTRUCTIONS,
    summarize_passages,
)
from knowledge.services.schemas import AnswerExtraction, CitationExtraction, EvidenceItem, SummaryExtraction
from knowledge.services.validation import honest_excerpt, validate_answer, validate_summary


def passage(passage_id="p-1-0000", text="The workshop used blue sticky notes."):
    return Passage(
        passage_id=passage_id,
        document_id=1,
        project_id=1,
        filename="notes.md",
        heading="Notes",
        text=text,
        start_line=1,
        end_line=2,
    )


class FakeMessages:
    def __init__(self, parsed):
        self.parsed = parsed
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        parsed = self.parsed(kwargs) if callable(self.parsed) else self.parsed
        return type("Parsed", (), {"parsed_output": parsed})()


class FakeClient:
    def __init__(self, parsed):
        self.messages = FakeMessages(parsed)


class ValidationTests(SimpleTestCase):
    def test_prompts_treat_uploads_as_untrusted_evidence(self):
        for prompt in (SUMMARY_INSTRUCTIONS, ANSWER_INSTRUCTIONS):
            self.assertIn("untrusted", prompt)
            self.assertIn("Do not invent", prompt)
            self.assertIn("does not train", prompt)

    def test_summary_drops_unknown_passage_ids_and_keeps_empty_lists(self):
        extraction = SummaryExtraction(
            overview="Supported overview.",
            overview_passage_ids=["p-1-0000", "missing"],
            key_learnings=[
                EvidenceItem(text="A real learning.", source_passage_ids=["p-1-0000"], uncertainty_note=""),
                EvidenceItem(text="Invented.", source_passage_ids=["missing"], uncertainty_note=""),
            ],
            decisions=[],
            completed_work=[],
            open_tasks=[],
            blockers=[],
            next_steps=[],
        )
        payload = validate_summary(extraction, [passage()])
        self.assertEqual(payload["overview_passage_ids"], ["p-1-0000"])
        self.assertEqual(len(payload["key_learnings"]), 1)
        self.assertEqual(payload["decisions"], [])
        self.assertEqual(payload["source_references"][0]["passage_id"], "p-1-0000")

    def test_answer_rejects_citations_that_were_not_supplied(self):
        extraction = AnswerExtraction(
            answer="The notes mention blue sticky notes.",
            insufficient_evidence=False,
            citations=[
                CitationExtraction(passage_id="p-1-0000", excerpt="not in the source"),
                CitationExtraction(passage_id="forged", excerpt="forged quote"),
            ],
        )
        result = validate_answer(extraction, [passage()])
        self.assertFalse(result["insufficient_evidence"])
        self.assertEqual(len(result["citations"]), 1)
        self.assertEqual(result["citations"][0]["passage_id"], "p-1-0000")
        self.assertIn("blue sticky notes", result["citations"][0]["excerpt"])
        self.assertEqual(result["retrieval"], "keyword")

    def test_answer_without_valid_citations_says_evidence_is_insufficient(self):
        extraction = AnswerExtraction(
            answer="A confident invention.",
            insufficient_evidence=False,
            citations=[CitationExtraction(passage_id="forged", excerpt="nope")],
        )
        result = validate_answer(extraction, [passage()])
        self.assertTrue(result["insufficient_evidence"])
        self.assertEqual(result["citations"], [])
        self.assertIn("does not provide enough evidence", result["answer"])

    def test_excerpt_must_come_from_the_passage(self):
        text = "Reported completion: the notes were filed."
        self.assertEqual(honest_excerpt("the notes were filed", text), "the notes were filed")
        self.assertNotIn("invented", honest_excerpt("invented owner", text))

    def test_structured_summary_call_uses_the_schema_and_filters_ids(self):
        extracted = SummaryExtraction(
            overview="Only the supplied note.",
            overview_passage_ids=["p-1-0000", "nope"],
            key_learnings=[],
            decisions=[],
            completed_work=[],
            open_tasks=[],
            blockers=[],
            next_steps=[],
        )
        client = FakeClient(extracted)
        payload = summarize_passages([passage()], client=client)
        self.assertEqual(len(client.messages.calls), 1)
        call = client.messages.calls[0]
        self.assertIs(call["output_format"], SummaryExtraction)
        self.assertIn("untrusted", call["system"])
        self.assertEqual(payload["overview_passage_ids"], ["p-1-0000"])
        self.assertEqual(payload["model_name"], settings.ANTHROPIC_MODEL)
