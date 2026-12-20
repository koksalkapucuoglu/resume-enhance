"""
Sign in with Google.

The tests that matter most here are the negative ones: nobody reaches an
existing account by matching an email, and nobody skips the consent step.
"""

import json
from urllib.parse import urlparse
from unittest.mock import patch

from allauth.account.models import EmailAddress
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.conf import settings
from django.contrib.auth.models import AnonymousUser, User
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.core import mail
from django.test import RequestFactory, TestCase, override_settings
from django.urls import resolve, reverse

from core.adapters import SocialAccountAdapter
from core.forms import GoogleSignupForm
from resume.models import Resume

PASSWORD = "a-long-unusual-passphrase-42"
GOOGLE_APP = {
    "google": {
        **settings.SOCIALACCOUNT_PROVIDERS["google"],
        "APP": {"client_id": "test-client", "secret": "test-secret", "key": ""},
    }
}


def request_with_session(method="get"):
    request = getattr(RequestFactory(), method)("/")
    SessionMiddleware(lambda r: None).process_request(request)
    request.session.save()
    request._messages = FallbackStorage(request)
    return request


class SafetySettingsTests(TestCase):
    def test_no_account_is_reached_by_matching_an_email(self):
        self.assertFalse(settings.SOCIALACCOUNT_EMAIL_AUTHENTICATION)
        self.assertFalse(settings.SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT)

    def test_google_sign_ups_always_stop_at_the_consent_step(self):
        self.assertFalse(settings.SOCIALACCOUNT_AUTO_SIGNUP)

    def test_a_link_cannot_start_a_sign_in(self):
        self.assertFalse(settings.SOCIALACCOUNT_LOGIN_ON_GET)

    def test_google_tokens_are_not_stored(self):
        self.assertFalse(settings.SOCIALACCOUNT_STORE_TOKENS)

    def test_our_own_sign_in_and_sign_up_answer_first(self):
        self.assertEqual(resolve("/accounts/login/").func.view_class.__name__, "LoginView")
        self.assertEqual(resolve("/accounts/signup/").func.view_class.__name__, "SignupView")

    def test_the_callback_path_is_the_one_documented(self):
        self.assertEqual(reverse("google_callback"), "/accounts/google/login/callback/")


@override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE_APP)
class GoogleSignupTests(TestCase):
    def sociallogin(self, verified=True, email="ada@gmail.com"):
        # A real Google login carries its provider; allauth uses it, for one,
        # to name the provider in the "email already registered" error.
        from allauth.socialaccount.adapter import get_adapter

        provider = get_adapter().get_provider(request_with_session(), "google")
        return SocialLogin(
            user=User(email=email),
            account=SocialAccount(provider="google", uid="10769150350006150715113082367",
                                  extra_data={"email": email, "email_verified": verified}),
            email_addresses=[EmailAddress(email=email, verified=verified, primary=True)],
            provider=provider,
        )

    def test_an_unverified_google_email_is_refused(self):
        with self.assertRaises(ImmediateHttpResponse):
            SocialAccountAdapter().pre_social_login(request_with_session(), self.sociallogin(verified=False))

    def test_a_verified_google_email_is_let_through(self):
        SocialAccountAdapter().pre_social_login(request_with_session(), self.sociallogin(verified=True))

    def test_the_sign_up_step_requires_consent(self):
        form = GoogleSignupForm(data={"username": "ada"}, sociallogin=self.sociallogin())
        self.assertFalse(form.is_valid())
        self.assertIn("privacy_consent", form.errors)

    def test_the_email_cannot_be_swapped_for_one_google_did_not_verify(self):
        form = GoogleSignupForm(
            data={"username": "ada", "email": "someone-else@example.com", "privacy_consent": "on"},
            sociallogin=self.sociallogin(),
        )
        self.assertTrue(form.fields["email"].disabled)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["email"], "ada@gmail.com")

    def test_an_existing_accounts_email_cannot_be_used_to_reach_it(self):
        """The takeover this setup exists to prevent."""
        User.objects.create_user("owner", email="ada@gmail.com", password=PASSWORD)
        form = GoogleSignupForm(
            data={"username": "intruder", "privacy_consent": "on"},
            sociallogin=self.sociallogin(),
        )
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)
        self.assertFalse(User.objects.filter(username="intruder").exists())

    def test_completing_the_step_records_consent(self):
        form = GoogleSignupForm(
            data={"username": "ada", "privacy_consent": "on"}, sociallogin=self.sociallogin()
        )
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save(request_with_session("post"))
        profile = User.objects.get(pk=user.pk).profile
        self.assertIsNotNone(profile.privacy_consent_at)
        self.assertFalse(user.has_usable_password())


