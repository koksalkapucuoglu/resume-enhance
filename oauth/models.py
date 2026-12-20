"""
OAuth 2.1 for MCP clients.

An MCP client (Claude, Claude Code, opencode, Cursor...) registers itself,
sends the person here to sign in and approve, and gets a token it presents to
/mcp. This replaces copying an API token by hand, which only developers did.

Nothing secret is stored in the clear: codes and tokens are kept as sha256
hashes, so a database leak does not hand out working credentials.
"""

import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


def hash_secret(value):
    return hashlib.sha256((value or "").encode()).hexdigest()


def new_secret(prefix):
    """An opaque credential; the prefix tells a human what kind it is."""
    return f"{prefix}_{secrets.token_urlsafe(32)}"


class OAuthClient(models.Model):
    """
    A client registered through Dynamic Client Registration (RFC 7591).

    Every client is public (no secret): MCP clients run on people's machines
    or as hosted apps that use PKCE, and a secret in a desktop app is not
    secret. What protects the flow is PKCE plus an exact redirect URI.
    """

    client_id = models.CharField(max_length=64, unique=True)
    client_name = models.CharField(max_length=200, blank=True, default="")
    client_uri = models.URLField(max_length=500, blank=True, default="")
    redirect_uris = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.client_name or self.client_id

    @property
    def display_name(self):
        return self.client_name or "An MCP client"


class AuthorizationCode(models.Model):
    """A one-time code from the consent screen, exchanged for tokens."""

    code_hash = models.CharField(max_length=64, unique=True)
    client = models.ForeignKey(OAuthClient, on_delete=models.CASCADE, related_name="codes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    redirect_uri = models.TextField()
    code_challenge = models.CharField(max_length=128)
    scope = models.CharField(max_length=200, blank=True, default="")
    resource = models.CharField(max_length=500, blank=True, default="")
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_expired(self):
        return self.expires_at <= timezone.now()


class OAuthToken(models.Model):
    """
    An access token and its refresh token.

    Refresh tokens rotate: using one revokes this row and issues a new one, so
    a stolen refresh token stops working as soon as the real client refreshes.
    """

    access_hash = models.CharField(max_length=64, unique=True)
    refresh_hash = models.CharField(max_length=64, unique=True)
    client = models.ForeignKey(OAuthClient, on_delete=models.CASCADE, related_name="tokens")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="oauth_tokens"
    )
    scope = models.CharField(max_length=200, blank=True, default="")
    resource = models.CharField(max_length=500, blank=True, default="")
    access_expires_at = models.DateTimeField()
    refresh_expires_at = models.DateTimeField()
    revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def access_valid(self):
        return not self.revoked and self.access_expires_at > timezone.now()

    def refresh_valid(self):
        return not self.revoked and self.refresh_expires_at > timezone.now()
