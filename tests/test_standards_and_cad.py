"""Unit tests for GB/T & AS 1100 standards, CadCanvas DSL, and multi-format rendering."""

from __future__ import annotations

from pathlib import Path

import ezdxf

from cadflow.cad import CadCanvas, export_dxf_to_autolisp, render_dxf_to_pdf_and_png, render_dxf_to_svg
from cadflow.models import DrawingDomain, Orientation, ProjectionMethod, SheetSize, StandardCode
from cadflow.standards import get_standard
from cadflow.templates import create_starter_spec


def _assert_balanced_lisp(src: str) -> None:
    depth = 0
    in_str = False
    esc = False
    for line in src.splitlines():
        for ch in line:
            if not in_str and ch == ";":
                break
            if esc:
                esc = False
                continue
            if ch == "\\" and in_str:
                esc = True
                continue
            if ch == '"':
                in_str = not in_str
            elif not in_str:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    assert depth >= 0, "Unbalanced closing parenthesis in AutoLISP"
    assert not in_str, "Unterminated string in AutoLISP"
    assert depth == 0, f"Unbalanced parentheses in AutoLISP (depth={depth})"


def test_standards_sheet_geometry_and_projections() -> None:
    gb = get_standard(StandardCode.GB_T)
    au = get_standard(StandardCode.AS_1100)

    assert gb.default_mech_projection == ProjectionMethod.FIRST_ANGLE
    assert au.default_mech_projection == ProjectionMethod.THIRD_ANGLE

    gb_geom = gb.sheet_geometry(SheetSize.A3, Orientation.LANDSCAPE, DrawingDomain.MECHANICAL)
    au_geom = au.sheet_geometry(SheetSize.A3, Orientation.LANDSCAPE, DrawingDomain.MECHANICAL)

    assert gb_geom.width == 420.0 and gb_geom.height == 297.0
    assert gb_geom.margin_left == 25.0  # GB/T 14689 binding margin
    assert gb_geom.revision_table_box is None

    assert au_geom.width == 420.0 and au_geom.height == 297.0
    assert au_geom.revision_table_box is not None  # AS 1100 revision table stacked above title block
    assert au_geom.revision_table_box.ymin == au_geom.title_block_box.ymax


def test_canvas_dxf_svg_pdf_png_pipeline(tmp_path: Path) -> None:
    for std in (StandardCode.GB_T, StandardCode.AS_1100):
        spec = create_starter_spec(f"smoke_{std.value}", DrawingDomain.MECHANICAL, std)
        canvas = CadCanvas(spec)
        vp = canvas.add_view("front", origin=(140.0, 160.0), scale=1.0, title="主视图" if std == StandardCode.GB_T else "FRONT")
        vp.circle((0, 0), 40.0, layer="outline", centerlines=True)
        vp.dim_diameter((0, 0), 40.0, dim_id="OD")
        vp.hatch_polygon([(-20, -10), (20, -10), (20, 10), (-20, 10)])
        vp.view_title()

        dxf_p = tmp_path / f"{std.value}.dxf"
        man_p = tmp_path / f"{std.value}_manifest.json"
        canvas.save(dxf_p, manifest_path=man_p)

        doc = ezdxf.readfile(str(dxf_p))
        assert doc.dxfversion == "AC1032"  # R2018
        assert len(list(doc.modelspace())) > 20

        lsp_p = export_dxf_to_autolisp(dxf_p, tmp_path / f"{std.value}.lsp", command_name=f"TEST_{std.value}")
        lsp_txt = lsp_p.read_text(encoding="utf-8")
        assert f"(defun c:TEST_{std.value.upper()}" in lsp_txt
        assert "(entmake " in lsp_txt
        _assert_balanced_lisp(lsp_txt)

        svg_p = render_dxf_to_svg(dxf_p, tmp_path / f"{std.value}.svg", standard_code=std, manifest=canvas.build_manifest())
        svg_txt = svg_p.read_text(encoding="utf-8")
        assert 'class="cad-layer"' in svg_txt
        assert "cad-theme-light" in svg_txt

        pdf_p, png_p = render_dxf_to_pdf_and_png(
            dxf_p,
            pdf_path=tmp_path / f"{std.value}.pdf",
            png_path=tmp_path / f"{std.value}.png",
            standard_code=std,
            manifest=canvas.build_manifest(),
            dpi=120,
        )
        assert pdf_p is not None and pdf_p.stat().st_size > 1000
        assert png_p is not None and png_p.stat().st_size > 2000
