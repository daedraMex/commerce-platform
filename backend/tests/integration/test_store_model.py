import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.stores.models import ACCENT_COLOR_DEFAULT, STORE_TIMEZONE_DEFAULT, Store

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("slug", ["admin", "api", "media", "static", "Admin", "API", "MEDIA"])
def test_full_clean_rejects_a_reserved_root_name_as_a_store_slug(slug):
    store = Store(slug=slug, name="Reserved")

    with pytest.raises(ValidationError) as error:
        store.full_clean()

    codes = [message.code for message in error.value.error_dict["slug"]]
    assert "reserved_store_slug" in codes


@pytest.mark.parametrize("slug", ["anime", "kawaii", "llaveros", "home"])
def test_full_clean_accepts_an_ordinary_store_slug(slug):
    Store(slug=slug, name="Shop").full_clean()


@pytest.mark.parametrize("domain", ["Home.Example.com", ""])
def test_the_database_rejects_a_domain_that_skips_normalization(domain):
    store = Store.objects.create(slug="home", name="Home")

    with pytest.raises(IntegrityError), transaction.atomic():
        Store.objects.filter(pk=store.pk).update(domain=domain)


def test_a_valid_hex_accent_color_is_saved_lowercase():
    store = Store(slug="home", name="Home", accent_color="#4F46E5")

    store.full_clean()
    store.save()

    store.refresh_from_db()
    assert store.accent_color == "#4f46e5"


def test_a_new_store_gets_the_platform_accent_color_by_default():
    store = Store.objects.create(slug="home", name="Home")

    assert store.accent_color == ACCENT_COLOR_DEFAULT


@pytest.mark.parametrize("accent_color", ["red", "#fff", "#12345g", "4f46e5"])
def test_full_clean_rejects_an_invalid_accent_color(accent_color):
    store = Store(slug="home", name="Home", accent_color=accent_color)

    with pytest.raises(ValidationError) as error:
        store.full_clean()

    codes = [message.code for message in error.value.error_dict["accent_color"]]
    assert "invalid_accent_color" in codes


def test_full_clean_rejects_a_blank_accent_color():
    store = Store(slug="home", name="Home", accent_color="")

    with pytest.raises(ValidationError) as error:
        store.full_clean()

    assert error.value.error_dict["accent_color"][0].code == "blank"


@pytest.mark.parametrize("accent_color", ["red", "#4F46E5", ""])
def test_the_database_rejects_an_accent_color_that_skips_normalization(accent_color):
    store = Store.objects.create(slug="home", name="Home")

    with pytest.raises(IntegrityError), transaction.atomic():
        Store.objects.filter(pk=store.pk).update(accent_color=accent_color)


def test_a_whatsapp_number_is_saved_as_digits_only():
    store = Store.objects.create(
        slug="home",
        name="Home",
        whatsapp_number="+52 1 55 9876 5432",
    )

    store.refresh_from_db()
    assert store.whatsapp_number == "5215598765432"


@pytest.mark.parametrize("whatsapp_number", ["123", "0123456789", "1234567890123456"])
def test_full_clean_rejects_an_invalid_whatsapp_number(whatsapp_number):
    store = Store(slug="home", name="Home", whatsapp_number=whatsapp_number)

    with pytest.raises(ValidationError) as error:
        store.full_clean()

    codes = [message.code for message in error.value.error_dict["whatsapp_number"]]
    assert "invalid_whatsapp_number" in codes


@pytest.mark.parametrize("whatsapp_number", ["+52 1 55 9876 5432", "0123456789", "123"])
def test_the_database_rejects_a_whatsapp_number_that_skips_normalization(whatsapp_number):
    store = Store.objects.create(slug="home", name="Home")

    with pytest.raises(IntegrityError), transaction.atomic():
        Store.objects.filter(pk=store.pk).update(whatsapp_number=whatsapp_number)


def test_a_new_store_gets_the_platform_timezone_by_default():
    store = Store.objects.create(slug="home", name="Home")

    assert STORE_TIMEZONE_DEFAULT == "America/Mexico_City"
    assert store.timezone == STORE_TIMEZONE_DEFAULT


@pytest.mark.parametrize(
    "timezone", ["America/Mexico_City", "UTC", "Europe/Madrid", "Asia/Tokyo", "Etc/GMT+6"]
)
def test_full_clean_accepts_a_valid_iana_timezone(timezone):
    Store(slug="home", name="Home", timezone=timezone).full_clean()


@pytest.mark.parametrize(
    "timezone",
    ["Mars/Olympus", "America/Not_A_City", "../etc/passwd", "/etc/passwd", "Mexico City"],
)
def test_full_clean_rejects_an_invalid_iana_timezone(timezone):
    store = Store(slug="home", name="Home", timezone=timezone)

    with pytest.raises(ValidationError) as error:
        store.full_clean()

    codes = [message.code for message in error.value.error_dict["timezone"]]
    assert "invalid_store_timezone" in codes


def test_full_clean_rejects_a_blank_timezone():
    store = Store(slug="home", name="Home", timezone="")

    with pytest.raises(ValidationError) as error:
        store.full_clean()

    assert error.value.error_dict["timezone"][0].code == "blank"


def test_the_database_rejects_a_blank_timezone_that_skips_validation():
    store = Store.objects.create(slug="home", name="Home")

    with pytest.raises(IntegrityError), transaction.atomic():
        Store.objects.filter(pk=store.pk).update(timezone="")


def test_each_store_keeps_its_own_timezone():
    home = Store.objects.create(slug="home", name="Home", timezone="America/Mexico_City")
    anime = Store.objects.create(slug="anime", name="Anime", timezone="Asia/Tokyo")

    home.timezone = "Europe/Madrid"
    home.save()

    home.refresh_from_db()
    anime.refresh_from_db()
    assert home.timezone == "Europe/Madrid"
    assert anime.timezone == "Asia/Tokyo"


def test_application_settings_stay_in_utc():
    assert settings.TIME_ZONE == "UTC"
    assert settings.USE_TZ is True
