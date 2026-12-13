import pytest

from texture_gen.errors import (
    ExportError,
    GenerationError,
    ReferenceImageError,
    SpecError,
    TextureGenError,
)


@pytest.mark.parametrize("error", [SpecError, ReferenceImageError, GenerationError, ExportError])
def test_errors_derive_from_base(error: type[TextureGenError]) -> None:
    assert issubclass(error, TextureGenError)
    with pytest.raises(TextureGenError, match="try again"):
        raise error("bad input; try again")


def test_base_error_is_an_exception() -> None:
    assert issubclass(TextureGenError, Exception)


def test_generation_error_carries_the_stage() -> None:
    error = GenerationError("downscale failed", stage="downscale")
    assert error.stage == "downscale"
    assert str(error) == "downscale failed"


def test_generation_error_stage_is_optional() -> None:
    assert GenerationError("boom").stage is None
