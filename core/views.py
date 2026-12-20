"""
Authentication views for user signup and profile.
"""

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm, PasswordChangeForm
from django.contrib.auth.models import User
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.http import require_http_methods

from core.analytics import track
from core.consent import CONSENT_ERROR, record_privacy_consent


def _ui(user):
    """Interface strings in the user's chosen language."""
    from resume.i18n import TRANSLATIONS

    return TRANSLATIONS.get(user.profile.ui_language, TRANSLATIONS["en"])


class SignupForm(UserCreationForm):
    """Custom signup form with email field."""

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(
            attrs={"class": "form-input", "placeholder": "you@example.com"}
        ),
    )

    # Explicit consent to the transfers abroad the service depends on (Hetzner,
    # Cloudflare, Sentry, PostHog, Google). Separate from being told about the policy:
    # KVKK treats information and consent as two different things.
    privacy_consent = forms.BooleanField(
        required=True, error_messages={"required": CONSENT_ERROR}
    )

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
            record_privacy_consent(user)
        return user


def _safe_next(request):
    """A same-site path to return to after signing up (e.g. the pricing page)."""
    from django.utils.http import url_has_allowed_host_and_scheme

    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return ""


class SignupView(View):
    """User registration view."""

    def get(self, request):
        """Display signup form."""
        if request.user.is_authenticated:
            return redirect("resume:index")

        form = SignupForm()
        return render(
            request, "registration/signup.html", {"form": form, "next": _safe_next(request)}
        )

    def post(self, request):
        """Process signup form."""
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Two authentication backends are configured (allauth for Google),
            # so Django needs to be told which one vouched for this user.
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            track(user, "signed_up", method="email")
            return redirect(_safe_next(request) or "resume:index")

        return render(
            request, "registration/signup.html", {"form": form, "next": _safe_next(request)}
        )


@login_required
@require_http_methods(["POST"])
def issue_api_token(request):
    """
    Create or replace the caller's API token.

    Shown once and then only as a prefix: the stored value is the credential
    itself, so re-displaying it would keep a bearer secret on screen long after
    the moment it was needed. Replacing revokes the old one, which is how a
    leaked token is dealt with.
    """
    from rest_framework.authtoken.models import Token

    Token.objects.filter(user=request.user).delete()
    token = Token.objects.create(user=request.user)
    messages.success(request, "New token created. Copy it now — it is shown once.")
    request.session["fresh_api_token"] = token.key
    return redirect("profile")


@login_required
@require_http_methods(["POST"])
def revoke_api_token(request):
    """Revoke the token without issuing another."""
    from rest_framework.authtoken.models import Token

    deleted, _ = Token.objects.filter(user=request.user).delete()
    if deleted:
        messages.success(request, "Token revoked. Any client using it is now cut off.")
    request.session.pop("fresh_api_token", None)
    return redirect("profile")


@login_required
@require_http_methods(["POST"])
def disconnect_oauth_client(request, client_pk):
    """Revoke every token one MCP client holds for this account."""
    from oauth.models import OAuthToken

    count = OAuthToken.objects.filter(
        user=request.user, client_id=client_pk, revoked=False
    ).update(revoked=True)
    if count:
        messages.success(request, "Disconnected. That app can no longer reach your resumes.")
    return redirect(f"{reverse('profile')}#connected-apps")


def _ui_for(request):
    """Interface strings for a request that may not be signed in."""
    from resume.i18n import TRANSLATIONS

    if request.user.is_authenticated:
        return _ui(request.user)
    return TRANSLATIONS["en"]


@login_required
@require_http_methods(["POST"])
def delete_account(request):
    """
    Delete the signed-in user's account and everything that belongs to it.

    The password is asked for again because this is irreversible and a stolen
    session should not be enough. What disappears follows from the models'
    on_delete rules — resumes, their temporary links, OAuth tokens, profile and
    API tokens cascade; feedback is kept with the user cleared —
    and the privacy policy promises exactly that list.
    """
    user = request.user
    ui = _ui(user)

    if user.has_usable_password():
        confirmed = user.check_password(request.POST.get("password", ""))
        failure = ui["delete_account_wrong_password"]
    else:
        # Accounts created with Google have no password to ask for; typing the
        # username is the deliberate step instead.
        confirmed = request.POST.get("confirm_username", "").strip() == user.username
        failure = ui["delete_account_wrong_username"]

    if not confirmed:
        messages.error(request, failure)
        return redirect(f"{reverse('profile')}#delete-account")

    # End the session first, then delete: the message is added after the
    # session is flushed so it survives into the next page.
    logout(request)
    user.delete()
    messages.success(request, ui["delete_account_done"])
    return redirect("resume:index")


