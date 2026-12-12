import asyncio
import json
import graph
from langchain_core.messages import AIMessage, HumanMessage


def test_cache_hit_replays(monkeypatch):
    tests = [
        {"name": "t", "fixture": "tiny_repo_v1", "params": {}, "expected": {"total": 4}}
    ]
    monkeypatch.setattr(graph.registry, "tool_exists", lambda n: False)
    monkeypatch.setattr(
        graph.registry, "cache_get", lambda h: {"code": "x = 1", "tests": tests}
    )
    monkeypatch.setattr(graph.registry, "log_run", lambda *a, **k: None)
    args = {
        "name": "count_todo_comments",
        "description": "Count TODOs",
        "returns": "total",
        "result_keys": ["total"],
    }
    msg = AIMessage(
        "", tool_calls=[{"name": "request_new_tool", "args": args, "id": "c1"}]
    )
    out = asyncio.run(
        graph.build_spec({"messages": [HumanMessage("how many todos"), msg]})
    )
    assert out["replay"] is True
    assert out["bundle"].code == "x = 1"
    assert graph.route_build_spec(out) == "replay"
