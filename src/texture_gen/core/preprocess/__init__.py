"""Reference preprocessing: background removal, cropping and fringe cleanup."""

from texture_gen.core.preprocess.background import (
    AlphaRemover,
    AutoRemover,
    BackgroundRemover,
    BorderFloodRemover,
    NoopRemover,
    get_remover,
    list_removers,
    register_remover,
)
from texture_gen.core.preprocess.crop import autocrop, center_square, square_pad
from texture_gen.core.preprocess.normalize import clean_fringe
from texture_gen.core.preprocess.prepare import prepare_reference

__all__ = [
    "AlphaRemover",
    "AutoRemover",
    "BackgroundRemover",
    "BorderFloodRemover",
    "NoopRemover",
    "autocrop",
    "center_square",
    "clean_fringe",
    "get_remover",
    "list_removers",
    "prepare_reference",
    "register_remover",
    "square_pad",
]
