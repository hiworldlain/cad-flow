"""中国国标 GB/T 4728 三相异步电机直接启停控制电气原理图（一次强电 + 二次控制回路）。"""

from __future__ import annotations

from cadflow.cad import CadCanvas, electrical
from cadflow.models import TaskSpec


def build_drawing(spec: TaskSpec) -> CadCanvas:
    canvas = CadCanvas(spec)
    ib = canvas.sheet_geom.inner_box

    vp = canvas.add_view("schematic", origin=(ib.xmin + 24.0, ib.ymin + 56.0), scale=1.0, title="三相异步电机直接启停电气原理图")

    # 1. Top 5-wire power busbars (L1, L2, L3, N, PE)
    rails = electrical.power_rails(vp, 0.0, 248.0, y_top=214.0, spacing=8.0, labels=("L1", "L2", "L3", "N", "PE"))

    # =====================================================================
    # LEFT: PRIMARY 3-PHASE POWER CIRCUIT (一次主回路 3~ 380V 50Hz)
    # =====================================================================
    vp.text("一次主回路 (3~ 380V 50Hz)", (55.0, 224.0), height_mm=3.3, align="MIDDLE_CENTER", layer="text")
    cx = 55.0
    pitch = 14.0
    xs = [cx - pitch, cx, cx + pitch]

    for x, rail_name in zip(xs, ("L1", "L2", "L3")):
        ry = rails[rail_name]
        electrical.wire_junction(vp, (x, ry), layer="elec_power")
        vp.line((x, ry), (x, 158.0), layer="elec_power")        # Busbar -> QF1 top
        vp.line((x, 146.0), (x, 117.0), layer="elec_power")     # QF1 bot -> KM1 top
        vp.line((x, 107.0), (x, 81.0), layer="elec_power")      # KM1 bot -> FR1 top
        vp.line((x, 71.0), (x, 42.0), layer="elec_power")       # FR1 bot -> Motor terminals

    # Connect U/V/W leads smoothly into exact 3-phase motor circle chord (center (55, 29), r=13)
    vp.line((xs[0], 42.0), (cx - 7.0, 39.95), layer="elec_power")
    vp.line((xs[2], 42.0), (cx + 7.0, 39.95), layer="elec_power")

    electrical.circuit_breaker_3p(vp, cx, 152.0, pitch=pitch, tag="QF1", spec_text="3P 32A")
    electrical.contactor_3p(vp, cx, 112.0, pitch=pitch, tag="KM1")
    electrical.thermal_overload_3p(vp, cx, 76.0, pitch=pitch, tag="FR1")
    electrical.motor_3ph(vp, (cx, 29.0), radius=13.0, tag="M1", spec_text="3~ 7.5kW 380V", pe_y_drop=10.0)

    # Dashed divider between Primary & Control circuits
    vp.line((108.0, 12.0), (108.0, 226.0), layer="center")

    # =====================================================================
    # RIGHT: SECONDARY CONTROL CIRCUIT (二次控制回路 AC 220V)
    # =====================================================================
    vp.text("二次控制回路 (AC 220V)", (176.0, 224.0), height_mm=3.3, align="MIDDLE_CENTER", layer="text")
    c_main = 150.0   # Main start/stop/coil column
    c_latch = 184.0  # Self-holding KM1 auxiliary contact column
    c_run = 212.0    # Running indicator lamp HL1 column
    c_ret = 248.0    # Clean right return bus well clear of HL1 label

    # Tap off L1 via control fuse FU1
    electrical.wire_junction(vp, (c_main, rails["L1"]), layer="elec_power")
    vp.line((c_main, rails["L1"]), (c_main, 168.0), layer="elec_ctrl")
    electrical.fuse(vp, (c_main, 162.0), length=9.0, tag="FU1", layer="elec_ctrl")

    # Thermal overload NC contact FR1
    vp.line((c_main, 155.0), (c_main, 141.5), layer="elec_ctrl")
    electrical.contact_nc(vp, (c_main, 137.0), tag="FR1", layer="elec_ctrl")

    # Stop pushbutton SB1 (NC)
    vp.line((c_main, 132.5), (c_main, 116.5), layer="elec_ctrl")
    electrical.pushbutton(vp, (c_main, 112.0), nc=True, tag="SB1", label="停止", layer="elec_ctrl")

    # Branch point above SB2 (y = 97) to self-holding KM1(NO)
    vp.line((c_main, 107.5), (c_main, 89.5), layer="elec_ctrl")
    electrical.wire_junction(vp, (c_main, 97.0), layer="elec_ctrl")
    vp.line((c_main, 97.0), (c_latch, 97.0), layer="elec_ctrl")
    vp.line((c_latch, 97.0), (c_latch, 89.5), layer="elec_ctrl")

    # Start pushbutton SB2 (NO) & parallel KM1 self-holding NO contact
    electrical.pushbutton(vp, (c_main, 85.0), nc=False, tag="SB2", label="启动", layer="elec_ctrl")
    electrical.contact_no(vp, (c_latch, 85.0), tag="KM1", layer="elec_ctrl")

    # Re-join below SB2/KM1 at y = 72
    vp.line((c_main, 80.5), (c_main, 58.25), layer="elec_ctrl")
    vp.line((c_latch, 80.5), (c_latch, 72.0), layer="elec_ctrl")
    vp.line((c_latch, 72.0), (c_main, 72.0), layer="elec_ctrl")
    electrical.wire_junction(vp, (c_main, 72.0), layer="elec_ctrl")

    # Contactor coil KM1 & parallel Run Lamp HL1
    electrical.coil(vp, (c_main, 55.0), tag="KM1", layer="elec_ctrl")
    vp.line((c_main, 72.0), (c_run, 72.0), layer="elec_ctrl")
    electrical.wire_junction(vp, (c_latch, 72.0), layer="elec_ctrl")
    vp.line((c_run, 72.0), (c_run, 59.5), layer="elec_ctrl")
    electrical.pilot_lamp(vp, (c_run, 55.0), radius=4.5, tag="HL1", color_label="运行", layer="elec_ctrl")

    # Common return neutral bus at y = 34 up to Neutral rail N
    vp.line((c_main, 51.75), (c_main, 34.0), layer="elec_ctrl")
    vp.line((c_run, 50.5), (c_run, 34.0), layer="elec_ctrl")
    vp.line((c_main, 34.0), (c_ret, 34.0), layer="elec_ctrl")
    vp.line((c_ret, 34.0), (c_ret, rails["N"]), layer="elec_ctrl")
    electrical.wire_junction(vp, (c_ret, rails["N"]), layer="elec_ctrl")

    # BOM table (top-right) & Technical Notes (bottom-left)
    canvas.add_bom_table(top_right=(ib.xmax - 3.0, ib.ymax - 3.0), title="电气元器件明细表")
    canvas.add_notes_block(origin=(ib.xmin + 8.0, ib.ymin + 28.0))
    return canvas
