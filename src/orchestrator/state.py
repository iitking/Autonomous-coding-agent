"""Shared state schema for all agents in the LangGraph workflow."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

try:
    from pydantic import BaseModel, Field
    _HAS_PYDANTIC = True
except ImportError:
    _HAS_PYDANTIC = False

    class Field:  # type: ignore[no-redef]
        def __init__(
            self,
            default: Any = None,
            default_factory: Any = None,
            **kwargs: Any,
        ) -> None:
            self.default = default
            self.default_factory = default_factory

    class BaseModel:  # type: ignore[no-redef]
        model_config: dict[str, Any] = {"extra": "allow"}

        def __init__(self, **data: Any) -> None:
            # Set class-level attribute defaults
            for cls in reversed(self.__class__.__mro__):
                for k, v in cls.__dict__.items():
                    if k.startswith("_") or callable(v) or isinstance(v, property):
                        continue
                    if isinstance(v, Field):
                        val = v.default_factory() if v.default_factory else v.default
                        setattr(self, k, val)
                    else:
                        setattr(self, k, v)
            for k, v in data.items():
                setattr(self, k, v)

        def model_dump(self) -> dict[str, Any]:
            res: dict[str, Any] = {}
            for k, v in self.__dict__.items():
                if k.startswith("_"):
                    continue
                if hasattr(v, "model_dump"):
                    res[k] = v.model_dump()
                elif isinstance(v, list):
                    res[k] = [i.model_dump() if hasattr(i, "model_dump") else i for i in v]
                else:
                    res[k] = v
            return res

        def dict(self) -> dict[str, Any]:
            return self.model_dump()


class TaskType(str, Enum):
    BUGFIX = "bugfix"
    FEATURE = "feature"
    REFACTOR = "refactor"
    DOCS = "docs"
    UNKNOWN = "unknown"


class TaskSpec(BaseModel):
    """Structured task specification produced by Task Analyzer."""

    goal: str = ""
    title: str = ""
    body: str = ""
    issue_url: str = ""
    repo_url: str = ""
    acceptance_criteria: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    task_type: TaskType = TaskType.UNKNOWN
    clarifying_questions: list[str] = Field(default_factory=list)

    model_config = {"extra": "allow"}

    class Config:
        extra = "allow"

    def __init__(self, **data: Any) -> None:
        if "goal" not in data and "title" in data:
            data["goal"] = data["title"]
        elif "title" not in data and "goal" in data:
            data["title"] = data["goal"]
        super().__init__(**data)


class PlanStep(BaseModel):
    """A single step in the agent's plan."""

    id: int = 1
    description: str = ""
    title: str = ""
    files_to_touch: list[str] = Field(default_factory=list)
    verification: str = ""
    status: Literal["pending", "in_progress", "done", "failed"] = "pending"

    model_config = {"extra": "allow"}

    class Config:
        extra = "allow"

    def __init__(self, **data: Any) -> None:
        if "description" not in data and "title" in data:
            data["description"] = data["title"]
        elif "title" not in data and "description" in data:
            data["title"] = data["description"]
        super().__init__(**data)


class Patch(BaseModel):
    """A code patch applied by the Coder agent."""

    step_id: int = 1
    file_path: str = ""
    diff: str = ""
    unified_diff: str = ""
    applied_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = {"extra": "allow"}

    class Config:
        extra = "allow"

    def __init__(self, **data: Any) -> None:
        if "diff" not in data and "unified_diff" in data:
            data["diff"] = data["unified_diff"]
        elif "unified_diff" not in data and "diff" in data:
            data["unified_diff"] = data["diff"]
        super().__init__(**data)


class TestResult(BaseModel):
    """Result from the Tester agent."""

    step_id: int = 1
    passed: bool = True
    failed_tests: list[str] = Field(default_factory=list)
    error_logs: str = ""
    output: str = ""
    coverage: float | None = None
    ran_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = {"extra": "allow"}

    class Config:
        extra = "allow"

    def __init__(self, **data: Any) -> None:
        if "output" not in data and "error_logs" in data:
            data["output"] = data["error_logs"]
        elif "error_logs" not in data and "output" in data:
            data["error_logs"] = data["output"]
        super().__init__(**data)


class ReviewReport(BaseModel):
    """Review report from the Reviewer agent."""

    score: float = 0.0  # 0-10
    issues: list[str] = Field(default_factory=list)
    comments: list[str] = Field(default_factory=list)
    suggested_changes: list[str] = Field(default_factory=list)
    approved: bool = False
    summary: str = ""

    model_config = {"extra": "allow"}

    class Config:
        extra = "allow"


class SecurityReport(BaseModel):
    """Security scan report."""

    issues: list[dict[str, Any]] = Field(default_factory=list)
    passed: bool = True
    tools_used: list[str] = Field(default_factory=list)

    model_config = {"extra": "allow"}

    class Config:
        extra = "allow"


class Budget(BaseModel):
    """Budget tracking for a run."""

    max_tokens: int = 500_000
    used_tokens: int = 0
    max_cost_usd: float = 5.0
    used_cost_usd: float = 0.0
    max_time_seconds: int = 1800
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = {"extra": "allow"}

    class Config:
        extra = "allow"

    @property
    def tokens_remaining(self) -> int:
        return max(0, self.max_tokens - self.used_tokens)

    @property
    def cost_remaining(self) -> float:
        return max(0.0, self.max_cost_usd - self.used_cost_usd)

    @property
    def is_exhausted(self) -> bool:
        return self.tokens_remaining <= 0 or self.cost_remaining <= 0.0


class AgentState(BaseModel):
    """Shared state passed between all LangGraph nodes."""

    # Identity
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Task
    task: str = ""
    repo_url: str | None = None
    task_spec: TaskSpec | None = None

    # Repository
    repo_path: str | None = None
    repo_summary: str | None = None
    test_command: str | None = None
    relevant_files: list[str] = Field(default_factory=list)
    language: str | None = None

    # Plan
    plan: list[PlanStep] = Field(default_factory=list)
    current_step: int = 0

    # Execution
    patches: list[Patch] = Field(default_factory=list)
    test_results: list[TestResult] = Field(default_factory=list)
    test_result: TestResult | None = None
    error_history: list[str] = Field(default_factory=list)
    retry_count: int = 0

    # Review & Security
    review_report: ReviewReport | None = None
    security_report: SecurityReport | None = None

    # Git / PR
    branch_name: str | None = None
    pr_url: str | None = None
    pr_number: int | None = None

    # Budget
    budget: Budget = Field(default_factory=Budget)

    # Status
    status: Literal["running", "success", "failed", "needs_human"] = "running"
    human_question: str | None = None
    human_answer: str | None = None

    # Advanced extensions: reflection & TDD
    lessons: list[Any] = Field(default_factory=list)
    reflection_context: str = ""
    tdd_test_file: str | None = None
    tdd_test_code: str | None = None

    # Metadata / messages
    messages: list[dict[str, Any]] = Field(default_factory=list)

    model_config = {"extra": "allow"}

    class Config:
        extra = "allow"

    def current_plan_step(self) -> PlanStep | None:
        if self.current_step < len(self.plan):
            return self.plan[self.current_step]
        return None

    def add_error(self, error: str) -> None:
        self.error_history.append(error)
        self.retry_count += 1

    def last_test_result(self) -> TestResult | None:
        if self.test_result is not None:
            return self.test_result
        return self.test_results[-1] if self.test_results else None

    def last_patch(self) -> Patch | None:
        return self.patches[-1] if self.patches else None
