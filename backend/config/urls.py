from django.contrib import admin
from django.contrib.staticfiles.views import serve
from django.urls import include, path, re_path

admin.site.site_header = "Knowledge Desk"
admin.site.site_title = "Knowledge Desk"
admin.site.index_title = "Administration"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("knowledge.urls")),
    # Admin CSS and JS. Gunicorn does not serve these on its own.
    re_path(r"^static/(?P<path>.*)$", serve, {"insecure": True}),
]
