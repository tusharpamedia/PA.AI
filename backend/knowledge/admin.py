from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from knowledge.organizations import ORGANIZATIONS, clear_organization, organization_of, set_organization
from knowledge.roles import ROLE_CHOICES, SUPER_ADMIN, apply_dashboard_role, dashboard_role, set_role_flags
from knowledge.models import (
    Document,
    DocumentChunk,
    DocumentSummary,
    ProcessingJob,
    Project,
    ProjectMembership,
    SummaryReview,
)


class MembershipInline(admin.TabularInline):
    model = ProjectMembership
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "created_at", "updated_at")
    search_fields = ("name", "description", "owner__username")
    autocomplete_fields = ["owner"]
    inlines = [MembershipInline]


@admin.register(ProjectMembership)
class ProjectMembershipAdmin(admin.ModelAdmin):
    list_display = ("project", "user", "role", "created_at")
    list_filter = ("role",)
    autocomplete_fields = ["project", "user"]


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("filename", "project", "uploader", "processing_status", "uploaded_at")
    list_filter = ("processing_status",)
    search_fields = ("filename", "content_hash", "project__name")
    readonly_fields = ("content_hash", "uploaded_at", "updated_at")


@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = ("passage_id", "document", "chunk_index", "start_line", "end_line")
    search_fields = ("passage_id", "heading")
    readonly_fields = ("search_vector",)


@admin.register(DocumentSummary)
class DocumentSummaryAdmin(admin.ModelAdmin):
    list_display = ("document", "model_name", "review_status", "generated_at", "reviewer")
    list_filter = ("review_status",)
    readonly_fields = ("search_vector",)


@admin.register(SummaryReview)
class SummaryReviewAdmin(admin.ModelAdmin):
    list_display = ("summary", "action", "reviewer", "created_at")
    list_filter = ("action",)


@admin.register(ProcessingJob)
class ProcessingJobAdmin(admin.ModelAdmin):
    list_display = ("id", "document", "ai_provider", "status", "attempts", "max_attempts", "locked_until", "created_at")
    list_filter = ("status", "ai_provider")


class DashboardRoleChangeForm(UserChangeForm):
    dashboard_role = forms.ChoiceField(choices=ROLE_CHOICES, label="Dashboard role")
    organization = forms.ChoiceField(
        choices=[("", "---------"), *((item, item) for item in ORGANIZATIONS)],
        required=False,
        label="Organization",
    )

    class Meta(UserChangeForm.Meta):
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "is_active",
            "groups",
            "last_login",
            "date_joined",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if getattr(self.instance, "pk", None):
            self.fields["dashboard_role"].initial = dashboard_role(self.instance)
            self.fields["organization"].initial = organization_of(self.instance)

    def clean(self):
        cleaned = super().clean()
        _require_organization(cleaned)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        role = self.cleaned_data["dashboard_role"]
        if commit:
            apply_dashboard_role(user, role)
            _save_organization(user, role, self.cleaned_data.get("organization", ""))
            self.save_m2m()
        else:
            set_role_flags(user, role)
        return user


class DashboardRoleCreationForm(UserCreationForm):
    dashboard_role = forms.ChoiceField(choices=ROLE_CHOICES, initial="normal", label="Dashboard role")
    organization = forms.ChoiceField(
        choices=[("", "---------"), *((item, item) for item in ORGANIZATIONS)],
        required=False,
        label="Organization",
    )

    def clean(self):
        cleaned = super().clean()
        _require_organization(cleaned)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        role = self.cleaned_data["dashboard_role"]
        if commit:
            apply_dashboard_role(user, role)
            _save_organization(user, role, self.cleaned_data.get("organization", ""))
        else:
            set_role_flags(user, role)
        return user


def _require_organization(cleaned) -> None:
    role = cleaned.get("dashboard_role")
    organization = cleaned.get("organization") or ""
    if role and role != SUPER_ADMIN and organization not in ORGANIZATIONS:
        raise forms.ValidationError({"organization": "Choose PA or HOMMEA."})


def _save_organization(user, role: str, organization: str) -> None:
    if role == SUPER_ADMIN:
        clear_organization(user)
        return
    set_organization(user, organization)


class DashboardUserAdmin(UserAdmin):
    form = DashboardRoleChangeForm
    add_form = DashboardRoleCreationForm
    list_display = ("username", "email", "dashboard_role_label", "organization_label", "is_active", "last_login")
    list_filter = ("is_superuser", "is_staff", "is_active")
    fieldsets = (
        (None, {"fields": ("username", "password", "dashboard_role", "organization")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email")}),
        ("Status", {"fields": ("is_active", "groups")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("username", "password1", "password2", "dashboard_role", "organization"),
            },
        ),
    )

    @admin.display(description="Role")
    def dashboard_role_label(self, obj):
        return dict(ROLE_CHOICES).get(dashboard_role(obj), dashboard_role(obj))

    @admin.display(description="Organization")
    def organization_label(self, obj):
        return organization_of(obj) or "—"


admin.site.unregister(get_user_model())
admin.site.register(get_user_model(), DashboardUserAdmin)
