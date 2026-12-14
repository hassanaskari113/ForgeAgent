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


import shutil

FIXTURE_DIR = Path(tempfile.gettempdir()) / "forgeagent_fixtures" / "tiny_repo_v2"


def _is_ready(repo: Path) -> bool:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "rev-list", "--count", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return out == "3"
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


def make_tiny_repo_v2() -> str:
    """Build the git fixture once (reused on every later run). Returns its path."""
    if "path" in _CACHE:
        return _CACHE["path"]
    repo = FIXTURE_DIR
    if not _is_ready(repo):
        if repo.exists():
            shutil.rmtree(repo, ignore_errors=True)  # remove a half-built repo
        repo.mkdir(parents=True)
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
