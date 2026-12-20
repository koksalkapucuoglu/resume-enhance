"""
OAuth 2.1 authorization server for MCP clients.

The flow an MCP client follows (MCP authorization spec, 2025-06-18+):

1. It calls /mcp without a token and gets 401 with
   ``WWW-Authenticate: Bearer resource_metadata="…/.well-known/oauth-protected-resource/mcp"``.
2. It reads that document (RFC 9728), which names this site as the
   authorization server, then reads /.well-known/oauth-authorization-server
   (RFC 8414).
3. It registers itself at /oauth/register (RFC 7591) and gets a client_id.
4. It opens /oauth/authorize in the person's browser with a PKCE challenge.
   The person signs in (password or Google) and approves on our consent page.
5. We redirect back with a one-time code; the client exchanges it at
   /oauth/token for an access token (1 hour) and a refresh token (rotating).
6. It calls /mcp with ``Authorization: Bearer <access token>``.

Rules this module holds to:
  * Public clients only, PKCE S256 required, exact redirect URI match (any
    port on loopback, RFC 8252 §7.3).
  * Codes and tokens are stored as hashes.
  * Errors that happen before the redirect URI is trusted are shown on our
    own page, never redirected — otherwise we would be an open redirector.
"""

import base64
import hashlib
import json
import logging
import re
from datetime import timedelta
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl

from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from core.net import ip_hash, over_limit

from .models import AuthorizationCode, OAuthClient, OAuthToken, hash_secret, new_secret

logger = logging.getLogger(__name__)

SCOPE = "resumes"
CODE_TTL = timedelta(minutes=10)
ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=60)
REGISTRATIONS_PER_HOUR = 30

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
BLOCKED_SCHEMES = {"javascript", "data", "file", "vbscript", "about", "blob", "ftp", "ws", "wss"}
PRIVATE_SCHEME = re.compile(r"[a-z][a-z0-9+.\-]*")


# --------------------------------------------------------------------------
# URLs and helpers
# --------------------------------------------------------------------------


def issuer(request):
    """This site's origin, e.g. https://resustackapp.com (no trailing slash)."""
    return request.build_absolute_uri("/").rstrip("/")


def resource_url(request):
    """The protected resource: the MCP endpoint."""
    return issuer(request) + "/mcp"


def resource_metadata_url(request):
    return issuer(request) + "/.well-known/oauth-protected-resource/mcp"


def www_authenticate(request, error=None):
    """The challenge /mcp answers 401 with; it tells a client where to start."""
    value = f'Bearer resource_metadata="{resource_metadata_url(request)}"'
    if error:
        value += f', error="{error}"'
    return value


def _cors(response):
    """
    Metadata, registration and token endpoints may be called from a browser
    (MCP Inspector, web clients). They carry no cookies, so any origin is fine.
    """
    response["Access-Control-Allow-Origin"] = "*"
    response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response["Access-Control-Allow-Headers"] = "Content-Type, Authorization, MCP-Protocol-Version"
    response["Access-Control-Max-Age"] = "86400"
    return response


def _json(payload, status=200):
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    response["Pragma"] = "no-cache"
    return _cors(response)


def _oauth_error(error, description, status=400):
    return _json({"error": error, "error_description": description}, status=status)


def _preflight():
    return _cors(HttpResponse(status=204))


def valid_redirect_uri(uri):
    """
    https anywhere; http only on loopback; private-use schemes (cursor://,
    vscode://) for desktop apps. Never javascript:, data:, file: and the like,
    and never a fragment.
    """
    if not isinstance(uri, str) or not uri or len(uri) > 500:
        return False
    parsed = urlparse(uri)
    scheme = parsed.scheme.lower()
    if parsed.fragment or not scheme:
        return False
    if scheme == "https":
        return bool(parsed.hostname)
    if scheme == "http":
        return parsed.hostname in LOOPBACK_HOSTS
    if scheme in BLOCKED_SCHEMES:
        return False
    return PRIVATE_SCHEME.fullmatch(scheme) is not None


