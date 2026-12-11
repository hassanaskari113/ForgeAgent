SPEC = {
    "name": "count_fixme_comments",
    "description": "Count FIXME comments in the repository, ignoring FIXME inside strings and counting only real comments. The tool should return total count and optionally counts per file.",
    "seed": False,
}

import re
from typing import Dict, List

def _comment_start(line: str) -> tuple[int, str] | None:
    """Return the earliest comment marker ('#' or '//') index and the marker, or None if none found."""
    idx_hash = line.find('#')
    idx_slash = line.find('//')
    # Determine earliest valid marker
    candidates = []
    if idx_hash != -1:
        candidates.append((idx_hash, '#'))
    if idx_slash != -1:
        candidates.append((idx_slash, '//'))
    if not candidates:
        return None
    # choose smallest index
    return min(candidates, key=lambda x: x[0])

def _is_inside_string(line: str, comment_idx: int) -> bool:
    """Very simple heuristic: count unescaped quotes before comment index.
    If odd, we assume we are inside a string literal.
    """
    prefix = line[:comment_idx]
    # Remove escaped characters to avoid counting escaped quotes
    prefix = re.sub(r'\\.', '', prefix)
    # Count both single and double quotes
    quote_cnt = prefix.count('"') + prefix.count("'")
    return (quote_cnt % 2) == 1

def analyze(snapshot: dict) -> dict:
    total = 0
    by_file: Dict[str, int] = {}
    for f in snapshot.get("files", []):
        content = f.get("content")
        if not content:
            continue
        count = 0
        for line in content.splitlines():
            start = _comment_start(line)
            if not start:
                continue
            idx, marker = start
            if _is_inside_string(line, idx):
                continue
            comment = line[idx + len(marker):]
            if "FIXME" in comment:
                count += 1
        if count:
            filename = f["path"].split('/')[-1]
            by_file[filename] = count
            total += count
    return {"total": total, "by_file": by_file}
