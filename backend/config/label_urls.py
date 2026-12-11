import re

from django.urls import re_path

from apps.catalog.labels import label_not_found, label_redirect, short_label_redirect
from apps.shared.domain.store import RESERVED_ROOT_SEGMENTS


def _reserved_root_prefixes():
    """A negative lookahead for the platform's root paths, built from the one list."""
    names = "|".join(re.escape(segment) for segment in sorted(RESERVED_ROOT_SEGMENTS))
    return rf"(?!(?i:{names})(?:/|$))"


# Frozen label links (ADR-0035) live at the root, not under the versioned API.
# The store segment is matched in any case and a trailing slash is accepted, so a label link
# that a QR encoder uppercased or a browser completed still reaches its store.
LABEL_RESERVED_PREFIXES = _reserved_root_prefixes()


def label_redirect_pattern():
    return re_path(
        rf"^{LABEL_RESERVED_PREFIXES}"
        r"(?P<store_slug>[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)/(?P<sku>[^/]+)/?$",
        label_redirect,
        name="label-redirect",
    )


def short_label_redirect_pattern():
    # The printed QR holds the whole link uppercased, so the route prefix accepts either
    # case too; the view resolves the code itself ignoring case. A character class keeps
    # the pattern reversible for Django's admin URL reversing.
    return re_path(
        r"^[cC]/(?P<code>[^/]+)/?$",
        short_label_redirect,
        name="label-short-redirect",
    )


def label_not_found_pattern(*, restrict_reserved):
    prefix = rf"^{LABEL_RESERVED_PREFIXES}" if restrict_reserved else r"^"
    return re_path(prefix, label_not_found, name="label-not-found")


# On the label host every path that is not a label link gets the friendly page, with no
# admin, API or media routes behind it. Collected static files never reach this URLconf:
# WhiteNoise serves them from the app on every host.
urlpatterns = [
    short_label_redirect_pattern(),
    label_redirect_pattern(),
    label_not_found_pattern(restrict_reserved=False),
]
