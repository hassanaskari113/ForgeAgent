# fixtures/make_git_fixture.py
import os
import subprocess
import tempfile
from pathlib import Path

_CACHE = {}


def _git(repo, *args, author="Alice", date="2026-01-01T10:00:00"):
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": author,
        "GIT_AUTHOR_EMAIL": f"{author.lower()}@example.com",
        "GIT_COMMITTER_NAME": author,
        "GIT_COMMITTER_EMAIL": f"{author.lower()}@example.com",
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
    }
    subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, env=env
    )


def make_tiny_repo_v2() -> str:
    """Build (once per process) a git repo with 3 fixed commits. Returns its path."""
    if "path" in _CACHE:
        return _CACHE["path"]
    repo = Path(tempfile.mkdtemp(prefix="tiny_repo_v2_"))
    _git(repo, "init", "-q")

    (repo / "a.py").write_text("# TODO: one\ndef f():\n    return 1\n")
    _git(repo, "add", "a.py")
    _git(
        repo,
        "commit",
        "-q",
        "-m",
        "feat: add a.py",
        author="Alice",
        date="2026-01-01T10:00:00",
    )

    with open(repo / "a.py", "a") as fh:
        fh.write("def g():\n    return 2\n")
    _git(
        repo,
        "commit",
        "-q",
        "-am",
        "feat: add g",
        author="Alice",
        date="2026-01-02T10:00:00",
    )

    (repo / "b.py").write_text("def h():\n    return 3\n")
    _git(repo, "add", "b.py")
    _git(
        repo,
        "commit",
        "-q",
        "-m",
        "feat: add b.py",
        author="Bob",
        date="2026-01-03T10:00:00",
    )

    _CACHE["path"] = str(repo)
    return _CACHE["path"]


if __name__ == "__main__":
    print(make_tiny_repo_v2())
