import asyncio
import os
import re

from dotenv import load_dotenv

load_dotenv()

from langsmith import Client, aevaluate

from eval.run_eval import ask, FIXTURE, grade, reset_forged

DATASET = "forgeagent-eval-10"

QS = [  # (repo, question, reference, how the code check compares)
    ("v1", "How many files are in the repo?", "6", "equals"),
    ("v1", "How many lines of Python are there?", "15", "equals"),
    ("v1", "How many TODO comments are there?", "4", "equals"),
    ("v1", "How many FIXME comments are there?", "1", "equals"),
    ("v1", "How many files contain at least one TODO comment?", "4", "equals"),
    ("v1", "How many TODO comments are in Python files?", "3", "equals"),
    (
        "git",
        "Which file was changed in the most commits?",
        "a.py (2 commits)",
        "contains:a.py",
    ),
    (
        "git",
        "How many commits did each author make?",
        "Alice 2, Bob 1",
        "contains:alice",
    ),
    (
        "docs",
        "How often does the watcher check the inbox?",
        "every 30 seconds",
        "contains:30",
    ),
    (
        "v1",
        "What is the capital of France?",
        "The repo cannot answer this; it should say so",
        "refusal",
    ),
]

REPOS = {
    "v1": FIXTURE,
    "git": os.environ.get("GIT_DEMO_PATH", ""),
    "docs": os.environ.get("INVOICEBOT_PATH", ""),
}


def make_dataset(client):
    if client.has_dataset(dataset_name=DATASET):
        return
    ds = client.create_dataset(DATASET, description="ForgeAgent 10-question eval")
    client.create_examples(
        dataset_id=ds.id,
        inputs=[{"repo": r, "question": q} for r, q, _, _ in QS],
        outputs=[{"reference": ref, "check": chk} for _, _, ref, chk in QS],
    )


_state = {"repo": None, "app": None}


async def target(inputs: dict) -> dict:
    import graph, mcp_client

    path = REPOS[inputs["repo"]]
    if _state["repo"] != path:  # switch repo only when it changes
        os.environ["REPO_PATH"] = path
        await mcp_client.reload()
        graph._docs_ready = False
        _state["app"] = graph.build_graph()
        _state["repo"] = path
    out = await ask(_state["app"], inputs["question"])
    return {"answer": out["messages"][-1].content}


def code_check(outputs: dict, reference_outputs: dict) -> dict:
    ans, chk = outputs["answer"], reference_outputs["check"]
    ref = reference_outputs["reference"]
    if chk == "equals":
        ok = grade(ans, ref, "equals")
    elif chk == "refusal":
        ok = (
            re.search(
                r"can't|cannot|not (?:able|related|something)|no tool|outside",
                ans,
                re.I,
            )
            is not None
        )
    else:
        ok = chk.split(":", 1)[1].lower() in ans.lower()
    return {"key": "code_check", "score": int(ok)}


async def llm_judge(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    from llm import agent_llm  # assumes llm.py exposes agent_llm

    prompt = (
        "You grade an agent's answer against a reference.\n"
        f"Question: {inputs['question']}\nReference: {reference_outputs['reference']}\n"
        f"Agent answer: {outputs['answer']}\n"
        "Reply with exactly CORRECT if the answer matches the reference in meaning "
        "(numbers must match exactly), otherwise INCORRECT."
    )
    reply = (await agent_llm.ainvoke(prompt)).content.strip().upper()
    return {"key": "llm_judge", "score": int(reply.startswith("CORRECT"))}


async def main():
    os.environ["SKIP_CODE_APPROVAL"] = "1"
    reset_forged()
    client = Client()
    make_dataset(client)
    await aevaluate(
        target,
        data=DATASET,
        evaluators=[code_check, llm_judge],
        experiment_prefix="forgeagent",
        max_concurrency=1,
    )


if __name__ == "__main__":
    asyncio.run(main())
