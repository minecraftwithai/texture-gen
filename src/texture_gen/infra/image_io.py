"""Reading reference images and writing PNG textures (the only place that touches image files)."""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ExportError, ReferenceImageError

MAX_FILE_BYTES = 20 * 1024 * 1024
"""Largest reference file accepted, in bytes (20 MB)."""
MAX_SIDE = 4096
"""Largest reference width or height accepted, in pixels."""
FORMATS = ("PNG", "JPEG", "WEBP")
"""Pillow formats accepted for references."""

_MB = 1024 * 1024
_RGBA_CHANNELS = 4


def _check_file(path: Path) -> None:
    if not path.exists():
        msg = f"reference image not found: {path}. Check reference.path"
        raise ReferenceImageError(msg)
    if not path.is_file():
        msg = f"reference path is not a file: {path}. Point reference.path to an image file"
        raise ReferenceImageError(msg)
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        msg = (
            f"reference image {path} has {size / _MB:.1f} MB; the limit is "
            f"{MAX_FILE_BYTES / _MB:.0f} MB. Resize or recompress it"
        )
        raise ReferenceImageError(msg)


def _too_large(path: Path, width: int, height: int) -> ReferenceImageError:
    return ReferenceImageError(
        f"reference image {path} is {width}x{height}; the limit is {MAX_SIDE}x{MAX_SIDE}. "
        "Resize it first"
    )


def load_image(path: Path) -> RGBAImage:
    """Load a PNG, JPG or WebP reference as RGBA, with the EXIF orientation applied.

    Args:
        path: Image file (at most 20 MB and 4096x4096).

    Returns:
        ``uint8`` array ``(H, W, 4)``; images without alpha get alpha 255.

    Raises:
        ReferenceImageError: Missing file, too large, unsupported format or corrupted data.
    """
    path = Path(path)
    _check_file(path)
    try:
        with Image.open(path, formats=list(FORMATS)) as opened:
            width, height = opened.size
            if width > MAX_SIDE or height > MAX_SIDE:
                raise _too_large(path, width, height)
            rgba = ImageOps.exif_transpose(opened).convert("RGBA")
    except Image.DecompressionBombError as exc:
        msg = (
            f"reference image {path} is too large to decode safely; the limit is "
            f"{MAX_SIDE}x{MAX_SIDE}. Resize it first"
        )
        raise ReferenceImageError(msg) from exc
    except UnidentifiedImageError as exc:
        msg = f"{path} is not a PNG, JPG or WebP image (or it is corrupted). Convert it to PNG"
        raise ReferenceImageError(msg) from exc
    except (OSError, SyntaxError, ValueError) as exc:
        msg = f"{path} cannot be decoded ({exc}): the file looks truncated or corrupted"
        raise ReferenceImageError(msg) from exc
    return np.array(rgba, dtype=np.uint8)


def save_gif(frames: Sequence[RGBAImage], durations: Sequence[int], path: Path) -> None:
    """Write an animation that repeats forever.

    Args:
        frames: Opaque images of the same size.
        durations: Milliseconds each one stays.
        path: Destination file; missing folders are created.

    Raises:
        ExportError: If the file cannot be written.
    """
    path = Path(path)
    first, *others = (Image.fromarray(np.ascontiguousarray(img)).convert("RGB") for img in frames)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        first.save(
            path,
            format="GIF",
            save_all=True,
            append_images=others,
            duration=list(durations),
            loop=0,
            optimize=False,
        )
    except OSError as exc:
        msg = f"cannot write GIF {path}: {exc}. Check that the export folder is writable"
        raise ExportError(msg) from exc


def save_png(img: RGBAImage, path: Path) -> None:
    """Write an RGBA image as an 8-bit PNG without ICC profile or metadata.

    Args:
        img: ``uint8`` array ``(H, W, 4)``.
        path: Destination file; missing folders are created.

    Raises:
        ValueError: If ``img`` is not an ``(H, W, 4)`` uint8 array.
        ExportError: If the file cannot be written.
    """
    if img.ndim != 3 or img.shape[2] != _RGBA_CHANNELS or img.dtype != np.uint8:  # noqa: PLR2004
        msg = f"save_png expects an (H, W, 4) uint8 RGBA array, got {img.shape} {img.dtype}"
        raise ValueError(msg)
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.ascontiguousarray(img)).save(path, format="PNG", optimize=True)
    except OSError as exc:
        msg = f"cannot write PNG {path}: {exc}. Check that the export folder is writable"
        raise ExportError(msg) from exc
