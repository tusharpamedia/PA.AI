"""Dashboard roles mapped onto Django's staff and superuser flags.

Super admin and admin can open the Django admin and manage every knowledge
table there. A normal user only uses the projects they own or belong to.
"""

from django.contrib.auth.models import Permission

SUPER_ADMIN = "super_admin"
ADMIN = "admin"
NORMAL = "normal"
ROLE_CHOICES = (
    (SUPER_ADMIN, "Super admin"),
    (ADMIN, "Admin"),
    (NORMAL, "Normal user"),
)


def dashboard_role(user) -> str:
    if getattr(user, "is_superuser", False):
        return SUPER_ADMIN
    if getattr(user, "is_staff", False):
        return ADMIN
    return NORMAL


def is_operator(user) -> bool:
    return bool(user.is_authenticated and (user.is_superuser or user.is_staff))


def set_role_flags(user, role: str) -> None:
    if role == SUPER_ADMIN:
        user.is_superuser = True
        user.is_staff = True
    elif role == ADMIN:
        user.is_superuser = False
        user.is_staff = True
    elif role == NORMAL:
        user.is_superuser = False
        user.is_staff = False
    else:
        raise ValueError(f"Unknown dashboard role: {role}")


def sync_knowledge_permissions(user) -> None:
    """Staff admins need explicit model permissions. Superusers already bypass them."""
    permissions = Permission.objects.filter(content_type__app_label="knowledge")
    if user.is_staff and not user.is_superuser:
        user.user_permissions.add(*permissions)
    else:
        user.user_permissions.remove(*list(permissions))


def apply_dashboard_role(user, role: str) -> None:
    set_role_flags(user, role)
    user.save()
    sync_knowledge_permissions(user)
