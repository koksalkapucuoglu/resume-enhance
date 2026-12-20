# ResuStack plugin and skills

Your agent writes the resume; [ResuStack](https://resustackapp.com) stores it
and renders it in 14 designs, as PDFs and temporary share links. ResuStack
runs no AI of its own.

## Install

Claude Code (skills + MCP server):

```
/plugin marketplace add koksalkapucuoglu/resume-enhance
/plugin install resustack@resustack
/mcp        # pick resustack → Authenticate
```

Any agent that supports Agent Skills (opencode, Codex, Cursor, Gemini CLI…):

```
npx skills add koksalkapucuoglu/resume-enhance
```

then add the MCP server `https://resustackapp.com/mcp` (OAuth) or
`https://resustackapp.com/mcp/public` (no account). Details:
https://resustackapp.com/docs/mcp/

Set `RESUSTACK_MCP_URL` to point the Claude Code plugin at another server
(for example `http://localhost:8000/mcp` while developing ResuStack).

## Skills

| Skill | For |
|---|---|
| `resustack` | Connecting, the content schema, local history, preview / share / PDF / delete |
| `resustack-import` | PDF, DOCX, LinkedIn export or notes → resume |
| `resustack-improve` | Better bullets without inventing |
| `resustack-tailor` | Match a job posting: covered / partial / missing, score, gap questions |
| `resustack-translate` | English ⇄ Turkish versions |
| `resustack-focus-areas` | "What I'm working on" from recent work |
