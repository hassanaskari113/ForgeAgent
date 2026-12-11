import asyncio
import graph


def test_skip_code_approval(monkeypatch):
    monkeypatch.setenv("SKIP_CODE_APPROVAL", "1")
    out = asyncio.run(graph.approve_code({}))
    assert out["code_approved"] is True
