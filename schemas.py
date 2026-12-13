from typing import Literal
from pydantic import BaseModel, Field
from typing import Annotated, TypedDict, ClassVar
from langgraph.graph.message import add_messages


class Param(BaseModel):
    name: str
    type: Literal["int", "str", "bool", "float"]
    default: int | str | bool | float | None = None
    description: str


class ToolSpec(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{2,40}$")
    description: str
    params: list[Param] = []
    returns: str  # plain-English description of the result
    result_keys: list[str]  # keys the returned dict must contain


class TestCase(BaseModel):
    __test__: ClassVar[bool] = False  # tell pytest this is not a test class
    name: str
    fixture: str  # e.g. "tiny_repo_v1"
    params: dict = {}
    expected: dict
    match: Literal["equals", "subset"] = "subset"


class ForgeBundle(BaseModel):
    code: str  # full source of tools/<name>.py
    tests: list[TestCase]


class SandboxResult(BaseModel):
    ok: bool
    error_type: Literal[
        "none",
        "blocked_import",
        "timeout",
        "exception",
        "schema_mismatch",
        "test_failed",
        "nondeterministic",
    ]
    detail: str = ""
    duration_ms: int = 0


class ForgeState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    question: str
    spec: ToolSpec | None
    bundle: ForgeBundle | None
    attempt: int
    last_error: str
    tool_name: str | None
    status: Literal["answering", "forging", "registered", "failed", "declined"]
    # Addendum fields
    spec_approved: bool | None
    code_approved: bool | None
    human_feedback: str
    duplicate_of: str | None
    examples: str
    replay: bool | None
