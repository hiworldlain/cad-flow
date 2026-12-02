"""Four-stage CAD-as-Code workflow state machine orchestrator (Clarify -> Build -> Review/Fix -> Deliver)."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import shutil
from pathlib import Path
from typing import Any

from cadflow.cad.canvas import CadCanvas
from cadflow.cad.render import crop_review_regions, render_dxf_to_pdf_and_png, render_dxf_to_svg
from cadflow.delivery.html_viewer import generate_interactive_html
from cadflow.delivery.packager import package_deliverables
from cadflow.llm import AUTO_FIX_SYSTEM, CAD_CODEGEN_SYSTEM, LLMClient, extract_python_code
from cadflow.models.review import ReviewReport
from cadflow.models.spec import DrawingDomain, Orientation, RevisionEntry, SheetSize, StandardCode, TaskSpec
from cadflow.models.state import HumanFeedback, IterationRecord, RunState, WorkflowStatus
from cadflow.review import run_deterministic_audit, run_visual_review, write_fix_brief, write_review_markdown
from cadflow.spec import ClarificationResult, clarify_spec, extract_spec_from_prompt
from cadflow.templates import create_starter_spec, starter_script_for_domain


class WorkflowError(RuntimeError):
    """Raised when a workflow transition or script execution fails."""


def _load_drawing_module(script_path: Path):
    """Dynamically load a task's `drawing.py` and return its `build_drawing` callable."""
    if not script_path.exists():
        raise WorkflowError(f"Drawing script not found: {script_path}")
    mod_name = f"cadflow_task_{script_path.parent.name}_{abs(hash(str(script_path)))}"
    spec_loader = importlib.util.spec_from_file_location(mod_name, str(script_path))
    if spec_loader is None or spec_loader.loader is None:
        raise WorkflowError(f"Failed to load Python module from {script_path}")
    module = importlib.util.module_from_spec(spec_loader)
    spec_loader.loader.exec_module(module)
    if not hasattr(module, "build_drawing"):
        raise WorkflowError(f"{script_path} must define `def build_drawing(spec: TaskSpec) -> CadCanvas:`")
    return module.build_drawing


