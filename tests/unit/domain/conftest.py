"""Shared spec examples for the domain tests (PLAN §3.4)."""

from typing import Any

import pytest

COMPOSE_BLOCK_EXAMPLE: dict[str, Any] = {
    "name": "cyan_ore",
    "kind": "block",
    "size": 16,
    "seed": 42,
    "mode": "compose",
    "compose": {
        "materials": {"stone": {"color": "#79797e", "pattern": "noise"}},
        "legend": {"c": "#3fd4c8"},
        "layers": [
            {"material": "stone"},
            {"shape": {"type": "grid", "x": 4, "y": 4, "rows": [".cc.", "cccc", ".cc."]}},
        ],
    },
    "post": {"tiling": "seamless", "light_direction": "top_left", "max_colors": 8},
    "export": {"modid": "meumod", "root": "./out"},
}

REFERENCE_ITEM_EXAMPLE: dict[str, Any] = {
    "name": "ember_sword",
    "kind": "item",
    "size": 16,
    "mode": "reference",
    "reference": {"path": "refs/ember_sword.png", "background": "auto", "crop": "auto"},
    "downscale": {"method": "mode", "preserve_edges": True},
    "palette": {"extract": True, "max_colors": 6, "ramp_hue_shift": 0.08},
    "post": {"outline": "darken_base", "remove_orphans": True, "light_direction": "top_left"},
}

COMPOSE_ITEM_EXAMPLE: dict[str, Any] = {
    "name": "ruby_sword",
    "kind": "item",
    "mode": "compose",
    "compose": {
        "legend": {"r": "#c0283a"},
        "layers": [{"shape": {"type": "grid", "rows": ["..r", ".r.", "r.."]}}],
    },
    "post": {"outline": "single", "outline_color": "#2a1010cc"},
}


@pytest.fixture
def compose_block() -> dict[str, Any]:
    return dict(COMPOSE_BLOCK_EXAMPLE)


@pytest.fixture
def reference_item() -> dict[str, Any]:
    return dict(REFERENCE_ITEM_EXAMPLE)


@pytest.fixture
def compose_item() -> dict[str, Any]:
    return dict(COMPOSE_ITEM_EXAMPLE)
