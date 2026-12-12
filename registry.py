import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "forge.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tools (
  name TEXT PRIMARY KEY, description TEXT, params_json TEXT,
  file_path TEXT, code_sha256 TEXT, seed INTEGER DEFAULT 0,
  tests_passed INTEGER, attempts INTEGER, use_count INTEGER DEFAULT 0,
  created_at TEXT, last_used_at TEXT);
CREATE TABLE IF NOT EXISTS forge_runs (
  id INTEGER PRIMARY KEY, question TEXT, tool_name TEXT, spec_json TEXT,
  attempts INTEGER, outcome TEXT, last_error TEXT,
  duration_ms INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS forge_cache (
  spec_hash TEXT PRIMARY KEY, code TEXT, tests_json TEXT, created_at TEXT);
"""

OUTCOMES = {"registered", "failed", "declined", "duplicate_skipped"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn(db_path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def spec_hash(spec: dict) -> str:
    """Same spec -> same hash. Sorted keys make dict order irrelevant."""
    core = {
        "name": spec["name"],
        "result_keys": sorted(spec.get("result_keys", [])),
        "params": sorted((p["name"], p["type"]) for p in spec.get("params", [])),
    }
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()


def tool_exists(name: str, db_path=None) -> bool:
    with _conn(db_path) as c:
        row = c.execute("SELECT 1 FROM tools WHERE name=?", (name,)).fetchone()
    return row is not None


def add_tool(
    name,
    description,
    params,
    file_path,
    code,
    tests_passed,
    attempts,
    seed=0,
    db_path=None,
):
    with _conn(db_path) as c:
        c.execute(
            "INSERT INTO tools (name, description, params_json, file_path, "
            "code_sha256, seed, tests_passed, attempts, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                name,
                description,
                json.dumps(params),
                file_path,
                hashlib.sha256(code.encode()).hexdigest(),
                seed,
                tests_passed,
                attempts,
                _now(),
            ),
        )


def log_run(
    question,
    tool_name,
    spec,
    attempts,
    outcome,
    last_error="",
    duration_ms=0,
    db_path=None,
):
    assert outcome in OUTCOMES, f"bad outcome: {outcome}"
    with _conn(db_path) as c:
        c.execute(
            "INSERT INTO forge_runs (question, tool_name, spec_json, attempts, "
            "outcome, last_error, duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                question,
                tool_name,
                json.dumps(spec),
                attempts,
                outcome,
                last_error,
                duration_ms,
                _now(),
            ),
        )


def cache_put(hash_, code, tests, db_path=None):
    with _conn(db_path) as c:
        c.execute(
            "INSERT OR REPLACE INTO forge_cache VALUES (?,?,?,?)",
            (hash_, code, json.dumps(tests), _now()),
        )


def cache_get(hash_, db_path=None):
    with _conn(db_path) as c:
        row = c.execute(
            "SELECT code, tests_json FROM forge_cache WHERE spec_hash=?", (hash_,)
        ).fetchone()
    return (
        None
        if row is None
        else {"code": row["code"], "tests": json.loads(row["tests_json"])}
    )


def list_tools(db_path=None) -> list[dict]:
    with _conn(db_path) as c:
        return [dict(r) for r in c.execute("SELECT * FROM tools")]
