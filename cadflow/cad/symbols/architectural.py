"""Architectural, facility, and equipment layout 2D CAD symbols (GB/T 50001 & AS 1100.301)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from cadflow.cad.canvas import CadCanvas, ViewPort


def structural_grid(
    vp: "ViewPort",
    x_axes: Sequence[tuple[str, float]],
    y_axes: Sequence[tuple[str, float]],
    bubble_radius_mm: float = 4.0,
    ext_mm: float = 8.0,
    draw_dimensions: bool = True,
) -> None:
    """Draw GB/T 50001 / AS 1100.301 structural axis grid with numbered/lettered bubbles."""
    if not x_axes or not y_axes:
        return
    xs = [pos for _, pos in x_axes]
    ys = [pos for _, pos in y_axes]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)

    canvas = vp.canvas
    ext_model = ext_mm / vp.scale
    r_bub = bubble_radius_mm

    # Vertical grid lines + bottom & top bubbles
    for label, x in x_axes:
        p_bot = vp.to_sheet((x, ymin - ext_model))
        p_top = vp.to_sheet((x, ymax + ext_model))
        canvas.sheet_line(p_bot, p_top, layer="grid", view=vp.name)
        for bx, by in [(p_bot[0], p_bot[1] - r_bub), (p_top[0], p_top[1] + r_bub)]:
            canvas.sheet_circle((bx, by), r_bub, layer="grid", view=vp.name)
            canvas.sheet_text(label, (bx, by), height=3.2, align="MIDDLE_CENTER", layer="text", view=vp.name)

    # Horizontal grid lines + left & right bubbles
    for label, y in y_axes:
        p_left = vp.to_sheet((xmin - ext_model, y))
        p_right = vp.to_sheet((xmax + ext_model, y))
        canvas.sheet_line(p_left, p_right, layer="grid", view=vp.name)
        for bx, by in [(p_left[0] - r_bub, p_left[1]), (p_right[0] + r_bub, p_right[1])]:
            canvas.sheet_circle((bx, by), r_bub, layer="grid", view=vp.name)
            canvas.sheet_text(label, (bx, by), height=3.2, align="MIDDLE_CENTER", layer="text", view=vp.name)

    # Grid bay spacing dimensions anchored cleanly outside bubbles so extension lines never cross bubbles
    dim_anchor_offset = (ext_mm + 2.0 * r_bub + 1.0) / vp.scale
    if draw_dimensions and len(x_axes) >= 2:
        y_anchor = ymin - dim_anchor_offset
        for i in range(len(x_axes) - 1):
            vp.dim_linear(
                (x_axes[i][1], y_anchor),
                (x_axes[i + 1][1], y_anchor),
                offset_mm=-8.0,
                axis="horizontal",
                dim_id=f"GRID_X_{x_axes[i][0]}_{x_axes[i+1][0]}",
            )
        vp.dim_linear(
            (x_axes[0][1], y_anchor),
            (x_axes[-1][1], y_anchor),
            offset_mm=-17.0,
            axis="horizontal",
            dim_id="GRID_X_TOTAL",
        )
    if draw_dimensions and len(y_axes) >= 2:
        x_anchor = xmin - dim_anchor_offset
        for i in range(len(y_axes) - 1):
            vp.dim_linear(
                (x_anchor, y_axes[i][1]),
                (x_anchor, y_axes[i + 1][1]),
                offset_mm=-8.0,
                axis="vertical",
                dim_id=f"GRID_Y_{y_axes[i][0]}_{y_axes[i+1][0]}",
            )
        vp.dim_linear(
            (x_anchor, y_axes[0][1]),
            (x_anchor, y_axes[-1][1]),
            offset_mm=-17.0,
            axis="vertical",
            dim_id="GRID_Y_TOTAL",
        )


def wall_segment(
    vp: "ViewPort",
    p1: tuple[float, float],
    p2: tuple[float, float],
    thickness: float = 240.0,
    hatch: bool = True,
    layer: str = "wall",
) -> None:
    """Draw a double-line architectural wall segment with optional 45-degree masonry hatching."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return
    nx, ny = -dy / length * (thickness / 2.0), dx / length * (thickness / 2.0)
    pts = [
        (p1[0] + nx, p1[1] + ny),
        (p2[0] + nx, p2[1] + ny),
        (p2[0] - nx, p2[1] - ny),
        (p1[0] - nx, p1[1] - ny),
    ]
    vp.polyline(pts, closed=True, layer=layer, check_closed=True)
    if hatch:
        vp.hatch_polygon(pts, angle_deg=45.0, spacing_mm=1.8, layer="hatch")


