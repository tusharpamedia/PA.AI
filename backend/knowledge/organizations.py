"""The desk has two organizations. A normal user chooses one at login."""

from knowledge.models import UserProfile

ORGANIZATIONS = (UserProfile.Organization.PA, UserProfile.Organization.HOMMEA)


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


def clear_organization(user) -> None:
    UserProfile.objects.filter(user=user).delete()
    try:
        del user.desk_profile
    except UserProfile.DoesNotExist:
        pass
