import json
from typing import Any

import pytest
from pydantic import ValidationError

from texture_gen.domain.color import Color, PaletteSpec
from texture_gen.domain.spec import (
    DownscaleSpec,
    ExportSpec,
    PostSpec,
    ReferenceSpec,
    TextureSpec,
)
from texture_gen.domain.types import LightDirection, Mode, TextureKind


def _error_locs(exc: pytest.ExceptionInfo[ValidationError]) -> list[tuple[str | int, ...]]:
    return [tuple(err["loc"]) for err in exc.value.errors()]


# --- CA1 -------------------------------------------------------------------------------------
def test_compose_block_example_validates(compose_block: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(compose_block)
    assert spec.kind is TextureKind.BLOCK
    assert spec.mode is Mode.COMPOSE
    assert spec.compose is not None
    assert spec.compose.legend["c"] == Color("#3fd4c8")
    assert spec.export is not None
    assert spec.export.modid == "meumod"


def test_reference_item_example_validates(reference_item: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(reference_item)
    assert spec.reference is not None
    assert spec.reference.path.name == "ember_sword.png"
    assert spec.downscale.method == "mode"
    assert spec.post.light_direction is LightDirection.TOP_LEFT


def test_examples_validate_from_json(
    compose_block: dict[str, Any], reference_item: dict[str, Any]
) -> None:
    for example in (compose_block, reference_item):
        TextureSpec.model_validate_json(json.dumps(example))


def test_compose_item_validates(compose_item: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(compose_item)
    assert spec.post.outline_color == Color("#2a1010cc")


def test_minimal_spec_gets_defaults() -> None:
    spec = TextureSpec.model_validate(
        {
            "name": "stone",
            "kind": "block",
            "mode": "reference",
            "reference": {"path": "refs/stone.png"},
        }
    )
    assert spec.size == 16
    assert spec.seed == 0
    assert spec.downscale == DownscaleSpec()
    assert spec.palette == PaletteSpec()
    assert spec.post == PostSpec()
    assert spec.export is None
    assert spec.edits == {}


@pytest.mark.parametrize("size", [1, 16, 24, 32, 48, 64, 128, 512, 4096])
def test_accepted_sizes(compose_block: dict[str, Any], size: int) -> None:
    assert TextureSpec.model_validate(compose_block | {"size": size}).size == size


# --- CA2 -------------------------------------------------------------------------------------
def test_reference_mode_requires_reference(reference_item: dict[str, Any]) -> None:
    del reference_item["reference"]
    with pytest.raises(ValidationError, match="reference") as exc:
        TextureSpec.model_validate(reference_item)
    assert _error_locs(exc) == [("reference",)]


@pytest.mark.parametrize("name", ["cyan ore", "CyanOre", "cyan-ore", ""])
def test_invalid_name(compose_block: dict[str, Any], name: str) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(compose_block | {"name": name})
    assert _error_locs(exc) == [("name",)]


@pytest.mark.parametrize("size", [0, -16, 4097])
def test_invalid_size(compose_block: dict[str, Any], size: int) -> None:
    with pytest.raises(ValidationError, match=r"4096|greater than or equal to 1") as exc:
        TextureSpec.model_validate(compose_block | {"size": size})
    assert _error_locs(exc) == [("size",)]


def test_extra_field(compose_block: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(compose_block | {"colour": "red"})
    assert _error_locs(exc) == [("colour",)]
    assert exc.value.errors()[0]["type"] == "extra_forbidden"


def test_extra_field_in_nested_model(compose_block: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(compose_block | {"post": {"glow": True}})
    assert _error_locs(exc) == [("post", "glow")]


def test_compose_mode_rejects_reference(compose_block: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(compose_block | {"reference": {"path": "a.png"}})
    assert _error_locs(exc) == [("reference",)]


@pytest.mark.parametrize(
    "removed",
    [
        {"mode": "describe", "faces": {"all": {"generator": "stone"}}},
        {"mode": "describe"},
        {"faces": {"all": {"generator": "stone"}}},
        {"shape": {"template": "sword"}},
    ],
)
def test_the_removed_mode_says_what_to_use(
    compose_block: dict[str, Any], removed: dict[str, Any]
) -> None:
    """SPEC-022 CA10."""
    with pytest.raises(ValidationError, match=r"was removed \(SPEC-022\).*mode='compose'"):
        TextureSpec.model_validate(compose_block | removed)


def test_specs_saved_before_the_removal_still_load(compose_block: dict[str, Any]) -> None:
    """Older .spec.json files have these two fields, empty."""
    old = compose_block | {"faces": {}, "shape": None}
    assert TextureSpec.model_validate(old) == TextureSpec.model_validate(compose_block)


def test_outline_single_requires_color() -> None:
    with pytest.raises(ValidationError, match="outline_color"):
        PostSpec.model_validate({"outline": "single"})


def test_outline_color_only_with_single() -> None:
    with pytest.raises(ValidationError, match="outline_color"):
        PostSpec.model_validate({"outline": "darken_base", "outline_color": "#202020"})


@pytest.mark.parametrize("modid", ["Meu Mod", "", "mod!"])
def test_invalid_modid(modid: str) -> None:
    with pytest.raises(ValidationError) as exc:
        ExportSpec.model_validate({"modid": modid, "root": "./out"})
    assert _error_locs(exc) == [("modid",)]


def test_error_messages_point_to_fix(reference_item: dict[str, Any]) -> None:
    del reference_item["reference"]
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(reference_item)
    message = exc.value.errors()[0]["msg"]
    assert "mode='reference'" in message
    assert "reference.path" in message


# --- CA3 -------------------------------------------------------------------------------------
def _undocumented_properties(schema: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    definitions: dict[str, Any] = {"<root>": schema, **schema.get("$defs", {})}
    for def_name, definition in definitions.items():
        for prop_name, prop in definition.get("properties", {}).items():
            if not prop.get("description"):
                missing.append(f"{def_name}.{prop_name}")
    return missing


def test_json_schema_is_valid_json() -> None:
    schema = TextureSpec.json_schema()
    assert json.loads(json.dumps(schema)) == schema
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False


def test_every_schema_field_has_description() -> None:
    assert _undocumented_properties(TextureSpec.json_schema()) == []


def test_every_schema_model_has_description() -> None:
    schema = TextureSpec.json_schema()
    assert schema.get("description")
    undocumented = [n for n, d in schema["$defs"].items() if not d.get("description")]
    assert undocumented == []


def test_schema_documents_face_override() -> None:
    faces = TextureSpec.json_schema()["$defs"]["ComposeSpec"]["properties"]["faces"]
    assert "overrides" in faces["description"]


def test_schema_has_no_generators() -> None:
    """SPEC-022 CA10."""
    schema = TextureSpec.json_schema()
    assert not {"faces", "shape"} & set(schema["properties"])
    assert not {"FaceSpec", "ShapeSpec"} & set(schema["$defs"])
    assert "describe" not in schema["$defs"]["Mode"]["enum"]


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("fixture", ["compose_block", "reference_item", "compose_item"])
def test_json_round_trip(fixture: str, request: pytest.FixtureRequest) -> None:
    spec = TextureSpec.model_validate(request.getfixturevalue(fixture))
    assert TextureSpec.model_validate_json(spec.model_dump_json()) == spec


def test_round_trip_with_every_field_set() -> None:
    spec = TextureSpec(
        name="full",
        kind=TextureKind.BLOCK,
        size=32,
        seed=7,
        mode=Mode.REFERENCE,
        reference=ReferenceSpec.model_validate(
            {"path": "refs/a.png", "background": "border_flood", "crop": "center", "padding": 0.1}
        ),
        downscale=DownscaleSpec(method="box", preserve_edges=False),
        palette=PaletteSpec.model_validate(
            {"preset": "vanilla_stone", "extract": True, "max_colors": 12, "ramp_hue_shift": 0.2}
        ),
        post=PostSpec.model_validate(
            {"tiling": "none", "outline": "single", "outline_color": "#101820", "clamp": False}
        ),
        export=ExportSpec.model_validate(
            {"modid": "my.mod-x", "root": "/tmp/out", "overwrite": True, "dry_run": True}
        ),
    )
    assert TextureSpec.model_validate_json(spec.model_dump_json()) == spec


# --- CA6 -------------------------------------------------------------------------------------
def test_spec_is_immutable(compose_block: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(compose_block)
    with pytest.raises(ValidationError):
        spec.name = "other"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        spec.post.max_colors = 3  # type: ignore[misc]
    with pytest.raises(ValidationError):
        spec.compose.layers = ()  # type: ignore[misc, union-attr]


def test_negative_seed_is_rejected() -> None:
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        TextureSpec.model_validate(
            {
                "name": "stone",
                "kind": "block",
                "mode": "reference",
                "seed": -1,
                "reference": {"path": "refs/stone.png"},
            }
        )
