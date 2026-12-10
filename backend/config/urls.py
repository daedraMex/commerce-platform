from config.base_urls import build_urlpatterns
from config.label_urls import (
    label_not_found_pattern,
    label_redirect_pattern,
    short_label_redirect_pattern,
)

# Hosts without a label restriction (LABEL_HOST empty) answer labels, the admin and the API.
urlpatterns = build_urlpatterns() + [
    short_label_redirect_pattern(),
    label_redirect_pattern(),
    # Any other root path outside the reserved names is not a label link: it gets the same
    # friendly noindex page.
    label_not_found_pattern(restrict_reserved=True),
]
