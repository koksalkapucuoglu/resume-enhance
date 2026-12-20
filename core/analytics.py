"""
Product analytics (PostHog): where people get stuck before they buy.

Two halves, both free of personal data:

- **Server-side events** for the product funnel (signed up → imported →
  downloaded → scored a posting → opened pricing → bought). The distinct id is
  the account's numeric id — pseudonymous; no username, email, resume text,
  chat or posting ever goes into an event. Properties are small enums,
  counts and flags.
- **Web analytics on public pages** (`templates/partials/analytics.html`):
  posthog-js in cookieless mode, so nothing is stored on the visitor's device
  and no consent banner is needed. Those visitors stay anonymous; they are not
  joined to the server-side ids.

Off without `POSTHOG_API_KEY`. Never raises: analytics must not break a flow.
The event names are the contract with the PostHog dashboards — see
`.claude/integrations/posthog.md` before renaming one.
"""

import logging

from django.conf import settings

logger = logging.getLogger(__name__)

# Events the server sends. Adding one: name it here, document it in
# .claude/integrations/posthog.md, keep its properties content-free.
EVENTS = {
    "signed_up",            # method: email | google
    "resume_created",       # via: mcp
    "resume_deleted",       # via: web | mcp
    "pdf_downloaded",       # via: dashboard | link
    "preview_created",      # kind: share | preview | anonymous
    "mcp_connected",        # method: oauth
}

_client = None


def _get_client():
    global _client
    key = getattr(settings, "POSTHOG_API_KEY", "")
    if not key:
        return None
    if _client is None:
        from posthog import Posthog

        _client = Posthog(
            key,
            host=settings.POSTHOG_HOST,
            disable_geoip=True,
            # Events are queued and sent by a background thread.
            flush_interval=5.0,
        )
    return _client


def track(user, event, **properties):
    """Record one product event for an account. Silent no-op when off."""
    if event not in EVENTS:
        logger.warning("Unknown analytics event %r", event)
        return
    user_id = getattr(user, "pk", None) if user is not None else None
    if not user_id:
        return
    client = _get_client()
    if client is None:
        return
    try:
        props = dict(properties)
        client.capture(event, distinct_id=str(user_id), properties=props)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Analytics capture failed: %s", type(exc).__name__)