class GoogleButtonTests(TestCase):
    @override_settings(GOOGLE_LOGIN_ENABLED=False)
    def test_hidden_until_credentials_are_configured(self):
        self.assertNotIn("google-login-form", self.client.get(reverse("login")).content.decode())
        self.assertNotIn("google-signup-form", self.client.get(reverse("signup")).content.decode())

    @override_settings(GOOGLE_LOGIN_ENABLED=True, SOCIALACCOUNT_PROVIDERS=GOOGLE_APP)
    def test_sign_in_and_sign_up_offer_it_as_a_post_form(self):
        for name, form_id in (("login", "google-login-form"), ("signup", "google-signup-form")):
            body = self.client.get(reverse(name)).content.decode()
            start = body.index(f'id="{form_id}"')
            tag = body[body.rindex("<form", 0, start):start]
            self.assertIn('method="post"', tag)
            self.assertIn(reverse("google_login"), tag)

    @override_settings(GOOGLE_LOGIN_ENABLED=True, SOCIALACCOUNT_PROVIDERS=GOOGLE_APP)
    def test_the_profile_offers_to_connect_google(self):
        user = User.objects.create_user("linker", email="l@example.com", password=PASSWORD)
        self.client.force_login(user)
        body = self.client.get(reverse("profile")).content.decode()
        self.assertIn('id="google-account"', body)
        self.assertIn("process=connect", body)


class PasswordlessAccountDeletionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("googler", email="g@example.com")
        self.user.set_unusable_password()
        self.user.save()
        self.client.force_login(self.user)

    def test_the_wrong_username_deletes_nothing(self):
        self.client.post(reverse("delete_account"), {"confirm_username": "someone"})
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_the_username_confirms_deletion(self):
        self.client.post(reverse("delete_account"), {"confirm_username": "googler"})
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())

    def test_the_profile_asks_for_the_username_not_a_password(self):
        body = self.client.get(reverse("profile")).content.decode()
        self.assertIn('name="confirm_username"', body)
        self.assertNotIn('id="delete-account-password"', body)


class GoogleInPrivacyPolicyTests(TestCase):
    def test_both_versions_say_what_google_sign_in_shares(self):
        en = self.client.get(reverse("resume:privacy")).content.decode()
        tr = self.client.get(reverse("resume:privacy_tr")).content.decode()
        self.assertIn("If you sign in with Google", en)
        self.assertIn("Google ile giriş yaparsanız", tr)


class EmailSettingsTests(TestCase):
    """Account email has to work: verification locks AI until a link arrives."""

    def test_tls_and_ssl_are_never_both_on(self):
        self.assertFalse(settings.EMAIL_USE_TLS and settings.EMAIL_USE_SSL)

    def test_the_defaults_are_the_gmail_setup_production_uses(self):
        # Only meaningful when the environment does not override them.
        import os

        if not any(os.environ.get(k) for k in ("EMAIL_HOST", "EMAIL_PORT", "EMAIL_USE_TLS", "EMAIL_USE_SSL")):
            self.assertEqual(settings.EMAIL_HOST, "smtp.gmail.com")
            self.assertEqual(settings.EMAIL_PORT, 587)
            self.assertTrue(settings.EMAIL_USE_TLS)


class GoogleUrlsWithoutCredentialsTests(TestCase):
    """Production ran for a while without credentials; the URLs must not 500."""

    @override_settings(GOOGLE_LOGIN_ENABLED=False)
    def test_google_urls_are_not_found_until_configured(self):
        for name in ("google_login", "google_callback"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 404, name)

    @override_settings(GOOGLE_LOGIN_ENABLED=False)
    def test_the_rest_of_the_site_is_untouched(self):
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)

    @override_settings(GOOGLE_LOGIN_ENABLED=True, SOCIALACCOUNT_PROVIDERS=GOOGLE_APP)
    def test_once_configured_sign_in_goes_to_google(self):
        response = self.client.post(reverse("google_login"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("https://accounts.google.com/"))


@override_settings(GOOGLE_LOGIN_ENABLED=True, SOCIALACCOUNT_PROVIDERS=GOOGLE_APP)
class GoogleFailurePathTests(TestCase):
    """What people see when Google sign-in does not complete."""

    def test_opening_the_callback_directly_returns_to_sign_in(self):
        response = self.client.get(reverse("google_callback"))
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)

    def test_the_sign_in_page_says_what_happened(self):
        response = self.client.get(reverse("google_callback"), follow=True)
        body = response.content.decode()
        self.assertIn("data-message", body)
        self.assertIn("could not be completed", body)

    def test_a_failure_while_signed_in_returns_to_the_profile(self):
        user = User.objects.create_user("connector", email="c@example.com", password=PASSWORD)
        self.client.force_login(user)
        response = self.client.get(reverse("google_callback"))
        self.assertRedirects(response, reverse("profile"), fetch_redirect_response=False)

    def test_cancelling_on_google_says_so(self):
        request = request_with_session()
        request.user = AnonymousUser()
        with self.assertRaises(ImmediateHttpResponse):
            SocialAccountAdapter().on_authentication_error(request, provider=None, error="cancelled")
        self.assertIn("cancelled", " ".join(str(m) for m in request._messages))

    def test_the_continue_page_is_resustack_branded(self):
        body = self.client.get(reverse("google_login")).content.decode()
        self.assertIn("data-resustack-frame", body)
        self.assertIn('id="google-continue-form"', body)

    def test_the_connections_page_is_resustack_branded(self):
        user = User.objects.create_user("manager", email="m@example.com", password=PASSWORD)
        SocialAccount.objects.create(user=user, provider="google", uid="42", extra_data={"email": "m@gmail.com"})
        self.client.force_login(user)
        body = self.client.get(reverse("socialaccount_connections")).content.decode()
        self.assertIn("data-resustack-frame", body)
        self.assertIn("m@gmail.com", body)
