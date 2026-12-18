import chat_store as cs


def test_create_add_list(tmp_path):
    db = tmp_path / "t.db"
    cs.create_conversation("a", "first", db)
    cs.create_conversation("a", "ignored", db)  # second call changes nothing
    cs.add_message("a", "user", "hi", db)
    cs.add_message("a", "assistant", "hello", db)
    assert [c["title"] for c in cs.list_conversations(db)] == ["first"]
    assert [m["role"] for m in cs.get_messages("a", db)] == ["user", "assistant"]


def test_rename_and_delete_cascade(tmp_path):
    db = tmp_path / "t.db"
    cs.create_conversation("a", "old", db)
    cs.add_message("a", "user", "hi", db)
    assert cs.rename_conversation("a", "new", db)
    assert cs.list_conversations(db)[0]["title"] == "new"
    assert cs.delete_conversation("a", db)
    assert cs.get_messages("a", db) == []  # cascade removed the messages
    assert not cs.delete_conversation("a", db)  # already gone


def test_newest_first(tmp_path):
    db = tmp_path / "t.db"
    cs.create_conversation("a", "A", db)
    cs.create_conversation("b", "B", db)
    cs.add_message("a", "user", "bump", db)  # A is now most recent
    assert [c["id"] for c in cs.list_conversations(db)] == ["a", "b"]
