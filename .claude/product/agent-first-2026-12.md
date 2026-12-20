# Agent-first ResuStack (decided 2026-12-20)

## Decision

ResuStack stops running AI and stops trying to sell. It becomes a minimal
renderer behind an MCP server, plus a set of Agent Skills that do the writing
inside the user's own agent. The full previous app is tag `v1-full-app`.

## Why

- Payments: Paddle rejected the live account (resume/CV builders are outside
  its Acceptable Use Policy). Dodo Payments was not applied to; the market for
  paid CV builders looked poor. Sponsorship instead.
- No feedback came from free users of the web app; the owner got real value
  from using ResuStack over MCP from a coding agent.
- Server-side AI (OpenAI + TypeSafe/Jev) was cost without revenue, and the
  user's agent already has their files, history and a stronger model.
- The owner wants a playground for MCP, OAuth and skills work, and a lighter
  server to share with another app.

## What stayed, what went

| Stayed (server) | Moved to skills (user's agent) | Removed |
|---|---|---|
| Resume storage, 14 designs, PDF render | PDF/LinkedIn import, bullet enhance, job-posting score + gap filling, translation, focus areas | Form editor, agentic chat, OpenAI, Jev, import check, guardrail |
| List / preview / design / download / delete on the web | Version history (local `.resustack/history/`) | `ResumeRevision`, JobPosting, Evaluation, job branches |
| MCP: CRUD, rename, delete, links | | Paddle, pricing, quotas, Pro, refunds page |
| Google sign-in, OAuth 2.1 for MCP | | Email verification gate |

## How anonymous use works

1. The agent is configured with `https://resustackapp.com/mcp/public` (no
   OAuth, no token).
2. It calls `list_templates`, then `preview_resume {content, template}` with
   the full resume JSON.
3. The server checks size (≤100 KB) and rate limits (30 previews/hour per IP
   hash, 600/hour site-wide), stores a `PreviewLink(kind=anonymous)` holding
   the snapshot, the design, and a keyed hash of the IP — no account — and
   returns `preview_url`, `embed_url`, `pdf_url`. Only the sha256 of the link
   token is stored.
4. Anyone with the link can view it, switch designs with `?template=` (not
   saved) and download the PDF (30 PDFs/hour per IP) for 60 minutes.
5. Expired rows are deleted on the next link creation, and on access.
6. The skill tells the agent to keep the JSON locally (`.resustack/drafts/`),
   so nothing is lost when the link expires; signing up later lets it
   `create_resume` from that file.

## How signed-in use works

OAuth 2.1 against `/mcp` (DCR → authorize with PKCE → consent → token),
then all tools on the account. Share links last 1–168 hours and are
revocable; preview links last ≤60 minutes. Details: `integrations/mcp.md`.
