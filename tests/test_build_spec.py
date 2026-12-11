import asyncio
from langchain_core.messages import AIMessage, HumanMessage
import registry
import graph

SPEC = {
    "name": "count_todos",
    "description": "Count TODO comments",
    "params": [],
    "returns": "totals",
    "result_keys": ["total", "by_file"],
}


def _state(args):
    call = {"name": "request_new_tool", "args": args, "id": "c1"}
    return {
        "messages": [HumanMessage("How many TODOs?"), AIMessage("", tool_calls=[call])]
    }


def test_new_spec(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "DB_PATH", tmp_path / "t.db")
    out = asyncio.run(graph.build_spec(_state(SPEC)))
    assert out["status"] == "forging"
    assert graph.route_build_spec(out) == "new"


def test_duplicate_name(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "DB_PATH", tmp_path / "t.db")
    registry.add_tool("count_todos", "d", [], "tools/x.py", "c", 1, 1)
    out = asyncio.run(graph.build_spec(_state(SPEC)))
    assert out["duplicate_of"] == "count_todos"
    assert graph.route_build_spec(out) == "duplicate"


def test_bad_spec(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "DB_PATH", tmp_path / "t.db")
    out = asyncio.run(graph.build_spec(_state({"name": "X"})))
    assert out["status"] == "answering"
