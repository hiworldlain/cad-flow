"""Review report and audit issue models for cad-flow."""

from __future__ import annotations

import datetime as dt
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class Severity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


class CheckCategory(str, Enum):
    GEOMETRY = "geometry"
    STANDARD = "standard"
    SPEC = "spec"
    LAYOUT = "layout"
    VISUAL = "visual"
    HUMAN = "human"


class BBox2D(BaseModel):
    xmin: float
    ymin: float
    xmax: float
    ymax: float

    @property
    def width(self) -> float:
        return max(0.0, self.xmax - self.xmin)

    @property
    def height(self) -> float:
        return max(0.0, self.ymax - self.ymin)

    def intersects(self, other: "BBox2D", margin: float = 0.0) -> bool:
        return not (
            self.xmax + margin <= other.xmin
            or other.xmax + margin <= self.xmin
            or self.ymax + margin <= other.ymin
            or other.ymax + margin <= self.ymin
        )


class ReviewIssue(BaseModel):
    id: str
    code: str
    severity: Severity
    category: CheckCategory
    message: str
    suggestion: str = ""
    layer: str = ""
    view: str = ""
    bbox: BBox2D | None = None


class CheckSummary(BaseModel):
    rule_id: str
    name: str
    category: CheckCategory
    passed: bool
    details: str = ""
    issue_count: int = 0


class ReviewReport(BaseModel):
    task_id: str
    iteration: int
    standard: str
    domain: str
    timestamp: str = Field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())
    passed: bool = False
    error_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    checks: list[CheckSummary] = Field(default_factory=list)
    issues: list[ReviewIssue] = Field(default_factory=list)
    visual_review_status: str = "not_run"
    visual_summary: str = ""
    metrics: dict[str, Any] = Field(default_factory=dict)

    def recompute_counts(self) -> None:
        self.error_count = sum(1 for i in self.issues if i.severity == Severity.ERROR)
        self.warning_count = sum(1 for i in self.issues if i.severity == Severity.WARNING)
        self.info_count = sum(1 for i in self.issues if i.severity == Severity.INFO)
        self.passed = self.error_count == 0

    def save_json(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return target

    @classmethod
    def load_json(cls, path: str | Path) -> "ReviewReport":
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))
