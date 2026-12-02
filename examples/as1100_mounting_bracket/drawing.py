"""Australian Standard AS 1100.201 Mechanical Drawing: L-Type Stiffened Mounting Bracket (Third-Angle Projection)."""

from __future__ import annotations

from cadflow.cad import CadCanvas, mechanical
from cadflow.models import TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)

    L = spec.param_float("base_len", 110.0)
    W = spec.param_float("width", 76.0)
    H = spec.param_float("height", 82.0)
    t = spec.param_float("plate_thk", 14.0)
    rib_t = spec.param_float("rib_thk", 10.0)
    bore_d = spec.param_float("bore_dia", 28.0)
    bore_h = spec.param_float("bore_height", 52.0)
    slot_len = spec.param_float("slot_len", 22.0)
    slot_w = spec.param_float("slot_w", 11.0)
    slot_pitch = spec.param_float("slot_pitch", 46.0)
    chamf = 10.0

    # AS 1100.201 THIRD-ANGLE PROJECTION:
    # - TOP VIEW directly ABOVE FRONT VIEW (aligned on X)
    # - RIGHT VIEW directly RIGHT OF FRONT VIEW (aligned on Y)
    # Carefully placed so RIGHT VIEW clears the AS 1100 Revision Table + Title Block cleanly!
    ib = canvas.sheet_geom.inner_box
    rb = canvas.sheet_geom.revision_table_box
    blocked_top = rb.ymax if rb else canvas.sheet_geom.title_block_box.ymax
    scale = spec.sheet.scale_ratio

    # Use bottom-left of each part view as local (0, 0) for ultra-clean orthographic alignment
    front_x = ib.xmin + 32.0
    front_y = blocked_top + 20.0  # Safely above AS 1100 revision table (ymax=79 -> front_y=99)
    top_y = front_y + H * scale + 28.0
    right_x = front_x + L * scale + 50.0

    front = canvas.add_view("front", origin=(front_x, front_y), scale=scale, title="FRONT VIEW")
    top = canvas.add_view("top", origin=(front_x, top_y), scale=scale, title="TOP VIEW")
    right = canvas.add_view("right", origin=(right_x, front_y), scale=scale, title="RIGHT VIEW")

    slot_x_center = t + (L - t) * 0.56
    rib_x_end = L - 12.0
    rib_y_top = H - 12.0

    # =====================================================================
    # FRONT VIEW (L-profile + triangular stiffener rib + hidden bore & slots)
    # =====================================================================
    l_profile = [
        (0.0, 0.0),
        (L, 0.0),
        (L, t),
        (t, t),
        (t, H),
        (0.0, H),
    ]
    front.polyline(l_profile, closed=True, layer="outline", check_closed=True, profile_name="bracket_l_profile")

    # Triangular central stiffener gusset rib
    front.line((t, rib_y_top), (rib_x_end, t), layer="outline")

    # Hidden shaft bore through upright plate
    front.line((0.0, bore_h + bore_d / 2.0), (t, bore_h + bore_d / 2.0), layer="hidden")
    front.line((0.0, bore_h - bore_d / 2.0), (t, bore_h - bore_d / 2.0), layer="hidden")
    front.centerline((0.0, bore_h), (t, bore_h), extend_mm=3.5)

    # Hidden base mounting slots projected onto base plate
    front.line((slot_x_center - slot_len / 2.0, 0.0), (slot_x_center - slot_len / 2.0, t), layer="hidden")
    front.line((slot_x_center + slot_len / 2.0, 0.0), (slot_x_center + slot_len / 2.0, t), layer="hidden")
    front.centerline((slot_x_center, 0.0), (slot_x_center, t), extend_mm=2.5)

    # Front dimensions + Datum A (base bottom) + Perpendicularity GD&T on upright face
    front.dim_linear((0.0, 0.0), (L, 0.0), offset_mm=-17.0, axis="horizontal", dim_id="BASE_LEN")
    front.dim_linear((0.0, 0.0), (0.0, H), offset_mm=-13.0, axis="vertical", dim_id="HEIGHT")
    front.dim_linear((L, 0.0), (L, t), offset_mm=9.0, axis="vertical", dim_id="PLATE_THK")
    front.datum((L * 0.22, 0.0), direction="down", label="A")
    front.gdt_frame(
        target=(0.0, H - 8.0),
        elbow=(t + 22.0, H + 6.0),
        symbol="perpendicularity",
        tolerance="0.05",
        datums=("A",),
    )
    front.roughness((L * 0.72, 0.0), ra_value="Ra 3.2", side="bottom")
    front.view_title(offset_mm=14.0)

    # =====================================================================
    # TOP VIEW (Directly ABOVE Front View — Third-Angle!)
    # X: [0..L], Y: [0..W]
    # =====================================================================
    top.rect(0.0, 0.0, L, W, layer="outline", check_closed=True)
    # Upright flange back step line at X = t
    top.line((t, 0.0), (t, W), layer="outline")
    # Chamfer projection lines on upright top corners
    top.line((0.0, chamf), (t, chamf), layer="outline")
    top.line((0.0, W - chamf), (t, W - chamf), layer="outline")
    # Central gusset rib visible top thickness
    top.rect(t, W / 2.0 - rib_t / 2.0, rib_x_end - t, rib_t, layer="outline", check_closed=True)
    # Centerline along symmetry axis Y = W / 2
    top.centerline((0.0, W / 2.0), (L, W / 2.0), extend_mm=4.5)

    # Hidden shaft bore in upright flange
    top.line((0.0, W / 2.0 - bore_d / 2.0), (t, W / 2.0 - bore_d / 2.0), layer="hidden")
    top.line((0.0, W / 2.0 + bore_d / 2.0), (t, W / 2.0 + bore_d / 2.0), layer="hidden")

    # Two oblong mounting slots on base plate
    s1_y = W / 2.0 - slot_pitch / 2.0
    s2_y = W / 2.0 + slot_pitch / 2.0
    mechanical.slot_feature(top, (slot_x_center, s1_y), length=slot_len, width=slot_w, angle_deg=0.0)
    mechanical.slot_feature(top, (slot_x_center, s2_y), length=slot_len, width=slot_w, angle_deg=0.0)

    # Top view dimensions
    top.dim_linear((0.0, 0.0), (0.0, W), offset_mm=-13.0, axis="vertical", dim_id="WIDTH")
    top.dim_linear((L, s1_y), (L, s2_y), offset_mm=11.0, axis="vertical", dim_id="SLOT_PITCH")
    top.dim_linear((0.0, W), (t, W), offset_mm=8.0, axis="horizontal", dim_id="UPRIGHT_THK")
    top.leader(
        target=(slot_x_center + slot_len * 0.35, s2_y + slot_w / 2.0),
        elbow=(L + 8.0, W + 4.0),
        text=f"2x SLOT {int(slot_len)}x{int(slot_w)}",
    )
    top.view_title(offset_mm=6.0, position="top")

    # =====================================================================
    # RIGHT VIEW (Directly RIGHT of Front View — Third-Angle!)
    # X: [0..W], Y: [0..H]
    # =====================================================================
    upright_pts = [
        (0.0, 0.0),
        (W, 0.0),
        (W, H - chamf),
        (W - chamf, H),
        (chamf, H),
        (0.0, H - chamf),
    ]
    right.polyline(upright_pts, closed=True, layer="outline", check_closed=True, profile_name="upright_face")
    # Base plate top step line
    right.line((0.0, t), (W, t), layer="outline")
    # Central triangular rib front projection
    right.rect(W / 2.0 - rib_t / 2.0, t, rib_t, rib_y_top - t, layer="outline", check_closed=True)
    # Central shaft mounting bore
    right.circle((W / 2.0, bore_h), bore_d / 2.0, layer="outline", centerlines=True, cl_extend_mm=4.0)
    # Symmetry axis
    right.centerline((W / 2.0, 0.0), (W / 2.0, H), extend_mm=4.5)

    # Hidden base mounting slots in right view
    for sy in (s1_y, s2_y):
        right.line((sy - slot_w / 2.0, 0.0), (sy - slot_w / 2.0, t), layer="hidden")
        right.line((sy + slot_w / 2.0, 0.0), (sy + slot_w / 2.0, t), layer="hidden")

    # Right view dimensions
    right.dim_linear((W, 0.0), (W, bore_h), offset_mm=13.0, axis="vertical", dim_id="BORE_H")
    right.dim_diameter((W / 2.0, bore_h), bore_d / 2.0, angle_deg=18.0, leader_mm=26.0, dim_id="BORE_DIA", tolerance="H7")
    right.dim_linear((W / 2.0 - rib_t / 2.0, rib_y_top), (W / 2.0 + rib_t / 2.0, rib_y_top), offset_mm=18.0, axis="horizontal", dim_id="RIB_THK")
    right.leader(
        target=(W - chamf / 2.0, H - chamf / 2.0),
        elbow=(W + 10.0, H + 5.0),
        text=f"2x C{int(chamf)}",
    )
    right.view_title(offset_mm=10.0)

    # General notes cleanly placed bottom-left (strictly clear of AS 1100 title block & revision table!)
    canvas.add_notes_block(origin=(ib.xmin + 6.0, ib.ymin + 36.0))
    return canvas
