import registry
from typing import Annotated, TypedDict
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, END

from langchain_core.messages import SystemMessage, AIMessage
from langgraph.graph.message import add_messages

from llm import agent_with_tools, apace
from mcp_client import TOOLS
from langchain_core.tools import tool
from schemas import ToolSpec, ForgeState
from pydantic import ValidationError
from langgraph.types import interrupt
from pathlib import Path
from llm import builder_llm
from schemas import ForgeBundle

TOOLS_DIR = Path(__file__).parent / "tools"


SYSTEM_PROMPT = (
    "You analyze one code repository using the tools you are given. "
    "Always use a tool to get facts; never guess. "
    "File paths use '/'. Keep answers short and exact."
    "If no tool fits, call request_new_tool. Never guess."
)


BUILDER_PROMPT = """You write one Python tool file for a repo analyzer.
Contract:
- Define SPEC = {{"name": ..., "description": ..., "seed": False}}
- Define analyze(snapshot: dict, <typed params>) -> dict
- snapshot["files"] is a list of {{path, ext, language, size, lines, content}}; content may be None.
- Return a dict whose keys are EXACTLY: {keys}
- Allowed imports only: json, re, math, statistics, collections, itertools, functools, datetime, typing, ast, fnmatch.
- No file access, no eval/exec/open, no dunder attributes. Never raise: return {{"error": "..."}}.
- Count only REAL comments, not text inside strings. Handle '#' and '//' comment styles.
Also write tests. Each test: name, fixture "tiny_repo_v1", params, expected (dict), match "subset".
Expected values must be ones you can verify by hand from the fixture.

Tool to build:
{spec}

Examples of known-good tool files:
{examples}
{feedback}"""


@tool(args_schema=ToolSpec)
def request_new_tool(**kwargs) -> str:
    """Call this ONLY when no existing tool can answer the question.
    Describe the tool you need. It will be built after human approval."""
    return "forge requested"  # never actually executed


async def agent_node(state: ForgeState) -> dict:
    llm = agent_with_tools(TOOLS + [request_new_tool])
    msgs = [SystemMessage(SYSTEM_PROMPT)] + state["messages"]
    err = None
    reply = None
    for _ in range(2):  # one retry
        try:
            await apace()
            reply = await llm.ainvoke(msgs)
            break
        except Exception as e:
            err = e
    if reply is None:
        reply = AIMessage(f"The model failed twice: {err}")
    if not reply.content and not reply.tool_calls:
        reply = AIMessage("I have no tool that can answer this yet.")
    return {"messages": [reply]}


async def tool_node(state: ForgeState) -> dict:
    """Run every tool call the LLM asked for, reading the LIVE TOOLS list."""
    by_name = {t.name: t for t in TOOLS}
    results = []
    for call in state["messages"][-1].tool_calls:
        t = by_name.get(call["name"])
        if t is None:
            out = f"error: unknown tool {call['name']}"
        else:
            try:
                out = await t.ainvoke(call["args"])
            except Exception as e:
                out = f"error: {e}"
        results.append(ToolMessage(content=str(out), tool_call_id=call["id"]))
    return {"messages": results}


def route_agent(state: ForgeState):
    last = state["messages"][-1]
    calls = getattr(last, "tool_calls", None) or []
    if not calls:
        return "end"
    if any(c["name"] == "request_new_tool" for c in calls):
        return "forge"
    return "tools"


def _forge_call(state):
    """Find the request_new_tool call in the last AI message."""
    for c in state["messages"][-1].tool_calls:
        if c["name"] == "request_new_tool":
            return c
    return None


