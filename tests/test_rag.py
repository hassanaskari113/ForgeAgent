from rag import add_docs, search, index_repo_docs, REPO_DOCS


def test_search_finds_closest_doc(tmp_path):
    d = str(tmp_path)
    add_docs(
        "test_docs",
        ["a", "b", "c"],
        [
            "Count TODO and FIXME comments in the code",
            "List the largest files by size",
            "Show the git commit history",
        ],
        [{"source": "a"}, {"source": "b"}, {"source": "c"}],
        rag_dir=d,
    )
    hits = search("test_docs", "how many TODO notes are there", k=2, rag_dir=d)
    assert hits[0]["source"] == "a"
    assert hits[0]["score"] > hits[1]["score"]


def test_search_empty_collection(tmp_path):
    assert search("empty", "anything", rag_dir=str(tmp_path)) == []


def test_index_repo_docs(tmp_path):
    d = str(tmp_path)
    snap = {
        "readme": "# Demo\n\nThis app parses invoices.",
        "files": [
            {
                "path": "app/main.py",
                "ext": ".py",
                "content": "# retry three times on timeout\nx = 1\n",
            },
            {"path": "secret.bin", "ext": ".bin", "content": None},
        ],
    }
    n = index_repo_docs(snap, rag_dir=d)
    assert n == 2  # one readme chunk + one comment chunk
    hits = search(REPO_DOCS, "what does the app do", k=1, rag_dir=d)
    assert hits[0]["source"] == "README"
    # re-indexing does not duplicate
    assert index_repo_docs(snap, rag_dir=d) == 2