def structural_column(
    vp: "ViewPort",
    center: tuple[float, float],
    width: float = 400.0,
    depth: float = 400.0,
    layer: str = "wall",
) -> None:
    """Draw a hatched rectangular structural column centered at `center`."""
    x0, y0 = center[0] - width / 2.0, center[1] - depth / 2.0
    pts = [(x0, y0), (x0 + width, y0), (x0 + width, y0 + depth), (x0, y0 + depth)]
    vp.polyline(pts, closed=True, layer=layer, check_closed=True)
    vp.hatch_polygon(pts, angle_deg=45.0, spacing_mm=1.2, layer="hatch")
    vp.hatch_polygon(pts, angle_deg=135.0, spacing_mm=1.2, layer="hatch")


def door_swing(
    vp: "ViewPort",
    hinge: tuple[float, float],
    width: float,
    wall_angle_deg: float = 0.0,
    open_side: int = 1,
    double: bool = False,
    label: str = "",
) -> None:
    """Draw a single or double hinged architectural door with 90-degree swing arc(s).

    `hinge` is the hinge corner along the wall opening; `wall_angle_deg` is direction across opening.
    `open_side`: +1 opens to left-normal (CCW), -1 opens to right-normal (CW).
    """
    rad = math.radians(wall_angle_deg)
    ux, uy = math.cos(rad), math.sin(rad)
    nx, ny = -uy * open_side, ux * open_side

    def draw_leaf(h_pt: tuple[float, float], leaf_w: float, dir_sign: float) -> None:
        # Leaf open at 90 degrees into room
        open_tip = (h_pt[0] + nx * leaf_w, h_pt[1] + ny * leaf_w)
        closed_tip = (h_pt[0] + ux * dir_sign * leaf_w, h_pt[1] + uy * dir_sign * leaf_w)
        vp.line(h_pt, open_tip, layer="door_window")
        # Door panel thickness representation (subtle double line)
        a_closed = math.degrees(math.atan2(closed_tip[1] - h_pt[1], closed_tip[0] - h_pt[0]))
        a_open = math.degrees(math.atan2(open_tip[1] - h_pt[1], open_tip[0] - h_pt[0]))
        diff = (a_open - a_closed) % 360.0
        if diff <= 180.0:
            vp.arc(h_pt, leaf_w, a_closed, a_open, layer="door_window")
        else:
            vp.arc(h_pt, leaf_w, a_open, a_closed, layer="door_window")

    if not double:
        draw_leaf(hinge, width, 1.0)
        mid = (hinge[0] + ux * width * 0.5 + nx * width * 0.45, hinge[1] + uy * width * 0.5 + ny * width * 0.45)
    else:
        leaf = width / 2.0
        h2 = (hinge[0] + ux * width, hinge[1] + uy * width)
        draw_leaf(hinge, leaf, 1.0)
        draw_leaf(h2, leaf, -1.0)
        mid = (hinge[0] + ux * width * 0.5 + nx * leaf * 0.55, hinge[1] + uy * width * 0.5 + ny * leaf * 0.55)

    if label:
        vp.text(label, mid, height_mm=2.6, align="MIDDLE_CENTER", layer="text")


