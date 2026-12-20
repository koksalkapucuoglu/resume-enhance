# MCP server, OAuth, public endpoint, plugin and skills

**Status:** live · **Code:** `mcp_server/` (endpoint, tools, prompts, MCP Apps view), `oauth/` (authorization server), `resume/services/preview_links.py`, `plugins/resustack/` (Claude Code plugin + Agent Skills), `.claude-plugin/marketplace.json`, `server.json`
**Env:** `MCP_REGISTRY_AUTH` (public-key proof record, starts with `v=MCPv1;`)

## What it is

ResuStack runs no AI. The person's agent writes; the server stores, renders
and links. Two Streamable-HTTP endpoints, POST only, JSON responses, no
sessions:

| URL | Auth | Tools |
|---|---|---|
| `/mcp` | OAuth 2.1 access token, or DRF `Token` from the Profile page | all |
| `/mcp/public` | none (60 req/min per IP hash) | `list_templates`, `preview_resume` (content only) |

They are separate because `/mcp` must answer **401 with
`WWW-Authenticate: Bearer resource_metadata=…`** for an OAuth client to start
signing the person in.

Tools: `list_resumes`, `get_resume`, `create_resume`, `update_resume` (content
replace and/or rename), `delete_resume` (the only `destructiveHint`),
`set_template`, `set_focus_areas`, `list_templates`, `preview_resume`,
`share_resume`, `unshare_resume`, `render_pdf`. Prompt:
`focus_areas_from_my_work`. Registry: `mcp_server/registry.py`
(`public=`, `destructive=`, `meta=` per tool).

## Design rules

- **No server-side history.** `ResumeRevision` is gone. The skills make the
  agent save `.resustack/history/<id>/<UTC timestamp>.json` before
  `update_resume` / `delete_resume`. Instructions and tool descriptions say so.
- **No AI on the server.** Import, improve, tailor (job posting score),
  translate are skills in `plugins/resustack/skills/`. The tailor skill carries
  the old Jev rubric (levels 0–3, weight `1 + must_have`) so scores stay
  comparable.
- **Links** (`PreviewLink`, one table): `preview` (owner, ≤60 min),
  `share` (1–168 h, ≤10 active per resume), `anonymous` (public endpoint,
  60 min, 30/h per IP hash, 600/h site-wide). Snapshot of content, only the
  token hash stored, expired rows purged on each create. Served at
  `/p/<token>/` (page, `noindex`, frameable), `/p/<token>/view/` (bare
  design, CORS `*` for the MCP Apps view), `/p/<token>/pdf/` (30/h per IP).
  Anonymous previews accept `?template=` to try designs.
- `render_pdf`: signed, single-use, 10-minute link (`download_links.py`).
- Rate limits use the database cache (`core/net.over_limit`), shared by all
  gunicorn workers.
- Logs and analytics never carry resume content.

## OAuth 2.1 (`oauth/`)

- Discovery: `/.well-known/oauth-protected-resource` and `/…/mcp` (RFC 9728),
  `/.well-known/oauth-authorization-server` (RFC 8414). Issuer = site origin.
- `/oauth/register`: Dynamic Client Registration (RFC 7591), public clients
  only (`token_endpoint_auth_method: none`), 30/h per IP. Redirect URIs:
  https, http on loopback (any port, RFC 8252), or private app schemes;
  never javascript/data/file or fragments.
- `/oauth/authorize`: PKCE S256 required; unknown client or unregistered
  redirect → our error page, never a redirect. Signed-out → login (password or
  Google, `next` kept) → consent page naming the app and its return host →
  one-time code (10 min, hashed). Response carries `iss` (RFC 9207).
- `/oauth/token`: `authorization_code` (PKCE, same client, same
  redirect_uri, single use under `select_for_update`) and `refresh_token`
  (rotation; a reused refresh token revokes all of that client's tokens for
  the person). Access 1 h, refresh 60 days, both stored as sha256.
- `/oauth/revoke` (RFC 7009). Profile → Connected apps → Disconnect.
- Not implemented: Client ID Metadata Documents (DCR is enough for Claude,
  Claude Code and opencode as of Dec 2026; spec 2026-07-28 deprecates DCR —
  add CIMD when a client needs it).

## MCP Apps view (`mcp_server/ui_resources.py`)

`preview_resume` and `share_resume` carry `_meta.ui.resourceUri =
ui://resustack/preview` (and the legacy flat key). `resources/read` returns a
hand-written HTML view (`text/html;profile=mcp-app`) that does the
`ui/initialize` handshake, fetches `embed_url` and draws it in a shadow root,
and opens links with `ui/open-link`. CSP: `connectDomains` and
`resourceDomains` = site origin. Claude Code and opencode do not render it and
use the text result. Inline rendering in Claude has not been verified on a
real host yet.

## Plugin and skills

- `.claude-plugin/marketplace.json` → `plugins/resustack` (name `resustack`).
  Install: `/plugin marketplace add koksalkapucuoglu/resume-enhance`,
  `/plugin install resustack@resustack`. `.mcp.json` uses
  `${RESUSTACK_MCP_URL:-https://resustackapp.com/mcp}`.
- Skills: `resustack` (core), `resustack-import`, `resustack-improve`,
  `resustack-tailor`, `resustack-translate`, `resustack-focus-areas`.
  Cross-agent install: `npx skills add koksalkapucuoglu/resume-enhance`.
- Validate: `claude plugin validate .`
- Docs for people and agents: `/docs/mcp/` and `/llms.txt`, both generated
  from the registry.

## Registry

- `server.json` `version` must equal `SERVER_INFO["version"]`
  (`mcp_server/protocol.py`, now 3.0.0); `description` ≤ 100 characters; two
  remotes, no required header (OAuth).
- Republish after a change: owner runs `mcp-publisher login http …` and
  `mcp-publisher publish`.
- `/.well-known/mcp-registry-auth` serves `MCP_REGISTRY_AUTH`; anything not
  starting with `v=MCPv1;` is refused. `key.pem` is git-ignored.
