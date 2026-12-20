import registry
import os
import json
import rag
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import StateGraph, END
from langchain_core.messages import SystemMessage, AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.types import interrupt


from schemas import ToolSpec, ForgeState, ForgeBundle, TestCase
from llm import agent_with_tools, apace, agent_llm, builder_structured
from mcp_client import TOOLS
from mcp_client import reload as reload_mcp
from pydantic import ValidationError
from repo_loader import load_snapshot
from functools import lru_cache
import sandbox

ROOT = Path(__file__).resolve().parent
TOOLS_DIR = ROOT / "tools"
FIXTURES = ROOT / "fixtures"
DUP_THRESHOLD = float(os.getenv("DUP_THRESHOLD", "0.80"))
MIN_DOC_SCORE = 0.12
_docs_ready = False

JUDGE_PROMPT = (
    "Existing tool:\n{old}\n\nNew tool request:\n{new}\n\n"
    "Would the existing tool return the SAME answer to the question the new "
    "tool is meant to answer? Different counted unit (files vs comments), "
    "different filter, or different result shape means NO. "
    "Reply with exactly one word: YES or NO."
)


SYSTEM_PROMPT = " ".join(  # noqa: FLY002
    [
        "Only answer questions about the analyzed repository. For anything else "  # noqa: ISC004
        "(general knowledge, trivia), say briefly that you can only answer "
        "questions about this repo, and do not call any tool.",
        "Answer only the user's latest question. Do not repeat earlier answers.",
        "You analyze one code repository using the tools you are given.",
        "Always use a tool to get facts; never guess or count by hand.",
        "File paths use '/'. Keep answers short and exact.",
        "You can only READ the repo. You cannot edit files; say so if asked.",
        "If NO existing tool can compute the answer directly (for example counting "  # noqa: ISC004
        "TODO comments, or any search or statistic), you MUST call request_new_tool. "
        "Reading files one by one and counting yourself is not allowed.",
        "When you request a tool, make it specific to the question (for example "  # noqa: ISC004
        "count_todo_comments, counting only real comments, not text inside strings) "
        "and name result keys clearly, such as total and by_file.",
        "Only add parameters the question needs; a simple count needs none.",
        "For questions about what the project is, how it works or what its docs "  # noqa: ISC004
        "and comments say, use search_repo_docs; do NOT forge a tool for that.",
        "If list_files or count_lines_by_language already returns the data (file "  # noqa: ISC004
        "counts, line counts per file or per language), use them and do the simple "
        "counting or comparison yourself. Forge a tool only for analysis of file "
        "CONTENT or data the seed tools do not return.",
        "If tool creation was declined, do not request the same tool again; answer "  # noqa: ISC004
        "with existing tools or say you cannot answer.",
    ]
)


BUILDER_PROMPT = """You write one Python tool file for a repo analyzer.
Contract:
- Define SPEC exactly like this (note the capital F): SPEC = {{"name": "<tool name>", "description": "<one line>", "seed": False}}
- Define analyze(snapshot: dict, <typed params>) -> dict
- snapshot["files"] is a list of {{path, ext, language, size, lines, content}}; content may be None.
- Return a dict whose keys are EXACTLY: {keys}
- Allowed imports only: json, re, math, statistics, collections, itertools, functools, datetime, typing, ast, fnmatch.
- No file access, no eval/exec/open, no dunder attributes. Never raise: return {{"error": "..."}}.
- Count only REAL comments, not text inside strings. Handle '#' and '//' comment styles.
- Do NOT import os, sys, pathlib or anything else not in the allowed list. You never need them:
  the snapshot already holds every file's path and content. For a file name use f["path"].split("/")[-1].
- The ONLY imports you may use are: json, re, math, statistics, collections, itertools, functools, datetime, typing, ast, fnmatch.
- Write the complete file: SPEC, then analyze(snapshot: dict, ...) -> dict. Nothing else at top level.
- This is Python, not JSON: write True/False/None, never true/false/null.
- Every test must have a non-empty expected dict with exact values you verified by hand from the fixture.
- If a test expects a per-file dict, it must list EVERY path in the snapshot, including files whose content is None (value 0).
- Tests run on the FIXTURE files shown below. Use their exact paths in expected, and work out expected values by reading those files line by line. Never invent file names.
- Do NOT wrap analyze() in try/except and do NOT return an "error" key. Let exceptions propagate so the sandbox can report the real error.
Also write tests. Each test: name, fixture, params, expected (dict), match "subset".
Fixture must be "tiny_repo_v1" (files only, NO git history) or "tiny_repo_v2" (a git repo with 3 commits, no TODO comments: use it for ANY question about commits, authors or file history).
Expected values must be ones you can verify by hand from the fixture.

Tool to build:
{spec}

Examples of known-good tool files:
{examples}
{feedback}"""


