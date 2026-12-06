"""Reference preparation rules per texture kind (what the pipeline's Preprocess stage runs)."""

from texture_gen.core.preprocess.background import get_remover
from texture_gen.core.preprocess.crop import autocrop, center_square, square_pad
from texture_gen.core.preprocess.normalize import clean_fringe
from texture_gen.domain.spec import ReferenceSpec
from texture_gen.domain.types import RGBAImage, TextureKind


def _prepare_item(img: RGBAImage, reference: ReferenceSpec) -> RGBAImage:
    img = clean_fringe(get_remover(reference.background)(img))
    if reference.crop == "auto":
        img = autocrop(img, reference.padding)
    elif reference.crop == "center":
        img = center_square(img)
    return square_pad(img)


def _prepare_block(img: RGBAImage, reference: ReferenceSpec) -> RGBAImage:
    background = "none" if reference.background == "auto" else reference.background
    if background != "none":
        img = clean_fringe(get_remover(background)(img))
    if reference.crop == "center":
        img = center_square(img)
    return square_pad(img)


def prepare_reference(img: RGBAImage, reference: ReferenceSpec, kind: TextureKind) -> RGBAImage:
    """Isolate the subject of a reference image and make it square.

    Items: remove the background, clean the fringe, crop to the subject (``reference.padding``
    margin) and center it on a square. Blocks: the texture fills the whole image, so no background
    removal (unless asked explicitly) and no autocrop; ``crop='center'`` takes the central square,
    otherwise a non-square image is padded.

    Args:
        img: Loaded reference, RGBA ``(H, W, 4)``.
        reference: How to treat the reference.
        kind: Item or block.

    Returns:
        A new square RGBA image.

    Raises:
        ReferenceImageError: Unknown or unavailable remover, or nothing visible left (items).
    """
    if kind is TextureKind.ITEM:
        return _prepare_item(img, reference)
    return _prepare_block(img, reference)
