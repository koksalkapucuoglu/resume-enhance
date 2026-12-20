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
| Dokploy env cleanup | delete `OPENAI_API_KEY`, `TYPESAFE_*`, `PAYMENT_STATUS`, `PADDLE_*` (no longer read) |
| Sponsor link | set `SPONSOR_URL` (e.g. GitHub Sponsors) once an account exists; hidden until then |
| MCP Registry republish (server.json 3.0.0, OAuth, two remotes) | `mcp-publisher login http …` then `mcp-publisher publish` |
| Sentry | delete the `degraded:payment_*` alert rule |
| License | the repo has no LICENSE file; pick one (MIT/Apache-2.0) if it is meant to be reusable |
| PostHog | key still not set (`integrations/posthog.md`) |

## Next — candidates

1. Verify the MCP Apps preview card on claude.ai / Claude Desktop (custom
   connector) and adjust `ui_resources.py` to what the host actually allows.
2. Client ID Metadata Documents in `oauth/` (spec 2026-07-28 deprecates DCR).
3. Publish the skills to skills.sh / the Claude plugin directory.
4. A `get_resume_schema` / example resource for agents that cannot read
   `inputSchema` well.
5. Run ResuStack and the owner's second app side by side on the same Dokploy
   server; set CPU/memory limits on this container (WeasyPrint is the heavy part).
