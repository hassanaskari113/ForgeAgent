import json
import graph


def test_weak_hits_are_dropped(monkeypatch):
    monkeypatch.setattr(graph, "_ensure_docs_indexed", lambda: True)
    monkeypatch.setattr(
        graph.rag,
        "search",
        lambda *a, **k: [
            {"source": "README", "snippet": "good", "score": 0.7},
            {"source": "x.py", "snippet": "weak", "score": 0.2},
        ],
    )
    out = json.loads(graph.search_repo_docs.invoke({"query": "q"}))
    assert [h["source"] for h in out] == ["README"]


def test_no_hits_says_so(monkeypatch):
    monkeypatch.setattr(graph, "_ensure_docs_indexed", lambda: True)
    monkeypatch.setattr(graph.rag, "search", lambda *a, **k: [])
    out = graph.search_repo_docs.invoke({"query": "q"})
    assert "No relevant documentation" in out


def test_unavailable_without_repo(monkeypatch):
    monkeypatch.setattr(graph, "_docs_ready", False)
    monkeypatch.delenv("REPO_PATH", raising=False)
    out = graph.search_repo_docs.invoke({"query": "q"})
    assert "unavailable" in out
