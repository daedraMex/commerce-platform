from apps.catalog.models import Section


def ensure_section(store, *, slug="general", name="General"):
    section, _created = Section.objects.get_or_create(
        store=store,
        slug=slug,
        defaults={"name": name, "is_active": True},
    )
    return section
