"""GB/T 50001 工业泵房设备平面布置图（1:50，轴网、墙体、结构柱、门窗、设备、检修区、标高、指北针、明细表）。"""

from __future__ import annotations

from cadflow.cad import CadCanvas, architectural
from cadflow.models import TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    rw = spec.param_float("room_width", 10800.0)
    rd = spec.param_float("room_depth", 6600.0)
    wt = spec.param_float("wall_thickness", 240.0)

    ib = canvas.sheet_geom.inner_box
    scale = spec.sheet.scale_ratio  # 1:50 -> 0.02

    # Position plan in upper-left/center zone leaving right column for BOM and bottom-right for title block
    plan_ox = ib.xmin + 43.0
    plan_oy = ib.ymin + 96.0
    plan = canvas.add_view("plan", origin=(plan_ox, plan_oy), scale=scale, title="循环水泵房设备平面布置图 1:50")

    # 1. Structural grid (GB/T 50001 axes 1-4 and A-C)
    x_axes = [("1", 0.0), ("2", 3600.0), ("3", 7200.0), ("4", rw)]
    y_axes = [("A", 0.0), ("B", 3300.0), ("C", rd)]
    architectural.structural_grid(plan, x_axes, y_axes, bubble_radius_mm=3.8, ext_mm=7.0, draw_dimensions=True)

    # 2. Exterior masonry walls with door & window openings
    # South wall (y = 0): Double equipment door M1 [1400..3400] and personnel door M2 [8400..9400]
    architectural.wall_segment(plan, (0.0, 0.0), (1400.0, 0.0), thickness=wt)
    architectural.wall_segment(plan, (3400.0, 0.0), (8400.0, 0.0), thickness=wt)
    architectural.wall_segment(plan, (9400.0, 0.0), (rw, 0.0), thickness=wt)
    architectural.door_swing(plan, (1400.0, 0.0), width=2000.0, wall_angle_deg=0.0, open_side=1, double=True, label="M1")
    architectural.door_swing(plan, (8400.0, 0.0), width=1000.0, wall_angle_deg=0.0, open_side=1, double=False, label="M2")

    # North wall (y = rd): Two daylight windows C1 [1800..4200] & C2 [6600..9000]
    architectural.wall_segment(plan, (0.0, rd), (1800.0, rd), thickness=wt)
    architectural.window_opening(plan, (1800.0, rd), (4200.0, rd), wall_thickness=wt, label="C1")
    architectural.wall_segment(plan, (4200.0, rd), (6600.0, rd), thickness=wt)
    architectural.window_opening(plan, (6600.0, rd), (9000.0, rd), wall_thickness=wt, label="C2")
    architectural.wall_segment(plan, (9000.0, rd), (rw, rd), thickness=wt)

    # West wall (x = 0) & East wall (x = rw)
    architectural.wall_segment(plan, (0.0, 0.0), (0.0, rd), thickness=wt)
    architectural.wall_segment(plan, (rw, 0.0), (rw, rd), thickness=wt)

    # 3. Structural columns at grid intersections
    for _, gx in x_axes:
        for _, gy in (y_axes[0], y_axes[-1]):
            architectural.structural_column(plan, (gx, gy), width=400.0, depth=400.0)

    # 4. Plant equipment footprints with 700mm maintenance clearance envelopes
    # Two horizontal centrifugal pumps along north bay
    architectural.equipment_footprint(plan, (2400.0, 4650.0), width=2000.0, depth=1200.0, tag="P-101A", name="主循环泵", clearance=600.0)
    architectural.equipment_footprint(plan, (5800.0, 4650.0), width=2000.0, depth=1200.0, tag="P-101B", name="备用循环泵", clearance=600.0)

    # Cylindrical pressure buffer tank TK-101 (right-north bay)
    plan.circle((9000.0, 4650.0), 800.0, layer="equipment", centerlines=True)
    plan.circle((9000.0, 4650.0), 1250.0, layer="phantom")
    plan.text("TK-101", (9000.0, 4880.0), height_mm=2.9, align="MIDDLE_CENTER", layer="text")
    plan.text("稳压水箱", (9000.0, 4380.0), height_mm=2.5, align="MIDDLE_CENTER", layer="text")

    # Electrical MCC control cabinet along south-east interior wall
    architectural.equipment_footprint(plan, (6200.0, 1250.0), width=2400.0, depth=800.0, tag="MCC-01", name="配电控制柜", clearance=500.0, draw_cross=False)

    # Suction & discharge header piping inside pump room
    plan.line((2400.0, 5250.0), (2400.0, 5950.0), layer="piping")
    plan.line((5800.0, 5250.0), (5800.0, 5950.0), layer="piping")
    plan.line((2400.0, 5950.0), (9000.0, 5950.0), layer="piping")
    plan.line((9000.0, 5950.0), (9000.0, 5450.0), layer="piping")

    # 5. Maintenance aisle callout dimension (1500 mm clear aisle between pump clearance and MCC clearance)
    plan.dim_linear((3950.0, 2150.0), (3950.0, 3650.0), offset_mm=0.0, axis="vertical", dim_id="AISLE_W")
    plan.text("检修主通道", (2650.0, 2850.0), height_mm=3.0, align="MIDDLE_CENTER", layer="text")

    # Floor elevation marker
    architectural.level_marker(plan, (1100.0, 2200.0), elevation_text="±0.000")

    # 6. North arrow, BOM schedule (top-right), and technical notes (bottom-left)
    architectural.north_arrow(canvas, (ib.xmax - 18.0, ib.ymax - 98.0), radius_mm=8.5, view="plan")
    canvas.add_bom_table(top_right=(ib.xmax - 3.0, ib.ymax - 3.0))
    canvas.add_notes_block(origin=(ib.xmin + 8.0, ib.ymin + 30.0))
    return canvas