def window_opening(
    vp: "ViewPort",
    p1: tuple[float, float],
    p2: tuple[float, float],
    wall_thickness: float = 240.0,
    label: str = "",
) -> None:
    """Draw a standard architectural window opening with sill and twin glazing panes."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return
    nx, ny = -dy / length, dx / length
    half_t = wall_thickness / 2.0
    pane_t = wall_thickness * 0.16

    # Outer sill lines
    vp.line((p1[0] + nx * half_t, p1[1] + ny * half_t), (p2[0] + nx * half_t, p2[1] + ny * half_t), layer="door_window")
    vp.line((p1[0] - nx * half_t, p1[1] - ny * half_t), (p2[0] - nx * half_t, p2[1] - ny * half_t), layer="door_window")
    # Jamb end caps
    vp.line((p1[0] - nx * half_t, p1[1] - ny * half_t), (p1[0] + nx * half_t, p1[1] + ny * half_t), layer="wall")
    vp.line((p2[0] - nx * half_t, p2[1] - ny * half_t), (p2[0] + nx * half_t, p2[1] + ny * half_t), layer="wall")
    # Twin glass panes
    vp.line((p1[0] + nx * pane_t, p1[1] + ny * pane_t), (p2[0] + nx * pane_t, p2[1] + ny * pane_t), layer="door_window")
    vp.line((p1[0] - nx * pane_t, p1[1] - ny * pane_t), (p2[0] - nx * pane_t, p2[1] - ny * pane_t), layer="door_window")

    if label:
        mx = (p1[0] + p2[0]) / 2.0 + nx * (half_t + 300.0)
        my = (p1[1] + p2[1]) / 2.0 + ny * (half_t + 300.0)
        vp.text(label, (mx, my), height_mm=2.5, align="MIDDLE_CENTER", layer="text")


def equipment_footprint(
    vp: "ViewPort",
    center: tuple[float, float],
    width: float,
    depth: float,
    tag: str,
    name: str = "",
    clearance: float = 0.0,
    draw_cross: bool = False,
) -> None:
    """Draw a plant/mechanical equipment footprint with centerlines, tag, and optional clearance envelope."""
    x0, y0 = center[0] - width / 2.0, center[1] - depth / 2.0
    vp.rect(x0, y0, width, depth, layer="equipment", check_closed=True)
    if draw_cross:
        vp.line((x0, y0), (x0 + width, y0 + depth), layer="thin")
        vp.line((x0 + width, y0), (x0, y0 + depth), layer="thin")
    else:
        vp.centerline((x0, center[1]), (x0 + width, center[1]), extend_mm=2.0)
        vp.centerline((center[0], y0), (center[0], y0 + depth), extend_mm=2.0)

    if clearance > 0:
        vp.rect(
            x0 - clearance,
            y0 - clearance,
            width + 2.0 * clearance,
            depth + 2.0 * clearance,
            layer="phantom",
            check_closed=False,
        )

    if name:
        vp.text(tag, (center[0], center[1] + depth * 0.16), height_mm=3.0, align="MIDDLE_CENTER", layer="text")
        vp.text(name, (center[0], center[1] - depth * 0.18), height_mm=2.5, align="MIDDLE_CENTER", layer="text")
    else:
        vp.text(tag, center, height_mm=3.0, align="MIDDLE_CENTER", layer="text")


def north_arrow(
    canvas: "CadCanvas",
    center: tuple[float, float],
    radius_mm: float = 8.0,
    label: str | None = None,
    view: str = "plan",
) -> None:
    """Draw a clean GB/T 50001 指北针 or AS 1100.301 North Point in sheet millimetres."""
    cx, cy = center
    r = radius_mm
    canvas.sheet_circle((cx, cy), r, layer="symbol", view=view)
    # Tall crisp north pointer triangle
    tip = (cx, cy + r * 1.15)
    left = (cx - r * 0.32, cy - r * 0.65)
    right = (cx + r * 0.32, cy - r * 0.65)
    mid = (cx, cy - r * 0.35)
    canvas.sheet_solid([tip, left, mid], layer="symbol", view=view)
    canvas.sheet_polyline([tip, right, mid], closed=False, layer="symbol", view=view)
    lbl = label or ("北" if canvas.standard.language == "zh" else "N")
    canvas.sheet_text(lbl, (cx, cy + r * 1.55), height=3.6, align="MIDDLE_CENTER", layer="text", view=view)


def level_marker(
    vp: "ViewPort",
    pos: tuple[float, float],
    elevation_text: str = "±0.000",
    size_mm: float = 3.5,
) -> None:
    """Draw GB/T 50001 inverted triangle elevation marker / AS 1100 Datum Level marker."""
    canvas = vp.canvas
    sp = vp.to_sheet(pos)
    h = size_mm
    p_apex = sp
    p_left = (sp[0] - h, sp[1] + h)
    p_right = (sp[0] + h, sp[1] + h)
    p_tail = (sp[0] + h + max(len(elevation_text) * 2.0, 12.0), sp[1] + h)

    canvas.sheet_polyline([p_left, p_apex, p_right, p_tail], closed=False, layer="symbol", view=vp.name)
    canvas.sheet_line(p_left, p_right, layer="symbol", view=vp.name)
    canvas.sheet_text(
        elevation_text,
        ((p_right[0] + p_tail[0]) / 2.0, sp[1] + h + 2.0),
        height=2.8,
        align="MIDDLE_CENTER",
        layer="text",
        view=vp.name,
    )
