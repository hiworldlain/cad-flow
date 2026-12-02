"""Run all 5 built-in cad-flow showcase examples end-to-end into `runs/<example>/deliverables/`."""

from __future__ import annotations

import shutil
from pathlib import Path

from cadflow.models import RunState, TaskSpec, WorkflowStatus
from cadflow.workflow import WorkflowEngine

REPO_ROOT = Path(__file__).resolve().parent.parent

EXAMPLES = [
    "gb_flange_bearing_housing",
    "as1100_mounting_bracket",
    "gb_pump_room_layout",
    "as1100_pump_skid_pid",
    "gb_motor_starter_elec",
]


def main() -> None:
    for name in EXAMPLES:
        src = REPO_ROOT / "examples" / name
        rdir = REPO_ROOT / "runs" / name
        if rdir.exists():
            shutil.rmtree(rdir)
        rdir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / "spec.yaml", rdir / "spec.yaml")
        shutil.copy2(src / "drawing.py", rdir / "drawing.py")

        spec = TaskSpec.from_yaml(rdir / "spec.yaml")
        RunState(task_id=spec.task_id, status=WorkflowStatus.INITIALIZED).save(rdir / "state.json")

        _, cl = WorkflowEngine.clarify_run(rdir)
        assert cl.ready, f"{name} failed clarify: {cl.blockers}"
        WorkflowEngine.build_run(rdir, trigger="initial", dpi=200)
        _, rep = WorkflowEngine.review_run(rdir, enable_visual=True)
        assert rep.passed, f"{name} failed review: {rep.issues}"

        reviewer = "总工签核" if spec.standard.value == "gb_t" else "M. ZHOU"
        st, out_dir = WorkflowEngine.approve_run(rdir, reviewer=reviewer, comment="Approved for issue")
        print(f"[DELIVERED] {name:28s} | {spec.standard.value.upper():6s} | 0E/{rep.warning_count}W | {out_dir / 'preview.html'}")


if __name__ == "__main__":
    main()
