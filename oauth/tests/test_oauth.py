"""
The OAuth 2.1 flow an MCP client follows, end to end, plus the refusals that
keep it safe: no open redirect, PKCE required, codes and refresh tokens
single-use, tokens revocable.
"""

import base64
import hashlib
import json
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from oauth.models import AuthorizationCode, OAuthClient, OAuthToken

VERIFIER = "v" * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
REDIRECT = "http://localhost:33418/callback"


class OAuthTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("ada", password="pw-123-long")

    def register(self, redirect_uris=None, name="Claude Code"):
        return self.client.post(
            reverse("oauth:register"),
            data=json.dumps({"client_name": name, "redirect_uris": redirect_uris or [REDIRECT]}),
            content_type="application/json",
        )

    def client_id(self):
        return self.register().json()["client_id"]

    def authorize_params(self, client_id, **extra):
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": REDIRECT,
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
            "state": "xyz",
            "resource": "http://testserver/mcp",
        }
        params.update(extra)
        return params

    def get_code(self, client_id):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("oauth:authorize"), {**self.authorize_params(client_id), "decision": "allow"}
        )
        self.assertEqual(response.status_code, 302)
        query = parse_qs(urlparse(response["Location"]).query)
        self.assertEqual(query["state"], ["xyz"])
        self.assertEqual(query["iss"], ["http://testserver"])
        return query["code"][0]

    def exchange(self, client_id, code, verifier=VERIFIER, redirect_uri=REDIRECT):
        return self.client.post(
            reverse("oauth:token"),
            {
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
                "resource": "http://testserver/mcp",
            },
        )

    def mcp(self, token):
        return self.client.post(
            reverse("mcp_server:endpoint"),
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
            content_type="application/json",
            headers={"Authorization": f"Bearer {token}"},
        )


class DiscoveryTests(OAuthTestCase):
    def test_mcp_without_a_token_points_at_the_resource_metadata(self):
        response = self.client.post(
            reverse("mcp_server:endpoint"),
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertIn(
            'resource_metadata="http://testserver/.well-known/oauth-protected-resource/mcp"',
            response["WWW-Authenticate"],
        )

    def test_resource_metadata_names_this_site(self):
        for path in ("/.well-known/oauth-protected-resource/mcp", "/.well-known/oauth-protected-resource"):
            data = self.client.get(path).json()
            self.assertEqual(data["resource"], "http://testserver/mcp")
            self.assertEqual(data["authorization_servers"], ["http://testserver"])

    def test_server_metadata_requires_pkce_and_public_clients(self):
        data = self.client.get("/.well-known/oauth-authorization-server").json()
        self.assertEqual(data["issuer"], "http://testserver")
        self.assertEqual(data["code_challenge_methods_supported"], ["S256"])
        self.assertEqual(data["token_endpoint_auth_methods_supported"], ["none"])
        self.assertTrue(data["registration_endpoint"].endswith("/oauth/register"))

    def test_metadata_answers_browser_preflight(self):
        response = self.client.options("/.well-known/oauth-authorization-server")
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")


class RegistrationTests(OAuthTestCase):
    def test_a_public_client_is_registered(self):
        response = self.register(["https://claude.ai/api/mcp/auth_callback"], name="Claude")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["token_endpoint_auth_method"], "none")
        self.assertTrue(OAuthClient.objects.filter(client_id=data["client_id"]).exists())

    def test_dangerous_redirect_uris_are_refused(self):
        for uri in (
            "javascript:alert(1)",
            "http://evil.example/cb",  # plain http off loopback
            "https://ok.example/cb#frag",
            "data:text/html,x",
        ):
            self.assertEqual(self.register([uri]).status_code, 400, uri)

    def test_app_schemes_are_allowed(self):
        self.assertEqual(self.register(["cursor://anysphere.cursor-mcp/oauth/callback"]).status_code, 201)


