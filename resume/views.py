"""
ResuStack's web pages.

The site is deliberately small. The writing happens in the person's own agent
(Claude Code, opencode, Claude...) through the MCP server; the website lists
resumes, previews them, switches their design, downloads PDFs and deletes
them. Public temporary previews (/p/<token>/) serve links made over MCP.
"""

import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import (
    xframe_options_exempt,
    xframe_options_sameorigin,
)
from django.views.decorators.http import require_http_methods

from core.analytics import track
from core.net import ip_hash, over_limit
from core.observability import report_degraded
from resume import resume_templates
from resume.models import PreviewLink, Resume
from resume.services import preview_links, resume_content
from resume.services.pdf_service import PdfGenerationError, resume_pdf_service

logger = logging.getLogger(__name__)

# PDF renders from public links, per address per hour. Rendering is the one
# expensive thing the site does.
PUBLIC_PDF_PER_IP_PER_HOUR = 30


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------


def _mcp_context(request):
    """What the landing page and the docs page say about the MCP server."""
    from mcp_server import registry as mcp_registry
    from mcp_server import tools as _mcp_tools  # noqa: F401  (registers the tools)

    return {
        "mcp_endpoint": request.build_absolute_uri("/mcp"),
        "mcp_public_endpoint": request.build_absolute_uri("/mcp/public"),
        "mcp_tools": mcp_registry.descriptors(),
        "mcp_public_tools": mcp_registry.descriptors(public_only=True),
        "site": request.build_absolute_uri("/").rstrip("/"),
        "repo_url": settings.REPOSITORY_URL,
        "catalog_count": len(resume_templates.catalog()),
    }


def landing_page(request):
    """Landing page. Signed-in visitors go straight to their list."""
    if request.user.is_authenticated:
        return redirect("resume:dashboard")
    return render(
        request,
        "index.html",
        {
            # Drawn from the catalogue, so a new design appears here on its own.
            "catalog": resume_templates.catalog(),
            **_mcp_context(request),
        },
    )


def mcp_docs(request):
    """Human- and agent-readable reference for the MCP server and the skills."""
    return render(request, "docs/mcp.html", _mcp_context(request))


def llms_txt(request):
    """/llms.txt: the same reference as plain text, for agents reading the web."""
    return render(
        request, "docs/llms.txt", _mcp_context(request), content_type="text/plain; charset=utf-8"
    )


def privacy_policy(request):
    """The privacy policy. Public: directories and registries link to it."""
    return render(request, "privacy.html")


def privacy_policy_tr(request):
    """The Turkish policy, written as the KVKK information notice."""
    return render(request, "privacy_tr.html")


def terms_of_service(request):
    return render(
        request,
        "terms.html",
        {"contact_email": settings.CONTACT_EMAIL, "terms_updated": settings.TERMS_UPDATED},
    )


@require_http_methods(["GET", "HEAD"])
def mcp_registry_auth(request):
    """
    Domain proof for the official MCP Registry (com.resustackapp/*).

    The record holds only a public key and comes from the environment.
    Anything that does not look like a proof record is refused, so a private
    key pasted into the wrong variable is never published.
    """
    proof = (getattr(settings, "MCP_REGISTRY_AUTH", "") or "").strip()
    if not proof.startswith("v=MCPv1;"):
        raise Http404("No registry proof configured.")
    return HttpResponse(proof + "\n", content_type="text/plain; charset=utf-8")


# ---------------------------------------------------------------------------
# The signed-in site: list, preview, design, download, delete
# ---------------------------------------------------------------------------


def _owned(request, pk):
    """SECURITY: always scoped to the caller."""
    return get_object_or_404(Resume, pk=pk, user=request.user)


@login_required
def dashboard(request):
    resumes = Resume.objects.filter(user=request.user).order_by("-updated_at")
    return render(
        request,
        "resume/dashboard.html",
        {"resumes": resumes, **_mcp_context(request)},
    )


@login_required
def resume_detail(request, pk):
    resume = _owned(request, pk)
    focus = resume_content.normalize(resume.content)["focus_areas"]
    return render(
        request,
        "resume/detail.html",
        {
            "resume": resume,
            "catalog": resume_templates.catalog(),
            "families": resume_templates.FAMILIES,
            "selected": resume.template_selector,
            "group": "detail",
            "focus_areas": focus,
            "share_links": resume.preview_links.filter(
                kind=PreviewLink.KIND_SHARE, expires_at__gt=timezone.now()
            ),
        },
    )


