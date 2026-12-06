"""Final palette clamp."""

from texture_gen.core.color.quantize import quantize
from texture_gen.domain.color import Palette
from texture_gen.domain.types import RGBAImage


def clamp_palette(img: RGBAImage, palette: Palette) -> RGBAImage:
    """Snap every opaque pixel to the nearest palette color (OKLab); alpha becomes 0 or 255.

    The last post-processing step; idempotent.

    Args:
        img: RGBA image ``(H, W, 4)``.
        palette: Allowed colors.

    Returns:
        A new image with palette colors only.
    """
    return quantize(img, palette)
