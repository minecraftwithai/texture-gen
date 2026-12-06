from importlib.metadata import version

import texture_gen


def test_version_matches_distribution_metadata() -> None:
    assert texture_gen.__version__ == version("texture-gen")
