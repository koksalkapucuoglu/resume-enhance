# Integrations

One file per external service: what it does here, where the code is, which
environment variables it reads, the rules for touching it, and the owner's
setup steps. Values never live in these files — only variable names. Secrets
are set in Dokploy (production) and `.env` (local, git-ignored).

| Integration | Status | Doc | Env |
|---|---|---|---|
| MCP server, OAuth 2.1, public endpoint, MCP Apps view, plugin + skills | live | [mcp.md](mcp.md) | `MCP_REGISTRY_AUTH` |
| Google sign-in | live | [google-auth.md](google-auth.md) | `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` |
| Email (SMTP, password resets) | live | [email.md](email.md) | `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `EMAIL_*` |
| Sentry (error tracking) | live, alerts set | [sentry.md](sentry.md) | `SENTRY_DSN`, `SENTRY_BROWSER_DSN`, `SENTRY_ENVIRONMENT` |
| PostHog (product analytics) | code live, key not set yet | [posthog.md](posthog.md) | `POSTHOG_API_KEY`, `POSTHOG_HOST` |
| Dokploy + Cloudflare (hosting) | live | [deployment.md](deployment.md) | `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `POSTGRES_*`, `CACHE_LOCATION` |

Removed in December 2026 (agent-first rewrite, tag `v1-full-app` has them):
OpenAI, TypeSafe/Jev, Paddle payments. Their env variables
(`OPENAI_API_KEY`, `TYPESAFE_*`, `PAYMENT_STATUS`, `PADDLE_*`) are no longer
read and can be deleted from Dokploy.

## Rules that apply to every integration

- **Optional by default.** Code must run with the variable unset: the feature
  turns off (Sentry, PostHog, Google button). Tests run without any keys.
- **A new processor of user data** → update `privacy.html` and
  `privacy_tr.html`, the consent text in both sign-up templates, bump
  `PRIVACY_POLICY_VERSION`, add it to `PROCESSORS` in
  `resume/tests/test_privacy_and_registry.py`, and add a row here.
- **No content in logs, Sentry events or analytics** — ids, counts, types.
- Add new variables to `.env.example` with a one-line comment.
- A new external script or CDN is a processor too (it sees the visitor's IP).
