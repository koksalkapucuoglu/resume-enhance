"""
Tests for the tools themselves, called through the endpoint so the path a real
client takes is the path under test.
"""

import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token

from mcp_server import registry, ui_resources
from resume.models import PreviewLink, Resume

CONTENT = {
    "user_info": {"full_name": "Ada Lovelace", "email": "ada@example.com", "skills": ["Python"]},
    "experience": [
        {"title": "Analyst", "company": "Engine Co", "start_date": "2020-01",
         "end_date": None, "current_role": True, "description": ["Wrote the first program"]}
    ],
}


class ToolTestCase(TestCase):
    url_name = "mcp_server:endpoint"

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("owner", password="x")
        self.other = User.objects.create_user("stranger", password="x")
        self.token = Token.objects.create(user=self.user)
        self.url = reverse(self.url_name)
        self.resume = Resume.objects.create(user=self.user, title="Ada Lovelace", content=dict(CONTENT))

    def call(self, name, arguments=None, user_token=None, anonymous=False):
        """Call a tool the way a legacy client would — the shorter envelope."""
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        }
        headers = {} if anonymous else {"Authorization": f"Bearer {user_token or self.token.key}"}
        return self.client.post(
            self.url, data=json.dumps(body), content_type="application/json", headers=headers
        )

    def result(self, name, arguments=None, **kwargs):
        payload = self.call(name, arguments, **kwargs).json()
        self.assertNotIn("error", payload, payload.get("error"))
        return payload["result"]

    def data(self, name, arguments=None, **kwargs):
        result = self.result(name, arguments, **kwargs)
        self.assertFalse(result["isError"], result["content"][0]["text"])
        return result["structuredContent"]

    def rpc(self, method, params=None, anonymous=False):
        headers = {} if anonymous else {"Authorization": f"Bearer {self.token.key}"}
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        return self.client.post(
            self.url, data=json.dumps(body), content_type="application/json", headers=headers
        ).json()


class ReadingTests(ToolTestCase):
    def test_list_shows_only_my_resumes(self):
        Resume.objects.create(user=self.other, title="Not mine", content={})
        data = self.data("list_resumes")
        self.assertEqual([r["id"] for r in data["resumes"]], [self.resume.pk])

    def test_get_returns_the_content(self):
        data = self.data("get_resume", {"resume_id": self.resume.pk})
        self.assertEqual(data["content"]["user_info"]["full_name"], "Ada Lovelace")

    def test_another_accounts_resume_is_not_found(self):
        foreign = Resume.objects.create(user=self.other, title="X", content={})
        result = self.result("get_resume", {"resume_id": foreign.pk})
        self.assertTrue(result["isError"])


class WritingTests(ToolTestCase):
    def test_create_normalises_and_saves(self):
        data = self.data("create_resume", {"title": "New", "content": CONTENT, "language": "tr"})
        created = Resume.objects.get(pk=data["id"])
        self.assertEqual(created.language, "tr")
        self.assertEqual(created.user, self.user)
        self.assertIn("/resume/", data["web_url"])

    def test_create_refuses_an_unknown_template(self):
        result = self.result("create_resume", {"title": "N", "content": CONTENT, "template": "nope"})
        self.assertTrue(result["isError"])

    def test_update_replaces_content(self):
        self.data("update_resume", {"resume_id": self.resume.pk, "content": {"user_info": {"full_name": "Ada"}}})
        self.resume.refresh_from_db()
        self.assertEqual(self.resume.content["experience"], [])

    def test_rename_alone_keeps_the_content(self):
        self.data("update_resume", {"resume_id": self.resume.pk, "title": "Backend 2027"})
        self.resume.refresh_from_db()
        self.assertEqual(self.resume.title, "Backend 2027")
        self.assertEqual(self.resume.content["experience"][0]["company"], "Engine Co")

    def test_update_with_nothing_is_an_error(self):
        self.assertTrue(self.result("update_resume", {"resume_id": self.resume.pk})["isError"])

    def test_delete_removes_the_resume_and_its_links(self):
        PreviewLink.objects.create(
            token_hash="x", kind="share", user=self.user, resume=self.resume,
            expires_at=self.resume.updated_at.replace(year=2100),
        )
        data = self.data("delete_resume", {"resume_id": self.resume.pk})
        self.assertTrue(data["deleted"])
        self.assertFalse(Resume.objects.filter(pk=self.resume.pk).exists())
        self.assertFalse(PreviewLink.objects.exists())

    def test_delete_cannot_reach_another_account(self):
        foreign = Resume.objects.create(user=self.other, title="X", content={})
        self.assertTrue(self.result("delete_resume", {"resume_id": foreign.pk})["isError"])
        self.assertTrue(Resume.objects.filter(pk=foreign.pk).exists())

    def test_set_template(self):
        self.data("set_template", {"resume_id": self.resume.pk, "template": "ivy-serif"})
        self.resume.refresh_from_db()
        self.assertEqual(self.resume.template_selector, "ivy-serif")


