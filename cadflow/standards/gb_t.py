"""Chinese National Engineering Drawing Standards (GB/T 14689, 10609.1, 4457.4, 4458, 50001)."""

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


GB_T_LAYERS: dict[str, LayerSpec] = {
    "outline": LayerSpec("outline", "GB_OUTLINE", 7, "#111111", "#F8FAFC", "CONTINUOUS", 0.50, "粗实线 / 可见轮廓线"),
    "thin": LayerSpec("thin", "GB_THIN", 8, "#262626", "#CBD5E1", "CONTINUOUS", 0.25, "细实线 / 过渡线与引线"),
    "hidden": LayerSpec("hidden", "GB_HIDDEN", 4, "#334155", "#93C5FD", "DASHED", 0.25, "细虚线 / 不可见轮廓线"),
    "center": LayerSpec("center", "GB_CENTER", 1, "#C62828", "#F87171", "CENTER", 0.25, "细点画线 / 中心线与对称轴"),
    "phantom": LayerSpec("phantom", "GB_PHANTOM", 6, "#6D28D9", "#C4B5FD", "PHANTOM", 0.25, "双点画线 / 假想轮廓与检修包络"),
    "hatch": LayerSpec("hatch", "GB_HATCH", 9, "#4B5563", "#64748B", "CONTINUOUS", 0.18, "剖面线 / 填充图案"),
    "dim": LayerSpec("dim", "GB_DIM", 5, "#1565C0", "#38BDF8", "CONTINUOUS", 0.25, "尺寸标注与公差"),
    "text": LayerSpec("text", "GB_TEXT", 7, "#111111", "#F1F5F9", "CONTINUOUS", 0.25, "文字说明与技术要求"),
    "border": LayerSpec("border", "GB_BORDER", 7, "#000000", "#E2E8F0", "CONTINUOUS", 0.70, "图框与标题栏"),
    "border_thin": LayerSpec("border_thin", "GB_BORDER_THIN", 8, "#1F2937", "#94A3B8", "CONTINUOUS", 0.25, "标题栏内格线与裁剪线"),
    "wall": LayerSpec("wall", "GB_WALL", 7, "#111111", "#F8FAFC", "CONTINUOUS", 0.50, "建筑墙体与结构柱"),
    "door_window": LayerSpec("door_window", "GB_DOOR_WIN", 5, "#1D4ED8", "#60A5FA", "CONTINUOUS", 0.25, "门窗与开启弧"),
    "grid": LayerSpec("grid", "GB_GRID", 1, "#B91C1C", "#FB7185", "CENTER", 0.18, "定位轴网与轴号气泡"),
    "equipment": LayerSpec("equipment", "GB_EQUIP", 3, "#0F766E", "#2DD4BF", "CONTINUOUS", 0.35, "设备轮廓与基础"),
    "piping": LayerSpec("piping", "GB_PIPE_MAIN", 5, "#0369A1", "#38BDF8", "CONTINUOUS", 0.50, "主工艺管道"),
    "piping_sec": LayerSpec("piping_sec", "GB_PIPE_SEC", 8, "#475569", "#94A3B8", "DASHED", 0.25, "辅助管路与信号线"),
    "instrument": LayerSpec("instrument", "GB_INSTR", 6, "#7C3AED", "#C084FC", "CONTINUOUS", 0.25, "仪表与控制回路"),
    "elec_power": LayerSpec("elec_power", "GB_ELEC_PWR", 1, "#B91C1C", "#FB7185", "CONTINUOUS", 0.50, "一次强电主回路"),
    "elec_ctrl": LayerSpec("elec_ctrl", "GB_ELEC_CTRL", 5, "#1D4ED8", "#60A5FA", "CONTINUOUS", 0.25, "二次控制回路"),
    "elec_pe": LayerSpec("elec_pe", "GB_ELEC_PE", 3, "#15803D", "#4ADE80", "DASHDOT", 0.25, "保护接地线 PE"),
    "symbol": LayerSpec("symbol", "GB_SYMBOL", 7, "#1F2937", "#CBD5E1", "CONTINUOUS", 0.25, "通用工程符号与图例"),
}


