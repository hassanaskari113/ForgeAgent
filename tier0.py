import re
import sys
from llm import builder_llm, health_check
from repo_loader import load_snapshot
from sandbox import static_check, run_code

PROMPT = """Write ONE Python function for this task:
{question}

Contract:
- Signature: def analyze(snapshot: dict) -> dict
- Return a JSON-serializable dict.
- `snapshot` is plain data shaped like:
  {{"repo": str, "readme": str,
    "files": [{{"path": str, "ext": str, "language": str,
               "size": int, "lines": int, "content": str or None}}],
    "git": {{"commits": [{{"hash": str, "author": str, "date": str,
              "message": str, "files": [{{"path": str, "added": int, "deleted": int}}]}}]}}}}
- `content` can be None (binary file): handle it.
- Allowed imports ONLY: json, re, math, statistics, collections, itertools,
  functools, datetime, typing, ast, fnmatch.
- Do NOT use open(), eval, exec, os, sys, or any file/network access.
Reply with ONLY the code, no explanation."""


def extract_code(text: str) -> str:
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.DOTALL)
    return (m.group(1) if m else text).strip()


def main(question: str, repo_path: str):
    health_check()
    snapshot = load_snapshot(repo_path)
    code = extract_code(builder_llm.invoke(PROMPT.format(question=question)).content)
    print("--- generated code ---\n" + code + "\n----------------------")

    check = static_check(code)
    if not check.ok:
        print("REJECTED:", check.error_type, check.detail)
        return
    result, output = run_code(code, snapshot)
    print("sandbox:", result.error_type, result.detail)
    print("ANSWER:", output)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
