"""Stage 4: Final engineering deliverable bundler (DXF, PDF, SVG, PNG, BOM CSV/JSON, Reports, Source, HTML)."""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import shutil
from pathlib import Path
from typing import Any

from cadflow.cad.autolisp import export_dxf_to_autolisp
from cadflow.delivery.html_viewer import generate_interactive_html
from cadflow.models.review import ReviewReport
from cadflow.models.spec import TaskSpec
from cadflow.models.state import RunState
from cadflow.review.reporter import write_review_markdown


def _safe_filename(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw.strip())
    return cleaned.strip("_") or "drawing"


def package_deliverables(
    run_dir: str | Path,
    spec: TaskSpec,
    state: RunState,
    manifest: dict[str, Any],
    report: ReviewReport,
    dxf_path: Path,
    svg_path: Path,
    pdf_path: Path,
    png_path: Path,
) -> Path:
    """Assemble a clean, self-contained final deliverable folder under `run_dir/deliverables`."""
    rdir = Path(run_dir)
    out_dir = rdir / "deliverables"
    cad_dir = out_dir / "cad"
    sheets_dir = out_dir / "sheets"
    source_dir = out_dir / "source"
    reports_dir = out_dir / "reports"
    for d in (cad_dir, sheets_dir, source_dir, reports_dir):
        d.mkdir(parents=True, exist_ok=True)

    stem = _safe_filename(f"{spec.metadata.drawing_no}_Rev{spec.metadata.rev}")

    # Copy CAD (.dxf) & generate native AutoLISP (.lsp) + rendered sheets
    final_dxf = cad_dir / f"{stem}.dxf"
    final_lsp = cad_dir / f"{stem}.lsp"
    final_pdf = sheets_dir / f"{stem}.pdf"
    final_svg = sheets_dir / f"{stem}.svg"
    final_png = sheets_dir / f"{stem}.png"
    shutil.copy2(dxf_path, final_dxf)
    export_dxf_to_autolisp(final_dxf, final_lsp, command_name=spec.metadata.drawing_no)
    shutil.copy2(pdf_path, final_pdf)
    shutil.copy2(svg_path, final_svg)
    shutil.copy2(png_path, final_png)

    # Copy reproducible parametric source code & spec
    spec_src = rdir / state.spec_path
    script_src = rdir / state.script_path
    if spec_src.exists():
        shutil.copy2(spec_src, source_dir / "spec.yaml")
    else:
        spec.save_yaml(source_dir / "spec.yaml")
    if script_src.exists():
        shutil.copy2(script_src, source_dir / "drawing.py")

    # Export BOM CSV (UTF-8-SIG for native Excel Chinese support) & JSON
    bom_items = manifest.get("bom", [])
    bom_csv = reports_dir / "bom.csv"
    with bom_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Item", "Tag", "Name", "Specification", "Material", "Qty", "Unit", "Remark"])
        for item in bom_items:
            writer.writerow(
                [
                    item.get("item_no", ""),
                    item.get("tag", ""),
                    item.get("name", ""),
                    item.get("spec", ""),
                    item.get("material", ""),
                    item.get("qty", 1),
                    item.get("unit", "pcs"),
                    item.get("remark", ""),
                ]
            )
    bom_json = reports_dir / "bom.json"
    bom_json.write_text(json.dumps(bom_items, ensure_ascii=False, indent=2), encoding="utf-8")

    # Export Review Reports
    rev_json = reports_dir / "review_report.json"
    rev_md = reports_dir / "review_report.md"
    report.save_json(rev_json)
    write_review_markdown(report, rev_md, human_feedback=state.human_feedback)

    # Relative download links for preview.html
    file_links = {
        "CAD Editable (.dxf)": f"cad/{final_dxf.name}",
        "AutoCAD AutoLISP (.lsp)": f"cad/{final_lsp.name}",
        "Print-Ready Sheet (.pdf)": f"sheets/{final_pdf.name}",
        "Vector Drawing (.svg)": f"sheets/{final_svg.name}",
        "High-Res Preview (.png)": f"sheets/{final_png.name}",
        "BOM / Schedule (.csv)": "reports/bom.csv",
        "Review QA Report (.md)": "reports/review_report.md",
        "Task Specification (spec.yaml)": "source/spec.yaml",
        "Parametric Source (drawing.py)": "source/drawing.py",
    }

    # Interactive HTML preview
    preview_html = generate_interactive_html(
        svg_path=final_svg,
        spec=spec,
        manifest=manifest,
        report=report,
        state=state,
        output_html=out_dir / "preview.html",
        file_links=file_links,
    )

    # Delivery manifest summary
    delivery_meta = {
        "task_id": spec.task_id,
        "drawing_no": spec.metadata.drawing_no,
        "title": spec.metadata.title,
        "rev": spec.metadata.rev,
        "standard": spec.standard.value,
        "domain": spec.domain.value,
        "delivered_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "approved_by": state.approval.reviewer if state.approval else spec.metadata.approved_by,
        "iteration": state.current_iteration,
        "review_passed": report.passed,
        "files": file_links,
        "preview_html": preview_html.name,
    }
    (reports_dir / "delivery_manifest.json").write_text(
        json.dumps(delivery_meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out_dir
