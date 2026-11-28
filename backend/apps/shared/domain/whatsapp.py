"""The WhatsApp number format a label link sends customers to.

Shared by Store.whatsapp_number and the LABEL_WHATSAPP_NUMBER setting, so both accept the
same numbers. Pure Python: settings import it before Django loads the apps.
"""

import re

WHATSAPP_NUMBER_PATTERN = r"^[1-9][0-9]{7,14}$"
_WHATSAPP_NUMBER_REGEX = re.compile(WHATSAPP_NUMBER_PATTERN)


def normalize_whatsapp_number(value: str | None) -> str:
    """Keep only the digits, as wa.me expects them (country code included)."""
    return re.sub(r"\D", "", value or "")


def is_valid_whatsapp_number(value: str) -> bool:
    """Return whether a normalized ``value`` has a country code and 8 to 15 digits."""
    return _WHATSAPP_NUMBER_REGEX.fullmatch(value) is not None