async def _same_job(old_name, old_desc, spec) -> bool:
    prompt = JUDGE_PROMPT.format(
        old=f"{old_name}: {old_desc}",
        new=f"{spec.name}: {spec.description}. Result keys: "
        f"{', '.join(spec.result_keys)}",
    )
    try:
        await apace()
        reply = await agent_llm.ainvoke(prompt)
        return str(reply.content).strip().upper().startswith("YES")
    except Exception:
        return False  # fail open: never block a forge because the judge failed


@tool(args_schema=ToolSpec)
def request_new_tool(**kwargs) -> str:
    """Call this ONLY when no existing tool can answer the question.
    Describe the tool you need. It will be built after human approval."""
    return "forge requested"  # never actually executed


def _ensure_docs_indexed() -> bool:
    global _docs_ready
    if _docs_ready:
        return True
    repo = os.getenv("REPO_PATH") or str(ROOT / "fixtures" / "tiny_repo_v1")
    rag.index_repo_docs(load_snapshot(repo))
    _docs_ready = True
    return True


@tool
def search_repo_docs(query: str, k: int = 4) -> str:
    """Search the repo's README, docs and code comments by meaning.
    Use for questions about what the project does or how it works."""
    if not _ensure_docs_indexed():
        return "Docs search is unavailable: no repo is configured."
    hits = [
        h for h in rag.search(rag.REPO_DOCS, query, k) if h["score"] >= MIN_DOC_SCORE
    ]
    if not hits:
        return "No relevant documentation found."
    return json.dumps([{"source": h["source"], "snippet": h["snippet"]} for h in hits])


async def agent_node(state: ForgeState) -> dict:
    llm = agent_with_tools(TOOLS + [request_new_tool, search_repo_docs])
    msgs = [SystemMessage(SYSTEM_PROMPT)] + state["messages"]
    err = None
    reply = None
    for _ in range(2):  # one retry
        try:
            await apace()
            reply = await llm.ainvoke(msgs)
            break
        except Exception as e:
            err = e
    if reply is None:
        reply = AIMessage(f"The model failed twice: {err}")
    if not reply.content and not reply.tool_calls:
        reply = AIMessage("I have no tool that can answer this yet.")
    return {"messages": [reply]}


async def tool_node(state: ForgeState) -> dict:
    """Run every tool call the LLM asked for, reading the LIVE TOOLS list."""
    by_name = {t.name: t for t in TOOLS + [search_repo_docs]}
    results = []
    for call in state["messages"][-1].tool_calls:
        t = by_name.get(call["name"])
        if t is None:
            out = f"error: unknown tool {call['name']}"
        else:
            try:
                out = await t.ainvoke(call["args"])
            except Exception as e:
                out = f"error: {e}"
        results.append(ToolMessage(content=str(out), tool_call_id=call["id"]))
    return {"messages": results}


def route_agent(state: ForgeState):
    last = state["messages"][-1]
    calls = getattr(last, "tool_calls", None) or []
    if not calls:
        return "end"
    if any(c["name"] == "request_new_tool" for c in calls):
        return "forge"
    return "tools"


def _forge_call(state):
    """Find the request_new_tool call in the last AI message."""
    for c in state["messages"][-1].tool_calls:
        if c["name"] == "request_new_tool":
            return c
    return None


def _latest_question(messages) -> str:
    for m in reversed(messages):
        if m.type == "human" and not m.additional_kwargs.get("internal"):
            return m.content
    return ""


def _others(state, call) -> list:
    """Reply to every tool call except the forge call."""
    return [
        ToolMessage(
            content="Skipped: handle one tool request at a time.",
            tool_call_id=c["id"],
        )
        for c in state["messages"][-1].tool_calls
        if c["id"] != call["id"]
    ]


