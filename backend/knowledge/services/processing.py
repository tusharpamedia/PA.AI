import logging
import os
import socket
from datetime import timedelta

from django.conf import settings
from django.contrib.postgres.search import SearchVector
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from knowledge.models import Document, DocumentChunk, DocumentSummary, ProcessingJob, SummaryReview
from knowledge.retrieval.base import Passage
from knowledge.services.ai import AIResultError, AIUnavailable, JobLost, summarize_passages
from knowledge.services.chunking import split_markdown
from knowledge.services.schemas import SECTION_FIELDS
from knowledge.services.validation import search_text_for

logger = logging.getLogger(__name__)


def worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"[:64]


def _worker_pid_alive(locked_by: str) -> bool:
    pid_text = (locked_by or "").rsplit(":", 1)[-1]
    if not pid_text.isdigit():
        return False
    try:
        os.kill(int(pid_text), 0)
    except OSError:
        return False
    return True


def safe_error_message(exc: BaseException) -> str:
    if isinstance(exc, AIUnavailable):
        return str(exc)
    return f"{exc.__class__.__name__}: the processing step failed."


def recover_interrupted_jobs() -> int:
    now = timezone.now()
    recovered = 0
    stale_ids = list(
        ProcessingJob.objects.filter(
            status=ProcessingJob.Status.RUNNING,
            locked_until__lt=now,
        ).values_list("id", flat=True)
    )
    for job_id in stale_ids:
        with transaction.atomic():
            try:
                job = ProcessingJob.objects.select_for_update().get(
                    pk=job_id,
                    status=ProcessingJob.Status.RUNNING,
                )
            except ProcessingJob.DoesNotExist:
                continue
            document = Document.objects.select_for_update().filter(pk=job.document_id).first()
            if document is None:
                job.delete()
                recovered += 1
                continue
            # A live worker is still parsing. Refreshing the page must not queue it again.
            if _worker_pid_alive(job.locked_by):
                job.locked_until = now + timedelta(seconds=settings.JOB_LEASE_SECONDS)
                job.save(update_fields=["locked_until", "updated_at"])
                continue
            if job.attempts >= job.max_attempts:
                message = "Processing was interrupted and the retry limit was reached."
                job.status = ProcessingJob.Status.FAILED
                job.finished_at = now
                job.locked_until = None
                job.locked_by = ""
                job.safe_error = message
                job.save()
                document.processing_status = Document.Status.FAILED
                document.safe_error = message
                document.save(update_fields=["processing_status", "safe_error", "updated_at"])
            else:
                job.status = ProcessingJob.Status.QUEUED
                job.locked_until = None
                job.locked_by = ""
                job.safe_error = ""
                job.save()
                document.processing_status = Document.Status.PENDING
                document.safe_error = ""
                document.save(update_fields=["processing_status", "safe_error", "updated_at"])
            recovered += 1
    return recovered


def process_available(limit: int = 10, worker: str | None = None) -> int:
    owner = worker or worker_id()
    recover_interrupted_jobs()
    processed = 0
    while processed < limit:
        job = claim_next_job(owner)
        if job is None:
            break
        execute_claimed_job(job, owner)
        processed += 1
    return processed


def claim_next_job(owner: str) -> ProcessingJob | None:
    now = timezone.now()
    with transaction.atomic():
        job = (
            ProcessingJob.objects.select_for_update(skip_locked=True)
            .select_related("document")
            .filter(status=ProcessingJob.Status.QUEUED, attempts__lt=F("max_attempts"))
            .order_by("created_at", "id")
            .first()
        )
        if job is None:
            return None
        document = Document.objects.select_for_update().filter(pk=job.document_id).first()
        if document is None:
            job.delete()
            return None
        job.status = ProcessingJob.Status.RUNNING
        job.attempts += 1
        job.locked_by = owner
        job.locked_until = now + timedelta(seconds=settings.JOB_LEASE_SECONDS)
        job.started_at = now
        job.safe_error = ""
        job.save()
        document.processing_status = Document.Status.PROCESSING
        document.safe_error = ""
        document.save(update_fields=["processing_status", "safe_error", "updated_at"])
        job.document = document
        return job