class GBTStandard(DrawingStandard):
    """GB/T (中国国家标准) implementation for mechanical, architectural, P&ID, and electrical drawings."""

    code = StandardCode.GB_T
    display_name = "中国国家标准 GB/T"
    default_mech_projection = ProjectionMethod.FIRST_ANGLE
    font_family = "Noto Sans CJK SC"
    dxf_font = "SimHei"
    language = "zh"
    layers = GB_T_LAYERS

    def standard_reference(self, domain: DrawingDomain) -> str:
        mapping = {
            DrawingDomain.MECHANICAL: "GB/T 14689 / GB/T 4458 / GB/T 10609.1",
            DrawingDomain.ARCHITECTURAL: "GB/T 50001 / GB/T 50104",
            DrawingDomain.PID: "HG/T 20519 / GB/T 2625",
            DrawingDomain.ELECTRICAL: "GB/T 4728 / GB/T 6988",
        }
        return mapping[domain]

    def default_notes(self, domain: DrawingDomain) -> list[str]:
        if domain == DrawingDomain.MECHANICAL:
            return [
                "1. 未注尺寸公差按 GB/T 1804-m 级执行；",
                "2. 未注倒角均为 C1，锐边去毛刺；",
                "3. 尺寸单位均为毫米 (mm)，采用第一角画法。",
            ]
        if domain == DrawingDomain.ARCHITECTURAL:
            return [
                "1. 本图尺寸除标高以米 (m) 计外，其余均以毫米 (mm) 计；",
                "2. 图中定位轴线编号按 GB/T 50001 执行；",
                "3. 设备安装及检修通道须符合现场安全与施工规范。",
            ]
        if domain == DrawingDomain.PID:
            return [
                "1. 本工艺流程图按 HG/T 20519 编制，示意设备及管路逻辑关系；",
                "2. 阀门及仪表位号见明细表，现场安装按施工详图执行。",
            ]
        return [
            "1. 电气符号与文字符号按 GB/T 4728 及 GB/T 5094 执行；",
            "2. 所有金属外壳须可靠接入保护接地排 (PE)。",
        ]

    def sheet_geometry(
        self, size: SheetSize, orientation: Orientation, domain: DrawingDomain
    ) -> SheetGeometry:
        w, h = get_sheet_dimensions(size, orientation)
        # GB/T 14689: binding margin a=25mm; non-binding margin c=10mm (A0-A2) or 5mm (A3-A4)
        margin_left = 25.0
        c = 10.0 if size in {SheetSize.A0, SheetSize.A1, SheetSize.A2} else 5.0
        inner = BBox2D(xmin=margin_left, ymin=c, xmax=w - c, ymax=h - c)

        # GB/T 10609.1 mechanical title block: 180 x 56 mm (compact on A4)
        if domain == DrawingDomain.MECHANICAL:
            tb_w = 180.0 if inner.width >= 260.0 else min(160.0, inner.width * 0.72)
            tb_h = 56.0 if inner.height >= 220.0 else 44.0
        else:
            # GB/T 50001 engineering title block: 180 x 44 mm
            tb_w = 180.0 if inner.width >= 260.0 else min(160.0, inner.width * 0.72)
            tb_h = 44.0 if inner.height >= 220.0 else 38.0

        tb = BBox2D(xmin=inner.xmax - tb_w, ymin=inner.ymin, xmax=inner.xmax, ymax=inner.ymin + tb_h)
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
            margin_right=c,
            margin_top=c,
            margin_bottom=c,
            inner_box=inner,
            title_block_box=tb,
            revision_table_box=None,
            forbidden_boxes=[tb],
            usable_box=usable,
        )

    def draw_frame_and_title_block(self, canvas: "CadCanvas", spec: TaskSpec) -> None:
        geom = self.sheet_geometry(spec.sheet.size, spec.sheet.orientation, spec.domain)
        ib = geom.inner_box

        # 1. Outer trim line (thin)
        canvas.sheet_rect(0.0, 0.0, geom.width, geom.height, layer="border_thin", track_content=False)
        # 2. Inner drawing border (thick 0.70 mm)
        canvas.sheet_rect(ib.xmin, ib.ymin, ib.xmax, ib.ymax, layer="border", track_content=False)

        # 3. GB/T 14689 centering marks (对中符号: extending 5mm inward from border midpoints)
        mx = (ib.xmin + ib.xmax) / 2.0
        my = (ib.ymin + ib.ymax) / 2.0
        tick = 5.0
        canvas.sheet_line((mx, ib.ymax), (mx, ib.ymax - tick), layer="border", track_content=False)
        canvas.sheet_line((mx, ib.ymin), (mx, ib.ymin + tick), layer="border", track_content=False)
        canvas.sheet_line((ib.xmin, my), (ib.xmin + tick, my), layer="border", track_content=False)
        canvas.sheet_line((ib.xmax, my), (ib.xmax - tick, my), layer="border", track_content=False)

        # 4. Title block
        if spec.domain == DrawingDomain.MECHANICAL:
            self._draw_mechanical_title_block(canvas, spec, geom.title_block_box)
        else:
            self._draw_engineering_title_block(canvas, spec, geom.title_block_box)

    def _draw_mechanical_title_block(
        self, canvas: "CadCanvas", spec: TaskSpec, tb: BBox2D
    ) -> None:
        """Draw GB/T 10609.1 compliant mechanical title block (180x56 mm scaled proportionally)."""
        meta = spec.metadata
        x0, y0, x1, y1 = tb.xmin, tb.ymin, tb.xmax, tb.ymax
        w, h = tb.width, tb.height
        sx = w / 180.0
        sy = h / 56.0

        def px(dx: float) -> float:
            return x0 + dx * sx

        def py(dy: float) -> float:
            return y0 + dy * sy

        # Outer border of title block
        canvas.sheet_rect(x0, y0, x1, y1, layer="border", track_content=False)

        # Vertical major dividers: Left signature zone [0..78], Middle [78..130], Right [130..180]
        canvas.sheet_line((px(78), y0), (px(78), y1), layer="border", track_content=False)
        canvas.sheet_line((px(130), y0), (px(130), y1), layer="border", track_content=False)

        # --- LEFT ZONE (0..78): 8 rows x 7mm ---
        for row_i in range(1, 8):
            ry = py(row_i * 7.0)
            canvas.sheet_line((x0, ry), (px(78), ry), layer="border_thin", track_content=False)
        # Upper 4 rows (y=28..56): change columns [0..10, 10..20, 20..30, 30..46, 46..62, 62..78]
        for vx in [10, 20, 30, 46, 62]:
            canvas.sheet_line((px(vx), py(28)), (px(vx), y1), layer="border_thin", track_content=False)
        # Lower 4 rows (y=0..28): role | sign | date | role | sign | date
        for vx in [12, 26, 39, 51, 65]:
            canvas.sheet_line((px(vx), y0), (px(vx), py(28)), layer="border_thin", track_content=False)
        # Stronger divider at y=28
        canvas.sheet_line((x0, py(28)), (px(78), py(28)), layer="border", track_content=False)

        fs_s = max(2.2, 2.6 * sy)
        # Change header row (y=28..35)
        headers = [(5, "标记"), (15, "处数"), (25, "分区"), (38, "更改文件号"), (54, "签名"), (70, "年月日")]
        for hx, label in headers:
            canvas.sheet_text(label, (px(hx), py(31.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)

        # Latest revision entry in top row (y=35..42)
        canvas.sheet_text(meta.rev, (px(5), py(38.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(meta.drawn_by[:8], (px(54), py(38.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(meta.date, (px(70), py(38.5)), height=fs_s * 0.85, align="MIDDLE_CENTER", layer="text", track_content=False)

        # Sign-off roles (y=0..28)
        left_roles = [
            (21, "设计", meta.drawn_by, meta.date),
            (14, "审核", meta.checked_by, ""),
            (7, "工艺", "", ""),
            (0, "批准", meta.approved_by, ""),
        ]
        for ry_base, role, person, date_s in left_roles:
            cy = py(ry_base + 3.5)
            canvas.sheet_text(role, (px(6), cy), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
            if person:
                canvas.sheet_text(person[:8], (px(19), cy), height=fs_s * 0.9, align="MIDDLE_CENTER", layer="text", track_content=False)
            if date_s:
                canvas.sheet_text(date_s, (px(32.5), cy), height=fs_s * 0.78, align="MIDDLE_CENTER", layer="text", track_content=False)

        right_roles = [(21, "标准化"), (14, "校对"), (7, "单位"), (0, "版本")]
        for ry_base, role in right_roles:
            cy = py(ry_base + 3.5)
            canvas.sheet_text(role, (px(45), cy), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(spec.sheet.units, (px(58), py(10.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(f"Rev.{meta.rev}", (px(58), py(3.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)

        # --- MIDDLE ZONE (78..130) ---
        # Rows: y=42 (Material header/val), y=28 (Stage/Weight/Scale), y=14 (Projection symbol), y=0 (Sheet X of Y)
        canvas.sheet_line((px(78), py(42)), (px(130), py(42)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(78), py(28)), (px(130), py(28)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(78), py(14)), (px(130), py(14)), layer="border_thin", track_content=False)
        # Sub-columns in y=28..42: 阶段标记 [78..95], 重量 [95..112], 比例 [112..130]
        canvas.sheet_line((px(95), py(28)), (px(95), py(42)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(112), py(28)), (px(112), py(42)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(78), py(35)), (px(130), py(35)), layer="border_thin", track_content=False)

        canvas.sheet_text("材料标记", (px(104), py(52.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(meta.material or "45 钢", (px(104), py(46.0)), height=fs_s * 1.15, align="MIDDLE_CENTER", layer="text", track_content=False)

        canvas.sheet_text("阶段", (px(86.5), py(38.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text("S", (px(86.5), py(31.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text("重量", (px(103.5), py(38.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(meta.weight or "-", (px(103.5), py(31.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text("比例", (px(121), py(38.5)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(spec.sheet.scale, (px(121), py(31.5)), height=fs_s * 1.05, align="MIDDLE_CENTER", layer="text", track_content=False)

        # Projection symbol in y=14..28
        proj = spec.effective_projection()
        self.draw_projection_symbol(canvas, px(96), py(21), proj, size=8.5 * sy, layer_semantic="border_thin")
        proj_label = "第一角" if proj == ProjectionMethod.FIRST_ANGLE else "第三角"
        canvas.sheet_text(proj_label, (px(119), py(21)), height=fs_s, align="MIDDLE_CENTER", layer="text", track_content=False)

        # Sheet count in y=0..14
        sheet_txt = f"共 {meta.sheet_total} 张   第 {meta.sheet_index} 张"
        canvas.sheet_text(sheet_txt, (px(104), py(7)), height=fs_s * 1.05, align="MIDDLE_CENTER", layer="text", track_content=False)

        # --- RIGHT ZONE (130..180) ---
        canvas.sheet_line((px(130), py(40)), (x1, py(40)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(130), py(16)), (x1, py(16)), layer="border_thin", track_content=False)

        org_text = meta.project or meta.client or "CAD-FLOW 工程制图"
        canvas.sheet_text(org_text, (px(155), py(48)), height=fs_s * 1.05, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(meta.title, (px(155), py(30)), height=max(3.6, 4.4 * sy), align="MIDDLE_CENTER", layer="text", track_content=False)
        if meta.subtitle:
            canvas.sheet_text(meta.subtitle, (px(155), py(21.5)), height=fs_s * 0.95, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(meta.drawing_no, (px(155), py(10.5)), height=max(3.0, 3.5 * sy), align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text("GB/T 14689 / 10609.1", (px(155), py(3.8)), height=max(2.0, 2.2 * sy), align="MIDDLE_CENTER", layer="text", track_content=False)

    def _draw_engineering_title_block(
        self, canvas: "CadCanvas", spec: TaskSpec, tb: BBox2D
    ) -> None:
        """Draw GB/T 50001 style engineering / architectural / P&ID / electrical title block."""
        meta = spec.metadata
        x0, y0, x1, y1 = tb.xmin, tb.ymin, tb.xmax, tb.ymax
        sx = tb.width / 180.0
        sy = tb.height / 44.0

        def px(dx: float) -> float:
            return x0 + dx * sx

        def py(dy: float) -> float:
            return y0 + dy * sy

        canvas.sheet_rect(x0, y0, x1, y1, layer="border", track_content=False)
        # Main vertical split at x=62 (sign-off) and x=134 (meta)
        canvas.sheet_line((px(62), y0), (px(62), y1), layer="border", track_content=False)
        canvas.sheet_line((px(134), y0), (px(134), y1), layer="border", track_content=False)

        fs = max(2.4, 2.7 * sy)
        # Left zone: 4 rows (设计/校对/审核/审定)
        for ry in [11, 22, 33]:
            canvas.sheet_line((x0, py(ry)), (px(62), py(ry)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(18), y0), (px(18), y1), layer="border_thin", track_content=False)
        canvas.sheet_line((px(42), y0), (px(42), y1), layer="border_thin", track_content=False)

        rows = [
            (33, "设计", meta.drawn_by, meta.date),
            (22, "校对", meta.checked_by, ""),
            (11, "审核", meta.approved_by, ""),
            (0, "版本", f"Rev.{meta.rev}", f"{meta.sheet_index}/{meta.sheet_total}"),
        ]
        for y_base, lbl, v1, v2 in rows:
            cy = py(y_base + 5.5)
            canvas.sheet_text(lbl, (px(9), cy), height=fs, align="MIDDLE_CENTER", layer="text", track_content=False)
            if v1:
                canvas.sheet_text(v1[:10], (px(30), cy), height=fs * 0.92, align="MIDDLE_CENTER", layer="text", track_content=False)
            if v2:
                canvas.sheet_text(v2[:10], (px(52), cy), height=fs * 0.82, align="MIDDLE_CENTER", layer="text", track_content=False)

        # Middle zone: Project + Drawing Title
        canvas.sheet_line((px(62), py(29)), (px(134), py(29)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(62), py(10)), (px(134), py(10)), layer="border_thin", track_content=False)
        canvas.sheet_text(meta.project or meta.client or "工程设计项目", (px(98), py(36.5)), height=fs * 1.05, align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(meta.title, (px(98), py(19.5)), height=max(3.6, 4.3 * sy), align="MIDDLE_CENTER", layer="text", track_content=False)
        canvas.sheet_text(self.standard_reference(spec.domain), (px(98), py(5.0)), height=max(2.1, 2.3 * sy), align="MIDDLE_CENTER", layer="text", track_content=False)

        # Right zone: Drawing No, Scale, Date, Units
        for ry in [11, 22, 33]:
            canvas.sheet_line((px(134), py(ry)), (x1, py(ry)), layer="border_thin", track_content=False)
        canvas.sheet_line((px(150), y0), (px(150), y1), layer="border_thin", track_content=False)

        r_rows = [
            (33, "图号", meta.drawing_no),
            (22, "比例", spec.sheet.scale),
            (11, "日期", meta.date),
            (0, "单位", spec.sheet.units),
        ]
        for y_base, lbl, val in r_rows:
            cy = py(y_base + 5.5)
            canvas.sheet_text(lbl, (px(142), cy), height=fs, align="MIDDLE_CENTER", layer="text", track_content=False)
            canvas.sheet_text(val, (px(165), cy), height=fs * 0.98, align="MIDDLE_CENTER", layer="text", track_content=False)
