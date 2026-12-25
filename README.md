# ForgeAgent

**A self-extending repository-analyzer agent.** Ask it a question about a code repository. If it has no tool for that question, it writes one, tests it in a sandbox, asks a human for approval, registers it, and then answers.

Built with LangGraph, LangChain, MCP (FastMCP), RAG and FastAPI.

![Python](https://img.shields.io/badge/Python-3.x-blue)
![LangGraph](https://img.shields.io/badge/LangGraph-Agent-green)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)

## Team

| Name | Roll No. |
|---|---|
| Abdulrahman | BCSF24M009 |
| Rabia Mubeen | BCSF24M024 |
| Syed Hassan Askari | BCSF24M029 |
| Saad Mujib | BCSF24M042 |

## 1. Why this project

A normal AI agent can only use the tools its developers wrote in advance. Repository questions are open-ended ("How many TODO comments are there?", "Which files changed most in git history?"). No fixed tool set can cover all of them.

ForgeAgent tackles this by letting the agent build the missing tool itself. Generated code is untrusted, so the project is built around safety: static code checks, a locked-down sandbox, tests on hand-verified fixtures, and a human who must approve before anything is built or saved.

## 2. What it does

1. The user asks a question about a repository (CLI or web GUI).
2. The agent tries its existing tools (list files, count lines by language, read a file, search the repo docs, and any tool it forged earlier).
3. If no tool fits, the agent calls the control tool `request_new_tool`. This starts the **forge loop**:
   1. **Spec:** the agent describes the new tool (name, parameters, return keys).
   2. **Duplicate check:** if a similar tool already exists, it is reused instead of rebuilt.
   3. **Approval 1:** a human must say yes before any code is generated.
   4. **Write code:** a code-specialised LLM returns the tool plus its tests.
   5. **Static check and sandbox test:** unsafe code is rejected; safe code is run against small fixture repos.
   6. **Fix loop:** on failure, the error goes back to the builder. Maximum 3 attempts.
   7. **Approval 2:** the human reviews the code and test results. They can approve, decline, or send a short note for one more fix attempt.
   8. **Register and reload:** the tool file is saved in `tools/`, recorded in the SQLite registry, and the MCP server is restarted so the tool goes live.
4. The agent uses the new tool and answers the original question. Next time the tool already exists.

## 3. Architecture

```
User (CLI / Web GUI)
        |
  LangGraph agent  (state + checkpointer, 13 nodes)
        |
   +----+------------------------+
   |                             |
MCP client                 Forge subgraph
(langchain-mcp-adapters)   spec -> approve -> code -> check -> test -> approve -> register
   |                             |
MCP server (FastMCP)       Sandbox (AST check + subprocess)
loads every file in tools/
   |
Repo loader (trusted, read-only) -> RepoSnapshot JSON

LLM clients: agent_llm + builder_llm (configured only through .env)
RAG store: repo docs + tool templates (local embeddings)
SQLite: tool registry, forge run history, forge cache
```

| Component | Job |
|---|---|
| **LangGraph agent** | Answers with existing tools or routes to the forge loop. A checkpointer keeps state across the MCP reload. |
| **MCP server (FastMCP)** | Runs as a subprocess and registers every file in `tools/` as an MCP tool. Restarting it makes new tools live. |
| **Repo loader (trusted)** | Walks the repo and git log once and builds a `RepoSnapshot` JSON. Generated code only sees this plain data, never the filesystem. |
| **Sandbox** | AST allowlist check, then a subprocess with an empty environment, 5 s timeout and a memory watch. |
| **RAG store** | Chroma collections for repo docs and known-good tool templates. Embeddings are local (`all-MiniLM-L6-v2`), so retrieval never depends on a provider quota. |
| **SQLite registry** | Tools table, forge run history, and `forge_cache` (a successful build can be replayed with zero LLM calls). |

### Graph nodes

`agent`, `tools`, `build_spec`, `approve_spec`, `retrieve`, `write_code`, `static_check`, `sandbox_test`, `fix_code`, `approve_code`, `register`, `reload`, `fail`

### Tools

| Tool | Kind |
|---|---|
| `list_files`, `count_lines_by_language`, `get_file_contents` | Seed (hand-written, MCP) |
| `search_repo_docs` | Agent tool (RAG over the repo's docs) |
| `request_new_tool` | Control tool. It never executes; its call routes the graph to the forge loop. |
| `count_todo_comments`, `largest_files`, `most_changed_files`, `longest_python_functions`, ... | Forged by the agent at run time |

Every tool file has the same shape (`SPEC` dict plus `analyze(snapshot, **params) -> dict`), so seed and forged tools load identically.

## 4. Safety design

- **Human approval:** nothing is built without a yes (Approval 1) and nothing is saved without a yes (Approval 2), using LangGraph `interrupt()`. `--auto-approve` exists only for evaluation runs and automated tests.
- **Static check (AST):** allowed imports are only `json, re, math, statistics, collections, itertools, functools, datetime, typing, ast, fnmatch`. Calls to `eval`, `exec`, `compile`, `open` and `__import__`, and any dunder attribute access, are rejected.
- **Sandbox:** `python -I` subprocess, empty environment, snapshot passed through stdin, 5 s timeout, output size cap, memory watch.
- **Tests on fixtures:** the LLM writes both the tool and its tests, so a wrong test could pass a wrong tool. Tests therefore run on small hand-written fixture repos with answers verified by hand. Each build also gets a determinism check (run twice, same output) and a result-schema check.
- **Duplicate-tool check:** a new spec is rejected if the name exists, if it is very similar to an existing tool (local embeddings and a similarity threshold), or if its spec hash is in `forge_cache` (then the cached build is replayed).
- **Retry cap:** 3 attempts per forge run.

## 5. LLM access and fallbacks

Two clients, both configured only through `.env` (no hard-coded URLs, keys or model names):

- `agent_llm`: fast, reliable tool calling (routing and answers).
- `builder_llm`: strongest available code model (spec, code, tests, fixes).

The project currently runs through **OmniRoute**, a gateway that exposes one OpenAI-compatible endpoint with provider fallback. Switching between OmniRoute and direct providers (Groq, Cerebras, NVIDIA NIM, Qwen, Google Gemini) needs only the six `.env` values `AGENT_*` and `BUILDER_*` (base URL, API key, model). No code change.

Fallback layers: provider backups or OmniRoute combos, a startup health check, `forge_cache` replay without any LLM call, and a pre-recorded demo.

## 6. Project layout

```
forge_agent/
  main.py            CLI entry
  graph.py           LangGraph nodes, edges, routing
  llm.py             agent_llm and builder_llm from .env
  schemas.py         Pydantic models and ForgeState
  repo_loader.py     builds RepoSnapshot (files and git history)
  mcp_server.py      FastMCP server, loads tools/*.py
  mcp_client.py      connect, get_tools(), reload()
  sandbox.py         static AST check and subprocess runner
  rag.py             Chroma indexes, local embeddings
  registry.py        SQLite helpers
  tools/             seed and forged tools
  fixtures/          hand-verified fixture repos for tests
  eval/              evaluation questions and runners
  gui/               FastAPI server and web interface
  tests/             pytest suite
  .env.example       template for settings (copy to .env)
```

## 7. Setup

Windows (PowerShell):

```powershell
git clone https://github.com/hassanaskari113/ForgeAgent.git
cd ForgeAgent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS/Linux, replace the activate and copy commands with:

```bash
source .venv/bin/activate
cp .env.example .env
```

Edit `.env` and fill in:

| Variable | Meaning |
|---|---|
| `AGENT_BASE_URL`, `AGENT_API_KEY`, `AGENT_MODEL` | LLM for routing and answers |
| `BUILDER_BASE_URL`, `BUILDER_API_KEY`, `BUILDER_MODEL` | LLM for writing code |
| `REPO_PATH` | Path of the repository to analyze |
| `LANGSMITH_*` | Optional tracing |

Never commit `.env`.

## 8. Usage

**CLI**

Run these from the project root with the virtual environment activated.

```powershell
python main.py "How many TODO comments are there?"
python main.py "..." --auto-approve          # skips both approvals (evaluation only)
python main.py "..." --no-code-approval      # skips approval 2 only
```

At each approval the CLI prints a card and waits for `y` or `n`. At approval 2 any other text is treated as a change request.

**Web GUI**

```powershell
uvicorn gui.server:api --port 8000
```

Open http://localhost:8000. Approval cards appear in the chat with Approve and Decline buttons (and a note box when reviewing code).

**Tests** (set `REPO_PATH=` empty in `.env` first)

```powershell
pytest tests -v -m "not live"
```

**Evaluation**

```powershell
python eval/run_eval.py
```

## 9. Results

| Evaluation | Result |
|---|---|
| Own question set (`eval/run_eval.py`, 18 questions) | 17 / 18 (last clean run, before the final score-threshold fix for the one failing question) |
| LangSmith set (10 questions, code check and LLM judge) | 9 / 10 (the only miss is an out-of-scope question: the agent has no scope rule) |

Tracing runs in LangSmith. A sample trace shows a TODO-counting forge run that needed one retry.

## 10. Development phases

| Phase | Content | Tag |
|---|---|---|
| 1 | Foundation and Tier 0 script | v0.1 |
| 2 | Tools, MCP, base agent | v0.2 |
| 3 | Forge loop | v0.3 |
| 4 | Memory, RAG, evaluation | v0.4 |
| 5 | Cleanup, OmniRoute, basic GUI, git fixture, LangSmith | v0.5 |
| 6 | GUI polish (chat history sidebar, streaming, Markdown) | in progress |

## 11. Known limitations

- **The sandbox is not a hard security boundary.** It is suitable for a course project. Do not expose it to untrusted users. Use Docker with no network for anything real. On Windows there is no `resource` module, so memory is limited by polling only.
- **Approval-2 notes can change a tool's behaviour** while the approved spec stays the same. The saved tool and cache could then be wrong for future questions. Planned fix: notes may only fix bugs inside the approved spec.
- **Chat history (Phase 6) uses our own tables.** After a restart, old chats will appear in the sidebar, but the agent has no memory of them and pending approvals are lost. A SQLite checkpointer is deferred to later.
- Tests use hand-verified fixtures only, so coverage of real-repo edge cases is limited.
- The builder sometimes needs 2 to 3 attempts for simple tools.
- The duplicate-check similarity threshold is not fully tuned yet.
- A harder 20-question evaluation and the full "primary provider off" resilience test are still to be completed.

## 12. Lessons learned

1. A variable set in the parent process does not reach the MCP child process unless passed in `env`.
2. Hand-count expected values before changing them; the loader once counted a phantom last line.
3. A fixture inside a project can make git return the parent repository's history. Wrong but plausible data is worse than empty data.
4. Tests must use fixtures, never `REPO_PATH`.
5. Blanket `try/except` in generated code hides the real error and breaks the retry loop.
6. Never loosen a grader or test just to turn a result green.
