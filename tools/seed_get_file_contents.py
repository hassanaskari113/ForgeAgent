SPEC = {
    "name": "get_file_contents",
    "description": "Return the text content of one file, given its path in the repo.",
    "seed": True,
}

MAX_CHARS = 8000


def analyze(snapshot: dict, path: str) -> dict:
    for f in snapshot["files"]:
        if f["path"] == path:
            content = f["content"]
            if content is None:
                return {
                    "path": path,
                    "content": "",
                    "truncated": False,
                    "error": "no readable content (binary or secret file)",
                }
            truncated = len(content) > MAX_CHARS
            return {
                "path": path,
                "content": content[:MAX_CHARS],
                "truncated": truncated,
            }
    return {"path": path, "content": "", "truncated": False, "error": "file not found"}
