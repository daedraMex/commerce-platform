"""Render whole product labels as one-bit TSPL bitmaps (ADR-0040)."""

from pathlib import Path

import segno
from PIL import Image, ImageDraw, ImageFont

from apps.printing.domain.job import PrintMedia
from apps.printing.domain.label import LabelContent

DOTS_PER_MM = 8
KEYCHAIN_WIDTH_MM = 63
KEYCHAIN_HEIGHT_MM = 22
KEYCHAIN_WIDTH_DOTS = KEYCHAIN_WIDTH_MM * DOTS_PER_MM
KEYCHAIN_HEIGHT_DOTS = KEYCHAIN_HEIGHT_MM * DOTS_PER_MM
KEYCHAIN_TAIL_DOTS = 30 * DOTS_PER_MM
KEYCHAIN_PRINTABLE_DOTS = KEYCHAIN_WIDTH_DOTS - KEYCHAIN_TAIL_DOTS
KEYCHAIN_FACE_HEIGHT = KEYCHAIN_HEIGHT_DOTS // 2
KEYCHAIN_FOLD_MARGIN = 1 * DOTS_PER_MM
KEYCHAIN_OUTER_MARGIN = 2 * DOTS_PER_MM
KEYCHAIN_TAIL_MARGIN = 3 * DOTS_PER_MM
KEYCHAIN_BACK_MAX_WIDTH = KEYCHAIN_PRINTABLE_DOTS - KEYCHAIN_OUTER_MARGIN - KEYCHAIN_TAIL_MARGIN
KEYCHAIN_QR_DOTS = 75
KEYCHAIN_QR_MODULES = 25
KEYCHAIN_QR_SCALE = KEYCHAIN_QR_DOTS // KEYCHAIN_QR_MODULES
KEYCHAIN_QR_X = 266
KEYCHAIN_QR_Y = 94
KEYCHAIN_TEXT_GAP = 6

LABEL_WIDTH_MM = 51
LABEL_HEIGHT_MM = 25
LABEL_WIDTH_DOTS = LABEL_WIDTH_MM * DOTS_PER_MM
LABEL_HEIGHT_DOTS = LABEL_HEIGHT_MM * DOTS_PER_MM
LABEL_QR_MODULES = 33
LABEL_QR_SCALE = 5
LABEL_QR_DOTS = LABEL_QR_MODULES * LABEL_QR_SCALE
LABEL_QR_VERSION = 4
LABEL_TEXT_RIGHT_MARGIN = 2 * DOTS_PER_MM

WHITE = 1
BLACK = 0

FONT_DIR = Path(__file__).resolve().parent / "fonts"
REGULAR_FONT_PATH = FONT_DIR / "DejaVuSans.ttf"
BOLD_FONT_PATH = FONT_DIR / "DejaVuSans-Bold.ttf"


