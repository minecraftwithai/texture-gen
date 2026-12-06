"""Inbound adapters (CLI and MCP server).

Thin translation layers: they call only `application.TextureService` and hold no business
rules. They must not import `core` or `pipeline`.
"""