def execute_claimed_job(job: ProcessingJob, owner: str) -> str:
    document = job.document
    document_id = document.id
    filename = document.filename
    project_id = document.project_id
    uploaded_at = document.uploaded_at
    text = document.markdown_text
    passages = passages_for_document(
        document_id=document_id,
        project_id=project_id,
        filename=filename,
        uploaded_at=uploaded_at,
        markdown=text,
    )

    def heartbeat() -> None:
        updated = ProcessingJob.objects.filter(
            pk=job.id,
            locked_by=owner,
            status=ProcessingJob.Status.RUNNING,
        ).update(locked_until=timezone.now() + timedelta(seconds=settings.JOB_LEASE_SECONDS))
        if not updated:
            raise JobLost("The processing lease was lost.")

    try:
        payload = summarize_passages(passages, heartbeat=heartbeat, provider=job.ai_provider)
        from knowledge.models import UsageEvent
        from knowledge.services.usage import record_event

        record_event(
            document.uploader,
            UsageEvent.Action.SUMMARIZE,
            model=payload.get("model_name") or "",
        )
    except JobLost:
        logger.info("job %s lost its lease", job.id)
        return "lost"
    except AIUnavailable as exc:
        # Do not start the same file again. The user can press Retry.
        return mark_failure(job.id, owner, str(exc), give_up=True)
    except (AIResultError, Exception) as exc:
        if isinstance(exc, AIResultError):
            logger.error("job %s document %s validation failed", job.id, document_id)
        else:
            logger.error(
                "job %s document %s failed with %s",
                job.id,
                document_id,
                exc.__class__.__name__,
            )
        return mark_failure(job.id, owner, safe_error_message(exc))
    try:
        return commit_success(
            job_id=job.id,
            owner=owner,
            passages=passages,
            payload=payload,
        )
    except Exception as exc:
        logger.error(
            "job %s document %s could not be saved (%s)",
            job.id,
            document_id,
            exc.__class__.__name__,
        )
        return mark_failure(job.id, owner, safe_error_message(exc))


def passages_for_document(*, document_id, project_id, filename, uploaded_at, markdown) -> list[Passage]:
    drafts = split_markdown(markdown, max_chars=settings.CHUNK_MAX_CHARS)
    passages = []
    for draft in drafts:
        passages.append(
            Passage(
                passage_id=f"p-{document_id}-{draft.index:04d}",
                document_id=document_id,
                project_id=project_id,
                filename=filename,
                heading=draft.heading,
                text=draft.text,
                start_line=draft.start_line,
                end_line=draft.end_line,
                uploaded_at=uploaded_at,
            )
        )
    return passages


def mark_failure(job_id: int, owner: str, message: str, give_up: bool = False) -> str:
    now = timezone.now()
    with transaction.atomic():
        try:
            job = ProcessingJob.objects.select_for_update().get(pk=job_id)
        except ProcessingJob.DoesNotExist:
            return "discarded"
        if job.locked_by != owner:
            return "discarded"
        document = Document.objects.select_for_update().filter(pk=job.document_id).first()
        if document is None:
            job.delete()
            return "discarded"
        if give_up or job.attempts >= job.max_attempts:
            job.status = ProcessingJob.Status.FAILED
            job.finished_at = now
            job.locked_until = None
            job.safe_error = message
            job.save()
            document.processing_status = Document.Status.FAILED
            document.safe_error = message
            document.save(update_fields=["processing_status", "safe_error", "updated_at"])
            return "failed"
        job.status = ProcessingJob.Status.QUEUED
        job.locked_until = None
        job.locked_by = ""
        job.safe_error = ""
        job.save()
        document.processing_status = Document.Status.PENDING
        document.safe_error = ""
        document.save(update_fields=["processing_status", "safe_error", "updated_at"])
        return "requeued"


