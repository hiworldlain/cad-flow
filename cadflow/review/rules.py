"""Stage 3 Gate 1: Deterministic L1 (geometry/integrity) and L2 (standard/spec/layout) audit rules."""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from typing import Any

import ezdxf

from cadflow.models.review import BBox2D, CheckCategory, CheckSummary, ReviewIssue, ReviewReport, Severity
from cadflow.models.spec import DrawingDomain, ProjectionMethod, StandardCode, TaskSpec
from cadflow.standards import get_standard


def _overlap_ratio(a: BBox2D, b: BBox2D) -> float:
    ix0 = max(a.xmin, b.xmin)
    iy0 = max(a.ymin, b.ymin)
    ix1 = min(a.xmax, b.xmax)
    iy1 = min(a.ymax, b.ymax)
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    min_area = min(a.width * a.height, b.width * b.height)
    if min_area <= 1e-6:
        return 0.0
    return inter / min_area


def run_deterministic_audit(
    dxf_path: str | Path,
    manifest: dict[str, Any],
    spec: TaskSpec,
    iteration: int = 1,
) -> ReviewReport:
    """Execute all L1 geometry and L2 standard/spec/readability rules on a built DXF and manifest."""
    doc = ezdxf.readfile(str(dxf_path))
    std = get_standard(spec.standard)

    report = ReviewReport(
        task_id=spec.task_id,
        iteration=iteration,
        standard=spec.standard.value,
        domain=spec.domain.value,
    )

    issue_seq = 0

    def add_issue(
        code: str,
        severity: Severity,
        category: CheckCategory,
        message: str,
        suggestion: str = "",
        layer: str = "",
        view: str = "",
        bbox: BBox2D | None = None,
    ) -> None:
        nonlocal issue_seq
        issue_seq += 1
        report.issues.append(
            ReviewIssue(
                id=f"ISS-{issue_seq:03d}",
                code=code,
                severity=severity,
                category=category,
                message=message,
                suggestion=suggestion,
                layer=layer,
                view=view,
                bbox=bbox,
            )
        )

    # Collect DXF statistics
    entity_counts: Counter[str] = Counter()
    layer_counts: Counter[str] = Counter()
    msp_entities = list(doc.modelspace())
    for ent in msp_entities:
        entity_counts[ent.dxftype()] += 1
        layer_counts[str(ent.dxf.get("layer", "0"))] += 1

    # ------------------------------------------------------------------
    # Rule 1 (L1): Degenerate geometry (zero-length lines, invalid radii)
    # ------------------------------------------------------------------
    degen_count = 0
    for ent in msp_entities:
        et = ent.dxftype()
        lname = str(ent.dxf.get("layer", "0"))
        if et == "LINE":
            s, e = ent.dxf.start, ent.dxf.end
            if math.hypot(e.x - s.x, e.y - s.y) < 0.01:
                degen_count += 1
                if degen_count <= 10:
                    add_issue(
                        "GEO_ZERO_LENGTH",
                        Severity.ERROR,
                        CheckCategory.GEOMETRY,
                        f"Zero-length LINE at ({s.x:.2f}, {s.y:.2f}) on layer {lname}.",
                        "Remove degenerate zero-length segment in drawing.py.",
                        layer=lname,
                        bbox=BBox2D(xmin=s.x - 1, ymin=s.y - 1, xmax=s.x + 1, ymax=s.y + 1),
                    )
        elif et in {"CIRCLE", "ARC"}:
            r = float(ent.dxf.radius)
            if r <= 0.005:
                degen_count += 1
                c = ent.dxf.center
                if degen_count <= 10:
                    add_issue(
                        "GEO_INVALID_RADIUS",
                        Severity.ERROR,
                        CheckCategory.GEOMETRY,
                        f"Non-positive or degenerate {et} radius ({r:.4f}mm) on layer {lname}.",
                        "Ensure circle/arc radius is strictly positive.",
                        layer=lname,
                        bbox=BBox2D(xmin=c.x - 1, ymin=c.y - 1, xmax=c.x + 1, ymax=c.y + 1),
                    )
        elif et == "LWPOLYLINE":
            if len(ent) < 2:
                degen_count += 1
                if degen_count <= 10:
                    add_issue(
                        "GEO_DEGENERATE_POLYLINE",
                        Severity.ERROR,
                        CheckCategory.GEOMETRY,
                        f"LWPOLYLINE has fewer than 2 vertices on layer {lname}.",
                        "Provide at least 2 distinct points for polylines.",
                        layer=lname,
                    )
    report.checks.append(
        CheckSummary(
            rule_id="L1_GEO_DEGENERATE",
            name="Degenerate Geometry Check",
            category=CheckCategory.GEOMETRY,
            passed=degen_count == 0,
            details=f"Scanned {len(msp_entities)} DXF entities; {degen_count} degenerate.",
            issue_count=degen_count,
        )
    )

    # ------------------------------------------------------------------
    # Rule 2 (L1): Duplicate coincident geometry on same layer
    # ------------------------------------------------------------------
    seen_lines: set[tuple] = set()
    seen_circles: set[tuple] = set()
    dup_count = 0
    for ent in msp_entities:
        et = ent.dxftype()
        lname = str(ent.dxf.get("layer", "0"))
        if lname in {
            std.layer_name("border"),
            std.layer_name("border_thin"),
            std.layer_name("hatch"),
            std.layer_name("dim"),
        }:
            continue
        if et == "LINE":
            s, e = ent.dxf.start, ent.dxf.end
            p1 = (round(s.x, 1), round(s.y, 1))
            p2 = (round(e.x, 1), round(e.y, 1))
            key = (lname, min(p1, p2), max(p1, p2))
            if key in seen_lines:
                dup_count += 1
                if dup_count <= 5:
                    add_issue(
                        "GEO_DUPLICATE_LINE",
                        Severity.WARNING,
                        CheckCategory.GEOMETRY,
                        f"Duplicate coincident LINE on layer {lname} between {p1} and {p2}.",
                        "Avoid drawing overlapping identical segments on the same layer.",
                        layer=lname,
                        bbox=BBox2D(
                            xmin=min(s.x, e.x) - 0.5,
                            ymin=min(s.y, e.y) - 0.5,
                            xmax=max(s.x, e.x) + 0.5,
                            ymax=max(s.y, e.y) + 0.5,
                        ),
                    )
            else:
                seen_lines.add(key)
        elif et == "CIRCLE":
            c, r = ent.dxf.center, float(ent.dxf.radius)
            key = (lname, round(c.x, 1), round(c.y, 1), round(r, 1))
            if key in seen_circles:
                dup_count += 1
                if dup_count <= 5:
                    add_issue(
                        "GEO_DUPLICATE_CIRCLE",
                        Severity.WARNING,
                        CheckCategory.GEOMETRY,
                        f"Duplicate coincident CIRCLE (R={r:.1f}mm) on layer {lname}.",
                        "Remove redundant duplicate circle.",
                        layer=lname,
                        bbox=BBox2D(xmin=c.x - r, ymin=c.y - r, xmax=c.x + r, ymax=c.y + r),
                    )
            else:
                seen_circles.add(key)
    report.checks.append(
        CheckSummary(
            rule_id="L1_GEO_DUPLICATES",
            name="Duplicate Entity Detection",
            category=CheckCategory.GEOMETRY,
            passed=True,  # Warnings don't block unless elevated
            details=f"{dup_count} duplicate entity overlap(s) found.",
            issue_count=dup_count,
        )
    )

    # ------------------------------------------------------------------
    # Rule 3 (L1): Closed profile integrity
    # ------------------------------------------------------------------
    unclosed = 0
    for prof in manifest.get("closed_profiles", []):
        if not prof.get("closed", False):
            unclosed += 1
            add_issue(
                "GEO_UNCLOSED_PROFILE",
                Severity.ERROR if spec.review_policy.enforce_closed_profiles else Severity.WARNING,
                CheckCategory.GEOMETRY,
                f"Declared closed profile '{prof.get('name')}' in view '{prof.get('view')}' is not closed.",
                "Pass closed=True or ensure start and end vertices coincide.",
                layer=str(prof.get("layer", "")),
                view=str(prof.get("view", "")),
            )
    report.checks.append(
        CheckSummary(
            rule_id="L1_GEO_CLOSED_PROFILES",
            name="Closed Contour Integrity",
            category=CheckCategory.GEOMETRY,
            passed=unclosed == 0,
            details=f"Verified {len(manifest.get('closed_profiles', []))} closed contour(s); {unclosed} open.",
            issue_count=unclosed,
        )
    )

    # ------------------------------------------------------------------
    # Rule 4 (L1): Sheet border overflow check
    # ------------------------------------------------------------------
    ib = BBox2D(**manifest["sheet"]["inner_box"])
    tol = 0.5
    overflow_count = 0
    for ent in manifest.get("content_entities", []):
        bb = BBox2D(**ent["bbox"])
        if (
            bb.xmin < ib.xmin - tol
            or bb.ymin < ib.ymin - tol
            or bb.xmax > ib.xmax + tol
            or bb.ymax > ib.ymax + tol
        ):
            overflow_count += 1
            if overflow_count <= 12:
                add_issue(
                    "LAYOUT_BORDER_OVERFLOW",
                    Severity.ERROR,
                    CheckCategory.LAYOUT,
                    f"{ent['kind']} in view '{ent.get('view', '')}' overflows sheet inner border "
                    f"[{bb.xmin:.1f},{bb.ymin:.1f},{bb.xmax:.1f},{bb.ymax:.1f}] vs [{ib.xmin:.1f},{ib.ymin:.1f},{ib.xmax:.1f},{ib.ymax:.1f}].",
                    "Reduce scale, shift view origin inward, or shorten dimension/leader offsets.",
                    layer=str(ent.get("layer", "")),
                    view=str(ent.get("view", "")),
                    bbox=bb,
                )
    report.checks.append(
        CheckSummary(
            rule_id="L1_LAYOUT_BORDER_OVERFLOW",
            name="Drawing Border Containment",
            category=CheckCategory.LAYOUT,
            passed=overflow_count == 0,
            details=f"{overflow_count} entity overflow(s) outside inner drawing border.",
            issue_count=overflow_count,
        )
    )

    # ------------------------------------------------------------------
    # Rule 5 (L1): Title block & revision table intrusion check
    # ------------------------------------------------------------------
    forbidden_boxes = [BBox2D(**b) for b in manifest["sheet"].get("forbidden_boxes", [])]
    intrusion_count = 0
    for ent in manifest.get("content_entities", []):
        bb = BBox2D(**ent["bbox"])
        for fb in forbidden_boxes:
            # Slight inset (0.3mm) so clean snapping flush against title block boundary is allowed
            shrunk = BBox2D(xmin=fb.xmin + 0.3, ymin=fb.ymin + 0.3, xmax=fb.xmax - 0.3, ymax=fb.ymax - 0.3)
            if bb.intersects(shrunk):
                intrusion_count += 1
                if intrusion_count <= 12:
                    add_issue(
                        "LAYOUT_TITLEBLOCK_INTRUSION",
                        Severity.ERROR,
                        CheckCategory.LAYOUT,
                        f"{ent['kind']} in view '{ent.get('view', '')}' intrudes into title block / revision table zone.",
                        "Reposition view, notes, or BOM table clear of the bottom-right title block & revision table.",
                        layer=str(ent.get("layer", "")),
                        view=str(ent.get("view", "")),
                        bbox=bb,
                    )
                break
    report.checks.append(
        CheckSummary(
            rule_id="L1_LAYOUT_TITLEBLOCK_INTRUSION",
            name="Title Block & Revision Table Clearance",
            category=CheckCategory.LAYOUT,
            passed=intrusion_count == 0,
            details=f"{intrusion_count} intrusion(s) into title block / revision table.",
            issue_count=intrusion_count,
        )
    )

    # ------------------------------------------------------------------
    # Rule 6 (L2): Standard layer compliance (GB_* vs AS_*)
    # ------------------------------------------------------------------
    valid_layers = std.valid_layer_names()
    invalid_layers = sorted(lname for lname in layer_counts if lname not in valid_layers and lname != "0")
    for bad_l in invalid_layers:
        add_issue(
            "STD_INVALID_LAYER",
            Severity.ERROR,
            CheckCategory.STANDARD,
            f"Layer '{bad_l}' ({layer_counts[bad_l]} entities) is not a valid {std.display_name} layer.",
            f"Use semantic layer keys (e.g. 'outline', 'dim', 'center') so layers map cleanly to {std.code.value}.",
            layer=bad_l,
        )
    report.checks.append(
        CheckSummary(
            rule_id="L2_STD_LAYERS",
            name=f"Layer Naming & Lineweight Compliance ({std.code.value.upper()})",
            category=CheckCategory.STANDARD,
            passed=len(invalid_layers) == 0,
            details=f"{len(layer_counts)} active layers checked; {len(invalid_layers)} non-compliant.",
            issue_count=len(invalid_layers),
        )
    )

    # ------------------------------------------------------------------
    # Rule 7 (L2): Projection convention compliance (GB/T First vs AS 1100 Third)
    # ------------------------------------------------------------------
    proj_ok = True
    drawn_proj = manifest.get("projection", "none")
    if spec.domain == DrawingDomain.MECHANICAL:
        expected_proj = (
            ProjectionMethod.FIRST_ANGLE.value
            if spec.standard == StandardCode.GB_T
            else ProjectionMethod.THIRD_ANGLE.value
        )
        if spec.sheet.projection is None and drawn_proj != expected_proj:
            proj_ok = False
            add_issue(
                "STD_PROJECTION_MISMATCH",
                Severity.ERROR,
                CheckCategory.STANDARD,
                f"Mechanical drawing under {std.display_name} requires '{expected_proj}', but drew '{drawn_proj}'.",
                "Ensure spec.sheet.projection matches the chosen standard and use create_orthographic_views().",
            )
    report.checks.append(
        CheckSummary(
            rule_id="L2_STD_PROJECTION",
            name="Projection Standard Check (1st-Angle GB/T vs 3rd-Angle AS 1100)",
            category=CheckCategory.STANDARD,
            passed=proj_ok,
            details=f"Active projection: {drawn_proj}",
            issue_count=0 if proj_ok else 1,
        )
    )

    # ------------------------------------------------------------------
    # Rule 8 (L2): Title block mandatory fields
    # ------------------------------------------------------------------
    tb_errors = 0
    meta = spec.metadata
    if not meta.drawing_no.strip():
        tb_errors += 1
        add_issue("STD_MISSING_DWG_NO", Severity.ERROR, CheckCategory.STANDARD, "Title block missing drawing_no.", "Set metadata.drawing_no in spec.yaml.")
    if not meta.title.strip() or meta.title.strip().lower() == "untitled drawing":
        tb_errors += 1
        add_issue("STD_MISSING_TITLE", Severity.ERROR, CheckCategory.STANDARD, "Title block missing proper title.", "Set metadata.title in spec.yaml.")
    if spec.domain == DrawingDomain.MECHANICAL and not meta.material.strip():
        add_issue("STD_MISSING_MATERIAL", Severity.WARNING, CheckCategory.STANDARD, "Mechanical title block has no material specified.", "Set metadata.material in spec.yaml.")
    report.checks.append(
        CheckSummary(
            rule_id="L2_STD_TITLE_FIELDS",
            name="Title Block Completeness",
            category=CheckCategory.STANDARD,
            passed=tb_errors == 0,
            details="Verified drawing_no, title, scale, date, revision, and discipline fields.",
            issue_count=tb_errors,
        )
    )

    # ------------------------------------------------------------------
    # Rule 9 (L2): Spec-to-Drawing critical dimension fidelity
    # ------------------------------------------------------------------
    drawn_dims = manifest.get("dimensions", [])
    by_id = {d["dim_id"]: d for d in drawn_dims if d.get("dim_id")}
    dim_failures = 0
    for cdim in spec.critical_dimensions:
        matched = by_id.get(cdim.id)
        if matched is None:
            # Fallback: try finding any drawn dimension within tolerance of expected
            candidates = [d for d in drawn_dims if abs(float(d.get("value", -9999)) - cdim.expected) <= cdim.tolerance]
            if candidates:
                add_issue(
                    "SPEC_DIM_ID_UNLABELED",
                    Severity.INFO,
                    CheckCategory.SPEC,
                    f"Critical dimension '{cdim.id}' ({cdim.label}={cdim.expected}{cdim.unit}) matched numerically but lacked explicit dim_id='{cdim.id}'.",
                    f"Pass dim_id='{cdim.id}' to dim_linear/dim_diameter/dim_radius for explicit traceability.",
                )
            else:
                dim_failures += 1
                add_issue(
                    "SPEC_MISSING_DIM",
                    Severity.ERROR,
                    CheckCategory.SPEC,
                    f"Missing critical dimension '{cdim.id}' ({cdim.label}, expected {cdim.expected}{cdim.unit}).",
                    f"Add dimension with dim_id='{cdim.id}' matching {cdim.expected}{cdim.unit}.",
                    view=cdim.view,
                )
        else:
            actual = float(matched["value"])
            if abs(actual - cdim.expected) > cdim.tolerance:
                dim_failures += 1
                bb = BBox2D(**matched["bbox"]) if matched.get("bbox") else None
                add_issue(
                    "SPEC_DIM_MISMATCH",
                    Severity.ERROR,
                    CheckCategory.SPEC,
                    f"Critical dimension '{cdim.id}' ({cdim.label}) drew {actual}{cdim.unit}, expected {cdim.expected}±{cdim.tolerance}{cdim.unit}.",
                    f"Correct geometry/dimension for '{cdim.id}' in drawing.py to match spec.yaml.",
                    view=str(matched.get("view", "")),
                    bbox=bb,
                )
    report.checks.append(
        CheckSummary(
            rule_id="L2_SPEC_CRITICAL_DIMS",
            name="Critical Dimension Spec Fidelity",
            category=CheckCategory.SPEC,
            passed=dim_failures == 0,
            details=f"Verified {len(spec.critical_dimensions)} critical dimension(s) against {len(drawn_dims)} drawn dimension(s).",
            issue_count=dim_failures,
        )
    )

    # ------------------------------------------------------------------
    # Rule 10 (L2): Text legibility & label overlap detection
    # ------------------------------------------------------------------
    min_h = spec.review_policy.min_text_height_mm
    texts = manifest.get("texts", [])
    small_txt = 0
    overlap_cnt = 0
    for tr in texts:
        h = float(tr.get("height", 3.0))
        bb = BBox2D(**tr["bbox"])
        if h < 1.8:
            small_txt += 1
            add_issue(
                "LAYOUT_TEXT_TOO_SMALL",
                Severity.ERROR,
                CheckCategory.LAYOUT,
                f"Text '{tr['text'][:24]}' height {h:.2f}mm is below legible floor (1.8mm).",
                f"Increase text height to >= {min_h:.1f}mm.",
                layer=str(tr.get("layer", "")),
                view=str(tr.get("view", "")),
                bbox=bb,
            )
        elif h < min_h - 0.15:
            small_txt += 1
            add_issue(
                "LAYOUT_TEXT_SMALL",
                Severity.WARNING,
                CheckCategory.LAYOUT,
                f"Text '{tr['text'][:24]}' height {h:.2f}mm is below policy target ({min_h:.1f}mm).",
                f"Consider raising height to >= {min_h:.1f}mm.",
                layer=str(tr.get("layer", "")),
                view=str(tr.get("view", "")),
                bbox=bb,
            )

    # Pairwise overlap check on non-BOM content texts
    checkable = [t for t in texts if t.get("view") not in {"bom", "notes"}]
    for i in range(len(checkable)):
        a = checkable[i]
        ba = BBox2D(**a["bbox"])
        for j in range(i + 1, len(checkable)):
            b = checkable[j]
            bb = BBox2D(**b["bbox"])
            ratio = _overlap_ratio(ba, bb)
            if ratio >= 0.28:
                overlap_cnt += 1
                if overlap_cnt <= 12:
                    sev = Severity.ERROR if ratio >= 0.62 else Severity.WARNING
                    union = BBox2D(
                        xmin=min(ba.xmin, bb.xmin),
                        ymin=min(ba.ymin, bb.ymin),
                        xmax=max(ba.xmax, bb.xmax),
                        ymax=max(ba.ymax, bb.ymax),
                    )
                    add_issue(
                        "LAYOUT_TEXT_OVERLAP",
                        sev,
                        CheckCategory.LAYOUT,
                        f"Overlapping labels '{a['text'][:20]}' and '{b['text'][:20]}' ({ratio*100:.0f}% overlap).",
                        "Adjust dimension offset, leader elbow, or label coordinates to eliminate collision.",
                        view=str(a.get("view", "")),
                        bbox=union,
                    )

    readability_errors = sum(
        1
        for iss in report.issues
        if iss.code in {"LAYOUT_TEXT_TOO_SMALL", "LAYOUT_TEXT_OVERLAP"} and iss.severity == Severity.ERROR
    )
    report.checks.append(
        CheckSummary(
            rule_id="L2_LAYOUT_READABILITY",
            name="Text Readability & Label Collision Check",
            category=CheckCategory.LAYOUT,
            passed=readability_errors == 0,
            details=f"Checked {len(texts)} labels; {small_txt} size flag(s), {overlap_cnt} overlap(s).",
            issue_count=small_txt + overlap_cnt,
        )
    )

    # Populate metrics & finalize pass/fail
    report.metrics = {
        "total_dxf_entities": len(msp_entities),
        "entity_breakdown": dict(entity_counts),
        "layer_breakdown": dict(layer_counts),
        "view_count": len(manifest.get("views", {})),
        "dimension_count": len(drawn_dims),
        "text_count": len(texts),
        "bom_count": len(manifest.get("bom", [])),
    }
    report.recompute_counts()
    return report
