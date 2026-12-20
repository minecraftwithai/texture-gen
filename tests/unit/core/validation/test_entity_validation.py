"""Validation of entity atlases (SPEC-017): CA5."""

import numpy as np

from helpers.vanilla import fake_mob
from texture_gen.core.validation import ValidationContext, validate
from texture_gen.core.validation import thresholds as t
from texture_gen.domain.types import Severity, TextureKind

ENTITY = ValidationContext(kind=TextureKind.ENTITY, expect_seamless=False)


def _many_colors(count: int) -> np.ndarray:
    """A 64x32 atlas whose first ``count`` pixels all have different colors."""
    img = np.zeros((32, 64, 4), dtype=np.uint8)
    flat = img.reshape(-1, 4)
    for i in range(count):
        flat[i] = (i % 256, (i * 7) % 256, (i * 13) % 256 // 2 + 64, 255)
    return img


def test_entity_metrics() -> None:
    mob = fake_mob()
    metrics = validate(mob, ENTITY).metrics
    assert metrics.width == 64
    assert metrics.height == 32
    assert metrics.coverage == np.count_nonzero(mob[..., 3]) / (64 * 32)
    assert metrics.color_count is not None
    assert metrics.contrast is not None
    assert metrics.orphan_pixels is None
    assert metrics.components is None
    assert metrics.symmetry is None
    assert metrics.tiling_score is None
    assert metrics.silhouette_iou is None


def test_item_and_block_metrics_have_no_size() -> None:
    from helpers.vanilla import fake_ore, fake_sword  # noqa: PLC0415

    for img, kind in ((fake_sword(), TextureKind.ITEM), (fake_ore(), TextureKind.BLOCK)):
        metrics = validate(img, ValidationContext(kind=kind)).metrics
        assert metrics.width is None
        assert metrics.height is None


def test_entity_has_no_item_or_block_issues() -> None:
    sparse = np.zeros((32, 64, 4), dtype=np.uint8)
    sparse[0, 0] = (200, 30, 30, 255)
    sparse[10, 40] = (30, 30, 200, 255)
    codes = {issue.code for issue in validate(sparse, ENTITY).issues}
    assert not codes & {"ORPHANS", "FRAGMENTED", "TOO_SMALL", "SILHOUETTE_LOSS", "NOT_SEAMLESS"}


def test_too_many_colors_is_a_warning_for_entities() -> None:
    report = validate(_many_colors(t.ENTITY_MAX_COLORS + 1), ENTITY)
    issues = [issue for issue in report.issues if issue.code == "TOO_MANY_COLORS"]
    assert len(issues) == 1
    assert issues[0].severity is Severity.WARNING
    assert report.passed


def test_entity_color_limit_is_inclusive() -> None:
    report = validate(_many_colors(t.ENTITY_MAX_COLORS), ENTITY)
    assert "TOO_MANY_COLORS" not in {issue.code for issue in report.issues}


def test_an_explicit_max_colors_still_wins() -> None:
    ctx = ValidationContext(kind=TextureKind.ENTITY, max_colors=4, expect_seamless=False)
    report = validate(fake_mob(), ctx)
    issues = [issue for issue in report.issues if issue.code == "TOO_MANY_COLORS"]
    assert issues
    assert issues[0].severity is Severity.ERROR
