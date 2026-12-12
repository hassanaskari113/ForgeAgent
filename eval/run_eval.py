import argparse
import asyncio
import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path

from langchain_core.messages import HumanMessage
from langgraph.types import Command

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = str(ROOT / "fixtures" / "tiny_repo_v1")


def grade(answer: str, expected, mode: str) -> bool:
    text = str(answer)
    if mode == "equals":
        return (
            re.search(rf"(?<![\d.]){re.escape(str(expected))}(?![\d.]|,\d)", text)
            is not None
        )
    return str(expected).lower() in text.lower()


def reset_forged():
    for p in (ROOT / "tools").glob("*.py"):
        if not p.name.startswith(("seed_", "__")):
            p.unlink()
    db = ROOT / "forge.db"
    if db.exists():
        c = sqlite3.connect(db)
        c.execute("DELETE FROM tools WHERE seed = 0")
        c.execute("DELETE FROM forge_cache")
        c.commit()
        c.close()


def forged_count():
    return len(
        [
            p
            for p in (ROOT / "tools").glob("*.py")
            if not p.name.startswith(("seed_", "__"))
        ]
    )


async def ask(app, question):
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 60}
    inp = {"messages": [HumanMessage(question)]}
    while True:
        out = await app.ainvoke(inp, cfg)
        state = await app.aget_state(cfg)
        if state.next:  # paused at an approval
            inp = Command(resume="y")
            continue
        return out


async def main(reset: bool):
    if reset:
        reset_forged()
    os.environ["SKIP_CODE_APPROVAL"] = "1"
    qs = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    qs.sort(key=lambda q: q["repo"] != "fixture")  # fixture first (stable sort)

    import graph
    import mcp_client

    app = None
    current = None
    rows = []
    for q in qs:
        repo = FIXTURE if q["repo"] == "fixture" else os.environ["INVOICEBOT_PATH"]
        if repo != current:
            os.environ["REPO_PATH"] = repo
            current = repo
            await mcp_client.reload()
            graph._docs_ready = False
            app = graph.build_graph()
        before = forged_count()
        t0 = time.time()
        try:
            out = await ask(app, q["question"])
            answer = out["messages"][-1].content
            attempts = out.get("attempt", 0)
        except Exception as e:
            answer, attempts = f"ERROR: {e}", 0
        rows.append(
            {
                "id": q["id"],
                "category": q["category"],
                "solved": grade(answer, q["expected"], q["match"]),
                "forged": forged_count() > before,
                "attempts": attempts,
                "secs": round(time.time() - t0, 1),
                "answer": answer[:80].replace("\n", " "),
            }
        )
        print(rows[-1], flush=True)

    print("\nid   cat    solved forged attempts secs")
    for r in rows:
        print(
            f"{r['id']}  {r['category']:<6} {str(r['solved']):<6} "
            f"{str(r['forged']):<6} {r['attempts']:<8} {r['secs']}"
        )
    solved = sum(r["solved"] for r in rows)
    print(f"\nSolved {solved}/{len(rows)}")
    Path(ROOT / "eval" / "last_run.json").write_text(
        json.dumps(rows, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--reset", action="store_true", help="delete forged tools and cache first"
    )
    asyncio.run(main(ap.parse_args().reset))
