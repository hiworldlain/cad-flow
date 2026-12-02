"""High-fidelity DXF renderer producing layered SVG, exact-size vector PDF, high-DPI PNG, and view crops."""

from __future__ import annotations

import math
from html import escape as xml_escape
from pathlib import Path
from typing import Any

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import Arc, Circle, Polygon
from PIL import Image

from cadflow.models.spec import StandardCode
from cadflow.standards import DrawingStandard, LayerSpec, get_standard


_FONTS_INITIALIZED = False
_CJK_FONT_NAME: str | None = None

# Millimetre dash patterns for SVG and Matplotlib
_DASH_MM: dict[str, list[float]] = {
    "CONTINUOUS": [],
    "DASHED": [3.5, 1.8],
    "CENTER": [8.0, 1.5, 1.8, 1.5],
    "PHANTOM": [8.0, 1.4, 1.4, 1.4, 1.4, 1.4],
    "DASHDOT": [5.5, 1.5, 1.0, 1.5],
    "DOT": [0.8, 1.6],
}


def _ensure_fonts() -> list[str]:
    """Register system CJK/Latin fonts with matplotlib and return font fallback list."""
    global _FONTS_INITIALIZED, _CJK_FONT_NAME
    if not _FONTS_INITIALIZED:
        candidate_paths = [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        ]
        for p in candidate_paths:
            if Path(p).exists():
                try:
                    fm.fontManager.addfont(p)
                    prop = fm.FontProperties(fname=p)
                    _CJK_FONT_NAME = prop.get_name()
                    break
                except Exception:
                    continue
        _FONTS_INITIALIZED = True

    fonts = []
    if _CJK_FONT_NAME:
        fonts.append(_CJK_FONT_NAME)
    fonts.append("DejaVu Sans")
    return fonts


