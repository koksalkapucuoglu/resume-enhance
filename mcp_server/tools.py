"""
The tools ResuStack exposes over MCP.

ResuStack runs no AI. The person's own agent does the writing — importing a
PDF, improving bullets, measuring against a job posting, translating — guided
by the ResuStack skills; these tools store the result, render it, and hand out
links. Handlers take `user` and `request` as keyword arguments and return
`(text, data)`. Raise `ToolError` for anything the caller's model could fix.

Properties that hold across the surface:

  * **Every change returns a `preview_url`.** Edit in the agent, look in the
    browser.
  * **No history on the server.** Before `update_resume` or `delete_resume`
    the agent saves the current version locally (the skill says where), so
    undo lives on the person's machine, not in our database.
  * **Public tools run without an account** on /mcp/public (`user` is None).
    They store nothing but a temporary snapshot that expires within the hour.
"""

from django.conf import settings
from django.urls import reverse

from core.analytics import track
from core.net import ip_hash
from resume import resume_templates
from resume.models import PreviewLink, Resume
from resume.services import download_links, preview_links, resume_content

from .registry import ToolError, tool

# The shape a resume is stored in.
CONTENT_SCHEMA = resume_content.CONTENT_SCHEMA

RESUME_ID_SCHEMA = {"type": "integer", "description": "Resume id, from list_resumes."}

# The MCP Apps view that shows a preview link inline (see mcp_server/apps.py).
PREVIEW_UI_URI = "ui://resustack/preview"
PREVIEW_UI_META = {"ui": {"resourceUri": PREVIEW_UI_URI}, "ui/resourceUri": PREVIEW_UI_URI}

# Most resumes one account may hold. Not a plan limit — a guard against
# scripts filling the database.
MAX_RESUMES_PER_ACCOUNT = 100


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def _absolute(request, path):
    """Tool results are read outside the browser, so URLs must be absolute."""
    if request is not None:
        return request.build_absolute_uri(path)
    return path


def _web_url(resume, request):
    """The resume's page on the website (needs the person to be signed in)."""
    return _absolute(request, reverse("resume:resume_detail", args=[resume.pk]))


def _require_user(user):
    if user is None:
        raise ToolError(
            "This needs a ResuStack account. Connect the authenticated endpoint "
            "(/mcp, sign in with OAuth), or use preview_resume with content to "
            "preview without an account."
        )


def _owned(user, resume_id):
    """Fetch a resume, scoped to its owner — an id is guessable, a token is not a licence."""
    _require_user(user)
    try:
        resume_id = int(resume_id)
    except (TypeError, ValueError):
        raise ToolError("`resume_id` must be a number.")
    resume = Resume.objects.filter(pk=resume_id, user=user).first()
    if resume is None:
        raise ToolError(f"No resume {resume_id} on this account. Call list_resumes.")
    return resume


def _validated_template(value):
    if value not in settings.TEMPLATE_SELECTOR_HTML_MAP:
        known = ", ".join(sorted(settings.TEMPLATE_SELECTOR_HTML_MAP))
        raise ToolError(f"Unknown template '{value}'. Available: {known}.")
    return value


def _validated_content(content):
    if not isinstance(content, dict):
        raise ToolError("`content` must be an object matching the content schema.")
    return resume_content.normalize(content)


def _summarise(resume, request=None):
    return {
        "id": resume.pk,
        "title": resume.display_name,
        "language": resume.language,
        "template": resume.template_selector,
        "updated_at": resume.updated_at.isoformat(),
        "web_url": _web_url(resume, request),
    }


def _link_data(token, link, request):
    data = preview_links.urls(token, request)
    data["expires_at"] = link.expires_at.isoformat()
    data["kind"] = link.kind
    data["template"] = link.template_selector
    return data


# --------------------------------------------------------------------------
# Public: no account needed
# --------------------------------------------------------------------------


@tool(
    name="list_templates",
    description=(
        "List the designs a resume can be rendered with: key, name, one-line "
        "description, layout and whether it is ATS-safe (single column). Use a "
        "key with create_resume, set_template or preview_resume."
    ),
    input_schema={"type": "object", "additionalProperties": False},
    public=True,
)
def list_templates(user=None, request=None):
    templates = [
        {
            "key": design.key,
            "name": design.name,
            "description": design.description,
            "layout": design.layout,
            "ats_safe": design.ats_safe,
        }
        for design in resume_templates.catalog()
    ]
    names = ", ".join(t["key"] for t in templates)
    return f"{len(templates)} templates: {names}.", {"templates": templates}


