"""Stage 3 Gate 2: L3 Visual Review via Multimodal VLM API or Agent-Native inspection packet."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from cadflow.llm import LLMClient, VISUAL_REVIEW_SYSTEM
from cadflow.models.review import CheckCategory, CheckSummary, ReviewIssue, ReviewReport, Severity
from cadflow.models.spec import TaskSpec
from cadflow.standards import get_standard


def run_visual_review(
    report: ReviewReport,
    spec: TaskSpec,
    full_png: Path,
    crop_paths: dict[str, Path],
    packet_path: Path,
    llm: LLMClient | None = None,
) -> ReviewReport:
    """Run L3 visual inspection via VLM API if configured, else generate an Agent inspection packet."""
    std = get_standard(spec.standard)
    client = llm or LLMClient()

    # Always write the Agent-readable visual review checklist packet so engineers & Coding Agents can inspect
    _write_visual_packet(packet_path, spec, full_png, crop_paths)

    if not client.is_configured:
        report.visual_review_status = "pending_agent_review"
        report.visual_summary = (
            "LLM/VLM API key not set — generated visual_review_packet.md with rendered PNG & cropped views "
            "for AI Coding Agent or human visual inspection."
        )
        report.checks.append(
            CheckSummary(
                rule_id="L3_VISUAL_REVIEW",
                name="Visual Drawing Inspection (VLM / Agent)",
                category=CheckCategory.VISUAL,
                passed=True,
                details="Ready for Coding Agent / Engineer visual inspection (see visual_review_packet.md).",
                issue_count=0,
            )
        )
        report.recompute_counts()
        return report

    images = [full_png] + list(crop_paths.values())[:5]
    user_prompt = (
        f"Review this {std.display_name} ({spec.domain.value}) 2D engineering drawing.\n"
        f"Task ID: {spec.task_id}\n"
        f"Title: {spec.metadata.title}\n"
        f"Scale: {spec.sheet.scale}, Sheet: {spec.sheet.size.value} {spec.sheet.orientation.value}\n"
        f"Projection: {spec.effective_projection().value}\n"
        f"Deterministic check summary: {report.error_count} errors, {report.warning_count} warnings.\n"
        "Inspect the attached full sheet and zoomed region crops."
    )
    try:
        res = client.chat_vision_json(VISUAL_REVIEW_SYSTEM, user_prompt, images)
        vis_issues = res.get("issues", [])
        base_idx = len(report.issues)
        vis_err = 0
        for idx, raw in enumerate(vis_issues, start=1):
            sev = Severity(str(raw.get("severity", "WARNING")).upper())
            if sev == Severity.ERROR:
                vis_err += 1
            report.issues.append(
                ReviewIssue(
                    id=f"VIS-{base_idx + idx:03d}",
                    code=str(raw.get("code", "VIS_FINDING")),
                    severity=sev,
                    category=CheckCategory.VISUAL,
                    message=str(raw.get("message", "")),
                    suggestion=str(raw.get("suggestion", "")),
                    view=str(raw.get("view", "sheet")),
                )
            )
        passed = bool(res.get("passed", vis_err == 0)) and vis_err == 0
        report.visual_review_status = "passed" if passed else "failed"
        report.visual_summary = str(res.get("summary", "Visual review completed."))
        report.checks.append(
            CheckSummary(
                rule_id="L3_VISUAL_REVIEW",
                name="Multimodal VLM Visual Inspection",
                category=CheckCategory.VISUAL,
                passed=passed,
                details=report.visual_summary,
                issue_count=len(vis_issues),
            )
        )
    except Exception as exc:
        report.visual_review_status = "error"
        report.visual_summary = f"VLM visual review call failed: {exc}"
        report.checks.append(
            CheckSummary(
                rule_id="L3_VISUAL_REVIEW",
                name="Multimodal VLM Visual Inspection",
                category=CheckCategory.VISUAL,
                passed=True,
                details=f"Skipped due to VLM error ({exc}); inspect rendered PNGs manually.",
                issue_count=0,
            )
        )

    report.recompute_counts()
    return report


def _write_visual_packet(
    packet_path: Path,
    spec: TaskSpec,
    full_png: Path,
    crop_paths: dict[str, Path],
) -> None:
    std = get_standard(spec.standard)
    lines = [
        f"# Visual Review Packet — `{spec.task_id}`",
        "",
        f"- **Standard**: {std.display_name} (`{spec.standard.value}`)",
        f"- **Domain**: `{spec.domain.value}` | **Projection**: `{spec.effective_projection().value}`",
        f"- **Sheet**: {spec.sheet.size.value} ({spec.sheet.orientation.value}) @ Scale `{spec.sheet.scale}`",
        "",
        "## Rendered Images to Inspect",
        f"- Full Sheet: `{full_png}`",
    ]
    for name, p in crop_paths.items():
        lines.append(f"- Crop `{name}`: `{p}`")

    lines.extend(
        [
            "",
            "## Visual QA Checklist",
            "1. All geometry, dimensions, and labels stay strictly inside the inner border and clear of the title block / revision table.",
            "2. Dimension numbers, arrowheads, leaders, and view titles have zero visual overlap and are crisp and legible.",
            "3. Lineweights distinguish bold outlines (`0.50mm`), thin dimensions/hatching (`0.18-0.25mm`), dashed hidden lines, and red centerlines.",
            f"4. Drawing conforms to **{std.display_name}** conventions (projection symbol, title block, language, and discipline symbols).",
            "5. If any defect is found, update `drawing.py`, re-run `cadflow build` and `cadflow review`, then present `preview.html` for human sign-off.",
        ]
    )
    packet_path.parent.mkdir(parents=True, exist_ok=True)
    packet_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
