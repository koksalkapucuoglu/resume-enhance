from django.contrib import admin

from .models import OAuthClient, OAuthToken


@admin.register(OAuthClient)
class OAuthClientAdmin(admin.ModelAdmin):
    list_display = ("client_name", "client_id", "created_at")
    search_fields = ("client_name", "client_id")
    readonly_fields = ("client_id", "created_at")


@admin.register(OAuthToken)
class OAuthTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "client", "revoked", "access_expires_at", "last_used_at", "created_at")
    list_filter = ("revoked",)
    search_fields = ("user__username", "client__client_name")
    raw_id_fields = ("user", "client")
    exclude = ("access_hash", "refresh_hash")
