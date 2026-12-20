# PostHog — product analytics

**Status (2026-10-04):** code live, **key not set yet** — next step: create
the EU Cloud project, set `POSTHOG_API_KEY`, enable cookieless server hash
mode, then build the funnels below.
**Code:** `core/analytics.py` (`track`, `EVENTS`), `templates/partials/analytics.html` (cookieless web snippet), call sites in `resume/views.py`, `core/views.py`, `core/forms.py`, `mcp_server/tools.py`
**Env:** `POSTHOG_API_KEY` (project key, public), `POSTHOG_HOST` (default `https://eu.i.posthog.com`)

## Design

| Half | Who | Identity | Storage on device |
|---|---|---|---|
| Web analytics | public pages: landing, docs, sign-up, login, legal | none (cookieless daily hash) | **none** — no consent banner needed |
| Product events | signed-in accounts | `distinct_id = str(user.pk)` | none (server-side) |

The two halves are **not joined**: anonymous visitors cannot be followed into
their account. Accepted trade-off for a privacy policy that can say "no
cookies, no personal data". App pages load only Sentry, never the PostHog
snippet.

Event properties are enums, counts and flags. Never: username, email, names,
resume text, postings, file names.

## Events (the contract — dashboards depend on these names)

| Event | Properties | Fired in |
|---|---|---|
| `signed_up` | `method: email|google` | `SignupView.post`, `GoogleSignupForm.save` |
| `resume_created` | `via: mcp` | `mcp_server.tools.create_resume` |
| `resume_deleted` | `via: mcp` | `mcp_server.tools.delete_resume` |
| `pdf_downloaded` | `via: dashboard|link` | `views.download_resume_pdf`, `views.signed_download` |
| `preview_created` | `kind: share|preview` | `preview_resume`, `share_resume` (signed-in only; anonymous previews send nothing) |
| `mcp_connected` | `method: oauth` | reserved |

Browser: `$pageview`/`$pageleave` on public pages.

Adding an event: add it to `core.analytics.EVENTS` (unknown names are dropped),
document it here, keep properties content-free.

## Funnels to build in PostHog

1. **Activation**: `signed_up` → `resume_created` → `preview_created` or `pdf_downloaded`.
2. **Sharing**: `resume_created` → `preview_created{kind=share}`.
3. **Top of funnel** (web analytics): pageviews `/` → `/docs/mcp/` → `/accounts/signup/`.

## Setup — owner's steps

1. posthog.com → sign up on **EU Cloud** (eu.posthog.com).
2. Project settings → copy the project API key (`phc_…`) → `POSTHOG_API_KEY`.
3. Project settings → Web analytics → enable **"Cookieless server hash mode"**
   (required by `cookieless_mode: "always"`).
4. Project settings → disable session replay, surveys, autocapture
   (the snippet already turns them off).
5. Data retention 12 months (the policy promises at most 12).
6. Dokploy env: `POSTHOG_API_KEY`. Redeploy. Build the funnels above.

Under `manage.py test` the key is blanked, so tests never send events; mock
`posthog.Posthog` to assert on calls (`resume/tests/test_observability.py`).
