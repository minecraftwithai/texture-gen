"""Point edits on a texture (what the patch tool applies)."""

from collections.abc import Sequence

from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

_OPAQUE = 255


def apply_patch(img: RGBAImage, pixels: Sequence[PixelEdit]) -> RGBAImage:
    """Apply pixel edits in order (later edits win) on a copy of ``img``.

    Args:
        img: RGBA image ``(H, W, 4)``.
        pixels: Edits; every one is checked before any is applied.

    Returns:
        The edited copy.

    Raises:
        SpecError: If an edit is outside the canvas (the message names the edit index).
    """
    height, width = img.shape[:2]
    for index, edit in enumerate(pixels):
        if edit.x >= width or edit.y >= height:
            msg = (
                f"edit {index}: pixel ({edit.x}, {edit.y}) is outside the "
                f"{width}x{height} texture; "
                f"x goes from 0 to {width - 1} and y from 0 to {height - 1}"
            )
            raise SpecError(msg)
    out = img.copy()
    for edit in pixels:
        if edit.color == "transparent":
            out[edit.y, edit.x] = 0
        else:
            out[edit.y, edit.x] = (*edit.color.rgba[:3], _OPAQUE)
    return out
