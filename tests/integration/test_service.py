"""``TextureService`` end to end on disk (SPEC-011: CA1, CA2, CA4 and the other use cases)."""

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from fixtures.images import smooth_noise_block, synthetic_sword
from helpers.specs import block_reference_spec, block_spec, item_describe_spec, item_reference_spec
from texture_gen.application import TextureService
from texture_gen.domain.catalog import GeneratorInfo, PaletteInfo
from texture_gen.domain.color import Color
from texture_gen.domain.export import ExportResult
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.report import Report, TextureResult
from texture_gen.domain.spec import ExportSpec, TextureSpec
from texture_gen.domain.types import TextureKind
from texture_gen.errors import ExportError, GenerationError, SpecError

MOSS = ("#2f3d24", "#46593a", "#5f7a4f", "#7d9a66", "#a3bd88")


def _png(path: Path, img: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img).save(path)
    return path


def _pixels(path: Path) -> np.ndarray:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGBA"))


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(workdir=tmp_path / "out")


@pytest.fixture
def sword_ref(tmp_path: Path) -> Path:
    return _png(tmp_path / "refs" / "sword.png", synthetic_sword(256))


@pytest.fixture
def moss_ref(tmp_path: Path) -> Path:
    return _png(tmp_path / "refs" / "moss.png", smooth_noise_block(MOSS, size=64))


def _check_outputs(result: TextureResult, folder: Path, name: str, size: int = 16) -> None:
    assert result.preview_paths == (folder / f"{name}_preview.png",)
    for path in (*result.texture_paths, *result.preview_paths):
        assert path.is_file()
    for path in result.texture_paths:
        assert _pixels(path).shape == (size, size, 4)
    report = Report.model_validate_json((folder / f"{name}.report.json").read_text("utf-8"))
    assert report.to_json() == result.report.to_json()
    spec = TextureSpec.model_validate_json((folder / f"{name}.spec.json").read_text("utf-8"))
    assert spec == result.report.spec


# --------------------------------------------------------------------------- CA1


def test_reference_item(service: TextureService, tmp_path: Path, sword_ref: Path) -> None:
    result = service.generate(item_reference_spec(sword_ref))
    folder = tmp_path / "out" / "ember_sword"
    assert result.texture_paths == (folder / "ember_sword.png",)
    _check_outputs(result, folder, "ember_sword")
    assert result.report.metrics.silhouette_iou is not None


def test_reference_block(service: TextureService, tmp_path: Path, moss_ref: Path) -> None:
    result = service.generate(block_reference_spec(moss_ref))
    folder = tmp_path / "out" / "mossy_block"
    assert result.texture_paths == (folder / "mossy_block.png",)
    _check_outputs(result, folder, "mossy_block")


def test_describe_block_with_faces(service: TextureService, tmp_path: Path) -> None:
    spec = block_spec(
        name="ore_column",
        faces={"top": {"generator": "stone"}, "side": {"generator": "ore"}},
        size=32,
    )
    result = service.generate(spec)
    folder = tmp_path / "out" / "ore_column"
    assert result.texture_paths == (folder / "ore_column_top.png", folder / "ore_column_side.png")
    _check_outputs(result, folder, "ore_column", size=32)


def test_describe_item_is_not_available_yet(service: TextureService) -> None:
    with pytest.raises(GenerationError, match="SPEC-006"):
        service.generate(item_describe_spec())


def test_missing_reference_names_the_stage(service: TextureService, tmp_path: Path) -> None:
    with pytest.raises(GenerationError) as info:
        service.generate(item_reference_spec(tmp_path / "nope.png"))
    assert info.value.stage == "load_reference"
    assert "reference image not found" in str(info.value)


# --------------------------------------------------------------------------- CA2


