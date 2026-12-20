---
name: resustack-import
description: Use when the user wants to bring an existing resume or profile into ResuStack, from a PDF, DOCX, LinkedIn "Save to PDF" export, a web page, pasted text or rough notes. Reads the source locally, maps it to the ResuStack schema, checks contact details verbatim, flags anything the source does not support, then saves and previews it.
---

# Import a resume into ResuStack

Read the `resustack` skill first (endpoint, schema, rules).

## Steps

1. **Read the source yourself.** Open the file the user names with your own
   tools (PDF/DOCX text extraction, or ask them to paste the text). ResuStack
   never receives the file, only the JSON you build.
2. **Reconstruct reading order.** Two-column PDFs often interleave columns;
   put each role's title, company, dates and bullets back together.
   LinkedIn exports list "Experience", "Education", "Skills" in a fixed order;
   ignore page headers like "Page 1 of 3".
3. **Map to the schema** (`resustack/references/content-schema.md`):
   - one bullet per achievement; split run-on paragraphs at sentence or topic boundaries;
   - dates to `YYYY-MM` (experience) and integer years (education); `"Present"` → `end_date: null, current_role: true`;
   - links to full `https://` URLs.
4. **Check before saving.**
   - **Contact details verbatim**: email, phone, GitHub and LinkedIn must appear character for character in the source. If not, leave the field empty and say so.
   - **Every other value** must be supported by the source. Do not "improve" while importing: no new numbers, no merged roles, no added skills.
   - List what had no field (summary, certificates, languages, hobbies, photo) and ask whether to fold any of it in.
5. **Show a short summary** (name, number of roles, schools, skills, anything
   flagged) and ask for a title and a design if the user has a preference
   (`list_templates`; default `faangpath-simple`).
6. **Save.** Account: `create_resume {title, content, template, language}`.
   No account: `preview_resume {content, template}` and save the JSON to
   `.resustack/drafts/`.
7. **Preview.** `preview_resume {resume_id}` and give the user `preview_url`.
   Ask them to check names, dates and contact details on the page.

## Language

Keep the resume in the language of the source and pass `language` (`en` or
`tr`). For another language, finish the import first, then use
`resustack-translate`.
