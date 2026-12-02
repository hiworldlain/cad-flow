"""End-to-end tests for the 4-stage workflow state machine, human approval gate, CLI, and all 5 showcase examples."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from cadflow.cli import main as cli_main
from cadflow.models import DrawingDomain, RunState, StandardCode, TaskSpec, WorkflowStatus
from cadflow.workflow import WorkflowEngine, WorkflowError

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_full_workflow_lifecycle_with_fix_and_human_gate(tmp_path: Path) -> None:
    rdir = tmp_path / "lifecycle_demo"
    WorkflowEngine.init_run(rdir, "lifecycle_demo", DrawingDomain.MECHANICAL, StandardCode.GB_T)

    # Stage 1: Clarify
    st, cl = WorkflowEngine.clarify_run(rdir)
    assert cl.ready and st.status == WorkflowStatus.SPEC_READY

    # Inject intentional defect (border overflow) into v1 script
    bad_script = '''
from cadflow.cad import CadCanvas
from cadflow.models import TaskSpec

def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    canvas.sheet_line((-20, 150), (80, 150), layer="outline", view="front")
    return canvas
'''
    (rdir / "drawing.py").write_text(bad_script, encoding="utf-8")
    st, rec1, _ = WorkflowEngine.build_run(rdir, trigger="initial", dpi=100)
    st, rep1 = WorkflowEngine.review_run(rdir, enable_visual=True)
    assert not rep1.passed
    assert st.status == WorkflowStatus.REVIEW_FAILED
    assert (rdir / "iterations" / "v1" / "fix_brief.md").exists()

    # Approval and delivery must be blocked while failing
    with pytest.raises(WorkflowError):
        WorkflowEngine.approve_run(rdir, reviewer="QA Lead")

    # Fix script using clean starter template -> v2 passes review -> AWAITING_APPROVAL
    from cadflow.templates import starter_script_for_domain

    (rdir / "drawing.py").write_text(starter_script_for_domain(DrawingDomain.MECHANICAL), encoding="utf-8")
    st, rec2, _ = WorkflowEngine.build_run(rdir, trigger="auto_fix", notes="Fixed overflow", dpi=100)
    st, rep2 = WorkflowEngine.review_run(rdir, enable_visual=True)
    assert rep2.passed, [i.message for i in rep2.issues]
    assert st.status == WorkflowStatus.AWAITING_APPROVAL

    # Delivery still blocked by human approval gate
    with pytest.raises(WorkflowError):
        WorkflowEngine.deliver_run(rdir)

    # Human requests changes -> REVISION_REQUESTED
    st, brief = WorkflowEngine.request_changes(rdir, comment="Please confirm chamfer note.", reviewer="Senior Eng")
    assert st.status == WorkflowStatus.REVISION_REQUESTED
    assert "chamfer note" in brief.read_text(encoding="utf-8")

    # Rebuild v3 & review -> AWAITING_APPROVAL
    st, rec3, _ = WorkflowEngine.build_run(rdir, trigger="human_revision", dpi=100)
    st, rep3 = WorkflowEngine.review_run(rdir, enable_visual=True)
    assert rep3.passed and st.status == WorkflowStatus.AWAITING_APPROVAL

    # Human approves -> stamps title block & packages final deliverables -> DELIVERED
    st, out_dir = WorkflowEngine.approve_run(rdir, reviewer="Senior Eng", comment="Approved for shop issue", bump_rev=True)
    assert st.status == WorkflowStatus.DELIVERED
    assert st.approval is not None and st.approval.reviewer == "Senior Eng"
    assert (out_dir / "preview.html").exists()
    assert list((out_dir / "cad").glob("*.dxf"))
    assert list((out_dir / "sheets").glob("*.pdf"))
    assert list((out_dir / "sheets").glob("*.svg"))
    assert list((out_dir / "sheets").glob("*.png"))
    assert (out_dir / "reports" / "bom.csv").exists()
    assert (out_dir / "reports" / "review_report.md").exists()
    assert (out_dir / "source" / "drawing.py").exists()
    assert (out_dir / "source" / "spec.yaml").exists()


@pytest.mark.parametrize(
    "example_name",
    [
        "gb_flange_bearing_housing",
        "as1100_mounting_bracket",
        "gb_pump_room_layout",
        "as1100_pump_skid_pid",
        "gb_motor_starter_elec",
    ],
)
def test_all_showcase_examples_pass_full_pipeline(tmp_path: Path, example_name: str) -> None:
    src = REPO_ROOT / "examples" / example_name
    rdir = tmp_path / example_name
    rdir.mkdir(parents=True)
    shutil.copy2(src / "spec.yaml", rdir / "spec.yaml")
    shutil.copy2(src / "drawing.py", rdir / "drawing.py")
    spec = TaskSpec.from_yaml(rdir / "spec.yaml")
    RunState(task_id=spec.task_id, status=WorkflowStatus.INITIALIZED).save(rdir / "state.json")

    st, cl = WorkflowEngine.clarify_run(rdir)
    assert cl.ready, f"{example_name} failed clarify: {cl.blockers}"

    st, rec, _ = WorkflowEngine.build_run(rdir, trigger="initial", dpi=120)
    st, rep = WorkflowEngine.review_run(rdir, enable_visual=True)
    assert rep.passed, f"{example_name} failed review: {[(i.code, i.message) for i in rep.issues]}"
    assert st.status == WorkflowStatus.AWAITING_APPROVAL

    st, out_dir = WorkflowEngine.approve_run(rdir, reviewer="Lead Engineer")
    assert st.status == WorkflowStatus.DELIVERED
    assert (out_dir / "preview.html").stat().st_size > 4000


def test_cli_end_to_end(tmp_path: Path) -> None:
    runner = CliRunner()
    run_dir = str(tmp_path / "cli_task")
    assert runner.invoke(cli_main, ["init", "cli_task", "--domain", "pid", "--standard", "as1100", "--dir", run_dir]).exit_code == 0
    assert runner.invoke(cli_main, ["clarify", run_dir]).exit_code == 0
    assert runner.invoke(cli_main, ["build", run_dir, "--dpi", "100"]).exit_code == 0
    assert runner.invoke(cli_main, ["review", run_dir]).exit_code == 0
    assert runner.invoke(cli_main, ["approve", run_dir, "--reviewer", "CLI Tester"]).exit_code == 0
    assert runner.invoke(cli_main, ["status", run_dir]).exit_code == 0