@tool(
    name="preview_resume",
    description=(
        "Render a resume and get a temporary link to see it (and download the "
        "PDF) in a browser. Pass `content` to preview JSON you have not saved — "
        "this works without an account — or `resume_id` to preview a saved "
        "resume (account needed). The link is public to whoever has it and "
        "expires after `minutes` (default 60, max 60). Nothing is saved to the "
        "account. Give the user preview_url; pdf_url downloads the PDF."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "content": CONTENT_SCHEMA,
            "resume_id": RESUME_ID_SCHEMA,
            "template": {
                "type": "string",
                "description": "Template key from list_templates. Defaults to the resume's own, or faangpath-simple.",
            },
            "language": {
                "type": "string",
                "enum": ["en", "tr"],
                "description": "Language the resume is written in (section headings follow it).",
            },
            "minutes": {"type": "integer", "minimum": 5, "maximum": 60},
        },
        "additionalProperties": False,
    },
    public=True,
    meta=PREVIEW_UI_META,
)
def preview_resume(
    user=None, request=None, content=None, resume_id=None, template=None, language=None, minutes=60
):
    try:
        minutes = max(5, min(60, int(minutes or 60)))
    except (TypeError, ValueError):
        raise ToolError("`minutes` must be a number between 5 and 60.")
    if template:
        _validated_template(template)

    try:
        if resume_id is not None:
            resume = _owned(user, resume_id)
            token, link = preview_links.create(
                kind=PreviewLink.KIND_PREVIEW,
                content=content if content is not None else resume.content,
                template=template or resume.template_selector,
                language=language or resume.language,
                title=resume.display_name,
                user=user,
                resume=resume,
                minutes=minutes,
            )
        elif content is not None:
            kind = PreviewLink.KIND_PREVIEW if user else PreviewLink.KIND_ANONYMOUS
            token, link = preview_links.create(
                kind=kind,
                content=content,
                template=template,
                language=language,
                user=user,
                minutes=minutes,
                ip_hash=ip_hash(request) if request is not None and user is None else "",
            )
        else:
            raise ToolError("Pass `content` (resume JSON) or `resume_id`.")
    except preview_links.PreviewLinkError as exc:
        raise ToolError(str(exc))

    if user is not None:
        track(user, "preview_created", kind=link.kind)
    data = _link_data(token, link, request)
    return (
        f"Preview ready for {minutes} minutes: {data['preview_url']} "
        f"(PDF: {data['pdf_url']}).",
        data,
    )


# --------------------------------------------------------------------------
# Reading (account)
# --------------------------------------------------------------------------


@tool(
    name="list_resumes",
    description=(
        "List the resumes on this account: id, title, language, template and "
        "when each was last changed. Start here — every other tool takes an id."
    ),
    input_schema={"type": "object", "additionalProperties": False},
)
def list_resumes(user, request=None):
    _require_user(user)
    resumes = user.resumes.order_by("-updated_at")
    data = {"resumes": [_summarise(r, request) for r in resumes]}
    if not data["resumes"]:
        return "This account has no resumes yet. Use create_resume.", data
    listed = ", ".join(f"{r['title']} (id {r['id']})" for r in data["resumes"][:10])
    more = "" if len(data["resumes"]) <= 10 else f", and {len(data['resumes']) - 10} more"
    return f"{len(data['resumes'])} resumes: {listed}{more}.", data


@tool(
    name="get_resume",
    description=(
        "The full stored content of one resume (JSON in the content schema). "
        "Read this before update_resume, which replaces the content rather than "
        "merging, and save it locally first as the skill describes."
    ),
    input_schema={
        "type": "object",
        "properties": {"resume_id": RESUME_ID_SCHEMA},
        "required": ["resume_id"],
        "additionalProperties": False,
    },
)
def get_resume(user, resume_id, request=None):
    resume = _owned(user, resume_id)
    data = _summarise(resume, request)
    data["content"] = resume.content
    return f"'{resume.display_name}' as stored.", data


# --------------------------------------------------------------------------
# Writing (account)
# --------------------------------------------------------------------------


