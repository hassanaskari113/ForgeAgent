from mcp_client import reload
from graph import build_graph


async def make_graph():
    await reload()  # load the MCP tools first, otherwise the agent has none
    return build_graph()
