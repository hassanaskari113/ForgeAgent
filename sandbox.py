import ast, json, os, subprocess, threading, time
import psutil
from schemas import SandboxResult

ALLOWED_IMPORTS = {
    "json",
    "re",
    "math",
    "statistics",
    "collections",
    "itertools",
    "functools",
    "datetime",
    "typing",
    "ast",
    "fnmatch",
}
BLOCKED_CALLS = {"eval", "exec", "compile", "open", "__import__"}
TIMEOUT_S = 5
MAX_MEMORY_MB = 256
MAX_OUTPUT = 1_000_000  # bytes


def static_check(code: str) -> SandboxResult:
    """Bouncer: read the code as text and reject dangerous patterns."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return SandboxResult(
            ok=False, error_type="exception", detail=f"SyntaxError: {e}"
        )

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [(node.module or "").split(".")[0]]
        else:
            mods = []
        for m in mods:
            if m not in ALLOWED_IMPORTS:
                return SandboxResult(
                    ok=False,
                    error_type="blocked_import",
                    detail=f"import '{m}' is not allowed",
                )

        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in BLOCKED_CALLS
        ):
            return SandboxResult(
                ok=False,
                error_type="blocked_import",
                detail=f"call to '{node.func.id}' is not allowed",
            )

        if (
            isinstance(node, ast.Attribute)
            and node.attr.startswith("__")
            and node.attr.endswith("__")
        ):
            return SandboxResult(
                ok=False,
                error_type="blocked_import",
                detail=f"dunder attribute '{node.attr}' is not allowed",
            )

    return SandboxResult(ok=True, error_type="none")


# Tiny trusted script that runs INSIDE the subprocess.
RUNNER = """
import sys, json
payload = json.load(sys.stdin)
ns = {}
exec(compile(payload["code"], "<tool>", "exec"), ns)
sys.stdout.write(json.dumps(ns["analyze"](payload["snapshot"], **payload["params"])))
"""


def run_code(code: str, snapshot: dict, params: dict | None = None):
    """Locked room. Returns (SandboxResult, output_dict_or_None)."""
    payload = json.dumps({"code": code, "snapshot": snapshot, "params": params or {}})
    start = time.time()
    # Windows needs SYSTEMROOT to start Python; everything else is empty.
    env = {"SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
    proc = subprocess.Popen(
        ["python", "-I", "-c", RUNNER],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        text=True,
    )
    killed = {"memory": False}

    def watch_memory():
        try:
            p = psutil.Process(proc.pid)
            while proc.poll() is None:
                if p.memory_info().rss > MAX_MEMORY_MB * 1024 * 1024:
                    killed["memory"] = True
                    proc.kill()
                    return
                time.sleep(0.05)
        except psutil.Error:
            pass

    threading.Thread(target=watch_memory, daemon=True).start()
    try:
        out, err = proc.communicate(payload, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return SandboxResult(
            ok=False,
            error_type="timeout",
            detail=f"exceeded {TIMEOUT_S}s",
            duration_ms=int((time.time() - start) * 1000),
        ), None

    ms = int((time.time() - start) * 1000)
    if killed["memory"]:
        return SandboxResult(
            ok=False,
            error_type="exception",
            detail=f"exceeded {MAX_MEMORY_MB} MB",
            duration_ms=ms,
        ), None
    if proc.returncode != 0:
        return SandboxResult(
            ok=False, error_type="exception", detail=err[-1500:], duration_ms=ms
        ), None
    if len(out) > MAX_OUTPUT:
        return SandboxResult(
            ok=False, error_type="exception", detail="output too large", duration_ms=ms
        ), None
    try:
        return SandboxResult(ok=True, error_type="none", duration_ms=ms), json.loads(
            out
        )
    except json.JSONDecodeError:
        return SandboxResult(
            ok=False,
            error_type="schema_mismatch",
            detail="output was not valid JSON",
            duration_ms=ms,
        ), None
