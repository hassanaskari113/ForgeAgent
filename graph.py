import asyncio
from typing import Annotated, TypedDict
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, END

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


async def tool_node(state: AgentState) -> dict:
    """Run every tool call the LLM asked for, reading the LIVE TOOLS list."""
    by_name = {t.name: t for t in TOOLS}
    results = []
    for call in state["messages"][-1].tool_calls:
        tool = by_name.get(call["name"])
        if tool is None:
            out = f"error: unknown tool {call['name']}"
        else:
            try:
                out = await tool.ainvoke(call["args"])
            except Exception as e:
                out = f"error: {e}"
        results.append(ToolMessage(content=str(out), tool_call_id=call["id"]))
    return {"messages": results}


def route_agent(state: AgentState) -> str:
    last = state["messages"][-1]
    return "tools" if getattr(last, "tool_calls", None) else "end"


def build_graph():
    g = StateGraph(AgentState)
    g.add_node("agent", agent_node)
    g.add_node("tools", tool_node)
    g.set_entry_point("agent")
    g.add_conditional_edges("agent", route_agent, {"tools": "tools", "end": END})
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=MemorySaver())
