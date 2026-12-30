"""State passed from stage to stage."""

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.reference import Clusters
from texture_gen.domain.animation import Timing
from texture_gen.domain.color import Palette
from texture_gen.domain.report import Report
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage
from texture_gen.errors import GenerationError


@dataclass(frozen=True, eq=False)
class PipelineContext:
    """Everything a stage reads or produces. Stages return a copy (``dataclasses.replace``).

    Attributes:
        spec: The resolved spec being executed.
        rng: Random generator derived from ``spec.seed``.
        source: Reference image, as loaded and then as prepared (mode='reference'), or the
            vanilla texture (mode='vanilla').
        base: Vanilla texture the source is drawn over, e.g. stone under an ore.
        reference_mask: Full-resolution silhouette of the prepared reference (items).
        guide: Color groups of the reference image of a compose spec (SPEC-019).
        emissive: Glowing layer of an entity painted on a model, if a material is emissive.
        comparison: Game texture to show next to the result (``compare_with``, SPEC-023).
        palette: Resolved palette.
        faces: Texture per face; items and reference blocks use ``Face.ALL`` only. The first
            frame of an animated one.
        frames: Every frame per face, when the texture is animated (SPEC-029).
        timing: Order and duration of the frames.
        vanilla_frames: Frames the game's texture has (mode='vanilla').
        report: Validation report.
        preview: Preview sheet.
        timings: Seconds spent per stage, in execution order.
    """

    spec: TextureSpec
    rng: np.random.Generator
    source: RGBAImage | None = None
    base: RGBAImage | None = None
    reference_mask: NDArray[np.bool_] | None = None
    guide: Clusters | None = None
    emissive: RGBAImage | None = None
    comparison: RGBAImage | None = None
    palette: Palette | None = None
    faces: Mapping[Face, RGBAImage] = field(default_factory=dict)
    frames: Mapping[Face, tuple[RGBAImage, ...]] = field(default_factory=dict)
    timing: Timing | None = None
    vanilla_frames: int = 1
    report: Report | None = None
    preview: RGBAImage | None = None
    timings: Mapping[str, float] = field(default_factory=dict)

    def require_palette(self) -> Palette:
        """The resolved palette.

        Raises:
            GenerationError: If no earlier stage resolved it (a pipeline built in the wrong order).
        """
        if self.palette is None:
            msg = "the palette is not resolved yet: 'resolve_palette' must run before this stage"
            raise GenerationError(msg)
        return self.palette

    def require_source(self) -> RGBAImage:
        """The reference image.

        Raises:
            GenerationError: If no earlier stage loaded it.
        """
        if self.source is None:
            msg = "there is no reference image: 'load_reference' must run before this stage"
            raise GenerationError(msg)
        return self.source

    def require_faces(self) -> Mapping[Face, RGBAImage]:
        """The face textures.

        Raises:
            GenerationError: If no earlier stage produced a texture.
        """
        if not self.faces:
            msg = "there is no texture yet: a generate/downscale stage must run before this one"
            raise GenerationError(msg)
        return self.faces


def start_context(spec: TextureSpec) -> PipelineContext:
    """The initial context of ``spec``: an rng seeded with ``spec.seed`` and nothing else.

    Args:
        spec: The resolved spec.

    Returns:
        A context with empty results.
    """
    return PipelineContext(spec=spec, rng=np.random.default_rng(spec.seed))
