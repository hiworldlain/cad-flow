"""Structured task specification models for cad-flow."""

from __future__ import annotations

import datetime as dt
import re
from enum import Enum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator


class DrawingDomain(str, Enum):
    MECHANICAL = "mechanical"
    ARCHITECTURAL = "architectural"
    PID = "pid"
    ELECTRICAL = "electrical"


class StandardCode(str, Enum):
    GB_T = "gb_t"
    AS_1100 = "as1100"


class SheetSize(str, Enum):
    A4 = "A4"
    A3 = "A3"
    A2 = "A2"
    A1 = "A1"
    A0 = "A0"


class Orientation(str, Enum):
    LANDSCAPE = "landscape"
    PORTRAIT = "portrait"


class ProjectionMethod(str, Enum):
    FIRST_ANGLE = "first_angle"
    THIRD_ANGLE = "third_angle"
    NONE = "none"


class SheetConfig(BaseModel):
    size: SheetSize = SheetSize.A3
    orientation: Orientation = Orientation.LANDSCAPE
    scale: str = "1:1"
    projection: ProjectionMethod | None = None
    units: str = "mm"

    @field_validator("scale")
    @classmethod
    def validate_scale(cls, v: str) -> str:
        s = v.strip().upper()
        if s in {"NTS", "N.T.S.", "NONE", "SCHEMATIC"}:
            return "NTS"
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", s)
        if not m:
            raise ValueError(f"Invalid scale format '{v}'. Expected '1:2', '2:1', or 'NTS'.")
        num, den = float(m.group(1)), float(m.group(2))
        if num <= 0 or den <= 0:
            raise ValueError(f"Scale values must be positive: '{v}'.")
        return f"{m.group(1)}:{m.group(2)}"

    @property
    def scale_ratio(self) -> float:
        """Return drawing-mm per real-mm (e.g. '1:2' -> 0.5, '2:1' -> 2.0, 'NTS' -> 1.0)."""
        if self.scale == "NTS":
            return 1.0
        left, right = self.scale.split(":")
        return float(left) / float(right)


class RevisionEntry(BaseModel):
    rev: str = "A"
    date: str = Field(default_factory=lambda: dt.date.today().isoformat())
    description: str = "Initial issue"
    author: str = "CAD-Flow"
    checker: str = ""


class DrawingMetadata(BaseModel):
    drawing_no: str = "CF-001"
    title: str = "Untitled Drawing"
    subtitle: str = ""
    project: str = ""
    client: str = ""
    material: str = ""
    finish: str = ""
    weight: str = ""
    drawn_by: str = "CAD-Flow"
    checked_by: str = ""
    approved_by: str = ""
    date: str = Field(default_factory=lambda: dt.date.today().isoformat())
    rev: str = "A"
    sheet_index: int = 1
    sheet_total: int = 1
    revisions: list[RevisionEntry] = Field(default_factory=list)


class ParameterSpec(BaseModel):
    value: float | int | str | bool
    unit: str = "mm"
    description: str = ""
    tolerance: str = ""


class CriticalDimension(BaseModel):
    id: str
    label: str
    expected: float
    unit: str = "mm"
    tolerance: float = 0.05
    dim_tolerance_text: str = ""
    view: str = ""


class BomItem(BaseModel):
    item_no: int
    tag: str = ""
    name: str
    spec: str = ""
    material: str = ""
    qty: int = 1
    unit: str = "pcs"
    remark: str = ""


class ReviewPolicy(BaseModel):
    require_human_approval: bool = True
    max_auto_fix_iterations: int = 3
    enable_visual_review: bool = True
    min_text_height_mm: float = 2.5
    allow_warnings: bool = True
    enforce_closed_profiles: bool = True


class TaskSpec(BaseModel):
    schema_version: str = "1.0"
    task_id: str
    domain: DrawingDomain
    standard: StandardCode = StandardCode.GB_T
    description: str = ""
    sheet: SheetConfig = Field(default_factory=SheetConfig)
    metadata: DrawingMetadata = Field(default_factory=DrawingMetadata)
    parameters: dict[str, ParameterSpec | float | int | str | bool] = Field(default_factory=dict)
    critical_dimensions: list[CriticalDimension] = Field(default_factory=list)
    bom: list[BomItem] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    review_policy: ReviewPolicy = Field(default_factory=ReviewPolicy)

    def effective_projection(self) -> ProjectionMethod:
        """Resolve effective projection method from explicit config or standard/domain defaults."""
        if self.sheet.projection is not None:
            return self.sheet.projection
        if self.domain != DrawingDomain.MECHANICAL:
            return ProjectionMethod.NONE
        if self.standard == StandardCode.AS_1100:
            return ProjectionMethod.THIRD_ANGLE
        return ProjectionMethod.FIRST_ANGLE

    def param_value(self, key: str, default: Any = None) -> Any:
        raw = self.parameters.get(key)
        if raw is None:
            return default
        if isinstance(raw, ParameterSpec):
            return raw.value
        return raw

    def param_float(self, key: str, default: float = 0.0) -> float:
        val = self.param_value(key, default)
        return float(val)

    def to_yaml(self) -> str:
        data = self.model_dump(mode="json", exclude_none=True)
        return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=100)

    def save_yaml(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.to_yaml(), encoding="utf-8")
        return target

    @classmethod
    def from_yaml(cls, path: str | Path) -> "TaskSpec":
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return cls.model_validate(raw)
