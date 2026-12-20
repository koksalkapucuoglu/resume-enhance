---
name: resustack-translate
description: Use when the user wants their ResuStack resume in another language (English or Turkish), as a separate language version or translated in place. Translates faithfully, keeps names, technologies and numbers unchanged, and saves with the right language so headings and month names follow.
---

# Translate a resume

Read the `resustack` skill first. ResuStack prints headings and month names
in `en` or `tr`.

1. `get_resume {resume_id}`. Ask: **new version** (recommended, keeps the
   original) or **in place**.
2. Translate every bullet, title, degree and field of study:
   - faithful, not embellished; same number of bullets;
   - keep unchanged: personal and company names, product and technology names
     (Django, Kubernetes), URLs, emails, numbers, dates;
   - job titles: use the common term in the target market ("Yazılım Mühendisi"
     / "Software Engineer"); keep an English title in a Turkish resume if the
     user prefers, which is common in tech;
   - degrees: "Lisans" ⇄ "BSc", "Yüksek Lisans" ⇄ "MSc".
3. Show a few representative lines for a quick check.
4. Save:
   - new version: `create_resume {title: "<title> (TR)" or "(EN)", content, template: same, language}`;
   - in place: local history copy, then `update_resume {resume_id, content, language}`.
5. `preview_resume` → `preview_url`.
