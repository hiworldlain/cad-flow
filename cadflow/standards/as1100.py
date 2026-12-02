"""Australian Engineering Drawing Standards (AS 1100.101, AS 1100.201, AS 1100.301, AS 1101, AS 1102)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cadflow.models.review import BBox2D
from cadflow.models.spec import (
    DrawingDomain,
    Orientation,
    ProjectionMethod,
    SheetSize,
    StandardCode,
    TaskSpec,
)
from cadflow.standards.base import DrawingStandard, LayerSpec, SheetGeometry, get_sheet_dimensions

if TYPE_CHECKING:
    from cadflow.cad.canvas import CadCanvas


AS1100_LAYERS: dict[str, LayerSpec] = {
    "outline": LayerSpec("outline", "AS_OUTLINE", 7, "#111111", "#F8FAFC", "CONTINUOUS", 0.50, "Visible outlines (AS 1100.101 Type A)"),
    "thin": LayerSpec("thin", "AS_THIN", 8, "#262626", "#CBD5E1", "CONTINUOUS", 0.25, "Continuous thin lines (AS 1100.101 Type B)"),
    "hidden": LayerSpec("hidden", "AS_HIDDEN", 4, "#334155", "#93C5FD", "DASHED", 0.25, "Hidden outlines (AS 1100.101 Type E)"),
    "center": LayerSpec("center", "AS_CENTER", 1, "#C62828", "#F87171", "CENTER", 0.25, "Centre lines & symmetry axes (Type G)"),
    "phantom": LayerSpec("phantom", "AS_PHANTOM", 6, "#6D28D9", "#C4B5FD", "PHANTOM", 0.25, "Phantom / clearance outlines (Type K)"),
    "hatch": LayerSpec("hatch", "AS_HATCH", 9, "#4B5563", "#64748B", "CONTINUOUS", 0.18, "Section hatching"),
    "dim": LayerSpec("dim", "AS_DIM", 5, "#1565C0", "#38BDF8", "CONTINUOUS", 0.25, "Dimensions & tolerances"),
    "text": LayerSpec("text", "AS_TEXT", 7, "#111111", "#F1F5F9", "CONTINUOUS", 0.25, "Notes & annotations"),
    "border": LayerSpec("border", "AS_BORDER", 7, "#000000", "#E2E8F0", "CONTINUOUS", 0.70, "Sheet border & title block frame"),
    "border_thin": LayerSpec("border_thin", "AS_BORDER_THIN", 8, "#1F2937", "#94A3B8", "CONTINUOUS", 0.25, "Zone grid & title block dividers"),
    "wall": LayerSpec("wall", "AS_WALL", 7, "#111111", "#F8FAFC", "CONTINUOUS", 0.50, "Architectural walls & columns (AS 1100.301)"),
    "door_window": LayerSpec("door_window", "AS_DOOR_WIN", 5, "#1D4ED8", "#60A5FA", "CONTINUOUS", 0.25, "Doors, swings & glazing"),
    "grid": LayerSpec("grid", "AS_GRID", 1, "#B91C1C", "#FB7185", "CENTER", 0.18, "Structural reference grid"),
    "equipment": LayerSpec("equipment", "AS_EQUIP", 3, "#0F766E", "#2DD4BF", "CONTINUOUS", 0.35, "Plant & equipment footprints"),
    "piping": LayerSpec("piping", "AS_PIPE_MAIN", 5, "#0369A1", "#38BDF8", "CONTINUOUS", 0.50, "Primary process piping (AS 1101)"),
    "piping_sec": LayerSpec("piping_sec", "AS_PIPE_SEC", 8, "#475569", "#94A3B8", "DASHED", 0.25, "Utility / instrument signal lines"),
    "instrument": LayerSpec("instrument", "AS_INSTR", 6, "#7C3AED", "#C084FC", "CONTINUOUS", 0.25, "Process instrumentation"),
    "elec_power": LayerSpec("elec_power", "AS_ELEC_PWR", 1, "#B91C1C", "#FB7185", "CONTINUOUS", 0.50, "Power circuits (AS 1102)"),
    "elec_ctrl": LayerSpec("elec_ctrl", "AS_ELEC_CTRL", 5, "#1D4ED8", "#60A5FA", "CONTINUOUS", 0.25, "Control circuits"),
    "elec_pe": LayerSpec("elec_pe", "AS_ELEC_PE", 3, "#15803D", "#4ADE80", "DASHDOT", 0.25, "Protective earth (PE)"),
    "symbol": LayerSpec("symbol", "AS_SYMBOL", 7, "#1F2937", "#CBD5E1", "CONTINUOUS", 0.25, "Graphical symbols & legends"),
}


class AS1100Standard(DrawingStandard):
    """Australian Standard AS 1100 (.101/.201/.301) implementation with Third-Angle projection & Revision Table."""

    code = StandardCode.AS_1100
    display_name = "Australian Standard AS 1100"
    default_mech_projection = ProjectionMethod.THIRD_ANGLE
    font_family = "DejaVu Sans"
    dxf_font = "Arial"
    language = "en"
    layers = AS1100_LAYERS

    def standard_reference(self, domain: DrawingDomain) -> str:
        mapping = {
            DrawingDomain.MECHANICAL: "AS 1100.101 / AS 1100.201",
            DrawingDomain.ARCHITECTURAL: "AS 1100.101 / AS 1100.301",
            DrawingDomain.PID: "AS 1100.101 / AS 1101",
            DrawingDomain.ELECTRICAL: "AS 1100.101 / AS 1102",
        }
        return mapping[domain]

    def default_notes(self, domain: DrawingDomain) -> list[str]:
        if domain == DrawingDomain.MECHANICAL:
            return [
                "1. ALL DIMENSIONS IN MILLIMETRES UNLESS OTHERWISE NOTED.",
                "2. DO NOT SCALE FROM DRAWING. THIRD ANGLE PROJECTION (AS 1100.201).",
                "3. GENERAL TOLERANCES TO ISO 2768-mK. BREAK ALL SHARP EDGES 0.5x45 DEG.",
            ]
        if domain == DrawingDomain.ARCHITECTURAL:
            return [
                "1. ALL DIMENSIONS IN MILLIMETRES UNLESS OTHERWISE NOTED (LEVELS IN METRES).",
                "2. DO NOT SCALE FROM DRAWING. VERIFY ALL DIMENSIONS ON SITE PRIOR TO CONSTRUCTION.",
                "3. DRAWN IN ACCORDANCE WITH AS 1100.301.",
            ]
        if domain == DrawingDomain.PID:
            return [
                "1. SCHEMATIC DIAGRAM ONLY - NOT TO SCALE (NTS).",
                "2. GRAPHICAL SYMBOLS IN ACCORDANCE WITH AS 1101 & ISA-5.1.",
                "3. REFER TO EQUIPMENT & VALVE SCHEDULE FOR LINE SPECIFICATIONS.",
            ]
        return [
            "1. ELECTRICAL SYMBOLS IN ACCORDANCE WITH AS 1102 / IEC 60617.",
            "2. ALL CONDUCTORS AND EARTHING SHALL COMPLY WITH AS/NZS 3000.",
        ]

    def sheet_geometry(
        self, size: SheetSize, orientation: Orientation, domain: DrawingDomain
    ) -> SheetGeometry:
        w, h = get_sheet_dimensions(size, orientation)
        # AS 1100.101: left filing margin 20mm (15mm on A4), others 10mm; plus 5mm zone border inside
        margin_left = 15.0 if size == SheetSize.A4 else 20.0
        margin_other = 10.0
        zone_band = 5.0
        inner = BBox2D(
            xmin=margin_left + zone_band,
            ymin=margin_other + zone_band,
            xmax=w - margin_other - zone_band,
            ymax=h - margin_other - zone_band,
        )

        # AS 1100 Title block at bottom-right + Revision table stacked directly above it
        tb_w = 175.0 if inner.width >= 260.0 else min(150.0, inner.width * 0.72)
        tb_h = 46.0 if inner.height >= 210.0 else 38.0
        rev_h = 18.0 if inner.height >= 210.0 else 14.0

        tb = BBox2D(xmin=inner.xmax - tb_w, ymin=inner.ymin, xmax=inner.xmax, ymax=inner.ymin + tb_h)
        rev_box = BBox2D(xmin=tb.xmin, ymin=tb.ymax, xmax=tb.xmax, ymax=tb.ymax + rev_h)

        usable = BBox2D(
            xmin=inner.xmin + 6.0,
            ymin=inner.ymin + 6.0,
            xmax=inner.xmax - 6.0,
            ymax=inner.ymax - 6.0,
        )
        return SheetGeometry(
            width=w,
            height=h,
            margin_left=margin_left,
            margin_right=margin_other,
            margin_top=margin_other,
            margin_bottom=margin_other,
            inner_box=inner,
            title_block_box=tb,
            revision_table_box=rev_box,
            forbidden_boxes=[tb, rev_box],
            usable_box=usable,
        )

    def draw_frame_and_title_block(self, canvas: "CadCanvas", spec: TaskSpec) -> None:
        geom = self.sheet_geometry(spec.sheet.size, spec.sheet.orientation, spec.domain)
        ib = geom.inner_box
        zone_band = 5.0
        ob = BBox2D(
            xmin=ib.xmin - zone_band,
            ymin=ib.ymin - zone_band,
            xmax=ib.xmax + zone_band,
            ymax=ib.ymax + zone_band,
        )

        # 1. Trimmed paper edge
        canvas.sheet_rect(0.0, 0.0, geom.width, geom.height, layer="border_thin", track_content=False)
        # 2. AS 1100.101 outer zone border & thick inner drawing border
        canvas.sheet_rect(ob.xmin, ob.ymin, ob.xmax, ob.ymax, layer="border_thin", track_content=False)
        canvas.sheet_rect(ib.xmin, ib.ymin, ib.xmax, ib.ymax, layer="border", track_content=False)

        # 3. Alphanumeric border reference grid (1..6 horizontally, A..D vertically)
        n_cols = 6 if ib.width >= 300.0 else 4
        n_rows = 4 if ib.height >= 200.0 else 3
        col_w = ib.width / n_cols
        row_h = ib.height / n_rows

        for i in range(n_cols):
            cx = ib.xmin + (i + 0.5) * col_w
            label = str(i + 1)
            canvas.sheet_text(label, (cx, ob.ymax - zone_band / 2.0), height=2.5, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text(label, (cx, ob.ymin + zone_band / 2.0), height=2.5, align="MIDDLE_CENTER", layer="text", track_content=False)
            if i > 0:
                vx = ib.xmin + i * col_w
                canvas.sheet_line((vx, ob.ymax), (vx, ib.ymax), layer="border_thin", track_content=False)
                canvas.sheet_line((vx, ob.ymin), (vx, ib.ymin), layer="border_thin", track_content=False)

        for j in range(n_rows):
            cy = ib.ymax - (j + 0.5) * row_h
            label = chr(ord("A") + j)
            canvas.sheet_text(label, (ob.xmin + zone_band / 2.0, cy), height=2.5, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text(label, (ob.xmax - zone_band / 2.0, cy), height=2.5, align="MIDDLE_CENTER", layer="text", track_content=False)
            if j > 0:
                hy = ib.ymax - j * row_h
                canvas.sheet_line((ob.xmin, hy), (ib.xmin, hy), layer="border_thin", track_content=False)
                canvas.sheet_line((ob.xmax, hy), (ib.xmax, hy), layer="border_thin", track_content=False)

        # Centering marks
        mx = (ib.xmin + ib.xmax) / 2.0
        my = (ib.ymin + ib.ymax) / 2.0
        canvas.sheet_line((mx, ib.ymax), (mx, ib.ymax - 4.0), layer="border", track_content=False)
        canvas.sheet_line((mx, ib.ymin), (mx, ib.ymin + 4.0), layer="border", track_content=False)
        canvas.sheet_line((ib.xmin, my), (ib.xmin + 4.0, my), layer="border", track_content=False)
        canvas.sheet_line((ib.xmax, my), (ib.xmax - 4.0, my), layer="border", track_content=False)

        # 4. AS 1100 Title block & stacked Revision table
        self._draw_title_block(canvas, spec, geom.title_block_box)
        if geom.revision_table_box is not None:
            self._draw_revision_table(canvas, spec, geom.revision_table_box)

    def _draw_title_block(self, canvas: "CadCanvas", spec: TaskSpec, tb: BBox2D) -> None:
        meta = spec.metadata
        x0, y0, x1, y1 = tb.xmin, tb.ymin, tb.xmax, tb.ymax
        sx = tb.width / 175.0
        sy = tb.height / 46.0

        def px(dx: float) -> float:
            return x0 + dx * sx

        def py(dy: float) -> float:
            return y0 + dy * sy

        canvas.sheet_rect(x0, y0, x1, y1, layer="border", track_content=False)

        # Vertical columns: [0..56] Standard/Projection/Sign-off, [56..135] Project/Title, [135..175] Dwg No / Scale / Rev
        canvas.sheet_line((px(56), y0), (px(56), y1), layer="border", track_content=False)
        canvas.sheet_line((px(135), y0), (px(135), y1), layer="border", track_content=False)

        fs_lbl = max(1.8, 2.0 * sy)
        fs_val = max(2.4, 2.7 * sy)

        # --- LEFT COLUMN (0..56) ---
        # Top box (y=26..46): Standard notice & Third-Angle projection symbol
        canvas.sheet_line((x0, py(26)), (px(56), py(26)), layer="border_thin", track_content=False)
        proj = spec.effective_projection()
        if proj != ProjectionMethod.NONE:
            proj_txt = "THIRD ANGLE PROJECTION" if proj == ProjectionMethod.THIRD_ANGLE else "FIRST ANGLE PROJECTION"
            canvas.sheet_text(proj_txt, (px(28), py(42.5)), height=fs_lbl * 0.95, align="MIDDLE_CENTER", layer="text", track_content=False)
            self.draw_projection_symbol(canvas, px(28), py(33.5), proj, size=8.5 * sy, layer_semantic="border_thin")
        else:
            canvas.sheet_text("DO NOT SCALE DRAWING", (px(28), py(40.0)), height=fs_lbl * 1.05, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text("ALL DIMENSIONS IN mm", (px(28), py(33.5)), height=fs_lbl * 1.05, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text(self.standard_reference(spec.domain), (px(28), py(28.5)), height=fs_lbl * 0.95, align="MIDDLE_CENTER", layer="text", track_content=False)

        # Lower sign-off rows (y=0..26): DRAWN / CHECKED / APPROVED / DATE
        for ry in [6.5, 13.0, 19.5]:
            canvas.sheet_line((x0, py(ry)), (px(56), py(ry)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(20), y0), (px(20), py(26)), layer="border_thin", track_content=False)

        sign_rows = [
            (19.5, "DRAWN", meta.drawn_by),
            (13.0, "CHECKED", meta.checked_by or "-"),
            (6.5, "APPROVED", meta.approved_by or "-"),
            (0.0, "DATE", meta.date),
        ]
        for y_base, lbl, val in sign_rows:
            cy = py(y_base + 3.25)
            canvas.sheet_text(lbl, (px(10), cy), height=fs_lbl, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text(val[:14], (px(38), cy), height=fs_val * 0.88, align="MIDDLE_CENTER", layer="text", track_content=False)

        # --- MIDDLE COLUMN (56..135) ---
        canvas.sheet_line((px(56), py(33)), (px(135), py(33)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(56), py(11)), (px(135), py(11)), layer="border_thin", track_content=False)

        canvas.sheet_text("PROJECT / CLIENT", (px(58), py(43.2)), height=fs_lbl * 0.9, align="MIDDLE_LEFT", layer="text", track_content=False)
        canvas.sheet_text((meta.project or meta.client or "CAD-FLOW ENGINEERING").upper(), (px(95.5), py(37.5)), height=fs_val * 0.95, align="MIDDLE_CENTER", layer="text", track_content=False)

        canvas.sheet_text("DRAWING TITLE", (px(58), py(30.3)), height=fs_lbl * 0.9, align="MIDDLE_LEFT", layer="text", track_content=False)
        title_upper = meta.title.upper()
        title_max_w = 73.0 * sx
        title_h = min(max(3.4, 4.0 * sy), title_max_w / max(1.0, len(title_upper) * 0.60))
        title_h = max(2.4, title_h)
        canvas.sheet_text(title_upper, (px(95.5), py(22.5)), height=title_h, align="MIDDLE_CENTER", layer="text", track_content=False)
        if meta.subtitle:
            sub_h = min(fs_val * 0.85, title_max_w / max(1.0, len(meta.subtitle) * 0.58))
            canvas.sheet_text(meta.subtitle, (px(95.5), py(15.0)), height=max(1.9, sub_h), align="MIDDLE_CENTER", layer="text", track_content=False)

        # Bottom strip of middle column: Material / Standard
        canvas.sheet_line((px(96), y0), (px(96), py(11)), layer="border_thin", track_content=False)
        canvas.sheet_text("MATERIAL / SPEC", (px(58), py(8.5)), height=fs_lbl * 0.85, align="MIDDLE_LEFT", layer="text", track_content=False)
        canvas.sheet_text(meta.material or "AS NOTED", (px(76), py(3.8)), height=fs_val * 0.85, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text("STANDARD", (px(98), py(8.5)), height=fs_lbl * 0.85, align="MIDDLE_LEFT", layer="text", track_content=False)
        canvas.sheet_text(self.standard_reference(spec.domain), (px(115.5), py(3.8)), height=fs_lbl * 1.0, align="MIDDLE_CENTER", layer="text", track_content=False)

        # --- RIGHT COLUMN (135..175) ---
        canvas.sheet_line((px(135), py(30)), (x1, py(30)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(135), py(15)), (x1, py(15)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(157), y0), (px(157), py(30)), layer="border_thin", track_content=False)

        canvas.sheet_text("DRAWING NO.", (px(137), py(43.2)), height=fs_lbl * 0.9, align="MIDDLE_LEFT", layer="text", track_content=False)
        canvas.sheet_text(meta.drawing_no, (px(155), py(36.0)), height=max(3.0, 3.4 * sy), align="MIDDLE_CENTER", layer="text", track_content=False)

        canvas.sheet_text("SCALE", (px(137), py(27.5)), height=fs_lbl * 0.85, align="MIDDLE_LEFT", layer="text", track_content=False)
        canvas.sheet_text(spec.sheet.scale, (px(146), py(20.5)), height=fs_val * 0.95, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text("SIZE", (px(159), py(27.5)), height=fs_lbl * 0.85, align="MIDDLE_LEFT", layer="text", track_content=False)
        canvas.sheet_text(spec.sheet.size.value, (px(166), py(20.5)), height=fs_val * 0.95, align="MIDDLE_CENTER", layer="text", track_content=False)

        canvas.sheet_text("REV", (px(137), py(12.5)), height=fs_lbl * 0.85, align="MIDDLE_LEFT", layer="text", track_content=False)
        canvas.sheet_text(meta.rev, (px(146), py(5.5)), height=fs_val * 1.1, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text("SHEET", (px(159), py(12.5)), height=fs_lbl * 0.85, align="MIDDLE_LEFT", layer="text", track_content=False)
        canvas.sheet_text(f"{meta.sheet_index} OF {meta.sheet_total}", (px(166), py(5.5)), height=fs_val * 0.85, align="MIDDLE_CENTER", layer="text", track_content=False)

    def _draw_revision_table(self, canvas: "CadCanvas", spec: TaskSpec, rb: BBox2D) -> None:
        """Draw AS 1100 revision history table stacked directly above the title block."""
        x0, y0, x1, y1 = rb.xmin, rb.ymin, rb.xmax, rb.ymax
        sx = rb.width / 175.0
        sy = rb.height / 18.0

        def px(dx: float) -> float:
            return x0 + dx * sx

        def py(dy: float) -> float:
            return y0 + dy * sy

        canvas.sheet_rect(x0, y0, x1, y1, layer="border", track_content=False)
        # 3 rows (header at bottom per AS 1100 upward-growing revision table, or top header — top header is cleanest to read)
        for ry in [6.0, 12.0]:
            canvas.sheet_line((x0, py(ry)), (x1, py(ry)), layer="border_thin", track_content=False)
        for vx in [16, 44, 130, 153]:
            canvas.sheet_line((px(vx), y0), (px(vx), y1), layer="border_thin", track_content=False)

        fs = max(1.9, 2.2 * sy)
        cols = [(8, "REV"), (30, "DATE"), (87, "DESCRIPTION"), (141.5, "BY"), (164, "CHK")]
        for cx, title in cols:
            canvas.sheet_text(title, (px(cx), py(15.0)), height=fs, align="MIDDLE_CENTER", layer="text", track_content=False)

        revs = spec.metadata.revisions
        if not revs:
            entries = [(spec.metadata.rev, spec.metadata.date, "ISSUED FOR REVIEW", spec.metadata.drawn_by[:11], spec.metadata.checked_by[:11])]
        else:
            entries = [(r.rev, r.date, r.description, r.author[:11], r.checker[:11]) for r in revs[-2:]]

        row_ys = [9.0, 3.0]
        for idx, (rv, dt_s, desc, by, chk) in enumerate(entries[:2]):
            cy = py(row_ys[idx])
            canvas.sheet_text(rv, (px(8), cy), height=fs, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text(dt_s, (px(30), cy), height=fs * 0.9, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text(desc[:34], (px(46), cy), height=fs * 0.9, align="MIDDLE_LEFT", layer="text", track_content=False)
            canvas.sheet_text(by, (px(141.5), cy), height=fs * 0.9, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text(chk, (px(164), cy), height=fs * 0.9, align="MIDDLE_CENTER", layer="text", track_content=False)
