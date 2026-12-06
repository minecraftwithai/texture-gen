"""Shared spec examples for the domain tests (PLAN §3.4)."""

from typing import Any

import pytest

DESCRIBE_BLOCK_EXAMPLE: dict[str, Any] = {
    "name": "cyan_ore",
    "kind": "block",
    "size": 16,
    "seed": 42,
    "mode": "describe",
    "palette": {"preset": "vanilla_stone", "accents": [{"base": "#3fd4c8", "steps": 4}]},
    "faces": {
        "all": {
            "generator": "ore",
            "params": {"base": "stone", "clusters": 4, "cluster_size": [2, 4]},
        }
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

DESCRIBE_ITEM_EXAMPLE: dict[str, Any] = {
    "name": "ruby_sword",
    "kind": "item",
    "mode": "describe",
    "palette": {"accents": [{"base": "#c0283a", "steps": 5, "hue_shift": 0.1}]},
    "shape": {"template": "sword", "params": {"head_material": 0}},
    "post": {"outline": "single", "outline_color": "#2a1010cc"},
}


@pytest.fixture
def describe_block() -> dict[str, Any]:
    return dict(DESCRIBE_BLOCK_EXAMPLE)


@pytest.fixture
def reference_item() -> dict[str, Any]:
    return dict(REFERENCE_ITEM_EXAMPLE)


@pytest.fixture
def describe_item() -> dict[str, Any]:
    return dict(DESCRIBE_ITEM_EXAMPLE)
