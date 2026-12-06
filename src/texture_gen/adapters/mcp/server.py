"""MCP server behind the ``texgen-mcp`` command (stub until SPEC-013).

For now it serves an MCP server with no tools over stdio, so hosts can already be configured.
"""

import argparse
from collections.abc import Sequence

from mcp.server import MCPServer

SERVER_NAME = "texture-gen"


def build_server() -> MCPServer:
    """Create the MCP server. Tools are registered in SPEC-013."""
    return MCPServer(SERVER_NAME)


def main(argv: Sequence[str] | None = None) -> None:
    """Run the ``texgen-mcp`` server over stdio (console-script entry point).

    Args:
        argv: Command-line arguments; defaults to ``sys.argv[1:]``.
    """
    parser = argparse.ArgumentParser(
        prog="texgen-mcp",
        description="texture-gen MCP server (stdio), for Claude Desktop or Claude Code.",
    )
    parser.parse_args(argv)
    build_server().run()