@tool(
    name="create_resume",
    description=(
        "Save a new resume from structured content. You do the writing: turn "
        "what the user gives you (a PDF, notes, a conversation) into the content "
        "schema. Returns the new id and web_url."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "What to call it in the user's list."},
            "content": CONTENT_SCHEMA,
            "template": {"type": "string", "description": "Template key from list_templates. Optional."},
            "language": {
                "type": "string",
                "enum": ["en", "tr"],
                "description": "The language the resume is written in.",
            },
        },
        "required": ["title", "content"],
        "additionalProperties": False,
    },
    read_only=False,
)
def create_resume(user, title, content, template=None, language=None, request=None):
    _require_user(user)
    if user.resumes.count() >= MAX_RESUMES_PER_ACCOUNT:
        raise ToolError(
            f"This account holds {MAX_RESUMES_PER_ACCOUNT} resumes. Delete some first."
        )
    resume = Resume(
        user=user,
        title=(title or "").strip()[:255] or "My Resume",
        content=_validated_content(content),
        template_selector=_validated_template(template) if template else resume_templates.DEFAULT_TEMPLATE_KEY,
        language=Resume.normalize_language(language or content.get("language"), "en"),
    )
    resume.save()
    track(user, "resume_created", via="mcp")
    data = _summarise(resume, request)
    return f"Created '{resume.display_name}' (id {resume.pk}).", data


@tool(
    name="update_resume",
    description=(
        "Change a resume: replace its content, rename it, or both. `content` is "
        "a replace, not a merge — get_resume first and send the whole document "
        "back, or sections you leave out are gone. The server keeps no history: "
        "save the current version locally before calling this. To only rename, "
        "send `title` alone."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "resume_id": RESUME_ID_SCHEMA,
            "content": CONTENT_SCHEMA,
            "title": {"type": "string", "description": "New name. Optional."},
            "language": {"type": "string", "enum": ["en", "tr"]},
        },
        "required": ["resume_id"],
        "additionalProperties": False,
    },
    read_only=False,
)
def update_resume(user, resume_id, content=None, title=None, language=None, request=None):
    resume = _owned(user, resume_id)
    if content is None and not title and not language:
        raise ToolError("Nothing to change: send content, title or language.")
    fields = ["updated_at"]
    if content is not None:
        resume.content = _validated_content(content)
        resume.sync_language_from_content()
        fields += ["content", "language"]
    if title:
        resume.title = title.strip()[:255]
        fields.append("title")
    if language:
        resume.language = Resume.normalize_language(language, resume.language)
        fields.append("language")
    resume.save(update_fields=sorted(set(fields)))
    data = _summarise(resume, request)
    return f"Updated '{resume.display_name}'.", data


@tool(
    name="delete_resume",
    description=(
        "Delete a resume permanently, with its share links. There is no undo on "
        "the server: confirm with the user and save get_resume's output locally "
        "first, as the skill describes."
    ),
    input_schema={
        "type": "object",
        "properties": {"resume_id": RESUME_ID_SCHEMA},
        "required": ["resume_id"],
        "additionalProperties": False,
    },
    read_only=False,
    destructive=True,
)
def delete_resume(user, resume_id, request=None):
    resume = _owned(user, resume_id)
    name, pk = resume.display_name, resume.pk
    resume.delete()
    track(user, "resume_deleted", via="mcp")
    return f"Deleted '{name}' (id {pk}).", {"deleted": True, "id": pk, "title": name}


@tool(
    name="set_template",
    description="Change which design a saved resume renders with. Content is untouched.",
    input_schema={
        "type": "object",
        "properties": {
            "resume_id": RESUME_ID_SCHEMA,
            "template": {"type": "string", "description": "Template key from list_templates."},
        },
        "required": ["resume_id", "template"],
        "additionalProperties": False,
    },
    read_only=False,
    idempotent=True,
)
def set_template(user, resume_id, template, request=None):
    resume = _owned(user, resume_id)
    template = _validated_template(template)
    if resume.template_selector != template:
        resume.template_selector = template
        resume.save(update_fields=["template_selector", "updated_at"])
    data = _summarise(resume, request)
    return f"'{resume.display_name}' renders with {template}.", data


FOCUS_AREAS_MAX_ITEMS = 8
FOCUS_AREAS_MAX_LENGTH = 200


