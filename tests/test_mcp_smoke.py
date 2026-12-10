import asyncio
import sys
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

SERVER = str(Path(__file__).resolve().parent.parent / "mcp_server.py")


async def _run():
    transport = PythonStdioTransport(SERVER, python_cmd=sys.executable)
    async with Client(transport) as c:
        tools = {t.name: t for t in await c.list_tools()}
        listed = await c.call_tool("list_files", {"pattern": "*.py"})
        return tools, listed.data


def test_tools_over_stdio():
    tools, listed = asyncio.run(_run())

    assert set(tools) == {"list_files", "count_lines_by_language", "get_file_contents"}

    # snapshot must never be visible to the LLM
    for t in tools.values():
        assert "snapshot" not in t.input_schema.get("properties", {})

    # params exposed correctly
    assert "pattern" in tools["list_files"].input_schema["properties"]
    assert tools["get_file_contents"].input_schema["required"] == ["path"]

    # the wrapper injects the snapshot (fixture has 3 .py files)
    assert len(listed["files"]) == 3