async def build_spec(state: ForgeState) -> dict:
    call = _forge_call(state)
    question = _latest_question(state["messages"])
    reply = ToolMessage(content="", tool_call_id=call["id"])

    try:
        spec = ToolSpec(**call["args"])
    except ValidationError as e:
        reply.content = f"Invalid tool spec: {e}. Fix it or answer without a tool."
        return {
            "messages": [reply] + _others(state, call),
            "status": "answering",
            "duplicate_of": None,
        }

    spec_dict = spec.model_dump()
    h = registry.spec_hash(spec_dict)

    dup = None
    cached = None
    if registry.tool_exists(spec.name):
        dup = spec.name
    else:
        cached = registry.cache_get(h)
        if not cached:
            cands = [
                (t["name"], rag.spec_text(t["name"], t["description"]))
                for t in registry.list_tools()
            ]
            name, score = rag.most_similar(
                rag.spec_text(spec.name, spec.description, spec.result_keys), cands
            )
            if name and score >= DUP_THRESHOLD:
                old = next(t for t in registry.list_tools() if t["name"] == name)
                if await _same_job(name, old["description"], spec):
                    dup = name

    if dup:
        registry.log_run(question, spec.name, spec_dict, 0, "duplicate_skipped")
        reply.content = f"Tool {dup} already does this, use it."
        return {
            "messages": [reply] + _others(state, call),
            "status": "answering",
            "duplicate_of": dup,
        }

    if cached:
        bundle = ForgeBundle(
            code=cached["code"], tests=[TestCase(**t) for t in cached["tests"]]
        )
        reply.content = (
            "This spec was built before. Replaying the saved build; "
            "code approval is still required."
        )
        return {
            "messages": [reply] + _others(state, call),
            "question": question,
            "spec": spec,
            "bundle": bundle,
            "status": "forging",
            "duplicate_of": None,
            "attempt": 0,
            "last_error": "",
            "replay": True,
        }

    reply.content = "Spec accepted. Waiting for approval."
    return {
        "messages": [reply] + _others(state, call),
        "question": question,
        "spec": spec,
        "status": "forging",
        "duplicate_of": None,
        "attempt": 0,
        "last_error": "",
        "replay": False,
    }


def route_build_spec(state: ForgeState) -> str:
    if state.get("status") != "forging":
        return "duplicate"
    return "replay" if state.get("replay") else "new"


def _card(spec) -> str:
    params = ", ".join(f"{p.name}:{p.type}" for p in spec.params) or "none"
    return (
        f"\n--- New tool request ---\n"
        f"Name:        {spec.name}\n"
        f"Description: {spec.description}\n"
        f"Parameters:  {params}\n"
        f"Returns:     {spec.returns}\n"
        f"Result keys: {', '.join(spec.result_keys)}\n"
    )


async def approve_spec(state: ForgeState) -> dict:
    answer = interrupt({"type": "approve_spec", "card": _card(state["spec"])})
    if str(answer).strip().lower() in ("y", "yes", "true"):
        return {"spec_approved": True}
    return {"spec_approved": False, "status": "declined"}


def route_approve_spec(state: ForgeState) -> str:
    return "yes" if state.get("spec_approved") else "no"


async def fail_gracefully(state: ForgeState) -> dict:
    if os.getenv("FORGE_DEBUG") == "1":
        print(
            "FORGE FAILED:",
            state.get("status"),
            "|",
            state.get("last_error"),
            flush=True,
        )
    spec = state.get("spec")
    name = spec.name if spec else None
    if state.get("status") == "declined":
        registry.log_run(
            state.get("question", ""),
            name,
            spec.model_dump() if spec else {},
            0,
            "declined",
        )
        text = "Tool creation was declined. I will answer with existing tools if I can."
    else:
        text = f"Tool creation failed: {state.get('last_error', 'unknown error')}"
    return {"messages": [AIMessage(text)]}


async def retrieve_context(state: ForgeState) -> dict:
    spec = state["spec"]
    rag.index_tool_templates(TOOLS_DIR)
    found = rag.similar_templates(f"{spec.name}: {spec.description}", k=3)
    if not found:
        found = [
            (p.name, p.read_text(encoding="utf-8"))
            for p in sorted(TOOLS_DIR.glob("seed_*.py"))
        ]
    examples = [f"# {name}\n{code}" for name, code in found]
    snap = _snapshot("tiny_repo_v1")
    fixture = ["\n=== FIXTURE tiny_repo_v1 (tests run on exactly these files) ==="]
    fixture.append(
        "All paths in snapshot['files']: " + ", ".join(f["path"] for f in snap["files"])
    )
    for f in snap["files"]:
        if f.get("content") is not None:
            fixture.append(f"--- {f['path']} ---\n{f['content']}")
        else:
            fixture.append(
                f"--- {f['path']} --- (content is None, skipped by the loader)"
            )
    snap2 = _snapshot("tiny_repo_v2")
    fixture.append(
        "\n=== FIXTURE tiny_repo_v2 (git repo, use for commit/author/history questions) ==="
    )
    fixture.append(
        "All paths in snapshot['files']: "
        + ", ".join(f["path"] for f in snap2["files"])
    )
    for f in snap2["files"]:
        if f.get("content") is not None:
            fixture.append(f"--- {f['path']} ---\n{f['content']}")
    fixture.append(
        "snapshot['git']['commits'] (newest first), each with hash, author, date, "
        "message and files [{path, added, deleted}]:"
    )
    for c in snap2["git"]["commits"]:
        files = ", ".join(
            f"{x['path']} (+{x['added']}/-{x['deleted']})" for x in c["files"]
        )
        fixture.append(f"{c['author']} | {c['date']} | {c['message']} | {files}")
    return {"examples": "\n\n".join(examples) + "\n".join(fixture)}


