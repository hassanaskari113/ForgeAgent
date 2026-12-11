import re
from typing import Dict, List, Any

SPEC = {
    "name": "count_todo_comments",
    "description": "Count TODO comments in the repository, ignoring TODO inside strings and counting only real comments. The tool should return total count and optionally counts per file.",
    "seed": False,
}


def _count_todo_in_content(content: str) -> int:
    """Count TODO occurrences in real comments within the given file content.
    Handles '#' and '//' comment styles. Ignores TODO inside string literals.
    """
    count = 0
    for line in content.splitlines():
        i = 0
        in_string: str | None = None
        while i < len(line):
            ch = line[i]
            # handle escape inside strings
            if in_string:
                if ch == "\\":
                    i += 2
                    continue
                if ch == in_string:
                    in_string = None
                i += 1
                continue
            # not inside a string
            if ch in ('"', "'"):
                in_string = ch
                i += 1
                continue
            # check for comment start
            if line.startswith("//", i):
                comment = line[i + 2 :]
                if "TODO" in comment:
                    count += 1
                break
            if ch == "#":
                comment = line[i + 1 :]
                if "TODO" in comment:
                    count += 1
                break
            i += 1
    return count


def analyze(snapshot: dict) -> dict:
    total = 0
    by_file: Dict[str, int] = {}
    for f in snapshot.get("files", []):
        content = f.get("content")
        if not content:
            continue
        file_count = _count_todo_in_content(content)
        if file_count:
            by_file[f.get("path", "")] = file_count
            total += file_count
    return {"total": total, "by_file": by_file}
