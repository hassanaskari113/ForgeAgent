import asyncio
from pathlib import Path

from mcp_client import TOOLS, reload

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"

TEMP_TOOL = """
SPEC = {"name": "temp_probe", "description": "temporary test tool", "seed": False}

def analyze(snapshot: dict, n: int = 1) -> dict:
    return {"n": n}
"""


async def _run():
    await reload()
    before = {t.name for t in TOOLS}
    by_name = {t.name: t for t in TOOLS}
    result = await by_name["list_files"].ainvoke({"pattern": "*.py"})

    temp = TOOLS_DIR / "temp_probe.py"
    temp.write_text(TEMP_TOOL)
    try:
        await reload()
        after = {t.name for t in TOOLS}
    finally:
        temp.unlink()
    return before, result, after


def test_client_loads_and_reloads():
    before, result, after = asyncio.run(_run())
    assert before == {"list_files", "count_lines_by_language", "get_file_contents"}
    assert "app/main.py" in str(result)
    assert after == before | {"temp_probe"}
