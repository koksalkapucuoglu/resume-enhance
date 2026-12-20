---
name: resustack-focus-areas
description: Use when the user wants the "What I'm working on" (focus areas) section of their ResuStack resume filled or refreshed from the work they have actually been doing, as seen in this agent's conversations, the current repository or their notes.
---

# "What I'm working on" from recent work

Read the `resustack` skill first. The section prints above Education when
`include` is true. The same flow is offered by the server as the
`focus_areas_from_my_work` prompt.

1. Collect the technical work the user has really done, from what you can
   actually see: this conversation, earlier sessions you have access to, the
   repository you are in (commit messages, README), or notes they point to.
   Ask for the period if unclear ("the last three months").
   Do not infer a skill from a single mention.
2. Condense into **3-5 short lines**, one area each: technology, domain, kind
   of problem. Tone example: "Django REST Framework backends for finance and
   education platforms: architecture and query performance".
3. Leave out client names, internal system names and anything that reads as
   confidential; generalise ("a large education platform").
4. Write in the resume's language.
5. Show the lines and **wait for approval**; apply edits.
6. `set_focus_areas {resume_id, items, include: true}` (or `false` to store
   without printing). It changes only this section, so no history copy is
   needed, but mention the previous lines in your reply if there were any.
7. `preview_resume {resume_id}` → `preview_url`.