async def write_code(state: ForgeState) -> dict:
    spec = state["spec"]
    feedback = ""
    if state.get("last_error") and state.get("bundle"):
        feedback = (
            f"\nPrevious attempt failed:\n{state['last_error']}\n"
            f"Previous code:\n{state['bundle'].code}\n"
            f"Fix it. Remove any import that is not in the allowed list."
        )
    prompt = BUILDER_PROMPT.format(
        keys=", ".join(spec.result_keys),
        spec=spec.model_dump_json(indent=2),
        examples=state.get("examples", ""),
        feedback=feedback,
    )
    await apace()
    try:
        bundle = await builder_structured(ForgeBundle).ainvoke(prompt)
    except Exception as e:
        return {
            "bundle": None,
            "last_error": f"schema_mismatch: builder output invalid: {e}",
        }
    return {"bundle": bundle, "last_error": ""}


@lru_cache(maxsize=None)
def _snapshot(fixture: str) -> dict:
    if (
        fixture == "tiny_repo_v2"
    ):  # generated git repo (see fixtures/make_git_fixture.py)
        from fixtures.make_git_fixture import make_tiny_repo_v2

        return load_snapshot(make_tiny_repo_v2())
    return load_snapshot(str(FIXTURES / fixture))


def _matches(actual: dict, expected: dict, mode: str) -> bool:
    if not expected:
        return False
    if mode == "equals":
        return actual == expected
    return all(k in actual and actual[k] == v for k, v in expected.items())


async def static_check_node(state: ForgeState) -> dict:
    if not state.get("bundle"):
        return {"last_error": state.get("last_error") or "no code produced"}
    res = sandbox.static_check(state["bundle"].code)
    if res.ok:
        return {"last_error": ""}
    return {"last_error": f"{res.error_type}: {res.detail}"}


def _is_trivial(expected: dict) -> bool:
    return all(v in (0, [], {}, "", None) for v in expected.values())


async def sandbox_test(state: ForgeState) -> dict:
    if not state.get("bundle"):
        return {"last_error": state.get("last_error") or "no code produced"}
    bundle, spec = state["bundle"], state["spec"]
    if all(_is_trivial(t.expected) for t in bundle.tests):
        return {
            "last_error": "test_failed: tests are trivial; add a test whose "
            "expected result is non-empty and verified by hand from the fixture"
        }
    for t in bundle.tests:
        snap = _snapshot(t.fixture)
        res, out = sandbox.run_code(bundle.code, snap, t.params)
        if not res.ok:
            return {"last_error": f"{res.error_type}: {res.detail}"}
        missing = [k for k in spec.result_keys if k not in out]
        if missing:
            return {
                "last_error": f"schema_mismatch: missing keys {missing}, got {list(out)}"
            }
        res2, out2 = sandbox.run_code(bundle.code, snap, t.params)
        if out2 != out:
            return {
                "last_error": f"nondeterministic: test {t.name} gave different outputs"
            }
        if not _matches(out, t.expected, t.match):
            return {
                "last_error": f"test_failed: {t.name} expected {t.expected}, got {out}"
            }
    return {"last_error": ""}


def route_check(state: ForgeState) -> str:
    if not state.get("last_error"):
        return "ok"
    return "retry" if state.get("attempt", 0) < 3 else "give_up"


async def fix_code(state: ForgeState) -> dict:
    return {"attempt": state.get("attempt", 0) + 1}


def _code_card(state) -> str:
    b = state["bundle"]
    tests = "\n".join(f"  PASS {t.name}: {t.expected}" for t in b.tests)
    return (
        f"\n--- Generated code for {state['spec'].name} ---\n"
        f"{b.code}\n"
        f"--- Tests (all passed) ---\n{tests}\n"
        f"Attempts used: {state.get('attempt', 0)}\n"
        f"Answer y (save), n (discard), or type a note to request changes."
    )


