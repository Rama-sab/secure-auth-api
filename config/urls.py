"""
Top-level URL map.

/api/...           -> our API (accounts/urls.py)
/api/docs/         -> Swagger UI (interactive documentation)
/api/schema/       -> raw OpenAPI schema (YAML)
/django-admin/     -> Django's built-in admin site (to browse users and blacklisted tokens)
"""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("api/", include("accounts.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    # Not at /admin/ so it does not get confused with our /api/admin/ping/ endpoint.
    path("django-admin/", admin.site.urls),
]


# Errors that happen OUTSIDE our DRF views (for example an unknown URL) also return
# JSON in our error format, instead of an HTML page. (Only used when DEBUG=False.)
def json_not_found(request, exception=None):
    return JsonResponse(
        {"error": {"code": "not_found", "message": "This URL does not exist.", "fields": {}}},
        status=404,
    )


def json_server_error(request):
    return JsonResponse(
        {"error": {"code": "server_error", "message": "Something went wrong on our side.", "fields": {}}},
        status=500,
    )


handler404 = json_not_found
handler500 = json_server_error
