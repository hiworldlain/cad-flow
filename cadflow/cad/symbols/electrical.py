"""Electrical schematic 2D CAD symbols (GB/T 4728 & AS 1102 / IEC 60617)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from cadflow.cad.canvas import ViewPort


def power_rails(
    vp: "ViewPort",
    x_start: float,
    x_end: float,
    y_top: float,
    spacing: float = 8.0,
    labels: Sequence[str] = ("L1", "L2", "L3", "N", "PE"),
) -> dict[str, float]:
    """Draw horizontal power supply busbars and return a mapping of rail label -> model Y coordinate."""
    rail_y: dict[str, float] = {}
    for idx, lbl in enumerate(labels):
        y = y_top - idx * spacing
        rail_y[lbl] = y
        if lbl.upper() == "PE":
            layer = "elec_pe"
        elif lbl.upper() == "N":
            layer = "elec_ctrl"
        else:
            layer = "elec_power"
        vp.line((x_start, y), (x_end, y), layer=layer)
        vp.text(lbl, (x_start - 4.0 / vp.scale, y), height_mm=3.0, align="MIDDLE_RIGHT", layer="text")
    return rail_y


def wire_junction(vp: "ViewPort", point: tuple[float, float], radius_mm: float = 0.9, layer: str = "elec_power") -> None:
    """Draw a filled connection dot at a wire T-junction."""
    r_m = radius_mm / vp.scale
    sp = vp.to_sheet(point)
    r = radius_mm
    vp.canvas.sheet_circle(sp, r, layer=layer, view=vp.name)
    vp.canvas.sheet_solid(
        [(sp[0] - r * 0.7, sp[1] - r * 0.7), (sp[0] + r * 0.7, sp[1] - r * 0.7), (sp[0] + r * 0.7, sp[1] + r * 0.7), (sp[0] - r * 0.7, sp[1] + r * 0.7)],
        layer=layer,
        view=vp.name,
    )


def circuit_breaker_3p(
    vp: "ViewPort",
    x_center: float,
    y_center: float,
    pitch: float = 12.0,
    height: float = 12.0,
    tag: str = "QF1",
    spec_text: str = "",
) -> None:
    """Draw a 3-pole IEC/GB/AS circuit breaker with mechanical linkage dashed line."""
    hh = height / 2.0
    xs = [x_center - pitch, x_center, x_center + pitch]
    for x in xs:
        # Upper fixed terminal cross (circuit breaker symbol)
        vp.line((x - 1.5, y_center + hh - 1.5), (x + 1.5, y_center + hh + 1.5), layer="elec_power")
        vp.line((x - 1.5, y_center + hh + 1.5), (x + 1.5, y_center + hh - 1.5), layer="elec_power")
        # Angled movable blade
        vp.line((x, y_center - hh), (x - 3.2, y_center + hh - 0.8), layer="elec_power")
    # Dashed mechanical link across all 3 poles
    vp.line((xs[0] - 2.0, y_center), (xs[-1] - 1.5, y_center), layer="piping_sec")
    vp.text(tag, (xs[0] - 8.0, y_center + 2.0), height_mm=3.0, align="MIDDLE_RIGHT", layer="text")
    if spec_text:
        vp.text(spec_text, (xs[0] - 8.0, y_center - 3.0), height_mm=2.5, align="MIDDLE_RIGHT", layer="text")


def contactor_3p(
    vp: "ViewPort",
    x_center: float,
    y_center: float,
    pitch: float = 12.0,
    height: float = 10.0,
    tag: str = "KM1",
) -> None:
    """Draw 3-pole normally open main contactor poles with dashed mechanical linkage."""
    hh = height / 2.0
    xs = [x_center - pitch, x_center, x_center + pitch]
    for x in xs:
        vp.circle((x, y_center + hh), 0.9, layer="elec_power")
        vp.line((x, y_center - hh), (x - 3.0, y_center + hh - 1.0), layer="elec_power")
    vp.line((xs[0] - 2.0, y_center), (xs[-1] - 1.5, y_center), layer="piping_sec")
    vp.text(tag, (xs[0] - 8.0, y_center), height_mm=3.0, align="MIDDLE_RIGHT", layer="text")


def thermal_overload_3p(
    vp: "ViewPort",
    x_center: float,
    y_center: float,
    pitch: float = 12.0,
    height: float = 10.0,
    tag: str = "FR1",
) -> None:
    """Draw 3-pole thermal overload relay heater elements."""
    hh = height / 2.0
    xs = [x_center - pitch, x_center, x_center + pitch]
    for x in xs:
        pts = [
            (x, y_center + hh),
            (x, y_center + hh * 0.45),
            (x + 2.6, y_center + hh * 0.45),
            (x + 2.6, y_center - hh * 0.45),
            (x, y_center - hh * 0.45),
            (x, y_center - hh),
        ]
        vp.polyline(pts, closed=False, layer="elec_power")
    vp.line((xs[0] - 1.5, y_center), (xs[-1] + 1.5, y_center), layer="piping_sec")
    vp.text(tag, (xs[0] - 8.0, y_center), height_mm=3.0, align="MIDDLE_RIGHT", layer="text")


def motor_3ph(
    vp: "ViewPort",
    center: tuple[float, float],
    radius: float = 13.0,
    tag: str = "M1",
    spec_text: str = "3~ 7.5kW",
    pe_y_drop: float = 10.0,
) -> None:
    """Draw a 3-phase motor symbol with PE ground symbol and technical rating."""
    cx, cy = center
    vp.circle(center, radius, layer="elec_power")
    vp.text("M", (cx, cy + radius * 0.25), height_mm=4.2, align="MIDDLE_CENTER", layer="text")
    vp.text("3~", (cx, cy - radius * 0.35), height_mm=3.0, align="MIDDLE_CENTER", layer="text")
    vp.text(tag, (cx + radius + 4.0, cy + 3.0), height_mm=3.2, align="MIDDLE_LEFT", layer="text")
    if spec_text:
        vp.text(spec_text, (cx + radius + 4.0, cy - 3.0), height_mm=2.6, align="MIDDLE_LEFT", layer="text")
    # Protective earth connection
    pe_start = (cx, cy - radius)
    pe_end = (cx, cy - radius - pe_y_drop)
    vp.line(pe_start, pe_end, layer="elec_pe")
    ground_earth(vp, pe_end, layer="elec_pe")


def fuse(
    vp: "ViewPort",
    center: tuple[float, float],
    length: float = 9.0,
    width: float = 3.6,
    vertical: bool = True,
    tag: str = "FU1",
    layer: str = "elec_ctrl",
) -> None:
    cx, cy = center
    if vertical:
        vp.rect(cx, cy, width, length, layer=layer, center=True)
        vp.line((cx, cy - length * 0.75), (cx, cy + length * 0.75), layer=layer)
        vp.text(tag, (cx + width + 3.0, cy), height_mm=2.7, align="MIDDLE_LEFT", layer="text")
    else:
        vp.rect(cx, cy, length, width, layer=layer, center=True)
        vp.line((cx - length * 0.75, cy), (cx + length * 0.75, cy), layer=layer)
        vp.text(tag, (cx, cy + width + 3.0), height_mm=2.7, align="MIDDLE_CENTER", layer="text")


def contact_no(
    vp: "ViewPort",
    center: tuple[float, float],
    height: float = 9.0,
    tag: str = "",
    layer: str = "elec_ctrl",
) -> None:
    """Draw a vertical normally-open (NO) control contact."""
    cx, cy = center
    hh = height / 2.0
    vp.line((cx, cy - hh), (cx - 3.0, cy + hh - 0.5), layer=layer)
    if tag:
        vp.text(tag, (cx + 4.0, cy), height_mm=2.7, align="MIDDLE_LEFT", layer="text")


def contact_nc(
    vp: "ViewPort",
    center: tuple[float, float],
    height: float = 9.0,
    tag: str = "",
    layer: str = "elec_ctrl",
) -> None:
    """Draw a vertical normally-closed (NC) control contact."""
    cx, cy = center
    hh = height / 2.0
    vp.line((cx, cy + hh), (cx + 2.5, cy + hh), layer=layer)
    vp.line((cx + 2.5, cy + hh), (cx + 2.5, cy + hh - 2.2), layer=layer)
    vp.line((cx, cy - hh), (cx + 3.2, cy + hh - 0.8), layer=layer)
    if tag:
        vp.text(tag, (cx + 5.5, cy), height_mm=2.7, align="MIDDLE_LEFT", layer="text")


def pushbutton(
    vp: "ViewPort",
    center: tuple[float, float],
    nc: bool = False,
    height: float = 9.0,
    tag: str = "SB1",
    label: str = "",
    layer: str = "elec_ctrl",
) -> None:
    """Draw a manual pushbutton (NO or NC) with dashed actuator and button head."""
    cx, cy = center
    if nc:
        contact_nc(vp, center, height=height, tag="", layer=layer)
    else:
        contact_no(vp, center, height=height, tag="", layer=layer)
    # Actuator bar to the left
    vp.line((cx - 7.0, cy), (cx - 1.2, cy), layer="piping_sec")
    vp.line((cx - 7.0, cy - 2.5), (cx - 7.0, cy + 2.5), layer=layer)
    vp.line((cx - 7.0, cy + 2.5), (cx - 5.2, cy + 2.5), layer=layer)
    vp.line((cx - 7.0, cy - 2.5), (cx - 5.2, cy - 2.5), layer=layer)
    txt = f"{tag} {label}".strip()
    vp.text(txt, (cx - 9.0, cy), height_mm=2.6, align="MIDDLE_RIGHT", layer="text")


def coil(
    vp: "ViewPort",
    center: tuple[float, float],
    width: float = 11.0,
    height: float = 6.5,
    tag: str = "KM1",
    layer: str = "elec_ctrl",
) -> None:
    cx, cy = center
    vp.rect(cx, cy, width, height, layer=layer, center=True)
    vp.text(tag, (cx, cy), height_mm=2.8, align="MIDDLE_CENTER", layer="text")


def pilot_lamp(
    vp: "ViewPort",
    center: tuple[float, float],
    radius: float = 4.5,
    tag: str = "HL1",
    color_label: str = "",
    layer: str = "elec_ctrl",
) -> None:
    cx, cy = center
    d = radius * 0.707
    vp.circle(center, radius, layer=layer)
    vp.line((cx - d, cy - d), (cx + d, cy + d), layer=layer)
    vp.line((cx - d, cy + d), (cx + d, cy - d), layer=layer)
    txt = f"{tag} ({color_label})" if color_label else tag
    vp.text(txt, (cx + radius + 3.0, cy), height_mm=2.6, align="MIDDLE_LEFT", layer="text")


def ground_earth(vp: "ViewPort", point: tuple[float, float], width: float = 7.0, layer: str = "elec_pe") -> None:
    px, py = point
    vp.line((px - width / 2.0, py), (px + width / 2.0, py), layer=layer)
    vp.line((px - width * 0.32, py - 2.0), (px + width * 0.32, py - 2.0), layer=layer)
    vp.line((px - width * 0.14, py - 4.0), (px + width * 0.14, py - 4.0), layer=layer)
