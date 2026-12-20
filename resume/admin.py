from django.contrib import admin

from .models import Feedback, PreviewLink, Resume, UserProfile


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "language", "template_selector", "created_at", "updated_at")
    list_filter = ("language", "template_selector", "created_at")
    search_fields = ("user__username", "user__email", "title")
    date_hierarchy = "created_at"


@admin.register(PreviewLink)
class PreviewLinkAdmin(admin.ModelAdmin):
    list_display = ("kind", "user", "resume", "template_selector", "expires_at", "created_at")
    list_filter = ("kind",)
    raw_id_fields = ("user", "resume")
    # The content is someone's resume; the token hash is useless to a person.
    exclude = ("token_hash", "content", "ip_hash")


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("user", "rating", "page", "short_message", "created_at")
    list_filter = ("rating", "page", "created_at")
    search_fields = ("user__username", "message")
    date_hierarchy = "created_at"

    @admin.display(description="Message")
    def short_message(self, obj):
        return obj.message[:80]


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "ui_language", "privacy_consent_version", "privacy_consent_at")
    search_fields = ("user__username", "user__email")
    raw_id_fields = ("user",)