@login_required
@xframe_options_sameorigin
@require_http_methods(["GET"])
def preview_saved_resume(request, pk):
    """The design itself, for the detail page's iframe."""
    resume = _owned(request, pk)
    return _render_design(
        request, resume.content, resume.template_selector, resume.language
    )


@login_required
@require_http_methods(["POST"])
def set_resume_appearance(request, pk):
    """
    Change how a saved resume looks: its design, and whether the optional
    "What I'm working on" section prints. Never rewrites any wording.
    """
    resume = _owned(request, pk)
    fields = []
    template_key = request.POST.get("template")
    if template_key is not None:
        if template_key not in settings.TEMPLATE_SELECTOR_HTML_MAP:
            return JsonResponse({"error": "Unknown template."}, status=400)
        if template_key != resume.template_selector:
            resume.template_selector = template_key
            fields.append("template_selector")

    include = request.POST.get("focus_areas_include")
    if include is not None:
        content = resume_content.normalize(resume.content)
        content["focus_areas"]["include"] = include in ("on", "true", "1")
        resume.content = content
        fields.append("content")

    if fields:
        resume.save(update_fields=fields + ["updated_at"])

    focus_areas = resume_content.normalize(resume.content)["focus_areas"]
    return JsonResponse(
        {
            "resume_id": resume.pk,
            "template": resume.template_selector,
            "focus_areas_include": focus_areas["include"],
            "focus_areas_count": len(focus_areas["items"]),
        }
    )


@login_required
@require_http_methods(["GET"])
def download_resume_pdf(request, pk):
    resume = _owned(request, pk)
    response = _pdf_response(
        request,
        resume.content,
        resume.template_selector,
        resume.language,
        filename=pdf_filename(resume.owner_name, resume.pk),
        via="dashboard",
    )
    if response is None:
        messages.error(request, "We could not render this PDF right now. Please try again in a minute.")
        return redirect("resume:resume_detail", pk=resume.pk)
    track(request.user, "pdf_downloaded", via="dashboard")
    return response


@login_required
@require_http_methods(["POST"])
def delete_resume(request, pk):
    resume = _owned(request, pk)
    name = resume.display_name
    resume.delete()
    messages.success(request, f"'{name}' has been deleted.")
    return redirect("resume:dashboard")


@login_required
@require_http_methods(["POST"])
def revoke_share_links(request, pk):
    resume = _owned(request, pk)
    count = preview_links.revoke_for_resume(resume)
    messages.success(request, f"{count} link(s) revoked." if count else "No active links.")
    return redirect("resume:resume_detail", pk=resume.pk)


@login_required
@require_http_methods(["POST"])
def toggle_ui_language(request):
    lang = request.POST.get("language", "en")
    lang = lang if lang in ("en", "tr") else "en"
    profile = request.user.profile
    profile.ui_language = lang
    profile.save(update_fields=["ui_language"])
    return redirect(request.POST.get("next") or "resume:dashboard")


@require_http_methods(["GET"])
def signed_download(request, token):
    """
    Serve a PDF to whoever holds a valid one-time link from ``render_pdf``.

    Unauthenticated on purpose: the caller is a browser following a link an
    MCP client produced. The signature is the authorisation, which is why the
    link is short-lived and spent on first use.
    """
    from resume.services import download_links

    try:
        resume_id, user_id = download_links.consume(token)
    except download_links.DownloadLinkError as exc:
        return HttpResponse(str(exc), status=410, content_type="text/plain")

    resume = Resume.objects.filter(pk=resume_id, user_id=user_id).first()
    if not resume:
        return HttpResponse("Resume not found.", status=404, content_type="text/plain")

    response = _pdf_response(
        request,
        resume.content,
        resume.template_selector,
        resume.language,
        filename=pdf_filename(resume.owner_name, resume.pk),
        via="signed_link",
    )
    if response is None:
        return HttpResponse(
            "We could not render this resume right now. Please try again in a minute.",
            status=503,
            content_type="text/plain",
        )
    track(resume.user, "pdf_downloaded", via="link")
    return response


