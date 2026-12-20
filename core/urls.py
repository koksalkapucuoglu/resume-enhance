"""core URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path, include
from mcp_server.views import mcp_endpoint, mcp_public_endpoint
from oauth import views as oauth_views
from core.views import (
    SignupView,
    ProfileView,
    delete_account,
    disconnect_oauth_client,
    issue_api_token,
    revoke_api_token,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("resume.urls")),
    # The MCP endpoint. One URL, POST only — clients are given exactly this.
    path("mcp", include("mcp_server.urls")),
    # The trailing-slash spelling answers too. APPEND_SLASH only adds slashes,
    # it never strips them, so without this /mcp/ would be a bare 404.
    path("mcp/", mcp_endpoint),
    # No account: list templates and make temporary previews. Separate from
    # /mcp because /mcp must answer 401 to start an OAuth client's sign-in.
    path("mcp/public", mcp_public_endpoint, name="mcp_public"),
    path("mcp/public/", mcp_public_endpoint),
    # OAuth 2.1 for MCP clients (see oauth/views.py for the flow).
    path("oauth/", include("oauth.urls")),
    path(
        ".well-known/oauth-protected-resource",
        oauth_views.protected_resource_metadata,
        name="oauth_protected_resource",
    ),
    path(
        ".well-known/oauth-protected-resource/mcp",
        oauth_views.protected_resource_metadata,
    ),
    path(
        ".well-known/oauth-authorization-server",
        oauth_views.authorization_server_metadata,
        name="oauth_authorization_server",
    ),
    path("accounts/", include("django.contrib.auth.urls")),  # Login, Logout, etc.
    path("accounts/signup/", SignupView.as_view(), name="signup"),  # Signup page
    path("accounts/profile/", ProfileView.as_view(), name="profile"),  # Profile page
    path("accounts/api-token/", issue_api_token, name="issue_api_token"),
    path("accounts/api-token/revoke/", revoke_api_token, name="revoke_api_token"),
    path("accounts/delete/", delete_account, name="delete_account"),
    path(
        "accounts/connected-apps/<int:client_pk>/disconnect/",
        disconnect_oauth_client,
        name="disconnect_oauth_client",
    ),
    # allauth last: ResuStack's own login, signup and logout above answer first
    # on the same paths. What allauth adds is Google (accounts/google/...), the
    # Google sign-up step and connection management (accounts/3rdparty/...).
    path("accounts/", include("allauth.urls")),
]

handler400 = "core.views.bad_request"
handler403 = "core.views.permission_denied"
handler404 = "core.views.page_not_found"
handler500 = "core.views.server_error"
