"""The straightened rectangle keeps the photographed orientation (ADR-0028)."""

from io import BytesIO
from types import SimpleNamespace

from PIL import Image, ImageDraw

from apps.photos.domain.submission import SubmissionKind
from apps.photos.infrastructure.processor import PillowPhotoProcessor

RED = (220, 30, 30)
WHITE = (255, 255, 255)


def _landscape_with_red_top_right() -> bytes:
    """A 400x200 white photo with a red block in its top-right quarter.

    The block is off the diagonal, so a transposed or mirrored result moves it.
    """
    image = Image.new("RGB", (400, 200), WHITE)
    ImageDraw.Draw(image).rectangle((200, 0, 399, 99), fill=RED)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _rectangle(corners) -> SimpleNamespace:
    return SimpleNamespace(
        kind=SubmissionKind.RECTANGLE,
        corners=corners,
        crop=None,
        light_correction=False,
    )


def _is_red(pixel) -> bool:
    red, green, blue = pixel
    return red > 180 and green < 90 and blue < 90


def _decode(content: bytes) -> Image.Image:
    with Image.open(BytesIO(content)) as image:
        return image.convert("RGB")


WHOLE_PHOTO = [
    {"x": 0.0, "y": 0.0},
    {"x": 1.0, "y": 0.0},
    {"x": 1.0, "y": 1.0},
    {"x": 0.0, "y": 1.0},
]


def test_a_landscape_rectangle_stays_landscape_with_its_top_right_in_place():
    processed = PillowPhotoProcessor().process(
        _rectangle(WHOLE_PHOTO), None, _landscape_with_red_top_right()
    )

    result = _decode(processed.content)
    assert processed.width > processed.height
    assert _is_red(result.getpixel((result.width * 3 // 4, result.height // 4)))
    assert not _is_red(result.getpixel((result.width // 4, result.height // 4)))
    assert not _is_red(result.getpixel((result.width // 4, result.height * 3 // 4)))


def test_the_tap_order_does_not_change_the_orientation():
    tapped_counterclockwise_from_bottom_left = [
        WHOLE_PHOTO[3],
        WHOLE_PHOTO[2],
        WHOLE_PHOTO[1],
        WHOLE_PHOTO[0],
    ]

    processed = PillowPhotoProcessor().process(
        _rectangle(tapped_counterclockwise_from_bottom_left),
        None,
        _landscape_with_red_top_right(),
    )

    result = _decode(processed.content)
    assert processed.width > processed.height
    assert _is_red(result.getpixel((result.width * 3 // 4, result.height // 4)))
    assert not _is_red(result.getpixel((result.width // 4, result.height * 3 // 4)))
