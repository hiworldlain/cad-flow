---
name: cad-flow
description: Code-driven 2D CAD automated engineering workflow (Clarify -> Build -> Review & Self-Fix -> Human Approval -> Deliver) supporting Chinese National Standards (GB/T) and Australian Standards (AS 1100) across mechanical, architectural/equipment layout, P&ID, and electrical schematic drawings.
---

# `cad-flow` AI Agent Operational Playbook

Use this workflow whenever a user asks you to design, draw, revise, audit, or deliver a 2D CAD drawing (mechanical part drawing, architectural/facility/equipment floor plan, P&ID process schematic, or electrical control schematic) under **Chinese GB/T** or **Australian AS 1100** standards.

## Golden Rule: Follow All 4 Stages Strictly

Never jump straight to dumping a raw DXF without specification clarity, automated QA, visual inspection, and human approval!

```
Stage 1: Clarify & Spec (spec.yaml)
   │
   ▼
Stage 2: Parametric CAD Coding & Build (drawing.py -> cadflow build)
   │
   ▼
Stage 3: 3-Layer Review & Self-Fix Loop (cadflow review + Agent Vision QA -> fix -> rebuild)
   │
   ▼
Stage 4: Human Approval Gate & Final Delivery (preview.html -> cadflow approve / request-changes)
```

---

## Stage 1 — Clarify & Lock Specification (`spec.yaml`)

1. Determine:
   - **Domain**: `mechanical` | `architectural` | `pid` | `electrical`
   - **Standard**: `gb_t` (Chinese GB/T: First-Angle projection, Chinese labels/notes, GB/T 14689/10609.1/50001) OR `as1100` (Australian AS 1100: Third-Angle projection, zone grid, Revision Table, English labels/notes).
   - **Sheet & Scale**: e.g. `A3 landscape` at `1:1` / `1:2` (mechanical), `1:50` / `1:100` (architectural), `NTS` (P&ID / electrical).
2. If critical dimensions, clearances, materials, or standard choice are genuinely ambiguous, ask concise clarifying questions **before** drawing.
3. Initialize the workspace:
   ```bash
   cadflow init <task_id> --domain <domain> --standard <gb_t|as1100> --sheet A3 --scale <scale>
   ```
4. Populate `runs/<task_id>/spec.yaml` completely (metadata, parameters, `critical_dimensions` with unique `id`s, `bom`, and standard-appropriate `notes`).
5. Validate Stage 1:
   ```bash
   cadflow clarify runs/<task_id>
   ```
   Resolve any reported blockers or geometric conflicts before proceeding.

---

## Stage 2 — Write Parametric CAD Script (`drawing.py`) & Build

Write clean, parametric Python code in `runs/<task_id>/drawing.py` defining:

```python
from cadflow.cad import CadCanvas, mechanical, architectural, pid, electrical
from cadflow.models import TaskSpec

def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    ...
    return canvas
```

### Key CAD-as-Code Best Practices

- **Never hardcode raw layer names** — always use semantic layer keys (`"outline"`, `"thin"`, `"hidden"`, `"center"`, `"phantom"`, `"hatch"`, `"dim"`, `"text"`, `"wall"`, `"door_window"`, `"grid"`, `"equipment"`, `"piping"`, `"piping_sec"`, `"instrument"`, `"elec_power"`, `"elec_ctrl"`, `"elec_pe"`, `"symbol"`). `CadCanvas` maps them automatically to `GB_*` or `AS_*` layers with proper lineweights & linetypes.
- **Keep everything inside the safe sheet zone**:
  - Read `ib = canvas.sheet_geom.inner_box` and `canvas.sheet_geom.forbidden_boxes` (title block & AS 1100 revision table at bottom-right).
  - Never place views, dimensions, notes, or BOM tables overlapping `forbidden_boxes` or outside `ib`.
