"""Base engineering drawing standard abstractions (ISO sheet sizes, layers, geometry)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from cadflow.models.review import BBox2D
from cadflow.models.spec import DrawingDomain, Orientation, ProjectionMethod, SheetSize, StandardCode, TaskSpec

if TYPE_CHECKING:
    from cadflow.cad.canvas import CadCanvas


# ISO 216 standard trimmed sheet dimensions (width, height) in landscape orientation (mm)
ISO_SHEET_LANDSCAPE_MM: dict[SheetSize, tuple[float, float]] = {
    SheetSize.A4: (297.0, 210.0),
    SheetSize.A3: (420.0, 297.0),
    SheetSize.A2: (594.0, 420.0),
    SheetSize.A1: (841.0, 594.0),
    SheetSize.A0: (1189.0, 841.0),
}


def get_sheet_dimensions(size: SheetSize, orientation: Orientation) -> tuple[float, float]:
    """Return (width_mm, height_mm) for an ISO sheet size and orientation."""
    w, h = ISO_SHEET_LANDSCAPE_MM[size]
    if orientation == Orientation.PORTRAIT:
        return (h, w)
    return (w, h)


@dataclass(frozen=True)
class LayerSpec:
    """Definition of a standard CAD layer with print and CAD-dark rendering properties."""

    semantic: str
    name: str
    color_aci: int
    color_hex: str
    dark_hex: str
    linetype: str = "CONTINUOUS"
    lineweight_mm: float = 0.25
    description: str = ""

    @property
    def dxf_lineweight(self) -> int:
        """DXF lineweight in hundredths of a millimetre (valid standard values)."""
        valid = [0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100]
        target = int(round(self.lineweight_mm * 100))
        return min(valid, key=lambda v: abs(v - target))


@dataclass
class SheetGeometry:
    """Exact sheet coordinate geometry in millimetres (origin at bottom-left of trimmed paper)."""

    width: float
    height: float
    margin_left: float
    margin_right: float
    margin_top: float
    margin_bottom: float
    inner_box: BBox2D
    title_block_box: BBox2D
    revision_table_box: BBox2D | None = None
    forbidden_boxes: list[BBox2D] = field(default_factory=list)
    usable_box: BBox2D = field(default_factory=lambda: BBox2D(xmin=0, ymin=0, xmax=0, ymax=0))


class DrawingStandard(ABC):
    """Abstract base class for engineering drawing standards (GB/T, AS 1100, etc.)."""

    code: StandardCode
    display_name: str
    default_mech_projection: ProjectionMethod
    font_family: str
    dxf_font: str
    language: str  # "zh" | "en"
    layers: dict[str, LayerSpec]

    def layer(self, semantic: str) -> LayerSpec:
        if semantic in self.layers:
            return self.layers[semantic]
        return self.layers["thin"]

    def layer_name(self, semantic: str) -> str:
        return self.layer(semantic).name

    def layer_by_dxf_name(self, dxf_name: str) -> LayerSpec | None:
        for spec in self.layers.values():
            if spec.name == dxf_name:
                return spec
        return None

    def valid_layer_names(self) -> set[str]:
        return {spec.name for spec in self.layers.values()}

    @abstractmethod
    def sheet_geometry(
        self, size: SheetSize, orientation: Orientation, domain: DrawingDomain
    ) -> SheetGeometry:
        """Compute exact border, title block, and usable drawing area boxes."""

    @abstractmethod
    def draw_frame_and_title_block(self, canvas: "CadCanvas", spec: TaskSpec) -> None:
        """Draw standard border, centering/zone marks, title block, revision table, and projection symbol."""

    @abstractmethod
    def default_notes(self, domain: DrawingDomain) -> list[str]:
        """Return standard default technical notes for a domain."""

    @abstractmethod
    def standard_reference(self, domain: DrawingDomain) -> str:
        """Return cited standard number for the given domain."""

    def draw_projection_symbol(
        self,
        canvas: "CadCanvas",
        cx: float,
        cy: float,
        projection: ProjectionMethod,
        size: float = 8.0,
        layer_semantic: str = "border",
    ) -> None:
        """Draw standard ISO 128-30 / GB/T / AS 1100 projection cone symbol centered at (cx, cy).

        First-angle (GB/T): truncated cone on LEFT (small end left, large end right), circles on RIGHT.
        Third-angle (AS 1100): concentric circles on LEFT, truncated cone on RIGHT (small end left, large end right).
        """
        if projection == ProjectionMethod.NONE:
            return

        r_big = size * 0.42
        r_small = size * 0.21
        cone_len = size * 0.85
        gap = size * 0.45
        total_w = cone_len + gap + 2 * r_big
        left_x = cx - total_w / 2.0

        if projection == ProjectionMethod.FIRST_ANGLE:
            cone_x0 = left_x
            cone_x1 = cone_x0 + cone_len
            circ_cx = cone_x1 + gap + r_big
        else:
            # Third-angle: circles on left, cone on right (small end faces left toward circles)
            circ_cx = left_x + r_big
            cone_x0 = circ_cx + r_big + gap
            cone_x1 = cone_x0 + cone_len

        # Truncated cone trapezoid (small end at cone_x0, large end at cone_x1)
        pts = [
            (cone_x0, cy - r_small),
            (cone_x1, cy - r_big),
            (cone_x1, cy + r_big),
            (cone_x0, cy + r_small),
        ]
        canvas.sheet_polyline(pts, closed=True, layer=layer_semantic, track_content=False)

        # Concentric circles
        canvas.sheet_circle((circ_cx, cy), r_big, layer=layer_semantic, track_content=False)
        canvas.sheet_circle((circ_cx, cy), r_small, layer=layer_semantic, track_content=False)

        # Centerlines through symbol
        pad = size * 0.18
        canvas.sheet_line(
            (min(cone_x0, circ_cx - r_big) - pad, cy),
            (max(cone_x1, circ_cx + r_big) + pad, cy),
            layer="center",
            track_content=False,
        )
        canvas.sheet_line(
            (circ_cx, cy - r_big - pad),
            (circ_cx, cy + r_big + pad),
            layer="center",
            track_content=False,
        )
