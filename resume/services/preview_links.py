"""
Temporary public links to a rendered resume (``PreviewLink``).

Used by the MCP tools ``preview_resume`` and ``share_resume`` and by the public
MCP endpoint, where content arrives without an account. A link is a snapshot:
the content and design at the moment it was made, served at ``/p/<token>/``
until it expires.

Limits live here so every caller gets the same ones.
"""

import json
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from core.net import over_limit
from resume import resume_templates
from resume.models import PreviewLink, Resume
from resume.services import resume_content

logger = logging.getLogger(__name__)

# How long each kind lives by default, and the longest a share may be asked for.
PREVIEW_MINUTES = 60
ANONYMOUS_MINUTES = 60
SHARE_DEFAULT_HOURS = 24
SHARE_MAX_HOURS = 24 * 7

# Content sent for a preview. A long resume is ~15 KB of JSON.
MAX_CONTENT_BYTES = 100_000

# Anonymous previews: per address, and for the whole site as a backstop.
ANONYMOUS_PER_IP_PER_HOUR = 30
ANONYMOUS_SITE_PER_HOUR = 600
# Signed-in accounts: links of any kind per hour.
ACCOUNT_LINKS_PER_HOUR = 120
# Active share links one resume may have at once.
SHARES_PER_RESUME = 10


class PreviewLinkError(Exception):
    """Something the caller can fix: too large, too many, unknown template."""


def _hash(token):
    from oauth.models import hash_secret

    return hash_secret(token)


def _validated(content, template, language):
    if not isinstance(content, dict):
        raise PreviewLinkError("`content` must be an object matching the content schema.")
    size = len(json.dumps(content, ensure_ascii=False).encode())
    if size > MAX_CONTENT_BYTES:
        raise PreviewLinkError(
            f"Content is {size // 1000} KB; the limit is {MAX_CONTENT_BYTES // 1000} KB."
        )
    template = template or resume_templates.DEFAULT_TEMPLATE_KEY
    if template not in settings.TEMPLATE_SELECTOR_HTML_MAP:
        known = ", ".join(sorted(settings.TEMPLATE_SELECTOR_HTML_MAP))
        raise PreviewLinkError(f"Unknown template '{template}'. Available: {known}.")
    language = Resume.normalize_language(language or content.get("language"), "en")
    return resume_content.normalize(content), template, language


def purge_expired():
    """Delete links that have expired. Cheap; called whenever one is made."""
    deleted, _ = PreviewLink.objects.filter(expires_at__lte=timezone.now()).delete()
    return deleted


def create(
    *,
    kind,
    content,
    template=None,
    language=None,
    title="",
    user=None,
    resume=None,
    minutes=None,
    ip_hash="",
):
    """
    Make a link and return ``(token, link)``. The token is shown once; only
    its hash is stored.
    """
    if kind == PreviewLink.KIND_ANONYMOUS:
        if over_limit(f"anon_preview_{ip_hash}", ANONYMOUS_PER_IP_PER_HOUR, 3600):
            raise PreviewLinkError(
                "Too many anonymous previews from this address in the last hour. "
                "Wait a while, or sign in to ResuStack for higher limits."
            )
        if over_limit("anon_preview_site", ANONYMOUS_SITE_PER_HOUR, 3600):
            raise PreviewLinkError(
                "Anonymous previews are busy right now. Try again later, or sign in."
            )
    elif user is not None:
        if over_limit(f"account_links_{user.pk}", ACCOUNT_LINKS_PER_HOUR, 3600):
            raise PreviewLinkError("Too many links in the last hour; try again later.")

    if kind == PreviewLink.KIND_SHARE and resume is not None:
        active = PreviewLink.objects.filter(
            resume=resume, kind=PreviewLink.KIND_SHARE, expires_at__gt=timezone.now()
        ).count()
        if active >= SHARES_PER_RESUME:
            raise PreviewLinkError(
                f"This resume already has {active} active share links. "
                "Revoke them with unshare_resume first."
            )

    content, template, language = _validated(content, template, language)
    if minutes is None:
        minutes = ANONYMOUS_MINUTES if kind == PreviewLink.KIND_ANONYMOUS else PREVIEW_MINUTES

    purge_expired()
    token = secrets.token_urlsafe(24)
    link = PreviewLink.objects.create(
        token_hash=_hash(token),
        kind=kind,
        user=user,
        resume=resume,
        title=(title or "")[:255],
        content=content,
        template_selector=template,
        language=language,
        ip_hash=ip_hash or "",
        expires_at=timezone.now() + timedelta(minutes=minutes),
    )
    return token, link


def for_resume(resume, *, kind, minutes, user):
    """A link to a saved resume, as it is right now."""
    return create(
        kind=kind,
        content=resume.content,
        template=resume.template_selector,
        language=resume.language,
        title=resume.display_name,
        user=user,
        resume=resume,
        minutes=minutes,
    )


def get(token):
    """The live link for a token, or None (unknown or expired)."""
    if not token or len(token) > 100:
        return None
    link = PreviewLink.objects.filter(token_hash=_hash(token)).first()
    if link is None:
        return None
    if link.is_expired:
        link.delete()
        return None
    return link


def revoke_for_resume(resume):
    """End every share and preview link of a resume. Returns how many."""
    deleted, _ = PreviewLink.objects.filter(resume=resume).delete()
    return deleted


def urls(token, request=None):
    """The page, the bare design (for embedding) and the PDF of a link."""

    def absolute(path):
        return request.build_absolute_uri(path) if request is not None else path

    return {
        "preview_url": absolute(reverse("resume:public_preview", args=[token])),
        "embed_url": absolute(reverse("resume:public_preview_frame", args=[token])),
        "pdf_url": absolute(reverse("resume:public_preview_pdf", args=[token])),
    }
