from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path

from apps.catalog.labels import label_not_found, label_redirect

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/<str:version>/", include("config.api_urls")),
]

if (
    settings.DEBUG
    and settings.STORAGES["default"]["BACKEND"] == "django.core.files.storage.FileSystemStorage"
):
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Frozen label links (ADR-0035) live at the root, not under the versioned API.
# Reserved prefixes keep the route from swallowing media, static files, the admin or the API.
# The store segment is matched in any case and a trailing slash is accepted, so a label link
# that a QR encoder uppercased or a browser completed still reaches its store.
LABEL_RESERVED_PREFIXES = r"(?!(?:media|static|admin|api)(?:/|$))"

urlpatterns += [
    re_path(
        rf"^{LABEL_RESERVED_PREFIXES}"
        r"(?P<store_slug>[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)/(?P<sku>[^/]+)/?$",
        label_redirect,
        name="label-redirect",
    ),
    # Any other root path is not a label link: it gets the same friendly noindex page.
    re_path(rf"^{LABEL_RESERVED_PREFIXES}", label_not_found, name="label-not-found"),
]
