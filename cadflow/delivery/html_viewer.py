"""Self-contained, offline interactive 2D CAD HTML delivery & review viewer."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

from cadflow.models.review import ReviewReport
from cadflow.models.spec import TaskSpec
from cadflow.models.state import RunState
from cadflow.standards import get_standard


def generate_interactive_html(
    svg_path: str | Path,
    spec: TaskSpec,
    manifest: dict[str, Any],
    report: ReviewReport | None,
    state: RunState | None,
    output_html: str | Path,
    file_links: dict[str, str] | None = None,
) -> Path:
    """Generate a single-file offline interactive CAD viewer (zoom/pan, layers, measure, QA overlay, BOM)."""
    svg_raw = Path(svg_path).read_text(encoding="utf-8")
    # Strip XML declaration so SVG embeds cleanly inside HTML5
    if svg_raw.startswith("<?xml"):
        svg_raw = svg_raw.split("?>", 1)[1].strip()

    std = get_standard(spec.standard)
    is_zh = std.language == "zh"

    sheet_w = float(manifest["sheet"]["width_mm"])
    sheet_h = float(manifest["sheet"]["height_mm"])
    scale_ratio = spec.sheet.scale_ratio

    # Build layer metadata list in order of presence in manifest
    layer_counts = (report.metrics.get("layer_breakdown", {}) if report else {})
    layers_payload = []
    for lname, linfo in manifest.get("layers", {}).items():
        cnt = int(layer_counts.get(lname, 0))
        if cnt > 0 or not layer_counts:
            layers_payload.append(
                {
                    "name": lname,
                    "semantic": linfo.get("semantic", ""),
                    "color": linfo.get("color_hex", "#111111"),
                    "dark": linfo.get("dark_hex", "#ffffff"),
                    "lw": linfo.get("lineweight_mm", 0.25),
                    "lt": linfo.get("linetype", "CONTINUOUS"),
                    "desc": linfo.get("description", ""),
                    "count": cnt,
                }
            )

    issues_payload = [i.model_dump() for i in report.issues] if report else []
    checks_payload = [c.model_dump() for c in report.checks] if report else []
    iterations_payload = [it.model_dump() for it in state.iterations] if state else []
    feedback_payload = [fb.model_dump() for fb in state.human_feedback] if state else []
    bom_payload = manifest.get("bom", [])
    dims_payload = manifest.get("dimensions", [])
    params_payload = {
        k: (v.model_dump() if hasattr(v, "model_dump") else {"value": v, "unit": ""})
        for k, v in spec.parameters.items()
    }

    status_str = state.status.value if state else ("AWAITING_APPROVAL" if (report and report.passed) else "BUILT")
    verdict_pass = bool(report.passed) if report else False
    error_cnt = report.error_count if report else 0
    warn_cnt = report.warning_count if report else 0

    data_blob = json.dumps(
        {
            "sheetW": sheet_w,
            "sheetH": sheet_h,
            "scaleRatio": scale_ratio,
            "scaleText": spec.sheet.scale,
            "layers": layers_payload,
            "issues": issues_payload,
            "checks": checks_payload,
            "bom": bom_payload,
            "dimensions": dims_payload,
            "params": params_payload,
            "notes": spec.notes or std.default_notes(spec.domain),
            "iterations": iterations_payload,
            "feedback": feedback_payload,
            "files": file_links or {},
            "isZh": is_zh,
        },
        ensure_ascii=False,
    )

    badge_cls = "badge-ok" if status_str == "DELIVERED" else ("badge-pass" if verdict_pass else "badge-fail")
    title_html = escape(f"{spec.metadata.drawing_no} — {spec.metadata.title}")

    html = f"""<!DOCTYPE html>