class LinkTests(ToolTestCase):
    def test_preview_of_a_saved_resume_is_a_public_snapshot(self):
        data = self.data("preview_resume", {"resume_id": self.resume.pk})
        link = PreviewLink.objects.get()
        self.assertEqual(link.kind, PreviewLink.KIND_PREVIEW)
        self.assertEqual(link.resume, self.resume)
        self.assertIn("/p/", data["preview_url"])
        self.client.logout()
        page = self.client.get(data["preview_url"])
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page["X-Robots-Tag"], "noindex, nofollow")

    def test_share_lasts_the_hours_asked_and_can_be_revoked(self):
        data = self.data("share_resume", {"resume_id": self.resume.pk, "hours": 72})
        link = PreviewLink.objects.get()
        hours = (link.expires_at - link.created_at).total_seconds() / 3600
        self.assertAlmostEqual(hours, 72, delta=0.1)
        self.assertEqual(self.data("unshare_resume", {"resume_id": self.resume.pk})["revoked"], 1)
        self.assertEqual(self.client.get(data["preview_url"]).status_code, 404)

    def test_share_is_capped_at_a_week(self):
        self.data("share_resume", {"resume_id": self.resume.pk, "hours": 10_000})
        link = PreviewLink.objects.get()
        self.assertLessEqual((link.expires_at - link.created_at).days, 7)

    def test_only_a_hash_of_the_token_is_stored(self):
        data = self.data("preview_resume", {"resume_id": self.resume.pk})
        token = data["preview_url"].rstrip("/").split("/")[-1]
        self.assertFalse(PreviewLink.objects.filter(token_hash=token).exists())

    @patch("resume.services.pdf_service.ResumePdfService.generate_resume_pdf", return_value=b"%PDF-1.4")
    def test_render_pdf_link_downloads_once(self, _render):
        url = self.data("render_pdf", {"resume_id": self.resume.pk})["download_url"]
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(url).status_code, 410)


class PublicEndpointTests(ToolTestCase):
    url_name = "mcp_public"

    def test_lists_only_public_tools(self):
        names = [t["name"] for t in self.rpc("tools/list", anonymous=True)["result"]["tools"]]
        self.assertEqual(names, ["list_templates", "preview_resume"])

    def test_account_tools_are_not_reachable(self):
        payload = self.call("list_resumes", anonymous=True).json()
        self.assertIn("error", payload)

    def test_anonymous_preview_stores_a_snapshot_only(self):
        data = self.data("preview_resume", {"content": CONTENT, "template": "ivy-serif"}, anonymous=True)
        link = PreviewLink.objects.get()
        self.assertEqual(link.kind, PreviewLink.KIND_ANONYMOUS)
        self.assertIsNone(link.user)
        self.assertTrue(link.ip_hash)
        self.assertEqual(Resume.objects.count(), 1)  # only the one from setUp
        self.assertEqual(self.client.get(data["preview_url"]).status_code, 200)

    def test_anonymous_preview_may_switch_designs_in_the_browser(self):
        data = self.data("preview_resume", {"content": CONTENT}, anonymous=True)
        page = self.client.get(data["preview_url"] + "?template=ivy-serif").content.decode()
        self.assertIn("?template=ivy-serif", page)

    def test_a_saved_resume_needs_an_account(self):
        result = self.result("preview_resume", {"resume_id": self.resume.pk}, anonymous=True)
        self.assertTrue(result["isError"])
        self.assertIn("account", result["content"][0]["text"])

    def test_oversized_content_is_refused(self):
        big = {"user_info": {"full_name": "x"}, "experience": [
            {"title": "t", "description": ["y" * 1000] * 120}
        ]}
        self.assertTrue(self.result("preview_resume", {"content": big}, anonymous=True)["isError"])

    def test_previews_are_rate_limited_per_address(self):
        with patch("resume.services.preview_links.ANONYMOUS_PER_IP_PER_HOUR", 2):
            for _ in range(2):
                self.data("preview_resume", {"content": CONTENT}, anonymous=True)
            self.assertTrue(self.result("preview_resume", {"content": CONTENT}, anonymous=True)["isError"])

    def test_an_expired_link_is_gone(self):
        data = self.data("preview_resume", {"content": CONTENT}, anonymous=True)
        PreviewLink.objects.update(expires_at=self.resume.updated_at.replace(year=2000))
        self.assertEqual(self.client.get(data["preview_url"]).status_code, 404)
        self.assertFalse(PreviewLink.objects.exists())


class AppsViewTests(ToolTestCase):
    def test_preview_tools_point_at_the_ui_resource(self):
        tools = {t["name"]: t for t in registry.descriptors()}
        for name in ("preview_resume", "share_resume"):
            self.assertEqual(tools[name]["_meta"]["ui"]["resourceUri"], ui_resources.URI)

    def test_the_resource_is_listed_and_readable(self):
        listed = self.rpc("resources/list")["result"]["resources"]
        self.assertEqual(listed[0]["uri"], ui_resources.URI)
        content = self.rpc("resources/read", {"uri": ui_resources.URI})["result"]["contents"][0]
        self.assertEqual(content["mimeType"], "text/html;profile=mcp-app")
        self.assertIn("ui/initialize", content["text"])
        self.assertEqual(content["_meta"]["ui"]["csp"]["connectDomains"], ["http://testserver"])

    def test_the_embed_view_can_be_fetched_cross_origin(self):
        data = self.data("preview_resume", {"resume_id": self.resume.pk})
        response = self.client.get(data["embed_url"])
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")
