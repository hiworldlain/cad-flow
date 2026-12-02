"""Command-line interface for cad-flow (init, clarify, build, review, fix, approve, request-changes, deliver, run, status)."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from cadflow import __version__
from cadflow.models.spec import DrawingDomain, Orientation, SheetSize, StandardCode
from cadflow.models.state import WorkflowStatus
from cadflow.workflow import WorkflowEngine, WorkflowError

console = Console()


@click.group()
@click.version_option(__version__, prog_name="cadflow")
def main() -> None:
    """cad-flow — Code-driven 2D CAD automated workflow (GB/T & AS 1100)."""


@main.command()
@click.argument("task_id")
@click.option("--domain", type=click.Choice([d.value for d in DrawingDomain]), default="mechanical", show_default=True)
@click.option("--standard", type=click.Choice([s.value for s in StandardCode]), default="gb_t", show_default=True)
@click.option("--sheet", "sheet_size", type=click.Choice([s.value for s in SheetSize]), default="A3", show_default=True)
@click.option("--orientation", type=click.Choice([o.value for o in Orientation]), default="landscape", show_default=True)
@click.option("--scale", default=None, help="Drawing scale (e.g. 1:1, 1:2, 1:50, NTS).")
@click.option("--title", default=None, help="Drawing title.")
@click.option("--drawing-no", default=None, help="Drawing number.")
@click.option("--dir", "run_dir", default=None, help="Target run directory (default: runs/<task_id>).")
def init(
    task_id: str,
    domain: str,
    standard: str,
    sheet_size: str,
    orientation: str,
    scale: str | None,
    title: str | None,
    drawing_no: str | None,
    run_dir: str | None,
) -> None:
    """Initialize a new CAD workflow workspace with spec.yaml and drawing.py."""
    target = Path(run_dir) if run_dir else Path("runs") / task_id
    state, spec = WorkflowEngine.init_run(
        run_dir=target,
        task_id=task_id,
        domain=DrawingDomain(domain),
        standard=StandardCode(standard),
        sheet_size=SheetSize(sheet_size),
        orientation=Orientation(orientation),
        scale=scale,
        title=title,
        drawing_no=drawing_no,
    )
    console.print(
        Panel.fit(
            f"[bold green]Initialized CAD workflow[/bold green]\n"
            f"Run Dir : [cyan]{target}[/cyan]\n"
            f"Standard: [yellow]{spec.standard.value.upper()}[/yellow] | Domain: [yellow]{spec.domain.value}[/yellow]\n"
            f"Sheet   : {spec.sheet.size.value} ({spec.sheet.orientation.value}) @ {spec.sheet.scale}\n"
            f"Next    : Edit [cyan]{target / 'spec.yaml'}[/cyan] then run [bold]cadflow clarify {target}[/bold]",
            title=f"cad-flow · {state.task_id}",
        )
    )


@main.command()
@click.argument("run_dir", type=click.Path(exists=True))
def clarify(run_dir: str) -> None:
    """Stage 1: Validate spec.yaml parameters, standard alignment, and geometric feasibility."""
    try:
        state, res = WorkflowEngine.clarify_run(run_dir)
    except WorkflowError as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)

    if res.ready:
        console.print(f"[bold green]SPEC READY[/bold green] — `{state.task_id}` passed all Stage 1 pre-flight checks.")
    else:
        console.print(f"[bold red]CLARIFICATION REQUIRED[/bold red] — `{state.task_id}` has blocking item(s):")
        for b in res.blockers:
            console.print(f"  [red]• {b}[/red]")
        for q in res.questions:
            console.print(f"  [yellow]? {q}[/yellow]")

    for w in res.warnings:
        console.print(f"  [yellow]! Warning: {w}[/yellow]")

    if not res.ready:
        sys.exit(2)


@main.command()
@click.argument("run_dir", type=click.Path(exists=True))
@click.option("--trigger", default="manual", show_default=True)
@click.option("--notes", default="", help="Iteration change note.")
@click.option("--dpi", default=200, show_default=True, type=int)
def build(run_dir: str, trigger: str, notes: str, dpi: int) -> None:
    """Stage 2: Execute drawing.py to generate DXF, SVG, PDF, PNG, crops, and draft preview."""
    try:
        state, rec, manifest = WorkflowEngine.build_run(run_dir, trigger=trigger, notes=notes, dpi=dpi)
    except Exception as exc:
        console.print(f"[bold red]Build failed:[/bold red] {exc}")
        sys.exit(1)

    rdir = Path(run_dir)
    console.print(
        Panel.fit(
            f"[bold green]Built Iteration v{rec.iteration}[/bold green]\n"
            f"DXF     : [cyan]{rdir / rec.dxf_path}[/cyan]\n"
            f"PDF     : [cyan]{rdir / rec.pdf_path}[/cyan]\n"
            f"SVG     : [cyan]{rdir / rec.svg_path}[/cyan]\n"
            f"PNG     : [cyan]{rdir / rec.png_path}[/cyan]\n"
            f"Views   : {len(manifest.get('views', {}))} | Dimensions: {len(manifest.get('dimensions', []))}\n"
            f"Next    : [bold]cadflow review {run_dir}[/bold]",
            title=f"Stage 2 Build · {state.task_id}",
        )
    )


@main.command()
@click.argument("run_dir", type=click.Path(exists=True))
@click.option("--no-visual", is_flag=True, help="Skip L3 visual review step.")
def review(run_dir: str, no_visual: bool) -> None:
    """Stage 3: Run L1/L2 hard audit rules + L3 visual review (VLM or Agent packet)."""
    try:
        state, report = WorkflowEngine.review_run(run_dir, enable_visual=not no_visual)
    except WorkflowError as exc:
        console.print(f"[bold red]Review failed:[/bold red] {exc}")
        sys.exit(1)

    tbl = Table(title=f"CAD Review Report — {report.task_id} (v{report.iteration})")
    tbl.add_column("Rule ID", style="cyan")
    tbl.add_column("Check")
    tbl.add_column("Status")
    tbl.add_column("Details")
    for chk in report.checks:
        st = "[bold green]PASS[/bold green]" if chk.passed else "[bold red]FAIL[/bold red]"
        tbl.add_row(chk.rule_id, chk.name, st, chk.details)
    console.print(tbl)

    if report.issues:
        console.print("\n[bold]Findings:[/bold]")
        for iss in report.issues:
            col = "red" if iss.severity.value == "ERROR" else ("yellow" if iss.severity.value == "WARNING" else "cyan")
            console.print(f"  [{col}][{iss.severity.value}] {iss.code}[/{col}]: {iss.message}")
            if iss.suggestion:
                console.print(f"      -> [dim]{iss.suggestion}[/dim]")

    rdir = Path(run_dir)
    if report.passed:
        console.print(
            f"\n[bold green]REVIEW PASSED[/bold green] — State: [cyan]{state.status.value}[/cyan]\n"
            f"Inspect [cyan]{rdir / 'preview.html'}[/cyan], then run:\n"
            f"  • [bold]cadflow approve {run_dir} --reviewer \"Your Name\"[/bold]  (sign off & deliver)\n"
            f"  • [bold]cadflow request-changes {run_dir} --comment \"...\"[/bold]  (annotate revision)"
        )
    else:
        console.print(
            f"\n[bold red]REVIEW FAILED[/bold red] ({report.error_count} error(s), {report.warning_count} warning(s)).\n"
            f"See fix brief at [cyan]{rdir / 'iterations' / f'v{report.iteration}' / 'fix_brief.md'}[/cyan] "
            f"or run [bold]cadflow fix {run_dir}[/bold]."
        )
        sys.exit(2)


@main.command()
@click.argument("run_dir", type=click.Path(exists=True))
@click.option("--max-iterations", default=None, type=int, help="Max LLM auto-fix loops.")
def fix(run_dir: str, max_iterations: int | None) -> None:
    """Run automated LLM fix loop (if API key set) or generate fix_brief.md for Agent/Human revision."""
    try:
        state, report, brief_path = WorkflowEngine.auto_fix_run(run_dir, max_iterations=max_iterations)
    except WorkflowError as exc:
        console.print(f"[bold red]Fix error:[/bold red] {exc}")
        sys.exit(1)

    if state.status == WorkflowStatus.AWAITING_APPROVAL:
        console.print(f"[bold green]Auto-fix succeeded![/bold green] Ready for approval at v{state.current_iteration}.")
    else:
        console.print(
            f"[yellow]Fix brief ready:[/yellow] [cyan]{brief_path}[/cyan]\n"
            f"Status: {state.status.value}. Update `drawing.py` and re-run `cadflow build {run_dir} && cadflow review {run_dir}`."
        )


@main.command("request-changes")
@click.argument("run_dir", type=click.Path(exists=True))
@click.option("--comment", "-c", required=True, help="Human reviewer annotation describing required revisions.")
@click.option("--reviewer", "-r", default="Engineer", show_default=True)
def request_changes_cmd(run_dir: str, comment: str, reviewer: str) -> None:
    """Human gate: record revision comments and send drawing back for next iteration."""
    try:
        state, brief_path = WorkflowEngine.request_changes(run_dir, comment=comment, reviewer=reviewer)
    except WorkflowError as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)
    console.print(
        f"[bold yellow]REVISION REQUESTED[/bold yellow] by {reviewer} (status: {state.status.value}).\n"
        f"Fix brief updated: [cyan]{brief_path}[/cyan]"
    )


@main.command()
@click.argument("run_dir", type=click.Path(exists=True))
@click.option("--reviewer", "-r", default="Engineer", show_default=True)
@click.option("--comment", "-c", default="Approved for final engineering issue.", show_default=True)
@click.option("--bump-rev", is_flag=True, help="Increment drawing revision letter (e.g. A -> B).")
@click.option("--force", is_flag=True, help="Override blocking audit checks.")
def approve(run_dir: str, reviewer: str, comment: str, bump_rev: bool, force: bool) -> None:
    """Stage 3/4 Human Gate: Sign off drawing, stamp title block, and package final deliverables."""
    try:
        state, out_dir = WorkflowEngine.approve_run(
            run_dir, reviewer=reviewer, comment=comment, bump_rev=bump_rev, force=force
        )
    except WorkflowError as exc:
        console.print(f"[bold red]Approval blocked:[/bold red] {exc}")
        sys.exit(1)

    console.print(
        Panel.fit(
            f"[bold green]APPROVED & DELIVERED[/bold green]\n"
            f"Approved By  : [cyan]{reviewer}[/cyan]\n"
            f"Deliverables : [cyan]{out_dir}[/cyan]\n"
            f"Preview HTML : [bold cyan]{out_dir / 'preview.html'}[/bold cyan]",
            title=f"Final Release · {state.task_id}",
        )
    )


@main.command()
@click.argument("run_dir", type=click.Path(exists=True))
@click.option("--allow-unapproved", is_flag=True, help="Allow packaging a draft bundle without human approval.")
def deliver(run_dir: str, allow_unapproved: bool) -> None:
    """Stage 4: Assemble deliverable bundle (DXF, PDF, SVG, PNG, BOM, reports, preview.html)."""
    try:
        out_dir = WorkflowEngine.deliver_run(run_dir, allow_unapproved=allow_unapproved)
    except WorkflowError as exc:
        console.print(f"[bold red]Delivery blocked:[/bold red] {exc}")
        sys.exit(1)
    console.print(f"[bold green]Deliverables packaged at:[/bold green] [cyan]{out_dir}[/cyan]")
    console.print(f"Interactive Preview: [bold cyan]{out_dir / 'preview.html'}[/bold cyan]")


@main.command()
@click.argument("run_dir", type=click.Path())
@click.option("--prompt", "-p", default=None, help="Natural language CAD request (requires CADFLOW_LLM_API_KEY).")
@click.option("--domain", type=click.Choice([d.value for d in DrawingDomain]), default=None)
@click.option("--standard", type=click.Choice([s.value for s in StandardCode]), default="gb_t", show_default=True)
@click.option("--auto-approve", is_flag=True, help="Bypass human gate and deliver automatically if all checks pass.")
@click.option("--max-iterations", default=3, show_default=True, type=int)
def run(
    run_dir: str,
    prompt: str | None,
    domain: str | None,
    standard: str,
    auto_approve: bool,
    max_iterations: int,
) -> None:
    """Run full 4-stage pipeline: Clarify -> Build -> Review/Fix -> Approval Gate / Deliver."""
    try:
        summary = WorkflowEngine.run_pipeline(
            run_dir=run_dir,
            prompt=prompt,
            domain=DrawingDomain(domain) if domain else None,
            standard=StandardCode(standard),
            auto_approve=auto_approve,
            max_iterations=max_iterations,
        )
    except Exception as exc:
        console.print(f"[bold red]Pipeline error:[/bold red] {exc}")
        sys.exit(1)

    console.print(
        Panel.fit(
            f"Status       : [bold cyan]{summary['status']}[/bold cyan]\n"
            f"Iteration    : v{summary.get('iteration', 0)}\n"
            f"Review Passed: {summary.get('review_passed', False)} ({summary.get('error_count', 0)}E / {summary.get('warning_count', 0)}W)\n"
            f"Preview HTML : [cyan]{summary.get('preview_html', '')}[/cyan]"
            + (f"\nDeliverables : [green]{summary['deliverables']}[/green]" if summary.get("deliverables") else ""),
            title="cad-flow Pipeline Complete",
        )
    )


@main.command()
@click.argument("run_dir", type=click.Path(exists=True))
def status(run_dir: str) -> None:
    """Display workflow state, iteration history, and human feedback log."""
    try:
        state = WorkflowEngine.load_state(run_dir)
        spec = WorkflowEngine.load_spec(run_dir, state)
    except WorkflowError as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)

    console.print(
        Panel.fit(
            f"Task ID   : [bold]{state.task_id}[/bold]\n"
            f"Title     : {spec.metadata.drawing_no} — {spec.metadata.title}\n"
            f"Standard  : [yellow]{spec.standard.value.upper()}[/yellow] | Domain: [yellow]{spec.domain.value}[/yellow]\n"
            f"Status    : [bold cyan]{state.status.value}[/bold cyan] | Current Iter: v{state.current_iteration}\n"
            f"Approved  : {state.approval.reviewer if state.approval else 'Pending'}",
            title="CAD-Flow Status",
        )
    )
    if state.iterations:
        tbl = Table(title="Iterations")
        tbl.add_column("Ver")
        tbl.add_column("Trigger")
        tbl.add_column("Review")
        tbl.add_column("Errors/Warnings")
        tbl.add_column("Notes")
        for it in state.iterations:
            rev_s = "-" if it.review_passed is None else ("[green]PASS[/green]" if it.review_passed else "[red]FAIL[/red]")
            tbl.add_row(f"v{it.iteration}", it.trigger, rev_s, f"{it.error_count}E / {it.warning_count}W", it.notes)
        console.print(tbl)


if __name__ == "__main__":
    main()
