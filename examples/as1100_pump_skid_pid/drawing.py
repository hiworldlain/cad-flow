"""Australian Standard AS 1100 / AS 1101 Process Water Booster Pump Skid P&ID."""

from __future__ import annotations

from cadflow.cad import CadCanvas, pid
from cadflow.models import TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    ib = canvas.sheet_geom.inner_box

    # Origin inside safe upper-left area leaving bottom-right clear for AS 1100 Title Block + Revision Table
    vp = canvas.add_view("pid", origin=(ib.xmin + 14.0, ib.ymin + 78.0), scale=1.0, title="PROCESS FLOW & INSTRUMENTATION DIAGRAM")

    # 1. Feed Buffer Tank TK-101 (left)
    pid.vessel_vertical(vp, (38.0, 96.0), width=34.0, height=70.0, tag="TK-101", title="FEED TANK", liquid_level=0.65)
    # Inlet feed line from top-left (valve cleanly separated from line number tag)
    pid.process_pipe(vp, [(-4.0, 146.0), (38.0, 146.0), (38.0, 131.0)], arrows=False)
    pid.valve_ball(vp, (10.0, 146.0), size=9.0, tag="XV-100")
    vp.text("150-CW-100", (28.0, 151.0), height_mm=2.6, align="MIDDLE_CENTER", layer="text")

    # Level transmitter & DCS controller on tank
    pid.instrument_bubble(vp, (72.0, 122.0), "LT", "101", mounted="field", connect_to=(55.0, 112.0))
    pid.instrument_bubble(vp, (102.0, 122.0), "LIC", "101", mounted="dcs")
    pid.signal_line(vp, [(77.5, 122.0), (96.5, 122.0)])

    # 2. Suction Header splitting to Duty Pump P-101A (upper branch) & Standby Pump P-101B (lower branch)
    pid.process_pipe(vp, [(55.0, 74.0), (92.0, 74.0)], line_tag="150-CW-101", tag_segment=0, arrows=True)
    # Branch A (upper)
    pid.process_pipe(vp, [(92.0, 74.0), (92.0, 96.0), (144.0, 96.0)], arrows=True)
    pid.valve_gate(vp, (118.0, 96.0), size=9.0, tag="XV-101")
    pid.centrifugal_pump(vp, (153.0, 96.0), radius=9.0, tag="P-101A", title="DUTY")

    # Branch B (lower)
    pid.process_pipe(vp, [(92.0, 74.0), (92.0, 40.0), (144.0, 40.0)], arrows=True)
    pid.valve_gate(vp, (118.0, 40.0), size=9.0, tag="XV-102")
    pid.centrifugal_pump(vp, (153.0, 40.0), radius=9.0, tag="P-101B", title="STANDBY")

    # 3. Discharge branches with Check Valves & Isolation Valves joining main discharge header
    pid.process_pipe(vp, [(164.0, 105.0), (226.0, 105.0)], arrows=True)
    pid.valve_check(vp, (182.0, 105.0), size=9.0, tag="CV-101")
    pid.valve_gate(vp, (208.0, 105.0), size=9.0, tag="XV-103")

    pid.process_pipe(vp, [(164.0, 49.0), (226.0, 49.0), (226.0, 105.0)], arrows=True)
    pid.valve_check(vp, (182.0, 49.0), size=9.0, tag="CV-102")
    pid.valve_gate(vp, (208.0, 49.0), size=9.0, tag="XV-104")

    # Pressure Indicator on discharge header
    pid.instrument_bubble(vp, (226.0, 134.0), "PI", "101", mounted="field", connect_to=(226.0, 105.0))

    # 4. Main Discharge Header -> Heat Exchanger E-101 -> Flow Control Valve FCV-101 -> Plant Supply
    pid.process_pipe(vp, [(226.0, 105.0), (255.0, 105.0)], line_tag="100-CW-102", tag_segment=0, arrows=False)
    pid.heat_exchanger(vp, (265.0, 105.0), radius=10.0, tag="E-101", title="COOLER")

    # Cooling water outlet to Flow Control Valve & Plant header (line tag clear of FCV-101)
    pid.process_pipe(vp, [(275.0, 105.0), (354.0, 105.0)], arrows=False)
    pid.valve_control(vp, (318.0, 105.0), size=10.0, tag="FCV-101")
    vp.text("100-CW-103", (342.0, 99.5), height_mm=2.5, align="MIDDLE_CENTER", layer="text")
    vp.text("TO PLANT SUPPLY ->", (354.0, 111.5), height_mm=2.5, align="MIDDLE_RIGHT", layer="text")

    # Flow transmitter & FIC loop controlling FCV-101
    pid.instrument_bubble(vp, (292.0, 134.0), "FT", "101", mounted="field", connect_to=(292.0, 105.0))
    pid.instrument_bubble(vp, (318.0, 134.0), "FIC", "101", mounted="panel")
    pid.signal_line(vp, [(297.5, 134.0), (312.5, 134.0)])
    pid.signal_line(vp, [(318.0, 128.5), (318.0, 116.5)])

    # Temperature indicator after cooler
    pid.instrument_bubble(vp, (265.0, 134.0), "TI", "102", mounted="field", connect_to=(265.0, 115.0))

    # 5. Equipment schedule (top-right, cleanly clear of revision table) & Notes (bottom-left)
    canvas.add_bom_table(top_right=(ib.xmax - 3.0, ib.ymax - 3.0), title="EQUIPMENT & VALVE SCHEDULE")
    canvas.add_notes_block(origin=(ib.xmin + 8.0, ib.ymin + 36.0))
    return canvas
