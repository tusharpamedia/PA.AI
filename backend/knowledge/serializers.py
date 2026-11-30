from django.contrib.auth import get_user_model
from django.db.models import Count, Prefetch
from rest_framework import serializers

from knowledge.access import can_delete, can_manage_project, can_review
from knowledge.organizations import organization_of
from knowledge.roles import dashboard_role
from knowledge.models import Document, DocumentSummary, Project, ProjectMembership, SummaryReview
from knowledge.services.schemas import SECTION_FIELDS


class UserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    organization = serializers.SerializerMethodField()

    class Meta:
        model = get_user_model()
        fields = ["id", "username", "role", "organization", "is_active"]

    def get_role(self, obj):
        return dashboard_role(obj)

    def get_organization(self, obj):
        return organization_of(obj)


class UserWriteSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(required=False, write_only=True, trim_whitespace=False)
    role = serializers.ChoiceField(choices=["super_admin", "admin", "normal"])
    organization = serializers.CharField(required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)

    def validate_username(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Enter a username.")
        return cleaned

    def validate_password(self, value):
        if value is not None and len(value) < 8:
            raise serializers.ValidationError("Use at least 8 characters.")
        return value


class ProjectSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="owner.username", read_only=True)
    organization = serializers.SerializerMethodField()
    document_count = serializers.IntegerField(read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    permissions = serializers.SerializerMethodField()
    summary_excerpt = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "description",
            "owner",
            "organization",
            "document_count",
            "member_count",
            "summary_excerpt",
            "permissions",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "owner", "created_at", "updated_at"]

    def get_organization(self, obj):
        return organization_of(obj.owner)

    def get_permissions(self, obj):
        user = self.context["request"].user
        allowed = can_manage_project(user, obj)
        return {"edit": allowed, "manage_members": allowed, "delete": allowed}

    def get_summary_excerpt(self, obj):
        return project_summary_excerpt(obj)


class ProjectWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ["name", "description"]

    def validate_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Enter a project name.")
        return cleaned


class MembershipSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    user_id = serializers.IntegerField(source="user.id", read_only=True)

    class Meta:
        model = ProjectMembership
        fields = ["id", "user_id", "username", "role", "created_at"]


class MemberCreateSerializer(serializers.Serializer):
    username = serializers.CharField()


class DocumentSerializer(serializers.ModelSerializer):
    uploader = serializers.CharField(source="uploader.username", read_only=True)
    permissions = serializers.SerializerMethodField()
    chunk_count = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "project",
            "filename",
            "uploader",
            "content_hash",
            "processing_status",
            "safe_error",
            "uploaded_at",
            "updated_at",
            "chunk_count",
            "permissions",
            "markdown_text",
        ]
        read_only_fields = fields

    def __init__(self, *args, **kwargs):
        include_markdown = kwargs.pop("include_markdown", False)
        super().__init__(*args, **kwargs)
        if not include_markdown:
            self.fields.pop("markdown_text")

    def get_chunk_count(self, obj):
        annotated = getattr(obj, "chunk_count", None)
        if annotated is not None:
            return annotated
        return obj.chunks.count()

    def get_permissions(self, obj):
        user = self.context["request"].user
        allowed = can_review(user, obj)
        return {"review": allowed, "delete": can_delete(user, obj), "retry": True}


class EvidenceItemSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=5000)
    source_passage_ids = serializers.ListField(
        child=serializers.CharField(max_length=64),
        required=False,
        default=list,
    )
    uncertainty_note = serializers.CharField(allow_blank=True, required=False, default="", max_length=2000)


class CorrectionsSerializer(serializers.Serializer):
    overview = serializers.CharField(allow_blank=True, max_length=8000)
    overview_passage_ids = serializers.ListField(
        child=serializers.CharField(max_length=64),
        required=False,
        default=list,
    )
    key_learnings = EvidenceItemSerializer(many=True)
    decisions = EvidenceItemSerializer(many=True)
    completed_work = EvidenceItemSerializer(many=True)
    open_tasks = EvidenceItemSerializer(many=True)
    blockers = EvidenceItemSerializer(many=True)
    next_steps = EvidenceItemSerializer(many=True)