def _clip_hatch_lines(
    polygon: list[tuple[float, float]],
    angle_deg: float = 45.0,
    spacing_mm: float = 2.5,
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Compute exact scanline-clipped hatch segments inside any simple polygon (convex or concave)."""
    if len(polygon) < 3 or spacing_mm <= 0.05:
        return []
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)

    # Rotate polygon by -angle so hatch lines become horizontal y = const
    rot = [(x * c + y * s, -x * s + y * c) for x, y in polygon]
    ys = [p[1] for p in rot]
    ymin, ymax = min(ys), max(ys)
    if ymax - ymin < 1e-4:
        return []

    n = len(rot)
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    y = ymin + spacing_mm * 0.5
    max_lines = 400
    line_count = 0
    while y < ymax and line_count < max_lines:
        xs: list[float] = []
        for i in range(n):
            x1, y1 = rot[i]
            x2, y2 = rot[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                t = (y - y1) / (y2 - y1)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa, xb = xs[k], xs[k + 1]
            if xb - xa > 0.05:
                # Rotate back by +angle
                p1 = (xa * c - y * s, xa * s + y * c)
                p2 = (xb * c - y * s, xb * s + y * c)
                segments.append((p1, p2))
        y += spacing_mm
        line_count += 1
    return segments


def _iter_drawable_entities(doc: ezdxf.document.Drawing):
    """Yield primitive DXF entities from modelspace, expanding INSERT and DIMENSION blocks."""
    for ent in doc.modelspace():
        etype = ent.dxftype()
        if etype in {"INSERT", "DIMENSION"}:
            try:
                for sub in ent.virtual_entities():
                    yield sub
            except Exception:
                continue
        else:
            yield ent


def _resolve_layer_style(
    doc: ezdxf.document.Drawing,
    layer_name: str,
    standard: DrawingStandard | None,
) -> tuple[str, str, str, float, str]:
    """Return (light_hex, dark_hex, linetype, lineweight_mm, semantic) for a DXF layer."""
    if standard is not None:
        lspec: LayerSpec | None = standard.layer_by_dxf_name(layer_name)
        if lspec is not None:
            return (lspec.color_hex, lspec.dark_hex, lspec.linetype, lspec.lineweight_mm, lspec.semantic)

    # Fallback: read from DXF layer table
    lt = "CONTINUOUS"
    lw = 0.25
    if layer_name in doc.layers:
        dxf_layer = doc.layers.get(layer_name)
        lt = str(dxf_layer.dxf.get("linetype", "CONTINUOUS")).upper()
        raw_lw = int(dxf_layer.dxf.get("lineweight", 25))
        if raw_lw > 0:
            lw = raw_lw / 100.0
    return ("#111111", "#F1F5F9", lt, lw, "custom")


def _get_text_placement(ent: Any) -> tuple[str, tuple[float, float], float, float, str, str]:
    """Extract (content, (x, y), height_mm, rotation_deg, h_align, v_align) from TEXT or MTEXT."""
    if ent.dxftype() == "MTEXT":
        text = ent.plain_text()
        ins = ent.dxf.insert
        h = float(ent.dxf.get("char_height", 3.0))
        rot = float(ent.dxf.get("rotation", 0.0))
        return (text, (float(ins.x), float(ins.y)), h, rot, "left", "top")

    text = str(ent.dxf.get("text", ""))
    h = float(ent.dxf.get("height", 3.0))
    rot = float(ent.dxf.get("rotation", 0.0))
    halign = int(ent.dxf.get("halign", 0))
    valign = int(ent.dxf.get("valign", 0))

    if halign != 0 or valign != 0:
        ap = ent.dxf.get("align_point", ent.dxf.insert)
        pos = (float(ap.x), float(ap.y))
    else:
        ins = ent.dxf.insert
        pos = (float(ins.x), float(ins.y))

    h_map = {0: "left", 1: "center", 2: "right", 3: "center", 4: "center", 5: "center"}
    v_map = {0: "baseline", 1: "bottom", 2: "center", 3: "top"}
    if halign == 4:
        return (text, pos, h, rot, "center", "center")
    return (text, pos, h, rot, h_map.get(halign, "left"), v_map.get(valign, "baseline"))


def _extract_hatch_loops(ent: Any) -> list[list[tuple[float, float]]]:
    """Extract closed boundary polygon vertex lists from a DXF HATCH entity."""
    loops: list[list[tuple[float, float]]] = []
    for path in ent.paths:
        pts: list[tuple[float, float]] = []
        if hasattr(path, "vertices"):
            for v in path.vertices:
                pts.append((float(v[0]), float(v[1])))
        elif hasattr(path, "edges"):
            for edge in path.edges:
                if hasattr(edge, "start"):
                    pts.append((float(edge.start[0]), float(edge.start[1])))
        if len(pts) >= 3:
            loops.append(pts)
    return loops


def _infer_sheet_size(doc: ezdxf.document.Drawing, manifest: dict[str, Any] | None) -> tuple[float, float]:
    if manifest and "sheet" in manifest:
        return (float(manifest["sheet"]["width_mm"]), float(manifest["sheet"]["height_mm"]))
    # Fallback: scan entity bounds
    xs, ys = [], []
    for ent in doc.modelspace():
        if ent.dxftype() == "LWPOLYLINE":
            for p in ent.get_points("xy"):
                xs.append(float(p[0]))
                ys.append(float(p[1]))
        elif ent.dxftype() == "LINE":
            xs.extend([float(ent.dxf.start.x), float(ent.dxf.end.x)])
            ys.extend([float(ent.dxf.start.y), float(ent.dxf.end.y)])
    if xs and ys:
        return (max(xs), max(ys))
    return (420.0, 297.0)


def render_dxf_to_svg(
    dxf_path: str | Path,
    svg_path: str | Path,
    standard_code: StandardCode | str | None = None,
    manifest: dict[str, Any] | None = None,
) -> Path:
    """Render a DXF drawing to a clean, layer-grouped vector SVG supporting light & dark CAD themes."""
    doc = ezdxf.readfile(str(dxf_path))
    std = get_standard(standard_code) if standard_code else None
    sheet_w, sheet_h = _infer_sheet_size(doc, manifest)

    def fy(y: float) -> float:
        return sheet_h - y

    # Group SVG elements by DXF layer name
    layer_elements: dict[str, list[str]] = {}
    layer_meta: dict[str, tuple[str, str, str, float, str]] = {}

    for ent in _iter_drawable_entities(doc):
        lname = str(ent.dxf.get("layer", "0"))
        if lname not in layer_elements:
            layer_elements[lname] = []
            layer_meta[lname] = _resolve_layer_style(doc, lname, std)

        light_hex, dark_hex, lt, lw, _ = layer_meta[lname]
        dash = _DASH_MM.get(lt, [])
        dash_attr = f' stroke-dasharray="{",".join(f"{d:.2f}" for d in dash)}"' if dash else ""
        stroke_w = max(0.18, lw)
        etype = ent.dxftype()

        if etype == "LINE":
            s, e = ent.dxf.start, ent.dxf.end
            layer_elements[lname].append(
                f'<line x1="{s.x:.3f}" y1="{fy(s.y):.3f}" x2="{e.x:.3f}" y2="{fy(e.y):.3f}"'
                f' stroke-width="{stroke_w:.2f}"{dash_attr}/>'
            )
        elif etype == "LWPOLYLINE":
            pts = list(ent.get_points("xy"))
            if len(pts) >= 2:
                pts_str = " ".join(f"{x:.3f},{fy(y):.3f}" for x, y in pts)
                tag = "polygon" if ent.closed else "polyline"
                layer_elements[lname].append(
                    f'<{tag} points="{pts_str}" fill="none" stroke-width="{stroke_w:.2f}"{dash_attr}/>'
                )
        elif etype == "CIRCLE":
            c, r = ent.dxf.center, float(ent.dxf.radius)
            if r > 1e-4:
                layer_elements[lname].append(
                    f'<circle cx="{c.x:.3f}" cy="{fy(c.y):.3f}" r="{r:.3f}" fill="none"'
                    f' stroke-width="{stroke_w:.2f}"{dash_attr}/>'
                )
        elif etype == "ARC":
            c, r = ent.dxf.center, float(ent.dxf.radius)
            a0, a1 = float(ent.dxf.start_angle), float(ent.dxf.end_angle)
            span = (a1 - a0) % 360.0
            if span <= 1e-4:
                span = 360.0
            if r > 1e-4:
                x0 = c.x + r * math.cos(math.radians(a0))
                y0 = fy(c.y + r * math.sin(math.radians(a0)))
                x1 = c.x + r * math.cos(math.radians(a1))
                y1 = fy(c.y + r * math.sin(math.radians(a1)))
                large_arc = 1 if span > 180.0 else 0
                # In flipped SVG Y space, CCW DXF arc becomes sweep-flag=0
                layer_elements[lname].append(
                    f'<path d="M {x0:.3f} {y0:.3f} A {r:.3f} {r:.3f} 0 {large_arc} 0 {x1:.3f} {y1:.3f}"'
                    f' fill="none" stroke-width="{stroke_w:.2f}"{dash_attr}/>'
                )
        elif etype == "SOLID":
            vtx = [ent.dxf.vtx0, ent.dxf.vtx1, ent.dxf.vtx2]
            v3 = ent.dxf.get("vtx3", ent.dxf.vtx2)
            # Re-order bow-tie quad back to convex polygon if 4th vertex differs
            if math.hypot(v3.x - vtx[2].x, v3.y - vtx[2].y) > 1e-5:
                poly = [vtx[0], vtx[1], v3, vtx[2]]
            else:
                poly = vtx
            pts_str = " ".join(f"{p.x:.3f},{fy(p.y):.3f}" for p in poly)
            layer_elements[lname].append(
                f'<polygon points="{pts_str}" class="cad-solid" stroke="none"/>'
            )
        elif etype == "HATCH":
            scale = float(ent.dxf.get("pattern_scale", 1.0))
            angle = float(ent.dxf.get("pattern_angle", 0.0)) + 45.0
            spacing = max(0.8, 3.175 * scale)
            for loop in _extract_hatch_loops(ent):
                segs = _clip_hatch_lines(loop, angle_deg=angle, spacing_mm=spacing)
                for p1, p2 in segs:
                    layer_elements[lname].append(
                        f'<line x1="{p1[0]:.3f}" y1="{fy(p1[1]):.3f}" x2="{p2[0]:.3f}" y2="{fy(p2[1]):.3f}"'
                        f' stroke-width="{max(0.15, stroke_w):.2f}"/>'
                    )
        elif etype in {"TEXT", "MTEXT"}:
            txt, pos, h, rot, ha, va = _get_text_placement(ent)
            if not txt:
                continue
            sx, sy = pos[0], fy(pos[1])
            anchor_map = {"left": "start", "center": "middle", "right": "end"}
            # Slight vertical compensation for crisp centering across browsers
            dy_adj = 0.0
            if va == "center":
                dy_adj = h * 0.35
            elif va == "top":
                dy_adj = h * 0.85
            transform = f' transform="rotate({-rot:.2f} {sx:.3f} {sy:.3f})"' if abs(rot) > 1e-3 else ""
            font_sz = h * 1.12
            layer_elements[lname].append(
                f'<text x="{sx:.3f}" y="{sy + dy_adj:.3f}" font-size="{font_sz:.2f}"'
                f' text-anchor="{anchor_map.get(ha, "start")}" class="cad-text"{transform}>'
                f'{xml_escape(txt)}</text>'
            )

    svg_parts: list[str] = [
        f'<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sheet_w:.2f} {sheet_h:.2f}"'
        f' width="{sheet_w:.2f}mm" height="{sheet_h:.2f}mm" class="cad-svg cad-theme-light"'
        f' data-sheet-width="{sheet_w:.2f}" data-sheet-height="{sheet_h:.2f}">',
        "<style>",
        '  .cad-svg { font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", "DejaVu Sans", Arial, sans-serif; }',
        "  .cad-svg.cad-theme-light { background: #ffffff; }",
        "  .cad-svg.cad-theme-dark { background: #0d1522; }",
        "  .cad-layer { stroke-linecap: round; stroke-linejoin: round; }",
        "  .cad-theme-light .cad-layer { stroke: var(--layer-light); }",
        "  .cad-theme-dark .cad-layer { stroke: var(--layer-dark); }",
        "  .cad-theme-light .cad-layer .cad-solid, .cad-theme-light .cad-layer .cad-text { fill: var(--layer-light); stroke: none; }",
        "  .cad-theme-dark .cad-layer .cad-solid, .cad-theme-dark .cad-layer .cad-text { fill: var(--layer-dark); stroke: none; }",
        "  .cad-sheet-bg { transition: fill 0.2s ease; }",
        "  .cad-theme-light .cad-sheet-bg { fill: #ffffff; }",
        "  .cad-theme-dark .cad-sheet-bg { fill: #0d1522; }",
        "</style>",
        f'<rect class="cad-sheet-bg" x="0" y="0" width="{sheet_w:.2f}" height="{sheet_h:.2f}"/>',
    ]

    for lname, elems in layer_elements.items():
        if not elems:
            continue
        light_hex, dark_hex, _, _, semantic = layer_meta[lname]
        svg_parts.append(
            f'<g class="cad-layer" data-layer="{xml_escape(lname)}" data-semantic="{xml_escape(semantic)}"'
            f' style="--layer-light:{light_hex};--layer-dark:{dark_hex}">'
        )
        svg_parts.extend(f"  {e}" for e in elems)
        svg_parts.append("</g>")

    svg_parts.append("</svg>")
    target = Path(svg_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(svg_parts), encoding="utf-8")
    return target


def render_dxf_to_pdf_and_png(
    dxf_path: str | Path,
    pdf_path: str | Path | None = None,
    png_path: str | Path | None = None,
    standard_code: StandardCode | str | None = None,
    manifest: dict[str, Any] | None = None,
    dpi: int = 200,
) -> tuple[Path | None, Path | None]:
    """Render a DXF drawing to exact physical ISO sheet vector PDF and high-DPI raster PNG."""
    fonts = _ensure_fonts()
    plt.rcParams["font.sans-serif"] = fonts
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["pdf.fonttype"] = 42  # TrueType embedding for crisp PDF text

    doc = ezdxf.readfile(str(dxf_path))
    std = get_standard(standard_code) if standard_code else None
    sheet_w, sheet_h = _infer_sheet_size(doc, manifest)

    # Exact physical inches for 1:1 ISO paper printing
    fig = plt.figure(figsize=(sheet_w / 25.4, sheet_h / 25.4), dpi=dpi)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, sheet_w)
    ax.set_ylim(0.0, sheet_h)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Convert mm lineweight to matplotlib points (1 mm = 2.83465 pt)
    MM_TO_PT = 72.0 / 25.4

    # Batch line segments by (color, lw, linestyle) for super-fast crisp rendering
    line_batches: dict[tuple[str, float, tuple[float, ...]], list[list[tuple[float, float]]]] = {}

    def add_seg(p1: tuple[float, float], p2: tuple[float, float], color: str, lw_mm: float, lt: str) -> None:
        dash = tuple(d * MM_TO_PT for d in _DASH_MM.get(lt, []))
        key = (color, round(lw_mm * MM_TO_PT, 3), dash)
        line_batches.setdefault(key, []).append([p1, p2])

    for ent in _iter_drawable_entities(doc):
        lname = str(ent.dxf.get("layer", "0"))
        color, _, lt, lw, _ = _resolve_layer_style(doc, lname, std)
        lw_eff = max(0.18, lw)
        etype = ent.dxftype()

        if etype == "LINE":
            s, e = ent.dxf.start, ent.dxf.end
            add_seg((float(s.x), float(s.y)), (float(e.x), float(e.y)), color, lw_eff, lt)
        elif etype == "LWPOLYLINE":
            pts = [(float(x), float(y)) for x, y in ent.get_points("xy")]
            if len(pts) >= 2:
                for i in range(len(pts) - 1):
                    add_seg(pts[i], pts[i + 1], color, lw_eff, lt)
                if ent.closed and len(pts) >= 3:
                    add_seg(pts[-1], pts[0], color, lw_eff, lt)
        elif etype == "CIRCLE":
            c, r = ent.dxf.center, float(ent.dxf.radius)
            if r > 1e-4:
                dash = [d * MM_TO_PT for d in _DASH_MM.get(lt, [])]
                ls: Any = (0, dash) if dash else "-"
                ax.add_patch(
                    Circle(
                        (float(c.x), float(c.y)),
                        r,
                        fill=False,
                        edgecolor=color,
                        linewidth=lw_eff * MM_TO_PT,
                        linestyle=ls,
                    )
                )
        elif etype == "ARC":
            c, r = ent.dxf.center, float(ent.dxf.radius)
            a0, a1 = float(ent.dxf.start_angle), float(ent.dxf.end_angle)
            if r > 1e-4:
                dash = [d * MM_TO_PT for d in _DASH_MM.get(lt, [])]
                ls = (0, dash) if dash else "-"
                ax.add_patch(
                    Arc(
                        (float(c.x), float(c.y)),
                        2.0 * r,
                        2.0 * r,
                        angle=0.0,
                        theta1=a0,
                        theta2=a1,
                        edgecolor=color,
                        linewidth=lw_eff * MM_TO_PT,
                        linestyle=ls,
                    )
                )
        elif etype == "SOLID":
            vtx = [ent.dxf.vtx0, ent.dxf.vtx1, ent.dxf.vtx2]
            v3 = ent.dxf.get("vtx3", ent.dxf.vtx2)
            if math.hypot(v3.x - vtx[2].x, v3.y - vtx[2].y) > 1e-5:
                poly = [(p.x, p.y) for p in (vtx[0], vtx[1], v3, vtx[2])]
            else:
                poly = [(p.x, p.y) for p in vtx]
            ax.add_patch(Polygon(poly, closed=True, facecolor=color, edgecolor="none"))
        elif etype == "HATCH":
            scale = float(ent.dxf.get("pattern_scale", 1.0))
            angle = float(ent.dxf.get("pattern_angle", 0.0)) + 45.0
            spacing = max(0.8, 3.175 * scale)
            for loop in _extract_hatch_loops(ent):
                for p1, p2 in _clip_hatch_lines(loop, angle_deg=angle, spacing_mm=spacing):
                    add_seg(p1, p2, color, max(0.15, lw_eff), "CONTINUOUS")
        elif etype in {"TEXT", "MTEXT"}:
            txt, pos, h, rot, ha, va = _get_text_placement(ent)
            if not txt:
                continue
            va_mpl = {"baseline": "baseline", "bottom": "bottom", "center": "center", "top": "top"}.get(va, "baseline")
            ax.text(
                pos[0],
                pos[1],
                txt,
                color=color,
                fontsize=h * MM_TO_PT * 1.02,
                rotation=rot,
                rotation_mode="anchor",
                ha=ha,
                va=va_mpl,
                fontfamily=fonts,
            )

    for (color, lw_pt, dash), segs in line_batches.items():
        ls_arg: Any = (0, list(dash)) if dash else "-"
        lc = LineCollection(segs, colors=color, linewidths=lw_pt, linestyles=ls_arg, capstyle="round", joinstyle="round")
        ax.add_collection(lc)

    out_pdf: Path | None = None
    out_png: Path | None = None
    if pdf_path is not None:
        out_pdf = Path(pdf_path)
        out_pdf.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(out_pdf), format="pdf")
    if png_path is not None:
        out_png = Path(png_path)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(out_png), format="png", dpi=dpi)

    plt.close(fig)
    return out_pdf, out_png


def crop_review_regions(
    png_path: str | Path,
    manifest: dict[str, Any],
    crops_dir: str | Path,
    pad_mm: float = 10.0,
) -> dict[str, Path]:
    """Crop per-view and title-block high-res PNG regions for detailed visual review."""
    src = Path(png_path)
    if not src.exists():
        return {}

    img = Image.open(src)
    img_w, img_h = img.size
    sheet_w = float(manifest["sheet"]["width_mm"])
    sheet_h = float(manifest["sheet"]["height_mm"])
    sx = img_w / sheet_w
    sy = img_h / sheet_h

    out_dir = Path(crops_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Path] = {}

    def save_crop(name: str, bbox: dict[str, float]) -> None:
        x0 = max(0, int((bbox["xmin"] - pad_mm) * sx))
        x1 = min(img_w, int((bbox["xmax"] + pad_mm) * sx))
        # Flip Y for image pixels (top = 0)
        y0 = max(0, int((sheet_h - (bbox["ymax"] + pad_mm)) * sy))
        y1 = min(img_h, int((sheet_h - (bbox["ymin"] - pad_mm)) * sy))
        if x1 - x0 > 40 and y1 - y0 > 40:
            cropped = img.crop((x0, y0, x1, y1))
            dest = out_dir / f"{name}.png"
            cropped.save(dest)
            result[name] = dest

    tb = manifest["sheet"].get("title_block_box")
    if tb:
        # Include revision table above title block if present
        rb = manifest["sheet"].get("revision_table_box")
        box = dict(tb)
        if rb:
            box["ymax"] = max(box["ymax"], rb["ymax"])
        save_crop("title_block", box)

    for vname, vinfo in manifest.get("views", {}).items():
        if vinfo.get("bbox"):
            save_crop(f"view_{vname}", vinfo["bbox"])

    return result
