---
name: resustack
description: Use when the user wants to create, view, change, rename, preview, download, share or delete a resume (CV) with ResuStack, or mentions ResuStack. Covers connecting to the ResuStack MCP server, the resume JSON format, local version history before every change, and the preview/share/PDF links. Start here before the other resustack-* skills.
---

# ResuStack

ResuStack is an MCP server that **stores and renders** resumes. It runs no AI.
You (the agent) do all the writing; ResuStack turns the JSON you send into one
of its designs and gives back links.

## 1. Pick the endpoint

| Situation | Endpoint | Tools |
|---|---|---|
| The user has (or wants) a ResuStack account | `https://resustackapp.com/mcp` (OAuth sign-in, or `Authorization: Bearer <API token>`) | all |
| No account, just a quick preview | `https://resustackapp.com/mcp/public` | `list_templates`, `preview_resume` |

If the `resustack` tools are missing, tell the user how to connect (see
`https://resustackapp.com/docs/mcp/`). If a tool answers "needs a ResuStack
account", the user is on the public endpoint: offer to preview without saving,
or to connect the authenticated one.

## 2. The content format

Every resume is one JSON object. Read `references/content-schema.md` before
writing one. The short version:

- `user_info`: `full_name`, `email`, `phone`, `github`, `linkedin`, `skills` (array of strings).
- `experience[]`: `title`, `company`, `location`, `start_date` / `end_date` as `YYYY-MM` (`end_date: null` + `current_role: true` while still there), `description` = **array of bullets**, one achievement each.
- `education[]`: `school`, `degree`, `field_of_study`, `start_year`, `end_year` (integers).
- `projects_and_publications[]`: `name`, `description`, `link`.
- `focus_areas`: `{"include": bool, "items": [str]}`, the optional "What I'm working on" section.
- Unknown keys are dropped. Language (`en` or `tr`) is a separate argument and sets the section headings.

## 3. Rules that always apply

1. **Never invent.** No employer, date, number, skill, degree or link the user did not give you or that is not in their source file. If something would help but is missing, ask.
2. **Keep a local history.** The server keeps no versions. Before every `update_resume` or `delete_resume`:
   - call `get_resume`;
   - write its `content` (plus `title`, `template`, `language`) to `.resustack/history/<resume_id>/<UTC timestamp, e.g. 20261220T181500Z>.json` in the current working folder (create the folders);
   - mention the file path in your reply.
   To undo, read the file the user picks and send it back with `update_resume`.
3. **update_resume replaces.** Send the whole document, not just the changed section. To rename only, send `title` alone.
4. **Deleting is permanent.** Confirm with the user by name and id, save the local copy, then call `delete_resume`.
5. **Show the result.** After a change, call `preview_resume` with the `resume_id` and give the user `preview_url`.
6. **Links are public.** `preview_url` and `share_resume` links can be opened by anyone who has them until they expire. Say so when you share one.

## 4. Common requests

| User says | Do |
|---|---|
| "show my resumes" | `list_resumes` |
| "show me resume 12" | `preview_resume {resume_id: 12}` → give `preview_url` |
| "rename it to Backend 2027" | save local copy → `update_resume {resume_id, title}` |
| "use a more classic design" | `list_templates`, suggest 2-3 keys with one line each, then `set_template` |
| "give me the PDF" | `render_pdf` → `download_url` (works once, 10 minutes). Or `preview_resume` → `pdf_url`. |
| "send it to a recruiter for 3 days" | `share_resume {resume_id, hours: 72}` → `preview_url` |
| "stop sharing" | `unshare_resume` |
| "delete the old one" | confirm → local copy → `delete_resume` |
| "undo my last change" | list files in `.resustack/history/<id>/`, confirm which, `update_resume` with it |

For bigger jobs use the matching skill:
`resustack-import` (from a PDF, DOCX, LinkedIn export or notes),
`resustack-improve` (better bullets),
`resustack-tailor` (match a job posting),
`resustack-translate` (English ⇄ Turkish version),
`resustack-focus-areas` ("What I'm working on" from recent work).

## 5. Without an account

On the public endpoint nothing is saved. Build the JSON, call
`preview_resume {content, template}` and give the user the link (60 minutes).
Save the JSON to `.resustack/drafts/<name>.json` so it is not lost, and tell
the user they can sign up later and create it with `create_resume`.
