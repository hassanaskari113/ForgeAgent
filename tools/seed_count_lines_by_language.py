SPEC = {
    "name": "count_lines_by_language",
    "description": "Total line count per programming language in the repo.",
    "seed": True,
}


def analyze(snapshot: dict) -> dict:
    totals: dict[str, int] = {}
    for f in snapshot["files"]:
        lang = f["language"]
        totals[lang] = totals.get(lang, 0) + f["lines"]
    return {"languages": totals}
