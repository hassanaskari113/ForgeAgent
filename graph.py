import asyncio
from typing import Annotated, TypedDict

from langchain_core.messages import SystemMessage
from langgraph.graph.message import add_messages

from llm import agent_with_tools
from mcp_client import TOOLS

SYSTEM_PROMPT = (
    "You analyze one code repository using the tools you are given. "
    "Always use a tool to get facts; never guess. "
    "File paths use '/'. Keep answers short and exact."
)


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


async def agent_node(state: AgentState) -> dict:
    llm = agent_with_tools(TOOLS)  # rebuilt each call: sees reloaded tools
    await asyncio.sleep(1.5)  # pacing for free-tier limits
    reply = await llm.ainvoke([SystemMessage(SYSTEM_PROMPT)] + state["messages"])
    return {"messages": [reply]}
