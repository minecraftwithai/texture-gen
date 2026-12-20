"""SPEC-019 CA1/CA4: color groups of a reference, fitting them to a canvas, color distance."""

import numpy as np
import pytest

from conftest import GoldenCheck
from fixtures.images import circle_mask
from helpers.reference import BLUE, RED, YELLOW, disc_on_blue
from texture_gen.core.reference import (
    analysis_sheet,
    cluster_colors,
    fit_labels,
    reference_distance,
)
from texture_gen.domain.color import Color


def _close(color: Color, rgb: tuple[int, int, int]) -> bool:
    return max(abs(a - b) for a, b in zip(color.rgba[:3], rgb, strict=True)) <= 2


def test_groups_are_numbered_by_area_and_background_is_minus_one() -> None:
    img = disc_on_blue()
    img[:4, :4, 3] = 0
    clusters = cluster_colors(img, 3)
    assert len(clusters.colors) == 3
    assert _close(clusters.colors[0], BLUE)
    assert _close(clusters.colors[1], RED)
    assert _close(clusters.colors[2], YELLOW)
    assert clusters.shares[0] > clusters.shares[1] > clusters.shares[2]
    assert pytest.approx(sum(clusters.shares)) == 1.0
    assert (clusters.labels[:4, :4] == -1).all()
    assert clusters.labels[32, 32] == 2
    assert clusters.labels[32, 16] == 1


def test_clustering_is_deterministic_and_caps_k() -> None:
    img = disc_on_blue()
    first = cluster_colors(img, 3)
    again = cluster_colors(img, 3)
    assert first.colors == again.colors
    assert np.array_equal(first.labels, again.labels)
    assert len(cluster_colors(img, 8).colors) == 3


def test_large_images_are_reduced_before_clustering() -> None:
    big = np.repeat(np.repeat(disc_on_blue(), 8, axis=0), 8, axis=1)
    clusters = cluster_colors(big, 3)
    assert clusters.labels.shape == big.shape[:2]
    assert _close(clusters.colors[1], RED)


def test_fit_labels_keeps_the_shape() -> None:
    clusters = cluster_colors(disc_on_blue(), 3)
    small = fit_labels(clusters.labels, 16, 16, 3)
    assert small.shape == (16, 16)
    disc = np.isin(small, [1, 2])
    expected = circle_mask(16, 5.0)
    iou = (disc & expected).sum() / (disc | expected).sum()
    assert iou >= 0.9


def test_fit_labels_stretches_and_keeps_the_background() -> None:
    labels = np.full((8, 8), -1, dtype=np.int16)
    labels[:, 4:] = 0
    fitted = fit_labels(labels, 3, 6, 1)
    assert fitted.shape == (3, 6)
    assert (fitted[:, :3] == -1).all()
    assert (fitted[:, 3:] == 0).all()


def test_reference_distance() -> None:
    colors = [Color.from_rgba(*BLUE), Color.from_rgba(*RED)]
    img = np.zeros((4, 4, 4), dtype=np.uint8)
    img[..., 3] = 255
    img[:, :2, :3] = BLUE
    img[:, 2:, :3] = RED
    assert reference_distance(img, colors) == pytest.approx(0.0, abs=1e-6)
    img[..., :3] = (60, 200, 60)
    assert reference_distance(img, colors) > 0.2
    img[..., 3] = 0
    assert reference_distance(img, colors) == 0.0


def test_golden_analysis_sheet(golden: GoldenCheck) -> None:
    img = disc_on_blue()
    golden("reference/analysis_sheet", analysis_sheet(img, cluster_colors(img, 3)))
