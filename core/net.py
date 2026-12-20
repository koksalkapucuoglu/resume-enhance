"""Who is asking, as far as rate limiting needs to know."""

import hashlib
import hmac

from django.conf import settings
from django.core.cache import cache


def client_ip(request):
    """
    The client's address behind Cloudflare and Traefik.

    Cloudflare sets CF-Connecting-IP; without it, the first X-Forwarded-For
    entry, then the socket address. These headers can be forged by anyone who
    reaches the origin directly, which is acceptable for what this is used for:
    rate limits on free, low-value actions, never authorisation.
    """
    header = request.META.get("HTTP_CF_CONNECTING_IP")
    if header:
        return header.strip()
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "") or "unknown"


def ip_hash(request):
    """A keyed hash of the address: countable, not reversible to the address."""
    return hmac.new(
        settings.SECRET_KEY.encode(), client_ip(request).encode(), hashlib.sha256
    ).hexdigest()


def over_limit(key, limit, window_seconds):
    """
    Count one hit against `key` and say whether it went over `limit`.

    Uses the shared database cache, so every gunicorn worker counts together.
    The window starts on the first hit and expires on its own.
    """
    cache.add(key, 0, window_seconds)
    try:
        count = cache.incr(key)
    except ValueError:  # expired between add() and incr()
        cache.add(key, 1, window_seconds)
        return False
    return count > limit
