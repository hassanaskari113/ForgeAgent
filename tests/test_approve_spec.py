import asyncio
import graph


def test_route_yes_no():
    assert graph.route_approve_spec({"spec_approved": True}) == "yes"
    assert graph.route_approve_spec({"spec_approved": False}) == "no"
    assert graph.route_approve_spec({}) == "no"


def test_fail_declined(tmp_path, monkeypatch):
    import registry

    monkeypatch.setattr(registry, "DB_PATH", tmp_path / "t.db")
    out = asyncio.run(graph.fail_gracefully({"status": "declined", "question": "q"}))
    assert "declined" in out["messages"][0].content
    assert registry.list_tools() == []