@method_decorator(login_required, name="dispatch")
class ProfileView(View):
    """User profile view with password change."""

    def _ui(self, request):
        from resume.i18n import TRANSLATIONS

        return TRANSLATIONS.get(request.user.profile.ui_language or "en", TRANSLATIONS["en"])

    def _connected_apps(self, request):
        """MCP clients signed in with OAuth, one row per app."""
        from django.db.models import Max
        from django.utils import timezone

        from oauth.models import OAuthToken

        rows = (
            OAuthToken.objects.filter(
                user=request.user, revoked=False, refresh_expires_at__gt=timezone.now()
            )
            .values("client_id", "client__client_name")
            .annotate(last_used=Max("last_used_at"), connected=Max("created_at"))
            .order_by("-connected")
        )
        return [
            {
                "pk": r["client_id"],
                "name": r["client__client_name"] or "MCP client",
                "last_used": r["last_used"],
                "connected": r["connected"],
            }
            for r in rows
        ]

    def _token_context(self, request):
        """
        The token, once.

        A freshly issued key is handed over through the session and removed on
        read, so a refresh does not put it back on screen.
        """
        from rest_framework.authtoken.models import Token

        token = Token.objects.filter(user=request.user).first()
        return {
            "api_token": token,
            "fresh_api_token": request.session.pop("fresh_api_token", None),
            # The address to paste into the client. Built from this request so
            # it is right in development and behind the proxy alike.
            "mcp_endpoint": request.build_absolute_uri(reverse("mcp_server:endpoint")),
        }

    def get(self, request):
        """Display profile page."""
        password_form = PasswordChangeForm(request.user)
        return render(
            request,
            "registration/profile.html",
            {
                "password_form": password_form,
                "settings": settings,
                "connected_apps": self._connected_apps(request),
                **self._token_context(request),
            },
        )

    def post(self, request):
        """Handle password change."""
        password_form = PasswordChangeForm(request.user, request.POST)

        if password_form.is_valid():
            user = password_form.save()
            # Keep user logged in after password change
            update_session_auth_hash(request, user)
            messages.success(request, "Your password has been changed successfully!")
            return redirect("profile")

        return render(
            request,
            "registration/profile.html",
            {
                "password_form": password_form,
                "settings": settings,
                "connected_apps": self._connected_apps(request),
                **self._token_context(request),
            },
        )


# ---------------------------------------------------------------------------
# Error pages
#
# Every error a person can meet gets a page that says what happened and what
# to do next; requests made by our own scripts get JSON they can show.
# ---------------------------------------------------------------------------

_ERRORS = {
    400: ("This request did not make sense to us", "Go back and try again. If it keeps happening, tell us what you were doing."),
    403: ("You don't have access to this", "You may be signed in to another account, or the page has expired. Reload and try again."),
    404: ("We couldn't find that page", "The link may be old, or the resume may have been deleted."),
    500: ("Something broke on our side", "It has been reported. Your saved work is safe — please try again in a minute."),
}


def _wants_json(request):
    return (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in request.headers.get("Accept", "")
        or request.content_type == "application/json"
        or request.path.startswith(("/agent/", "/mcp", "/webhooks/"))
    )


def _error_response(request, status):
    title, hint = _ERRORS[status]
    if _wants_json(request):
        return JsonResponse({"error": f"{title}. {hint}", "status": status}, status=status)
    try:
        return render(request, "error.html", {"status": status, "title": title, "hint": hint}, status=status)
    except Exception:  # noqa: BLE001 — the error page itself must not fail
        return HttpResponse(f"{title}. {hint}", status=status, content_type="text/plain")


def bad_request(request, exception=None):
    return _error_response(request, 400)


def permission_denied(request, exception=None):
    return _error_response(request, 403)


def page_not_found(request, exception=None):
    return _error_response(request, 404)


def server_error(request):
    return _error_response(request, 500)
