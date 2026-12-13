import json
from typing import Any

import pytest
from pydantic import ValidationError

from texture_gen.domain.color import Color, PaletteSpec
from texture_gen.domain.spec import (
    DownscaleSpec,
    ExportSpec,
    FaceSpec,
    PostSpec,
    ReferenceSpec,
    ShapeSpec,
    TextureSpec,
)
from texture_gen.domain.types import Face, LightDirection, Mode, TextureKind


def _error_locs(exc: pytest.ExceptionInfo[ValidationError]) -> list[tuple[str | int, ...]]:
    return [tuple(err["loc"]) for err in exc.value.errors()]


# --- CA1 -------------------------------------------------------------------------------------
def test_describe_block_example_validates(describe_block: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(describe_block)
    assert spec.kind is TextureKind.BLOCK
    assert spec.mode is Mode.DESCRIBE
    assert spec.faces[Face.ALL].generator == "ore"
    assert spec.palette.accents[0].base == Color("#3fd4c8")
    assert spec.export is not None
    assert spec.export.modid == "meumod"


def test_reference_item_example_validates(reference_item: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(reference_item)
    assert spec.reference is not None
    assert spec.reference.path.name == "ember_sword.png"
    assert spec.downscale.method == "mode"
    assert spec.post.light_direction is LightDirection.TOP_LEFT


def test_examples_validate_from_json(
    describe_block: dict[str, Any], reference_item: dict[str, Any]
) -> None:
    for example in (describe_block, reference_item):
        TextureSpec.model_validate_json(json.dumps(example))


def test_describe_item_validates(describe_item: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(describe_item)
    assert spec.shape is not None
    assert spec.shape.template == "sword"
    assert spec.post.outline_color == Color("#2a1010cc")


def test_minimal_spec_gets_defaults() -> None:
    spec = TextureSpec.model_validate(
        {
            "name": "stone",
            "kind": "block",
            "mode": "describe",
            "faces": {"all": {"generator": "stone"}},
        }
    )
    assert spec.size == 16
    assert spec.seed == 0
    assert spec.downscale == DownscaleSpec()
    assert spec.palette == PaletteSpec()
    assert spec.post == PostSpec()
    assert spec.export is None
    assert spec.faces[Face.ALL].params == {}


@pytest.mark.parametrize("size", [16, 32, 64])
def test_accepted_sizes(describe_block: dict[str, Any], size: int) -> None:
    assert TextureSpec.model_validate(describe_block | {"size": size}).size == size


# --- CA2 -------------------------------------------------------------------------------------
def test_reference_mode_requires_reference(reference_item: dict[str, Any]) -> None:
    del reference_item["reference"]
    with pytest.raises(ValidationError, match="reference") as exc:
        TextureSpec.model_validate(reference_item)
    assert _error_locs(exc) == [("reference",)]


@pytest.mark.parametrize("name", ["cyan ore", "CyanOre", "cyan-ore", ""])
def test_invalid_name(describe_block: dict[str, Any], name: str) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(describe_block | {"name": name})
    assert _error_locs(exc) == [("name",)]


def test_invalid_size(describe_block: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(describe_block | {"size": 20})
    assert _error_locs(exc) == [("size",)]


def test_extra_field(describe_block: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(describe_block | {"colour": "red"})
    assert _error_locs(exc) == [("colour",)]
    assert exc.value.errors()[0]["type"] == "extra_forbidden"


def test_extra_field_in_nested_model(describe_block: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(describe_block | {"post": {"glow": True}})
    assert _error_locs(exc) == [("post", "glow")]


def test_describe_block_requires_faces(describe_block: dict[str, Any]) -> None:
    del describe_block["faces"]
    with pytest.raises(ValidationError, match="faces") as exc:
        TextureSpec.model_validate(describe_block)
    assert _error_locs(exc) == [("faces",)]


def test_describe_block_faces_must_cover_top_and_side(describe_block: dict[str, Any]) -> None:
    faces = {"top": {"generator": "stone"}}
    with pytest.raises(ValidationError, match="side") as exc:
        TextureSpec.model_validate(describe_block | {"faces": faces})
    assert _error_locs(exc) == [("faces",)]


def test_describe_block_top_and_side_is_enough(describe_block: dict[str, Any]) -> None:
    faces = {"top": {"generator": "log_top"}, "side": {"generator": "log_side"}}
    spec = TextureSpec.model_validate(describe_block | {"faces": faces})
    assert set(spec.faces) == {Face.TOP, Face.SIDE}


def test_specific_face_alongside_all_is_allowed(describe_block: dict[str, Any]) -> None:
    faces = {"all": {"generator": "stone"}, "top": {"generator": "dirt"}}
    spec = TextureSpec.model_validate(describe_block | {"faces": faces})
    assert spec.faces[Face.TOP].generator == "dirt"


def test_describe_item_requires_shape(describe_item: dict[str, Any]) -> None:
    del describe_item["shape"]
    with pytest.raises(ValidationError, match="shape") as exc:
        TextureSpec.model_validate(describe_item)
    assert _error_locs(exc) == [("shape",)]


def test_item_rejects_faces(describe_item: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(describe_item | {"faces": {"all": {"generator": "stone"}}})
    assert _error_locs(exc) == [("faces",)]


def test_block_rejects_shape(describe_block: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(describe_block | {"shape": {"template": "sword"}})
    assert _error_locs(exc) == [("shape",)]


def test_describe_mode_rejects_reference(describe_block: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(describe_block | {"reference": {"path": "a.png"}})
    assert _error_locs(exc) == [("reference",)]


def test_reference_mode_rejects_faces(reference_item: dict[str, Any]) -> None:
    block = reference_item | {"kind": "block", "faces": {"all": {"generator": "stone"}}}
    with pytest.raises(ValidationError, match="mode='describe'") as exc:
        TextureSpec.model_validate(block)
    assert _error_locs(exc) == [("faces",)]


def test_reference_mode_rejects_shape(reference_item: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="mode='describe'") as exc:
        TextureSpec.model_validate(reference_item | {"shape": {"template": "sword"}})
    assert _error_locs(exc) == [("shape",)]


def test_shape_params_need_template() -> None:
    with pytest.raises(ValidationError, match="params"):
        ShapeSpec.model_validate({"layers": [{"primitive": "rect"}], "params": {"a": 1}})


def test_reference_block_needs_no_faces() -> None:
    spec = TextureSpec.model_validate(
        {"name": "ruby_block", "kind": "block", "mode": "reference", "reference": {"path": "r.png"}}
    )
    assert spec.faces == {}


@pytest.mark.parametrize(
    ("shape", "loc"),
    [
        ({}, ("shape",)),
        ({"template": "sword", "layers": [{"primitive": "rect"}]}, ("shape",)),
    ],
)
def test_shape_needs_template_xor_layers(
    describe_item: dict[str, Any], shape: dict[str, Any], loc: tuple[str, ...]
) -> None:
    with pytest.raises(ValidationError) as exc:
        TextureSpec.model_validate(describe_item | {"shape": shape})
    assert _error_locs(exc) == [loc]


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


@pytest.mark.parametrize("generator", ["Ore", "ore block", ""])
def test_invalid_generator_name(generator: str) -> None:
    with pytest.raises(ValidationError) as exc:
        FaceSpec.model_validate({"generator": generator})
    assert _error_locs(exc) == [("generator",)]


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
    faces = TextureSpec.json_schema()["properties"]["faces"]
    assert "overrides" in faces["description"]


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("fixture", ["describe_block", "reference_item", "describe_item"])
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


def test_shape_with_layers_round_trips(describe_item: dict[str, Any]) -> None:
    layers = [{"primitive": "rect", "p1": [0, 0], "p2": [3, 3], "z": 1}]
    spec = TextureSpec.model_validate(describe_item | {"shape": {"layers": layers}})
    assert spec.shape == ShapeSpec.model_validate({"layers": layers})
    assert TextureSpec.model_validate_json(spec.model_dump_json()) == spec


# --- CA6 -------------------------------------------------------------------------------------
def test_spec_is_immutable(describe_block: dict[str, Any]) -> None:
    spec = TextureSpec.model_validate(describe_block)
    with pytest.raises(ValidationError):
        spec.name = "other"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        spec.post.max_colors = 3  # type: ignore[misc]
    with pytest.raises(ValidationError):
        spec.faces[Face.ALL].generator = "stone"  # type: ignore[misc]


def test_negative_seed_is_rejected() -> None:
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        TextureSpec.model_validate(
            {
                "name": "stone",
                "kind": "block",
                "mode": "describe",
                "seed": -1,
                "faces": {"all": {"generator": "stone"}},
            }
        )
