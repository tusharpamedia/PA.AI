from django.db.models import Q
from rest_framework.exceptions import NotFound, PermissionDenied

from knowledge.models import Document, Project
from knowledge.organizations import active_scope, organization_of
from knowledge.roles import is_operator


def accessible_projects(user):
    if not user.is_authenticated:
        return Project.objects.none()
    if user.is_superuser:
        scope = active_scope()
        if scope == "":
            return Project.objects.none()
        queryset = Project.objects.all()
        if scope:
            queryset = queryset.filter(owner__desk_profile__organization=scope)
        return queryset
    if user.is_staff:
        organization = organization_of(user)
        if not organization:
            return Project.objects.none()
        return Project.objects.filter(owner__desk_profile__organization=organization)
    return Project.objects.filter(Q(owner=user) | Q(memberships__user=user)).distinct()


def get_accessible_project(user, project_id) -> Project:
    project = accessible_projects(user).filter(pk=project_id).first()
    if project is None:
        raise NotFound("Project not found.")
    return project


def get_accessible_document(user, document_id) -> Document:
    document = (
        Document.objects.select_related("project", "uploader", "summary")
        .filter(pk=document_id, project__in=accessible_projects(user))
        .first()
    )
    if document is None:
        raise NotFound("Document not found.")
    return document


def user_is_owner(user, project: Project) -> bool:
    return project.owner_id == user.id


def can_manage_project(user, project: Project) -> bool:
    return is_operator(user) or user_is_owner(user, project)


def require_owner(user, project: Project) -> None:
    if not can_manage_project(user, project):
        raise PermissionDenied("Only the project owner can do that.")


def can_review(user, document: Document) -> bool:
    if is_operator(user):
        return True
    return user.id in {document.uploader_id, document.project.owner_id}


def can_delete(user, document: Document) -> bool:
    return can_review(user, document)
