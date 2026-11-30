import hashlib
import logging
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from knowledge.models import Document, ProcessingJob

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".md", ".markdown"}


def decode_markdown_upload(uploaded) -> tuple[str, str]:
    filename = Path(uploaded.name or "").name
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValidationError({"files": [f"{filename or 'file'} must be a .md or .markdown file."]})
    if len(filename) > 255:
        raise ValidationError({"files": [f"{filename} is longer than 255 characters."]})
    raw = uploaded.read()
    if not isinstance(raw, (bytes, bytearray)):
        raise ValidationError({"files": [f"{filename} could not be read."]})
    if len(raw) > settings.MAX_UPLOAD_BYTES:
        raise ValidationError(
            {"files": [f"{filename} is larger than {settings.MAX_UPLOAD_BYTES} bytes."]}
        )
    if b"\x00" in raw:
        raise ValidationError({"files": [f"{filename} is not valid UTF-8 Markdown."]})
    try:
        text = bytes(raw).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError({"files": [f"{filename} is not valid UTF-8 Markdown."]}) from exc
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.strip() == "":
        raise ValidationError({"files": [f"{filename} is empty."]})
    return filename, text


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def store_documents(project, user, uploads, provider: str = "anthropic") -> tuple[bool, list[dict]]:
    if not uploads:
        raise ValidationError({"files": ["Choose at least one Markdown file."]})
    if len(uploads) > settings.MAX_UPLOAD_FILES:
        raise ValidationError({"files": [f"Upload at most {settings.MAX_UPLOAD_FILES} files at once."]})
    decoded = [decode_markdown_upload(item) for item in uploads]
    results = []
    created_any = False
    for filename, text in decoded:
        digest = content_hash(text)
        existing = Document.objects.filter(project=project, content_hash=digest).first()
        if existing is not None:
            results.append({"duplicate": True, "document": existing})
            continue
        try:
            with transaction.atomic():
                document = Document.objects.create(
                    project=project,
                    uploader=user,
                    filename=filename,
                    markdown_text=text,
                    content_hash=digest,
                    processing_status=Document.Status.PENDING,
                )
                ProcessingJob.objects.create(
                    document=document,
                    ai_provider=provider,
                    status=ProcessingJob.Status.QUEUED,
                    max_attempts=settings.JOB_MAX_ATTEMPTS,
                )
        except IntegrityError:
            document = Document.objects.get(project=project, content_hash=digest)
            results.append({"duplicate": True, "document": document})
            continue
        created_any = True
        logger.info(
            "queued document %s project %s bytes %s",
            document.id,
            project.id,
            len(text.encode("utf-8")),
        )
        results.append({"duplicate": False, "document": document})
    return created_any, results
