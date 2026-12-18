# gui/server.py
import sys
import uuid
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, HTTPException
import chat_store
from contextlib import asynccontextmanager
from pydantic import BaseModel
from langchain_core.messages import HumanMessage
from langgraph.types import Command

import graph
import mcp_client
from llm import health_check
import json
from fastapi.responses import FileResponse, StreamingResponse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so "import graph" works when run from anywhere


state = {"app": None}

STEP_LABELS = {
    "build_spec": "Designing the tool...",
    "retrieve": "Looking up examples...",
    "write_code": "Writing code...",
    "static_check": "Checking code safety...",
    "sandbox_test": "Testing in sandbox...",
    "fix_code": "Fixing code...",
    "register": "Registering the tool...",
    "reload": "Reloading tools...",
}


@asynccontextmanager
async def lifespan(_):
    health_check()  # fail fast, same as the CLI
    await mcp_client.reload()  # fill TOOLS from the MCP server
    state["app"] = graph.build_graph()
    yield


api = FastAPI(title="ForgeAgent", lifespan=lifespan)
api.mount(
    "/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static"
)


class AskIn(BaseModel):
    question: str
    thread_id: str | None = None  # omit to start a new conversation


class ResumeIn(BaseModel):
    thread_id: str
    answer: str  # "y", "n", or a note


class RenameIn(BaseModel):
    title: str


async def _run(payload, thread_id: str) -> dict:
    cfg = {"configurable": {"thread_id": thread_id}, "recursion_limit": 60}
    out = await state["app"].ainvoke(payload, cfg)
    pending = out.get("__interrupt__")
    if pending:
        v = pending[0].value
        return {
            "type": "approval",
            "kind": v["type"],
            "card": v["card"],
            "thread_id": thread_id,
        }
    text = out["messages"][-1].content
    chat_store.add_message(thread_id, "assistant", text)
    return {"type": "answer", "text": text, "thread_id": thread_id}


@api.post("/ask")
async def ask(body: AskIn):
    tid = body.thread_id or str(uuid.uuid4())
    chat_store.create_conversation(tid, body.question[:40])
    chat_store.add_message(tid, "user", body.question)
    return await _run({"messages": [HumanMessage(body.question)]}, tid)


@api.post("/resume")
async def resume(body: ResumeIn):
    return await _run(Command(resume=body.answer), body.thread_id)


@api.get("/conversations")
async def conversations():
    return chat_store.list_conversations()


@api.get("/conversations/{conv_id}/messages")
async def conversation_messages(conv_id: str):
    return chat_store.get_messages(conv_id)


@api.patch("/conversations/{conv_id}")
async def rename(conv_id: str, body: RenameIn):
    if not chat_store.rename_conversation(conv_id, body.title.strip()[:80]):
        raise HTTPException(404, "conversation not found")
    return {"ok": True}


@api.delete("/conversations/{conv_id}")
async def delete(conv_id: str):
    if not chat_store.delete_conversation(conv_id):
        raise HTTPException(404, "conversation not found")
    return {"ok": True}


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


async def _stream(payload, thread_id: str):
    cfg = {"configurable": {"thread_id": thread_id}, "recursion_limit": 60}
    app = state["app"]
    try:
        async for mode, chunk in app.astream(
            payload, cfg, stream_mode=["messages", "updates"]
        ):
            if mode == "messages":
                msg, meta = chunk
                text = msg.content
                if (
                    meta.get("langgraph_node") == "agent"
                    and isinstance(text, str)
                    and text
                ):
                    yield _sse({"type": "token", "text": text})
            else:  # "updates"
                if "__interrupt__" in chunk:
                    v = chunk["__interrupt__"][0].value
                    yield _sse(
                        {
                            "type": "approval",
                            "kind": v["type"],
                            "card": v["card"],
                            "thread_id": thread_id,
                        }
                    )
                    return  # stream ends; /resume/stream opens a new one
                for node in chunk:
                    if node in STEP_LABELS:
                        yield _sse(
                            {"type": "step", "node": node, "label": STEP_LABELS[node]}
                        )
        snap = await app.aget_state(cfg)
        text = snap.values["messages"][-1].content
        chat_store.add_message(thread_id, "assistant", text)
        yield _sse({"type": "answer", "text": text, "thread_id": thread_id})
    except Exception as e:
        yield _sse({"type": "error", "message": str(e)})


def _sse_response(gen):
    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@api.post("/ask/stream")
async def ask_stream(body: AskIn):
    tid = body.thread_id or str(uuid.uuid4())
    chat_store.create_conversation(tid, body.question[:40])
    chat_store.add_message(tid, "user", body.question)
    return _sse_response(_stream({"messages": [HumanMessage(body.question)]}, tid))


@api.post("/resume/stream")
async def resume_stream(body: ResumeIn):
    return _sse_response(_stream(Command(resume=body.answer), body.thread_id))


STATIC = Path(__file__).parent / "static"


@api.get("/")
async def index():
    return FileResponse(STATIC / "index.html")
