# gui/server.py
import sys
import uuid
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so "import graph" works when run from anywhere

from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel
from langchain_core.messages import HumanMessage
from langgraph.types import Command

import graph
import mcp_client
from llm import health_check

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
    return {
        "type": "answer",
        "text": out["messages"][-1].content,
        "thread_id": thread_id,
    }


@api.post("/ask")
async def ask(body: AskIn):
    tid = body.thread_id or str(uuid.uuid4())
    return await _run({"messages": [HumanMessage(body.question)]}, tid)


@api.post("/resume")
async def resume(body: ResumeIn):
    return await _run(Command(resume=body.answer), body.thread_id)


STATIC = Path(__file__).parent / "static"
api.mount("/static", StaticFiles(directory=STATIC), name="static")


@api.get("/")
async def index():
    return FileResponse(STATIC / "index.html")