class WorkflowEngine:
    """Stateful orchestrator managing a cad-flow task directory under `runs/<task_id>/`."""

    @staticmethod
    def state_path(run_dir: Path) -> Path:
        return run_dir / "state.json"

    @classmethod
    def load_state(cls, run_dir: str | Path) -> RunState:
        p = cls.state_path(Path(run_dir))
        if not p.exists():
            raise WorkflowError(f"No state.json found in {run_dir}. Run `cadflow init` first.")
        return RunState.load(p)

    @classmethod
    def load_spec(cls, run_dir: str | Path, state: RunState | None = None) -> TaskSpec:
        rdir = Path(run_dir)
        st = state or cls.load_state(rdir)
        sp = rdir / st.spec_path
        if not sp.exists():
            raise WorkflowError(f"spec.yaml not found: {sp}")
        return TaskSpec.from_yaml(sp)

    @classmethod
    def init_run(
        cls,
        run_dir: str | Path,
        task_id: str,
        domain: DrawingDomain = DrawingDomain.MECHANICAL,
        standard: StandardCode = StandardCode.GB_T,
        sheet_size: SheetSize = SheetSize.A3,
        orientation: Orientation = Orientation.LANDSCAPE,
        scale: str | None = None,
        title: str | None = None,
        drawing_no: str | None = None,
        spec: TaskSpec | None = None,
        script_code: str | None = None,
    ) -> tuple[RunState, TaskSpec]:
        """Stage 0: Initialize a task workspace with spec.yaml, drawing.py, and state.json."""
        rdir = Path(run_dir)
        rdir.mkdir(parents=True, exist_ok=True)
        task_spec = spec or create_starter_spec(
            task_id=task_id,
            domain=domain,
            standard=standard,
            sheet_size=sheet_size,
            orientation=orientation,
            scale=scale,
            title=title,
            drawing_no=drawing_no,
        )
        task_spec.save_yaml(rdir / "spec.yaml")
        code = script_code if script_code is not None else starter_script_for_domain(task_spec.domain)
        (rdir / "drawing.py").write_text(code, encoding="utf-8")

        state = RunState(task_id=task_spec.task_id, status=WorkflowStatus.INITIALIZED)
        state.save(cls.state_path(rdir))
        return state, task_spec

    @classmethod
    def clarify_run(cls, run_dir: str | Path) -> tuple[RunState, ClarificationResult]:
        """Stage 1: Validate spec.yaml completeness, standard alignment, and geometric feasibility."""
        rdir = Path(run_dir)
        state = cls.load_state(rdir)
        spec = cls.load_spec(rdir, state)
        result = clarify_spec(spec)
        state.pending_clarifications = list(result.blockers) + list(result.questions)
        state.status = WorkflowStatus.SPEC_READY if result.ready else WorkflowStatus.CLARIFYING
        state.save(cls.state_path(rdir))
        return state, result

    @classmethod
    def build_run(
        cls,
        run_dir: str | Path,
        trigger: str = "initial",
        notes: str = "",
        dpi: int = 200,
    ) -> tuple[RunState, IterationRecord, dict[str, Any]]:
        """Stage 2: Execute drawing.py to generate DXF, manifest, layered SVG, vector PDF, PNG, crops & draft preview."""
        rdir = Path(run_dir)
        state = cls.load_state(rdir)
        spec = cls.load_spec(rdir, state)

        next_iter = state.current_iteration + 1
        iter_dir = rdir / "iterations" / f"v{next_iter}"
        iter_dir.mkdir(parents=True, exist_ok=True)

        script_path = rdir / state.script_path
        build_fn = _load_drawing_module(script_path)
        canvas = build_fn(spec)
        if not isinstance(canvas, CadCanvas):
            raise WorkflowError("build_drawing(spec) must return a CadCanvas instance.")

        dxf_path = iter_dir / "drawing.dxf"
        manifest_path = iter_dir / "manifest.json"
        canvas.save(dxf_path, manifest_path=manifest_path)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        # Snapshot reproducible code & spec into iteration directory
        shutil.copy2(script_path, iter_dir / "drawing_snapshot.py")
        shutil.copy2(rdir / state.spec_path, iter_dir / "spec_snapshot.yaml")

        svg_path = render_dxf_to_svg(dxf_path, iter_dir / "drawing.svg", standard_code=spec.standard, manifest=manifest)
        pdf_path, png_path = render_dxf_to_pdf_and_png(
            dxf_path,
            pdf_path=iter_dir / "drawing.pdf",
            png_path=iter_dir / "drawing.png",
            standard_code=spec.standard,
            manifest=manifest,
            dpi=dpi,
        )
        assert pdf_path is not None and png_path is not None
        crop_review_regions(png_path, manifest, iter_dir / "crops")

        # Draft interactive preview (updated again after review with QA overlay)
        preview_path = generate_interactive_html(
            svg_path=svg_path,
            spec=spec,
            manifest=manifest,
            report=None,
            state=state,
            output_html=iter_dir / "preview.html",
            file_links={
                "DXF": "drawing.dxf",
                "PDF": "drawing.pdf",
                "SVG": "drawing.svg",
                "PNG": "drawing.png",
                "Source Script": "drawing_snapshot.py",
                "Spec YAML": "spec_snapshot.yaml",
            },
        )

        rec = IterationRecord(
            iteration=next_iter,
            trigger=trigger,
            dxf_path=str(dxf_path.relative_to(rdir)),
            svg_path=str(svg_path.relative_to(rdir)),
            pdf_path=str(pdf_path.relative_to(rdir)),
            png_path=str(png_path.relative_to(rdir)),
            preview_html_path=str(preview_path.relative_to(rdir)),
            notes=notes,
        )
        state.current_iteration = next_iter
        state.iterations.append(rec)
        state.status = WorkflowStatus.BUILT
        state.save(cls.state_path(rdir))
        return state, rec, manifest

    @classmethod
    def review_run(
        cls,
        run_dir: str | Path,
        enable_visual: bool | None = None,
        llm: LLMClient | None = None,
    ) -> tuple[RunState, ReviewReport]:
        """Stage 3: Run L1/L2 deterministic audit + L3 visual review (VLM or Agent packet) and update state."""
        rdir = Path(run_dir)
        state = cls.load_state(rdir)
        spec = cls.load_spec(rdir, state)
        rec = state.latest_iteration()
        if rec is None:
            raise WorkflowError("No built iteration exists yet. Run `cadflow build` first.")

        iter_dir = rdir / "iterations" / f"v{rec.iteration}"
        dxf_path = rdir / rec.dxf_path
        manifest = json.loads((iter_dir / "manifest.json").read_text(encoding="utf-8"))

        report = run_deterministic_audit(dxf_path, manifest, spec, iteration=rec.iteration)

        do_visual = spec.review_policy.enable_visual_review if enable_visual is None else enable_visual
        if do_visual:
            crops_dir = iter_dir / "crops"
            crop_map = {p.stem: p for p in sorted(crops_dir.glob("*.png"))} if crops_dir.exists() else {}
            report = run_visual_review(
                report=report,
                spec=spec,
                full_png=rdir / rec.png_path,
                crop_paths=crop_map,
                packet_path=iter_dir / "visual_review_packet.md",
                llm=llm,
            )

        rev_json = report.save_json(iter_dir / "review_report.json")
        rev_md = write_review_markdown(report, iter_dir / "review_report.md", human_feedback=state.human_feedback)

        rec.review_json_path = str(rev_json.relative_to(rdir))
        rec.review_md_path = str(rev_md.relative_to(rdir))
        rec.review_passed = report.passed
        rec.error_count = report.error_count
        rec.warning_count = report.warning_count

        if report.passed:
            state.status = WorkflowStatus.AWAITING_APPROVAL
        else:
            state.status = WorkflowStatus.REVIEW_FAILED
            write_fix_brief(report, iter_dir / "fix_brief.md", human_comments=state.human_feedback)

        # Regenerate preview.html with full QA overlays & findings
        generate_interactive_html(
            svg_path=rdir / rec.svg_path,
            spec=spec,
            manifest=manifest,
            report=report,
            state=state,
            output_html=iter_dir / "preview.html",
            file_links={
                "DXF": "drawing.dxf",
                "PDF": "drawing.pdf",
                "SVG": "drawing.svg",
                "PNG": "drawing.png",
                "Review Report": "review_report.md",
                "Source Script": "drawing_snapshot.py",
                "Spec YAML": "spec_snapshot.yaml",
            },
        )
        # Also mirror latest preview at run root for effortless access
        shutil.copy2(iter_dir / "preview.html", rdir / "preview.html")

        state.save(cls.state_path(rdir))
        return state, report

    @classmethod
    def auto_fix_run(
        cls,
        run_dir: str | Path,
        max_iterations: int | None = None,
        llm: LLMClient | None = None,
    ) -> tuple[RunState, ReviewReport | None, Path]:
        """Attempt automated LLM repair loop if LLM is configured; otherwise emit fix_brief.md for Agent/Human."""
        rdir = Path(run_dir)
        state = cls.load_state(rdir)
        spec = cls.load_spec(rdir, state)
        rec = state.latest_iteration()
        if rec is None or not rec.review_json_path:
            raise WorkflowError("No reviewed iteration found. Run `cadflow build` and `cadflow review` first.")

        iter_dir = rdir / "iterations" / f"v{rec.iteration}"
        report = ReviewReport.load_json(rdir / rec.review_json_path)
        brief_path = write_fix_brief(report, iter_dir / "fix_brief.md", human_comments=state.human_feedback)

        client = llm or LLMClient()
        if not client.is_configured:
            return state, report, brief_path

        limit = max_iterations if max_iterations is not None else spec.review_policy.max_auto_fix_iterations
        attempts = 0
        while state.status in {WorkflowStatus.REVIEW_FAILED, WorkflowStatus.REVISION_REQUESTED} and attempts < limit:
            attempts += 1
            script_path = rdir / state.script_path
            current_code = script_path.read_text(encoding="utf-8")
            brief_txt = brief_path.read_text(encoding="utf-8")
            user_prompt = (
                f"## TaskSpec (spec.yaml)\n```yaml\n{spec.to_yaml()}\n```\n\n"
                f"## Fix Brief\n{brief_txt}\n\n"
                f"## Current drawing.py\n```python\n{current_code}\n```"
            )
            reply = client.chat(
                [
                    {"role": "system", "content": AUTO_FIX_SYSTEM},
                    {"role": "user", "content": user_prompt},
                ]
            )
            new_code = extract_python_code(reply)
            script_path.write_text(new_code, encoding="utf-8")

            trigger = "human_revision" if state.status == WorkflowStatus.REVISION_REQUESTED else "auto_fix"
            state, rec, _ = cls.build_run(rdir, trigger=trigger, notes=f"LLM auto-fix attempt #{attempts}")
            state, report = cls.review_run(rdir, llm=client)
            brief_path = rdir / "iterations" / f"v{rec.iteration}" / "fix_brief.md"
            if not report.passed:
                write_fix_brief(report, brief_path, human_comments=state.human_feedback)

        return state, report, brief_path

    @classmethod
    def request_changes(
        cls,
        run_dir: str | Path,
        comment: str,
        reviewer: str = "Engineer",
    ) -> tuple[RunState, Path]:
        """Human gate rejection: record review comments and transition back to REVISION_REQUESTED."""
        rdir = Path(run_dir)
        state = cls.load_state(rdir)
        rec = state.latest_iteration()
        if rec is None:
            raise WorkflowError("No iteration exists to annotate.")

        fb = HumanFeedback(
            reviewer=reviewer,
            action="request_changes",
            iteration=rec.iteration,
            comment=comment,
        )
        state.human_feedback.append(fb)
        state.status = WorkflowStatus.REVISION_REQUESTED
        state.save(cls.state_path(rdir))

        iter_dir = rdir / "iterations" / f"v{rec.iteration}"
        report = (
            ReviewReport.load_json(rdir / rec.review_json_path)
            if rec.review_json_path and (rdir / rec.review_json_path).exists()
            else ReviewReport(task_id=state.task_id, iteration=rec.iteration, standard="", domain="", passed=False)
        )
        brief_path = write_fix_brief(report, iter_dir / "fix_brief.md", human_comments=state.human_feedback)
        return state, brief_path

    @classmethod
    def approve_run(
        cls,
        run_dir: str | Path,
        reviewer: str = "Engineer",
        comment: str = "Approved for final engineering delivery.",
        bump_rev: bool = False,
        force: bool = False,
    ) -> tuple[RunState, Path]:
        """Human gate sign-off: stamp approval onto title block/revision table, verify, and bundle deliverables."""
        rdir = Path(run_dir)
        state = cls.load_state(rdir)
        spec = cls.load_spec(rdir, state)
        rec = state.latest_iteration()
        if rec is None:
            raise WorkflowError("No built iteration exists. Run `cadflow build` and `cadflow review` first.")
        if rec.review_passed is False and not force:
            raise WorkflowError(
                f"Iteration v{rec.iteration} has {rec.error_count} blocking audit error(s). "
                "Fix errors before approving or pass force=True."
            )

        # Stamp approval metadata into spec.yaml & revision history
        spec.metadata.approved_by = reviewer
        if not spec.metadata.checked_by:
            spec.metadata.checked_by = reviewer
        if bump_rev and len(spec.metadata.rev) == 1 and spec.metadata.rev.isalpha():
            spec.metadata.rev = chr(ord(spec.metadata.rev.upper()) + 1)
        spec.metadata.revisions.append(
            RevisionEntry(
                rev=spec.metadata.rev,
                date=dt.date.today().isoformat(),
                description=comment[:34] or "APPROVED FOR ISSUE",
                author=spec.metadata.drawn_by,
                checker=reviewer,
            )
        )
        spec.save_yaml(rdir / state.spec_path)

        # Record approval feedback
        fb = HumanFeedback(
            reviewer=reviewer,
            action="approve",
            iteration=state.current_iteration + 1,
            comment=comment,
        )
        state.human_feedback.append(fb)
        state.approval = fb
        state.save(cls.state_path(rdir))

        # Rebuild & verify final stamped release so title block carries reviewer stamp
        state, rec, manifest = cls.build_run(rdir, trigger="approval_stamp", notes=f"Approved by {reviewer}")
        state, report = cls.review_run(rdir, enable_visual=False)
        if not report.passed and not force:
            raise WorkflowError("Stamped release failed audit checks unexpectedly.")

        out_dir = package_deliverables(
            run_dir=rdir,
            spec=spec,
            state=state,
            manifest=manifest,
            report=report,
            dxf_path=rdir / rec.dxf_path,
            svg_path=rdir / rec.svg_path,
            pdf_path=rdir / rec.pdf_path,
            png_path=rdir / rec.png_path,
        )
        state.status = WorkflowStatus.DELIVERED
        state.deliverables_dir = str(out_dir.relative_to(rdir))
        state.save(cls.state_path(rdir))
        # Refresh deliverables preview.html with DELIVERED status badge
        package_deliverables(
            run_dir=rdir,
            spec=spec,
            state=state,
            manifest=manifest,
            report=report,
            dxf_path=rdir / rec.dxf_path,
            svg_path=rdir / rec.svg_path,
            pdf_path=rdir / rec.pdf_path,
            png_path=rdir / rec.png_path,
        )
        return state, out_dir

    @classmethod
    def deliver_run(cls, run_dir: str | Path, allow_unapproved: bool = False) -> Path:
        """Package deliverables bundle (enforcing approval gate unless allow_unapproved=True)."""
        rdir = Path(run_dir)
        state = cls.load_state(rdir)
        spec = cls.load_spec(rdir, state)
        if spec.review_policy.require_human_approval and state.approval is None and not allow_unapproved:
            raise WorkflowError(
                "Human approval gate is active. Inspect preview.html and run `cadflow approve <run_dir>` "
                "(or pass --allow-unapproved for a draft bundle)."
            )
        rec = state.latest_iteration()
        if rec is None or not rec.review_json_path:
            raise WorkflowError("Build and review the run before packaging deliverables.")
        iter_dir = rdir / "iterations" / f"v{rec.iteration}"
        manifest = json.loads((iter_dir / "manifest.json").read_text(encoding="utf-8"))
        report = ReviewReport.load_json(rdir / rec.review_json_path)

        out_dir = package_deliverables(
            run_dir=rdir,
            spec=spec,
            state=state,
            manifest=manifest,
            report=report,
            dxf_path=rdir / rec.dxf_path,
            svg_path=rdir / rec.svg_path,
            pdf_path=rdir / rec.pdf_path,
            png_path=rdir / rec.png_path,
        )
        state.deliverables_dir = str(out_dir.relative_to(rdir))
        if state.approval is not None or allow_unapproved:
            state.status = WorkflowStatus.DELIVERED
        state.save(cls.state_path(rdir))
        return out_dir

    @classmethod
    def run_pipeline(
        cls,
        run_dir: str | Path,
        prompt: str | None = None,
        domain: DrawingDomain | None = None,
        standard: StandardCode = StandardCode.GB_T,
        auto_approve: bool = False,
        reviewer: str = "Auto-QA",
        max_iterations: int = 3,
        llm: LLMClient | None = None,
    ) -> dict[str, Any]:
        """Run full 4-stage pipeline: Clarify -> (Optional LLM Codegen) -> Build -> Review -> Auto-Fix -> Gate/Deliver."""
        rdir = Path(run_dir)
        client = llm or LLMClient()

        if prompt and not cls.state_path(rdir).exists():
            if not client.is_configured:
                raise WorkflowError(
                    "Natural-language `--prompt` automation requires CADFLOW_LLM_API_KEY, "
                    "or initialize with `cadflow init` and let your AI Coding Agent follow skills/cad-flow/SKILL.md."
                )
            spec = extract_spec_from_prompt(prompt, standard=standard, domain=domain, llm=client)
            code_reply = client.chat(
                [
                    {"role": "system", "content": CAD_CODEGEN_SYSTEM},
                    {"role": "user", "content": f"Generate drawing.py for this TaskSpec:\n```yaml\n{spec.to_yaml()}\n```"},
                ]
            )
            code = extract_python_code(code_reply)
            cls.init_run(rdir, task_id=spec.task_id, spec=spec, script_code=code)

        state, clarify_res = cls.clarify_run(rdir)
        if not clarify_res.ready:
            return {"status": state.status.value, "clarification": clarify_res}

        state, rec, _ = cls.build_run(rdir, trigger="initial")
        state, report = cls.review_run(rdir, llm=client)

        if not report.passed and client.is_configured:
            state, report, _ = cls.auto_fix_run(rdir, max_iterations=max_iterations, llm=client)

        deliverables: Path | None = None
        if report and report.passed and auto_approve:
            state, deliverables = cls.approve_run(rdir, reviewer=reviewer, comment="Auto-approved after passing all checks")

        return {
            "status": state.status.value,
            "iteration": state.current_iteration,
            "review_passed": report.passed if report else False,
            "error_count": report.error_count if report else 0,
            "warning_count": report.warning_count if report else 0,
            "deliverables": str(deliverables) if deliverables else "",
            "preview_html": str(rdir / "preview.html"),
        }
