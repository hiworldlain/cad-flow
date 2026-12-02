"""Automatic sheet layout and First-Angle (GB/T) / Third-Angle (AS 1100) orthographic alignment."""

from __future__ import annotations

from dataclasses import dataclass

from cadflow.models.review import BBox2D
from cadflow.models.spec import ProjectionMethod
from cadflow.standards.base import SheetGeometry


STANDARD_SCALES: list[tuple[str, float]] = [
    ("2:1", 2.0),
    ("1:1", 1.0),
    ("1:2", 0.5),
    ("1:2.5", 0.4),
    ("1:5", 0.2),
    ("1:10", 0.1),
    ("1:20", 0.05),
    ("1:25", 0.04),
    ("1:50", 0.02),
    ("1:100", 0.01),
    ("1:200", 0.005),
]


@dataclass
class OrthoPlacement:
    """Computed origins (sheet mm) for Front, Top, and Side views in strict orthographic alignment."""

    scale: float
    scale_text: str
    projection: ProjectionMethod
    front_origin: tuple[float, float]
    top_origin: tuple[float, float] | None
    side_origin: tuple[float, float] | None
    side_name: str  # "left" in first-angle, "right" in third-angle


def compute_orthographic_layout(
    sheet_geom: SheetGeometry,
    part_width: float,
    part_height: float,
    part_depth: float,
    projection: ProjectionMethod,
    scale: float | None = None,
    include_top: bool = True,
    include_side: bool = True,
    dim_margin_mm: float = 22.0,
    view_gap_mm: float = 34.0,
) -> OrthoPlacement:
    """Place orthographic views cleanly inside the usable sheet region, avoiding the title block.

    Assumes each view uses its own local origin `(0, 0)` at the center of the part projection:
      - Front view spans [-part_width/2, +part_width/2] x [-part_height/2, +part_height/2]
      - Top view spans   [-part_width/2, +part_width/2] x [-part_depth/2, +part_depth/2]
      - Side view spans  [-part_depth/2, +part_depth/2] x [-part_height/2, +part_height/2]

    First-Angle (GB/T):
      - Front at top-left, Top directly below Front, Left view directly right of Front.
    Third-Angle (AS 1100):
      - Top at top-left, Front directly below Top, Right view directly right of Front.
    """
    ub = sheet_geom.usable_box
    # Reserve bottom-right height for title block + revision table safely
    blocked_top = max(b.ymax for b in sheet_geom.forbidden_boxes) if sheet_geom.forbidden_boxes else ub.ymin
    blocked_left = min(b.xmin for b in sheet_geom.forbidden_boxes) if sheet_geom.forbidden_boxes else ub.xmax

    # Determine bounding requirement in model mm
    total_model_w = part_width + (part_depth if include_side else 0.0)
    total_model_h = part_height + (part_depth if include_top else 0.0)

    avail_w = ub.width - 2 * dim_margin_mm - (view_gap_mm if include_side else 0.0)
    # Available full height on left column (clear of title block if title block is to the right,
    # or stay safely above title block if needed)
    avail_h_full = ub.height - 2 * dim_margin_mm - (view_gap_mm if include_top else 0.0)

    if scale is None:
        chosen_text, chosen_scale = "1:1", 1.0
        for s_txt, s_val in STANDARD_SCALES:
            if total_model_w * s_val <= avail_w * 0.88 and total_model_h * s_val <= avail_h_full * 0.85:
                chosen_text, chosen_scale = s_txt, s_val
                break
        else:
            chosen_scale = min(avail_w * 0.85 / max(total_model_w, 1.0), avail_h_full * 0.82 / max(total_model_h, 1.0))
            chosen_text = f"1:{max(1, int(round(1.0 / max(chosen_scale, 1e-4))))}"
    else:
        chosen_scale = scale
        if scale >= 1.0:
            chosen_text = f"{int(round(scale))}:1" if abs(scale - round(scale)) < 1e-3 else f"{scale:g}:1"
        else:
            inv = 1.0 / scale
            chosen_text = f"1:{int(round(inv))}" if abs(inv - round(inv)) < 1e-3 else f"1:{inv:g}"

    fw = part_width * chosen_scale
    fh = part_height * chosen_scale
    fd = part_depth * chosen_scale

    # Left column X center
    x_left = ub.xmin + dim_margin_mm + fw / 2.0
    x_right = x_left + fw / 2.0 + view_gap_mm + fd / 2.0

    # Vertical placement depends on projection standard AND ensuring right-side view clears title block!
    top_y_limit = ub.ymax - dim_margin_mm

    if projection == ProjectionMethod.FIRST_ANGLE:
        # Front on TOP-LEFT, Left-view on TOP-RIGHT (above title block!), Top-view on BOTTOM-LEFT
        front_cy = top_y_limit - fh / 2.0
        # Ensure front/side view bottom clears title block top if x_right overlaps title block X!
        if include_side and (x_right + fd / 2.0 + dim_margin_mm * 0.5 > blocked_left):
            min_front_cy = blocked_top + dim_margin_mm + fh / 2.0
            if front_cy < min_front_cy:
                front_cy = min(min_front_cy, top_y_limit - fh / 2.0)

        top_cy = front_cy - fh / 2.0 - view_gap_mm - fd / 2.0 if include_top else None
        # Clamp bottom margin gently
        if top_cy is not None and (top_cy - fd / 2.0 < ub.ymin + dim_margin_mm * 0.7):
            shift = (ub.ymin + dim_margin_mm * 0.7) - (top_cy - fd / 2.0)
            top_cy += shift
            front_cy += shift

        return OrthoPlacement(
            scale=chosen_scale,
            scale_text=chosen_text,
            projection=projection,
            front_origin=(x_left, front_cy),
            top_origin=(x_left, top_cy) if top_cy is not None else None,
            side_origin=(x_right, front_cy) if include_side else None,
            side_name="left",
        )

    # THIRD_ANGLE (AS 1100):
    # Top view at TOP-LEFT, Front view below Top at BOTTOM-LEFT, Right view to RIGHT of Front.
    # Make sure Right view (same Y as Front) clears the AS 1100 Revision Table + Title Block!
    if include_top:
        top_cy = top_y_limit - fd / 2.0
        front_cy = top_cy - fd / 2.0 - view_gap_mm - fh / 2.0
    else:
        top_cy = None
        front_cy = (ub.ymin + ub.ymax) / 2.0

    # If Right view overlaps title block horizontally, keep Front+Right safely ABOVE revision table
    if include_side and (x_right + fd / 2.0 + dim_margin_mm * 0.4 > blocked_left):
        min_front_cy = blocked_top + dim_margin_mm * 0.85 + fh / 2.0
        if front_cy < min_front_cy:
            delta = min_front_cy - front_cy
            front_cy += delta
            if top_cy is not None:
                top_cy = min(top_cy + delta, ub.ymax - 12.0 - fd / 2.0)

    return OrthoPlacement(
        scale=chosen_scale,
        scale_text=chosen_text,
        projection=projection,
        front_origin=(x_left, front_cy),
        top_origin=(x_left, top_cy) if top_cy is not None else None,
        side_origin=(x_right, front_cy) if include_side else None,
        side_name="right",
    )


def fit_single_view_origin(
    sheet_geom: SheetGeometry,
    model_bbox: BBox2D,
    scale: float,
    reserve_right_mm: float = 0.0,
    reserve_bottom_mm: float = 0.0,
) -> tuple[float, float]:
    """Compute sheet origin `(ox, oy)` to center a single plan/schematic view safely inside usable area."""
    ub = sheet_geom.usable_box
    x_min = ub.xmin + 10.0
    x_max = ub.xmax - 10.0 - reserve_right_mm
    y_min = ub.ymin + 10.0 + reserve_bottom_mm
    y_max = ub.ymax - 10.0

    cx_sheet = (x_min + x_max) / 2.0
    cy_sheet = (y_min + y_max) / 2.0
    cx_model = (model_bbox.xmin + model_bbox.xmax) / 2.0
    cy_model = (model_bbox.ymin + model_bbox.ymax) / 2.0
    return (cx_sheet - cx_model * scale, cy_sheet - cy_model * scale)
