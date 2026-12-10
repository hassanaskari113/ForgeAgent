import asyncio

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from graph import build_graph
from mcp_client import reload


async def _ask(question: str):
    await reload()
    app = build_graph()
    config = {"configurable": {"thread_id": "test-thread"}}
    out = await app.ainvoke({"messages": [HumanMessage(question)]}, config)
    return out["messages"]


@pytest.mark.live
def test_agent_lists_python_files():
    msgs = asyncio.run(_ask("List the Python files"))

    called = [c["name"] for m in msgs if isinstance(m, AIMessage) for c in m.tool_calls]
    answer = msgs[-1].content

    assert "list_files" in called  # it used a tool, it did not guess
    for path in ["app/main.py", "app/utils.py", "tests/test_main.py"]:
        assert path in answer  # hand-checked fixture answer