@tool(
    name="set_focus_areas",
    description=(
        "Set the \"What I'm working on\" section: short lines on what the "
        "person is working on now, printed above Education when include is "
        "true. Changes only this section, so there is no need to get_resume "
        "first. Write the lines from work the user really did, leave out client "
        "and internal system names, and get the user's approval BEFORE calling."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "resume_id": RESUME_ID_SCHEMA,
            "items": {
                "type": "array",
                "items": {"type": "string", "maxLength": FOCUS_AREAS_MAX_LENGTH},
                "maxItems": FOCUS_AREAS_MAX_ITEMS,
                "description": "One area per line, 3-5 is usual.",
            },
            "include": {
                "type": "boolean",
                "description": "Print the section. false stores the lines without showing them. Defaults to true.",
            },
        },
        "required": ["resume_id", "items"],
        "additionalProperties": False,
    },
    read_only=False,
    idempotent=True,
)
def set_focus_areas(user, resume_id, items, include=True, request=None):
    resume = _owned(user, resume_id)
    if not isinstance(items, list) or not all(isinstance(i, str) for i in items):
        raise ToolError("`items` must be a list of strings, one area per line.")
    if len(items) > FOCUS_AREAS_MAX_ITEMS:
        raise ToolError(f"At most {FOCUS_AREAS_MAX_ITEMS} lines; this section is a summary.")
    if any(len(i) > FOCUS_AREAS_MAX_LENGTH for i in items):
        raise ToolError(f"Keep each line under {FOCUS_AREAS_MAX_LENGTH} characters.")

    # Merge, not replace: only this section is written, so a model that never
    # read the resume cannot wipe the rest of it.
    content = resume_content.normalize(resume.content)
    content["focus_areas"] = resume_content.normalize_focus_areas(
        {"include": bool(include), "items": items}
    )
    resume.content = content
    resume.save(update_fields=["content", "updated_at"])

    data = _summarise(resume, request)
    data["focus_areas"] = content["focus_areas"]
    shown = "printed above Education" if content["focus_areas"]["include"] else "stored but not printed"
    return (
        f"Saved {len(content['focus_areas']['items'])} lines to '{resume.display_name}' ({shown}).",
        data,
    )


# --------------------------------------------------------------------------
# Links (account)
# --------------------------------------------------------------------------


@tool(
    name="render_pdf",
    description=(
        "Get a link that downloads a saved resume as a PDF. The link works once "
        "and expires in minutes, so hand it over right away."
    ),
    input_schema={
        "type": "object",
        "properties": {"resume_id": RESUME_ID_SCHEMA},
        "required": ["resume_id"],
        "additionalProperties": False,
    },
)
def render_pdf(user, resume_id, request=None):
    resume = _owned(user, resume_id)
    token = download_links.sign(resume)
    url = _absolute(request, reverse("resume:signed_download", args=[token]))
    minutes = download_links.max_age() // 60
    data = {
        "download_url": url,
        "expires_in_seconds": download_links.max_age(),
        "single_use": True,
    }
    return f"Download '{resume.display_name}': {url} — good for {minutes} minutes and one download.", data


@tool(
    name="share_resume",
    description=(
        "Make a temporary public link to a saved resume, to send to someone "
        "(a recruiter, a friend). Anyone with the link can view it and download "
        "the PDF until it expires (`hours`, default 24, max 168). It shows the "
        "resume as it is now; later edits are not reflected. Revoke with "
        "unshare_resume."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "resume_id": RESUME_ID_SCHEMA,
            "hours": {"type": "integer", "minimum": 1, "maximum": preview_links.SHARE_MAX_HOURS},
        },
        "required": ["resume_id"],
        "additionalProperties": False,
    },
    read_only=False,
    meta=PREVIEW_UI_META,
)
def share_resume(user, resume_id, hours=preview_links.SHARE_DEFAULT_HOURS, request=None):
    resume = _owned(user, resume_id)
    try:
        hours = max(1, min(preview_links.SHARE_MAX_HOURS, int(hours)))
    except (TypeError, ValueError):
        raise ToolError("`hours` must be a number between 1 and 168.")
    try:
        token, link = preview_links.for_resume(
            resume, kind=PreviewLink.KIND_SHARE, minutes=hours * 60, user=user
        )
    except preview_links.PreviewLinkError as exc:
        raise ToolError(str(exc))
    track(user, "preview_created", kind=link.kind)
    data = _link_data(token, link, request)
    return f"Share link for '{resume.display_name}', valid {hours} hours: {data['preview_url']}", data


@tool(
    name="unshare_resume",
    description="Revoke every share and preview link of a saved resume, immediately.",
    input_schema={
        "type": "object",
        "properties": {"resume_id": RESUME_ID_SCHEMA},
        "required": ["resume_id"],
        "additionalProperties": False,
    },
    read_only=False,
    idempotent=True,
)
def unshare_resume(user, resume_id, request=None):
    resume = _owned(user, resume_id)
    count = preview_links.revoke_for_resume(resume)
    return f"Revoked {count} link(s) for '{resume.display_name}'.", {"revoked": count}