def redirect_matches(registered, given):
    """Exact match, except that a loopback redirect may use any port."""
    if given in registered:
        return True
    g = urlparse(given)
    if g.scheme != "http" or g.hostname not in LOOPBACK_HOSTS:
        return False
    for uri in registered:
        r = urlparse(uri)
        if (
            r.scheme == "http"
            and r.hostname == g.hostname
            and r.path == g.path
            and r.query == g.query
        ):
            return True
    return False


class _ClientRedirect(HttpResponseRedirect):
    """
    The redirect back to the client, also for app schemes (claude://,
    cursor://, vscode://).

    Django's HttpResponseRedirect allows only http, https and ftp and raises
    DisallowedRedirect (a bare 400) for anything else, which broke sign-in for
    desktop clients. The URI is safe to follow here: it matched a redirect URI
    the client registered, and registration refuses javascript:, data:, file:
    and the like (valid_redirect_uri).
    """

    def __init__(self, url):
        self.allowed_schemes = ["http", "https", urlparse(url).scheme.lower()]
        super().__init__(url)


def _with_params(uri, params):
    parsed = urlparse(uri)
    query = parse_qsl(parsed.query, keep_blank_values=True)
    query.extend((k, v) for k, v in params.items() if v is not None)
    return urlunparse(parsed._replace(query=urlencode(query)))


def pkce_matches(verifier, challenge):
    if not verifier or not (43 <= len(verifier) <= 128):
        return False
    digest = hashlib.sha256(verifier.encode("ascii", "ignore")).digest()
    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return computed == challenge


def _resource_ok(request, value):
    """RFC 8707: a client may name the resource; it has to be ours."""
    if not value:
        return True
    return value.rstrip("/") in (resource_url(request), issuer(request))


def user_for_access_token(raw):
    """The user an OAuth access token belongs to, or None."""
    if not raw:
        return None
    token = (
        OAuthToken.objects.select_related("user")
        .filter(access_hash=hash_secret(raw))
        .first()
    )
    if token is None or not token.access_valid():
        return None
    now = timezone.now()
    if not token.last_used_at or now - token.last_used_at > timedelta(minutes=5):
        OAuthToken.objects.filter(pk=token.pk).update(last_used_at=now)
    return token.user


def _issue_tokens(client, user, scope, resource):
    access, refresh = new_secret("rsat"), new_secret("rsrt")
    now = timezone.now()
    OAuthToken.objects.create(
        access_hash=hash_secret(access),
        refresh_hash=hash_secret(refresh),
        client=client,
        user=user,
        scope=scope,
        resource=resource,
        access_expires_at=now + ACCESS_TTL,
        refresh_expires_at=now + REFRESH_TTL,
    )
    return _json(
        {
            "access_token": access,
            "token_type": "Bearer",
            "expires_in": int(ACCESS_TTL.total_seconds()),
            "refresh_token": refresh,
            "scope": scope,
        }
    )


# --------------------------------------------------------------------------
# Metadata
# --------------------------------------------------------------------------


@require_http_methods(["GET", "HEAD", "OPTIONS"])
def protected_resource_metadata(request):
    """RFC 9728. Served at the root well-known path and with /mcp appended."""
    if request.method == "OPTIONS":
        return _preflight()
    return _json(
        {
            "resource": resource_url(request),
            "authorization_servers": [issuer(request)],
            "scopes_supported": [SCOPE],
            "bearer_methods_supported": ["header"],
            "resource_name": "ResuStack",
            "resource_documentation": issuer(request) + "/docs/mcp/",
        }
    )


