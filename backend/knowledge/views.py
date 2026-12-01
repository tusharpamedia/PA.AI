import logging

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from knowledge.access import (
    accessible_projects,
    can_manage_project,
    can_review,
    get_accessible_document,
    get_accessible_project,
    require_owner,
)
from knowledge.models import Document, DocumentSummary, Project, ProjectMembership, SummaryReview, UsageEvent
from knowledge.organizations import ORGANIZATIONS, active_scope, clear_organization, organization_of, set_organization
from knowledge.roles import ADMIN, NORMAL, SUPER_ADMIN, apply_dashboard_role, dashboard_role, is_operator
from knowledge.pagination import RelativePageNumberPagination
from knowledge.retrieval import get_retriever
from knowledge.serializers import (
    CorrectionsSerializer,
    DocumentSerializer,
    MemberCreateSerializer,
    MembershipSerializer,
    ProjectSerializer,
    ProjectWriteSerializer,
    SummarySerializer,
    UserSerializer,
    UserWriteSerializer,
    annotate_documents,
    annotate_projects,
)
from knowledge.services.ai import (
    AIResultError,
    AIUnavailable,
    answer_from_passages,
    provider_for_request,
    provider_payload,
)
from knowledge.services.asking import desk_evidence
from knowledge.services.usage import analytics_payload, record_event
from knowledge.services.processing import RetryInProgress, queue_retry
from knowledge.services.uploads import store_documents

logger = logging.getLogger(__name__)


class PageMixin:
    pagination_class = RelativePageNumberPagination

    def paginate(self, request, items, serializer_class, context):
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(items, request, view=self)
        serializer = serializer_class(page, many=True, context=context)
        return paginator.get_paginated_response(serializer.data)


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok"})


class CsrfView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"detail": "CSRF cookie set.", "errors": {}})


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        username = str(request.data.get("username", "")).strip()
        password = str(request.data.get("password", ""))
        if not username or not password:
            raise ValidationError({"credentials": ["Enter a username and password."]})
        user = authenticate(request, username=username, password=password)
        if user is None:
            raise ValidationError({"credentials": ["Invalid username or password."]})
        if dashboard_role(user) == NORMAL:
            organization = str(request.data.get("organization", "")).strip()
            if organization not in ORGANIZATIONS:
                raise ValidationError({"organization": ["Choose PA or HOMMEA."]})
            set_organization(user, organization)
        login(request, user)
        record_event(user, UsageEvent.Action.LOGIN)
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response({"detail": "Logged out.", "errors": {}})


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class AIProviderView(APIView):
    def get(self, request):
        return Response(provider_payload(provider_for_request(request)))

    def put(self, request):
        selected = request.data.get("provider")
        if selected != "anthropic":
            raise ValidationError({"provider": ["Summaries and answers use Claude Sonnet 5."]})
        request.session["ai_provider"] = "anthropic"
        request.session.modified = True
        return Response(provider_payload(selected))


class UserListView(PageMixin, APIView):
    def get(self, request):
        require_operator(request.user)
        queryset = get_user_model().objects.select_related("desk_profile").order_by("username", "id")
        scope = active_scope()
        if scope == "":
            queryset = queryset.none()
        elif scope:
            queryset = queryset.filter(desk_profile__organization=scope)
        elif dashboard_role(request.user) == ADMIN:
            queryset = queryset.none()
        return self.paginate(request, queryset, UserSerializer, {"request": request})

    def post(self, request):
        require_operator(request.user)
        serializer = UserWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = serializer.validated_data["role"]
        require_role_assignment(request.user, role)
        organization = serializer.validated_data.get("organization", "")
        if dashboard_role(request.user) == ADMIN:
            if not organization_of(request.user):
                raise ValidationError({"organization": ["Your account has no organization yet."]})
        elif role != SUPER_ADMIN and organization not in ORGANIZATIONS:
            raise ValidationError({"organization": ["Choose PA or HOMMEA."]})
        password = serializer.validated_data.get("password")
        if not password:
            raise ValidationError({"password": ["Enter a password."]})
        username = serializer.validated_data["username"]
        if get_user_model().objects.filter(username=username).exists():
            raise ValidationError({"username": ["That username is already taken."]})
        user = get_user_model().objects.create_user(username, password=password)
        if "is_active" in serializer.validated_data:
            user.is_active = serializer.validated_data["is_active"]
        apply_dashboard_role(user, role)
        _assign_organization(request.user, user, serializer.validated_data.get("organization", ""))
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    def patch(self, request, user_id):
        require_operator(request.user)
        user = _get_managed_user(request.user, user_id)
        serializer = UserWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if user.pk == request.user.pk and data.get("role") and data["role"] != dashboard_role(request.user):
            raise ValidationError({"role": ["You cannot change your own role."]})
        if user.pk == request.user.pk and data.get("is_active") is False:
            raise ValidationError({"is_active": ["You cannot deactivate yourself."]})
        if "username" in data and data["username"] != user.username:
            if get_user_model().objects.filter(username=data["username"]).exclude(pk=user.pk).exists():
                raise ValidationError({"username": ["That username is already taken."]})
            user.username = data["username"]
        if "role" in data:
            require_role_assignment(request.user, data["role"], target=user)
            apply_dashboard_role(user, data["role"])
        if data.get("password"):
            user.set_password(data["password"])
        if "is_active" in data:
            user.is_active = data["is_active"]
        user.save()
        if "organization" in data or "role" in data:
            _assign_organization(
                request.user,
                user,
                data.get("organization", organization_of(user)),
                changing=True,
            )
        return Response(UserSerializer(user).data)

    def delete(self, request, user_id):
        require_operator(request.user)
        user = _get_managed_user(request.user, user_id)
        if user.pk == request.user.pk:
            raise ValidationError({"user_id": ["You cannot delete yourself."]})
        user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def require_operator(user) -> None:
    if not is_operator(user):
        raise PermissionDenied("Only an admin can do that.")


