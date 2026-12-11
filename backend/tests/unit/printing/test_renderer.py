import pytest

from apps.printing.domain.job import PrintMedia
from apps.printing.domain.label import LabelContent
from apps.printing.infrastructure.renderer import (
    TsplLabelRenderer,
    decode_qr,
    image_from_payload,
)

CONTENT = LabelContent(
    store_name="Home",
    product_name="Llavero Tanjiro",
    sku="LLA-00001-PZA-TANJIRO",
    option_text="Pieza · Tanjiro",
    link="",
)

KEYCHAIN_LINK = "https://q.berlekgroup.com/c/ACDE"
NORMAL_LINK = "https://q.berlekgroup.com/home/LLA-00001-PZA-TANJIRO"


def render(media, link):
    content = LabelContent(
        store_name=CONTENT.store_name,
        product_name=CONTENT.product_name,
        sku=CONTENT.sku,
        option_text=CONTENT.option_text,
        link=link,
        code="ACDE" if media is PrintMedia.KEYCHAIN_TAG_63X22 else "",
    )
    return TsplLabelRenderer().render(content, media, copies=2)


def test_keychain_tag_uses_the_63x22_media_and_the_tested_tspl_header():
    payload = render(PrintMedia.KEYCHAIN_TAG_63X22, KEYCHAIN_LINK)

    assert payload.startswith(
        b"SIZE 63 mm,22 mm\n"
        b"GAP 3 mm\n"
        b"DIRECTION 1\n"
        b"REFERENCE 0,0\n"
        b"SPEED 2\n"
        b"DENSITY 12\n"
        b"CLS\n"
        b"BITMAP 0,0,63,176,0\n"
    )
    assert payload.endswith(b"\nPRINT 2\n")

    image = image_from_payload(payload)
    assert image.size == (504, 176)
    assert len(payload.split(b"\nBITMAP ")[1].split(b"\n", 1)[1].rsplit(b"\nPRINT ", 1)[0]) == (
        63 * 176
    )


def test_keychain_tag_qr_decodes_the_short_link_in_uppercase_and_centers_vertically():
    payload = render(PrintMedia.KEYCHAIN_TAG_63X22, KEYCHAIN_LINK)

    assert decode_qr(payload) == "HTTPS://Q.BERLEKGROUP.COM/C/ACDE"

    image = image_from_payload(payload)
    pixels = image.load()
    qr_left = 334
    black_rows = [y for y in range(88, 176) if any(pixels[x, y] == 0 for x in range(qr_left, 504))]
    assert min(black_rows) == 94
    assert max(black_rows) == 168


def test_keychain_tag_does_not_print_a_price():
    payload = render(PrintMedia.KEYCHAIN_TAG_63X22, KEYCHAIN_LINK)

    assert b"99.00" not in payload


def test_label_2x1_uses_the_51x25_media_and_the_normal_link_exactly():
    payload = render(PrintMedia.LABEL_2X1, NORMAL_LINK)

    assert payload.startswith(
        b"SIZE 51 mm,25 mm\n"
        b"GAP 3 mm\n"
        b"DIRECTION 1\n"
        b"REFERENCE 0,0\n"
        b"SPEED 2\n"
        b"DENSITY 12\n"
        b"CLS\n"
        b"BITMAP 0,0,51,200,0\n"
    )
    assert payload.endswith(b"\nPRINT 2\n")

    image = image_from_payload(payload)
    assert image.size == (408, 200)
    assert len(payload.split(b"\nBITMAP ")[1].split(b"\n", 1)[1].rsplit(b"\nPRINT ", 1)[0]) == (
        51 * 200
    )
    assert decode_qr(payload) == NORMAL_LINK
    assert b"99.00" not in payload


@pytest.mark.parametrize("media", [PrintMedia.KEYCHAIN_TAG_63X22, PrintMedia.LABEL_2X1])
def test_every_label_bitmap_width_is_a_multiple_of_eight_dots(media):
    payload = render(
        media, KEYCHAIN_LINK if media is PrintMedia.KEYCHAIN_TAG_63X22 else NORMAL_LINK
    )

    assert image_from_payload(payload).width % 8 == 0
