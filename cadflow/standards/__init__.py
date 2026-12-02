"""Drawing standards registry (Chinese GB/T and Australian AS 1100)."""

from cadflow.models.spec import StandardCode
from cadflow.standards.as1100 import AS1100Standard
from cadflow.standards.base import DrawingStandard, LayerSpec, SheetGeometry, get_sheet_dimensions
from cadflow.standards.gb_t import GBTStandard

_STANDARDS: dict[StandardCode, DrawingStandard] = {
    StandardCode.GB_T: GBTStandard(),
    StandardCode.AS_1100: AS1100Standard(),
}


def get_standard(code: StandardCode | str) -> DrawingStandard:
    if isinstance(code, str):
        code = StandardCode(code.lower())
    return _STANDARDS[code]


__all__ = [
    "AS1100Standard",
    "DrawingStandard",
    "GBTStandard",
    "LayerSpec",
    "SheetGeometry",
    "get_sheet_dimensions",
    "get_standard",
]