def require_role_assignment(actor, role: str, target=None) -> None:
    if dashboard_role(actor) == SUPER_ADMIN:
        return
    if role != NORMAL or (target is not None and dashboard_role(target) != NORMAL):
        raise PermissionDenied("Admins can only manage normal users.")


def _assign_organization(actor, user, organization: str, changing: bool = False) -> None:
    """Super admins belong to neither organization. Everyone else belongs to one."""
    if dashboard_role(user) == SUPER_ADMIN:
        clear_organization(user)
        return
    if dashboard_role(actor) == ADMIN:
        organization = organization_of(actor)
        if not organization:
            raise ValidationError({"organization": ["Your account has no organization yet."]})
    elif organization not in ORGANIZATIONS:
        if changing and organization_of(user) in ORGANIZATIONS and not organization:
            return
        raise ValidationError({"organization": ["Choose PA or HOMMEA."]})
    set_organization(user, organization)


def _get_managed_user(actor, user_id: int):
    user = get_user_model().objects.select_related("desk_profile").filter(pk=user_id).first()
    if user is None:
        raise NotFound("User not found.")
    if dashboard_role(actor) == ADMIN:
        if dashboard_role(user) != NORMAL:
            raise PermissionDenied("Admins can only manage normal users.")
        if organization_of(user) != organization_of(actor):
            raise NotFound("User not found.")
    return user


class ProjectListView(PageMixin, APIView):
    def get(self, request):
        queryset = annotate_projects(accessible_projects(request.user)).order_by("-updated_at", "-id")
        return self.paginate(request, queryset, ProjectSerializer, {"request": request})

    def post(self, request):
        serializer = ProjectWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = Project.objects.create(owner=request.user, **serializer.validated_data)
        ProjectMembership.objects.create(
            project=project,
            user=request.user,
            role=ProjectMembership.Role.OWNER,
        )
        project = annotate_projects(Project.objects.filter(pk=project.pk)).get()
        record_event(request.user, UsageEvent.Action.PROJECT)
        return Response(ProjectSerializer(project, context={"request": request}).data, status=status.HTTP_201_CREATED)


