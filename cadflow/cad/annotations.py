"""Engineering annotations, dimensions, tolerances, GD&T frames, roughness, and section callouts."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Sequence

from cadflow.models.review import BBox2D

if TYPE_CHECKING:
    from cadflow.cad.canvas import CadCanvas, ViewPort


def draw_filled_arrow(
    canvas: "CadCanvas",
    tip: tuple[float, float],
    direction_rad: float,
    length_mm: float = 3.0,
    width_mm: float = 1.0,
    layer: str = "dim",
    track_content: bool = True,
) -> None:
    """Draw a slender ISO/GB/AS filled CAD arrowhead pointing toward `tip` along `direction_rad`."""
    dx = math.cos(direction_rad)
    dy = math.sin(direction_rad)
    nx = -dy
    ny = dx
    base_x = tip[0] - dx * length_mm
    base_y = tip[1] - dy * length_mm
    half_w = width_mm / 2.0
    p1 = (base_x + nx * half_w, base_y + ny * half_w)
    p2 = (base_x - nx * half_w, base_y - ny * half_w)
    canvas.sheet_solid([tip, p1, p2], layer=layer, track_content=track_content)


def format_dim_value(value: float, decimals: int = 1) -> str:
    """Format a CAD dimension cleanly (drop trailing .0 for whole numbers)."""
    if abs(value - round(value)) < 1e-3:
        return str(int(round(value)))
    s = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    return s


def draw_linear_dimension(
    vp: "ViewPort",
    p1: tuple[float, float],
    p2: tuple[float, float],
    offset_mm: float = 10.0,
    axis: str = "auto",
    dim_id: str = "",
    prefix: str = "",
    suffix: str = "",
    tolerance: str = "",
    text_override: str | None = None,
    text_height_mm: float = 3.2,
    layer: str = "dim",
) -> dict:
    """Draw a standard linear (horizontal, vertical, or aligned) engineering dimension.

    Coordinates `p1`, `p2` are in model mm; `offset_mm` and `text_height_mm` are in sheet mm.
    Positive `offset_mm` offsets above (horizontal) or right (vertical) or left-normal (aligned).
    """
    canvas = vp.canvas
    s1 = vp.to_sheet(p1)
    s2 = vp.to_sheet(p2)

    dx_m = p2[0] - p1[0]
    dy_m = p2[1] - p1[1]

    if axis == "auto":
        if abs(dy_m) < 1e-6:
            axis = "horizontal"
        elif abs(dx_m) < 1e-6:
            axis = "vertical"
        else:
            axis = "aligned"

    if axis == "horizontal":
        measured = abs(dx_m)
        # Ensure left-to-right ordering for consistent text reading
        if s1[0] > s2[0]:
            s1, s2 = s2, s1
        y_base = max(s1[1], s2[1]) if offset_mm >= 0 else min(s1[1], s2[1])
        dim_y = y_base + offset_mm
        d1 = (s1[0], dim_y)
        d2 = (s2[0], dim_y)
        ux, uy = 1.0, 0.0
        nx, ny = 0.0, (1.0 if offset_mm >= 0 else -1.0)
        text_rot = 0.0
    elif axis == "vertical":
        measured = abs(dy_m)
        if s1[1] > s2[1]:
            s1, s2 = s2, s1
        x_base = max(s1[0], s2[0]) if offset_mm >= 0 else min(s1[0], s2[0])
        dim_x = x_base + offset_mm
        d1 = (dim_x, s1[1])
        d2 = (dim_x, s2[1])
        ux, uy = 0.0, 1.0
        nx, ny = (1.0 if offset_mm >= 0 else -1.0), 0.0
        text_rot = 90.0
    else:
        measured = math.hypot(dx_m, dy_m)
        span_s = math.hypot(s2[0] - s1[0], s2[1] - s1[1])
        if span_s < 1e-6:
            return {}
        ux = (s2[0] - s1[0]) / span_s
        uy = (s2[1] - s1[1]) / span_s
        # Keep text readable from bottom/right
        if ux < -1e-6 or (abs(ux) <= 1e-6 and uy < 0):
            s1, s2 = s2, s1
            ux, uy = -ux, -uy
        nx, ny = -uy, ux
        sign = 1.0 if offset_mm >= 0 else -1.0
        d1 = (s1[0] + nx * offset_mm, s1[1] + ny * offset_mm)
        d2 = (s2[0] + nx * offset_mm, s2[1] + ny * offset_mm)
        nx, ny = nx * sign, ny * sign
        text_rot = math.degrees(math.atan2(uy, ux))

    # Extension lines (gap 1.5mm from feature, overshoot 2.0mm past dimension line)
    gap = 1.5
    overshoot = 2.0
    for feat, dp in [(s1, d1), (s2, d2)]:
        vx, vy = dp[0] - feat[0], dp[1] - feat[1]
        dist = math.hypot(vx, vy)
        if dist > gap + 0.5:
            ex, ey = vx / dist, vy / dist
            ext_start = (feat[0] + ex * gap, feat[1] + ey * gap)
            ext_end = (dp[0] + ex * overshoot, dp[1] + ey * overshoot)
            canvas.sheet_line(ext_start, ext_end, layer=layer, view=vp.name)

    # Dimension text
    label = text_override if text_override is not None else f"{prefix}{format_dim_value(measured)}{suffix}"
    if tolerance:
        label = f"{label} {tolerance}".strip()

    span = math.hypot(d2[0] - d1[0], d2[1] - d1[1])
    arrow_len = 2.8
    est_text_w = max(len(label) * text_height_mm * 0.62, 5.0)
    angle_u = math.atan2(uy, ux)

    if span >= est_text_w + 2.0 * arrow_len + 2.5:
        # Standard internal arrows
        canvas.sheet_line(d1, d2, layer=layer, view=vp.name)
        draw_filled_arrow(canvas, d1, angle_u + math.pi, length_mm=arrow_len, width_mm=0.95, layer=layer)
        draw_filled_arrow(canvas, d2, angle_u, length_mm=arrow_len, width_mm=0.95, layer=layer)
    else:
        # External arrows pointing inward for small spans
        ext_tail = arrow_len + 3.0
        p_out1 = (d1[0] - ux * ext_tail, d1[1] - uy * ext_tail)
        p_out2 = (d2[0] + ux * ext_tail, d2[1] + uy * ext_tail)
        canvas.sheet_line(p_out1, p_out2, layer=layer, view=vp.name)
        draw_filled_arrow(canvas, d1, angle_u, length_mm=arrow_len, width_mm=0.95, layer=layer)
        draw_filled_arrow(canvas, d2, angle_u + math.pi, length_mm=arrow_len, width_mm=0.95, layer=layer)

    # Place text cleanly above dimension line (or to the left of vertical dimension line per GB/AS)
    mid_x = (d1[0] + d2[0]) / 2.0
    mid_y = (d1[1] + d2[1]) / 2.0
    text_offset = text_height_mm * 0.65 + 0.6
    if axis == "vertical":
        tx = mid_x - text_offset
        ty = mid_y
    else:
        # Normal pointing "up" relative to text reading direction
        up_nx, up_ny = -uy, ux
        tx = mid_x + up_nx * text_offset
        ty = mid_y + up_ny * text_offset

    tb = canvas.sheet_text(
        label,
        (tx, ty),
        height=text_height_mm,
        rotation=text_rot,
        align="MIDDLE_CENTER",
        layer=layer,
        view=vp.name,
    )

    rec = {
        "dim_id": dim_id or f"DIM_{len(canvas.dim_records) + 1}",
        "kind": f"linear_{axis}",
        "value": round(measured, 4),
        "text": label,
        "view": vp.name,
        "bbox": tb.model_dump() if tb else None,
    }
    canvas.dim_records.append(rec)
    return rec


def draw_radial_or_diameter_dimension(
    vp: "ViewPort",
    center: tuple[float, float],
    radius: float,
    is_diameter: bool = True,
    angle_deg: float = 45.0,
    leader_mm: float = 10.0,
    dim_id: str = "",
    prefix: str | None = None,
    suffix: str = "",
    tolerance: str = "",
    text_override: str | None = None,
    text_height_mm: float = 3.2,
    layer: str = "dim",
) -> dict:
    """Draw a standard diameter (Ø) or radius (R) leader dimension with horizontal shoulder."""
    canvas = vp.canvas
    sc = vp.to_sheet(center)
    sr = radius * vp.scale
    rad = math.radians(angle_deg)
    ux, uy = math.cos(rad), math.sin(rad)

    rim = (sc[0] + ux * sr, sc[1] + uy * sr)
    elbow = (rim[0] + ux * leader_mm, rim[1] + uy * leader_mm)

    measured = 2.0 * radius if is_diameter else radius
    pfx = prefix if prefix is not None else ("Ø" if is_diameter else "R")
    label = text_override if text_override is not None else f"{pfx}{format_dim_value(measured)}{suffix}"
    if tolerance:
        label = f"{label} {tolerance}".strip()

    # Horizontal landing shoulder
    dir_h = 1.0 if ux >= 0 else -1.0
    shoulder_len = max(len(label) * text_height_mm * 0.65 + 3.0, 12.0)
    shoulder_end = (elbow[0] + dir_h * shoulder_len, elbow[1])

    if is_diameter:
        opp_rim = (sc[0] - ux * sr, sc[1] - uy * sr)
        if sr >= 5.0:
            # Draw line across diameter with both arrows touching circle inside
            canvas.sheet_line(opp_rim, elbow, layer=layer, view=vp.name)
            draw_filled_arrow(canvas, rim, rad, length_mm=2.8, width_mm=0.95, layer=layer)
            draw_filled_arrow(canvas, opp_rim, rad + math.pi, length_mm=2.8, width_mm=0.95, layer=layer)
        else:
            # Small circle: arrow points from outside to rim
            canvas.sheet_line(rim, elbow, layer=layer, view=vp.name)
            draw_filled_arrow(canvas, rim, rad + math.pi, length_mm=2.6, width_mm=0.9, layer=layer)
    else:
        # Radius: from center (or outside if small) to rim + leader
        if sr >= 4.0:
            canvas.sheet_line(sc, elbow, layer=layer, view=vp.name)
            draw_filled_arrow(canvas, rim, rad, length_mm=2.8, width_mm=0.95, layer=layer)
        else:
            canvas.sheet_line(rim, elbow, layer=layer, view=vp.name)
            draw_filled_arrow(canvas, rim, rad + math.pi, length_mm=2.6, width_mm=0.9, layer=layer)

    canvas.sheet_line(elbow, shoulder_end, layer=layer, view=vp.name)

    tx = (elbow[0] + shoulder_end[0]) / 2.0
    ty = elbow[1] + text_height_mm * 0.62 + 0.6
    tb = canvas.sheet_text(
        label,
        (tx, ty),
        height=text_height_mm,
        align="MIDDLE_CENTER",
        layer=layer,
        view=vp.name,
    )

    rec = {
        "dim_id": dim_id or f"DIM_{len(canvas.dim_records) + 1}",
        "kind": "diameter" if is_diameter else "radius",
        "value": round(measured, 4),
        "text": label,
        "view": vp.name,
        "bbox": tb.model_dump() if tb else None,
    }
    canvas.dim_records.append(rec)
    return rec


def draw_leader(
    vp: "ViewPort",
    target: tuple[float, float],
    elbow: tuple[float, float],
    text: str,
    arrow: bool = True,
    text_height_mm: float = 3.0,
    layer: str = "dim",
) -> BBox2D | None:
    """Draw a leader callout from model `target` to model `elbow` with horizontal landing shoulder."""
    canvas = vp.canvas
    st = vp.to_sheet(target)
    se = vp.to_sheet(elbow)

    dx, dy = st[0] - se[0], st[1] - se[1]
    angle = math.atan2(dy, dx)
    canvas.sheet_line(st, se, layer=layer, view=vp.name)
    if arrow and math.hypot(dx, dy) > 1e-4:
        draw_filled_arrow(canvas, st, angle, length_mm=2.6, width_mm=0.9, layer=layer)

    dir_h = 1.0 if se[0] >= st[0] else -1.0
    lines = text.split("\n")
    max_chars = max(len(ln) for ln in lines)
    # Account for CJK characters being ~1.0x height wide
    est_w = sum(1.05 if ord(ch) > 127 else 0.62 for ch in max(lines, key=len)) * text_height_mm
    shoulder_len = max(est_w + 3.0, 12.0)
    shoulder_end = (se[0] + dir_h * shoulder_len, se[1])
    canvas.sheet_line(se, shoulder_end, layer=layer, view=vp.name)

    tx = (se[0] + shoulder_end[0]) / 2.0
    last_tb: BBox2D | None = None
    for idx, ln in enumerate(reversed(lines)):
        ty = se[1] + (text_height_mm * 0.62 + 0.6) + idx * (text_height_mm * 1.35)
        last_tb = canvas.sheet_text(
            ln,
            (tx, ty),
            height=text_height_mm,
            align="MIDDLE_CENTER",
            layer=layer,
            view=vp.name,
        )
    return last_tb


def _draw_gdt_glyph(
    canvas: "CadCanvas",
    symbol: str,
    cx: float,
    cy: float,
    box_h: float,
    layer: str,
    view: str,
) -> None:
    """Draw GD&T geometric characteristic symbol as crisp vector lines (font-independent!)."""
    r = box_h * 0.28
    sym = symbol.lower().strip()
    if sym in {"concentricity", "coaxiality", "◎"}:
        canvas.sheet_circle((cx, cy), r, layer=layer, view=view)
        canvas.sheet_circle((cx, cy), r * 0.5, layer=layer, view=view)
    elif sym in {"perpendicularity", "⊥"}:
        canvas.sheet_line((cx - r, cy - r * 0.8), (cx + r, cy - r * 0.8), layer=layer, view=view)
        canvas.sheet_line((cx, cy - r * 0.8), (cx, cy + r * 0.9), layer=layer, view=view)
    elif sym in {"parallelism", "∥"}:
        canvas.sheet_line((cx - r * 0.7, cy - r * 0.8), (cx - r * 0.1, cy + r * 0.8), layer=layer, view=view)
        canvas.sheet_line((cx + r * 0.1, cy - r * 0.8), (cx + r * 0.7, cy + r * 0.8), layer=layer, view=view)
    elif sym in {"position", "⌖"}:
        canvas.sheet_circle((cx, cy), r * 0.75, layer=layer, view=view)
        canvas.sheet_line((cx - r * 1.15, cy), (cx + r * 1.15, cy), layer=layer, view=view)
        canvas.sheet_line((cx, cy - r * 1.15), (cx, cy + r * 1.15), layer=layer, view=view)
    elif sym in {"roundness", "circularity", "○"}:
        canvas.sheet_circle((cx, cy), r * 0.9, layer=layer, view=view)
    elif sym in {"flatness", "⏥"}:
        pts = [
            (cx - r * 1.0, cy - r * 0.5),
            (cx + r * 0.5, cy - r * 0.5),
            (cx + r * 1.0, cy + r * 0.5),
            (cx - r * 0.5, cy + r * 0.5),
        ]
        canvas.sheet_polyline(pts, closed=True, layer=layer, view=view)
    elif sym in {"runout", "↗"}:
        canvas.sheet_line((cx - r * 0.7, cy - r * 0.7), (cx + r * 0.7, cy + r * 0.7), layer=layer, view=view)
        draw_filled_arrow(canvas, (cx + r * 0.7, cy + r * 0.7), math.pi / 4.0, length_mm=r * 0.9, width_mm=r * 0.45, layer=layer)
    else:
        canvas.sheet_text(symbol[:2], (cx, cy), height=box_h * 0.55, align="MIDDLE_CENTER", layer=layer, view=view)


def draw_gdt_frame(
    vp: "ViewPort",
    target: tuple[float, float],
    elbow: tuple[float, float],
    symbol: str,
    tolerance: str,
    datums: Sequence[str] = (),
    diameter: bool = False,
    box_h: float = 6.0,
    layer: str = "dim",
) -> None:
    """Draw a GB/T 1182 / AS 1100.201 GD&T feature control frame with leader arrow."""
    canvas = vp.canvas
    st = vp.to_sheet(target)
    se = vp.to_sheet(elbow)

    # Leader from elbow to target
    angle = math.atan2(st[1] - se[1], st[0] - se[0])
    canvas.sheet_line(se, st, layer=layer, view=vp.name)
    draw_filled_arrow(canvas, st, angle, length_mm=2.6, width_mm=0.9, layer=layer)

    tol_str = f"Ø{tolerance}" if (diameter and not tolerance.startswith("Ø")) else tolerance
    tol_w = max(len(tol_str) * (box_h * 0.42) + 3.0, 11.0)
    sym_w = box_h * 1.15
    datum_w = box_h * 1.0
    total_w = sym_w + tol_w + len(datums) * datum_w

    # Place frame to right or left of elbow
    if se[0] >= st[0]:
        x0 = se[0]
    else:
        x0 = se[0] - total_w
    y0 = se[1] - box_h / 2.0

    canvas.sheet_rect(x0, y0, x0 + total_w, y0 + box_h, layer=layer, view=vp.name)

    # Symbol cell
    _draw_gdt_glyph(canvas, symbol, x0 + sym_w / 2.0, se[1], box_h, layer=layer, view=vp.name)
    cx = x0 + sym_w
    canvas.sheet_line((cx, y0), (cx, y0 + box_h), layer=layer, view=vp.name)

    # Tolerance cell
    canvas.sheet_text(tol_str, (cx + tol_w / 2.0, se[1]), height=box_h * 0.48, align="MIDDLE_CENTER", layer=layer, view=vp.name)
    cx += tol_w

    # Datum cells
    for d in datums:
        canvas.sheet_line((cx, y0), (cx, y0 + box_h), layer=layer, view=vp.name)
        canvas.sheet_text(d, (cx + datum_w / 2.0, se[1]), height=box_h * 0.48, align="MIDDLE_CENTER", layer=layer, view=vp.name)
        cx += datum_w


def draw_datum_triangle(
    vp: "ViewPort",
    point: tuple[float, float],
    direction: str = "down",
    label: str = "A",
    stem_mm: float = 6.5,
    box_mm: float = 5.5,
    layer: str = "dim",
) -> None:
    """Draw a standard datum feature symbol (filled triangle + stem + boxed letter)."""
    canvas = vp.canvas
    sp = vp.to_sheet(point)
    dirs = {"down": (0.0, -1.0), "up": (0.0, 1.0), "left": (-1.0, 0.0), "right": (1.0, 0.0)}
    dx, dy = dirs.get(direction, (0.0, -1.0))
    nx, ny = -dy, dx

    tri_h = 2.4
    tri_w = 3.2
    # Base of triangle lies on feature, apex points along stem
    p_left = (sp[0] + nx * tri_w / 2.0, sp[1] + ny * tri_w / 2.0)
    p_right = (sp[0] - nx * tri_w / 2.0, sp[1] - ny * tri_w / 2.0)
    p_apex = (sp[0] + dx * tri_h, sp[1] + dy * tri_h)
    canvas.sheet_solid([p_left, p_right, p_apex], layer=layer, view=vp.name)

    stem_end = (sp[0] + dx * stem_mm, sp[1] + dy * stem_mm)
    canvas.sheet_line(p_apex, stem_end, layer=layer, view=vp.name)

    bcx = stem_end[0] + dx * (box_mm / 2.0)
    bcy = stem_end[1] + dy * (box_mm / 2.0)
    canvas.sheet_rect(bcx - box_mm / 2.0, bcy - box_mm / 2.0, bcx + box_mm / 2.0, bcy + box_mm / 2.0, layer=layer, view=vp.name)
    canvas.sheet_text(label, (bcx, bcy), height=box_mm * 0.55, align="MIDDLE_CENTER", layer=layer, view=vp.name)


def draw_surface_roughness(
    vp: "ViewPort",
    point: tuple[float, float],
    ra_value: str = "Ra 1.6",
    side: str = "top",
    machined: bool = True,
    size_mm: float = 4.0,
    layer: str = "dim",
) -> None:
    """Draw GB/T 131 / ISO 1302 / AS 1100 surface texture (roughness) symbol touching `point`."""
    canvas = vp.canvas
    sp = vp.to_sheet(point)
    # Default upright checkmark sitting on top of a horizontal surface
    rot = {"top": 0.0, "bottom": 180.0, "right": -90.0, "left": 90.0}.get(side, 0.0)
    rad = math.radians(rot)
    c, s = math.cos(rad), math.sin(rad)

    def xform(lx: float, ly: float) -> tuple[float, float]:
        return (sp[0] + lx * c - ly * s, sp[1] + lx * s + ly * c)

    # 60-degree V: short left leg (size_mm), long right leg (2*size_mm)
    short_l = size_mm
    long_l = size_mm * 1.9
    p_apex = xform(0.0, 0.0)
    p_left = xform(-short_l * 0.5, short_l * 0.866)
    p_right = xform(long_l * 0.5, long_l * 0.866)
    p_bar = xform(short_l * 0.5, short_l * 0.866)

    canvas.sheet_line(p_left, p_apex, layer=layer, view=vp.name)
    canvas.sheet_line(p_apex, p_right, layer=layer, view=vp.name)
    if machined:
        canvas.sheet_line(p_left, p_bar, layer=layer, view=vp.name)

    # Horizontal shelf extending right from top of long leg for Ra value
    shelf_len = max(len(ra_value) * 1.9, 9.0)
    shelf_dir = 1.0 if side != "left" else -1.0
    p_shelf_end = (p_right[0] + shelf_dir * shelf_len, p_right[1])
    canvas.sheet_line(p_right, p_shelf_end, layer=layer, view=vp.name)

    tx = (p_right[0] + p_shelf_end[0]) / 2.0
    ty = p_right[1] + 2.0
    canvas.sheet_text(ra_value, (tx, ty), height=2.6, align="MIDDLE_CENTER", layer=layer, view=vp.name)


def draw_section_cut_line(
    vp: "ViewPort",
    p1: tuple[float, float],
    p2: tuple[float, float],
    label: str = "A",
    arrow_side: str = "right",
    layer_line: str = "center",
    layer_thick: str = "outline",
) -> None:
    """Draw a standard cutting plane line (A-A) with thick end bars, viewing arrows, and labels."""
    canvas = vp.canvas
    s1 = vp.to_sheet(p1)
    s2 = vp.to_sheet(p2)
    dx, dy = s2[0] - s1[0], s2[1] - s1[1]
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return
    ux, uy = dx / length, dy / length

    # Centerline through section cut
    ext = 4.0
    a1 = (s1[0] - ux * ext, s1[1] - uy * ext)
    a2 = (s2[0] + ux * ext, s2[1] + uy * ext)
    canvas.sheet_line(a1, a2, layer=layer_line, view=vp.name)

    # Thick end bars (6 mm)
    bar = 6.0
    canvas.sheet_line(a1, (a1[0] + ux * bar, a1[1] + uy * bar), layer=layer_thick, view=vp.name)
    canvas.sheet_line(a2, (a2[0] - ux * bar, a2[1] - uy * bar), layer=layer_thick, view=vp.name)

    # Viewing direction arrows perpendicular to cutting line
    side_map = {"right": (1.0, 0.0), "left": (-1.0, 0.0), "up": (0.0, 1.0), "down": (0.0, -1.0)}
    ax, ay = side_map.get(arrow_side, (-uy, ux))
    arrow_angle = math.atan2(ay, ax)
    stem = 7.0
    for end_pt in (a1, a2):
        tip = (end_pt[0] + ax * stem, end_pt[1] + ay * stem)
        canvas.sheet_line(end_pt, tip, layer=layer_thick, view=vp.name)
        draw_filled_arrow(canvas, tip, arrow_angle, length_mm=3.2, width_mm=1.1, layer=layer_thick)
        lbl_pt = (tip[0] + ax * 3.5, tip[1] + ay * 3.5)
        canvas.sheet_text(label, lbl_pt, height=4.0, align="MIDDLE_CENTER", layer="text", view=vp.name)
