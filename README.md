# ResuStack

**Your agent writes the resume. ResuStack makes it look right.**

ResuStack is an [MCP](https://modelcontextprotocol.io) server and a set of
[Agent Skills](https://agentskills.io) for resumes. The agent you already use
(Claude Code, opencode, Cursor, Codex, Claude…) imports your PDF, sharpens your
bullets, tailors to a job posting and translates, guided by the ResuStack
skills. ResuStack stores the result and renders it in 14 tested designs, as a
PDF, a preview link or a share link that expires on its own.

ResuStack runs no AI of its own. It is free and open source.

🔗 **Live:** [resustackapp.com](https://resustackapp.com) · **Docs:** [resustackapp.com/docs/mcp](https://resustackapp.com/docs/mcp/) · **For agents:** [/llms.txt](https://resustackapp.com/llms.txt)

> The earlier full web app (form editor, agentic chat, server-side AI, payments) is preserved as tag [`v1-full-app`](https://github.com/koksalkapucuoglu/resume-enhance/tree/v1-full-app).

---

## Install

**Claude Code** — plugin with the skills and the MCP server:

```
/plugin marketplace add koksalkapucuoglu/resume-enhance
/plugin install resustack@resustack
/mcp          # pick "resustack" → Authenticate → sign in in the browser
```

**Any agent with Agent Skills** (opencode, Codex, Cursor, Gemini CLI, Goose…):

```bash
npx skills add koksalkapucuoglu/resume-enhance
```

then add the MCP server to the agent:

| Endpoint | Auth | What you get |
|---|---|---|
| `https://resustackapp.com/mcp` | OAuth 2.1 (your agent opens a sign-in page) or `Authorization: Bearer <API token>` | everything, saved on your account |
| `https://resustackapp.com/mcp/public` | none | `list_templates` and `preview_resume`: a 60-minute link, nothing saved |

opencode example (`opencode.json`):

```json
{
  "mcp": {
    "resustack": { "type": "remote", "url": "https://resustackapp.com/mcp" }
  }
}
```

then `opencode mcp auth resustack`. Per-agent setup: [docs](https://resustackapp.com/docs/mcp/).

## Ask

- *"Import ~/Downloads/cv.pdf into ResuStack and show me a preview."*
- *"Tailor resume 12 to this posting, but ask me before claiming anything new."*
- *"Rewrite my last role's bullets; no numbers I didn't give you."*
- *"Make a Turkish version."*
- *"Switch to ivy-serif and give me a link for the recruiter, valid 3 days."*

## Tools

| Tool | |
|---|---|
| `list_templates` · `preview_resume` | public: no account needed |
| `list_resumes` · `get_resume` | read |
| `create_resume` · `update_resume` (content and/or rename) · `set_template` · `set_focus_areas` | write |
| `delete_resume` | permanent; agents confirm first and keep a local copy |
| `share_resume` · `unshare_resume` · `render_pdf` | links |

The server keeps no version history: the skills have the agent save
`.resustack/history/<id>/<timestamp>.json` before every change, so undo lives
on your machine. Full reference with JSON Schemas: [/docs/mcp](https://resustackapp.com/docs/mcp/).

## Skills

In [`plugins/resustack/skills`](plugins/resustack/skills):
`resustack` (core), `resustack-import`, `resustack-improve`,
`resustack-tailor` (covered / partial / missing per requirement, with a
repeatable score), `resustack-translate`, `resustack-focus-areas`.

## The website

Sign in to see your resumes, preview them, pick a design, download the PDF,
revoke share links and delete. Everything that changes wording happens in your
agent. The Profile page lists the MCP clients you connected and lets you
disconnect them.

---

## Running locally

```bash
git clone https://github.com/koksalkapucuoglu/resume-enhance.git
```

```bash
cd resume-enhance && cp .env.example .env
```

```bash
docker compose up --build
```

The app runs at http://localhost:8000. Tests:

```bash
docker compose exec web python manage.py test resume core mcp_server oauth --parallel 4
```

Try the plugin against your local server:

```bash
RESUSTACK_MCP_URL=http://localhost:8000/mcp claude --plugin-dir plugins/resustack
```

Main variables (see `.env.example`): `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`,
`POSTGRES_*`, `EMAIL_*` (password resets), `GOOGLE_OAUTH_CLIENT_ID` /
`GOOGLE_OAUTH_CLIENT_SECRET` (optional Google sign-in), `SENTRY_DSN`,
`POSTHOG_API_KEY`, `SPONSOR_URL`, `MCP_REGISTRY_AUTH` (all optional).

## Deployment

Production runs on [Dokploy](https://dokploy.com) behind Cloudflare. Every
push to `main` deploys: Dokploy builds the `Dockerfile`, and `entrypoint.sh`
runs `migrate` and `collectstatic` before Gunicorn. Leave Dokploy's Run
Command empty. With Cloudflare's proxy, set Dokploy's domain encryption to
None and Cloudflare SSL to Full.

## Privacy

What ResuStack stores, who processes it and how to delete it:
[resustackapp.com/privacy](https://resustackapp.com/privacy/) (Turkish KVKK
notice: [/gizlilik](https://resustackapp.com/gizlilik/)).

## Architecture

Monolithic Django: the MCP server (`mcp_server/`), an OAuth 2.1 authorization
server for MCP clients (`oauth/`), WeasyPrint rendering from one design
catalogue (`resume/resume_templates.py`), temporary links
(`resume/services/preview_links.py`), and a small website. Guide for
contributors and agents: [`.claude/CLAUDE.md`](.claude/CLAUDE.md); current
state: [`.claude/HANDOFF.md`](.claude/HANDOFF.md).

## License

[MIT](LICENSE)
