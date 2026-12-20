"""The website that is left: list, detail with preview and design picker, delete."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from resume import resume_templates
from resume.models import Resume


class WebTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ada", password="x")
        self.other = User.objects.create_user("bob", password="x")
        self.resume = Resume.objects.create(
            user=self.user, title="Backend", content={"user_info": {"full_name": "Ada"}}
        )
        self.client.force_login(self.user)

    def test_dashboard_lists_my_resumes_only(self):
        Resume.objects.create(user=self.other, title="Bob's", content={})
        body = self.client.get(reverse("resume:dashboard")).content.decode()
        self.assertIn("Backend", body)
        self.assertNotIn("Bob's", body)

    def test_empty_dashboard_explains_how_to_connect(self):
        self.resume.delete()
        body = self.client.get(reverse("resume:dashboard")).content.decode()
        self.assertIn("/plugin marketplace add", body)

    def test_detail_offers_every_design_with_the_saved_one_selected(self):
        self.resume.template_selector = "ivy-serif"
        self.resume.save()
        body = self.client.get(reverse("resume:resume_detail", args=[self.resume.pk])).content.decode()
        for design in resume_templates.catalog():
            self.assertIn(f'value="{design.key}"', body)
        self.assertIn('value="ivy-serif"\n                   data-template="ivy-serif"\n                   checked', body)

    def test_someone_elses_resume_is_404(self):
        foreign = Resume.objects.create(user=self.other, title="X", content={})
        for name in ("resume:resume_detail", "resume:preview_saved_resume"):
            self.assertEqual(self.client.get(reverse(name, args=[foreign.pk])).status_code, 404)
        self.client.post(reverse("resume:delete_resume", args=[foreign.pk]))
        self.assertTrue(Resume.objects.filter(pk=foreign.pk).exists())

    def test_delete_needs_post(self):
        url = reverse("resume:delete_resume", args=[self.resume.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertFalse(Resume.objects.filter(pk=self.resume.pk).exists())

    def test_no_editor_or_ai_routes_are_left(self):
        for path in ("/form/", "/upload-cv/", "/agent/chat/stream/", "/pricing/", "/enhance-experience"):
            self.assertEqual(self.client.get(path).status_code, 404, path)


class DocsTests(TestCase):
    def test_docs_and_llms_txt_list_every_tool(self):
        from mcp_server import registry
        from mcp_server import tools  # noqa: F401

        docs = self.client.get(reverse("resume:mcp_docs")).content.decode()
        llms = self.client.get(reverse("resume:llms_txt")).content.decode()
        for descriptor in registry.descriptors():
            self.assertIn(descriptor["name"], docs)
            self.assertIn(descriptor["name"], llms)
        self.assertIn("/mcp/public", llms)
