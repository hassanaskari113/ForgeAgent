import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

SERVER = str(Path(__file__).resolve().parent / "mcp_server.py")

_client = MultiServerMCPClient(
    {
        "forgeagent": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [SERVER],
        }
    }
)

TOOLS: list = []  # the live tool list, shared with the graph


async def reload() -> list:
    """(Re)start the server, fetch its tools, and update TOOLS in place."""
    new_tools = await _client.get_tools()
    TOOLS[:] = new_tools  # slice assignment keeps the same list object
    return TOOLS
