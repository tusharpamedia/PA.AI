import hashlib
import logging
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from knowledge.models import Document, ProcessingJob
from knowledge.services.conversation import normalize_import

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".md", ".markdown", ".txt", ".json"}


def decode_markdown_upload(uploaded) -> list[tuple[str, str]]:
    filename = Path(uploaded.name or "").name
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            {"files": [f"{filename or 'file'} must be a .md, .markdown, .txt, or .json file."]}
        )
    if len(filename) > 255:
        raise ValidationError({"files": [f"{filename} is longer than 255 characters."]})
    raw = uploaded.read()
    if not isinstance(raw, (bytes, bytearray)):
        raise ValidationError({"files": [f"{filename} could not be read."]})
    if len(raw) > settings.MAX_UPLOAD_BYTES:
        raise ValidationError(
            {"files": [f"{filename} is larger than {settings.MAX_UPLOAD_BYTES // 1000} KB. Split the conversation and import it in smaller parts."]}
        )
    if b"\x00" in raw:
        raise ValidationError({"files": [f"{filename} is not a text conversation. Upload Markdown, text, or a JSON export."]})
    try:
        text = bytes(raw).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError(
            {"files": [f"{filename} is not UTF-8 text. In TextEdit, choose Format → Make Plain Text, then save it again."]}
        ) from exc
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.strip() == "":
        raise ValidationError({"files": [f"{filename} is empty."]})
    documents = normalize_import(filename, text, max_documents=settings.MAX_UPLOAD_FILES)
    for prepared_name, _prepared_text in documents:
        if len(prepared_name) > 255:
            raise ValidationError({"files": [f"{prepared_name} is longer than 255 characters."]})
    return documents


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def store_documents(project, user, uploads, provider: str = "anthropic") -> tuple[bool, list[dict]]:
    if not uploads:
        raise ValidationError({"files": ["Add a conversation file or paste a conversation."]})
    if len(uploads) > settings.MAX_UPLOAD_FILES:
        raise ValidationError({"files": [f"Upload at most {settings.MAX_UPLOAD_FILES} files at once."]})
    decoded = []
    for item in uploads:
        decoded.extend(decode_markdown_upload(item))
    if len(decoded) > settings.MAX_UPLOAD_FILES:
        raise ValidationError(
            {"files": [f"That import contains {len(decoded)} conversations. Keep at most {settings.MAX_UPLOAD_FILES}."]}
        )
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
