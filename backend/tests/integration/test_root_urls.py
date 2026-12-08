from apps.shared.domain.store import RESERVED_ROOT_SEGMENTS

LABEL_ROUTE_NAMES = {"label-redirect", "label-not-found"}


def first_path_segment(pattern):
    """The literal first segment of a root URL pattern, for a path or a regex route."""
    route = pattern.pattern
    text = getattr(route, "_route", None)
    if text is None:
        text = route.regex.pattern
    text = text.removeprefix("^")
    return text.split("/", 1)[0]


def test_every_root_route_starts_with_a_reserved_segment():
    from config import urls

    offenders = []
    for pattern in urls.urlpatterns:
        if getattr(pattern, "name", None) in LABEL_ROUTE_NAMES:
            continue
        segment = first_path_segment(pattern)
        if segment not in RESERVED_ROOT_SEGMENTS:
            offenders.append(f"{segment!r} ({pattern.pattern})")

    assert offenders == [], (
        "Add each new root route's first segment to RESERVED_ROOT_SEGMENTS in "
        "apps/shared/domain/store.py; otherwise a store could take its name and its "
        "label links would never reach the label redirect."
    )
