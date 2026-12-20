from django.urls import path

from . import views

app_name = "resume"

urlpatterns = [
    path("", views.landing_page, name="index"),
    path("docs/mcp/", views.mcp_docs, name="mcp_docs"),
    path("llms.txt", views.llms_txt, name="llms_txt"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("resume/<int:pk>/", views.resume_detail, name="resume_detail"),
    path("resume/<int:pk>/preview/", views.preview_saved_resume, name="preview_saved_resume"),
    path("resume/<int:pk>/appearance/", views.set_resume_appearance, name="set_resume_appearance"),
    path("resume/<int:pk>/download/", views.download_resume_pdf, name="download_resume_pdf"),
    path("resume/<int:pk>/delete/", views.delete_resume, name="delete_resume"),
    path("resume/<int:pk>/links/revoke/", views.revoke_share_links, name="revoke_share_links"),
    path("settings/language/", views.toggle_ui_language, name="toggle_ui_language"),
    # Short, unguessable paths: followed by a browser with no session.
    path("d/<str:token>/", views.signed_download, name="signed_download"),
    path("p/<str:token>/", views.public_preview, name="public_preview"),
    path("p/<str:token>/view/", views.public_preview_frame, name="public_preview_frame"),
    path("p/<str:token>/pdf/", views.public_preview_pdf, name="public_preview_pdf"),
    path("privacy/", views.privacy_policy, name="privacy"),
    path("gizlilik/", views.privacy_policy_tr, name="privacy_tr"),
    path("terms/", views.terms_of_service, name="terms"),
    # Domain proof for publishing as com.resustackapp/* in the MCP Registry.
    path(".well-known/mcp-registry-auth", views.mcp_registry_auth, name="mcp_registry_auth"),
]
