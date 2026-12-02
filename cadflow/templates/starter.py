"""Starter templates for `cadflow init` across all 4 domains and both GB/T & AS 1100 standards."""

from __future__ import annotations

from cadflow.models.spec import (
    BomItem,
    CriticalDimension,
    DrawingDomain,
    DrawingMetadata,
    Orientation,
    ParameterSpec,
    RevisionEntry,
    SheetConfig,
    SheetSize,
    StandardCode,
    TaskSpec,
)


def create_starter_spec(
    task_id: str,
    domain: DrawingDomain,
    standard: StandardCode,
    sheet_size: SheetSize = SheetSize.A3,
    orientation: Orientation = Orientation.LANDSCAPE,
    scale: str | None = None,
    title: str | None = None,
    drawing_no: str | None = None,
) -> TaskSpec:
    """Create a well-structured starter TaskSpec for the chosen domain and standard."""
    is_zh = standard == StandardCode.GB_T
    default_scales = {
        DrawingDomain.MECHANICAL: "1:1",
        DrawingDomain.ARCHITECTURAL: "1:50",
        DrawingDomain.PID: "NTS",
        DrawingDomain.ELECTRICAL: "NTS",
    }
    eff_scale = scale or default_scales[domain]

    default_titles = {
        DrawingDomain.MECHANICAL: "法兰盘零件图" if is_zh else "MACHINED FLANGE PLATE",
        DrawingDomain.ARCHITECTURAL: "设备间平面布置图" if is_zh else "EQUIPMENT ROOM FLOOR PLAN",
        DrawingDomain.PID: "工艺管路流程图 (P&ID)" if is_zh else "PROCESS PUMP SKID P&ID",
        DrawingDomain.ELECTRICAL: "电机启停控制原理图" if is_zh else "MOTOR STARTER SCHEMATIC",
    }
    dwg_prefix = {
        DrawingDomain.MECHANICAL: "ME",
        DrawingDomain.ARCHITECTURAL: "AR",
        DrawingDomain.PID: "PI",
        DrawingDomain.ELECTRICAL: "EL",
    }[domain]

    params: dict = {}
    crit_dims: list[CriticalDimension] = []
    bom: list[BomItem] = []
    material = ""

    if domain == DrawingDomain.MECHANICAL:
        material = "45 钢" if is_zh else "AS 3678 Gr.250"
        params = {
            "outer_dia": ParameterSpec(value=120.0, unit="mm", description="Flange outer diameter"),
            "bore_dia": ParameterSpec(value=40.0, unit="mm", description="Center bore diameter", tolerance="H7"),
            "thickness": ParameterSpec(value=18.0, unit="mm", description="Plate thickness"),
            "pcd": ParameterSpec(value=90.0, unit="mm", description="Bolt pitch circle diameter"),
            "bolt_count": ParameterSpec(value=4, unit="pcs", description="Number of mounting holes"),
            "bolt_hole_dia": ParameterSpec(value=12.0, unit="mm", description="Mounting hole diameter"),
        }
        crit_dims = [
            CriticalDimension(id="OD", label="外径" if is_zh else "Outer Dia", expected=120.0, view="front"),
            CriticalDimension(id="BORE", label="中心孔径" if is_zh else "Bore Dia", expected=40.0, dim_tolerance_text="H7", view="front"),
            CriticalDimension(id="THK", label="总厚度" if is_zh else "Thickness", expected=18.0, view="side"),
        ]
    elif domain == DrawingDomain.ARCHITECTURAL:
        params = {
            "room_width": ParameterSpec(value=9000.0, unit="mm", description="Clear room width"),
            "room_depth": ParameterSpec(value=6000.0, unit="mm", description="Clear room depth"),
            "wall_thickness": ParameterSpec(value=240.0, unit="mm", description="Perimeter wall thickness"),
        }
        crit_dims = [
            CriticalDimension(id="GRID_X_TOTAL", label="总长" if is_zh else "Overall Length", expected=9000.0, view="plan"),
            CriticalDimension(id="GRID_Y_TOTAL", label="总宽" if is_zh else "Overall Width", expected=6000.0, view="plan"),
        ]
        bom = [
            BomItem(item_no=1, tag="EQ-01", name="主设备" if is_zh else "Main Unit", spec="1800x1000mm", qty=1, unit="set"),
        ]
    elif domain == DrawingDomain.PID:
        bom = [
            BomItem(item_no=1, tag="TK-101", name="缓冲储罐" if is_zh else "Buffer Tank", spec="V=2.0m3", qty=1, unit="ea"),
            BomItem(item_no=2, tag="P-101", name="离心输送泵" if is_zh else "Transfer Pump", spec="Q=20m3/h", qty=1, unit="ea"),
        ]
    else:
        bom = [
            BomItem(item_no=1, tag="QF1", name="断路器" if is_zh else "Circuit Breaker", spec="3P 32A", qty=1, unit="ea"),
            BomItem(item_no=2, tag="KM1", name="交流接触器" if is_zh else "Contactor", spec="25A 230VAC", qty=1, unit="ea"),
            BomItem(item_no=3, tag="M1", name="三相异步电机" if is_zh else "3-Phase Motor", spec="7.5kW 400V", qty=1, unit="ea"),
        ]

    return TaskSpec(
        task_id=task_id,
        domain=domain,
        standard=standard,
        description=f"Starter {standard.value.upper()} {domain.value} drawing task.",
        sheet=SheetConfig(size=sheet_size, orientation=orientation, scale=eff_scale, units="mm"),
        metadata=DrawingMetadata(
            drawing_no=drawing_no or f"CF-{dwg_prefix}-001",
            title=title or default_titles[domain],
            project="CAD-FLOW 示例项目" if is_zh else "CAD-FLOW ENGINEERING PROJECT",
            material=material,
            rev="A",
            revisions=[RevisionEntry(rev="A", description="初版发布" if is_zh else "ISSUED FOR REVIEW")],
        ),
        parameters=params,
        critical_dimensions=crit_dims,
        bom=bom,
    )


