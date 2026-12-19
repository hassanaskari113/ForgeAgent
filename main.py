import argparse
import asyncio
import os

from langchain_core.messages import HumanMessage

from graph import build_graph
from llm import health_check
from mcp_client import TOOLS, reload
from langgraph.types import Command


THREAD_ID = "forgeagent-main"  # fixed: same notebook page for the whole session
STEP_LABELS = {  # same idea as the server; could move to a shared file later
    "build_spec": "Designing the tool...",
    "retrieve": "Looking up examples...",
    "write_code": "Writing code...",
    "static_check": "Checking code safety...",
    "sandbox_test": "Testing in sandbox...",
    "fix_code": "Fixing code...",
    "register": "Registering the tool...",
    "reload": "Reloading tools...",
}


async def ask_stream(app, question: str, auto_approve: bool = False) -> None:
    """Like ask(), but prints tokens and forge steps live."""
    config = {"configurable": {"thread_id": THREAD_ID}, "recursion_limit": 60}
    payload = {"messages": [HumanMessage(question)]}
    while True:
        card = None  # set when the graph pauses for approval
        streamed = False  # did any token reach the screen?
        async for mode, chunk in app.astream(
            payload, config, stream_mode=["messages", "updates"]
        ):
            if mode == "messages":
                msg, meta = chunk
                text = msg.content
                if (
                    meta.get("langgraph_node") == "agent"
                    and isinstance(text, str)
                    and text
                ):
                    print(text, end="", flush=True)
                    streamed = True
            else:  # "updates"
                if "__interrupt__" in chunk:
                    card = chunk["__interrupt__"][0].value["card"]
                else:
                    for node in chunk:
                        if node in STEP_LABELS:
                            print(f"\n[{STEP_LABELS[node]}]", flush=True)
        if card is None:  # finished, no approval needed
            if not streamed:  # nothing streamed, so print the stored answer
                snap = await app.aget_state(config)
                print(snap.values["messages"][-1].content, end="")
            print()
            return
        print("\n" + card)
        answer = "y" if auto_approve else input("Approve? (y/n or a note): ")
        payload = Command(resume=answer)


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
        await ask_stream(app, args.question, args.auto_approve)
        return

    print("Ask about the repo (empty line to quit)")  # chat mode
    while True:
        q = input("> ").strip()
        if not q:
            break
        await ask_stream(app, q, args.auto_approve)


if __name__ == "__main__":
    asyncio.run(main())
