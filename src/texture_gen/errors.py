"""Project exception hierarchy.

Every error raised on purpose by texture-gen derives from :class:`TextureGenError`, so adapters
can turn it into a CLI message or an MCP tool error. Messages must be actionable: say what is
wrong and how to fix it (for example, which spec field to change).
"""


class TextureGenError(Exception):
    """Base class for all texture-gen errors."""


class SpecError(TextureGenError):
    """The ``TextureSpec`` is invalid or inconsistent."""


class ReferenceImageError(TextureGenError):
    """The reference image cannot be read or used (missing, unsupported, unusable content)."""


class VanillaError(ReferenceImageError):
    """The user's Minecraft install, a vanilla texture or the client download is unavailable."""


class GenerationError(TextureGenError):
    """A generation step failed to produce a valid texture.

    Attributes:
        stage: Name of the pipeline stage that failed, when known.
    """

    def __init__(self, message: str, stage: str | None = None) -> None:
        """Create the error.

        Args:
            message: What failed and how to fix it.
            stage: Name of the pipeline stage that failed, if any.
        """
        super().__init__(message)
        self.stage = stage


class ExportError(TextureGenError):
    """Writing textures or Minecraft asset files failed."""
