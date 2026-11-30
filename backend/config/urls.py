from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Knowledge Desk"
admin.site.site_title = "Knowledge Desk"
admin.site.index_title = "Administration"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("knowledge.urls")),
]
