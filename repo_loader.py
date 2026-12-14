import os
import json

import fnmatch
import subprocess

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


SAFE_TEMPLATES = {".env.example", ".env.sample", ".env.template"}
SECRET_PATTERNS = [
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa",
    "id_rsa.*",
    "id_ed25519",
    "id_ed25519.*",
    "*.keystore",
    "credentials*",
    "secrets.*",
    ".npmrc",
    ".pypirc",
]


def is_secret_file(name: str) -> bool:
    name = name.lower()
    if name in SAFE_TEMPLATES:
        return False
    return any(fnmatch.fnmatch(name, pat) for pat in SECRET_PATTERNS)


def load_snapshot(repo_path: str) -> dict:
    files = []
    readme = ""

    for root, dirs, filenames in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]  # prune in place
        for fname in filenames:
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, repo_path).replace("\\", "/")
            ext = os.path.splitext(fname)[1].lower()
            if is_secret_file(fname):
                content, lines = None, 0  # secret: metadata only, never opened
            else:
                try:
                    with open(full, "r", encoding="utf-8") as f:
                        content = f.read(MAX_CONTENT)
                    lines = content.count("\n") + (
                        0 if (not content or content.endswith("\n")) else 1
                    )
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
        "git": {"commits": load_git_history(repo_path)},
    }


def load_git_history(repo_path: str, max_commits: int = 200) -> list[dict]:
    try:
        top = subprocess.run(
            ["git", "-C", repo_path, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
    except (subprocess.SubprocessError, FileNotFoundError):
        return []  # not a git repo, or git missing
    if os.path.normcase(os.path.realpath(top)) != os.path.normcase(
        os.path.realpath(repo_path)
    ):
        return []  # repo_path is inside another repo: its history is not ours
    try:
        out = subprocess.run(
            [
                "git",
                "-C",
                repo_path,
                "log",
                f"-{max_commits}",
                "--numstat",
                "--pretty=format:@@%h|%an|%ad|%s",
                "--date=short",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        ).stdout
    except (subprocess.SubprocessError, FileNotFoundError):
        return []  # not a git repo, or git missing

    commits = []
    for line in out.splitlines():
        if line.startswith("@@"):
            h, author, date, msg = line[2:].split("|", 3)
            commits.append(
                {"hash": h, "author": author, "date": date, "message": msg, "files": []}
            )
        elif line.strip() and commits:
            added, deleted, path = line.split("\t")
            commits[-1]["files"].append(
                {
                    "path": path,
                    "added": int(added) if added.isdigit() else 0,  # "-" = binary
                    "deleted": int(deleted) if deleted.isdigit() else 0,
                }
            )
    return commits


if __name__ == "__main__":
    import sys

    snap = load_snapshot(sys.argv[1])
    print(
        json.dumps({"repo": snap["repo"], "file_count": len(snap["files"])}, indent=2)
    )
    for f in snap["files"]:
        print(f["path"], f["language"], f["lines"])
