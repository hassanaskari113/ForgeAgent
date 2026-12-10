import argparse
import asyncio

from langchain_core.messages import HumanMessage

from graph import build_graph
from llm import health_check
from mcp_client import TOOLS, reload

THREAD_ID = "forgeagent-main"  # fixed: same notebook page for the whole session


async def ask(app, question: str) -> str:
    config = {"configurable": {"thread_id": THREAD_ID}}
    out = await app.ainvoke({"messages": [HumanMessage(question)]}, config)
    return out["messages"][-1].content


async def main():
    parser = argparse.ArgumentParser(description="ForgeAgent repo analyzer")
    parser.add_argument("question", nargs="?", help="ask one question and exit")
    args = parser.parse_args()

    health_check()  # fail fast if the LLM is unreachable
    await reload()  # fill TOOLS from the MCP server
    print(f"tools: {[t.name for t in TOOLS]}")
    app = build_graph()

    if args.question:  # one-shot mode
        print(await ask(app, args.question))
        return

    print("Ask about the repo (empty line to quit)")  # chat mode
    while True:
        q = input("> ").strip()
        if not q:
            break
        print(await ask(app, q))


if __name__ == "__main__":
    asyncio.run(main())
