import asyncio
import graph


def test_retrieve_has_seed_examples():
    out = asyncio.run(graph.retrieve_context({}))
    assert "seed_list_files.py" in out["examples"]
    assert "def analyze" in out["examples"]
