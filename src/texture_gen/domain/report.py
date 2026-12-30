"""Validation report and the result of a generation (PLAN §3.5)."""

import json
from pathlib import Path
from typing import Any

from pydantic import Field

from texture_gen.domain.base import DomainModel
from texture_gen.domain.export import ExportResult
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Severity

ISSUE_CODE_PATTERN = r"^[A-Z][A-Z0-9_]*$"
JSON_FLOAT_DECIMALS = 4
"""Decimal places of every float in ``Report.to_json``."""


def _ratio(description: str) -> float | None:
    return Field(default=None, ge=0.0, le=1.0, description=description)


def _count(description: str) -> int | None:
    return Field(default=None, ge=0, description=description)


class Metrics(DomainModel):
    """Quality metrics of a texture. Null means not measured for this kind/mode."""

    color_count: int | None = _count("Distinct opaque colors.")
    palette_compliance: float | None = _ratio("Fraction of opaque pixels that are palette colors.")
    orphan_pixels: int | None = _count(
        "Pixels with no 8-connected neighbor (diagonals count) of the same color."
    )
    contrast: float | None = Field(
        default=None, ge=0.0, description="Lightness range (OKLab L, max - min) of opaque pixels."
    )
    tiling_score: float | None = _ratio("How well opposite edges match (blocks). 1 is seamless.")
    coverage: float | None = _ratio(
        "Fraction of opaque pixels (items); of visible pixels, alpha > 0 (entities)."
    )
    components: int | None = _count("Connected opaque regions (items). 1 is ideal.")
    symmetry: float | None = _ratio("Mirror symmetry, informative only.")
    silhouette_iou: float | None = _ratio(
        "IoU between the texture and the reference silhouette (mode='reference')."
    )
    uv_coverage: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description=(
            "Entity painted on a model (SPEC-020): fraction of the faces of its solid (not "
            "overlay) parts that are painted; 1 = every face."
        ),
    )
    reference_distance: float | None = Field(
        default=None,
        ge=0.0,
        description=(
            "Mean OKLab distance from the visible pixels to the nearest color group of the "
            "reference image (compose with 'reference'); 0 = only the image's colors."
        ),
    )
    width: int | None = _count("Texture width in pixels (entities, whose atlas is not square).")
    height: int | None = _count("Texture height in pixels (entities).")


class Issue(DomainModel):
    """A problem found by validation, with a hint on how to fix it."""

    severity: Severity = Field(description="'info', 'warning' or 'error'.")
    code: str = Field(
        pattern=ISSUE_CODE_PATTERN, description="Stable UPPER_SNAKE code, e.g. 'ORPHANS'."
    )
    message: str = Field(min_length=1, description="What is wrong, with numbers.")
    hint: str | None = Field(
        default=None, description='How to fix it, as a spec change, e.g. "Set post.clamp=true".'
    )


class Report(DomainModel):
    """Validation result: metrics, issues and the resolved spec."""

    metrics: Metrics = Field(description="Measured quality metrics.")
    issues: tuple[Issue, ...] = Field(default=(), description="Problems found, if any.")
    spec: TextureSpec | None = Field(
        default=None, description="The spec as executed, with defaults applied."
    )

    @property
    def passed(self) -> bool:
        """Whether there is no issue of severity ``error``."""
        return not self.issues_with(Severity.ERROR)

    def issues_with(self, severity: Severity) -> tuple[Issue, ...]:
        """Return the issues of one severity, in report order.

        Args:
            severity: The severity to keep.

        Returns:
            The matching issues.
        """
        return tuple(issue for issue in self.issues if issue.severity is severity)

    def to_json(self) -> str:
        """Serialize to stable JSON for Claude: sorted keys, indent 2, floats with 4 decimals.

        Returns:
            The same text for the same report (issues keep their order).
        """
        data = _round_floats(self.model_dump(mode="json"))
        return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False)


def _round_floats(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, JSON_FLOAT_DECIMALS)
    if isinstance(value, dict):
        return {key: _round_floats(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_round_floats(item) for item in value]
    return value


class TextureResult(DomainModel):
    """Files produced by an operation, plus its report."""

    texture_paths: tuple[Path, ...] = Field(description="Generated texture PNGs (one per face).")
    preview_paths: tuple[Path, ...] = Field(description="Preview sheets for review.")
    report: Report = Field(description="Validation report.")
    animation_path: Path | None = Field(
        default=None, description="Animated texture: a GIF that plays it ('<name>.gif')."
    )
    model_path: Path | None = Field(
        default=None,
        description="Entity painted on a model: the Blockbench project ('<name>.bbmodel').",
    )
    block_model_paths: dict[str, Path] = Field(
        default_factory=dict,
        description="Block with boxes: its models for the game, '' and one per state with its own.",
    )
    gui_path: Path | None = Field(
        default=None,
        description="Pieces of a screen: the place of each one on the sheet ('<name>.gui.json').",
    )
    exported: ExportResult | None = Field(
        default=None, description="Files written in the mod, with spec.export."
    )
    item_model_path: Path | None = Field(
        default=None, description="3D item: its model for the game ('<name>.item.json')."
    )
