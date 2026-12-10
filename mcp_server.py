import importlib.util
import os
import sys
from pathlib import Path
import inspect

from dotenv import load_dotenv
from fastmcp import FastMCP

from repo_loader import load_snapshot

ROOT = Path(__file__).resolve().parent
TOOLS_DIR = ROOT / "tools"

load_dotenv(ROOT / ".env")
REPO_PATH = os.environ.get("REPO_PATH") or str(ROOT / "fixtures" / "tiny_repo_v1")

mcp = FastMCP("forgeagent")
SNAPSHOT = load_snapshot(REPO_PATH)


def load_tool_modules() -> list:
    """Import every tools/*.py (except __init__) and return valid modules."""
    modules = []
    for path in sorted(TOOLS_DIR.glob("*.py")):
        if path.name.startswith("__"):
            continue
        spec = importlib.util.spec_from_file_location(f"tools_{path.stem}", path)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception as e:
            print(f"skip {path.name}: {e}", file=sys.stderr)
            continue
        if not hasattr(mod, "SPEC") or not hasattr(mod, "analyze"):
            print(f"skip {path.name}: missing SPEC or analyze", file=sys.stderr)
            continue
        modules.append(mod)
    return modules


MODULES = load_tool_modules()
print(f"loaded tools: {[m.SPEC['name'] for m in MODULES]}", file=sys.stderr)


def make_wrapper(mod):
    analyze = mod.analyze
    sig = inspect.signature(analyze)
    params = [p for name, p in sig.parameters.items() if name != "snapshot"]

    def wrapper(**kwargs):
        return analyze(SNAPSHOT, **kwargs)

    wrapper.__signature__ = sig.replace(parameters=params)
    wrapper.__annotations__ = {
        p.name: p.annotation
        for p in params
        if p.annotation is not inspect.Parameter.empty
    }
    wrapper.__annotations__["return"] = dict
    wrapper.__name__ = mod.SPEC["name"]
    wrapper.__doc__ = mod.SPEC["description"]
    return wrapper


for m in MODULES:
    mcp.tool(name=m.SPEC["name"], description=m.SPEC["description"])(make_wrapper(m))

if __name__ == "__main__":
    mcp.run()