def commit_success(*, job_id: int, owner: str, passages: list[Passage], payload: dict) -> str:
    now = timezone.now()
    with transaction.atomic():
        try:
            job = ProcessingJob.objects.select_for_update().get(pk=job_id)
        except ProcessingJob.DoesNotExist:
            return "discarded"
        if job.status != ProcessingJob.Status.RUNNING or job.locked_by != owner:
            return "discarded"
        document = Document.objects.select_for_update().filter(pk=job.document_id).first()
        if document is None:
            return "discarded"
        DocumentChunk.objects.filter(document=document).delete()
        DocumentChunk.objects.bulk_create(
            [
                DocumentChunk(
                    document=document,
                    passage_id=passage.passage_id,
                    chunk_index=index,
                    heading=passage.heading,
                    text=passage.text,
                    start_line=passage.start_line,
                    end_line=passage.end_line,
                )
                for index, passage in enumerate(passages)
            ]
        )
        if passages:
            DocumentChunk.objects.filter(document=document).update(
                search_vector=(
                    SearchVector("heading", weight="A", config="english")
                    + SearchVector("text", weight="B", config="english")
                )
            )
        regenerated = DocumentSummary.objects.filter(document=document).exists()
        summary, _created = DocumentSummary.objects.get_or_create(
            document=document,
            defaults={"generated_at": now, "generated_content": {}},
        )
        _apply_summary(summary, payload, now)
        summary.save()
        DocumentSummary.objects.filter(pk=summary.pk).update(
            search_vector=SearchVector("search_text", config="english")
        )
        if regenerated:
            SummaryReview.objects.create(
                summary=summary,
                reviewer=None,
                action=SummaryReview.Action.REGENERATED,
                corrections=None,
            )
        document.processing_status = Document.Status.COMPLETED
        document.safe_error = ""
        document.save(update_fields=["processing_status", "safe_error", "updated_at"])
        job.status = ProcessingJob.Status.SUCCEEDED
        job.finished_at = now
        job.locked_until = None
        job.safe_error = ""
        job.save()
        logger.info("job %s document %s completed", job.id, document.id)
        return "saved"


def _apply_summary(summary: DocumentSummary, payload: dict, generated_at) -> None:
    stored = {field: payload.get(field, []) for field in SECTION_FIELDS}
    stored["overview"] = payload.get("overview", "")
    stored["overview_passage_ids"] = payload.get("overview_passage_ids", [])
    summary.overview = stored["overview"]
    summary.overview_passage_ids = stored["overview_passage_ids"]
    for field in SECTION_FIELDS:
        setattr(summary, field, stored[field])
    summary.source_references = payload.get("source_references", [])
    summary.generated_content = stored | {"source_references": summary.source_references}
    summary.corrections = None
    summary.model_name = payload.get("model_name", "")
    summary.generated_at = generated_at
    summary.review_status = DocumentSummary.ReviewStatus.UNREVIEWED
    summary.reviewer = None
    summary.reviewed_at = None
    summary.search_text = search_text_for(stored)


def queue_retry(document: Document, provider: str = "anthropic") -> ProcessingJob:
    if document.jobs.filter(
        status__in=[ProcessingJob.Status.QUEUED, ProcessingJob.Status.RUNNING]
    ).exists():
        raise RetryInProgress("This document is already queued or processing.")
    document.processing_status = Document.Status.PENDING
    document.safe_error = ""
    document.save(update_fields=["processing_status", "safe_error", "updated_at"])
    return ProcessingJob.objects.create(
        document=document,
        ai_provider=provider,
        status=ProcessingJob.Status.QUEUED,
        max_attempts=settings.JOB_MAX_ATTEMPTS,
    )


class RetryInProgress(Exception):
    pass
