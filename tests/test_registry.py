import registry as r


def test_tool_and_cache(tmp_path):
    db = tmp_path / "t.db"
    assert not r.tool_exists("count_todos", db)
    r.add_tool("count_todos", "d", [], "tools/count_todos.py", "code", 3, 1, db_path=db)
    assert r.tool_exists("count_todos", db)

    spec = {"name": "count_todos", "result_keys": ["total"], "params": []}
    h = r.spec_hash(spec)
    assert h == r.spec_hash(dict(reversed(list(spec.items()))))
    assert r.cache_get(h, db) is None
    r.cache_put(h, "code", [{"name": "t"}], db)
    assert r.cache_get(h, db)["code"] == "code"


def test_log_run_rejects_bad_outcome(tmp_path):
    import pytest

    with pytest.raises(AssertionError):
        r.log_run("q", "x", {}, 0, "declnied", db_path=tmp_path / "t.db")