- **Orthographic Projection Discipline (Mechanical)**:
  - **GB/T (`gb_t`) = First-Angle (第一角画法)**: Front view on LEFT/TOP-LEFT, Left view directly RIGHT of Front, Top view directly BELOW Front.
  - **AS 1100 (`as1100`) = Third-Angle (第三角画法)**: Top view directly ABOVE Front, Front view at BOTTOM-LEFT, Right view directly RIGHT of Front (keep safely above the AS 1100 Revision Table!).
- **Bind Critical Dimensions**:
  - Pass `dim_id="<ID>"` matching every entry in `spec.critical_dimensions` to `vp.dim_linear(...)`, `vp.dim_diameter(...)`, or `vp.dim_radius(...)`.
- **Use Domain Symbol Libraries**:
  - `mechanical`: `bolt_circle`, `threaded_hole_plan`, `keyway_bore`, `hole_section`, `slot_feature`
  - `architectural`: `structural_grid`, `wall_segment`, `structural_column`, `door_swing`, `window_opening`, `equipment_footprint`, `north_arrow`, `level_marker`
  - `pid`: `vessel_vertical`, `centrifugal_pump`, `heat_exchanger`, `valve_gate`, `valve_ball`, `valve_check`, `valve_control`, `instrument_bubble`, `process_pipe`, `signal_line`
  - `electrical`: `power_rails`, `wire_junction`, `circuit_breaker_3p`, `contactor_3p`, `thermal_overload_3p`, `motor_3ph`, `fuse`, `contact_no`, `contact_nc`, `pushbutton`, `coil`, `pilot_lamp`, `ground_earth`
- **Build the iteration**:
  ```bash
  cadflow build runs/<task_id>
  ```

---

## Stage 3 — Automated Audit + Visual Self-Inspection & Fix Loop

1. Run deterministic L1/L2 audit + visual review packet generation:
   ```bash
   cadflow review runs/<task_id>
   ```
2. **CRITICAL — Visually Inspect the Rendered PNGs Yourself!**
   Open `runs/<task_id>/iterations/v<N>/drawing.png` and zoomed crops in `runs/<task_id>/iterations/v<N>/crops/*.png` using your image-viewing tool. Check:
   - Any overlapping text, crowded dimensions, or clipped arrows?
   - Any view encroaching on border, notes, BOM table, title block, or AS 1100 revision table?
   - Crisp hierarchy of outlines, hidden lines, centerlines, hatching, and annotations?
   - Correct standard conventions (Chinese GB/T First-Angle vs English AS 1100 Third-Angle)?
3. **Self-Healing Loop**:
   - If `cadflow review` exits with `REVIEW_FAILED` OR you spot ANY visual defect in the PNG:
     - Edit `runs/<task_id>/drawing.py` to fix coordinates/offsets/layout.
     - Re-run `cadflow build runs/<task_id> --trigger auto_fix --notes "..."` and `cadflow review runs/<task_id>`.
     - Repeat until **0 ERRORs** AND the rendered PNG looks publication-grade!

---

## Stage 4 — Human Approval Gate & Final Delivery

1. Once `status == AWAITING_APPROVAL` and visual QA passes:
   - Present a concise summary of the drawing, audit results, rendered PNG, and `runs/<task_id>/preview.html` to the user.
   - Ask whether the user wants to **Approve & Deliver** or **Request Changes**.
2. If the user requests modifications:
   ```bash
   cadflow request-changes runs/<task_id> --comment "<user feedback>" --reviewer "<name>"
   ```
   Then update `spec.yaml` / `drawing.py`, rebuild (`--trigger human_revision`), re-review, visually inspect again, and return for approval.
3. Once the user approves:
   ```bash
   cadflow approve runs/<task_id> --reviewer "<name>" --comment "Approved for issue"
   ```
   This stamps the reviewer's approval onto the title block / revision log, re-verifies, and packages the complete deliverable bundle under `runs/<task_id>/deliverables/` (`cad/*.dxf`, `sheets/*.pdf`, `sheets/*.svg`, `sheets/*.png`, `reports/bom.csv`, `reports/review_report.md`, `source/`, and `preview.html`).
