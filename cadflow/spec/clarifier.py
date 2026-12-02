"""Stage 1: Deterministic task clarification, parameter validation, and pre-flight geometric checks."""

from __future__ import annotations

from dataclasses import dataclass, field

from cadflow.models.spec import DrawingDomain, ProjectionMethod, StandardCode, TaskSpec
from cadflow.standards import get_standard


@dataclass
class ClarificationResult:
    ready: bool
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)


def clarify_spec(spec: TaskSpec) -> ClarificationResult:
    """Validate TaskSpec completeness, standard consistency, and basic geometric feasibility."""
    blockers: list[str] = []
    warnings: list[str] = []
    questions: list[str] = list(spec.clarification_questions)

    std = get_standard(spec.standard)
    is_zh = std.language == "zh"

    # 1. Core metadata checks
    if not spec.metadata.drawing_no.strip():
        blockers.append("Missing required metadata.drawing_no (图号).")
    if not spec.metadata.title.strip() or spec.metadata.title.strip().lower() == "untitled drawing":
        blockers.append("metadata.title is missing or still placeholder ('Untitled Drawing').")

    # 2. Standard vs projection alignment
    proj = spec.effective_projection()
    if spec.domain == DrawingDomain.MECHANICAL:
        if spec.standard == StandardCode.GB_T and proj != ProjectionMethod.FIRST_ANGLE:
            warnings.append(
                "GB/T 4458.1 prescribes First-Angle projection (第一角画法), but spec overrides to third_angle."
            )
        if spec.standard == StandardCode.AS_1100 and proj != ProjectionMethod.THIRD_ANGLE:
            warnings.append(
                "AS 1100.201 prescribes Third-Angle projection (第三角画法), but spec overrides to first_angle."
            )
        if not spec.metadata.material.strip():
            q = "请确认零件材料牌号（例如 45 钢 / Q235B / 304 不锈钢 / 6061-T6）？" if is_zh else "Please confirm part material specification (e.g. AS 3678 Gr.250, 316SS, 6061-T6)?"
            warnings.append(f"Material not specified in metadata.material. {q}")

    # 3. Positive numeric parameter checks & common geometric conflict checks
    numeric_params: dict[str, float] = {}
    for k, raw in spec.parameters.items():
        val = raw.value if hasattr(raw, "value") else raw
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            numeric_params[k.lower()] = float(val)
            if any(tok in k.lower() for tok in ("dia", "width", "height", "length", "depth", "thick", "radius", "pcd", "spacing", "count")):
                if float(val) <= 0:
                    blockers.append(f"Parameter '{k}' must be positive (got {val}).")

    # Mechanical flange/bore/PCD sanity checks
    od = numeric_params.get("outer_dia") or numeric_params.get("flange_dia") or numeric_params.get("flange_od")
    bore = numeric_params.get("bore_dia") or numeric_params.get("inner_dia")
    pcd = numeric_params.get("pcd") or numeric_params.get("bolt_pcd")
    hole_d = numeric_params.get("bolt_hole_dia") or numeric_params.get("hole_dia") or 0.0

    if od is not None and bore is not None and bore >= od:
        blockers.append(f"Geometric conflict: bore_dia ({bore}mm) >= outer_dia ({od}mm).")
    if od is not None and pcd is not None and (pcd + hole_d) >= od:
        blockers.append(
            f"Geometric conflict: bolt circle PCD ({pcd}mm) + hole_dia ({hole_d}mm) exceeds outer_dia ({od}mm)."
        )
    if bore is not None and pcd is not None and (pcd - hole_d) <= bore:
        blockers.append(
            f"Geometric conflict: bolt circle PCD ({pcd}mm) - hole_dia ({hole_d}mm) interferes with bore_dia ({bore}mm)."
        )

    # Architectural room size vs scale sanity check
    if spec.domain == DrawingDomain.ARCHITECTURAL:
        room_w = numeric_params.get("room_width") or numeric_params.get("building_width")
        room_d = numeric_params.get("room_depth") or numeric_params.get("building_depth")
        if room_w is not None and room_d is not None:
            geom = std.sheet_geometry(spec.sheet.size, spec.sheet.orientation, spec.domain)
            scaled_w = room_w * spec.sheet.scale_ratio
            scaled_d = room_d * spec.sheet.scale_ratio
            if scaled_w > geom.usable_box.width * 0.92 or scaled_d > geom.usable_box.height * 0.92:
                warnings.append(
                    f"Room footprint ({room_w}x{room_d} mm) at scale {spec.sheet.scale} "
                    f"occupies {scaled_w:.1f}x{scaled_d:.1f} mm on sheet (usable {geom.usable_box.width:.0f}x{geom.usable_box.height:.0f} mm). "
                    f"Consider a smaller scale (e.g. 1:50 or 1:100) or larger sheet size."
                )

    # 4. Critical dimensions check
    if not spec.critical_dimensions and spec.domain in {DrawingDomain.MECHANICAL, DrawingDomain.ARCHITECTURAL}:
        warnings.append(
            "No critical_dimensions defined in spec.yaml; Spec-to-Drawing dimensional fidelity verification will be skipped."
        )

    # 5. Open clarification questions block progression until resolved
    if questions:
        blockers.append(f"{len(questions)} unresolved clarification question(s) remain in spec.yaml.")

    return ClarificationResult(
        ready=len(blockers) == 0,
        blockers=blockers,
        warnings=warnings,
        questions=questions,
    )
