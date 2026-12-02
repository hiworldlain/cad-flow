# cad-flow

**Code-driven 2D CAD Automated Engineering Workflow (CAD-as-Code)**  
面向 **2D 机械零件工程图** 与 **2D 工程/建筑布置/P&ID/电气图** 的四阶段自动化工作流引擎，原生支持 **中国国家标准 (GB/T)** 与 **澳洲标准 (AS 1100)**。

---

## 核心特性

- **四阶段状态机流水线**：`明确任务 (Clarify)` → `代码化制图 (Build)` → `三层审核与自修复 (Review & Fix)` → `人工签核与交付 (Approve & Deliver)`，每轮迭代自动保留版本快照（`iterations/v1/`, `v2/`, ...）。
- **双制图标准原生合规**：
  - **中国国标 (`gb_t`)**：GB/T 14689 图幅与装订边（25 mm）、GB/T 10609.1 机械标题栏与 GB/T 50001 工程标题栏、**第一角画法 (First-Angle)** 与投影符号、`GB_*` 标准图层、中文字体原生矢量渲染（PDF/SVG/PNG 无乱码）。
  - **澳洲标准 (`as1100`)**：AS 1100.101 边距与分区坐标网格（`1–6 / A–D`）、AS 1100 标题栏与修订记录表（Revision Table）、**第三角画法 (Third-Angle)** 与投影符号、`AS_*` 标准图层、英文工程规范说明。
- **四大工程绘图领域积木库**：
  - **机械零件 (`mechanical`)**：螺栓孔阵 PCD、内螺纹孔、键槽内孔、腰形槽、半剖/全剖金属剖面线、线性/直径/半径/公差标注、GD&T 形位公差框格、基准符号、表面粗糙度 `Ra`。
  - **建筑/厂房设备布置 (`architectural`)**：定位轴网气泡与轴距链、双线剖面墙体、结构柱、单/双开门与开启弧、采光窗、设备轮廓与双点画线检修包络、指北针、标高符号。
  - **管路工艺流程图 (`pid`)**：立式储罐、离心泵、壳管换热器、闸阀/球阀/止回阀/气动调节阀、ISA-5.1 / AS 1101 仪表气泡（现场/盘装/DCS）、工艺管线流向与信号线。
  - **电气控制原理图 (`electrical`)**：五线电源母排（`L1/L2/L3/N/PE`）、三极断路器、交流接触器、热过载继电器、三相异步电机、熔断器、常开/常闭触点、启停按钮、指示灯与保护接地。
- **三层把关 + 人工门禁**：
  - **L1 几何完整性**：退化图元、重复实体、闭合轮廓、**图框越界检测**、**标题栏/修订表侵入检测**。
  - **L2 标准与规格一致性**：`GB_*` / `AS_*` 图层合规、第一角/第三角画法校验、标题栏必填字段、**`spec.yaml` 关键尺寸误差核对**、字高可读性与标注重叠检测。
  - **L3 视觉审图与自修复**：自动导出整图与分视图高清裁剪图，支持接入多模态 VLM API 或由 AI Coding Agent 亲自“看图审图”并自动修复；通过后进入 `AWAITING_APPROVAL` 人工门禁，签核后自动盖章写入标题栏并打包交付。
- **混合自动化驱动**：
  - **AI 对话驱动（零 API Key）**：内置 [`skills/cad-flow/SKILL.md`](skills/cad-flow/SKILL.md) 与 [`AGENTS.md`](AGENTS.md)，直接在 Antigravity / Claude Code / Cursor 中用自然语言驱动整套流水线。
  - **CLI + 可选 LLM/VLM API 驱动**：支持命令行分步控制，或配置 `CADFLOW_LLM_API_KEY`（兼容 OpenAI / Gemini / DeepSeek / 通义千问 / Ollama 等）一行无人值守全自动运行。
- **单文件离线交互式交付预览页 (`preview.html`)**：
  - 无需安装任何 CAD 软件，浏览器直接打开即可滚轮缩放/拖拽、**逐层开关 CAD 图层**、白底打印/暗底蓝图切换、**鼠标两点真实毫米测距**、审图问题高亮定位、查看明细表与版本记录。

---

## 快速安装

```bash
git clone https://github.com/hiworldlain/cad-flow.git
cd cad-flow
pip install -e .
cadflow --help
```

---

## 使用方式

### 方式一：AI Coding Agent 对话驱动（推荐，无需 API Key）

在支持 Agent 的工具中打开本仓库，直接提出绘图需求，例如：

