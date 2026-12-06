"""texture-gen: Minecraft-style texture generator operated by Claude.

Layers, from the inside out: ``domain`` <- ``core`` <- ``pipeline`` <- ``application`` <-
``adapters``; ``infra`` is used by ``application``. See ``PLAN.md`` for the architecture.
"""

from importlib.metadata import version

__version__: str = version("texture-gen")

__all__ = ["__version__"]
