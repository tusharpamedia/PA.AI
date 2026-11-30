"""The desk has two organizations. A normal user chooses one at login."""

from contextvars import ContextVar

from knowledge.models import UserProfile

ORGANIZATIONS = (UserProfile.Organization.PA, UserProfile.Organization.HOMMEA)
# None means every organization. "" means the viewer has no organization.
# "PA" or "HOMMEA" means that organization only.
_scope: ContextVar[str | None] = ContextVar("organization_scope", default=None)


def organization_of(user) -> str:
    try:
        return user.desk_profile.organization
    except UserProfile.DoesNotExist:
        return ""


def set_organization(user, organization: str) -> None:
    if organization not in ORGANIZATIONS:
        raise ValueError(f"Unknown organization: {organization}")
    profile, _created = UserProfile.objects.update_or_create(
        user=user,
        defaults={"organization": organization},
    )
    user.desk_profile = profile


def set_active_scope(organization: str | None):
    return _scope.set(organization)


def reset_active_scope(token) -> None:
    _scope.reset(token)


def active_scope() -> str | None:
    return _scope.get()


def clear_organization(user) -> None:
    UserProfile.objects.filter(user=user).delete()
    try:
        del user.desk_profile
    except UserProfile.DoesNotExist:
        pass