def starter_script_for_domain(domain: DrawingDomain) -> str:
    """Return a clean, runnable parametric `drawing.py` starter script for the given domain."""
    if domain == DrawingDomain.MECHANICAL:
        return '''"""Parametric 2D Mechanical Engineering Drawing (GB/T & AS 1100 compatible)."""

from cadflow.cad import CadCanvas, mechanical
from cadflow.models import TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    od = spec.param_float("outer_dia", 120.0)
    bore = spec.param_float("bore_dia", 40.0)
    thk = spec.param_float("thickness", 18.0)
    pcd = spec.param_float("pcd", 90.0)
    n_bolts = int(spec.param_float("bolt_count", 4))
    bolt_d = spec.param_float("bolt_hole_dia", 12.0)

    views, layout = canvas.create_orthographic_views(
        part_width=od, part_height=od, part_depth=thk, scale=spec.sheet.scale_ratio, include_top=False, include_side=True
    )

    front = views["front"]
    front.circle((0, 0), od / 2.0, layer="outline", centerlines=True)
    front.circle((0, 0), bore / 2.0, layer="outline")
    mechanical.bolt_circle(front, (0, 0), pcd=pcd, count=n_bolts, hole_dia=bolt_d, start_angle_deg=45.0)
    front.dim_diameter((0, 0), od / 2.0, angle_deg=135.0, leader_mm=10.0, dim_id="OD")
    front.dim_diameter((0, 0), bore / 2.0, angle_deg=-45.0, leader_mm=16.0, dim_id="BORE", tolerance="H7")
    front.dim_diameter((0, 0), pcd / 2.0, angle_deg=25.0, leader_mm=12.0, dim_id="PCD")
    front.view_title()

    side = views[layout.side_name]
    side.rect(-thk / 2.0, -od / 2.0, thk, od, layer="outline")
    side.line((-thk / 2.0, bore / 2.0), (thk / 2.0, bore / 2.0), layer="hidden")
    side.line((-thk / 2.0, -bore / 2.0), (thk / 2.0, -bore / 2.0), layer="hidden")
    side.centerline((-thk / 2.0, 0.0), (thk / 2.0, 0.0))
    side.dim_linear((-thk / 2.0, od / 2.0), (thk / 2.0, od / 2.0), offset_mm=12.0, dim_id="THK")
    side.view_title()

    canvas.add_notes_block()
    return canvas
'''

    if domain == DrawingDomain.ARCHITECTURAL:
        return '''"""Parametric 2D Architectural / Equipment Room Layout Drawing."""

from cadflow.cad import CadCanvas, architectural, fit_single_view_origin
from cadflow.models import BBox2D, TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    rw = spec.param_float("room_width", 9000.0)
    rd = spec.param_float("room_depth", 6000.0)
    wt = spec.param_float("wall_thickness", 240.0)

    origin = fit_single_view_origin(
        canvas.sheet_geom, BBox2D(xmin=0, ymin=0, xmax=rw, ymax=rd), spec.sheet.scale_ratio, reserve_right_mm=45.0, reserve_bottom_mm=30.0
    )
    plan = canvas.add_view("plan", origin=origin, scale=spec.sheet.scale_ratio, title="平面布置图" if canvas.standard.language == "zh" else "FLOOR PLAN")

    architectural.structural_grid(plan, [("1", 0.0), ("2", rw / 2.0), ("3", rw)], [("A", 0.0), ("B", rd)])
    architectural.wall_segment(plan, (0, 0), (rw * 0.38, 0), thickness=wt)
    architectural.wall_segment(plan, (rw * 0.38 + 1200, 0), (rw, 0), thickness=wt)
    architectural.wall_segment(plan, (0, rd), (rw, rd), thickness=wt)
    architectural.wall_segment(plan, (0, 0), (0, rd), thickness=wt)
    architectural.wall_segment(plan, (rw, 0), (rw, rd), thickness=wt)
    architectural.door_swing(plan, (rw * 0.38, 0), width=1200.0, wall_angle_deg=0.0, open_side=1, label="D1")
    architectural.equipment_footprint(plan, (rw * 0.5, rd * 0.55), width=1800.0, depth=1000.0, tag="EQ-01", clearance=600.0)
    architectural.north_arrow(canvas, (canvas.sheet_geom.inner_box.xmin + 18.0, canvas.sheet_geom.inner_box.ymax - 22.0))

    canvas.add_bom_table()
    canvas.add_notes_block()
    return canvas
'''

    if domain == DrawingDomain.PID:
        return '''"""Parametric 2D Piping & Instrumentation Diagram (P&ID)."""

from cadflow.cad import CadCanvas, pid
from cadflow.models import TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    ib = canvas.sheet_geom.inner_box
    vp = canvas.add_view("pid", origin=(ib.xmin + 20.0, ib.ymin + 78.0), scale=1.0, title="P&ID")

    pid.vessel_vertical(vp, (40, 80), width=32, height=62, tag="TK-101", title="BUFFER TANK")
    pid.centrifugal_pump(vp, (145, 55), radius=10, tag="P-101", title="TRANSFER PUMP")
    pid.process_pipe(vp, [(56, 55), (135, 55)], line_tag='100-PW-101', arrows=True)
    pid.valve_gate(vp, (95, 55), size=10, tag="XV-101")
    pid.process_pipe(vp, [(157, 65), (157, 105), (245, 105)], line_tag='80-PW-102', tag_segment=1, arrows=True)
    pid.valve_check(vp, (188, 105), size=10, tag="CV-101")
    pid.instrument_bubble(vp, (157, 130), "PI", "101", mounted="field", connect_to=(157, 105))

    canvas.add_bom_table()
    canvas.add_notes_block()
    return canvas
'''

    return '''"""Parametric 2D Electrical Motor Control Schematic."""

from cadflow.cad import CadCanvas, electrical
from cadflow.models import TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    ib = canvas.sheet_geom.inner_box
    vp = canvas.add_view("schematic", origin=(ib.xmin + 24.0, ib.ymin + 68.0), scale=1.0, title="SCHEMATIC")

    rails = electrical.power_rails(vp, 0, 210, y_top=150, spacing=9.0)
    cx = 55.0
    pitch = 14.0
    for dx, rail in [(-pitch, "L1"), (0.0, "L2"), (pitch, "L3")]:
        x = cx + dx
        electrical.wire_junction(vp, (x, rails[rail]), layer="elec_power")
        vp.line((x, rails[rail]), (x, 106), layer="elec_power")
        vp.line((x, 94), (x, 73), layer="elec_power")
        vp.line((x, 63), (x, 38), layer="elec_power")

    electrical.circuit_breaker_3p(vp, cx, 100, pitch=pitch, tag="QF1", spec_text="32A")
    electrical.contactor_3p(vp, cx, 68, pitch=pitch, tag="KM1")
    electrical.motor_3ph(vp, (cx, 25), radius=13.0, tag="M1", spec_text="7.5kW 400V")

    canvas.add_bom_table()
    canvas.add_notes_block()
    return canvas
'''