# ---------------------------------------------------------------------------
# Public temporary previews: /p/<token>/
# ---------------------------------------------------------------------------


def _public_link(token):
    link = preview_links.get(token)
    if link is None:
        raise Http404("This preview link has expired or does not exist.")
    return link


def _public_template(request, link):
    """Anonymous previews may try other designs with ?template=; nothing is saved."""
    key = request.GET.get("template")
    if link.kind == PreviewLink.KIND_ANONYMOUS and key in settings.TEMPLATE_SELECTOR_HTML_MAP:
        return key
    return link.template_selector


def _private_headers(response):
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    response["Cache-Control"] = "private, no-store"
    return response


@xframe_options_exempt
@require_http_methods(["GET"])
def public_preview(request, token):
    """
    The page a temporary link opens: the resume, its expiry, a PDF button and,
    for anonymous previews, a design switcher.

    Frameable from anywhere: MCP Apps hosts show it inside their own sandbox,
    and there is nothing on it to click-jack — no account, no write action.
    """
    link = _public_link(token)
    template = _public_template(request, link)
    query = f"?template={template}" if template != link.template_selector else ""
    response = render(
        request,
        "resume/public_preview.html",
        {
            "link": link,
            "token": token,
            "template": template,
            "design": resume_templates.get(template),
            "catalog": resume_templates.catalog() if link.kind == PreviewLink.KIND_ANONYMOUS else [],
            "frame_url": reverse("resume:public_preview_frame", args=[token]) + query,
            "pdf_url": reverse("resume:public_preview_pdf", args=[token]) + query,
            "minutes_left": max(1, int((link.expires_at - timezone.now()).total_seconds() // 60)),
        },
    )
    return _private_headers(response)


@xframe_options_exempt
@require_http_methods(["GET"])
def public_preview_frame(request, token):
    """The design alone, for the preview page's iframe and for embedding."""
    link = _public_link(token)
    response = _render_design(
        request, link.content, _public_template(request, link), link.language
    )
    # The MCP Apps view fetches this from its sandbox origin to draw it inline.
    # No cookies are involved: the token in the path is the whole permission.
    response["Access-Control-Allow-Origin"] = "*"
    return _private_headers(response)


@require_http_methods(["GET"])
def public_preview_pdf(request, token):
    link = _public_link(token)
    if over_limit(f"public_pdf_{ip_hash(request)}", PUBLIC_PDF_PER_IP_PER_HOUR, 3600):
        return HttpResponse(
            "Too many PDF downloads from this address in the last hour. Try again later.",
            status=429,
            content_type="text/plain",
        )
    response = _pdf_response(
        request,
        link.content,
        _public_template(request, link),
        link.language,
        filename=pdf_filename(link.owner_name, "preview"),
        via=f"public_{link.kind}",
    )
    if response is None:
        return HttpResponse(
            "We could not render this resume right now. Please try again in a minute.",
            status=503,
            content_type="text/plain",
        )
    return _private_headers(response)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _render_design(request, content, template_key, language):
    context = resume_content.build_context(content)
    design = resume_templates.get(template_key)
    with resume_templates.rendering_language(language):
        return render(
            request,
            design.template_file,
            resume_templates.design_context(design.key, context, language),
        )


def _pdf_response(request, content, template_key, language, filename, via):
    """A PDF attachment, or None when the renderer failed (already reported)."""
    try:
        pdf_bytes = resume_pdf_service.generate_resume_pdf(
            resume_data=resume_content.build_context(content),
            template_selector=template_key,
            request=request,
            language=language,
        )
    except PdfGenerationError as exc:
        logger.error("PDF render failed (%s): %s", via, type(exc).__name__)
        report_degraded("pdf_render_failed", via=via, template=template_key)
        return None
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def pdf_filename(owner_name, suffix):
    """An ASCII filename; Content-Disposition cannot carry Turkish characters."""
    raw_name = owner_name or "resume"
    tr_map = str.maketrans("şıöüğçŞİÖÜĞÇ", "siougcSIOUGC")
    safe = raw_name.translate(tr_map)
    safe = "".join(c if c.isascii() and (c.isalnum() or c in "-_. ") else "_" for c in safe)
    return safe.replace(" ", "_") + f"_{suffix}.pdf"
