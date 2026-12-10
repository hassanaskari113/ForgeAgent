import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from repo_loader import load_snapshot
from tools import seed_list_files

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "tiny_repo_v1"


def snap():
    return load_snapshot(str(FIXTURE))


def test_list_files_all():
    result = seed_list_files.analyze(snap())
    assert len(result["files"]) == 5


def test_list_files_pattern():
    result = seed_list_files.analyze(snap(), pattern="*.py")
    paths = [f["path"] for f in result["files"]]
    assert paths and all(p.endswith(".py") for p in paths)
