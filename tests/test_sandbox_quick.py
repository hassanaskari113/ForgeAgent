from repo_loader import load_snapshot
from sandbox import static_check, run_code

snap = load_snapshot("fixtures/tiny_repo_v1")

good = """
def analyze(snapshot, include_fixme=False):
    total = 0
    for f in snapshot["files"]:
        for line in (f["content"] or "").splitlines():
            if "TODO" in line or (include_fixme and "FIXME" in line):
                total += 1
    return {"total": total}
"""
print("static:", static_check(good).ok)
print("run:", run_code(good, snap))
print("with fixme:", run_code(good, snap, {"include_fixme": True})[1])

print("blocked:", static_check("import os\ndef analyze(s): return {}").detail)
print("blocked open:", static_check("def analyze(s):\n    open('x')").detail)

loop = "def analyze(s):\n    while True: pass"
print("timeout:", run_code(loop, snap)[0].error_type)
