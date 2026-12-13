"""Small spec builders shared by the pipeline tests."""

from pathlib import Path
from typing import Any

from texture_gen.domain.spec import TextureSpec

ORE_PALETTE: dict[str, Any] = {
    "preset": "vanilla_stone",
    "accents": [{"base": "#3fd4c8", "steps": 4}],
}


def block_spec(**overrides: Any) -> TextureSpec:
    data: dict[str, Any] = {
        "name": "cyan_ore",
        "kind": "block",
        "mode": "describe",
        "seed": 42,
        "palette": ORE_PALETTE,
        "faces": {"all": {"generator": "ore", "params": {"clusters": 4}}},
    }
    return TextureSpec.model_validate(data | overrides)


def item_reference_spec(path: Path, **overrides: Any) -> TextureSpec:
    data: dict[str, Any] = {
        "name": "ember_sword",
        "kind": "item",
        "mode": "reference",
        "reference": {"path": str(path)},
        "palette": {"extract": True},
    }
    return TextureSpec.model_validate(data | overrides)


def block_reference_spec(path: Path, **overrides: Any) -> TextureSpec:
    data: dict[str, Any] = {
        "name": "mossy_block",
        "kind": "block",
        "mode": "reference",
        "reference": {"path": str(path)},
        "palette": {"extract": True},
    }
    return TextureSpec.model_validate(data | overrides)


def item_describe_spec() -> TextureSpec:
    return TextureSpec.model_validate(
        {
            "name": "iron_sword",
            "kind": "item",
            "mode": "describe",
            "palette": {"preset": "vanilla_iron"},
            "shape": {"template": "sword"},
        }
    )
