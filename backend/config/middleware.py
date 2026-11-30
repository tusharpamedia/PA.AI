from django.conf import settings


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
