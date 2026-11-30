from django.conf import settings
from django.http import JsonResponse

from knowledge.organizations import ORGANIZATIONS, organization_of, reset_active_scope, set_active_scope


class TrustProxyOriginMiddleware:
    """Accept the site the browser is actually on when Next proxies Django admin.

    The sidebar used to link to 127.0.0.1. Admin now stays on the public host,
    and the login form posts back to that host.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.META.get("HTTP_X_PAAI_PROXY") == "1":
            origin = request.META.get("HTTP_ORIGIN", "").strip().rstrip("/")
            trusted = settings.CSRF_TRUSTED_ORIGINS
            if origin and origin not in trusted:
                trusted.append(origin)
        return self.get_response(request)


class OrganizationScopeMiddleware:
    """Limit a super admin to one organization, or keep an admin inside their own."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = set_active_scope(None)
        try:
            user = getattr(request, "user", None)
            if getattr(user, "is_authenticated", False) and user.is_superuser:
                raw = (request.headers.get("X-Organization") or request.GET.get("organization") or "").strip()
                if raw:
                    if raw not in ORGANIZATIONS:
                        return JsonResponse(
                            {"detail": "Validation failed.", "errors": {"organization": ["Choose PA, HOMMEA, or both."]}},
                            status=400,
                        )
                    set_active_scope(raw)
            elif getattr(user, "is_authenticated", False) and user.is_staff:
                set_active_scope(organization_of(user) or "")
            return self.get_response(request)
        finally:
            reset_active_scope(token)
