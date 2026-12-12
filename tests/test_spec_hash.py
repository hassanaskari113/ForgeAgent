from registry import spec_hash

BASE = {
    "name": "count_todo_comments",
    "description": "A",
    "returns": "x",
    "result_keys": ["total", "by_file"],
    "params": [],
}


def test_description_wording_does_not_change_hash():
    other = dict(BASE, description="completely different wording", returns="y")
    assert spec_hash(BASE) == spec_hash(other)


def test_result_key_order_does_not_change_hash():
    other = dict(BASE, result_keys=["by_file", "total"])
    assert spec_hash(BASE) == spec_hash(other)


def test_different_name_changes_hash():
    assert spec_hash(BASE) != spec_hash(dict(BASE, name="count_fixme_comments"))