async def approve_code(state: ForgeState) -> dict:
    if os.getenv("SKIP_CODE_APPROVAL") == "1":
        return {"code_approved": True, "human_feedback": ""}
    answer = str(interrupt({"type": "approve_code", "card": _code_card(state)})).strip()
    low = answer.lower()
    if low in ("y", "yes"):
        return {"code_approved": True, "human_feedback": ""}
    if low in ("n", "no", ""):
        return {"code_approved": False, "status": "declined"}
    return {
        "code_approved": None,
        "human_feedback": answer,
        "last_error": f"human_feedback: {answer}",
        "attempt": state.get("attempt", 0) + 1,
    }


def route_approve_code(state: ForgeState) -> str:
    if state.get("code_approved") is True:
        return "yes"
    if state.get("code_approved") is False:
        return "no"
    # a note: retry if attempts remain, else give up
    return "note" if state.get("attempt", 0) < 3 else "no"


async def register_tool(state: ForgeState) -> dict:
    spec, bundle = state["spec"], state["bundle"]
    path = TOOLS_DIR / f"{spec.name}.py"
    path.write_text(bundle.code, encoding="utf-8")
    spec_dict = spec.model_dump()
    registry.add_tool(
        spec.name,
        spec.description,
        spec_dict["params"],
        str(path),
        bundle.code,
        len(bundle.tests),
        state.get("attempt", 0),
    )
    registry.cache_put(
        registry.spec_hash(spec_dict),
        bundle.code,
        [t.model_dump() for t in bundle.tests],
    )
    registry.log_run(
        state.get("question", ""),
        spec.name,
        spec_dict,
        state.get("attempt", 0),
        "registered",
    )
    return {"tool_name": spec.name, "status": "registered"}


async def reload_tools(state: ForgeState) -> dict:
    await reload_mcp()
    name = state["tool_name"]
    note = (
        f"Tool {name} is now available. "
        f"Use it to answer the user's latest question: {state.get('question', '')}"
    )
    return {"messages": [HumanMessage(note, additional_kwargs={"internal": True})]}


def route_fail(state: ForgeState) -> str:
    return "agent" if state.get("status") == "declined" else "end"


serde = JsonPlusSerializer(
    allowed_msgpack_modules=[
        ("schemas", "ToolSpec"),
        ("schemas", "ForgeBundle"),
    ]
)


def build_graph():
    g = StateGraph(ForgeState)
    g.add_node("agent", agent_node)
    g.add_node("tools", tool_node)
    g.add_node("build_spec", build_spec)
    g.add_node("approve_spec", approve_spec)
    g.add_node("fail", fail_gracefully)
    g.add_node("retrieve", retrieve_context)
    g.add_node("write_code", write_code)
    g.add_node("static_check", static_check_node)
    g.add_node("sandbox_test", sandbox_test)
    g.add_node("fix_code", fix_code)
    g.add_node("approve_code", approve_code)
    g.add_node("register", register_tool)
    g.add_node("reload", reload_tools)
    g.set_entry_point("agent")
    g.add_conditional_edges(
        "agent",
        route_agent,
        {"tools": "tools", "forge": "build_spec", "end": END},
    )
    g.add_edge("tools", "agent")
    g.add_conditional_edges(
        "build_spec",
        route_build_spec,
        {"new": "approve_spec", "replay": "static_check", "duplicate": "agent"},
    )
    g.add_conditional_edges(
        "approve_spec", route_approve_spec, {"yes": "retrieve", "no": "fail"}
    )
    g.add_edge("retrieve", "write_code")
    g.add_edge("write_code", "static_check")
    g.add_conditional_edges(
        "static_check",
        route_check,
        {"ok": "sandbox_test", "retry": "fix_code", "give_up": "fail"},
    )
    g.add_conditional_edges(
        "sandbox_test",
        route_check,
        {"ok": "approve_code", "retry": "fix_code", "give_up": "fail"},
    )
    g.add_conditional_edges(
        "approve_code",
        route_approve_code,
        {"yes": "register", "no": "fail", "note": "write_code"},
    )
    g.add_edge("fix_code", "write_code")
    g.add_edge("register", "reload")
    g.add_edge("reload", "agent")
    g.add_conditional_edges(
        "fail", route_fail, {"agent": "agent", "end": END}
    )  # agent answers with existing tools

    return g.compile(checkpointer=MemorySaver(serde=serde))
