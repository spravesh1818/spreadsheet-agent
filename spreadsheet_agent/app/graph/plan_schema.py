"""Pydantic models for agent execution plans."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

PlanAction = Literal[
    "clarify",
    "count_blocks",
    "semantic_search",
    "hydrate_blocks",
    "scan_metric",
    "fetch_evidence",
    "synthesize",
]

VALID_ACTIONS = frozenset(
    {
        "clarify",
        "count_blocks",
        "semantic_search",
        "hydrate_blocks",
        "scan_metric",
        "fetch_evidence",
        "synthesize",
    }
)


class PlanStep(BaseModel):
    action: str
    params: dict[str, Any] = Field(default_factory=dict)
    rationale: str = ""

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        if v not in VALID_ACTIONS:
            raise ValueError(f"Invalid plan action: {v}")
        return v

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "params": self.params,
            "rationale": self.rationale,
        }


class ExecutionLogEntry(BaseModel):
    action: str
    status: str
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()


def normalize_plan(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate and normalize a plan from LLM JSON."""
    steps: list[PlanStep] = []
    for item in raw:
        steps.append(PlanStep.model_validate(item))
    if not steps or steps[-1].action != "synthesize":
        steps.append(PlanStep(action="synthesize", rationale="Answer the user"))
    return [s.to_dict() for s in steps]
