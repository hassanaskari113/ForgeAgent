# import asyncio
# import sys
# from pathlib import Path

# from fastmcp import Client
# from fastmcp.client.transports import PythonStdioTransport

# SERVER = str(Path(__file__).resolve().parent.parent / "mcp_server.py")


# async def _run():
#     transport = PythonStdioTransport(SERVER, python_cmd=sys.executable)
#     async with Client(transport) as c:
#         tools = await c.list_tools()
#         result = await c.call_tool("ping", {"text": "hi"})
#         return tools, result


# def test_ping_over_stdio():
#     tools, result = asyncio.run(_run())
#     assert [t.name for t in tools] == ["ping"]
#     assert "hi" in str(result)