class AppSchemeRedirectTests(OAuthTestCase):
    """Desktop clients return to claude:// or cursor://; Django refuses those by default."""

    URI = "claude://claude.ai/mcp/oauth/callback"

    def setUp(self):
        super().setUp()
        self.cid = self.register([self.URI]).json()["client_id"]
        self.client.force_login(self.user)

    def test_approval_redirects_to_the_app_scheme(self):
        response = self.client.post(
            reverse("oauth:authorize"),
            {**self.authorize_params(self.cid, redirect_uri=self.URI), "decision": "allow"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(self.URI + "?code="))

    def test_errors_redirect_to_the_app_scheme_too(self):
        response = self.client.get(
            reverse("oauth:authorize"),
            self.authorize_params(self.cid, redirect_uri=self.URI, code_challenge=""),
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("error=invalid_request", response["Location"])


class AuthorizeTests(OAuthTestCase):
    def test_signed_out_people_are_sent_to_sign_in_and_back(self):
        response = self.client.get(reverse("oauth:authorize"), self.authorize_params(self.client_id()))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertIn("next=", response["Location"])

    def test_the_consent_page_names_the_app_and_where_it_returns(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("oauth:authorize"), self.authorize_params(self.client_id()))
        body = page.content.decode()
        self.assertIn("Claude Code", body)
        self.assertIn("localhost:33418", body)
        self.assertIn("delete", body)

    def test_an_unregistered_redirect_is_shown_not_followed(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("oauth:authorize"),
            self.authorize_params(self.client_id(), redirect_uri="https://evil.example/cb"),
        )
        self.assertEqual(response.status_code, 400)

    def test_loopback_may_use_another_port(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("oauth:authorize"),
            self.authorize_params(self.client_id(), redirect_uri="http://localhost:50111/callback"),
        )
        self.assertEqual(response.status_code, 200)

    def test_pkce_is_required(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("oauth:authorize"),
            self.authorize_params(self.client_id(), code_challenge=""),
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("error=invalid_request", response["Location"])

    def test_declining_returns_access_denied(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("oauth:authorize"), {**self.authorize_params(self.client_id()), "decision": "deny"}
        )
        self.assertIn("error=access_denied", response["Location"])
        self.assertFalse(AuthorizationCode.objects.exists())

    def test_codes_are_stored_hashed(self):
        code = self.get_code(self.client_id())
        self.assertFalse(AuthorizationCode.objects.filter(code_hash=code).exists())


class TokenTests(OAuthTestCase):
    def test_the_whole_flow_reaches_mcp(self):
        client_id = self.client_id()
        tokens = self.exchange(client_id, self.get_code(client_id)).json()
        self.assertEqual(tokens["token_type"], "Bearer")
        self.client.logout()
        self.assertEqual(self.mcp(tokens["access_token"]).status_code, 200)

    def test_a_wrong_verifier_is_refused(self):
        client_id = self.client_id()
        response = self.exchange(client_id, self.get_code(client_id), verifier="w" * 64)
        self.assertEqual(response.json()["error"], "invalid_grant")

    def test_a_code_works_once(self):
        client_id = self.client_id()
        code = self.get_code(client_id)
        self.assertEqual(self.exchange(client_id, code).status_code, 200)
        self.assertEqual(self.exchange(client_id, code).json()["error"], "invalid_grant")

    def test_another_client_cannot_use_the_code(self):
        client_id = self.client_id()
        code = self.get_code(client_id)
        other = self.client_id()
        self.assertEqual(self.exchange(other, code).json()["error"], "invalid_grant")

    def test_refresh_rotates_and_reuse_revokes_everything(self):
        client_id = self.client_id()
        first = self.exchange(client_id, self.get_code(client_id)).json()
        refresh = lambda token: self.client.post(  # noqa: E731
            reverse("oauth:token"),
            {"grant_type": "refresh_token", "client_id": client_id, "refresh_token": token},
        )
        second = refresh(first["refresh_token"]).json()
        self.assertIn("access_token", second)
        self.assertEqual(self.mcp(first["access_token"]).status_code, 401)
        self.assertEqual(self.mcp(second["access_token"]).status_code, 200)
        # The old refresh token comes back: someone kept a copy.
        self.assertEqual(refresh(first["refresh_token"]).json()["error"], "invalid_grant")
        self.assertEqual(self.mcp(second["access_token"]).status_code, 401)

    def test_revocation_cuts_the_client_off(self):
        client_id = self.client_id()
        tokens = self.exchange(client_id, self.get_code(client_id)).json()
        self.client.post(reverse("oauth:revoke"), {"token": tokens["access_token"]})
        self.assertEqual(self.mcp(tokens["access_token"]).status_code, 401)

    def test_tokens_are_stored_hashed(self):
        client_id = self.client_id()
        tokens = self.exchange(client_id, self.get_code(client_id)).json()
        self.assertFalse(OAuthToken.objects.filter(access_hash=tokens["access_token"]).exists())


class ConnectedAppsTests(OAuthTestCase):
    def test_the_profile_lists_and_disconnects_apps(self):
        client_id = self.client_id()
        tokens = self.exchange(client_id, self.get_code(client_id)).json()
        page = self.client.get(reverse("profile")).content.decode()
        self.assertIn("Claude Code", page)
        client = OAuthClient.objects.get(client_id=client_id)
        self.client.post(reverse("disconnect_oauth_client", args=[client.pk]))
        self.assertEqual(self.mcp(tokens["access_token"]).status_code, 401)
