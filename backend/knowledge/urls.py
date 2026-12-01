from django.urls import path

from knowledge import views

urlpatterns = [
    path("health/", views.HealthView.as_view(), name="health"),
    path("auth/csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("auth/login/", views.LoginView.as_view(), name="auth-login"),
    path("auth/logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", views.MeView.as_view(), name="auth-me"),
    path("ai/provider/", views.AIProviderView.as_view(), name="ai-provider"),
    path("users/", views.UserListView.as_view(), name="user-list"),
    path("users/<int:user_id>/", views.UserDetailView.as_view(), name="user-detail"),
    path("processing/", views.ProcessingFeedView.as_view(), name="processing-feed"),
    path("projects/", views.ProjectListView.as_view(), name="project-list"),
    path("projects/<int:project_id>/", views.ProjectDetailView.as_view(), name="project-detail"),
    path("projects/<int:project_id>/members/", views.MemberListView.as_view(), name="member-list"),
    path(
        "projects/<int:project_id>/members/<int:user_id>/",
        views.MemberDetailView.as_view(),
        name="member-detail",
    ),
    path("projects/<int:project_id>/documents/", views.DocumentListView.as_view(), name="document-list"),
    path("analytics/", views.AnalyticsView.as_view(), name="analytics"),
    path("ask/", views.DeskAskView.as_view(), name="desk-ask"),
    path("projects/<int:project_id>/ask/", views.AskView.as_view(), name="project-ask"),
    path("documents/<int:document_id>/", views.DocumentDetailView.as_view(), name="document-detail"),
    path("documents/<int:document_id>/summary/", views.DocumentSummaryView.as_view(), name="document-summary"),
    path("documents/<int:document_id>/retry/", views.DocumentRetryView.as_view(), name="document-retry"),
    path("documents/<int:document_id>/review/", views.DocumentReviewView.as_view(), name="document-review"),
    path("search/", views.SearchView.as_view(), name="search"),
]