@require_http_methods(["GET", "HEAD", "OPTIONS"])
def authorization_server_metadata(request):
    """RFC 8414."""
    if request.method == "OPTIONS":
        return _preflight()
    base = issuer(request)
    return _json(
        {
            "issuer": base,
            "authorization_endpoint": base + reverse("oauth:authorize"),
            "token_endpoint": base + reverse("oauth:token"),
            "registration_endpoint": base + reverse("oauth:register"),
            "revocation_endpoint": base + reverse("oauth:revoke"),
            "response_types_supported": ["code"],
            "response_modes_supported": ["query"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none"],
            "revocation_endpoint_auth_methods_supported": ["none"],
            "scopes_supported": [SCOPE],
            "service_documentation": base + "/docs/mcp/",
        }
    )


# --------------------------------------------------------------------------
# Dynamic Client Registration
# --------------------------------------------------------------------------


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def register(request):
    if request.method == "OPTIONS":
        return _preflight()
    if over_limit(f"oauth_register_{ip_hash(request)}", REGISTRATIONS_PER_HOUR, 3600):
        return _oauth_error("invalid_request", "Too many registrations; try again later.", 429)
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return _oauth_error("invalid_client_metadata", "Body must be JSON.")
    if not isinstance(data, dict):
        return _oauth_error("invalid_client_metadata", "Body must be a JSON object.")

    uris = data.get("redirect_uris")
    if not isinstance(uris, list) or not uris or len(uris) > 10:
        return _oauth_error("invalid_redirect_uri", "Give 1 to 10 redirect_uris.")
    for uri in uris:
        if not valid_redirect_uri(uri):
            return _oauth_error(
                "invalid_redirect_uri",
                "Redirect URIs must be https, http on localhost, or an app scheme, "
                "without a fragment.",
            )
    grant_types = data.get("grant_types") or ["authorization_code", "refresh_token"]
    if not isinstance(grant_types, list) or "authorization_code" not in grant_types:
        return _oauth_error("invalid_client_metadata", "grant_types must include authorization_code.")

    name = str(data.get("client_name") or "")[:200]
    client_uri = str(data.get("client_uri") or "")
    if client_uri and not client_uri.startswith("https://"):
        client_uri = ""
    client = OAuthClient.objects.create(
        client_id=new_secret("rsc")[:64],
        client_name=name,
        client_uri=client_uri[:500],
        redirect_uris=uris,
    )
    logger.info("OAuth client registered: %s", client.pk)
    return _json(
        {
            "client_id": client.client_id,
            "client_id_issued_at": int(client.created_at.timestamp()),
            "client_name": client.client_name,
            "redirect_uris": client.redirect_uris,
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            # Public client: whatever was asked for, there is no secret.
            "token_endpoint_auth_method": "none",
            "scope": SCOPE,
        },
        status=201,
    )


# --------------------------------------------------------------------------
# Authorization endpoint + consent
# --------------------------------------------------------------------------

AUTH_PARAMS = (
    "response_type",
    "client_id",
    "redirect_uri",
    "state",
    "scope",
    "code_challenge",
    "code_challenge_method",
    "resource",
)


def _error_page(request, message, status=400):
    return render(request, "oauth/error.html", {"message": message}, status=status)


@require_http_methods(["GET", "POST"])
def authorize(request):
    source = request.POST if request.method == "POST" else request.GET
    params = {k: source.get(k, "") for k in AUTH_PARAMS}

    client = OAuthClient.objects.filter(client_id=params["client_id"]).first()
    if client is None:
        return _error_page(
            request,
            "This app is not registered with ResuStack. Remove the connection "
            "in your MCP client and add it again.",
        )
    redirect_uri = params["redirect_uri"]
    if not redirect_uri and len(client.redirect_uris) == 1:
        redirect_uri = client.redirect_uris[0]
    if not redirect_uri or not redirect_matches(client.redirect_uris, redirect_uri):
        return _error_page(request, "The app sent a return address it did not register.")
    params["redirect_uri"] = redirect_uri

    def back(**extra):
        extra.setdefault("state", params["state"] or None)
        extra["iss"] = issuer(request)
        return _ClientRedirect(_with_params(redirect_uri, extra))

    if params["response_type"] != "code":
        return back(error="unsupported_response_type")
    if not params["code_challenge"] or params["code_challenge_method"] != "S256":
        return back(error="invalid_request", error_description="PKCE with S256 is required.")
    if not _resource_ok(request, params["resource"]):
        return back(error="invalid_target", error_description="Unknown resource.")

    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())

    if request.method == "GET":
        return render(
            request,
            "oauth/authorize.html",
            {
                "client": client,
                "params": params,
                "redirect_host": urlparse(redirect_uri).netloc or urlparse(redirect_uri).scheme,
            },
        )

    if request.POST.get("decision") != "allow":
        return back(error="access_denied", error_description="The person declined.")

    code = new_secret("rsac")
    AuthorizationCode.objects.create(
        code_hash=hash_secret(code),
        client=client,
        user=request.user,
        redirect_uri=redirect_uri,
        code_challenge=params["code_challenge"],
        scope=SCOPE,
        resource=params["resource"],
        expires_at=timezone.now() + CODE_TTL,
    )
    return back(code=code)


