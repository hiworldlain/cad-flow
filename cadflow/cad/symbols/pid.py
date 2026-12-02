"""Piping and Instrumentation Diagram (P&ID) 2D CAD symbols (HG/T 20519 & AS 1101 / ISA-5.1)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Sequence

from cadflow.cad.annotations import draw_filled_arrow

if TYPE_CHECKING:
    from cadflow.cad.canvas import CadCanvas, ViewPort


def vessel_vertical(
    vp: "ViewPort",
    center: tuple[float, float],
    width: float,
    height: float,
    tag: str,
    title: str = "",
    liquid_level: float | None = 0.6,
) -> None:
    """Draw a vertical process tank/vessel with elliptical/domed heads."""
    cx, cy = center
    hw = width / 2.0
    dome_h = min(width * 0.28, height * 0.18)
    body_h = max(4.0, height - 2.0 * dome_h)
    y_bot = cy - body_h / 2.0
    y_top = cy + body_h / 2.0

    # Side walls
    vp.line((cx - hw, y_bot), (cx - hw, y_top), layer="equipment")
    vp.line((cx + hw, y_bot), (cx + hw, y_top), layer="equipment")

    # Top and bottom domed caps (approximated smoothly by polyline arc)
    top_pts = [
        (cx + hw * math.cos(math.radians(a)), y_top + dome_h * math.sin(math.radians(a)))
        for a in range(0, 181, 15)
    ]
    bot_pts = [
        (cx + hw * math.cos(math.radians(a)), y_bot - dome_h * math.sin(math.radians(a)))
        for a in range(0, 181, 15)
    ]
    vp.polyline(top_pts, closed=False, layer="equipment")
    vp.polyline(bot_pts, closed=False, layer="equipment")

    # Support skirt legs
    leg_h = dome_h * 0.9
    vp.line((cx - hw * 0.65, y_bot - dome_h * 0.72), (cx - hw * 0.65, y_bot - dome_h - leg_h), layer="equipment")
    vp.line((cx + hw * 0.65, y_bot - dome_h * 0.72), (cx + hw * 0.65, y_bot - dome_h - leg_h), layer="equipment")
    vp.line((cx - hw * 0.85, y_bot - dome_h - leg_h), (cx + hw * 0.85, y_bot - dome_h - leg_h), layer="equipment")

    if liquid_level is not None:
        ly = y_bot + body_h * liquid_level
        vp.line((cx - hw + 1.0, ly), (cx + hw - 1.0, ly), layer="piping_sec")

    vp.text(tag, (cx, cy + (2.5 if title else 0.0)), height_mm=3.2, align="MIDDLE_CENTER", layer="text")
    if title:
        vp.text(title, (cx, cy - 2.8), height_mm=2.6, align="MIDDLE_CENTER", layer="text")


def centrifugal_pump(
    vp: "ViewPort",
    center: tuple[float, float],
    radius: float = 8.0,
    tag: str = "P-101",
    title: str = "",
    discharge: str = "top",
) -> None:
    """Draw a standard ISO 10628 / AS 1101 centrifugal pump symbol with tangential discharge & base."""
    cx, cy = center
    vp.circle(center, radius, layer="equipment", centerlines=False)
    # Internal impeller direction triangle
    pts = [
        (cx - radius * 0.55, cy - radius * 0.55),
        (cx + radius * 0.85, cy),
        (cx - radius * 0.55, cy + radius * 0.55),
    ]
    vp.polyline(pts, closed=True, layer="equipment")

    # Tangential discharge stub
    if discharge == "top":
        vp.line((cx, cy + radius), (cx + radius * 1.25, cy + radius), layer="equipment")
        vp.line((cx + radius * 1.25, cy + radius), (cx + radius * 1.25, cy + radius * 0.55), layer="equipment")
    else:
        vp.line((cx + radius, cy), (cx + radius, cy + radius * 1.25), layer="equipment")

    # Base pedestal triangle
    base_y = cy - radius * 1.35
    vp.polyline(
        [(cx - radius * 0.85, base_y), (cx - radius * 0.45, cy - radius * 0.85), (cx + radius * 0.45, cy - radius * 0.85), (cx + radius * 0.85, base_y)],
        closed=True,
        layer="equipment",
    )

    vp.text(tag, (cx, base_y - 4.0), height_mm=3.0, align="MIDDLE_CENTER", layer="text")
    if title:
        vp.text(title, (cx, base_y - 8.2), height_mm=2.5, align="MIDDLE_CENTER", layer="text")


def heat_exchanger(
    vp: "ViewPort",
    center: tuple[float, float],
    radius: float = 9.0,
    tag: str = "E-101",
    title: str = "",
) -> None:
    """Draw a standard shell-and-tube heat exchanger symbol (circle + internal zigzag)."""
    cx, cy = center
    vp.circle(center, radius, layer="equipment")
    pts = [
        (cx - radius, cy),
        (cx - radius * 0.45, cy),
        (cx - radius * 0.2, cy + radius * 0.45),
        (cx + radius * 0.2, cy - radius * 0.45),
        (cx + radius * 0.45, cy),
        (cx + radius, cy),
    ]
    vp.polyline(pts, closed=False, layer="equipment")
    vp.text(tag, (cx, cy - radius - 4.0), height_mm=3.0, align="MIDDLE_CENTER", layer="text")
    if title:
        vp.text(title, (cx, cy - radius - 8.2), height_mm=2.5, align="MIDDLE_CENTER", layer="text")


def _valve_bowtie(
    vp: "ViewPort",
    center: tuple[float, float],
    size: float,
    angle_deg: float,
    layer: str,
) -> tuple[float, float, float, float]:
    """Draw standard bowtie valve body. Returns (cos, sin, half_len, half_h)."""
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    hl = size / 2.0
    hh = size * 0.34

    def xf(lx: float, ly: float) -> tuple[float, float]:
        return (center[0] + lx * c - ly * s, center[1] + lx * s + ly * c)

    pts = [xf(-hl, -hh), xf(-hl, hh), xf(hl, -hh), xf(hl, hh)]
    vp.polyline(pts, closed=True, layer=layer)
    return (c, s, hl, hh)


def valve_gate(
    vp: "ViewPort",
    center: tuple[float, float],
    size: float = 9.0,
    angle_deg: float = 0.0,
    tag: str = "",
    layer: str = "piping",
) -> None:
    c, s, hl, hh = _valve_bowtie(vp, center, size, angle_deg, layer)
    # Stem + handwheel bar
    nx, ny = -s, c
    stem_top = (center[0] + nx * (hh * 1.9), center[1] + ny * (hh * 1.9))
    vp.line(center, stem_top, layer=layer)
    vp.line(
        (stem_top[0] - c * hl * 0.55, stem_top[1] - s * hl * 0.55),
        (stem_top[0] + c * hl * 0.55, stem_top[1] + s * hl * 0.55),
        layer=layer,
    )
    if tag:
        vp.text(tag, (center[0] - nx * (hh * 2.4), center[1] - ny * (hh * 2.4)), height_mm=2.5, align="MIDDLE_CENTER", layer="text")


def valve_ball(
    vp: "ViewPort",
    center: tuple[float, float],
    size: float = 9.0,
    angle_deg: float = 0.0,
    tag: str = "",
    layer: str = "piping",
) -> None:
    c, s, hl, hh = _valve_bowtie(vp, center, size, angle_deg, layer)
    vp.circle(center, size * 0.18, layer=layer)
    if tag:
        nx, ny = -s, c
        vp.text(tag, (center[0] - nx * (hh * 2.4), center[1] - ny * (hh * 2.4)), height_mm=2.5, align="MIDDLE_CENTER", layer="text")


def valve_check(
    vp: "ViewPort",
    center: tuple[float, float],
    size: float = 9.0,
    angle_deg: float = 0.0,
    tag: str = "",
    layer: str = "piping",
) -> None:
    """Draw a standard non-return (check) valve indicating flow along `angle_deg`."""
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    hl = size / 2.0
    hh = size * 0.34

    def xf(lx: float, ly: float) -> tuple[float, float]:
        return (center[0] + lx * c - ly * s, center[1] + lx * s + ly * c)

    # Vertical end bars + diagonal flapper line + arrow dot
    vp.line(xf(-hl, -hh), xf(-hl, hh), layer=layer)
    vp.line(xf(hl, -hh), xf(hl, hh), layer=layer)
    vp.line(xf(-hl, hh), xf(hl, -hh), layer=layer)
    draw_filled_arrow(vp.canvas, vp.to_sheet(xf(hl, -hh)), math.atan2(-2 * hh * c + 2 * hl * s, 2 * hl * c + 2 * hh * s), length_mm=2.4, width_mm=0.9, layer=layer)
    if tag:
        nx, ny = -s, c
        vp.text(tag, (center[0] - nx * (hh * 2.4), center[1] - ny * (hh * 2.4)), height_mm=2.5, align="MIDDLE_CENTER", layer="text")


def valve_control(
    vp: "ViewPort",
    center: tuple[float, float],
    size: float = 9.5,
    angle_deg: float = 0.0,
    tag: str = "FCV-101",
    layer: str = "piping",
) -> None:
    """Draw a pneumatic diaphragm control valve with dome actuator."""
    c, s, hl, hh = _valve_bowtie(vp, center, size, angle_deg, layer)
    nx, ny = -s, c
    stem_h = hh * 2.1
    dome_base = (center[0] + nx * stem_h, center[1] + ny * stem_h)
    vp.line(center, dome_base, layer=layer)
    dome_r = hl * 0.78
    vp.line(
        (dome_base[0] - c * dome_r, dome_base[1] - s * dome_r),
        (dome_base[0] + c * dome_r, dome_base[1] + s * dome_r),
        layer=layer,
    )
    vp.arc(dome_base, dome_r, angle_deg, angle_deg + 180.0, layer=layer)
    if tag:
        vp.text(tag, (center[0] - nx * (hh * 2.6), center[1] - ny * (hh * 2.6)), height_mm=2.6, align="MIDDLE_CENTER", layer="text")


def instrument_bubble(
    vp: "ViewPort",
    center: tuple[float, float],
    function_code: str,
    loop_no: str,
    radius: float = 5.5,
    mounted: str = "field",
    connect_to: tuple[float, float] | None = None,
) -> None:
    """Draw ISA-5.1 / AS 1101 / HG/T instrument bubble (`field` | `panel` | `dcs`)."""
    cx, cy = center
    if connect_to is not None:
        dx, dy = cx - connect_to[0], cy - connect_to[1]
        dist = math.hypot(dx, dy)
        if dist > radius:
            edge = (cx - dx / dist * radius, cy - dy / dist * radius)
            vp.line(connect_to, edge, layer="instrument")

    vp.circle(center, radius, layer="instrument")
    if mounted == "panel":
        vp.line((cx - radius, cy), (cx + radius, cy), layer="instrument")
    elif mounted == "dcs":
        vp.rect(cx, cy, radius * 2.0, radius * 2.0, layer="instrument", center=True)
        vp.line((cx - radius, cy), (cx + radius, cy), layer="instrument")

    vp.text(function_code, (cx, cy + radius * 0.34), height_mm=2.5, align="MIDDLE_CENTER", layer="instrument")
    vp.text(loop_no, (cx, cy - radius * 0.36), height_mm=2.5, align="MIDDLE_CENTER", layer="instrument")


def process_pipe(
    vp: "ViewPort",
    points: Sequence[tuple[float, float]],
    line_tag: str = "",
    tag_segment: int = 0,
    arrows: bool = True,
    layer: str = "piping",
) -> None:
    """Draw a routed process pipe with optional directional flow arrows and line number tag."""
    if len(points) < 2:
        return
    vp.polyline(points, closed=False, layer=layer)
    canvas = vp.canvas
    if arrows:
        for i in range(len(points) - 1):
            p1, p2 = points[i], points[i + 1]
            s1, s2 = vp.to_sheet(p1), vp.to_sheet(p2)
            seg_len = math.hypot(s2[0] - s1[0], s2[1] - s1[1])
            if seg_len >= 16.0:
                ang = math.atan2(s2[1] - s1[1], s2[0] - s1[0])
                mid = ((s1[0] + s2[0]) / 2.0, (s1[1] + s2[1]) / 2.0)
                draw_filled_arrow(canvas, mid, ang, length_mm=3.0, width_mm=1.1, layer=layer)
    if line_tag and 0 <= tag_segment < len(points) - 1:
        p1, p2 = points[tag_segment], points[tag_segment + 1]
        mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
        horiz = abs(p2[0] - p1[0]) >= abs(p2[1] - p1[1])
        if horiz:
            vp.text(line_tag, (mx, my + 3.5 / vp.scale), height_mm=2.6, align="MIDDLE_CENTER", layer="text")
        else:
            vp.text(line_tag, (mx - 3.5 / vp.scale, my), height_mm=2.6, rotation=90.0, align="MIDDLE_CENTER", layer="text")


def signal_line(vp: "ViewPort", points: Sequence[tuple[float, float]]) -> None:
    """Draw an electric/pneumatic instrument control signal line (dashed)."""
    vp.polyline(points, closed=False, layer="piping_sec")
