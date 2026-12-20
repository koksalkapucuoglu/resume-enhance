from django.db import models
from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


User = get_user_model()


class Resume(models.Model):
    """
    A resume: structured content, the design it renders with, and the
    language it is written in.

    The text is written by the person's own agent over MCP; ResuStack stores
    it and renders it. There is no server-side history: the agent keeps a
    local copy before each change (see the resustack skill).
    """

    LANGUAGE_CHOICES = [("en", "English"), ("tr", "Türkçe")]

    # Full language names as agents tend to send them, mapped to our codes.
    _LANGUAGE_ALIASES = {
        "english": "en", "ingilizce": "en", "en": "en",
        "turkish": "tr", "türkçe": "tr", "turkce": "tr", "tr": "tr",
    }

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="resumes")
    title = models.CharField(max_length=255, default="My Resume")
    content = models.JSONField(default=dict)
    template_selector = models.CharField(max_length=50, default="faangpath-simple")
    # The language the resume is WRITTEN in — unrelated to the interface language.
    language = models.CharField(max_length=5, choices=LANGUAGE_CHOICES, default="en")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    _GENERIC_TITLES = {"My Resume", "New Resume", "Untitled Resume", ""}

    @property
    def display_name(self):
        """
        A user-friendly name: the title unless it is a generic default, then
        the person's name with the creation month, then the title as-is.
        """
        title_base = (self.title or "").split(" 20")[0].strip()  # strip datetime suffix
        if self.title and title_base not in self._GENERIC_TITLES:
            return self.title

        full_name = self.content.get("user_info", {}).get("full_name", "").strip()
        if full_name:
            return f"{full_name} · {self.created_at.strftime('%b %Y')}"

        return self.title or "Untitled Resume"

    @classmethod
    def normalize_language(cls, value, default="en"):
        """Map whatever an agent or the user called a language onto a code."""
        return cls._LANGUAGE_ALIASES.get(str(value or "").strip().lower(), default)

    def sync_language_from_content(self):
        """Adopt the language named in the content, if we recognise it."""
        detected = (self.content or {}).get("language")
        if detected:
            self.language = self.normalize_language(detected, self.language)
        return self.language

    @property
    def language_label(self):
        return dict(self.LANGUAGE_CHOICES).get(self.language, self.language)

    @property
    def owner_name(self):
        """Returns the full name from resume content."""
        return self.content.get("user_info", {}).get("full_name", "").strip()

    def __str__(self):
        return f"{self.user.username} - {self.title}"


class PreviewLink(models.Model):
    """
    A temporary public link to a rendered resume.

    Three kinds share one table because they are the same thing — a snapshot
    of content and a design, reachable by an unguessable token until it
    expires:

      * ``share``     — the owner shares a saved resume with someone else.
      * ``preview``   — the owner's agent shows a saved resume (or unsaved
                        content) to the owner, e.g. inline in a chat.
      * ``anonymous`` — content sent to the public MCP endpoint without an
                        account. Nothing else about the sender is stored but a
                        hash of the address, used for rate limiting.

    Only a hash of the token is stored, so a database leak does not hand out
    working links. Rows are deleted once they expire (see ``purge_expired``).
    """

    KIND_SHARE = "share"
    KIND_PREVIEW = "preview"
    KIND_ANONYMOUS = "anonymous"
    KIND_CHOICES = [
        (KIND_SHARE, "Share link"),
        (KIND_PREVIEW, "Preview"),
        (KIND_ANONYMOUS, "Anonymous preview"),
    ]

    token_hash = models.CharField(max_length=64, unique=True)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, null=True, blank=True, related_name="preview_links"
    )
    # Deleting the resume takes its links with it.
    resume = models.ForeignKey(
        Resume, on_delete=models.CASCADE, null=True, blank=True, related_name="preview_links"
    )
    title = models.CharField(max_length=255, blank=True, default="")
    content = models.JSONField(default=dict)
    template_selector = models.CharField(max_length=50, default="faangpath-simple")
    language = models.CharField(max_length=5, default="en")
    # sha256 of the client address with the secret key: enough to count
    # requests from one place, not enough to know who it was.
    ip_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_expired(self):
        return self.expires_at <= timezone.now()

    @property
    def owner_name(self):
        return (self.content or {}).get("user_info", {}).get("full_name", "").strip()

    def __str__(self):
        return f"{self.kind} link until {self.expires_at:%Y-%m-%d %H:%M}"


class Feedback(models.Model):
    RATING_CHOICES = [(i, i) for i in range(1, 6)]
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="feedback"
    )
    message = models.TextField()
    rating = models.IntegerField(choices=RATING_CHOICES, null=True, blank=True)
    page = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Feedback from {self.user or 'anonymous'} at {self.created_at:%Y-%m-%d}"


class UserProfile(models.Model):
    """
    Per-account settings. Automatically created via post_save signal.

    There are no plans or quotas any more: ResuStack runs no AI, so the only
    costly thing it does is render, and that is rate-limited per request.
    """

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    ui_language = models.CharField(max_length=5, default="en")
    # Explicit consent to transferring personal data abroad (KVKK art. 9),
    # given at sign-up. Kept as evidence: the controller has to be able to show
    # when consent was given and to which version of the policy. NULL for
    # accounts created before consent was asked for.
    privacy_consent_at = models.DateTimeField(null=True, blank=True)
    privacy_consent_version = models.CharField(max_length=20, blank=True, default="")

    def __str__(self):
        return self.user.username


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Automatically create UserProfile when a new User is created."""
    if created:
        UserProfile.objects.create(user=instance)
