from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path


def build_urlpatterns():
    """The admin and API routes every host answers, plus local media in DEBUG."""
    patterns = [
        path("admin/", admin.site.urls),
        path("api/<str:version>/", include("config.api_urls")),
    ]

    if (
        settings.DEBUG
        and settings.STORAGES["default"]["BACKEND"] == "django.core.files.storage.FileSystemStorage"
    ):
        patterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

    return patterns


urlpatterns = build_urlpatterns()
