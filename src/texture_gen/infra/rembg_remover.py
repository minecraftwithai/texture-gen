"""AI background removal with ``rembg`` (optional ``bg`` extra).

Lives in ``infra`` because rembg downloads and loads a model. The application registers it in the
core remover registry when the extra is installed.
"""

from typing import Any

import numpy as np
from PIL import Image

from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ReferenceImageError

INSTALL_HINT = (
    "background='rembg' needs the optional 'bg' extra: install it with `uv sync --extra bg` "
    "(it does not install on Python 3.15 yet: onnxruntime has no cp315 wheel). Meanwhile use "
    "reference.background='auto' or 'border_flood' with a plain background"
)


class RembgRemover:
    """Background remover backed by a rembg model session (created once, reused per call)."""

    def __init__(self, model: str = "u2net") -> None:
        """Load rembg and create a session for ``model``.

        Raises:
            ReferenceImageError: If the ``bg`` extra is not installed.
        """
        try:
            import rembg  # type: ignore[import-not-found, unused-ignore]  # noqa: PLC0415
        except ImportError as exc:
            raise ReferenceImageError(INSTALL_HINT) from exc
        self._rembg: Any = rembg
        self._session: Any = rembg.new_session(model)

    def __call__(self, img: RGBAImage) -> RGBAImage:
        """Return a copy of ``img`` whose background alpha was set by the model."""
        result = self._rembg.remove(Image.fromarray(img), session=self._session)
        return np.array(result.convert("RGBA"), dtype=np.uint8)
