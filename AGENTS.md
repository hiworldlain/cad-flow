# AGENTS.md — Repository Guide for AI Coding Agents

This repository (`cad-flow`) is a code-driven 2D CAD automated engineering workflow supporting **Chinese GB/T** and **Australian AS 1100** standards.

## Quick Rules for Coding Agents

1. **Always follow [`skills/cad-flow/SKILL.md`](skills/cad-flow/SKILL.md)** when handling any CAD drawing request.
2. **Never bypass the 4-stage workflow**: `clarify` -> `build` -> `review` (including visual PNG inspection!) -> human approval gate (`approve` / `request-changes`) -> `deliver`.
3. **Standard Fidelity**:
   - `gb_t`: Chinese labels & technical notes, GB/T 14689 binding margin (25mm), GB/T 10609.1 / 50001 title block, **First-Angle Projection (第一角画法)** for mechanical drawings, `GB_*` layers.
   - `as1100`: English labels & technical notes, AS 1100.101 alphanumeric zone border (`A-D` / `1-6`) & Revision Table, **Third-Angle Projection (第三角画法)** for mechanical drawings, `AS_*` layers.
4. **Always inspect rendered images** (`iterations/vN/drawing.png` and `crops/*.png`) before presenting a drawing to the user for approval.
5. **Run tests** after modifying core engine code:
   ```bash
   pytest -q
   ```