class TsplLabelRenderer:
    """Render a label as a TSPL stream whose BITMAP command carries a one-bit image."""

    def render(self, content: LabelContent, media, copies: int = 1) -> bytes:
        media = PrintMedia(media)
        if media is PrintMedia.KEYCHAIN_TAG_63X22:
            image = self._render_keychain(content)
            width_mm, height_mm = KEYCHAIN_WIDTH_MM, KEYCHAIN_HEIGHT_MM
        else:
            image = self._render_2x1(content)
            width_mm, height_mm = LABEL_WIDTH_MM, LABEL_HEIGHT_MM
        return _tspl_stream(image, copies=copies, width_mm=width_mm, height_mm=height_mm)

    def _render_keychain(self, content: LabelContent) -> Image.Image:
        image = Image.new("1", (KEYCHAIN_WIDTH_DOTS, KEYCHAIN_HEIGHT_DOTS), WHITE)

        back = self._render_keychain_back(content)
        image.paste(back.rotate(180), (KEYCHAIN_TAIL_DOTS, 0))

        draw = ImageDraw.Draw(image)
        text_x = KEYCHAIN_QR_X + KEYCHAIN_QR_DOTS + KEYCHAIN_TEXT_GAP
        max_width = KEYCHAIN_WIDTH_DOTS - KEYCHAIN_OUTER_MARGIN - text_x
        font, lines = _fit_text(draw, content.store_name, (18, 16, 14), max_width, 2)
        line_height = font.size + 2
        y = KEYCHAIN_FACE_HEIGHT + (KEYCHAIN_FACE_HEIGHT - line_height * len(lines)) // 2
        for line in lines:
            draw.text((text_x, y), line, font=font, fill=BLACK)
            y += line_height

        qr = _short_link_qr(content.link)
        _draw_qr(image, qr, KEYCHAIN_QR_X, KEYCHAIN_QR_Y, KEYCHAIN_QR_SCALE)
        return image

    def _render_keychain_back(self, content: LabelContent) -> Image.Image:
        back = Image.new("1", (KEYCHAIN_PRINTABLE_DOTS, KEYCHAIN_FACE_HEIGHT), WHITE)
        draw = ImageDraw.Draw(back)
        x = KEYCHAIN_OUTER_MARGIN
        max_width = KEYCHAIN_BACK_MAX_WIDTH

        product_font = _font(14)
        product_lines, _ = _layout(draw, content.product_name, product_font, max_width, 2)
        y = KEYCHAIN_FOLD_MARGIN
        for line in product_lines:
            draw.text((x, y), line, font=product_font, fill=BLACK)
            y += product_font.size + 2

        if content.option_text:
            option_font = _font(12)
            _draw_fitted(
                draw,
                content.option_text,
                option_font,
                x=x,
                y=y,
                max_width=max_width,
            )

        sku_font = _font(14)
        sku_y = KEYCHAIN_FACE_HEIGHT - KEYCHAIN_FOLD_MARGIN - sku_font.size
        _draw_fitted(draw, content.sku, sku_font, x=x, y=sku_y, max_width=max_width, truncate=False)
        return back

    def _render_2x1(self, content: LabelContent) -> Image.Image:
        image = Image.new("1", (LABEL_WIDTH_DOTS, LABEL_HEIGHT_DOTS), WHITE)
        qr = _normal_link_qr(content.link)
        half = LABEL_WIDTH_DOTS // 2
        qr_x = (half - LABEL_QR_DOTS) // 2
        qr_y = (LABEL_HEIGHT_DOTS - LABEL_QR_DOTS) // 2
        _draw_qr(image, qr, qr_x, qr_y, LABEL_QR_SCALE)

        draw = ImageDraw.Draw(image)
        x = half + 10
        max_width = LABEL_WIDTH_DOTS - x - LABEL_TEXT_RIGHT_MARGIN
        y = 10
        _draw_fitted(draw, content.store_name, _font(13, bold=True), x=x, y=y, max_width=max_width)
        y += 22
        for line in _wrap(draw, content.product_name, _font(14), max_width, 3):
            _draw_fitted(draw, line, _font(14), x=x, y=y, max_width=max_width)
            y += 18
        if content.option_text:
            _draw_fitted(draw, content.option_text, _font(12), x=x, y=y, max_width=max_width)
            y += 17
        _draw_fitted(draw, content.sku, _font(12), x=x, y=y, max_width=max_width, truncate=False)
        return image


def _font(size: int, *, bold: bool = False):
    path = BOLD_FONT_PATH if bold else REGULAR_FONT_PATH
    return ImageFont.truetype(str(path), size)


def _tspl_stream(image: Image.Image, *, copies: int, width_mm: int, height_mm: int) -> bytes:
    width, height = image.size
    width_bytes = width // 8
    commands = [
        f"SIZE {width_mm} mm,{height_mm} mm",
        "GAP 3 mm,0 mm",
        "DIRECTION 1",
        "REFERENCE 0,0",
        "SPEED 2",
        "DENSITY 12",
        "CLS",
    ]
    header = "".join(f"{command}\r\n" for command in commands).encode("ascii")
    bitmap_command = f"BITMAP 0,0,{width_bytes},{height},0,".encode("ascii")
    return (
        header
        + bitmap_command
        + image.tobytes()
        + b"\r\nPRINT "
        + str(copies).encode("ascii")
        + b"\r\n"
    )


