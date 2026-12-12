from pathlib import Path
from rag import index_tool_templates, similar_templates


def test_similar_templates_ranks_by_meaning(tmp_path):
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "count_todos.py").write_text(
        'SPEC = {"name": "count_todos", "description": "Count TODO comments", "seed": False}\n'
    )
    (tools / "list_files.py").write_text(
        'SPEC = {"name": "list_files", "description": "List files in the repo", "seed": True}\n'
    )
    rag_dir = str(tmp_path / "rag")
    assert index_tool_templates(tools, rag_dir) == 2
    top = similar_templates("count FIXME notes", k=1, rag_dir=rag_dir)
    assert top[0][0] == "count_todos.py"
