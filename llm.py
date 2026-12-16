import os
import time
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain.chat_models import init_chat_model
import asyncio

load_dotenv()


def _client(prefix: str, temperature: float, timeout: int) -> ChatOpenAI:
    return init_chat_model(
        base_url=os.environ[f"{prefix}_BASE_URL"],
        api_key=os.environ[f"{prefix}_API_KEY"],
        model=os.environ[f"{prefix}_MODEL"],
        model_provider="openai",
        temperature=temperature,
        timeout=timeout,
        max_retries=1,  # low on purpose: the backup handles failures
    )


def _with_backup(prefix: str, temperature: float, timeout: int):
    primary = _client(prefix, temperature, timeout)
    if os.getenv(f"{prefix}_FALLBACK_MODEL"):
        backup = _client(f"{prefix}_FALLBACK", temperature, timeout)
        return primary.with_fallbacks([backup])
    return primary  # no backup configured (e.g. OmniRoute mode)


agent_llm = _with_backup("AGENT", temperature=0, timeout=60)
builder_llm = _with_backup("BUILDER", temperature=0.2, timeout=90)


def pace(seconds: float = 1.5):
    """Small pause between calls to respect free-tier rate limits."""
    time.sleep(seconds)


async def apace(seconds: float = 1.5):
    await asyncio.sleep(seconds)


def health_check():
    """Call the primary once; fail fast with a clear message."""
    print("Checking Health.....")
    try:
        _client("AGENT", 0, 20).invoke("Reply with OK")
        print("LLM health check: OK")
    except Exception as e:
        raise SystemExit(
            f"LLM provider unreachable: {e}\n"
            "Check .env (URL, key, model) and your internet."
        )


def agent_with_tools(tools: list):
    """Agent client with tools bound BEFORE the fallback wrapper."""
    primary = _client("AGENT", 0, 60).bind_tools(tools)
    if os.getenv("AGENT_FALLBACK_MODEL"):
        backup = _client("AGENT_FALLBACK", 0, 60).bind_tools(tools)
        return primary.with_fallbacks([backup])
    return primary


def builder_structured(schema):
    """Structured-output builder with the backup applied AFTER structuring."""
    kw = dict(method="function_calling")
    primary = _client("BUILDER", 0.2, 90).with_structured_output(schema, **kw)
    if os.getenv("BUILDER_FALLBACK_MODEL"):
        backup = _client("BUILDER_FALLBACK", 0.2, 90).with_structured_output(
            schema, **kw
        )
        return primary.with_fallbacks([backup])
    return primary


if __name__ == "__main__":
    health_check()
    print(builder_llm.invoke("Write a Python one-liner that adds two numbers.").content)
