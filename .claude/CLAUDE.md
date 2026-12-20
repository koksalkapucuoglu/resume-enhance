# ResuStack — Architecture & Development Guide

> For AI agents and new contributors. Read it before making any change.
>
> **Docs map:** `.claude/HANDOFF.md` (current state, owner's pending steps, what next) ·
> `.claude/integrations/` (one file per external service) ·
> `.claude/product/agent-first-2026-12.md` (why the app is shaped like this). No secrets in any of them.
>
> **History:** until December 2026 ResuStack was a full app with a form editor, an agentic chat,
> OpenAI/TypeSafe features and Paddle payments. That version is tag **`v1-full-app`**. Do not
> bring those features back into `main`.

## Quick Facts

| | |
|---|---|
| **What it is** | An MCP server + Agent Skills for resumes. The person's own agent writes; ResuStack stores, renders (14 designs), and makes PDF / preview / share links |
| **AI on the server** | **None.** No OpenAI, no Jev. Writing work (import, improve, tailor, translate) lives in `plugins/resustack/skills/` and runs in the user's agent |
| **Tech Stack** | Django 4.2, Tailwind (CDN), vanilla JS. DRF only for `authtoken` |
| **Database** | PostgreSQL 15 |
| **PDF Engine** | WeasyPrint |
| **Auth** | Django auth + Google (allauth) for the site; OAuth 2.1 (`oauth/`) or API token for `/mcp` |
| **Payments** | None. Free and open source; optional `SPONSOR_URL` link |
| **Observability** | Sentry (errors) + PostHog (content-free events) — `core/observability.py`, `core/analytics.py` |
| **Deployment** | Dokploy (Dockerfile, Traefik) behind Cloudflare; every push to `main` deploys |

---

## Project Structure

```
resume-enhance/
├── .claude/                 # CLAUDE.md, HANDOFF.md, integrations/*.md, product/*.md
├── .claude-plugin/          # marketplace.json (Claude Code plugin marketplace "resustack")
├── plugins/resustack/       # The plugin: .claude-plugin/plugin.json, .mcp.json, skills/*/SKILL.md
├── core/                    # settings, root URLs, auth/profile/error views, net.py (IP hash, rate limit)
├── oauth/                   # OAuth 2.1 authorization server for MCP clients
├── mcp_server/              # /mcp and /mcp/public: protocol, registry, tools, prompts, ui_resources (MCP Apps)
├── resume/
│   ├── models.py            # Resume, PreviewLink, Feedback, UserProfile
│   ├── views.py             # landing, docs, dashboard, detail, appearance, download, delete, /p/<token>/
│   ├── resume_templates.py  # The 14-design catalogue
│   ├── services/            # pdf_service, resume_content (schema/normalize), preview_links, download_links
│   └── templates/           # index, docs/, resume/ (dashboard, detail, public_preview, picker), legal, PDF layouts
├── templates/               # base_app.html, auth pages, error.html, partials
├── Dockerfile · entrypoint.sh · docker-compose.yml
```

## How it works

```
User's agent (Claude Code, opencode, Cursor, Claude…) + ResuStack skills
        │  writes JSON in the content schema
        ▼
/mcp (OAuth / token)  or  /mcp/public (no account)
        │
mcp_server.tools ──► Resume (JSONField) ──► resume_templates + WeasyPrint
        │
        └─► links: preview / share (/p/<token>/), one-time PDF (/d/<token>/)

Website: list · detail (preview + design picker) · download · delete · profile (connected apps, token)
```

**Rules of the shape:**
- **No AI calls from the server, ever.** A feature that needs judgment or writing becomes a skill (`plugins/resustack/skills/`), with the server providing storage, rendering or links.
- **No server-side version history.** Agents keep `.resustack/history/<id>/<timestamp>.json` locally (the `resustack` skill and MCP instructions say so).
- **Rename, edit, translate, tailor: MCP only.** The website never edits wording.
- Deleting is allowed on both the website and MCP (`delete_resume`, the only `destructiveHint` tool).

---

## Code Conventions

- Python `snake_case`; constants `UPPER_SNAKE_CASE`; classes `PascalCase`; URL names `snake_case` under `app_name='resume'`.
- One concern per module. New services in `resume/services/<name>.py`. Auth/profile views in `core/views.py`.
- **IDOR:** always `Resume.objects.get(pk=pk, user=request.user)` (`views._owned`, `tools._owned`). Never by pk alone.
- **Logs, Sentry and analytics never carry user content** (resume text, postings, emails). Log ids, lengths, error types.
- Mutations: `@login_required` + `@require_http_methods(["POST"])`.

## MCP server (`mcp_server/`) — details in `integrations/mcp.md`

- Register tools with `@tool(...)` in `tools.py`; flags `public=` (served on `/mcp/public` with `user=None`), `destructive=`, `read_only=`, `meta=` (MCP Apps `_meta`).
- A handler returns `(text, data)`; raise `ToolError` for anything the calling model can fix.
- Every account tool goes through `_owned(user, id)`. Public tools must work with `user=None` and store nothing but a `PreviewLink`.
- Tool descriptions are read by models: say what the tool does, what to do first, and what not to do.
- Adding/removing a tool: the landing page, `/docs/mcp/` and `/llms.txt` update themselves from the registry; update the skills if the workflow changes.
- `server.json` `version` == `protocol.SERVER_INFO["version"]`; republish to the MCP Registry after changing it.

## OAuth (`oauth/`)

Public clients, PKCE S256, DCR, rotating refresh tokens, hashes only. Never redirect before the redirect URI is validated. `/mcp` answers 401 with `WWW-Authenticate: Bearer resource_metadata=…`. Profile → Connected apps revokes per client.

## Preview links (`resume/services/preview_links.py`)

One model, three kinds (`share`, `preview`, `anonymous`). Limits are constants in that module; change them there and in `/docs/mcp/` (Limits section). `/p/<token>/` pages are `noindex`, `no-referrer`, frameable; the bare design view sends CORS `*` for the MCP Apps view.

## Templates (designs)

**Available templates:** fourteen, in `resume/resume_templates.py` — the single catalogue the PDF service, the website picker, the landing page and the MCP `list_templates` tool read. A design is a *layout* plus a *token* dict. Adding one is normally a new `TEMPLATES` entry.

Layouts (`resume/templates/resume_templates/layout_*.html`): `single`, `banner`, `gutter`, `grid` (flow) and `sidebar`, `rail` (two-column; `ResumeTemplate.side_column` is true).

Rules when touching templates:
- `settings.TEMPLATE_SELECTOR_HTML_MAP` is **derived** from the catalogue; never edit it by hand.
- Every render path goes through `resume_templates.design_context(key, context, language)` inside `resume_templates.rendering_language(language)`.
- **Two-column designs print differently from how they preview.** WeasyPrint cannot split a flex container across pages, so under `@media print` the main column is a plain block, the side column is `position: absolute` on page one, and the coloured band is a `linear-gradient` on `@page`. A right rail must come *before* the main column in the markup. Verify print changes with a real multi-page render.
- Only fonts installed in the image may be named (see `Dockerfile`).
- `_preview_runtime.html` paginates the screen preview using `data-` attributes (`data-paginate`, `data-column`, `data-header`, `data-section`, `data-item`).
- Token values are interpolated into CSS inside `{% autoescape off %}`; they come from the catalogue, never from user content.
- **Words a template prints itself** come from `resume_templates.SECTION_LABELS[language]` via `{{ labels.* }}`. `language` is the language the resume is *written* in (`Resume.language`).
- `focus_areas` (`{"include", "items"}`) prints above Education (above Experience on side-column layouts); `build_context` passes an empty list when off.
- Pages that hide panes with `hidden` keep `[hidden] { display: none !important; }` (in `base_app.html`).

## Content schema

`resume_content.CONTENT_SCHEMA` is the one schema: published in every write tool's `inputSchema` and described for agents in `plugins/resustack/skills/resustack/references/content-schema.md`. Keep the two in step. `normalize()` drops unknown keys and coerces types; `build_context()` feeds the templates.

## Landing page and docs

- `index.html` shows designs from `resume_templates.catalog()` and tools from the MCP registry. Never hardcode design names, counts or tool names.
- Only claims the product backs up. `resume/tests/test_landing.py` checks it (no `href="#"`, says "runs no AI").
- `/docs/mcp/` and `/llms.txt` are generated from the registry too.

## Privacy policy

- `privacy.html` (`/privacy/`) and `privacy_tr.html` (`/gizlilik/`, KVKK) list **every processor that receives user data** — keep them in step. A new data flow updates both in the same change; `test_privacy_and_registry.py` checks the processor list (Hetzner, Cloudflare, Google, Sentry, PostHog, cdn.tailwindcss.com) and that removed ones stay out.
- Consent at signup (`SignupForm.privacy_consent`, `GoogleSignupForm`) is recorded on `UserProfile.privacy_consent_at/_version`; bump `settings.PRIVACY_POLICY_VERSION` with the policies' "Last updated" date.
- Account deletion cascades from `User` (resumes, links, OAuth tokens, API token); feedback is `SET_NULL`. A new model with user data decides its `on_delete` and updates both policies and `test_account_deletion.py`.

## Sign in with Google

- allauth is used only for Google; our own login/signup/password views keep their paths; `include("allauth.urls")` is last in `core/urls.py`. Any `login(request, user)` passes `backend=`.
- **No matching on email** (`SOCIALACCOUNT_EMAIL_AUTHENTICATION` / `_AUTO_CONNECT` stay `False`); Google is linked only from the Profile page. Unverified Google emails are refused.
- One host: `CanonicalHostMiddleware` redirects `www.`; the only registered Google redirect URI is `https://resustackapp.com/accounts/google/login/callback/`.
- Details: `integrations/google-auth.md`.

## Status codes

400 bad request · 401 MCP without a valid token (with `WWW-Authenticate`) · 403 not allowed · 404 not yours / expired link · 405 wrong method · 410 spent PDF link · 429 rate limited · 503 renderer down (`report_degraded("pdf_render_failed")`) · 500 only for real bugs.

## Testing

- `django.test.TestCase`; tests in `resume/tests/`, `mcp_server/tests/`, `oauth/tests/`.
- Run: `docker compose exec web python manage.py test resume core mcp_server oauth --parallel 4` (~280 tests, ~30 s).
- Mock WeasyPrint where a real render is not the point; PostHog is blanked under tests.
- New features include tests; a refusal asserts its status code.

## Running

Run the project with docker: `docker compose up -d --build`. Migrations: `docker compose exec web python manage.py migrate`. Try the plugin against a local server: `RESUSTACK_MCP_URL=http://localhost:8000/mcp claude --plugin-dir plugins/resustack`.

## Decision rationale

| Decision | Reason |
|---|---|
| No server-side AI | Two payment providers refused CV builders; without revenue, AI calls were pure cost. The user's agent writes better with their own context anyway |
| Skills instead of server features | Runs where the user's files and history are; free for us; works across 40+ agents |
| Rendering stays on the server | Consistent, tested designs and PDFs are what local agents do badly — the reason to use ResuStack |
| Templates not shipped in the skills | Keeps the MCP server the one place that renders, so usage shows up as MCP traffic |
| Local history instead of `ResumeRevision` | Less database, and undo stays with the person |
| Separate `/mcp/public` | `/mcp` must answer 401 to start OAuth; anonymous use needs an endpoint that never does |
| `JSONField` content | Flexible schema; agents send whole documents |
| WeasyPrint over LaTeX | Smaller image; good enough for resumes |
