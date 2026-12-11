import asyncio
import graph
from schemas import ToolSpec, ForgeBundle, TestCase

GOOD = """
import re
SPEC = {"name": "count_todos", "description": "d", "seed": False}
def analyze(snapshot: dict) -> dict:
    total = 0
    for f in snapshot["files"]:
        for line in (f["content"] or "").splitlines():
            s = line.strip()
            if s.startswith("#") or s.startswith("//"):
                if "TODO" in s:
                    total += 1
    return {"total": total}
"""
BAD = GOOD.replace('s.startswith("#") or s.startswith("//")', "True")

SPEC = ToolSpec(name="count_todos", description="d", returns="r", result_keys=["total"])


def _state(code):
    tests = [TestCase(name="t", fixture="tiny_repo_v1", expected={"total": 4})]
    return {"spec": SPEC, "bundle": ForgeBundle(code=code, tests=tests)}


def test_good_passes():
    assert asyncio.run(graph.sandbox_test(_state(GOOD)))["last_error"] == ""


def test_trap_is_caught():
    assert "test_failed" in asyncio.run(graph.sandbox_test(_state(BAD)))["last_error"]
