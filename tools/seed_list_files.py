import fnmatch

SPEC = {
    "name": "list_files",
    "description": "List files in the repo. Optional glob pattern like '*.py'.",
    "seed": True,
}


def analyze(snapshot: dict, pattern: str | None = None) -> dict:
    files = []
    for f in snapshot["files"]:
        if pattern is None or fnmatch.fnmatch(f["path"], pattern):
            files.append(
                {"path": f["path"], "language": f["language"], "lines": f["lines"]}
            )
    return {"files": files}