<html lang="{'zh-CN' if is_zh else 'en'}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title_html} | CAD-Flow Preview</title>
<style>
  :root {{
    --bg: #0f172a;
    --panel: #111827;
    --panel-2: #1e293b;
    --border: #334155;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --ok: #22c55e;
    --warn: #f59e0b;
    --err: #ef4444;
  }}
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0; padding: 0; height: 100%; overflow: hidden;
    background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 13px;
  }}
  .app {{ display: flex; flex-direction: column; height: 100vh; }}
  .topbar {{
    height: 50px; padding: 0 14px; display: flex; align-items: center; justify-content: space-between;
    background: var(--panel); border-bottom: 1px solid var(--border); gap: 12px; flex-shrink: 0;
  }}
  .brand {{ display: flex; align-items: center; gap: 10px; min-width: 0; }}
  .logo {{
    font-weight: 700; letter-spacing: 0.4px; color: var(--accent);
    background: rgba(56,189,248,0.12); border: 1px solid rgba(56,189,248,0.35);
    padding: 3px 8px; border-radius: 6px; font-size: 12px; white-space: nowrap;
  }}
  .title-text {{ font-weight: 600; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .pill {{
    padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; white-space: nowrap;
    background: var(--panel-2); border: 1px solid var(--border); color: var(--muted);
  }}
  .badge-ok {{ background: rgba(34,197,94,0.18); border-color: rgba(34,197,94,0.5); color: #86efac; }}
  .badge-pass {{ background: rgba(56,189,248,0.18); border-color: rgba(56,189,248,0.5); color: #7dd3fc; }}
  .badge-fail {{ background: rgba(239,68,68,0.18); border-color: rgba(239,68,68,0.5); color: #fca5a5; }}
  .toolbar {{ display: flex; align-items: center; gap: 6px; flex-shrink: 0; }}
  .btn {{
    background: var(--panel-2); color: var(--text); border: 1px solid var(--border);
    padding: 5px 10px; border-radius: 6px; cursor: pointer; font-size: 12px;
    transition: all 0.15s ease; white-space: nowrap;
  }}
  .btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .btn.active {{ background: rgba(56,189,248,0.2); border-color: var(--accent); color: var(--accent); }}

  .workspace {{ flex: 1; display: flex; min-height: 0; }}
  .viewport-wrap {{
    flex: 1; position: relative; overflow: hidden; background: #1e293b;
    background-image: radial-gradient(rgba(148,163,184,0.16) 1px, transparent 1px);
    background-size: 20px 20px; cursor: grab; user-select: none;
  }}
  .viewport-wrap.dragging {{ cursor: grabbing; }}
  .viewport-wrap.measuring {{ cursor: crosshair; }}
  #canvas-stage {{
    position: absolute; top: 0; left: 0; transform-origin: 0 0;
    box-shadow: 0 18px 50px rgba(0,0,0,0.45);
  }}
  #canvas-stage svg {{ display: block; }}

  .hud {{
    position: absolute; bottom: 12px; left: 12px; display: flex; gap: 8px; pointer-events: none;
  }}
  .hud-pill {{
    background: rgba(15,23,42,0.88); border: 1px solid var(--border); border-radius: 6px;
    padding: 5px 10px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px;
    color: var(--text); backdrop-filter: blur(6px);
  }}

  .sidebar {{
    width: 360px; max-width: 42vw; background: var(--panel); border-left: 1px solid var(--border);
    display: flex; flex-direction: column; flex-shrink: 0;
  }}
  .tabs {{
    display: flex; border-bottom: 1px solid var(--border); background: #0b1220;
  }}
  .tab {{
    flex: 1; text-align: center; padding: 10px 6px; cursor: pointer; color: var(--muted);
    font-weight: 600; font-size: 12px; border-bottom: 2px solid transparent;
  }}
  .tab.active {{ color: var(--accent); border-bottom-color: var(--accent); background: var(--panel); }}
  .tab-body {{ flex: 1; overflow-y: auto; padding: 12px; display: none; }}
  .tab-body.active {{ display: block; }}

  .card {{
    background: var(--panel-2); border: 1px solid var(--border); border-radius: 8px;
    padding: 10px 12px; margin-bottom: 10px;
  }}
  .card h4 {{ margin: 0 0 8px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.4px; color: var(--muted); }}
  .layer-row {{
    display: flex; align-items: center; gap: 8px; padding: 6px 4px;
    border-bottom: 1px solid rgba(51,65,85,0.5);
  }}
  .layer-row:last-child {{ border-bottom: none; }}
  .swatch {{ width: 12px; height: 12px; border-radius: 3px; border: 1px solid rgba(255,255,255,0.3); flex-shrink: 0; }}
  .layer-name {{ font-family: ui-monospace, monospace; font-size: 12px; font-weight: 600; }}
  .layer-desc {{ font-size: 11px; color: var(--muted); }}
  .layer-meta {{ margin-left: auto; font-size: 11px; color: var(--muted); white-space: nowrap; }}

  .check-row {{
    display: flex; justify-content: space-between; align-items: flex-start; gap: 8px;
    padding: 6px 0; border-bottom: 1px solid rgba(51,65,85,0.45);
  }}
  .check-row:last-child {{ border-bottom: none; }}
  .st-pass {{ color: var(--ok); font-weight: 700; font-size: 11px; }}
  .st-fail {{ color: var(--err); font-weight: 700; font-size: 11px; }}

  .issue-item {{
    padding: 8px; border-radius: 6px; margin-bottom: 6px; cursor: pointer;
    border-left: 3px solid var(--warn); background: rgba(15,23,42,0.55);
  }}
  .issue-item.ERROR {{ border-left-color: var(--err); }}
  .issue-item.INFO {{ border-left-color: var(--accent); }}
  .issue-item:hover {{ background: rgba(56,189,248,0.1); }}
  .issue-code {{ font-family: ui-monospace, monospace; font-weight: 700; font-size: 11px; }}
  .issue-sug {{ color: var(--muted); font-size: 11px; margin-top: 4px; }}

  table.mini {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  table.mini th, table.mini td {{
    border-bottom: 1px solid rgba(51,65,85,0.5); padding: 5px 6px; text-align: left;
  }}
  table.mini th {{ color: var(--muted); font-weight: 600; font-size: 11px; }}

  .file-link {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 7px 9px; margin-bottom: 6px; border-radius: 6px;
    background: rgba(15,23,42,0.65); border: 1px solid var(--border);
    color: var(--text); text-decoration: none;
  }}
  .file-link:hover {{ border-color: var(--accent); color: var(--accent); }}
  .note-line {{ font-size: 12px; line-height: 1.5; margin-bottom: 4px; color: #cbd5e1; }}
</style>
</head>
<body>
<div class="app">
  <header class="topbar">
    <div class="brand">
      <span class="logo">CAD-FLOW</span>
      <span class="title-text">{title_html}</span>
      <span class="pill">{escape(std.code.value.upper())} · {escape(spec.sheet.size.value)} · {escape(spec.sheet.scale)} · Rev.{escape(spec.metadata.rev)}</span>
      <span class="pill {badge_cls}">{escape(status_str)} ({error_cnt}E / {warn_cnt}W)</span>
    </div>
    <div class="toolbar">
      <button class="btn" id="btn-zoom-in" title="Zoom In">+</button>
      <button class="btn" id="btn-zoom-out" title="Zoom Out">-</button>
      <button class="btn" id="btn-fit">{'适应画布' if is_zh else 'Fit Sheet'}</button>
      <button class="btn" id="btn-theme">{'蓝图暗色' if is_zh else 'Blueprint Dark'}</button>
      <button class="btn" id="btn-measure">{'测距' if is_zh else 'Measure'}</button>
      <button class="btn active" id="btn-issues">{'问题标注' if is_zh else 'QA Overlay'}</button>
    </div>
  </header>

  <div class="workspace">
    <main class="viewport-wrap" id="viewport">
      <div id="canvas-stage">{svg_raw}</div>
      <div class="hud">
        <div class="hud-pill" id="hud-coords">Sheet: 0.0, 0.0 mm</div>
        <div class="hud-pill" id="hud-zoom">100%</div>
        <div class="hud-pill" id="hud-measure" style="display:none;"></div>
      </div>
    </main>

    <aside class="sidebar">
      <div class="tabs">
        <div class="tab active" data-tab="qa">{'审图 QA' if is_zh else 'QA Audit'}</div>
        <div class="tab" data-tab="layers">{'图层' if is_zh else 'Layers'}</div>
        <div class="tab" data-tab="spec">{'规格 & BOM' if is_zh else 'Spec & BOM'}</div>
        <div class="tab" data-tab="files">{'交付 & 版本' if is_zh else 'Files'}</div>
      </div>
      <div class="tab-body active" id="tab-qa"></div>
      <div class="tab-body" id="tab-layers"></div>
      <div class="tab-body" id="tab-spec"></div>
      <div class="tab-body" id="tab-files"></div>
    </aside>
  </div>
</div>

<script>
const DATA = {data_blob};

(function() {{
  const viewport = document.getElementById('viewport');
  const stage = document.getElementById('canvas-stage');
  const svg = stage.querySelector('svg');
  const hudCoords = document.getElementById('hud-coords');
  const hudZoom = document.getElementById('hud-zoom');
  const hudMeasure = document.getElementById('hud-measure');

  const W = DATA.sheetW;
  const H = DATA.sheetH;
  // Render SVG base size in CSS px (3 px per mm) for crisp zooming
  const BASE_PX_PER_MM = 3.0;
  svg.setAttribute('width', (W * BASE_PX_PER_MM) + 'px');
  svg.setAttribute('height', (H * BASE_PX_PER_MM) + 'px');

  // Create interactive SVG overlay group for QA issue highlights & measurement ruler
  const NS = 'http://www.w3.org/2000/svg';
  const overlayQA = document.createElementNS(NS, 'g');
  overlayQA.setAttribute('id', 'cad-qa-overlay');
  svg.appendChild(overlayQA);

  const overlayMeasure = document.createElementNS(NS, 'g');
  overlayMeasure.setAttribute('id', 'cad-measure-overlay');
  svg.appendChild(overlayMeasure);

  let scale = 1.0, tx = 0, ty = 0;
  let dragging = false, startX = 0, startY = 0;
  let measureMode = false, mPt1 = null;
  let darkMode = false;
  let showQA = true;

  function applyTransform() {{
    stage.style.transform = `translate(${{tx}}px, ${{ty}}px) scale(${{scale}})`;
    hudZoom.textContent = Math.round(scale * 100) + '%';
  }}

  function fitSheet() {{
    const rect = viewport.getBoundingClientRect();
    const pad = 28;
    const sw = W * BASE_PX_PER_MM;
    const sh = H * BASE_PX_PER_MM;
    scale = Math.min((rect.width - pad * 2) / sw, (rect.height - pad * 2) / sh);
    tx = (rect.width - sw * scale) / 2;
    ty = (rect.height - sh * scale) / 2;
    applyTransform();
  }}

  function clientToSheetMM(clientX, clientY) {{
    const rect = viewport.getBoundingClientRect();
    const sx = (clientX - rect.left - tx) / (scale * BASE_PX_PER_MM);
    const sySvg = (clientY - rect.top - ty) / (scale * BASE_PX_PER_MM);
    return {{ x: sx, y: H - sySvg, svgY: sySvg }};
  }}

  function zoomAt(factor, clientX, clientY) {{
    const rect = viewport.getBoundingClientRect();
    const mx = clientX - rect.left;
    const my = clientY - rect.top;
    const next = Math.max(0.15, Math.min(12.0, scale * factor));
    const ratio = next / scale;
    tx = mx - (mx - tx) * ratio;
    ty = my - (my - ty) * ratio;
    scale = next;
    applyTransform();
  }}

  viewport.addEventListener('wheel', (e) => {{
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.15 : 1 / 1.15;
    zoomAt(factor, e.clientX, e.clientY);
  }}, {{ passive: false }});

  viewport.addEventListener('mousedown', (e) => {{
    if (measureMode) {{
      const pt = clientToSheetMM(e.clientX, e.clientY);
      if (!mPt1) {{
        mPt1 = pt;
        overlayMeasure.innerHTML = `<circle cx="${{pt.x.toFixed(2)}}" cy="${{pt.svgY.toFixed(2)}}" r="1.4" fill="#f59e0b"/>`;
        hudMeasure.style.display = 'block';
        hudMeasure.textContent = DATA.isZh ? '点击第二点完成测距...' : 'Click second point to measure...';
      }} else {{
        const dx = pt.x - mPt1.x;
        const dy = pt.y - mPt1.y;
        const sheetDist = Math.hypot(dx, dy);
        const modelDist = sheetDist / (DATA.scaleRatio || 1.0);
        overlayMeasure.innerHTML =
          `<line x1="${{mPt1.x.toFixed(2)}}" y1="${{mPt1.svgY.toFixed(2)}}" x2="${{pt.x.toFixed(2)}}" y2="${{pt.svgY.toFixed(2)}}" stroke="#f59e0b" stroke-width="0.6" stroke-dasharray="2,1"/>` +
          `<circle cx="${{mPt1.x.toFixed(2)}}" cy="${{mPt1.svgY.toFixed(2)}}" r="1.4" fill="#f59e0b"/>` +
          `<circle cx="${{pt.x.toFixed(2)}}" cy="${{pt.svgY.toFixed(2)}}" r="1.4" fill="#f59e0b"/>`;
        hudMeasure.style.display = 'block';
        hudMeasure.textContent = `Δ=${{modelDist.toFixed(2)}} mm (model) | ${{sheetDist.toFixed(2)}} mm (sheet)`;
        mPt1 = null;
      }}
      return;
    }}
    dragging = true;
    startX = e.clientX - tx;
    startY = e.clientY - ty;
    viewport.classList.add('dragging');
  }});

  window.addEventListener('mousemove', (e) => {{
    const pt = clientToSheetMM(e.clientX, e.clientY);
    if (pt.x >= 0 && pt.x <= W && pt.y >= 0 && pt.y <= H) {{
      hudCoords.textContent = `Sheet: ${{pt.x.toFixed(1)}}, ${{pt.y.toFixed(1)}} mm`;
    }}
    if (!dragging) return;
    tx = e.clientX - startX;
    ty = e.clientY - startY;
    applyTransform();
  }});

  window.addEventListener('mouseup', () => {{
    dragging = false;
    viewport.classList.remove('dragging');
  }});

  document.getElementById('btn-zoom-in').onclick = () => {{
    const r = viewport.getBoundingClientRect();
    zoomAt(1.25, r.left + r.width / 2, r.top + r.height / 2);
  }};
  document.getElementById('btn-zoom-out').onclick = () => {{
    const r = viewport.getBoundingClientRect();
    zoomAt(0.8, r.left + r.width / 2, r.top + r.height / 2);
  }};
  document.getElementById('btn-fit').onclick = fitSheet;

  document.getElementById('btn-theme').onclick = (e) => {{
    darkMode = !darkMode;
    svg.classList.toggle('cad-theme-dark', darkMode);
    svg.classList.toggle('cad-theme-light', !darkMode);
    e.target.classList.toggle('active', darkMode);
    e.target.textContent = darkMode ? (DATA.isZh ? '白底打印' : 'Paper White') : (DATA.isZh ? '蓝图暗色' : 'Blueprint Dark');
  }};

  document.getElementById('btn-measure').onclick = (e) => {{
    measureMode = !measureMode;
    mPt1 = null;
    viewport.classList.toggle('measuring', measureMode);
    e.target.classList.toggle('active', measureMode);
    if (!measureMode) {{
      overlayMeasure.innerHTML = '';
      hudMeasure.style.display = 'none';
    }}
  }};

  document.getElementById('btn-issues').onclick = (e) => {{
    showQA = !showQA;
    e.target.classList.toggle('active', showQA);
    overlayQA.style.display = showQA ? '' : 'none';
  }};

  // Draw QA bounding box overlays
  function renderQAOverlay(focusId) {{
    overlayQA.innerHTML = '';
    DATA.issues.forEach((iss) => {{
      if (!iss.bbox) return;
      const b = iss.bbox;
      const color = iss.severity === 'ERROR' ? '#ef4444' : (iss.severity === 'WARNING' ? '#f59e0b' : '#38bdf8');
      const isFocus = focusId && iss.id === focusId;
      const pad = isFocus ? 2.5 : 1.0;
      const x = b.xmin - pad;
      const y = H - (b.ymax + pad);
      const rw = Math.max(2.0, (b.xmax - b.xmin) + pad * 2);
      const rh = Math.max(2.0, (b.ymax - b.ymin) + pad * 2);
      const rect = document.createElementNS(NS, 'rect');
      rect.setAttribute('x', x.toFixed(2));
      rect.setAttribute('y', y.toFixed(2));
      rect.setAttribute('width', rw.toFixed(2));
      rect.setAttribute('height', rh.toFixed(2));
      rect.setAttribute('fill', color);
      rect.setAttribute('fill-opacity', isFocus ? '0.26' : '0.10');
      rect.setAttribute('stroke', color);
      rect.setAttribute('stroke-width', isFocus ? '1.2' : '0.55');
      rect.setAttribute('stroke-dasharray', isFocus ? '' : '2,1');
      overlayQA.appendChild(rect);
    }});
  }}
  renderQAOverlay(null);

  // Sidebar Tabs
  document.querySelectorAll('.tab').forEach((t) => {{
    t.onclick = () => {{
      document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
      document.querySelectorAll('.tab-body').forEach(x => x.classList.remove('active'));
      t.classList.add('active');
      document.getElementById('tab-' + t.dataset.tab).classList.add('active');
    }};
  }});

  // Populate QA Tab
  const qaEl = document.getElementById('tab-qa');
  let qaHtml = `<div class="card"><h4>${{DATA.isZh ? '规则检查项' : 'Deterministic & Visual Checks'}}</h4>`;
  DATA.checks.forEach((c) => {{
    qaHtml += `<div class="check-row"><div><div style="font-weight:600">${{c.name}}</div><div style="font-size:11px;color:#94a3b8">${{c.details}}</div></div><span class="${{c.passed ? 'st-pass' : 'st-fail'}}">${{c.passed ? 'PASS' : 'FAIL'}}</span></div>`;
  }});
  qaHtml += `</div>`;
  qaHtml += `<div class="card"><h4>${{DATA.isZh ? '发现的问题（点击定位高亮）' : 'Findings (Click to Highlight)'}} (${{DATA.issues.length}})</h4>`;
  if (!DATA.issues.length) {{
    qaHtml += `<div style="color:#86efac">${{DATA.isZh ? '未发现任何错误或警告，图纸完全符合规范。' : 'All audit checks passed with zero issues.'}}</div>`;
  }} else {{
    DATA.issues.forEach((iss) => {{
      qaHtml += `<div class="issue-item ${{iss.severity}}" data-issue-id="${{iss.id}}">` +
        `<div class="issue-code">[${{iss.severity}}] ${{iss.code}}</div>` +
        `<div>${{iss.message}}</div>` +
        (iss.suggestion ? `<div class="issue-sug">→ ${{iss.suggestion}}</div>` : '') +
        `</div>`;
    }});
  }}
  qaHtml += `</div>`;
  if (DATA.feedback.length) {{
    qaHtml += `<div class="card"><h4>${{DATA.isZh ? '人工审核与签核记录' : 'Human Review Log'}}</h4>`;
    DATA.feedback.forEach((fb) => {{
      qaHtml += `<div class="note-line"><b>[${{fb.action.toUpperCase()}}]</b> v${{fb.iteration}} · ${{fb.reviewer}}: ${{fb.comment}}</div>`;
    }});
    qaHtml += `</div>`;
  }}
  qaEl.innerHTML = qaHtml;
  qaEl.querySelectorAll('.issue-item').forEach((el) => {{
    el.onclick = () => {{
      const id = el.dataset.issueId;
      renderQAOverlay(id);
      const iss = DATA.issues.find(x => x.id === id);
      if (iss && iss.bbox) {{
        const cx = (iss.bbox.xmin + iss.bbox.xmax) / 2;
        const cy = H - (iss.bbox.ymin + iss.bbox.ymax) / 2;
        const rect = viewport.getBoundingClientRect();
        scale = Math.max(scale, 2.0);
        tx = rect.width / 2 - cx * BASE_PX_PER_MM * scale;
        ty = rect.height / 2 - cy * BASE_PX_PER_MM * scale;
        applyTransform();
      }}
    }};
  }});

  // Populate Layers Tab
  const layEl = document.getElementById('tab-layers');
  let layHtml = `<div style="display:flex;gap:6px;margin-bottom:8px;">` +
    `<button class="btn" id="lay-all">${{DATA.isZh ? '全部显示' : 'Show All'}}</button>` +
    `<button class="btn" id="lay-geom">${{DATA.isZh ? '仅轮廓与图框' : 'Outlines Only'}}</button>` +
    `</div><div class="card">`;
  DATA.layers.forEach((l) => {{
    layHtml += `<label class="layer-row" style="cursor:pointer">` +
      `<input type="checkbox" checked data-layer="${{l.name}}" data-semantic="${{l.semantic}}" />` +
      `<span class="swatch" style="background:${{l.color}}"></span>` +
      `<div><div class="layer-name">${{l.name}}</div><div class="layer-desc">${{l.desc}}</div></div>` +
      `<span class="layer-meta">${{l.lw}}mm · ${{l.count}}</span></label>`;
  }});
  layHtml += `</div>`;
  layEl.innerHTML = layHtml;
  const setLayerVis = (name, visible) => {{
    svg.querySelectorAll(`g.cad-layer[data-layer="${{name}}"]`).forEach(g => g.style.display = visible ? '' : 'none');
  }};
  layEl.querySelectorAll('input[type="checkbox"]').forEach((cb) => {{
    cb.onchange = () => setLayerVis(cb.dataset.layer, cb.checked);
  }});
  document.getElementById('lay-all').onclick = () => {{
    layEl.querySelectorAll('input[type="checkbox"]').forEach((cb) => {{ cb.checked = true; setLayerVis(cb.dataset.layer, true); }});
  }};
  document.getElementById('lay-geom').onclick = () => {{
    const keep = new Set(['outline', 'border', 'border_thin', 'wall', 'equipment', 'piping', 'elec_power']);
    layEl.querySelectorAll('input[type="checkbox"]').forEach((cb) => {{
      const on = keep.has(cb.dataset.semantic);
      cb.checked = on;
      setLayerVis(cb.dataset.layer, on);
    }});
  }};

  // Populate Spec & BOM Tab
  const specEl = document.getElementById('tab-spec');
  let specHtml = '';
  if (Object.keys(DATA.params).length) {{
    specHtml += `<div class="card"><h4>${{DATA.isZh ? '设计参数' : 'Design Parameters'}}</h4><table class="mini"><thead><tr><th>Parameter</th><th>Value</th></tr></thead><tbody>`;
    Object.entries(DATA.params).forEach(([k, v]) => {{
      const val = (v && typeof v === 'object') ? `${{v.value}} ${{v.unit || ''}}` : v;
      specHtml += `<tr><td><code>${{k}}</code></td><td>${{val}}</td></tr>`;
    }});
    specHtml += `</tbody></table></div>`;
  }}
  if (DATA.bom.length) {{
    specHtml += `<div class="card"><h4>${{DATA.isZh ? '明细表 / BOM' : 'BOM / Schedule'}}</h4><table class="mini"><thead><tr><th>#</th><th>Tag</th><th>Name</th><th>Qty</th></tr></thead><tbody>`;
    DATA.bom.forEach((b) => {{
      specHtml += `<tr><td>${{b.item_no}}</td><td>${{b.tag || '-'}}</td><td>${{b.name}}<div style="font-size:11px;color:#94a3b8">${{b.spec || b.material || ''}}</div></td><td>${{b.qty}}</td></tr>`;
    }});
    specHtml += `</tbody></table></div>`;
  }}
  if (DATA.notes.length) {{
    specHtml += `<div class="card"><h4>${{DATA.isZh ? '技术要求' : 'Technical Notes'}}</h4>`;
    DATA.notes.forEach((n) => {{ specHtml += `<div class="note-line">${{n}}</div>`; }});
    specHtml += `</div>`;
  }}
  specEl.innerHTML = specHtml;

  // Populate Files & Versions Tab
  const filesEl = document.getElementById('tab-files');
  let fHtml = `<div class="card"><h4>${{DATA.isZh ? '交付文件清单' : 'Deliverable Files'}}</h4>`;
  const entries = Object.entries(DATA.files);
  if (!entries.length) {{
    fHtml += `<div style="color:#94a3b8">${{DATA.isZh ? '签核交付后将在此展示完整下载清单。' : 'Approve run to package final deliverable links.'}}</div>`;
  }} else {{
    entries.forEach(([label, href]) => {{
      fHtml += `<a class="file-link" href="${{href}}" target="_blank" download><span>${{label}}</span><span style="font-size:11px;color:#38bdf8">${{href}}</span></a>`;
    }});
  }}
  fHtml += `</div>`;
  if (DATA.iterations.length) {{
    fHtml += `<div class="card"><h4>${{DATA.isZh ? '版本迭代历史' : 'Iteration History'}}</h4><table class="mini"><thead><tr><th>Ver</th><th>Trigger</th><th>QA</th></tr></thead><tbody>`;
    DATA.iterations.forEach((it) => {{
      const qa = it.review_passed === null ? '-' : (it.review_passed ? 'PASS' : `${{it.error_count}}E`);
      fHtml += `<tr><td>v${{it.iteration}}</td><td>${{it.trigger}}</td><td>${{qa}}</td></tr>`;
    }});
    fHtml += `</tbody></table></div>`;
  }}
  filesEl.innerHTML = fHtml;

  fitSheet();
  window.addEventListener('resize', fitSheet);
}})();
</script>
</body>
</html>
"""

    target = Path(output_html)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    return target
