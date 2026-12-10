from pathlib import Path
from repo_loader import load_snapshot


def test_secret_files_have_no_content(tmp_path: Path):
    (tmp_path / ".env").write_text("API_KEY=supersecret")
    (tmp_path / "server.pem").write_text("-----BEGIN KEY-----")
    (tmp_path / ".env.example").write_text("API_KEY=")
    (tmp_path / "app.py").write_text("print('hi')\n")

    snap = load_snapshot(str(tmp_path))
    by_path = {f["path"]: f for f in snap["files"]}

    assert by_path[".env"]["content"] is None
    assert by_path["server.pem"]["content"] is None
    assert by_path[".env.example"]["content"] == "API_KEY="
    assert by_path["app.py"]["content"] is not None
    assert "supersecret" not in str(snap)
