from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models


class UserProfile(models.Model):
    class Organization(models.TextChoices):
        PA = "PA", "PA"
        HOMMEA = "HOMMEA", "HOMMEA"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="desk_profile",
    )
    organization = models.CharField(max_length=20, choices=Organization.choices)

    def __str__(self) -> str:
        return f"{self.user_id} {self.organization}"


class Project(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_projects",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]

    def __str__(self) -> str:
        return self.name


class ProjectMembership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MEMBER = "member", "Member"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_memberships",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "user"], name="unique_project_member"),
        ]
        ordering = ["role", "id"]

    def __str__(self) -> str:
        return f"{self.user_id} {self.role} on {self.project_id}"


class Document(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="documents")
    uploader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_documents",
    )
    filename = models.CharField(max_length=255)
    markdown_text = models.TextField()
    content_hash = models.CharField(max_length=64)
    processing_status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    safe_error = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "content_hash"],
                name="unique_document_hash_per_project",
            ),
        ]
        ordering = ["-uploaded_at", "-id"]
        indexes = [
            models.Index(fields=["project", "processing_status"]),
        ]

    def __str__(self) -> str:
        return self.filename


class DocumentChunk(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    passage_id = models.CharField(max_length=64)
    chunk_index = models.PositiveIntegerField()
    heading = models.TextField(blank=True)
    text = models.TextField()
    start_line = models.PositiveIntegerField()
    end_line = models.PositiveIntegerField()
    search_vector = SearchVectorField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["document", "passage_id"], name="unique_passage_id"),
            models.UniqueConstraint(fields=["document", "chunk_index"], name="unique_chunk_index"),
        ]
        ordering = ["chunk_index"]
        indexes = [
            GinIndex(fields=["search_vector"], name="chunk_search_gin"),
        ]

    def __str__(self) -> str:
        return self.passage_id


class DocumentSummary(models.Model):
    class ReviewStatus(models.TextChoices):
        UNREVIEWED = "unreviewed", "Unreviewed"
        APPROVED = "approved", "Approved"
        CORRECTED = "corrected", "Corrected"

    document = models.OneToOneField(Document, on_delete=models.CASCADE, related_name="summary")
    overview = models.TextField(blank=True)
    overview_passage_ids = models.JSONField(default=list)
    key_learnings = models.JSONField(default=list)
    decisions = models.JSONField(default=list)
    completed_work = models.JSONField(default=list)
    open_tasks = models.JSONField(default=list)
    blockers = models.JSONField(default=list)
    next_steps = models.JSONField(default=list)
    source_references = models.JSONField(default=list)
    generated_content = models.JSONField(default=dict)
    corrections = models.JSONField(null=True, blank=True)
    model_name = models.CharField(max_length=120, blank=True)
    generated_at = models.DateTimeField()
    review_status = models.CharField(
        max_length=20,
        choices=ReviewStatus.choices,
        default=ReviewStatus.UNREVIEWED,
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_summaries",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    search_text = models.TextField(blank=True)
    search_vector = SearchVectorField(null=True)

    class Meta:
        indexes = [
            GinIndex(fields=["search_vector"], name="summary_search_gin"),
        ]

    def __str__(self) -> str:
        return f"Summary for {self.document_id}"


class SummaryReview(models.Model):
    class Action(models.TextChoices):
        APPROVED = "approved", "Approved"
        CORRECTED = "corrected", "Corrected"
        REGENERATED = "regenerated", "Regenerated"

    summary = models.ForeignKey(DocumentSummary, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="summary_review_events",
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    corrections = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.action} on summary {self.summary_id}"


class ProcessingJob(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="jobs")
    ai_provider = models.CharField(max_length=20, default="anthropic")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    locked_by = models.CharField(max_length=64, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)
    safe_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["status", "locked_until"]),
        ]

    def __str__(self) -> str:
        return f"Job {self.pk} for document {self.document_id}"


class UsageEvent(models.Model):
    class Action(models.TextChoices):
        LOGIN = "login", "Sign in"
        UPLOAD = "upload", "Upload"
        SUMMARIZE = "summarize", "Summarize"
        ASK = "ask", "Ask"
        SEARCH = "search", "Search"
        RETRY = "retry", "Retry"
        REVIEW = "review", "Review"
        PROJECT = "project", "Project"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="usage_events",
    )
    organization = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=20, choices=Action.choices)
    feature = models.CharField(max_length=80)
    model = models.CharField(max_length=120, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    estimated_cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["action", "created_at"]),
            models.Index(fields=["user", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.action} by {self.user_id}"
