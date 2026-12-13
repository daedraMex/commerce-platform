import pytest
from PIL import Image, ImageDraw

from apps.printing.domain.job import PrintMedia
from apps.printing.domain.label import LabelContent
from apps.printing.infrastructure.renderer import (
    KEYCHAIN_HEIGHT_DOTS,
    KEYCHAIN_OUTER_MARGIN,
    KEYCHAIN_TAIL_DOTS,
    KEYCHAIN_TAIL_MARGIN,
    KEYCHAIN_WIDTH_DOTS,
    LABEL_TEXT_RIGHT_MARGIN,
    LABEL_WIDTH_DOTS,
    TsplLabelRenderer,
    _font,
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

LONG_CONTENT = LabelContent(
    store_name="Kawaii Stationery Boutique",
    product_name="Llavero de Tanjiro Kamado edicion limitada",
    sku="LAC-00012-PZA-TANJIRO",
    option_text="Pieza · Tanjiro Kamado edicion especial",
    link="",
)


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


def render_long(media):
    content = LabelContent(
        store_name=LONG_CONTENT.store_name,
        product_name=LONG_CONTENT.product_name,
        sku=LONG_CONTENT.sku,
        option_text=LONG_CONTENT.option_text,
        link=KEYCHAIN_LINK if media is PrintMedia.KEYCHAIN_TAG_63X22 else NORMAL_LINK,
        code="ACDE" if media is PrintMedia.KEYCHAIN_TAG_63X22 else "",
    )
    return TsplLabelRenderer().render(content, media, copies=1)


def _assert_clear(pixels, x_range, y_range):
    for y in y_range:
        for x in x_range:
            assert pixels[x, y] != 0, (x, y)


def test_keychain_tag_keeps_long_text_clear_of_the_tail_and_outer_margins():
    payload = render_long(PrintMedia.KEYCHAIN_TAG_63X22)
    pixels = image_from_payload(payload).load()
    face_height = KEYCHAIN_HEIGHT_DOTS // 2

    _assert_clear(
        pixels,
        range(KEYCHAIN_TAIL_DOTS, KEYCHAIN_TAIL_DOTS + KEYCHAIN_TAIL_MARGIN),
        range(face_height),
    )
    _assert_clear(
        pixels,
        range(KEYCHAIN_WIDTH_DOTS - KEYCHAIN_OUTER_MARGIN, KEYCHAIN_WIDTH_DOTS),
        range(KEYCHAIN_HEIGHT_DOTS),
    )


def test_label_2x1_keeps_long_text_clear_of_the_right_margin():
    payload = render_long(PrintMedia.LABEL_2X1)
    image = image_from_payload(payload)
    pixels = image.load()

    _assert_clear(
        pixels,
        range(LABEL_WIDTH_DOTS - LABEL_TEXT_RIGHT_MARGIN, LABEL_WIDTH_DOTS),
        range(image.height),
    )


def test_keychain_tag_uses_the_63x22_media_and_the_tested_tspl_header():
    payload = render(PrintMedia.KEYCHAIN_TAG_63X22, KEYCHAIN_LINK)

    header = (
        b"SIZE 63 mm,22 mm\r\n"
        b"GAP 3 mm,0 mm\r\n"
        b"DIRECTION 1\r\n"
        b"REFERENCE 0,0\r\n"
        b"SPEED 2\r\n"
        b"DENSITY 12\r\n"
        b"CLS\r\n"
        b"BITMAP 0,0,63,176,0,"
    )
    assert payload.startswith(header)
    assert payload.endswith(b"\r\nPRINT 2\r\n")

    image = image_from_payload(payload)
    assert image.size == (504, 176)
    assert image.tobytes() == payload[len(header) : len(header) + 63 * 176]
    assert payload[len(header) : len(header) + 1] == image.tobytes()[:1]


def test_keychain_tag_qr_decodes_the_short_link_in_uppercase_and_centers_vertically():
    payload = render(PrintMedia.KEYCHAIN_TAG_63X22, KEYCHAIN_LINK)

    assert decode_qr(payload) == "HTTPS://Q.BERLEKGROUP.COM/C/ACDE"

    image = image_from_payload(payload)
    pixels = image.load()
    black_rows = [y for y in range(88, 176) if any(pixels[x, y] == 0 for x in range(266, 341))]
    assert min(black_rows) == 94
    assert max(black_rows) == 168


def test_keychain_tag_does_not_print_a_price():
    payload = render(PrintMedia.KEYCHAIN_TAG_63X22, KEYCHAIN_LINK)

    assert b"99.00" not in payload


def test_label_2x1_uses_the_51x25_media_and_the_normal_link_exactly():
    payload = render(PrintMedia.LABEL_2X1, NORMAL_LINK)

    header = (
        b"SIZE 51 mm,25 mm\r\n"
        b"GAP 3 mm,0 mm\r\n"
        b"DIRECTION 1\r\n"
        b"REFERENCE 0,0\r\n"
        b"SPEED 2\r\n"
        b"DENSITY 12\r\n"
        b"CLS\r\n"
        b"BITMAP 0,0,51,200,0,"
    )
    assert payload.startswith(header)
    assert payload.endswith(b"\r\nPRINT 2\r\n")

    image = image_from_payload(payload)
    assert image.size == (408, 200)
    assert image.tobytes() == payload[len(header) : len(header) + 51 * 200]
    assert decode_qr(payload) == NORMAL_LINK
    assert b"99.00" not in payload


@pytest.mark.parametrize("media", [PrintMedia.KEYCHAIN_TAG_63X22, PrintMedia.LABEL_2X1])
def test_every_label_bitmap_width_is_a_multiple_of_eight_dots(media):
    payload = render(
        media, KEYCHAIN_LINK if media is PrintMedia.KEYCHAIN_TAG_63X22 else NORMAL_LINK
    )

    assert image_from_payload(payload).width % 8 == 0


@pytest.mark.parametrize("bold", [False, True])
def test_fonts_render_every_spanish_character_the_labels_use(bold):
    font = _font(18, bold=bold)

    def glyph(character):
        image = Image.new("1", (40, 40), 1)
        ImageDraw.Draw(image).text((0, 0), character, font=font, fill=0)
        return image.tobytes()

    missing_glyph = glyph("\uffff")

    for character in "áéíóúñüÁÉÍÓÚÑÜ¿¡·":
        assert glyph(character) != missing_glyph
