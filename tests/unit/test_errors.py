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
