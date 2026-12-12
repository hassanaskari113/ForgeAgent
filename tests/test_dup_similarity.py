from rag import spec_text, most_similar


def test_same_job_different_name_scores_high():
    new = spec_text(
        "count_fixme_and_todo_notes", "Count TODO and FIXME comments", ["total"]
    )
    old = spec_text("count_todo_comments", "Count TODO/FIXME comments", ["total"])
    other = spec_text("largest_files", "Find the largest files by size", ["files"])
    name, score = most_similar(
        new, [("count_todo_comments", old), ("largest_files", other)]
    )
    assert name == "count_todo_comments"
    assert score > 0.7


def test_no_candidates():
    assert most_similar("anything", []) == (None, 0.0)
