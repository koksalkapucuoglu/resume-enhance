# ResuStack content schema

The `content` argument of `create_resume`, `update_resume` and
`preview_resume`. The authoritative JSON Schema is in each tool's
`inputSchema` (`tools/list`); this page is the same thing with guidance.

```json
{
  "user_info": {
    "full_name": "Jane Doe",
    "email": "jane@example.com",
    "phone": "+90 555 000 00 00",
    "github": "https://github.com/janedoe",
    "linkedin": "https://linkedin.com/in/janedoe",
    "skills": ["Python", "Django", "PostgreSQL", "Docker"]
  },
  "experience": [
    {
      "title": "Senior Backend Engineer",
      "company": "Acme",
      "location": "Istanbul",
      "start_date": "2022-03",
      "end_date": null,
      "current_role": true,
      "description": [
        "Designed the billing API that handles 2M requests a day",
        "Cut p95 latency from 800 ms to 120 ms by moving reports to read replicas"
      ]
    }
  ],
  "education": [
    {
      "school": "Middle East Technical University",
      "degree": "BSc",
      "field_of_study": "Computer Engineering",
      "start_year": 2016,
      "end_year": 2020
    }
  ],
  "projects_and_publications": [
    {
      "name": "resustack",
      "description": "Open-source resume renderer with an MCP server",
      "link": "https://github.com/koksalkapucuoglu/resume-enhance"
    }
  ],
  "focus_areas": {
    "include": true,
    "items": ["Django backends for fintech: API design and query performance"]
  }
}
```

## Field notes

- **Dates**: experience uses `YYYY-MM` strings; education uses integer years.
  A current job has `end_date: null` and `current_role: true`.
- **Bullets**: `experience[].description` is an array, one achievement per
  item, no leading "•" or "-". Projects take one `description` string.
- **Order**: most recent first in `experience` and `education`.
- **Links**: full URLs with `https://`.
- **Skills**: short names, no proficiency bars or percentages.
- **focus_areas**: 3-5 short lines; stored even when `include` is false.
- **Unknown keys** (summary, certificates, languages, references, photo) are
  dropped. Fold what matters into existing sections, e.g. a certificate as a
  project or a bullet, and tell the user what had no place.
- **Language**: pass `language: "en"` or `"tr"` to the tool. It sets headings
  ("Experience" / "Deneyim") and month names; write the content in that language.

## Designs

Call `list_templates` for the current list. `ats_safe: true` designs are
single column and parse best in applicant tracking systems; suggest one of
those when the user is applying through job portals.