async def build_spec(state: ForgeState) -> dict:
    call = _forge_call(state)
    question = next((m.content for m in state["messages"] if m.type == "human"), "")
    reply = ToolMessage(content="", tool_call_id=call["id"])

    try:
        spec = ToolSpec(**call["args"])
    except ValidationError as e:
        reply.content = f"Invalid tool spec: {e}. Fix it or answer without a tool."
        return {"messages": [reply], "status": "answering", "duplicate_of": None}

    spec_dict = spec.model_dump()
    h = registry.spec_hash(spec_dict)

    dup = None
    if registry.tool_exists(spec.name):
        dup = spec.name
    elif registry.cache_get(h):
        dup = spec.name  # same spec built before

    if dup:
        registry.log_run(question, spec.name, spec_dict, 0, "duplicate_skipped")
        reply.content = f"Tool {dup} already does this, use it."
        return {"messages": [reply], "status": "answering", "duplicate_of": dup}

    reply.content = "Spec accepted. Waiting for approval."
    return {
        "messages": [reply],
        "question": question,
        "spec": spec,
        "status": "forging",
        "duplicate_of": None,
        "attempt": 0,
        "last_error": "",
    }


def route_build_spec(state: ForgeState) -> str:
    return "new" if state.get("status") == "forging" else "duplicate"


def _card(spec) -> str:
    params = ", ".join(f"{p.name}:{p.type}" for p in spec.params) or "none"
    return (
        f"\n--- New tool request ---\n"
        f"Name:        {spec.name}\n"
        f"Description: {spec.description}\n"
        f"Parameters:  {params}\n"
        f"Returns:     {spec.returns}\n"
        f"Result keys: {', '.join(spec.result_keys)}\n"
    )


async def approve_spec(state: ForgeState) -> dict:
    answer = interrupt({"type": "approve_spec", "card": _card(state["spec"])})
    if str(answer).strip().lower() in ("y", "yes", "true"):
        return {"spec_approved": True}
    return {"spec_approved": False, "status": "declined"}


def route_approve_spec(state: ForgeState) -> str:
    return "yes" if state.get("spec_approved") else "no"


async def fail_gracefully(state: ForgeState) -> dict:
    spec = state.get("spec")
    name = spec.name if spec else None
    if state.get("status") == "declined":
        registry.log_run(
            state.get("question", ""),
            name,
            spec.model_dump() if spec else {},
            0,
            "declined",
        )
        text = "Tool creation was declined. I will answer with existing tools if I can."
    else:
        text = f"Tool creation failed: {state.get('last_error', 'unknown error')}"
    return {"messages": [AIMessage(text)]}


async def retrieve_context(state: ForgeState) -> dict:
    examples = []
    for p in sorted(TOOLS_DIR.glob("seed_*.py")):
        examples.append(f"# {p.name}\n{p.read_text(encoding='utf-8')}")
    return {"examples": "\n\n".join(examples)}


async def write_code(state: ForgeState) -> dict:
    spec = state["spec"]
    feedback = ""
    if state.get("last_error"):
        feedback = (
            f"\nPrevious attempt failed:\n{state['last_error']}\n"
            f"Previous code:\n{state['bundle'].code}\nFix it."
        )
    prompt = BUILDER_PROMPT.format(
        keys=", ".join(spec.result_keys),
        spec=spec.model_dump_json(indent=2),
        examples=state.get("examples", ""),
        feedback=feedback,
    )
    await apace()
    bundle = await builder_llm.with_structured_output(ForgeBundle).ainvoke(prompt)
    return {"bundle": bundle}


def build_graph():
    g = StateGraph(ForgeState)
    g.add_node("agent", agent_node)
    g.add_node("tools", tool_node)
    g.add_node("build_spec", build_spec)
    g.add_node("approve_spec", approve_spec)
    g.add_node("fail", fail_gracefully)
    g.add_node("retrieve", retrieve_context)
    g.add_node("write_code", write_code)
    g.set_entry_point("agent")
    g.add_conditional_edges(
        "agent",
        route_agent,
        {"tools": "tools", "forge": "build_spec", "end": END},
    )
    g.add_conditional_edges(
        "build_spec", route_build_spec, {"new": "approve_spec", "duplicate": "agent"}
    )
    g.add_conditional_edges(
        "approve_spec", route_approve_spec, {"yes": "retrieve", "no": "fail"}
    )
    g.add_edge("retrieve", "write_code")
    g.add_edge("write_code", END)  # temporary, replaced in 3.6
    g.add_edge("fail", "agent")  # agent answers with existing tools
    g.add_edge("tools", "agent")

    return g.compile(checkpointer=MemorySaver())
