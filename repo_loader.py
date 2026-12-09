import os
import json

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__"}
MAX_CONTENT = 100_000  # ~100 KB cap per file

LANGUAGES = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".md": "Markdown",
    ".json": "JSON",
    ".html": "HTML",
    ".css": "CSS",
}


def load_snapshot(repo_path: str) -> dict:
    files = []
    readme = ""

    for root, dirs, filenames in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]  # prune in place
        for fname in filenames:
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, repo_path).replace("\\", "/")
            ext = os.path.splitext(fname)[1].lower()
            try:
                with open(full, "r", encoding="utf-8") as f:
                    content = f.read(MAX_CONTENT)
                lines = content.count("\n") + 1
            except (UnicodeDecodeError, OSError):
                content, lines = None, 0  # binary or unreadable

            files.append(
                {
                    "path": rel,
                    "ext": ext,
                    "language": LANGUAGES.get(ext, "Other"),
                    "size": os.path.getsize(full),
                    "lines": lines,
                    "content": content,
                }
            )
            if rel.lower() == "readme.md":
                readme = content or ""

    return {
        "repo": os.path.basename(os.path.abspath(repo_path)),
        "readme": readme,
        "files": files,
        "git": {"commits": []},  # filled in Step 1.3b
    }


if __name__ == "__main__":
    import sys

    snap = load_snapshot(sys.argv[1])
    print(
        json.dumps({"repo": snap["repo"], "file_count": len(snap["files"])}, indent=2)
    )
    for f in snap["files"]:
        print(f["path"], f["language"], f["lines"])
