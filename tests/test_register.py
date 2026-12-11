import asyncio
import registry, graph
from schemas import ToolSpec, ForgeBundle, TestCase


def test_register_writes_everything(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(graph, "TOOLS_DIR", tmp_path)
    spec = ToolSpec(
        name="demo_tool", description="d", returns="r", result_keys=["total"]
    )
    bundle = ForgeBundle(
        code="x = 1", tests=[TestCase(name="t", fixture="f", expected={})]
    )
    out = asyncio.run(
        graph.register_tool({"spec": spec, "bundle": bundle, "attempt": 1})
    )
    assert (tmp_path / "demo_tool.py").exists()
    assert registry.tool_exists("demo_tool")
    assert out["status"] == "registered"
