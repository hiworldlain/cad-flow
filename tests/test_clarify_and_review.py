"""Unit tests for Stage 1 clarification and Stage 3 deterministic L1/L2 audit rules."""

from __future__ import annotations

from pathlib import Path

from cadflow.cad import CadCanvas
from cadflow.models import CriticalDimension, DrawingDomain, Severity, StandardCode
from cadflow.review import run_deterministic_audit
from cadflow.spec import clarify_spec
from cadflow.templates import create_starter_spec


def test_clarifier_catches_geometric_conflicts_and_questions() -> None:
    spec = create_starter_spec("bad_flange", DrawingDomain.MECHANICAL, StandardCode.GB_T)
    spec.parameters["outer_dia"] = 100.0
    spec.parameters["bore_dia"] = 120.0  # impossible: bore >= OD
    spec.parameters["pcd"] = 96.0
    spec.parameters["bolt_hole_dia"] = 12.0  # pcd + hole > OD
    spec.clarification_questions = ["请确认密封槽形式？"]

    res = clarify_spec(spec)
    assert not res.ready
    assert any("bore_dia" in b for b in res.blockers)
    assert any("PCD" in b for b in res.blockers)
    assert any("clarification question" in b for b in res.blockers)


def test_review_rules_catch_overflow_titleblock_intrusion_and_dim_mismatch(tmp_path: Path) -> None:
    spec = create_starter_spec("defect_test", DrawingDomain.MECHANICAL, StandardCode.AS_1100)
    spec.critical_dimensions = [
        CriticalDimension(id="OD", label="Outer Dia", expected=100.0, tolerance=0.1),
        CriticalDimension(id="MISSING_D", label="Missing Dim", expected=50.0, tolerance=0.1),
    ]
    canvas = CadCanvas(spec)
    # 1. Inject border overflow entity
    canvas.sheet_line((-10.0, 150.0), (50.0, 150.0), layer="outline", view="front")
    # 2. Inject title-block intrusion entity
    tb = canvas.sheet_geom.title_block_box
    canvas.sheet_circle(((tb.xmin + tb.xmax) / 2.0, (tb.ymin + tb.ymax) / 2.0), 5.0, layer="outline", view="front")
    # 3. Inject zero-length degenerate line
    canvas.sheet_line((100.0, 150.0), (100.0, 150.0), layer="outline", view="front")
    # 4. Inject non-standard layer name
    canvas.sheet_line((100.0, 160.0), (120.0, 160.0), layer="ROGUE_LAYER", view="front")
    # 5. Inject mismatched critical dimension (drew 80 instead of 100)
    vp = canvas.add_view("front", origin=(120.0, 160.0), scale=1.0)
    vp.dim_linear((0.0, 0.0), (80.0, 0.0), offset_mm=10.0, dim_id="OD")
    # 6. Inject unclosed declared profile
    vp.polyline([(0, 0), (10, 0), (10, 10)], closed=False, check_closed=True, profile_name="broken_loop")

    dxf_p = tmp_path / "defect.dxf"
    canvas.save(dxf_p)
    report = run_deterministic_audit(dxf_p, canvas.build_manifest(), spec, iteration=1)

    assert not report.passed
    codes = {i.code for i in report.issues if i.severity == Severity.ERROR}
    assert "LAYOUT_BORDER_OVERFLOW" in codes
    assert "LAYOUT_TITLEBLOCK_INTRUSION" in codes
    assert "GEO_ZERO_LENGTH" in codes
    assert "STD_INVALID_LAYER" in codes
    assert "SPEC_DIM_MISMATCH" in codes
    assert "SPEC_MISSING_DIM" in codes
    assert "GEO_UNCLOSED_PROFILE" in codes
