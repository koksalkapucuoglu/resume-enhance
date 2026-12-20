---
name: resustack-improve
description: Use when the user wants to improve, rewrite, sharpen, shorten or fix the wording of bullets, a role, projects or the skills list of a resume stored in ResuStack. Rewrites without inventing facts, shows a before/after, saves a local copy, then updates and previews.
---

# Improve resume wording

Read the `resustack` skill first.

## Steps

1. `get_resume {resume_id}`. Ask which part if the user did not say
   (a role, all experience, projects, skills).
2. **Rewrite each bullet**:
   - one achievement per bullet; split bullets that hold two;
   - start with a strong, specific verb (Built, Led, Cut, Migrated, Designed), not "Responsible for" or "Worked on";
   - say what changed because of the work (faster, cheaper, safer, adopted by whom) **only if the user or the source said so**;
   - numbers only when the user gave them. If a number would make it stronger, ask: "Roughly how many requests / users / hours?" Never estimate one yourself;
   - 1-2 lines each; cut filler ("various", "successfully", "in order to");
   - keep the resume's language; keep technology names exactly as written.
3. **Leave alone** what is already good, and return a bullet unchanged when
   you have nothing true to add. Punctuation-only changes are not worth proposing.
4. **Show a before → after list** for every changed bullet, plus the
   questions you need answered. Wait for the user's approval or edits.
5. **Save.** Write the local history copy (`.resustack/history/<id>/<timestamp>.json`),
   then `update_resume` with the **whole** document, changed bullets in place.
6. `preview_resume {resume_id}` → give `preview_url`, and the history file path.

## Skills section

Order by relevance to the roles the person wants, remove duplicates and
spelling variants ("Postgres" / "PostgreSQL"), and do not add a skill that
appears nowhere in their work or their own words.
