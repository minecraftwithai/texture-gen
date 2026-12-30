"""What validation needs to know besides the image."""

from dataclasses import dataclass
from typing import Self

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.color import Color, Palette
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import TextureKind

_BLACK = (0, 0, 0)


def _checked_as(spec: TextureSpec, model: ModelSpec | None) -> TextureKind:
    """The kind whose rules apply: a model has an atlas, and a plant is drawn like an item."""
    if model is not None:
        return TextureKind.ENTITY
    return TextureKind.ITEM if spec.is_plant else spec.kind


@dataclass(frozen=True, eq=False)
class ValidationContext:
    """Inputs of the rules other than the image. Build it with :meth:`from_spec` when there is one.

    Attributes:
        kind: Item or block: decides which metrics and rules apply.
        palette: Allowed colors, for ``palette_compliance``.
        max_colors: Limit for ``TOO_MANY_COLORS``; ``None`` skips the rule.
        reference_mask: Full-resolution silhouette of the reference, for ``silhouette_iou``.
        expect_seamless: Blocks must tile (``NOT_SEAMLESS``; orphans wrap around).
        drawn: The texture is a hand-made drawing (SPEC-022): it is not retouched, so what looks
            wrong may be intended and the hints talk about the drawing.
        allow_black_outline: Pure black outline was asked for (skips ``PURE_BLACK_OUTLINE``).
        spec: The spec as executed, copied into the report.
        reference_colors: Color groups of a guiding reference image (SPEC-019).
        model: The model an entity texture was painted on (SPEC-020).
    """

    kind: TextureKind
    palette: Palette | None = None
    max_colors: int | None = None
    reference_mask: NDArray[np.bool_] | None = None
    expect_seamless: bool = True
    drawn: bool = False
    allow_black_outline: bool = False
    spec: TextureSpec | None = None
    reference_colors: tuple[Color, ...] | None = None
    model: ModelSpec | None = None

    @classmethod
    def from_spec(
        cls,
        spec: TextureSpec,
        palette: Palette | None = None,
        reference_mask: NDArray[np.bool_] | None = None,
        reference_colors: tuple[Color, ...] | None = None,
        model: ModelSpec | None = None,
    ) -> Self:
        """Context for ``spec``, with the palette, reference mask and colors if any."""
        color = spec.post.outline_color
        drawn = spec.compose is not None and spec.compose.is_drawn
        return cls(
            kind=_checked_as(spec, model),
            palette=palette,
            max_colors=spec.post.max_colors,
            reference_mask=reference_mask,
            expect_seamless=not spec.is_plant and (spec.post.tiling != "none" or drawn),
            drawn=drawn,
            allow_black_outline=(
                spec.post.outline == "single" and color is not None and color.rgba[:3] == _BLACK
            ),
            spec=spec,
            reference_colors=reference_colors,
            model=model,
        )

    @property
    def wraps(self) -> bool:
        """Whether opposite borders are neighbors (seamless blocks)."""
        return self.kind is TextureKind.BLOCK and self.expect_seamless