def _short_link_qr(link: str) -> segno.QRCode:
    return segno.make(
        link.upper(),
        error="m",
        version=2,
        mode="alphanumeric",
        boost_error=False,
    )


def _normal_link_qr(link: str) -> segno.QRCode:
    try:
        return segno.make(link, error="m", version=LABEL_QR_VERSION, boost_error=False)
    except segno.DataOverflowError:
        return segno.make(link, error="m", boost_error=False)


def _draw_qr(image: Image.Image, qr: segno.QRCode, x: int, y: int, scale: int) -> None:
    draw = ImageDraw.Draw(image)
    for row_index, row in enumerate(qr.matrix):
        for column_index, module in enumerate(row):
            if not module:
                continue
            left = x + column_index * scale
            top = y + row_index * scale
            draw.rectangle((left, top, left + scale - 1, top + scale - 1), fill=BLACK)


def _fit_text(draw, text: str, sizes: tuple[int, ...], max_width: int, max_lines: int):
    """Pick the largest font size whose text fits, wrapping to at most ``max_lines``."""
    font = _font(sizes[-1])
    lines: list[str] = []
    for size in sizes:
        font = _font(size, bold=True)
        lines, overflowed = _layout(draw, text, font, max_width, max_lines)
        if not overflowed:
            break
    return font, lines


def _layout(draw, text: str, font, max_width: int, max_lines: int) -> tuple[list[str], bool]:
    words = (text or "").split()
    if not words:
        return [], False
    lines: list[str] = []
    current = ""
    overflowed = False
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
            if len(lines) >= max_lines:
                overflowed = True
                break
        if draw.textlength(word, font=font) > max_width:
            overflowed = True
            current = _truncate(draw, word, font, max_width)
        else:
            current = word
    if current and not overflowed:
        if len(lines) < max_lines:
            lines.append(current)
        else:
            overflowed = True
    return lines[:max_lines], overflowed


def _wrap(draw, text: str, font, max_width: int, max_lines: int) -> list[str]:
    lines, _ = _layout(draw, text, font, max_width, max_lines)
    return lines


def _draw_fitted(
    draw,
    text: str,
    font,
    *,
    x: int,
    y: int,
    max_width: int,
    truncate: bool = True,
) -> None:
    rendered = _truncate(draw, text, font, max_width) if truncate else text
    draw.text((x, y), rendered, font=font, fill=BLACK)


def _truncate(draw, text: str, font, max_width: int) -> str:
    text = text or ""
    if draw.textlength(text, font=font) <= max_width:
        return text
    ellipsis = "…"
    while text and draw.textlength(text + ellipsis, font=font) > max_width:
        text = text[:-1]
    return text + ellipsis if text else ""


def _bitmap_parameters_end(payload: bytes) -> tuple[int, list[int]]:
    marker = b"BITMAP "
    start = payload.index(marker) + len(marker)
    end = start
    for _field in range(5):
        end = payload.index(b",", end) + 1
    parameters = payload[start:end].decode("ascii").rstrip(",").split(",")
    return end, [int(part) for part in parameters]


def image_from_payload(payload: bytes) -> Image.Image:
    """Return the one-bit image inside a rendered TSPL payload, for tests and previews."""
    start, parameters = _bitmap_parameters_end(payload)
    _x, _y, width_bytes, height, _mode = parameters
    data = payload[start : start + width_bytes * height]
    return Image.frombytes("1", (width_bytes * 8, height), data)


def decode_qr(payload: bytes) -> str:
    """Decode the first QR in a rendered label; the dev dependency is zxing-cpp."""
    import zxingcpp

    image = image_from_payload(payload).convert("L")
    results = zxingcpp.read_barcodes(image)
    if not results:
        raise ValueError("The rendered label has no decodable QR code.")
    return results[0].text
