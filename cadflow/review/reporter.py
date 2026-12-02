"""Markdown review report and structured auto-fix brief generators."""

from __future__ import annotations

from pathlib import Path

from cadflow.models.review import ReviewReport, Severity
from cadflow.models.state import HumanFeedback


def render_review_markdown(
    report: ReviewReport,
    human_feedback: list[HumanFeedback] | None = None,
) -> str:
    """Format a ReviewReport into a clear engineering QA Markdown document."""
    verdict = "PASS" if report.passed else "FAIL (FIX REQUIRED)"
    lines = [
        f"# CAD Review Report — `{report.task_id}` (Iteration v{report.iteration})",
        "",
        f"- **Verdict**: **{verdict}**",
        f"- **Standard**: `{report.standard}` | **Domain**: `{report.domain}`",
        f"- **Timestamp (UTC)**: `{report.timestamp}`",
        f"- **Issues**: `{report.error_count}` ERROR | `{report.warning_count}` WARNING | `{report.info_count}` INFO",
        f"- **Visual Review**: `{report.visual_review_status}`"
        + (f" — {report.visual_summary}" if report.visual_summary else ""),
        "",
        "## Audit Checklist",
        "",
        "| Rule ID | Check | Category | Status | Details |",
        "|---|---|---|---|---|",
    ]
    for chk in report.checks:
        st = "PASS" if chk.passed else "FAIL"
        lines.append(f"| `{chk.rule_id}` | {chk.name} | `{chk.category.value}` | **{st}** | {chk.details} |")

    lines.append("")
    if report.issues:
        lines.append("## Findings & Actionable Fixes")
        lines.append("")
        for iss in report.issues:
            loc = []
            if iss.view:
                loc.append(f"view=`{iss.view}`")
            if iss.layer:
                loc.append(f"layer=`{iss.layer}`")
            if iss.bbox:
                loc.append(f"bbox=({iss.bbox.xmin:.1f},{iss.bbox.ymin:.1f})..({iss.bbox.xmax:.1f},{iss.bbox.ymax:.1f})")
            loc_str = f" ({', '.join(loc)})" if loc else ""
            lines.append(f"- **[{iss.severity.value}] `{iss.code}`**{loc_str}: {iss.message}")
            if iss.suggestion:
                lines.append(f"  - *Fix*: {iss.suggestion}")
    else:
        lines.append("## Findings")
        lines.append("")
        lines.append("No issues detected. All deterministic engineering checks passed cleanly.")

    if report.metrics:
        lines.extend(
            [
                "",
                "## Drawing Metrics",
                "",
                f"- Total DXF Entities: **{report.metrics.get('total_dxf_entities', 0)}**",
                f"- Views: **{report.metrics.get('view_count', 0)}** | Dimensions: **{report.metrics.get('dimension_count', 0)}** | Labels: **{report.metrics.get('text_count', 0)}** | BOM Items: **{report.metrics.get('bom_count', 0)}**",
            ]
        )

    if human_feedback:
        lines.extend(["", "## Human Review & Approval Log", ""])
        for fb in human_feedback:
            lines.append(f"- **[{fb.action.upper()}]** v{fb.iteration} by `{fb.reviewer}` ({fb.timestamp}): {fb.comment}")

    return "\n".join(lines) + "\n"


def write_review_markdown(
    report: ReviewReport,
    path: str | Path,
    human_feedback: list[HumanFeedback] | None = None,
) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_review_markdown(report, human_feedback=human_feedback), encoding="utf-8")
    return target


def write_fix_brief(
    report: ReviewReport,
    path: str | Path,
    human_comments: list[HumanFeedback] | None = None,
) -> Path:
    """Generate a concise, high-signal repair brief consumed by LLM auto-fix or Coding Agents."""
    lines = [
        f"# Fix Brief — `{report.task_id}` (from Iteration v{report.iteration})",
        "",
        "Resolve ALL items below in `drawing.py`, then re-run `cadflow build` and `cadflow review`.",
        "",
    ]
    errors = [i for i in report.issues if i.severity == Severity.ERROR]
    warnings = [i for i in report.issues if i.severity == Severity.WARNING]

    if errors:
        lines.append("## Blocking Errors (Must Fix)")
        for e in errors:
            lines.append(f"- `{e.code}` (view=`{e.view}`): {e.message} -> {e.suggestion}")
        lines.append("")

    if human_comments:
        lines.append("## Human Reviewer Requested Changes (Must Address)")
        for fb in human_comments:
            if fb.action == "request_changes":
                lines.append(f"- [{fb.reviewer}, v{fb.iteration}]: {fb.comment}")
        lines.append("")

    if warnings:
        lines.append("## Warnings (Recommended Improvements)")
        for w in warnings[:10]:
            lines.append(f"- `{w.code}` (view=`{w.view}`): {w.message} -> {w.suggestion}")
        lines.append("")

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target
