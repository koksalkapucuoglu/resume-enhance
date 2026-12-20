"""
Deleting an account from the Profile page.

The privacy policy promises exactly what is removed and what is kept, so these
tests hold the code to that list.
"""

from django.contrib.auth.models import User
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from django.urls import reverse
from rest_framework.authtoken.models import Token

from oauth.models import OAuthClient, OAuthToken
from resume.models import Feedback, PreviewLink, Resume


class AccountDeletionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("leaving", email="l@example.com", password="correct-horse")
        self.resume = Resume.objects.create(user=self.user, title="CV", content={"user_info": {}})
        Resume.objects.create(user=self.user, title="CV (TR)", content={}, language="tr")
        PreviewLink.objects.create(
            token_hash="h", kind="share", user=self.user, resume=self.resume,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        client = OAuthClient.objects.create(client_id="c", redirect_uris=["https://x.test/cb"])
        OAuthToken.objects.create(
            access_hash="a", refresh_hash="r", client=client, user=self.user,
            access_expires_at=timezone.now(), refresh_expires_at=timezone.now(),
        )
        Token.objects.create(user=self.user)
        self.feedback = Feedback.objects.create(user=self.user, message="Nice tool")
        self.url = reverse("delete_account")
        self.client.force_login(self.user)

    def test_wrong_password_deletes_nothing(self):
        response = self.client.post(self.url, {"password": "wrong"})
        # Back to the deletion card, so the error is next to the form that caused it.
        self.assertRedirects(
            response, f"{reverse('profile')}#delete-account", fetch_redirect_response=False
        )
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertEqual(Resume.objects.filter(user=self.user).count(), 2)

    def test_correct_password_removes_everything_the_policy_lists(self):
        user_id = self.user.pk
        response = self.client.post(self.url, {"password": "correct-horse"})
        self.assertRedirects(response, reverse("resume:index"), fetch_redirect_response=False)

        self.assertFalse(User.objects.filter(pk=user_id).exists())
        self.assertFalse(Resume.objects.filter(user_id=user_id).exists())
        self.assertFalse(PreviewLink.objects.exists())
        self.assertFalse(OAuthToken.objects.exists())
        self.assertFalse(Token.objects.filter(user_id=user_id).exists())

    def test_feedback_is_kept_without_the_name(self):
        self.client.post(self.url, {"password": "correct-horse"})
        self.feedback.refresh_from_db()
        self.assertIsNone(self.feedback.user)

    def test_the_session_ends(self):
        self.client.post(self.url, {"password": "correct-horse"})
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_get_does_not_delete(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_signed_out_visitors_cannot_use_it(self):
        self.client.logout()
        response = self.client.post(self.url, {"password": "correct-horse"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_the_profile_page_offers_it(self):
        body = self.client.get(reverse("profile")).content.decode()
        self.assertIn(self.url, body)

