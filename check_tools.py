import asyncio
import mcp_server as m
from fastmcp import Client


async def main():
    async with Client(m.mcp) as c:
        for t in await c.list_tools():
            print(
                t.name,
                list(t.input_schema.get("properties", {})),
                t.input_schema.get("required"),
            )
        r = await c.call_tool("list_files", {"pattern": "*.py"})
        print(r.data)


asyncio.run(main())
