"""Account state every page may need to show."""

from django.conf import settings


def account_status(request):
    return {
        "google_login_enabled": settings.GOOGLE_LOGIN_ENABLED,
        "repo_url": settings.REPOSITORY_URL,
        "sponsor_url": settings.SPONSOR_URL,
        # Browser telemetry (templates/partials/analytics.html). Public keys only.
        "telemetry": {
            "posthog_key": settings.POSTHOG_API_KEY,
            "posthog_host": settings.POSTHOG_HOST,
            "sentry_dsn": settings.SENTRY_BROWSER_DSN,
            "sentry_environment": settings.SENTRY_ENVIRONMENT,
        },
    }