# --------------------------------------------------------------------------
# Token endpoint
# --------------------------------------------------------------------------


def _token_params(request):
    if request.content_type == "application/json":
        try:
            data = json.loads(request.body.decode("utf-8") or "{}")
            return data if isinstance(data, dict) else {}
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def token(request):
    if request.method == "OPTIONS":
        return _preflight()
    data = _token_params(request)
    grant = data.get("grant_type")
    client = OAuthClient.objects.filter(client_id=data.get("client_id") or "").first()
    if client is None:
        return _oauth_error("invalid_client", "Unknown client_id.", status=401)

    if grant == "authorization_code":
        with transaction.atomic():
            code = (
                AuthorizationCode.objects.select_for_update()
                .select_related("user")
                .filter(code_hash=hash_secret(data.get("code") or ""))
                .first()
            )
            if code is None or code.used or code.is_expired or code.client_id != client.pk:
                return _oauth_error("invalid_grant", "The code is invalid, used or expired.")
            if (data.get("redirect_uri") or "") != code.redirect_uri:
                return _oauth_error("invalid_grant", "redirect_uri does not match.")
            if not pkce_matches(data.get("code_verifier") or "", code.code_challenge):
                return _oauth_error("invalid_grant", "PKCE verification failed.")
            if not _resource_ok(request, data.get("resource")):
                return _oauth_error("invalid_target", "Unknown resource.")
            code.used = True
            code.save(update_fields=["used"])
        if not code.user.is_active:
            return _oauth_error("invalid_grant", "This account is disabled.")
        return _issue_tokens(client, code.user, code.scope, code.resource)

    if grant == "refresh_token":
        with transaction.atomic():
            old = (
                OAuthToken.objects.select_for_update()
                .select_related("user")
                .filter(refresh_hash=hash_secret(data.get("refresh_token") or ""))
                .first()
            )
            if old is None or old.client_id != client.pk:
                return _oauth_error("invalid_grant", "Unknown refresh token.")
            if old.revoked:
                # A rotated-out refresh token came back: someone kept a copy.
                # Cut off every token this client holds for this person.
                OAuthToken.objects.filter(client=client, user=old.user).update(revoked=True)
                logger.warning("Refresh token reuse for client %s; tokens revoked", client.pk)
                return _oauth_error("invalid_grant", "Refresh token already used.")
            if not old.refresh_valid():
                return _oauth_error("invalid_grant", "Refresh token expired.")
            old.revoked = True
            old.save(update_fields=["revoked"])
        if not old.user.is_active:
            return _oauth_error("invalid_grant", "This account is disabled.")
        return _issue_tokens(client, old.user, old.scope, old.resource)

    return _oauth_error("unsupported_grant_type", "Use authorization_code or refresh_token.")


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def revoke(request):
    """RFC 7009. Always 200, whether or not the token existed."""
    if request.method == "OPTIONS":
        return _preflight()
    raw = _token_params(request).get("token") or ""
    hashed = hash_secret(raw)
    OAuthToken.objects.filter(access_hash=hashed).update(revoked=True)
    OAuthToken.objects.filter(refresh_hash=hashed).update(revoked=True)
    return _json({})
