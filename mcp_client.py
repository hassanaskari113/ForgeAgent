import os
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

SERVER = str(Path(__file__).resolve().parent / "mcp_server.py")

TOOLS: list = []  # the live tool list, shared with the graph


def _make_client() -> MultiServerMCPClient:
    return MultiServerMCPClient(
        {
            "forgeagent": {
                "transport": "stdio",
                "command": sys.executable,
                "args": [SERVER],
                "env": {**os.environ},  # includes REPO_PATH set by the eval
            }
        }
    )


async def reload() -> list:
    """(Re)start the server with the CURRENT environment and refresh TOOLS."""
    client = _make_client()
    TOOLS[:] = await client.get_tools()  # same list object, updated in place
    return TOOLS