class ProjectDetailView(APIView):
    def get(self, request, project_id):
        project = annotate_projects(accessible_projects(request.user)).filter(pk=project_id).first()
        if project is None:
            raise NotFound("Project not found.")
        return Response(ProjectSerializer(project, context={"request": request}).data)

    def patch(self, request, project_id):
        project = get_accessible_project(request.user, project_id)
        require_owner(request.user, project)
        serializer = ProjectWriteSerializer(project, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        project = annotate_projects(Project.objects.filter(pk=project.pk)).get()
        return Response(ProjectSerializer(project, context={"request": request}).data)

    def delete(self, request, project_id):
        project = get_accessible_project(request.user, project_id)
        if not can_manage_project(request.user, project):
            raise PermissionDenied("Only the project owner can delete this project.")
        project.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemberListView(PageMixin, APIView):
    def get(self, request, project_id):
        project = get_accessible_project(request.user, project_id)
        queryset = project.memberships.select_related("user").order_by("role", "id")
        return self.paginate(request, queryset, MembershipSerializer, {"request": request})

    def post(self, request, project_id):
        project = get_accessible_project(request.user, project_id)
        require_owner(request.user, project)
        serializer = MemberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"].strip()
        user = get_user_model().objects.filter(username=username).first()
        if user is None:
            raise ValidationError({"username": [f"No user named {username} exists. Create the user in admin first."]})
        owner_organization = organization_of(project.owner)
        member_organization = organization_of(user)
        if owner_organization and member_organization and owner_organization != member_organization:
            raise ValidationError({"username": [f"{username} belongs to a different organization."]})
        if project.memberships.filter(user=user).exists():
            raise ValidationError({"username": [f"{username} is already a member."]})
        membership = ProjectMembership.objects.create(
            project=project,
            user=user,
            role=ProjectMembership.Role.MEMBER,
        )
        return Response(MembershipSerializer(membership).data, status=status.HTTP_201_CREATED)


class MemberDetailView(APIView):
    def delete(self, request, project_id, user_id):
        project = get_accessible_project(request.user, project_id)
        require_owner(request.user, project)
        if user_id == project.owner_id:
            raise ValidationError({"user_id": ["The project owner cannot be removed."]})
        membership = project.memberships.filter(user_id=user_id).first()
        if membership is None:
            raise NotFound("Member not found.")
        membership.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProcessingFeedView(APIView):
    def get(self, request):
        documents = Document.objects.filter(project__in=accessible_projects(request.user))
        scope = active_scope()
        if scope == "":
            documents = documents.none()
        elif scope:
            documents = documents.filter(uploader__desk_profile__organization=scope)
        documents = documents.select_related("project", "uploader__desk_profile").defer("markdown_text").order_by("-updated_at", "-id")[:40]
        return Response(
            {
                "results": [
                    {
                        "id": document.id,
                        "filename": document.filename,
                        "project_id": document.project_id,
                        "project_name": document.project.name,
                        "uploader": document.uploader.username,
                        "organization": organization_of(document.uploader),
                        "processing_status": document.processing_status,
                        "uploaded_at": document.uploaded_at.isoformat(),
                        "updated_at": document.updated_at.isoformat(),
                        "safe_error": document.safe_error,
                    }
                    for document in documents
                ]
            }
        )


class DocumentListView(PageMixin, APIView):
    def get(self, request, project_id):
        project = get_accessible_project(request.user, project_id)
        queryset = annotate_documents(
            project.documents.select_related("uploader").defer("markdown_text").order_by("-uploaded_at", "-id")
        )
        return self.paginate(request, queryset, DocumentSerializer, {"request": request})

    def post(self, request, project_id):
        project = get_accessible_project(request.user, project_id)
        uploads = request.FILES.getlist("files")
        if not uploads and request.FILES.get("file"):
            uploads = [request.FILES["file"]]
        created_any, stored = store_documents(
            project,
            request.user,
            uploads,
            provider=provider_for_request(request),
        )
        payload = [
            {
                "duplicate": item["duplicate"],
                "document": DocumentSerializer(item["document"], context={"request": request}).data,
            }
            for item in stored
        ]
        if any(not item["duplicate"] for item in stored):
            record_event(request.user, UsageEvent.Action.UPLOAD)
        return Response(
            {"results": payload},
            status=status.HTTP_201_CREATED if created_any else status.HTTP_200_OK,
        )


class DocumentDetailView(APIView):
    def get(self, request, document_id):
        get_accessible_document(request.user, document_id)
        document = annotate_documents(
            Document.objects.select_related("uploader", "project").filter(pk=document_id)
        ).get()
        return Response(
            DocumentSerializer(document, include_markdown=True, context={"request": request}).data
        )

    def delete(self, request, document_id):
        document = get_accessible_document(request.user, document_id)
        if not can_review(request.user, document):
            raise PermissionDenied("Only the project owner or the uploader can delete this document.")
        document.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DocumentSummaryView(APIView):
    def get(self, request, document_id):
        document = get_accessible_document(request.user, document_id)
        summary = DocumentSummary.objects.filter(document=document).prefetch_related("reviews__reviewer").first()
        if summary is None:
            return Response(
                {
                    "detail": "Summary is not ready.",
                    "errors": {},
                    "processing_status": document.processing_status,
                    "safe_error": document.safe_error,
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(SummarySerializer(summary).data)


class DocumentRetryView(APIView):
    def post(self, request, document_id):
        document = get_accessible_document(request.user, document_id)
        try:
            job = queue_retry(document, provider=provider_for_request(request))
        except RetryInProgress as exc:
            return Response({"detail": str(exc), "errors": {}}, status=status.HTTP_409_CONFLICT)
        document.refresh_from_db()
        record_event(request.user, UsageEvent.Action.RETRY)
        return Response(
            {
                "detail": "Document queued again.",
                "errors": {},
                "job_id": job.id,
                "document": DocumentSerializer(document, context={"request": request}).data,
            }
        )


class DocumentReviewView(APIView):
    def patch(self, request, document_id):
        document = get_accessible_document(request.user, document_id)
        if not can_review(request.user, document):
            raise PermissionDenied("Only the project owner or the uploader can review this summary.")
        summary = DocumentSummary.objects.filter(document=document).first()
        if summary is None:
            return Response(
                {"detail": "Summary is not ready.", "errors": {}},
                status=status.HTTP_409_CONFLICT,
            )
        action = request.data.get("action")
        if action == "approve":
            summary.review_status = DocumentSummary.ReviewStatus.APPROVED
            summary.reviewer = request.user
            summary.reviewed_at = timezone.now()
            summary.save(update_fields=["review_status", "reviewer", "reviewed_at"])
            SummaryReview.objects.create(
                summary=summary,
                reviewer=request.user,
                action=SummaryReview.Action.APPROVED,
            )
            record_event(request.user, UsageEvent.Action.REVIEW)
        elif action == "correct":
            corrections = CorrectionsSerializer(data=request.data.get("corrections"))
            corrections.is_valid(raise_exception=True)
            summary.corrections = corrections.validated_data
            summary.review_status = DocumentSummary.ReviewStatus.CORRECTED
            summary.reviewer = request.user
            summary.reviewed_at = timezone.now()
            summary.save(update_fields=["corrections", "review_status", "reviewer", "reviewed_at"])
            SummaryReview.objects.create(
                summary=summary,
                reviewer=request.user,
                action=SummaryReview.Action.CORRECTED,
                corrections=corrections.validated_data,
            )
            record_event(request.user, UsageEvent.Action.REVIEW)
        else:
            raise ValidationError({"action": ["Choose approve or correct."]})
        summary = DocumentSummary.objects.prefetch_related("reviews__reviewer").get(pk=summary.pk)
        return Response(SummarySerializer(summary).data)


class AnalyticsView(APIView):
    def get(self, request):
        require_operator(request.user)
        return Response(analytics_payload(request.user))


class SearchView(APIView):
    pagination_class = RelativePageNumberPagination

    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if not query:
            raise ValidationError({"q": ["Enter a search query."]})
        project_raw = request.query_params.get("project_id")
        project_id = None
        if project_raw:
            try:
                project_id = int(project_raw)
            except ValueError as exc:
                raise ValidationError({"project_id": ["project_id must be an integer."]}) from exc
        record_event(request.user, UsageEvent.Action.SEARCH)
        hits = get_retriever().search(
            user=request.user,
            query=query,
            project_id=project_id,
            limit=100,
        )
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(hits, request, view=self)
        return paginator.get_paginated_response([_hit_payload(hit) for hit in page])


class AskView(APIView):
    def post(self, request, project_id):
        get_accessible_project(request.user, project_id)
        question = _question(request)
        limit = _ask_limit(request)
        passages = get_retriever().search_passages(
            user=request.user,
            query=question,
            project_id=project_id,
            limit=limit,
        )
        return _answer_response(request, question, passages, project_id)


class DeskAskView(APIView):
    def post(self, request):
        question = _question(request)
        passages = desk_evidence(request.user, question, _ask_limit(request))
        return _answer_response(request, question, passages, None)


def _question(request) -> str:
    question = str(request.data.get("question", "")).strip()
    if not question:
        raise ValidationError({"question": ["Enter a question."]})
    if len(question) > 2000:
        raise ValidationError({"question": ["Keep the question under 2000 characters."]})
    return question


def _ask_limit(request) -> int:
    limit = settings.ASK_PASSAGE_LIMIT
    if request.data.get("limit") not in (None, ""):
        try:
            limit = int(request.data.get("limit"))
        except (TypeError, ValueError) as exc:
            raise ValidationError({"limit": ["limit must be an integer."]}) from exc
    return max(1, min(limit, 12))


def _answer_response(request, question: str, passages, project_id):
    try:
        result = answer_from_passages(
            question,
            passages,
            provider=provider_for_request(request),
        )
    except AIUnavailable as exc:
        return Response(
            {"detail": str(exc), "errors": {}},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except AIResultError:
        return Response(
            {"detail": "The AI service returned an unusable answer.", "errors": {}},
            status=status.HTTP_502_BAD_GATEWAY,
        )
    except Exception as exc:
        logger.error("answer failed for project %s with %s", project_id, exc.__class__.__name__)
        return Response(
            {"detail": "The AI service could not answer this question.", "errors": {}},
            status=status.HTTP_502_BAD_GATEWAY,
        )
    result["passage_count"] = len(passages)
    record_event(request.user, UsageEvent.Action.ASK, model=settings.ANTHROPIC_MODEL)
    return Response(result)


def _hit_payload(hit) -> dict:
    uploaded = hit.uploaded_at.isoformat() if hit.uploaded_at else None
    return {
        "kind": hit.kind,
        "passage_id": hit.passage_id,
        "document_id": hit.document_id,
        "project_id": hit.project_id,
        "filename": hit.filename,
        "heading": hit.heading,
        "snippet": hit.snippet,
        "start_line": hit.start_line,
        "end_line": hit.end_line,
        "uploaded_at": uploaded,
        "score": hit.score,
        "retrieval": "keyword",
    }
