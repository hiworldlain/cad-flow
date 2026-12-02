"""High-level 2D CAD-as-Code Canvas and ViewPort DSL built on ezdxf with audit manifest tracking."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import ezdxf
from ezdxf.enums import TextEntityAlignment

from cadflow.cad.annotations import (
    draw_datum_triangle,
    draw_filled_arrow,
    draw_gdt_frame,
    draw_leader,
    draw_linear_dimension,
    draw_radial_or_diameter_dimension,
    draw_section_cut_line,
    draw_surface_roughness,
)
from cadflow.cad.layout import OrthoPlacement, compute_orthographic_layout
from cadflow.models.review import BBox2D
from cadflow.models.spec import BomItem, ProjectionMethod, StandardCode, TaskSpec
from cadflow.standards import DrawingStandard, SheetGeometry, get_standard


_ALIGN_MAP: dict[str, TextEntityAlignment] = {
    "LEFT": TextEntityAlignment.LEFT,
    "CENTER": TextEntityAlignment.CENTER,
    "RIGHT": TextEntityAlignment.RIGHT,
    "MIDDLE_LEFT": TextEntityAlignment.MIDDLE_LEFT,
    "MIDDLE_CENTER": TextEntityAlignment.MIDDLE_CENTER,
    "MIDDLE_RIGHT": TextEntityAlignment.MIDDLE_RIGHT,
    "TOP_LEFT": TextEntityAlignment.TOP_LEFT,
    "TOP_CENTER": TextEntityAlignment.TOP_CENTER,
    "TOP_RIGHT": TextEntityAlignment.TOP_RIGHT,
    "BOTTOM_LEFT": TextEntityAlignment.BOTTOM_LEFT,
    "BOTTOM_CENTER": TextEntityAlignment.BOTTOM_CENTER,
    "BOTTOM_RIGHT": TextEntityAlignment.BOTTOM_RIGHT,
}


def _estimate_text_bbox(
    text: str,
    pos: tuple[float, float],
    height: float,
    rotation_deg: float,
    align: str,
) -> BBox2D:
    """Estimate sheet-space bounding box of a text entity (accounts for CJK wide glyphs)."""
    width = sum(1.02 if ord(ch) > 127 else 0.58 for ch in text) * height
    width = max(width, height * 0.5)

    # Local anchor offsets before rotation
    if "CENTER" in align:
        lx0, lx1 = -width / 2.0, width / 2.0
    elif "RIGHT" in align:
        lx0, lx1 = -width, 0.0
    else:
        lx0, lx1 = 0.0, width

    if "MIDDLE" in align:
        ly0, ly1 = -height / 2.0, height / 2.0
    elif "TOP" in align:
        ly0, ly1 = -height, 0.0
    else:
        ly0, ly1 = 0.0, height

    rad = math.radians(rotation_deg)
    c, s = math.cos(rad), math.sin(rad)
    corners = []
    for lx in (lx0, lx1):
        for ly in (ly0, ly1):
            wx = pos[0] + lx * c - ly * s
            wy = pos[1] + lx * s + ly * c
            corners.append((wx, wy))

    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    return BBox2D(xmin=min(xs), ymin=min(ys), xmax=max(xs), ymax=max(ys))


@dataclass
class ViewPort:
    """A scaled 2D model-space viewport placed on the paper sheet.

    Draw geometry using real-world model millimetres; annotations, arrows, and text heights
    automatically stay in crisp physical paper millimetres.
    """

    canvas: "CadCanvas"
    name: str
    origin: tuple[float, float]
    scale: float
    title: str = ""
    _xs: list[float] = field(default_factory=list)
    _ys: list[float] = field(default_factory=list)

    def to_sheet(self, pt: tuple[float, float]) -> tuple[float, float]:
        return (self.origin[0] + pt[0] * self.scale, self.origin[1] + pt[1] * self.scale)

    def _record_pt(self, sp: tuple[float, float]) -> None:
        self._xs.append(sp[0])
        self._ys.append(sp[1])

    def _record_bbox(self, bbox: BBox2D) -> None:
        self._xs.extend([bbox.xmin, bbox.xmax])
        self._ys.extend([bbox.ymin, bbox.ymax])

    def bbox(self) -> BBox2D | None:
        if not self._xs:
            return None
        return BBox2D(xmin=min(self._xs), ymin=min(self._ys), xmax=max(self._xs), ymax=max(self._ys))

    # --- Model-space geometry primitives ---

    def line(self, p1: tuple[float, float], p2: tuple[float, float], layer: str = "outline") -> None:
        s1, s2 = self.to_sheet(p1), self.to_sheet(p2)
        self._record_pt(s1)
        self._record_pt(s2)
        self.canvas.sheet_line(s1, s2, layer=layer, view=self.name)

    def polyline(
        self,
        points: Sequence[tuple[float, float]],
        closed: bool = False,
        layer: str = "outline",
        check_closed: bool = False,
        profile_name: str = "",
    ) -> None:
        spts = [self.to_sheet(p) for p in points]
        for sp in spts:
            self._record_pt(sp)
        self.canvas.sheet_polyline(
            spts,
            closed=closed,
            layer=layer,
            view=self.name,
            check_closed=check_closed,
            profile_name=profile_name,
        )

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        layer: str = "outline",
        chamfer: float = 0.0,
        center: bool = False,
        check_closed: bool = True,
    ) -> None:
        x0 = x - w / 2.0 if center else x
        y0 = y - h / 2.0 if center else y
        x1, y1 = x0 + w, y0 + h
        c = min(max(0.0, chamfer), min(w, h) * 0.4)
        if c > 0:
            pts = [
                (x0 + c, y0),
                (x1 - c, y0),
                (x1, y0 + c),
                (x1, y1 - c),
                (x1 - c, y1),
                (x0 + c, y1),
                (x0, y1 - c),
                (x0, y0 + c),
            ]
        else:
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        self.polyline(pts, closed=True, layer=layer, check_closed=check_closed)

    def circle(
        self,
        center: tuple[float, float],
        radius: float,
        layer: str = "outline",
        centerlines: bool = False,
        cl_extend_mm: float = 2.5,
    ) -> None:
        sc = self.to_sheet(center)
        sr = radius * self.scale
        self._record_bbox(BBox2D(xmin=sc[0] - sr, ymin=sc[1] - sr, xmax=sc[0] + sr, ymax=sc[1] + sr))
        self.canvas.sheet_circle(sc, sr, layer=layer, view=self.name)
        if centerlines:
            self.center_mark(center, radius, extend_mm=cl_extend_mm)

    def arc(
        self,
        center: tuple[float, float],
        radius: float,
        start_deg: float,
        end_deg: float,
        layer: str = "outline",
    ) -> None:
        sc = self.to_sheet(center)
        sr = radius * self.scale
        # Record arc sample points for accurate bounding box
        span = (end_deg - start_deg) % 360.0
        if span <= 0:
            span = 360.0
        for i in range(9):
            a = math.radians(start_deg + span * i / 8.0)
            self._record_pt((sc[0] + sr * math.cos(a), sc[1] + sr * math.sin(a)))
        self.canvas.sheet_arc(sc, sr, start_deg, end_deg, layer=layer, view=self.name)

    def hatch_polygon(
        self,
        points: Sequence[tuple[float, float]],
        angle_deg: float = 45.0,
        spacing_mm: float = 2.6,
        layer: str = "hatch",
    ) -> None:
        """Create a genuine DXF HATCH entity for a closed model-space polygon."""
        spts = [self.to_sheet(p) for p in points]
        for sp in spts:
            self._record_pt(sp)
        self.canvas.sheet_hatch_polygon(spts, angle_deg=angle_deg, spacing_mm=spacing_mm, layer=layer, view=self.name)

    def centerline(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        extend_mm: float = 3.0,
        layer: str = "center",
    ) -> None:
        s1, s2 = self.to_sheet(p1), self.to_sheet(p2)
        dx, dy = s2[0] - s1[0], s2[1] - s1[1]
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return
        ux, uy = dx / length, dy / length
        e1 = (s1[0] - ux * extend_mm, s1[1] - uy * extend_mm)
        e2 = (s2[0] + ux * extend_mm, s2[1] + uy * extend_mm)
        self._record_pt(e1)
        self._record_pt(e2)
        self.canvas.sheet_line(e1, e2, layer=layer, view=self.name)

    def center_mark(self, center: tuple[float, float], radius: float, extend_mm: float = 2.5) -> None:
        sc = self.to_sheet(center)
        r_s = radius * self.scale + extend_mm
        self.canvas.sheet_line((sc[0] - r_s, sc[1]), (sc[0] + r_s, sc[1]), layer="center", view=self.name)
        self.canvas.sheet_line((sc[0], sc[1] - r_s), (sc[0], sc[1] + r_s), layer="center", view=self.name)

    def text(
        self,
        content: str,
        pos: tuple[float, float],
        height_mm: float = 3.2,
        rotation: float = 0.0,
        align: str = "MIDDLE_CENTER",
        layer: str = "text",
    ) -> BBox2D | None:
        sp = self.to_sheet(pos)
        tb = self.canvas.sheet_text(content, sp, height=height_mm, rotation=rotation, align=align, layer=layer, view=self.name)
        if tb:
            self._record_bbox(tb)
        return tb

    def view_title(self, label: str | None = None, offset_mm: float = 9.0, position: str = "bottom") -> None:
        """Place a clean view title centered below or above the current view geometry."""
        txt = label or self.title
        if not txt:
            return
        bb = self.bbox()
        if bb is None:
            return
        cx = (bb.xmin + bb.xmax) / 2.0
        if position == "top":
            ty = bb.ymax + offset_mm
        else:
            ty = bb.ymin - offset_mm
        tb = self.canvas.sheet_text(txt, (cx, ty), height=3.8, align="MIDDLE_CENTER", layer="text", view=self.name)
        if tb:
            # Subtle underline below view title (standard engineering convention)
            self.canvas.sheet_line((tb.xmin, tb.ymin - 0.8), (tb.xmax, tb.ymin - 0.8), layer="thin", view=self.name)
            self._record_bbox(tb)

    # --- Dimension & Engineering Annotation Proxies ---

    def dim_linear(
        self,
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
        rec = draw_linear_dimension(
            self,
            p1,
            p2,
            offset_mm=offset_mm,
            axis=axis,
            dim_id=dim_id,
            prefix=prefix,
            suffix=suffix,
            tolerance=tolerance,
            text_override=text_override,
            text_height_mm=text_height_mm,
            layer=layer,
        )
        if rec.get("bbox"):
            self._record_bbox(BBox2D(**rec["bbox"]))
        return rec

    def dim_diameter(
        self,
        center: tuple[float, float],
        radius: float,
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
        rec = draw_radial_or_diameter_dimension(
            self,
            center,
            radius,
            is_diameter=True,
            angle_deg=angle_deg,
            leader_mm=leader_mm,
            dim_id=dim_id,
            prefix=prefix,
            suffix=suffix,
            tolerance=tolerance,
            text_override=text_override,
            text_height_mm=text_height_mm,
            layer=layer,
        )
        if rec.get("bbox"):
            self._record_bbox(BBox2D(**rec["bbox"]))
        return rec

    def dim_radius(
        self,
        center: tuple[float, float],
        radius: float,
        angle_deg: float = 45.0,
        leader_mm: float = 8.0,
        dim_id: str = "",
        suffix: str = "",
        tolerance: str = "",
        text_override: str | None = None,
        text_height_mm: float = 3.2,
        layer: str = "dim",
    ) -> dict:
        rec = draw_radial_or_diameter_dimension(
            self,
            center,
            radius,
            is_diameter=False,
            angle_deg=angle_deg,
            leader_mm=leader_mm,
            dim_id=dim_id,
            suffix=suffix,
            tolerance=tolerance,
            text_override=text_override,
            text_height_mm=text_height_mm,
            layer=layer,
        )
        if rec.get("bbox"):
            self._record_bbox(BBox2D(**rec["bbox"]))
        return rec

    def leader(
        self,
        target: tuple[float, float],
        elbow: tuple[float, float],
        text: str,
        arrow: bool = True,
        text_height_mm: float = 3.0,
        layer: str = "dim",
    ) -> BBox2D | None:
        tb = draw_leader(self, target, elbow, text, arrow=arrow, text_height_mm=text_height_mm, layer=layer)
        if tb:
            self._record_bbox(tb)
        return tb

    def gdt_frame(
        self,
        target: tuple[float, float],
        elbow: tuple[float, float],
        symbol: str,
        tolerance: str,
        datums: Sequence[str] = (),
        diameter: bool = False,
        box_h: float = 6.0,
        layer: str = "dim",
    ) -> None:
        draw_gdt_frame(self, target, elbow, symbol, tolerance, datums=datums, diameter=diameter, box_h=box_h, layer=layer)

    def datum(
        self,
        point: tuple[float, float],
        direction: str = "down",
        label: str = "A",
        layer: str = "dim",
    ) -> None:
        draw_datum_triangle(self, point, direction=direction, label=label, layer=layer)

    def roughness(
        self,
        point: tuple[float, float],
        ra_value: str = "Ra 1.6",
        side: str = "top",
        machined: bool = True,
        layer: str = "dim",
    ) -> None:
        draw_surface_roughness(self, point, ra_value=ra_value, side=side, machined=machined, layer=layer)

    def section_cut(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        label: str = "A",
        arrow_side: str = "right",
    ) -> None:
        draw_section_cut_line(self, p1, p2, label=label, arrow_side=arrow_side)


class CadCanvas:
    """Top-level 2D CAD sheet controller backed by ezdxf R2018 with standard compliance & manifest capture."""

    def __init__(self, spec: TaskSpec, draw_frame: bool = True) -> None:
        self.spec = spec
        self.standard: DrawingStandard = get_standard(spec.standard)
        self.sheet_geom: SheetGeometry = self.standard.sheet_geometry(
            spec.sheet.size, spec.sheet.orientation, spec.domain
        )

        self.doc = ezdxf.new("R2018", setup=True)
        # Metric millimetres ($INSUNITS = 4, $MEASUREMENT = 1)
        self.doc.header["$INSUNITS"] = 4
        self.doc.header["$MEASUREMENT"] = 1
        self.doc.header["$LTSCALE"] = 1.0
        self.msp = self.doc.modelspace()

        self._setup_linetypes()
        self._setup_layers()
        self._setup_text_style()

        # Audit & metadata tracking
        self.views: dict[str, ViewPort] = {}
        self.content_entities: list[dict[str, Any]] = []
        self.text_records: list[dict[str, Any]] = []
        self.dim_records: list[dict[str, Any]] = []
        self.closed_profiles: list[dict[str, Any]] = []
        self.bom_items: list[BomItem] = list(spec.bom)
        self.projection_drawn: ProjectionMethod = spec.effective_projection()

        if draw_frame:
            self.standard.draw_frame_and_title_block(self, spec)

    def _setup_linetypes(self) -> None:
        patterns = {
            "DASHED": ("Dashed __ __ __", [6.0, 4.0, -2.0]),
            "CENTER": ("Center ____ _ ____", [14.0, 9.0, -1.5, 2.0, -1.5]),
            "PHANTOM": ("Phantom ____ _ _ ____", [16.0, 9.0, -1.5, 1.5, -1.5, 1.5, -1.5]),
            "DASHDOT": ("Dash dot ____ . ____", [10.0, 6.0, -1.5, 1.0, -1.5]),
            "DOT": ("Dot . . .", [2.5, 0.5, -2.0]),
        }
        for name, (desc, pattern) in patterns.items():
            if name not in self.doc.linetypes:
                self.doc.linetypes.add(name, pattern=pattern, description=desc)

    def _setup_layers(self) -> None:
        for lspec in self.standard.layers.values():
            if lspec.name not in self.doc.layers:
                layer = self.doc.layers.add(
                    lspec.name,
                    color=lspec.color_aci,
                    linetype=lspec.linetype,
                    lineweight=lspec.dxf_lineweight,
                )
            else:
                layer = self.doc.layers.get(lspec.name)
                layer.dxf.color = lspec.color_aci
                layer.dxf.linetype = lspec.linetype
                layer.dxf.lineweight = lspec.dxf_lineweight

    def _setup_text_style(self) -> None:
        if "CADFLOW_TEXT" not in self.doc.styles:
            self.doc.styles.add("CADFLOW_TEXT", font=self.standard.dxf_font)

    def _resolve_layer(self, semantic_or_name: str) -> str:
        if semantic_or_name in self.standard.layers:
            return self.standard.layers[semantic_or_name].name
        return semantic_or_name

    def _record_content(self, kind: str, layer_name: str, bbox: BBox2D, view: str = "") -> None:
        self.content_entities.append(
            {
                "kind": kind,
                "layer": layer_name,
                "view": view,
                "bbox": bbox.model_dump(),
            }
        )

    # --- Low-level Sheet-Space Primitives (coordinates in paper mm) ---

    def sheet_line(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        layer: str = "outline",
        view: str = "",
        track_content: bool = True,
    ) -> Any:
        lname = self._resolve_layer(layer)
        ent = self.msp.add_line(p1, p2, dxfattribs={"layer": lname})
        if track_content:
            bb = BBox2D(xmin=min(p1[0], p2[0]), ymin=min(p1[1], p2[1]), xmax=max(p1[0], p2[0]), ymax=max(p1[1], p2[1]))
            self._record_content("LINE", lname, bb, view)
        return ent

    def sheet_polyline(
        self,
        points: Sequence[tuple[float, float]],
        closed: bool = False,
        layer: str = "outline",
        view: str = "",
        track_content: bool = True,
        check_closed: bool = False,
        profile_name: str = "",
    ) -> Any:
        lname = self._resolve_layer(layer)
        pts = [(float(x), float(y)) for x, y in points]
        ent = self.msp.add_lwpolyline(pts, close=closed, dxfattribs={"layer": lname})
        if track_content and pts:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            bb = BBox2D(xmin=min(xs), ymin=min(ys), xmax=max(xs), ymax=max(ys))
            self._record_content("LWPOLYLINE", lname, bb, view)
        if check_closed:
            is_closed_geom = closed or (
                len(pts) >= 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3
            )
            self.closed_profiles.append(
                {
                    "name": profile_name or f"profile_{len(self.closed_profiles) + 1}",
                    "view": view,
                    "layer": lname,
                    "closed": is_closed_geom,
                    "vertex_count": len(pts),
                }
            )
        return ent

    def sheet_rect(
        self,
        xmin: float,
        ymin: float,
        xmax: float,
        ymax: float,
        layer: str = "outline",
        view: str = "",
        track_content: bool = True,
    ) -> Any:
        return self.sheet_polyline(
            [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)],
            closed=True,
            layer=layer,
            view=view,
            track_content=track_content,
        )

    def sheet_circle(
        self,
        center: tuple[float, float],
        radius: float,
        layer: str = "outline",
        view: str = "",
        track_content: bool = True,
    ) -> Any:
        lname = self._resolve_layer(layer)
        ent = self.msp.add_circle(center, radius, dxfattribs={"layer": lname})
        if track_content:
            bb = BBox2D(
                xmin=center[0] - radius,
                ymin=center[1] - radius,
                xmax=center[0] + radius,
                ymax=center[1] + radius,
            )
            self._record_content("CIRCLE", lname, bb, view)
        return ent

    def sheet_arc(
        self,
        center: tuple[float, float],
        radius: float,
        start_deg: float,
        end_deg: float,
        layer: str = "outline",
        view: str = "",
        track_content: bool = True,
    ) -> Any:
        lname = self._resolve_layer(layer)
        ent = self.msp.add_arc(center, radius, start_deg, end_deg, dxfattribs={"layer": lname})
        if track_content:
            span = (end_deg - start_deg) % 360.0
            if span <= 0:
                span = 360.0
            pts = [
                (
                    center[0] + radius * math.cos(math.radians(start_deg + span * i / 12.0)),
                    center[1] + radius * math.sin(math.radians(start_deg + span * i / 12.0)),
                )
                for i in range(13)
            ]
            bb = BBox2D(
                xmin=min(p[0] for p in pts),
                ymin=min(p[1] for p in pts),
                xmax=max(p[0] for p in pts),
                ymax=max(p[1] for p in pts),
            )
            self._record_content("ARC", lname, bb, view)
        return ent

    def sheet_solid(
        self,
        points: Sequence[tuple[float, float]],
        layer: str = "dim",
        view: str = "",
        track_content: bool = True,
    ) -> Any:
        lname = self._resolve_layer(layer)
        pts = [(float(x), float(y)) for x, y in points]
        if len(pts) == 3:
            ent = self.msp.add_solid([pts[0], pts[1], pts[2], pts[2]], dxfattribs={"layer": lname})
        else:
            # DXF SOLID swaps vertices 3 & 4 for bow-tie prevention; reorder for convex quad
            ent = self.msp.add_solid([pts[0], pts[1], pts[3], pts[2]], dxfattribs={"layer": lname})
        if track_content and pts:
            bb = BBox2D(
                xmin=min(p[0] for p in pts),
                ymin=min(p[1] for p in pts),
                xmax=max(p[0] for p in pts),
                ymax=max(p[1] for p in pts),
            )
            self._record_content("SOLID", lname, bb, view)
        return ent

    def sheet_hatch_polygon(
        self,
        points: Sequence[tuple[float, float]],
        angle_deg: float = 45.0,
        spacing_mm: float = 2.6,
        layer: str = "hatch",
        view: str = "",
        track_content: bool = True,
    ) -> Any:
        lname = self._resolve_layer(layer)
        pts = [(float(x), float(y)) for x, y in points]
        hatch = self.msp.add_hatch(dxfattribs={"layer": lname})
        # ANSI31 nominal spacing is ~3.175mm, scale proportionally to requested sheet spacing
        scale = max(0.2, spacing_mm / 3.175)
        hatch.set_pattern_fill("ANSI31", scale=scale, angle=angle_deg - 45.0)
        hatch.paths.add_polyline_path(pts, is_closed=True)
        # Store exact metadata via XDATA/app attribute helper (standard DXF pattern_angle + scale is already set)
        if track_content and pts:
            bb = BBox2D(
                xmin=min(p[0] for p in pts),
                ymin=min(p[1] for p in pts),
                xmax=max(p[0] for p in pts),
                ymax=max(p[1] for p in pts),
            )
            self._record_content("HATCH", lname, bb, view)
        return hatch

    def sheet_text(
        self,
        text: str,
        pos: tuple[float, float],
        height: float = 3.2,
        rotation: float = 0.0,
        align: str = "LEFT",
        layer: str = "text",
        view: str = "",
        track_content: bool = True,
    ) -> BBox2D | None:
        if not text:
            return None
        lname = self._resolve_layer(layer)
        al = _ALIGN_MAP.get(align.upper(), TextEntityAlignment.LEFT)
        ent = self.msp.add_text(
            text,
            dxfattribs={
                "layer": lname,
                "height": float(height),
                "rotation": float(rotation),
                "style": "CADFLOW_TEXT",
            },
        )
        ent.set_placement(pos, align=al)
        bb = _estimate_text_bbox(text, pos, height, rotation, align.upper())
        if track_content:
            self._record_content("TEXT", lname, bb, view)
            self.text_records.append(
                {
                    "text": text,
                    "height": float(height),
                    "rotation": float(rotation),
                    "layer": lname,
                    "view": view,
                    "bbox": bb.model_dump(),
                }
            )
        return bb

    # --- High-level Sheet Helpers ---

    def add_view(
        self,
        name: str,
        origin: tuple[float, float],
        scale: float | None = None,
        title: str = "",
    ) -> ViewPort:
        eff_scale = scale if scale is not None else self.spec.sheet.scale_ratio
        vp = ViewPort(canvas=self, name=name, origin=origin, scale=eff_scale, title=title)
        self.views[name] = vp
        return vp

    def create_orthographic_views(
        self,
        part_width: float,
        part_height: float,
        part_depth: float,
        scale: float | None = None,
        include_top: bool = True,
        include_side: bool = True,
        dim_margin_mm: float = 20.0,
        view_gap_mm: float = 32.0,
    ) -> tuple[dict[str, ViewPort], OrthoPlacement]:
        """Auto-create aligned First-Angle (GB/T) or Third-Angle (AS 1100) orthographic views."""
        proj = self.spec.effective_projection()
        if proj == ProjectionMethod.NONE:
            proj = self.standard.default_mech_projection
        eff_scale = scale if scale is not None else self.spec.sheet.scale_ratio
        placement = compute_orthographic_layout(
            self.sheet_geom,
            part_width=part_width,
            part_height=part_height,
            part_depth=part_depth,
            projection=proj,
            scale=eff_scale,
            include_top=include_top,
            include_side=include_side,
            dim_margin_mm=dim_margin_mm,
            view_gap_mm=view_gap_mm,
        )

        is_zh = self.standard.language == "zh"
        views: dict[str, ViewPort] = {}
        views["front"] = self.add_view(
            "front",
            placement.front_origin,
            scale=placement.scale,
            title="主视图" if is_zh else "FRONT VIEW",
        )
        if placement.top_origin is not None:
            views["top"] = self.add_view(
                "top",
                placement.top_origin,
                scale=placement.scale,
                title="俯视图" if is_zh else "TOP VIEW",
            )
        if placement.side_origin is not None:
            side_title = (
                ("左视图" if placement.side_name == "left" else "右视图")
                if is_zh
                else ("LEFT VIEW" if placement.side_name == "left" else "RIGHT VIEW")
            )
            views[placement.side_name] = self.add_view(
                placement.side_name,
                placement.side_origin,
                scale=placement.scale,
                title=side_title,
            )
        return views, placement

    def add_notes_block(
        self,
        notes: Sequence[str] | None = None,
        origin: tuple[float, float] | None = None,
        title: str | None = None,
        line_spacing: float = 5.2,
        text_height: float = 2.8,
    ) -> BBox2D | None:
        """Render technical notes (`技术要求` or `GENERAL NOTES`) cleanly in sheet space."""
        lines = list(notes) if notes is not None else (list(self.spec.notes) or self.standard.default_notes(self.spec.domain))
        if not lines:
            return None

        heading = title or ("技术要求:" if self.standard.language == "zh" else "GENERAL NOTES:")
        if origin is None:
            # Default: lower-left inside inner border, cleanly away from bottom-right title block
            ib = self.sheet_geom.inner_box
            total_h = (len(lines) + 1) * line_spacing + 4.0
            origin = (ib.xmin + 6.0, ib.ymin + total_h + 2.0)

        x0, y0 = origin
        self.sheet_text(heading, (x0, y0), height=text_height + 0.5, align="MIDDLE_LEFT", layer="text", view="notes")
        max_x = x0 + 60.0
        min_y = y0
        for idx, line in enumerate(lines, start=1):
            ly = y0 - idx * line_spacing
            tb = self.sheet_text(line, (x0, ly), height=text_height, align="MIDDLE_LEFT", layer="text", view="notes")
            if tb:
                max_x = max(max_x, tb.xmax)
                min_y = min(min_y, tb.ymin)
        return BBox2D(xmin=x0, ymin=min_y, xmax=max_x, ymax=y0 + text_height)

    def add_bom_table(
        self,
        items: Sequence[BomItem] | None = None,
        top_right: tuple[float, float] | None = None,
        title: str | None = None,
        row_h: float = 6.5,
    ) -> BBox2D | None:
        """Draw a neat BOM / Equipment Schedule table anchored at `top_right` inside the sheet border."""
        rows = list(items) if items is not None else list(self.bom_items)
        if not rows:
            return None

        is_zh = self.standard.language == "zh"
        headers = (
            [("序号", 11.0), ("位号", 18.0), ("名称", 36.0), ("规格/型号", 38.0), ("数量", 12.0)]
            if is_zh
            else [("ITEM", 11.0), ("TAG", 19.0), ("DESCRIPTION", 46.0), ("SPECIFICATION", 46.0), ("QTY", 11.0)]
        )
        total_w = sum(w for _, w in headers)
        table_title = title or ("设备与材料明细表" if is_zh else "EQUIPMENT & MATERIAL SCHEDULE")
        n_rows = len(rows) + 2  # title + header + data
        total_h = n_rows * row_h

        ib = self.sheet_geom.inner_box
        if top_right is None:
            x1 = ib.xmax - 3.0
            y1 = ib.ymax - 3.0
        else:
            x1, y1 = top_right
        x0 = x1 - total_w
        y0 = y1 - total_h

        # Outer border
        self.sheet_rect(x0, y0, x1, y1, layer="border", view="bom")
        # Title row
        self.sheet_line((x0, y1 - row_h), (x1, y1 - row_h), layer="border", view="bom")
        self.sheet_text(table_title, ((x0 + x1) / 2.0, y1 - row_h / 2.0), height=3.0, align="MIDDLE_CENTER", layer="text", view="bom")

        # Header & data rows
        header_y_bot = y1 - 2.0 * row_h
        self.sheet_line((x0, header_y_bot), (x1, header_y_bot), layer="border", view="bom")

        cx = x0
        for col_idx, (col_name, col_w) in enumerate(headers):
            if col_idx > 0:
                self.sheet_line((cx, y0), (cx, y1 - row_h), layer="border_thin", view="bom")
            self.sheet_text(col_name, (cx + col_w / 2.0, y1 - 1.5 * row_h), height=2.5, align="MIDDLE_CENTER", layer="text", view="bom")
            cx += col_w

        for r_idx, item in enumerate(rows):
            ry_top = header_y_bot - r_idx * row_h
            ry_bot = ry_top - row_h
            if r_idx < len(rows) - 1:
                self.sheet_line((x0, ry_bot), (x1, ry_bot), layer="border_thin", view="bom")
            cy = (ry_top + ry_bot) / 2.0
            vals = [str(item.item_no), item.tag or "-", item.name, item.spec or item.material or "-", f"{item.qty}"]
            cx = x0
            for (col_name, col_w), val in zip(headers, vals):
                align = "MIDDLE_CENTER" if col_w <= 20.0 else "MIDDLE_LEFT"
                tx = cx + col_w / 2.0 if align == "MIDDLE_CENTER" else cx + 1.8
                self.sheet_text(val[:26], (tx, cy), height=2.5, align=align, layer="text", view="bom")
                cx += col_w

        return BBox2D(xmin=x0, ymin=y0, xmax=x1, ymax=y1)

    def build_manifest(self) -> dict[str, Any]:
        """Build complete structured manifest for deterministic audit, BOM export, and visual cropping."""
        view_boxes = {}
        for name, vp in self.views.items():
            bb = vp.bbox()
            view_boxes[name] = {
                "title": vp.title,
                "origin": list(vp.origin),
                "scale": vp.scale,
                "bbox": bb.model_dump() if bb else None,
            }
        return {
            "task_id": self.spec.task_id,
            "standard": self.spec.standard.value,
            "domain": self.spec.domain.value,
            "projection": self.projection_drawn.value,
            "sheet": {
                "size": self.spec.sheet.size.value,
                "orientation": self.spec.sheet.orientation.value,
                "scale": self.spec.sheet.scale,
                "width_mm": self.sheet_geom.width,
                "height_mm": self.sheet_geom.height,
                "inner_box": self.sheet_geom.inner_box.model_dump(),
                "title_block_box": self.sheet_geom.title_block_box.model_dump(),
                "revision_table_box": (
                    self.sheet_geom.revision_table_box.model_dump()
                    if self.sheet_geom.revision_table_box
                    else None
                ),
                "forbidden_boxes": [b.model_dump() for b in self.sheet_geom.forbidden_boxes],
            },
            "layers": {
                ls.name: {
                    "semantic": ls.semantic,
                    "color_hex": ls.color_hex,
                    "dark_hex": ls.dark_hex,
                    "linetype": ls.linetype,
                    "lineweight_mm": ls.lineweight_mm,
                    "description": ls.description,
                }
                for ls in self.standard.layers.values()
            },
            "views": view_boxes,
            "dimensions": self.dim_records,
            "texts": self.text_records,
            "closed_profiles": self.closed_profiles,
            "content_entities": self.content_entities,
            "bom": [item.model_dump() for item in self.bom_items],
        }

    def save(self, dxf_path: str | Path, manifest_path: str | Path | None = None) -> tuple[Path, Path | None]:
        """Save the DXF file and optional audit manifest JSON."""
        dxf_target = Path(dxf_path)
        dxf_target.parent.mkdir(parents=True, exist_ok=True)
        self.doc.saveas(dxf_target)

        m_target: Path | None = None
        if manifest_path is not None:
            m_target = Path(manifest_path)
            m_target.parent.mkdir(parents=True, exist_ok=True)
            m_target.write_text(json.dumps(self.build_manifest(), ensure_ascii=False, indent=2), encoding="utf-8")
        return dxf_target, m_target
