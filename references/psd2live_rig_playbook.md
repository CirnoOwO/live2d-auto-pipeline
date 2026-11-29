# Phase 4: Auto_Vtb (`psd2live` MCP) Rigging & Verification Playbook

Once the verified 3× HD PSD (`3840×3840`) is loaded in **Auto_Vtb** and auto-rigged, use the `psd2live` MCP tools to polish rigging, physics, and deformation boundaries.

---

## 1. Core `psd2live` MCP Operational Rules

1. **State & History Chaining**:
   - Call `project_get_state` once to get `historyHeadNodeId`.
   - Pass `expected_history_head_node_id` on every mutating call and chain the returned head ID.
   - Create named milestones with `history_checkpoint` after every major verified fix.
2. **Never Rebind Accessories Across Differently-Sized Deformers via `object_edit(action="bind")`**:
   - Rebinding an existing `ArtMesh` (like a hairclip, antenna, or chest badge) to a deformer with a different local bounding box shifts or stretches its vertices.
   - **Correct pattern**: Soft-delete the misplaced layer (`layer_soft_delete`), import its clean 3× PNG via `asset_import_png`, and attach it directly under the exact target deformer with `layer_add_from_asset` (using exact 3× canvas placement).
   - Exception: Moving a deformer or layer between two deformers that share the **same `[0..1]` local frame** (e.g. `DeformBustChest` / badge under `DeformBodyZBreath`) works cleanly with `object_edit(action="move", space="local")`.

---

## 2. Standard Rigging Fixes Checklist

### A. Draw Order & Layer Visibility
- Verify painter order:
  - `skirt-back` < `legwear` < `footwear` < `bottomwear` < `waist` < `topwear` < `badge`
  - `neck` < `face` < `eyewhite` < `irides` (clipped to `eyewhite`) < `eyelash` < `front hair` < `eyebrow` (or `eyebrow` above bangs per anime style)
- Remove any duplicate layers generated during import via `layer_soft_delete`.

### B. Hair Accessories Binding
- **Bangs hairclips / pins**: Bind to `DeformHairFrontPhysics` so they sway naturally with bangs.
- **Head-side antennas / hair ornaments**: Bind to `DeformHairFrontFollow` (or head deformer) so they follow 3D head turns (`ParamAngleX/Y/Z`) cleanly. Check all 8 extreme head-angle keyforms on `DeformHairFrontFollow` so props never detach from hair.

### C. Extreme Head-Turn Eye Bounds & Far-Ear Occlusion (`ParamAngleX = ±45°`)
1. **Eyes escaping face silhouette**:
   - Inspect `view_render_model` at `ParamAngleX = +45` and `-45` (plus `ParamEyeBallX = ±1.0`).
   - If the far eye protrudes past the cheek contour, tighten horizontal displacement in `DeformFeatureDisplacement` keyforms at `ParamAngleX = ±45°` (and verify `ParamEyeBallX` clamping).
2. **Far-ear peeking awkwardly on opposite turn**:
   - On `DeformEarOcclusionR` (at `ParamAngleX = +45°`) and `DeformEarOcclusionL` (at `ParamAngleX = -45°`), set far-ear opacity to `0.0` via `keyform_set` so the far ear cleanly fades behind the head at full profile turn.

### D. Mouth Lip-Line Refinement
- Auto_Vtb generates `ArtMeshMouth_lip_0` and `ArtMeshMouth_lip_1` lip outlines that often look too thick/blocky by default.
- Soften lip opacity across `ParamMouthOpenY` (`0.0 -> 1.0`) using `keyform_set`:
  - `ArtMeshMouth_lip_0`: ~`0.82` (closed) → ~`0.40` (open)
  - `ArtMeshMouth_lip_1`: `0.0` (closed) → ~`0.22` (open)
- Inspect closed (`0.0`), half-open (`0.5`), full-open (`1.0`), and smile (`ParamMouthForm = +1.0`) close-ups via `view_render_model`.

### E. Strict Chest-Only Bust Bounce Isolation (CRITICAL for Coats / Jackets / Rigid Badges)
By default, Auto_Vtb's coarse `DeformBust` covers the entire torso, causing **outer lab coats, jackets, waist belts, and rigid chest badges** to wobble unnaturally when `ParamBust` / `ParamBustX` moves!

**Exact Verified Fix:**
1. Inspect `topwear` (`ArtMeshTopwear`) and `DeformBodyZBreath` vs `DeformBust`.
2. Create a dense warp deformer `DeformBustChest` (`warp_create`, grid e.g. `16×24`) **directly under `DeformBodyZBreath`** (NOT under `DeformBust`!).
   - *Critical Gotcha*: If you delete `ParamBust` and `ParamBustX` keyforms from `DeformBust`, `DeformBust` loses its geometry/deform pipeline — any child left under an emptied `DeformBust` stops moving completely (0 px)! Always place `DeformBustChest` and `ArtMeshTopwear` directly under `DeformBodyZBreath` (with `ArtMeshTopwear` inside `DeformBustChest`).
3. Clear the coarse `ParamBust` and `ParamBustX` axes on old `DeformBust` (`keyform_delete`).
4. On `DeformBustChest`, author `ParamBust` (`-1, 0, +1`) and `ParamBustX` (`-1, 0, +1`) moving **ONLY the interior bust grid vertices** (small natural amplitude, e.g. `dx = ±0.004`, `dy = ±0.0045` in normalized grid space; keep all collar, coat lapel, outer coat edge, shoulder, and waist vertices strictly at delta `0`).
5. Bind rigid chest props (like an ID badge / logo card) directly to `DeformBodyZBreath` (outside `DeformBustChest`) so the rigid card never warps or bends.
6. **Mandatory Pixel-Diff Verification**:
   - Render `topwear` + badge at `ParamBust = 0`, `ParamBust = +1`, `ParamBust = -1`, `ParamBustX = ±1` using `view_render_model`.
   - Compute an absolute pixel-diff heatmap in Python: assert **> 0 pixels move cleanly inside the inner chest region** AND **0 pixels move on the outer lab coat, waist, and rigid badge**!

---

## 3. Mandatory Multi-Pose Visual QA Matrix (Before Export)

Render and visually inspect (`view_render_poses` / `view_render_model` + `read_file`) across:
1. **9-Pose Head Grid**: `ParamAngleX ∈ {-45, 0, +45}` × `ParamAngleY ∈ {-30, 0, +30}` (check eyes inside face, continuous chin, far-ear fade, hairclips/antennas staying attached).
2. **Extreme Eye Gaze**: `ParamEyeBallY = -1.0` (no flat-top iris gap), `ParamEyeBallX = ±1.0` at `AngleX = ±45°` (no face spillover), blink (`ParamEyeLOpen/ROpen = 0.0`).
3. **Mouth Matrix**: `ParamMouthOpenY ∈ {0.0, 0.5, 1.0}` × `ParamMouthForm ∈ {-1.0, 0.0, +1.0}`.
4. **Bust & Body Physics**: `ParamBust = ±1`, `ParamBustX = ±1`, `ParamBodyAngleZ = ±10`, `ParamBreath = 1`, `ParamHairFront/Back = ±1`, `ParamSkirtSwing = ±1`.