> *“帮我按澳洲 AS 1100 标准画一张 12m × 8m 的泵房设备布置图，放 2 台水泵和 1 个控制柜，留 1.2m 检修通道，A3 图幅。”*

Agent 会按 [`skills/cad-flow/SKILL.md`](skills/cad-flow/SKILL.md) 自动完成：**参数澄清 → 编写参数化代码并构建 → 规则校验与视觉审图自修复 → 生成 `preview.html` 交由你审阅 → 根据批注返工或签核交付**。

### 方式二：命令行分步控制

```bash
# 1. 初始化任务（domain: mechanical | architectural | pid | electrical；standard: gb_t | as1100）
cadflow init my_flange --domain mechanical --standard gb_t --sheet A3 --scale 1:1

# 2. 阶段一：校验需求规格与几何合理性
cadflow clarify runs/my_flange

# 3. 阶段二：执行 drawing.py 构建 DXF / SVG / PDF / PNG 与交互预览
cadflow build runs/my_flange

# 4. 阶段三：执行 L1/L2 硬规则校验 + L3 视觉审图打包
cadflow review runs/my_flange

# 5a. 若人工审阅需修改，记录批注并进入下一轮返工
cadflow request-changes runs/my_flange --reviewer "张工" --comment "外径改为160mm，增加6个均布安装孔"

# 5b. 若审阅通过，签核盖章并输出最终交付包 runs/my_flange/deliverables/
cadflow approve runs/my_flange --reviewer "张工" --comment "审核通过，准予出图"

# 查看状态与历史迭代
cadflow status runs/my_flange
```

### 方式三：接入 LLM/VLM API 全自动流水线

```bash
export CADFLOW_LLM_API_KEY="your-api-key"
export CADFLOW_LLM_BASE_URL="https://api.openai.com/v1"   # 支持任意 OpenAI 兼容接口
export CADFLOW_LLM_MODEL="gpt-4o"

cadflow run runs/auto_flange --prompt "按国标画一个外径140、内孔40H7的法兰轴承座零件图" --standard gb_t
```

---

## 内置端到端示范工程 (`examples/`)

仓库内置 5 个跨领域、双标准、全部通过 0 Error 审图验收的完整样例：

| 示例目录 | 标准 | 领域 | 特点 |
|---|---|---|---|
| `examples/gb_flange_bearing_housing` | **GB/T** | 机械零件 | A3 第一角画法、主视图半剖 + 左视图 6 孔阵与键槽、同轴度 GD&T、`Ra 1.6` |
| `examples/as1100_mounting_bracket` | **AS 1100** | 机械零件 | A3 第三角画法、三视图（Top/Front/Right）、分区网格与修订表、腰形槽、垂直度 GD&T |
| `examples/gb_pump_room_layout` | **GB/T 50001** | 建筑/设备布置 | 1:50 工业泵房平面图、轴网气泡、双线墙体门窗、设备检修包络、指北针、明细表 |
| `examples/as1100_pump_skid_pid` | **AS 1101** | 管路工艺 P&ID | 储罐、一用一备离心泵、换热器、闸/球/止回/调节阀、ISA-5.1 仪表控制回路 |
| `examples/gb_motor_starter_elec` | **GB/T 4728** | 电气原理图 | 三相异步电机直接启停（一次强电主回路 + 二次自锁控制回路 + 元器件明细表） |

一键运行全部 5 个示范案例并生成完整交付包（含 `preview.html`）：

```bash
python3 scripts/run_demos.py
```

---

## 最终交付包结构 (`deliverables/`)

```text
runs/<task_id>/deliverables/
├── preview.html                   # 离线交互式 2D 看图器（缩放/图层开关/蓝图模式/测距/QA高亮）
├── cad/
│   ├── <图号>_RevA.dxf            # AutoCAD / 中望 / 浩辰 / LibreCAD 直接打开编辑的标准 DXF
│   └── <图号>_RevA.lsp            # AutoCAD 原生 AutoLISP 脚本（APPLOAD 加载即生成全图）
├── sheets/
│   ├── <图号>_RevA.pdf            # 1:1 物理图幅矢量打印稿
│   ├── <图号>_RevA.svg            # 分图层矢量图
│   └── <图号>_RevA.png            # 高清预览图
├── reports/
│   ├── bom.csv / bom.json         # Excel 原生兼容设备/材料明细表
│   ├── review_report.md / .json   # 三层审核与人工签核报告
│   └── delivery_manifest.json     # 交付清单元数据
└── source/
    ├── spec.yaml                  # 结构化设计规格
    └── drawing.py                 # 100% 可复现的参数化 CAD 源码
```

---

## 运行测试

```bash
pytest -v
```