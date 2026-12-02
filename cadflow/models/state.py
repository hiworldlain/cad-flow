"""Workflow state machine persistence models for cad-flow."""

from __future__ import annotations

import datetime as dt
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field


class WorkflowStatus(str, Enum):
    INITIALIZED = "INITIALIZED"
    CLARIFYING = "CLARIFYING"
    SPEC_READY = "SPEC_READY"
    BUILT = "BUILT"
    REVIEW_FAILED = "REVIEW_FAILED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    REVISION_REQUESTED = "REVISION_REQUESTED"
    DELIVERED = "DELIVERED"


class HumanFeedback(BaseModel):
    timestamp: str = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())
    reviewer: str = "Engineer"
    action: str = "comment"  # approve | request_changes | comment
    iteration: int = 1
    comment: str = ""


class IterationRecord(BaseModel):
    iteration: int
    timestamp: str = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())
    trigger: str = "initial"  # initial | auto_fix | human_revision
    dxf_path: str = ""
    svg_path: str = ""
    pdf_path: str = ""
    png_path: str = ""
    review_json_path: str = ""
    review_md_path: str = ""
    preview_html_path: str = ""
    review_passed: bool | None = None
    error_count: int = 0
    warning_count: int = 0
    notes: str = ""


class RunState(BaseModel):
    task_id: str
    status: WorkflowStatus = WorkflowStatus.INITIALIZED
    current_iteration: int = 0
    created_at: str = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())
    spec_path: str = "spec.yaml"
    script_path: str = "drawing.py"
    iterations: list[IterationRecord] = Field(default_factory=list)
    human_feedback: list[HumanFeedback] = Field(default_factory=list)
    approval: HumanFeedback | None = None
    deliverables_dir: str = ""
    pending_clarifications: list[str] = Field(default_factory=list)

    def touch(self) -> None:
        self.updated_at = dt.datetime.now(dt.timezone.utc).isoformat()

    def latest_iteration(self) -> IterationRecord | None:
        return self.iterations[-1] if self.iterations else None

    def save(self, path: str | Path) -> Path:
        self.touch()
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: str | Path) -> "RunState":
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))
