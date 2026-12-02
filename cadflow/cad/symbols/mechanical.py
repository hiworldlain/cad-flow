"""Mechanical 2D CAD symbols and parametric feature helpers (GB/T & AS 1100.201)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cadflow.cad.canvas import ViewPort


def threaded_hole_plan(
    vp: "ViewPort",
    center: tuple[float, float],
    nominal_dia: float,
    minor_ratio: float = 0.84,
    centerlines: bool = True,
) -> None:
    """Draw ISO/GB/AS plan view of a tapped (threaded) hole: thick minor circle + 3/4 thin major arc."""
    r_major = nominal_dia / 2.0
    r_minor = r_major * minor_ratio
    vp.circle(center, r_minor, layer="outline", centerlines=False)
    vp.arc(center, r_major, start_deg=15.0, end_deg=285.0, layer="thin")
    if centerlines:
        vp.center_mark(center, r_major, extend_mm=2.0)


def bolt_circle(
    vp: "ViewPort",
    center: tuple[float, float],
    pcd: float,
    count: int,
    hole_dia: float,
    start_angle_deg: float = 0.0,
    threaded: bool = False,
    draw_pcd: bool = True,
) -> list[tuple[float, float]]:
    """Draw a bolt-hole pattern on a pitch circle diameter (PCD) with centerlines. Returns hole centers."""
    r_pcd = pcd / 2.0
    if draw_pcd:
        vp.circle(center, r_pcd, layer="center", centerlines=False)

    centers: list[tuple[float, float]] = []
    for i in range(count):
        ang_deg = start_angle_deg + 360.0 * i / count
        ang = math.radians(ang_deg)
        hx = center[0] + r_pcd * math.cos(ang)
        hy = center[1] + r_pcd * math.sin(ang)
        centers.append((hx, hy))
        if threaded:
            threaded_hole_plan(vp, (hx, hy), hole_dia, centerlines=True)
        else:
            vp.circle((hx, hy), hole_dia / 2.0, layer="outline", centerlines=True, cl_extend_mm=1.8)
    return centers


def keyway_bore(
    vp: "ViewPort",
    center: tuple[float, float],
    bore_dia: float,
    key_width: float,
    key_depth: float,
    layer: str = "outline",
) -> None:
    """Draw a circular bore with a top rectangular DIN/GB/AS keyway notch cleanly trimmed into the circle."""
    r = bore_dia / 2.0
    half_kw = min(key_width / 2.0, r * 0.9)
    # Intersection angle of vertical keyway side walls with bore circle
    sin_a = half_kw / r
    alpha_deg = math.degrees(math.asin(sin_a))
    # Draw arc from top-left (90 + alpha) all the way around to top-right (90 - alpha)
    start_deg = 90.0 + alpha_deg
    end_deg = 450.0 - alpha_deg
    vp.arc(center, r, start_deg, end_deg, layer=layer)

    y_intersect = center[1] + math.sqrt(max(0.0, r * r - half_kw * half_kw))
    y_top = center[1] + r + key_depth
    pts = [
        (center[0] - half_kw, y_intersect),
        (center[0] - half_kw, y_top),
        (center[0] + half_kw, y_top),
        (center[0] + half_kw, y_intersect),
    ]
    vp.polyline(pts, closed=False, layer=layer)


def hole_section(
    vp: "ViewPort",
    x_center: float,
    y_bottom: float,
    y_top: float,
    dia: float,
    hidden: bool = False,
    centerline: bool = True,
) -> None:
    """Draw a vertical through-hole in orthographic or sectional view."""
    layer = "hidden" if hidden else "outline"
    r = dia / 2.0
    vp.line((x_center - r, y_bottom), (x_center - r, y_top), layer=layer)
    vp.line((x_center + r, y_bottom), (x_center + r, y_top), layer=layer)
    if centerline:
        vp.centerline((x_center, y_bottom), (x_center, y_top), extend_mm=2.5)


def slot_feature(
    vp: "ViewPort",
    center: tuple[float, float],
    length: float,
    width: float,
    angle_deg: float = 0.0,
    layer: str = "outline",
    centerlines: bool = True,
) -> None:
    """Draw a rounded oblong mounting slot (`length` is total end-to-end length, `width` is slot width)."""
    r = width / 2.0
    straight = max(0.0, length - width)
    half_s = straight / 2.0
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)

    def xform(lx: float, ly: float) -> tuple[float, float]:
        return (center[0] + lx * c - ly * s, center[1] + lx * s + ly * c)

    c1 = xform(-half_s, 0.0)
    c2 = xform(half_s, 0.0)
    vp.arc(c1, r, 90.0 + angle_deg, 270.0 + angle_deg, layer=layer)
    vp.arc(c2, r, -90.0 + angle_deg, 90.0 + angle_deg, layer=layer)
    vp.line(xform(-half_s, r), xform(half_s, r), layer=layer)
    vp.line(xform(-half_s, -r), xform(half_s, -r), layer=layer)

    if centerlines:
        vp.centerline(xform(-half_s - r, 0.0), xform(half_s + r, 0.0), extend_mm=2.5)
        vp.centerline(xform(-half_s, -r), xform(-half_s, r), extend_mm=2.0)
        vp.centerline(xform(half_s, -r), xform(half_s, r), extend_mm=2.0)
