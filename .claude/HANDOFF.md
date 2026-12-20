# Handoff — where ResuStack stands and what comes next

Give this file (plus `CLAUDE.md`) to whoever continues. Keep it current.

Last updated: 2026-12-20

## Read first

1. `.claude/CLAUDE.md` — architecture, conventions, rules.
2. `.claude/product/agent-first-2026-12.md` — why the app is shaped like this.
3. `.claude/integrations/mcp.md` — MCP, OAuth, links, plugin and skills.

Run locally: `docker compose up -d --build`; tests:
`docker compose exec web python manage.py test resume core mcp_server oauth --parallel 4`.
Every push to `main` deploys to production.

## Done (2026-12-20, agent-first rewrite)

- Tag `v1-full-app` = the full app before this change.
- Removed: form editor, agentic chat, OpenAI and TypeSafe code, import check,
  agent guardrail, job postings/evaluations/branches, revision history,
  Paddle payments, pricing/refunds pages, quotas, email verification gate.
- Added: OAuth 2.1 server (`oauth/`), `/mcp/public`, `PreviewLink`
  (preview / share / anonymous), tools `delete_resume`, `preview_resume`,
  `share_resume`, `unshare_resume`, rename via `update_resume`, MCP Apps view
  (`ui://resustack/preview`), `/docs/mcp/`, `/llms.txt`, Claude Code plugin
  marketplace + 6 skills (`plugins/resustack/`), new landing page, minimal
  dashboard + detail page, Connected apps on the profile.
- Privacy policies (EN + TR) rewritten for the new data flows, version
  `2026-12-20`; OpenAI, TypeSafe, Paddle no longer named.
- Migration `resume.0029_agent_first` drops the tables `JobPosting`,
  `Evaluation`, `ResumeRevision`, `Purchase` and the dropped columns.

## Waiting on the owner

| What | Steps |
|---|---|
| Sponsor link | set `SPONSOR_URL` (e.g. GitHub Sponsors) once an account exists; hidden until then |
| Sentry | delete the `degraded:payment_*` alert rule |
| PostHog | key still not set (`integrations/posthog.md`) |

## Next session — start here (owner asked to be reminded, 2026-12-20)

1. **Lock the origin to Cloudflare.** Rate limits trust `CF-Connecting-IP`
   (`core/net.client_ip`); anyone reaching the Hetzner IP directly can forge
   it and bypass the anonymous preview / PDF limits. Allow 80/443 only from
   Cloudflare's IP ranges (Hetzner firewall), or have Traefik trust only
   them. Matters more once the second app shares the server.
2. **List the skills where people look for them:** skills.sh (`npx skills`
   directory) and the Claude Code plugin directory. The MCP Registry listing
   (3.0.0) is done.
3. **Verify the MCP Apps preview card** on claude.ai / Claude Desktop with a
   custom connector, and adjust `mcp_server/ui_resources.py` to what the host
   allows (embedded fetch may be blocked; buttons use `ui/open-link`).
4. **Clean up unused OAuth clients.** Registration is open (DCR), so
   directories and scanners leave rows (e.g. a rotto.com client and a
   `deploy-check` client, 2026-12-20, no tokens). A management command that
   deletes clients with no tokens older than 30 days.

## Done since the rewrite

- 2026-12-20: OAuth redirects to app schemes (`claude://`, `cursor://`) no
  longer fail with Django's `DisallowedRedirect` 400 (`oauth.views._ClientRedirect`).
- 2026-12-20: English degree phrasing — "BSc in …", "Master of …"
  (`resume_templates.degree_line`); was "BSc of …".
- 2026-12-20: MIT `LICENSE`; MCP Registry 3.0.0 published; guides in
  `docs/guides/`; unused env variables removed from Dokploy.

## Next — candidates

1. Client ID Metadata Documents in `oauth/` (spec 2026-07-28 deprecates DCR).
2. A `get_resume_schema` / example resource for agents that cannot read
   `inputSchema` well.
3. Run ResuStack and the owner's second app side by side on the same Dokploy
   server; set CPU/memory limits on this container (WeasyPrint is the heavy part).
