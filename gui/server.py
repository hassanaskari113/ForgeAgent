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


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so "import graph" works when run from anywhere


state = {"app": None}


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


@api.post("/resume")
async def resume(body: ResumeIn):
    return await _run(Command(resume=body.answer), body.thread_id)


STATIC = Path(__file__).parent / "static"


@api.get("/")
async def index():
    return FileResponse(STATIC / "index.html")
