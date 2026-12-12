import asyncio
import graph
from pathlib import Path
from schemas import ToolSpec


def test_retrieve_has_seed_examples(monkeypatch, tmp_path):
    rag_dir = str(tmp_path / "rag")
    real_index = graph.rag.index_tool_templates
    real_similar = graph.rag.similar_templates
    monkeypatch.setattr(
        graph.rag, "index_tool_templates", lambda d: real_index(d, rag_dir)
    )
    monkeypatch.setattr(
        graph.rag, "similar_templates", lambda text, k=3: real_similar(text, k, rag_dir)
    )

    spec = ToolSpec(
        name="list_all_files",
        description="List every file in the repo",
        returns="files",
        result_keys=["files"],
    )
    out = asyncio.run(graph.retrieve_context({"spec": spec}))
    assert "seed_list_files.py" in out["examples"]
    assert "def analyze" in out["examples"]