@pytest.mark.parametrize("kind", ["item", "block", "describe"])
def test_spec_json_reproduces_the_texture(
    kind: str,
    tmp_path: Path,
    sword_ref: Path,
    moss_ref: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    relative = Path("refs") / (sword_ref.name if kind == "item" else moss_ref.name)
    spec = {
        "item": lambda: item_reference_spec(relative),
        "block": lambda: block_reference_spec(relative),
        "describe": block_spec,
    }[kind]()
    first = TextureService(workdir=tmp_path / "a").generate(spec)
    folder = first.texture_paths[0].parent
    saved = TextureSpec.model_validate_json((folder / f"{spec.name}.spec.json").read_text())

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    second = TextureService(workdir=tmp_path / "b").generate(saved)

    for a, b in zip(first.texture_paths, second.texture_paths, strict=True):
        assert a.read_bytes() == b.read_bytes()
    assert first.report.to_json() == second.report.to_json()


# --------------------------------------------------------------------------- CA4


def test_patch_updates_texture_preview_and_report(service: TextureService) -> None:
    result = service.generate(block_spec(faces={"all": {"generator": "stone"}}))
    texture = result.texture_paths[0]
    preview_before = result.preview_paths[0].read_bytes()
    assert result.report.metrics.orphan_pixels == 0

    patched = service.patch(texture, [PixelEdit(x=5, y=5, color=Color("#ff00ff"))])

    assert tuple(_pixels(texture)[5, 5]) == (255, 0, 255, 255)
    assert patched.texture_paths == result.texture_paths
    assert patched.preview_paths[0].read_bytes() != preview_before
    assert patched.report.metrics.orphan_pixels == 1
    saved = Report.model_validate_json(texture.with_name("cyan_ore.report.json").read_text("utf-8"))
    assert saved.to_json() == patched.report.to_json()


def test_patch_one_face_keeps_the_others(service: TextureService) -> None:
    spec = block_spec(faces={"top": {"generator": "stone"}, "side": {"generator": "stone"}})
    top, side = service.generate(spec).texture_paths
    side_before = side.read_bytes()
    patched = service.patch(top, [PixelEdit(x=0, y=0, color="transparent")], spec=spec)
    assert _pixels(top)[0, 0, 3] == 0
    assert side.read_bytes() == side_before
    assert patched.texture_paths == (top, side)


def test_patch_without_sidecar_needs_a_spec(service: TextureService, tmp_path: Path) -> None:
    lone = _png(tmp_path / "lone" / "thing.png", np.zeros((16, 16, 4), np.uint8))
    with pytest.raises(SpecError, match=r"thing\.spec\.json"):
        service.patch(lone, [PixelEdit(x=0, y=0, color="transparent")])


def test_patch_rejects_a_file_of_another_spec(service: TextureService) -> None:
    texture = service.generate(block_spec()).texture_paths[0]
    other = block_spec(name="other_ore")
    with pytest.raises(SpecError, match="other_ore"):
        service.patch(texture, [], spec=other)


def test_validate_reads_a_png(service: TextureService) -> None:
    texture = service.generate(block_spec()).texture_paths[0]
    report = service.validate(texture, TextureKind.BLOCK)
    assert report.spec is None
    assert report.metrics.tiling_score is not None


def test_validate_missing_file(service: TextureService, tmp_path: Path) -> None:
    with pytest.raises(SpecError, match="texture not found"):
        service.validate(tmp_path / "missing.png", TextureKind.ITEM)


# --------------------------------------------------------------------------- catalog and export


def test_schema_generators_and_palettes(service: TextureService) -> None:
    assert service.schema() == TextureSpec.json_schema()
    generators = service.generators()
    assert all(isinstance(g, GeneratorInfo) for g in generators)
    assert {"stone", "ore"} <= {g.name for g in generators}
    palettes = service.palettes()
    assert all(isinstance(p, PaletteInfo) for p in palettes)
    assert "vanilla_stone" in [p.name for p in palettes]
    json.dumps([p.model_dump(mode="json") for p in palettes])


def test_export_without_exporter(service: TextureService, tmp_path: Path) -> None:
    result = service.generate(block_spec())
    with pytest.raises(ExportError, match="SPEC-010"):
        service.export(result, ExportSpec(modid="meumod", root=tmp_path))


def test_export_delegates_to_the_exporter(tmp_path: Path) -> None:
    class FakeExporter:
        def __init__(self) -> None:
            self.calls: list[tuple[TextureResult, ExportSpec]] = []

        def export(self, result: TextureResult, export: ExportSpec) -> ExportResult:
            self.calls.append((result, export))
            return ExportResult(created=result.texture_paths)

    exporter = FakeExporter()
    service = TextureService(workdir=tmp_path / "out", exporter=exporter)
    result = service.generate(block_spec())
    target = ExportSpec(modid="meumod", root=tmp_path)
    assert service.export(result, target).created == result.texture_paths
    assert exporter.calls == [(result, target)]


def test_rembg_is_registered() -> None:
    from texture_gen.core.preprocess import list_removers  # noqa: PLC0415

    assert "rembg" in list_removers()


# --------------------------------------------------------------------------- convert (SPEC-013)


def test_convert_builds_a_reference_spec(service: TextureService, sword_ref: Path) -> None:
    result = service.convert(sword_ref, TextureKind.ITEM, "ember_sword", max_colors=5)
    spec = result.report.spec
    assert spec is not None
    assert spec.mode == "reference"
    assert spec.reference is not None
    assert spec.reference.path == sword_ref
    assert spec.palette.extract
    assert spec.palette.max_colors == 5
    assert result.texture_paths[0].name == "ember_sword.png"


def test_convert_with_a_bad_name_is_a_spec_error(service: TextureService, sword_ref: Path) -> None:
    with pytest.raises(SpecError, match="name"):
        service.convert(sword_ref, TextureKind.ITEM, "Ember Sword")


# --------------------------------------------------------------------------- vanilla (SPEC-016)


@pytest.fixture
def vanilla_service(tmp_path: Path) -> TextureService:
    from helpers.vanilla import install  # noqa: PLC0415
    from texture_gen.infra.vanilla import VanillaLibrary  # noqa: PLC0415

    install(tmp_path / ".minecraft", "1.0", "2020-01-01T00:00:00+00:00")
    install(tmp_path / ".minecraft", "2.0", "2021-01-01T00:00:00+00:00")
    library = VanillaLibrary(tmp_path / ".minecraft", tmp_path / "cache", fetch=_no_web)
    return TextureService(workdir=tmp_path / "out", vanilla=library)


def _no_web(url: str) -> bytes:
    raise AssertionError(url)


RUBY_ORE = {
    "name": "ruby_ore",
    "kind": "block",
    "mode": "vanilla",
    "vanilla": {
        "texture": "block/diamond_ore",
        "base": "block/stone",
        "recolor": [{"to": "#d01c3a"}],
    },
}


def test_vanilla_generate_pins_the_version_and_reproduces(
    vanilla_service: TextureService, tmp_path: Path
) -> None:
    first = vanilla_service.generate(TextureSpec.model_validate(RUBY_ORE))
    folder = tmp_path / "out" / "ruby_ore"
    _check_outputs(first, folder, "ruby_ore")
    saved = TextureSpec.model_validate_json((folder / "ruby_ore.spec.json").read_text("utf-8"))
    assert saved.vanilla is not None
    assert saved.vanilla.version == "2.0"
    texture_bytes = first.texture_paths[0].read_bytes()
    again = vanilla_service.generate(saved)
    assert again.texture_paths[0].read_bytes() == texture_bytes


def test_vanilla_patch_keeps_working(vanilla_service: TextureService) -> None:
    result = vanilla_service.generate(TextureSpec.model_validate(RUBY_ORE))
    patched = vanilla_service.patch(
        result.texture_paths[0], [PixelEdit(x=0, y=0, color=Color("#ff00ff"))]
    )
    assert patched.report.metrics.orphan_pixels is not None


def test_vanilla_catalog(vanilla_service: TextureService) -> None:
    listing = vanilla_service.vanilla_textures(contains="ore")
    assert listing.version == "2.0"
    assert listing.textures == ("block/diamond_ore",)
    info = vanilla_service.vanilla_texture("block/diamond_ore", version="1.0")
    assert info.version == "1.0"
    assert info.size == 16
    assert info.colors[0].pixels >= info.colors[-1].pixels
    assert sum(c.pixels for c in info.colors) == 256
    assert info.preview_path.is_file()


# --------------------------------------------------------------------------- entities (SPEC-017)

RUBY_MOB = {
    "name": "ruby_mob",
    "kind": "entity",
    "mode": "vanilla",
    "vanilla": {
        "texture": "entity/test_mob/test_mob",
        "recolor": [
            {"source": "#57a83a", "to": "#b0283a"},
            {"source": "#4aedd9", "to": "#1c2440", "area": [16, 16, 24, 16]},
        ],
    },
}


def test_entity_generate_keeps_size_and_reproduces(
    vanilla_service: TextureService, tmp_path: Path
) -> None:
    first = vanilla_service.generate(TextureSpec.model_validate(RUBY_MOB))
    folder = tmp_path / "out" / "ruby_mob"
    assert first.texture_paths == (folder / "ruby_mob.png",)
    assert first.preview_paths == (folder / "ruby_mob_preview.png",)
    assert first.preview_paths[0].is_file()
    assert _pixels(first.texture_paths[0]).shape == (32, 64, 4)
    report = Report.model_validate_json((folder / "ruby_mob.report.json").read_text("utf-8"))
    assert report.to_json() == first.report.to_json()
    assert first.report.metrics.width == 64
    assert first.report.metrics.height == 32
    saved = TextureSpec.model_validate_json((folder / "ruby_mob.spec.json").read_text("utf-8"))
    assert saved.vanilla is not None
    assert saved.vanilla.version == "2.0"
    again = vanilla_service.generate(saved)
    assert again.texture_paths[0].read_bytes() == first.texture_paths[0].read_bytes()


def test_entity_patch_bounds(vanilla_service: TextureService) -> None:
    result = vanilla_service.generate(TextureSpec.model_validate(RUBY_MOB))
    texture = result.texture_paths[0]
    patched = vanilla_service.patch(texture, [PixelEdit(x=63, y=31, color=Color("#ff00ff"))])
    assert patched.report.metrics.width == 64
    with Image.open(texture) as png:
        assert png.convert("RGBA").getpixel((63, 31)) == (255, 0, 255, 255)
    with pytest.raises(SpecError, match=r"64x32"):
        vanilla_service.patch(texture, [PixelEdit(x=64, y=0, color=Color("#ff00ff"))])
    with pytest.raises(SpecError, match=r"64x32"):
        vanilla_service.patch(texture, [PixelEdit(x=0, y=32, color=Color("#ff00ff"))])


def test_entity_validate_and_convert(vanilla_service: TextureService, sword_ref: Path) -> None:
    result = vanilla_service.generate(TextureSpec.model_validate(RUBY_MOB))
    report = vanilla_service.validate(result.texture_paths[0], TextureKind.ENTITY)
    assert report.metrics.width == 64
    assert "ORPHANS" not in {issue.code for issue in report.issues}
    with pytest.raises(SpecError, match=r"mode='vanilla'"):
        vanilla_service.convert(sword_ref, TextureKind.ENTITY, "mob")


def test_entity_catalog(vanilla_service: TextureService) -> None:
    listing = vanilla_service.vanilla_textures(kind="entity")
    assert listing.textures == ("entity/test_mob/test_mob",)
    info = vanilla_service.vanilla_texture("entity/test_mob/test_mob")
    assert info.size == 64
    assert info.preview_path.is_file()
    with Image.open(info.preview_path) as png:
        assert png.size[0] >= 64 * 8


def test_download_goes_through_the_library(tmp_path: Path) -> None:
    from helpers.vanilla import install, version_json  # noqa: PLC0415
    from texture_gen.infra.vanilla import VanillaLibrary  # noqa: PLC0415

    data = install(tmp_path / ".minecraft", "1.0", "2020-01-01T00:00:00+00:00", jar=False)
    url = version_json("1.0", "x", "release", data)["downloads"]["client"]["url"]  # type: ignore[index]
    library = VanillaLibrary(tmp_path / ".minecraft", tmp_path / "cache", fetch=lambda u: data)
    service = TextureService(workdir=tmp_path / "out", vanilla=library)
    result = service.download_minecraft("1.0")
    assert result.version == "1.0"
    assert result.path.is_file()
    assert url.startswith("https://piston-data.mojang.com/")


def test_compose_block_pins_the_version_and_reproduces(vanilla_service: TextureService) -> None:
    """SPEC-018 CA7/CA8: compose with a vanilla pattern, pinned version, byte-for-byte replay."""
    from helpers.compose import STONE_BLOCK, compose_spec  # noqa: PLC0415

    first = vanilla_service.generate(compose_spec(STONE_BLOCK))
    assert first.report.spec is not None
    assert first.report.spec.compose is not None
    assert first.report.spec.compose.version == "2.0"
    assert first.report.passed
    saved = first.texture_paths[0].with_name("ruby_bricks.spec.json")
    replay = vanilla_service.generate(TextureSpec.model_validate_json(saved.read_text("utf-8")))
    assert replay.texture_paths[0].read_bytes() == first.texture_paths[0].read_bytes()


def test_compose_item_without_vanilla_patterns_needs_no_game(service: TextureService) -> None:
    from helpers.compose import GEM_ITEM, compose_spec  # noqa: PLC0415

    result = service.generate(compose_spec(GEM_ITEM))
    assert result.report.passed
    assert result.report.spec is not None
    assert result.report.spec.compose is not None
    assert result.report.spec.compose.version is None
    assert _pixels(result.texture_paths[0]).shape == (16, 16, 4)


def test_analyze_reference_writes_a_preview(service: TextureService, tmp_path: Path) -> None:
    """SPEC-019 CA2."""
    from helpers.reference import save_reference  # noqa: PLC0415

    path = save_reference(tmp_path / "refs")
    analysis = service.analyze_reference(path, colors=3, kind=TextureKind.BLOCK)
    assert [c.index for c in analysis.colors] == [0, 1, 2]
    assert analysis.colors[0].share > analysis.colors[1].share
    assert analysis.preview_path.is_file()
    item = service.analyze_reference(path, colors=3)
    assert len(item.colors) == 2  # the blue background is removed for items


def test_guided_compose_reproduces(service: TextureService, tmp_path: Path) -> None:
    """SPEC-019 CA7 through the service (the saved spec replays byte for byte)."""
    from helpers.reference import guided_item, save_reference  # noqa: PLC0415

    path = save_reference(tmp_path / "refs")
    first = service.generate(TextureSpec.model_validate(guided_item(path)))
    assert first.report.metrics.reference_distance is not None
    saved = first.texture_paths[0].with_name("disc_gem.spec.json")
    replay = service.generate(TextureSpec.model_validate_json(saved.read_text("utf-8")))
    assert replay.texture_paths[0].read_bytes() == first.texture_paths[0].read_bytes()


def test_models_list_the_face_rectangles(service: TextureService) -> None:
    """SPEC-020 CA8."""
    models = {info.name: info for info in service.models()}
    assert sorted(models) == ["creeper", "iron_golem", "zombie"]
    creeper = models["creeper"]
    assert (creeper.width, creeper.height, creeper.texture) == (64, 32, "entity/creeper/creeper")
    head = next(part for part in creeper.parts if part.name == "head")
    assert head.cubes[0].faces["front"] == (8, 8, 8, 8)
    assert head.cubes[0].sides == (0, 8, 32, 8)


def test_entity_compose_writes_the_emissive_layer(service: TextureService) -> None:
    """SPEC-020 CA6 through the service."""
    from helpers.entity import frost_creeper, single_part  # noqa: PLC0415

    result = service.generate(TextureSpec.model_validate(frost_creeper()))
    names = [path.name for path in result.texture_paths]
    assert names == ["frost_creeper.png", "frost_creeper_emissive.png"]
    assert _pixels(result.texture_paths[0]).shape == (32, 64, 4)
    glow = _pixels(result.texture_paths[1])
    assert int((glow[..., 3] > 0).sum()) == 4
    plain = service.generate(TextureSpec.model_validate(single_part("head") | {"name": "plain"}))
    assert [path.name for path in plain.texture_paths] == ["plain.png"]


def test_new_model_round_trip(service: TextureService) -> None:
    """SPEC-021 CA3 and CA5: a crab (a shape the game has not) with a Blockbench project."""
    import base64  # noqa: PLC0415

    from helpers.custom_model import crab  # noqa: PLC0415

    result = service.generate(TextureSpec.model_validate(crab()))
    assert result.report.metrics.uv_coverage == 1.0
    assert _pixels(result.texture_paths[0]).shape == (32, 64, 4)
    assert result.model_path is not None
    assert result.model_path.name == "ruby_crab.bbmodel"
    project = json.loads(result.model_path.read_text(encoding="utf-8"))
    source = project["textures"][0]["source"].removeprefix("data:image/png;base64,")
    assert base64.b64decode(source) == result.texture_paths[0].read_bytes()
    saved = json.loads((result.model_path.parent / "ruby_crab.spec.json").read_text())
    cubes = [c for part in saved["compose"]["model"]["parts"] for c in part["cubes"]]
    assert all(cube["uv"] is not None for cube in cubes)
    replay = service.generate(TextureSpec.model_validate(saved))
    assert replay.texture_paths[0].read_bytes() == result.texture_paths[0].read_bytes()


def test_vanilla_model_also_gets_a_bbmodel(service: TextureService) -> None:
    """SPEC-021 CA5."""
    from helpers.entity import frost_creeper  # noqa: PLC0415

    result = service.generate(TextureSpec.model_validate(frost_creeper()))
    assert result.model_path is not None
    assert result.model_path.is_file()
