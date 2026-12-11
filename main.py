import argparse
import asyncio
import os

from langchain_core.messages import HumanMessage

from graph import build_graph
from llm import health_check
from mcp_client import TOOLS, reload
from langgraph.types import Command


THREAD_ID = "forgeagent-main"  # fixed: same notebook page for the whole session


async def ask(app, question: str, auto_approve: bool = False) -> str:
    config = {"configurable": {"thread_id": THREAD_ID}}
    payload = {"messages": [HumanMessage(question)]}
    while True:
        out = await app.ainvoke(payload, config)
        pending = out.get("__interrupt__")
        if not pending:
            return out["messages"][-1].content
        print(pending[0].value["card"])
        answer = "y" if auto_approve else input("Approve? (y/n): ")
        payload = Command(resume=answer)


async def main():
    parser = argparse.ArgumentParser(description="ForgeAgent repo analyzer")
    parser.add_argument("question", nargs="?", help="ask one question and exit")
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        help="skip approvals (eval and tests only)",
    )
    parser.add_argument(
        "--no-code-approval", action="store_true", help="skip approval 2 (code) only"
    )
    args = parser.parse_args()
    if args.no_code_approval or args.auto_approve:
        os.environ["SKIP_CODE_APPROVAL"] = "1"

    health_check()  # fail fast if the LLM is unreachable
    await reload()  # fill TOOLS from the MCP server
    print(f"tools: {[t.name for t in TOOLS]}")
    app = build_graph()

    if args.question:  # one-shot mode
        print(await ask(app, args.question, args.auto_approve))
        return

    print("Ask about the repo (empty line to quit)")  # chat mode
    while True:
        q = input("> ").strip()
        if not q:
            break
        print(await ask(app, q, args.auto_approve))


if __name__ == "__main__":
    asyncio.run(main())
