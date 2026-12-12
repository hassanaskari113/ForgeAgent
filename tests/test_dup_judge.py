import asyncio
import graph
from schemas import ToolSpec

SPEC = ToolSpec(
    name="count_files_with_todo",
    description="Count files with a TODO",
    returns="n",
    result_keys=["file_count"],
)


class FakeLLM:
    def __init__(self, text=None, boom=False):
        self.text, self.boom = text, boom

    async def ainvoke(self, prompt):
        if self.boom:
            raise RuntimeError("provider down")
        return type("R", (), {"content": self.text})()


def _run(monkeypatch, llm):
    monkeypatch.setattr(graph, "agent_llm", llm)

    async def nopace(*a, **k):
        pass

    monkeypatch.setattr(graph, "apace", nopace)
    return asyncio.run(graph._same_job("count_todo_comments", "Count TODOs", SPEC))


def test_yes_blocks(monkeypatch):
    assert _run(monkeypatch, FakeLLM("YES")) is True


def test_no_allows(monkeypatch):
    assert _run(monkeypatch, FakeLLM("NO, different unit")) is False


def test_judge_failure_fails_open(monkeypatch):
    assert _run(monkeypatch, FakeLLM(boom=True)) is False