class ReviewEventSerializer(serializers.ModelSerializer):
    reviewer = serializers.CharField(source="reviewer.username", read_only=True, allow_null=True)

    class Meta:
        model = SummaryReview
        fields = ["id", "action", "reviewer", "corrections", "created_at"]


def generated_content(summary: DocumentSummary) -> dict:
    content = summary.generated_content or {}
    if content:
        return content
    return _content_from_fields(summary)


def display_content(summary: DocumentSummary) -> dict:
    if summary.corrections and summary.review_status != DocumentSummary.ReviewStatus.UNREVIEWED:
        return summary.corrections
    return generated_content(summary)


def _content_from_fields(summary: DocumentSummary) -> dict:
    payload = {
        "overview": summary.overview,
        "overview_passage_ids": summary.overview_passage_ids,
    }
    for field in SECTION_FIELDS:
        payload[field] = getattr(summary, field)
    return payload


class SummarySerializer(serializers.ModelSerializer):
    display = serializers.SerializerMethodField()
    original = serializers.SerializerMethodField()
    ai_generated = serializers.SerializerMethodField()
    label = serializers.SerializerMethodField()
    reviewer = serializers.CharField(source="reviewer.username", read_only=True, allow_null=True)
    history = ReviewEventSerializer(source="reviews", many=True, read_only=True)
    filename = serializers.CharField(source="document.filename", read_only=True)
    processing_status = serializers.CharField(source="document.processing_status", read_only=True)

    class Meta:
        model = DocumentSummary
        fields = [
            "document",
            "filename",
            "processing_status",
            "display",
            "original",
            "corrections",
            "source_references",
            "model_name",
            "generated_at",
            "review_status",
            "ai_generated",
            "label",
            "reviewer",
            "reviewed_at",
            "history",
        ]

    def get_display(self, obj):
        return display_content(obj)

    def get_original(self, obj):
        return generated_content(obj)

    def get_ai_generated(self, obj):
        return bool(obj.model_name)

    def get_label(self, obj):
        if not obj.model_name:
            return "Not model-generated"
        if obj.review_status == DocumentSummary.ReviewStatus.APPROVED:
            return "Approved"
        if obj.review_status == DocumentSummary.ReviewStatus.CORRECTED:
            return "Corrected"
        return "AI-generated"


def project_summary_excerpt(project) -> str:
    """Three or four lines of overview text taken from the project's Markdown summaries."""
    overviews = []
    pending = False
    documents = list(project.documents.all())
    for document in documents:
        summary = getattr(document, "summary", None)
        if summary is None:
            if document.processing_status in (Document.Status.PENDING, Document.Status.PROCESSING):
                pending = True
            continue
        overview = " ".join(str(display_content(summary).get("overview") or "").split())
        if overview:
            overviews.append(overview)
    if overviews:
        text = " ".join(overviews)
        if len(text) > 480:
            text = text[:477].rsplit(" ", 1)[0].rstrip() + "…"
        return text
    if pending:
        return "A summary is still being prepared from the uploaded Markdown."
    if documents:
        return "The uploaded Markdown does not have a summary yet."
    return "No Markdown has been uploaded for this project."


def annotate_projects(queryset):
    return queryset.annotate(
        document_count=Count("documents", distinct=True),
        member_count=Count("memberships", distinct=True),
    ).select_related("owner__desk_profile").prefetch_related(
        Prefetch(
            "documents",
            queryset=Document.objects.select_related("summary").defer("markdown_text").order_by("-uploaded_at", "-id"),
        )
    )


def annotate_documents(queryset):
    return queryset.annotate(chunk_count=Count("chunks", distinct=True))
