"""GB/T 机械零件工程图示例：法兰轴承座（第一角画法：主视图半剖 + 左视图 6 孔阵与键槽）。"""

from __future__ import annotations

from cadflow.cad import CadCanvas, mechanical
from cadflow.models import TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)

    flange_od = spec.param_float("flange_od", 140.0)
    hub_od = spec.param_float("hub_od", 78.0)
    bore_dia = spec.param_float("bore_dia", 40.0)
    step_bore = spec.param_float("step_bore_dia", 52.0)
    flange_thk = spec.param_float("flange_thk", 16.0)
    total_len = spec.param_float("total_len", 62.0)
    step_depth = spec.param_float("step_depth", 18.0)
    pcd = spec.param_float("pcd", 112.0)
    bolt_count = int(spec.param_float("bolt_count", 6))
    bolt_d = spec.param_float("bolt_hole_dia", 11.0)
    key_w = spec.param_float("key_width", 12.0)
    key_d = spec.param_float("key_depth", 3.3)

    # First-Angle Projection (GB/T): Front view (half-section) on LEFT, Left view (circular face) on RIGHT.
    # Place cleanly in upper-middle drawing zone above title block & technical notes.
    ib = canvas.sheet_geom.inner_box
    scale = spec.sheet.scale_ratio

    front_origin = (ib.xmin + 72.0, ib.ymax - 115.0)
    left_origin = (ib.xmin + 260.0, front_origin[1])

    front = canvas.add_view("front", origin=front_origin, scale=scale, title="主视图（半剖）")
    left = canvas.add_view("left", origin=left_origin, scale=scale, title="左视图")

    # =====================================================================
    # FRONT VIEW (Half-Section: Upper half = Section A-A, Lower half = Exterior)
    # X = 0 at flange left face -> X = total_len at hub right end; Y = 0 on symmetry axis
    # =====================================================================
    rf = flange_od / 2.0
    rh = hub_od / 2.0
    rb = bore_dia / 2.0
    rs = step_bore / 2.0
    rpcd = pcd / 2.0
    r_bolt = bolt_d / 2.0
    chamf = 2.0

    # Horizontal symmetry axis
    front.centerline((0.0, 0.0), (total_len, 0.0), extend_mm=6.0)

    # --- UPPER HALF: SECTIONAL CUT (Y >= 0) ---
    # Upper solid flange wall ABOVE the top bolt hole (y from rpcd + r_bolt to rf)
    upper_flange_outer = [
        (0.0, rpcd + r_bolt),
        (0.0, rf - chamf),
        (chamf, rf),
        (flange_thk - chamf, rf),
        (flange_thk, rf - chamf),
        (flange_thk, rpcd + r_bolt),
    ]
    front.polyline(upper_flange_outer, closed=True, layer="outline", check_closed=True, profile_name="upper_flange_ring")
    front.hatch_polygon(upper_flange_outer, angle_deg=45.0, spacing_mm=2.4)

    # Upper main body wall BETWEEN bore/step-bore and top bolt hole
    upper_body_sec = [
        (0.0, rs),
        (0.0, rpcd - r_bolt),
        (flange_thk, rpcd - r_bolt),
        (flange_thk, rh),
        (total_len - chamf, rh),
        (total_len, rh - chamf),
        (total_len, rb),
        (step_depth, rb),
        (step_depth, rs),
    ]
    front.polyline(upper_body_sec, closed=True, layer="outline", check_closed=True, profile_name="upper_body_section")
    front.hatch_polygon(upper_body_sec, angle_deg=45.0, spacing_mm=2.4)

    # Top bolt hole bore lines & centerline in upper section
    front.line((0.0, rpcd + r_bolt), (flange_thk, rpcd + r_bolt), layer="outline")
    front.line((0.0, rpcd - r_bolt), (flange_thk, rpcd - r_bolt), layer="outline")
    front.centerline((0.0, rpcd), (flange_thk, rpcd), extend_mm=3.5)

    # Bore internal horizontal edges in upper half
    front.line((0.0, rs), (step_depth, rs), layer="outline")
    front.line((step_depth, rb), (total_len, rb), layer="outline")
    # Keyway back line visible in upper half-section at y = rb + key_d
    front.line((step_depth, rb + key_d), (total_len, rb + key_d), layer="outline")

    # --- LOWER HALF: EXTERIOR ELEVATION (Y <= 0) ---
    lower_outline = [
        (0.0, 0.0),
        (0.0, -(rf - chamf)),
        (chamf, -rf),
        (flange_thk - chamf, -rf),
        (flange_thk, -(rf - chamf)),
        (flange_thk, -rh),
        (total_len - chamf, -rh),
        (total_len, -(rh - chamf)),
        (total_len, 0.0),
    ]
    front.polyline(lower_outline, closed=False, layer="outline")
    # Flange step shoulder line in lower exterior
    front.line((flange_thk, -rh), (flange_thk, 0.0), layer="outline")
    # Hidden bottom bolt hole indicator on lower exterior
    front.line((0.0, -(rpcd - r_bolt)), (flange_thk, -(rpcd - r_bolt)), layer="hidden")
    front.line((0.0, -(rpcd + r_bolt)), (flange_thk, -(rpcd + r_bolt)), layer="hidden")
    front.centerline((0.0, -rpcd), (flange_thk, -rpcd), extend_mm=3.0)

    # Front View Dimensions (staggered cleanly so ZERO overlaps occur!)
    front.dim_linear((0.0, rf), (flange_thk, rf), offset_mm=12.0, axis="horizontal", dim_id="FLANGE_THK")
    front.dim_linear((0.0, rf), (total_len, rf), offset_mm=24.0, axis="horizontal", dim_id="TOTAL_LEN")
    front.dim_linear((0.0, -rf), (step_depth, -rf), offset_mm=-14.0, axis="horizontal", dim_id="STEP_DEPTH")

    # Vertical diameter dimensions on right & left sides of front view
    front.dim_linear(
        (total_len, -rb), (total_len, rb), offset_mm=14.0, axis="vertical", dim_id="BORE_DIA", prefix="Ø", tolerance="H7"
    )
    front.dim_linear(
        (total_len, -rh), (total_len, rh), offset_mm=28.0, axis="vertical", dim_id="HUB_OD", prefix="Ø", tolerance="h6"
    )
    front.dim_linear(
        (0.0, -rs), (0.0, rs), offset_mm=-14.0, axis="vertical", dim_id="STEP_BORE", prefix="Ø"
    )

    # Datum A on bore centerline + GD&T coaxiality on hub OD + surface roughness
    front.datum((total_len - 10.0, rb), direction="down", label="A")
    front.gdt_frame(
        target=(total_len - 18.0, rh),
        elbow=(total_len - 4.0, rh + 18.0),
        symbol="coaxiality",
        tolerance="0.02",
        datums=("A",),
        diameter=True,
    )
    front.roughness((step_depth + 14.0, rb), ra_value="Ra 1.6", side="bottom")
    front.roughness((total_len - 28.0, rh), ra_value="Ra 3.2", side="top")
    front.view_title(offset_mm=26.0)

    # =====================================================================
    # LEFT VIEW (End View showing flange circle, hub circle, 6-bolt PCD, keyway bore)
    # =====================================================================
    left.circle((0.0, 0.0), rf, layer="outline", centerlines=True, cl_extend_mm=5.0)
    left.circle((0.0, 0.0), rh, layer="outline")
    # Chamfer thin inner ring on hub
    left.circle((0.0, 0.0), rh - chamf, layer="thin")
    # Hidden step bore circle
    left.circle((0.0, 0.0), rs, layer="hidden")
    # Keyway central bore
    mechanical.keyway_bore(left, (0.0, 0.0), bore_dia=bore_dia, key_width=key_w, key_depth=key_d)
    # 6 bolt holes on PCD (starting at 90 deg so top/bottom holes align directly with front view!)
    holes = mechanical.bolt_circle(
        left, (0.0, 0.0), pcd=pcd, count=bolt_count, hole_dia=bolt_d, start_angle_deg=90.0
    )

    # Clean well-spaced radial/diameter callouts on Left View
    left.dim_diameter((0.0, 0.0), rf, angle_deg=146.0, leader_mm=12.0, dim_id="FLANGE_OD")
    left.dim_diameter((0.0, 0.0), rpcd, angle_deg=26.0, leader_mm=22.0, dim_id="PCD")
    left.leader(
        target=(holes[2][0] - bolt_d * 0.35, holes[2][1] - bolt_d * 0.35),
        elbow=(-rf - 8.0, -rpcd * 0.85),
        text=f"{bolt_count}-Ø{int(bolt_d)} 均布",
    )
    left.leader(
        target=(0.0, rb + key_d),
        elbow=(28.0, rf + 10.0),
        text=f"键槽 {int(key_w)}×{key_d}",
    )
    left.view_title(offset_mm=14.0)

    # Technical notes safely placed in bottom-left area (clear of title block!)
    canvas.add_notes_block(origin=(ib.xmin + 8.0, ib.ymin + 36.0))
    return canvas
