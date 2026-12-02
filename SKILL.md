---
name: live2d-auto-pipeline
description: >-
  End-to-end 3-mode Live2D Cubism 5 production pipeline turning a single front-facing anime
  illustration into a 3x HD (3840x3840 / 4096x4096 atlas) VTube Studio model.
  Mode A (Lightweight / Recommended Stable): Classic face/body/physics rig (no articulated arm/hand rig;
  fast headless CLI or standard MCP polish with low runtime and token cost).
  Mode B (Experimental / Lab): Full articulated arms, elbow joint node, independent shrug,
  SIGNAL-LOST Found gate, 3-view 10-finger hand tracking, and automatic interference-risk detection
  (stability is not guaranteed; substantially higher wall-clock time and token usage than Mode A).
  Mode C: Pre-processing only (see-through split -> GPU 3x SR -> 3x QA/repair -> auto-launch Auto_Vtb GUI
  and load 3x HD PSD for user manual rigging). Use whenever the user asks to split, upscale, rig,
  fix, calibrate, or package a Live2D VTuber model from an illustration or PSD.
---

# Live2D Auto Pipeline v2.0 (3-Mode Architecture)

This skill orchestrates the complete workflow from a single front-facing anime illustration to a verified, `3840×3840` (`4096×4096` atlas) **Live2D Cubism 5** model ready for **VTube Studio**, structured into **three explicit execution modes**.

> **First-Step Routing Rule**: Before starting a new character pipeline, confirm (or route from user intent) which mode to run: **Mode A (Lightweight / Stable — recommended default)**, **Mode B (Experimental / Lab — stability not guaranteed, much higher runtime & token consumption than Mode A)**, or **Mode C (Pre-Process & GUI Handoff)**. Always inform the user of Mode B's experimental status and higher time/token cost before starting Mode B.
> **Core Pre-Processing Principle**: Always run **3× GPU Super-Resolution immediately after `see-through` layer splitting** (Phase 2), BEFORE artwork repairs (Phase 3) and BEFORE Auto_Vtb rigging (Phase 4).
> **Unified Install-Root Storage & Zero-`C:` Rule (Mandatory)**:
> - All runtime state, PSD2Live workspaces, caches, and auth tokens MUST live inside the user's Live2D install/project root (`<WORKSPACE_ROOT>`, auto-discovered via `workspace_discovery.py` or `LIVE2D_WORKSPACE`), NEVER under `C:\Users\<User>\AppData\Local`:
>   - **`<WORKSPACE_ROOT>\PSD2Live\agent-workspaces\`**: Auto_Vtb / PSD2Live persistent agent history store (pinned via `-Dpsd2live.agent.store=$APPDIR\..\..\PSD2Live\agent-workspaces` in `Auto_Vtb.cfg`, automatically ensured by `step4_auto_vtb_bridge.py`).
>   - **`<WORKSPACE_ROOT>\PSD2Live\tmp\`** & **`<CHAR_DIR>\project\.auto_vtb_tmp\`**: Auto_Vtb temp staging (`-Djava.io.tmpdir` + `TMP`/`TEMP`), automatically cleaned of stale `psd2live-*` dirs.
>   - **`<WORKSPACE_ROOT>\PSD2Live\vts_auth_token.txt`**: VTS Public API calibration token (`step7b_vts_live_calibrate.py`).
>   - **`<SEETHROUGH_DIR>\models\.cache\`**: Default `HF_HOME` / `TORCH_HOME` cache for `see-through`.
> - Always stage the working 3× HD PSD inside **`<CHAR_DIR>\project\<ModelName>_3x_HD.psd`** BEFORE opening it in Auto_Vtb, so even Auto_Vtb's `"PSD 同目录"` option ALWAYS saves `<ModelName>.psd2live` inside `<CHAR_DIR>\project\`.

---

## Execution Modes (Mode A / Mode B / Mode C)

| Mode | Tier & Stability | Scope | Arm / Shoulder / 10-Finger Rig? | Auto_Vtb GUI Handling | Best For |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Mode A — Lightweight Classic** | **Lightweight / Stable (Recommended)** — fast, low runtime & low token cost | Phases 1 → 2 → 3 → 4A → 5 → 6 → 7 | **No** (face, eyes, mouth, head/body XYZ, hair/bust/skirt physics only) | Zero-GUI headless CLI (`auto_vtb_headless_export`), OR optional GUI + `psd2live` MCP for standard face/bust/skirt polish | Daily reliable production models with fast turnaround and minimal token usage |
| **Mode B — Experimental Articulated Hands (Lab)** | **Experimental / Lab** — stability **not guaranteed**; significantly **higher runtime & token consumption** than Mode A | Phases 1 → 2 → 3 → **3B (Risk Scan)** → **4A/4B (Arm+Hand Rig)** → 5 → 6 → 7 → **VTS Hand Injection** | **Yes** (`ParamHandL/RFound`, `ParamShoulderL/RUp`, `ParamArmL/RShoulder`, `ParamArmL/RElbow` + elbow node, `PalmFlip`-aware wrist, 3-view 10 fingers) | Auto_Vtb GUI + `psd2live` MCP (with `Ctrl+S` / `Ctrl+Shift+G` fallback for large 70+ layer models) | Exploratory webcam / MediaPipe hand-tracking experiments when user explicitly accepts higher cost & manual visual QA |
| **Mode C — Pre-Process & GUI Handoff** | **Pre-Process Only** | Phases 1 → 2 → 3 → **GUI Handoff** *(Phases 5/6/7 available on demand after manual export)* | User's choice inside Auto_Vtb GUI | Automatically launches Auto_Vtb and loads the repaired 3× HD PSD (`auto_vtb_open_psd`); if desktop focus is restricted, prompts the user to press **`Ctrl+O`** | Users who want crisp 3× repaired PSDs delivered straight into Auto_Vtb GUI for custom manual rigging |

---

## Environment, MCP Servers & Prerequisites

- **Python Runtime (CUDA GPU)**: `E:\live2d\see-through\.venv\Scripts\python.exe` (`torch` CUDA, `PIL`, `cv2`, `numpy`, `scipy`, `psd_tools`).
- **Environment Auto-Discovery (Portable Across Users)**: Call `live2d-pipeline.pipeline_discover_environment` (or `scripts/workspace_discovery.py`) to auto-locate the current user's `Auto_Vtb` install folder, `see-through` repo + CUDA Python venv, Live2D `Project` root, and Steam VTube Studio `Live2DModels` folder (env overrides: `AUTO_VTB_DIR`, `SEETHROUGH_DIR`, `LIVE2D_PYTHON`, `LIVE2D_PROJECT_ROOT`, `VTS_MODELS_DIR`).
- **Java 21+**: Required for Mode A headless CLI export (`io.github.psd2live.MainKt`).
- **RealESRGAN Weights**: [RealESRGAN_x4plus_anime_6B.pth](./resources/RealESRGAN_x4plus_anime_6B.pth).
- **Registered MCP Servers (`~/.gemini/config/mcp_config.json`)**:
  1. **`live2d-pipeline`** ([live2d_pipeline_mcp.py](./scripts/live2d_pipeline_mcp.py), **20 tools**):
     - Discovery & E:-drive temp guard: `pipeline_discover_environment`, `pipeline_cleanup_auto_vtb_temp`
     - Shared pre-process: `pipeline_split_seethrough`, `pipeline_superres_3x`
     - Mode A: `auto_vtb_headless_export`, `pipeline_rig_polish_standard`
     - Mode B: `pipeline_detect_rig_risks`, `pipeline_prep_arm_hand_assets`, `pipeline_rig_articulated_arms`, `pipeline_vts_live_calibrate`, `pipeline_inject_vts_hand_tracking`
     - Mode C / GUI bridge: `auto_vtb_launch`, `project_open`, `project_export`, `auto_vtb_open_psd`, `auto_vtb_save_project_gui`, `auto_vtb_export_gui`
     - Packaging: `pipeline_rename_validate`, `pipeline_generate_vts_icon`, `pipeline_archive_project`
  2. **`psd2live`** (`http://127.0.0.1:23871/mcp`): Auto_Vtb's built-in 43 live rigging tools.

---

## Pipeline Overview

```text
[Source Front-Facing Illustration]
   │
   ▼  Phase 1: see-through Layer Splitting (1280×1280 PSD)           [Shared: A / B / C]
   ▼  Phase 2: GPU RealESRGAN 3× Super-Resolution (3840×3840 HD PSD) [Shared: A / B / C]
   ▼  Phase 3: 3× HD Layer Visual QA & Artwork Repair                [Shared: A / B / C]
   │           (references/layer_qa_checklist.md)
   │
   ├──► Mode C (GUI Handoff):
   │       auto_vtb_open_psd(3x_HD.psd) -> hand over Auto_Vtb GUI to user (fallback: Ctrl+O)
   │       [Optional later: Phases 5 / 6 / 7 after user exports]
   │
   ├──► Mode A (Lightweight Classic / Recommended Stable — Low Runtime & Token Cost):
   │       ├─ Fast Headless: auto_vtb_headless_export (--atlas 4096)
   │       └─ Studio Polish: auto_vtb_open_psd -> pipeline_rig_polish_standard (+ hat/ear/mouth) -> export
   │       -> Phases 5 (Rename/Validate) -> 6 (VTS Icon) -> 7 (Project Archive)
   │
   └──► Mode B (Experimental / Lab — Stability Not Guaranteed, High Runtime & Token Cost):
           1. Phase 3B: pipeline_detect_rig_risks -> rig_risk_profile.json
              - Detects: wide hat | cape/cloak | puffy sleeves/ruffled cuffs | rigid side props | outer coat/badge
              - Conditional routing: fixes run ONLY for detected risks; clean characters rig directly!
           2. Phase 4A: pipeline_prep_arm_hand_assets (prep-arms + prep-hands)
              - Extended rounded shoulder bulb + circular elbow gusset + conditional split cuff sandwich
              - 3-view (Palm / 3/4 Side / Back) 6-part hand crops
           3. Phase 4B: Standard polish + pipeline_rig_articulated_arms(--risk-profile)
               - 26 decoupled parameters: ParamHandL/RFound, ParamShoulderL/RUp (2.2x shrug),
                 ParamArmL/RShoulder [-45..130], ParamArmL/RElbow [-10..155] (Found-gated),
                 ParamHandL/RAngleZ (unified PalmFlip-aware wrist with 24px recessed cuff pivot + 16px |sin| dynamic cuff-tuck so wrist stub never pokes out of narrow cuffs; Palm=+0.85x/±38°, Side=+0.20x/±14°, Back=-0.85x/+1.10x up to 46°; 0.0 deg forearm leak),
                ParamHandL/RPosX/Y (compact 6x6 pinned-shoulder grid + post-import finalized DeformBodyXY bounds),
                ParamHandL/RPalmFlip, ParamHandL/RFinger1..5 (unified 3-view curl + thumb tuck/occlusion)
           4. Visual QA (6 sheets: Bust isolation, Wrist isolation 0.0 MAD, Shrug/Shoulder/Elbow,
              Red-to-Blue Outward Swing + SIGNAL LOST, 3x4 Hands + Thumbs-Up, Back-of-Hand VTS Reality Check) -> Save & Export -> Phase 5 & 6
           5. Phase 7 + VTS Hand Tracking Injection (safe Shoulder<=85 / Elbow<=105, dynamic HandPositionX -> Elbow
              Red-to-Blue swing, symmetric ±42 deg AngleZ, AngleX [25..148] Back lock, L/R height calibration, mph-android backup)
```

---

## Shared Pre-Processing (Phases 1–3, Used by All 3 Modes)

### Phase 1: Layer Splitting (`see-through`)
MCP: `live2d-pipeline.pipeline_split_seethrough(image_path, out_dir, resolution=1280, steps=30, seed=42)`  
CLI: `scripts/step1_seethrough_split.py --image <IMG> --out-dir <WORK_DIR> --resolution 1280 --steps 30 --seed 42`

### Phase 2: Immediate 3× GPU Super-Resolution (Color-Locked)
MCP: `live2d-pipeline.pipeline_superres_3x(input_psd, output_psd, scale=3, export_layers_dir, preview_png)`  
CLI: `scripts/step2_psd_superres_3x.py --input-psd <1X_PSD> --output-psd <3X_PSD> --scale 3 --export-layers-dir <LAYERS_3X> --preview-png <PREVIEW_PNG>`

### Phase 3: 3× HD Layer Visual QA & Artwork Repair
Follow [layer_qa_checklist.md](./references/layer_qa_checklist.md) on `<WORK_DIR>\layers_3x`, then rebuild `<WORK_DIR>\<name>_lrsplit_3x_HD.psd` using `PixelLayer.frompil(img, psd, name=name, top=y0, left=x0)` with a round-trip layer-name assertion.
- Always inspect side-by-side close-up composites via `read_file` before entering Phase 4.

---

## Mode-Specific Execution

### Mode A — Lightweight Classic (Recommended Stable, No Arm / Shoulder / Hand Rig)
> Lightweight production path: lowest runtime, lowest token usage, highest stability.

1. **Option A1 (Zero-GUI Headless Fast Path)**:
   - Call `live2d-pipeline.auto_vtb_headless_export(input_psd=<3X_PSD>, output_dir=<EXPORT_DIR>, atlas=4096)` (never pass `no_cmo3=True`).
2. **Option A2 (Studio Standard Polish Path)**:
   - Open PSD in Auto_Vtb (`auto_vtb_open_psd`, fallback `Ctrl+O`).
   - Run `pipeline_rig_polish_standard` + character-specific face/hat/ear/mouth checks from [psd2live_rig_playbook.md](./references/psd2live_rig_playbook.md) (skipping Section 2F).
   - Export via `auto_vtb_export_gui` (or `Ctrl+Shift+G`).
3. Finish with **Phases 5 → 6 → 7** (`pipeline_rename_validate`, `pipeline_generate_vts_icon`, `pipeline_archive_project`).

### Mode B — Experimental Articulated Arms, 10 Fingers & Smart Risk Fixes (Lab)
> **Experimental / Lab Notice**: Mode B is an **experimental** feature — **stability is NOT guaranteed** across arbitrary outfits/poses, and both **wall-clock runtime and LLM token consumption are significantly higher than Mode A** (due to multi-step arm/hand asset prep, 70+ layer MCP deformer authoring, 6-sheet visual QA iterations, and VTS tracking calibration). Recommend **Mode A** by default unless the user explicitly requests articulated hand tracking.
1. **Phase 3B — Automatic Interference-Risk Detection**:
   - Call `live2d-pipeline.pipeline_detect_rig_risks(psd_path=<3X_PSD>, out_json=<WORK_DIR>/rig_risk_profile.json)` (CLI: `scripts/step3b_detect_rig_risks.py`).
   - Inspect the generated `rig_risk_profile.json` flags (and verify visually):
     - `has_clipped_headwear = true` → **`see-through` headwear ROI straight-edge clip detected!** Restore the missing outer contour from the 3× upscaled original artwork before rigging.
     - `has_wide_hat = true` → enables `DeformHatFollow` & promotes raised forearm/hands cleanly above hat brim.
     - `has_cape_or_cloak = true` → auto-measures central vest safe X bounds and enables synchronized `0.84×` `topwear` + `cloak-back` cape arm-follow (with auto-detected rigid side prop exclusion bboxes). **Visually verify** open coats/lab-coat tails are NOT misclassified as shoulder capes.
     - `has_puffy_sleeve_or_cuff = true` → enables 3-layer split cuff sandwich (`arm-forearm` back ruffle → `hand` → narrow `arm-cuff-front`) in addition to the rounded shoulder bulb and circular elbow gusset.
     - **NEVER keyframe `channels.draw_order` in Auto_Vtb!** Auto_Vtb 2.4's `.moc3` exporter produces native memory corruption inside `Live2DCubismCore.dll` (`csmUpdateModel` Access Violation -> VTS `"加载文件「Unknown」失败"` crash) whenever `draw_order` is keyframed on `ArtMesh`es. Instead, keep all draw orders static:
       - **Waist props below `topwear` (e.g. `satchel` / wand)**: `step4b` automatically inserts `arm-elbow-joint` & `arm-upper` directly **below `topwear`** (so ABOVE `satchel` & `cloak-back`, still BELOW cape/vest) — zero elbow slicing!
       - **Hip props baked on `topwear` (e.g. crossbody bag + plushies, waist wand/satchel)**: Crop ONLY the hip prop (`y >= hip_y`) into a static overlay PNG and import it via `import_layer_exact` **ABOVE `arm-forearm`** with **`side="none"`** and **`parent_deformer_id="DeformBodyZBreath"`**. **CRITICAL**: NEVER pass `side="left"` or `side="right"` when inserting an `unknown` overlay after `step4b` — Auto_Vtb numbers `ArtMeshLayerL/R{N}` sequentially from top-to-bottom per side, so inserting a `side="left"/"right"` layer above `arm-forearm` shifts every existing arm/hand mesh ID & deformer binding by `+1`! Always assert all arm/hand `(id, parentId)` bindings remain unchanged and verify with a wide-frame raised-arm QA sheet!
     - **Phase 3 Waist & Eye Gates**: Never paint a flat oversized rounded rectangle as a `waist` overlap patch — strictly clip it to the fitted upper/lower garment waist contour with shading. Verify `eyewhite-r/l` are complete ovals (not broken crescents) and place `eyelash` ABOVE `irides`.
     - **If any flag is `false`, that correction is skipped cleanly** (slim sleeves are not split; non-cape outfits skip cape warps; hatless models keep default draw order).
2. **Phase 4A — Arm & 3-View Hand Asset Preparation**:
   - Generate or supply a style-matched upright open palm PNG (+ optional dorsal back-of-hand PNG).
   - Call `live2d-pipeline.pipeline_prep_arm_hand_assets(action="prep-arms", ..., risk_profile=<RISK_JSON>)` and `action="prep-hands"` (CLI: `scripts/step4a_prep_arm_hand_assets.py`).
   - Visually inspect generated QA strips (`qa_shoulder_cuff_*.png`, `qa_wrist_sandwich_*.png`, `qa_3view_hands_upright.png`).
3. **Phase 4B — Open in Auto_Vtb & Build Risk-Driven Articulated Rig**:
   - Open PSD (`auto_vtb_open_psd`, fallback `Ctrl+O`), run `pipeline_rig_polish_standard`, create a clean pre-arm `history_checkpoint`.
   - Call `live2d-pipeline.pipeline_rig_articulated_arms(arm_meta=..., hand_meta=..., risk_profile=<RISK_JSON>)` (CLI: `scripts/step4b_articulated_arms_hands.py`).
   - Visually verify **6 mandatory QA sheets** via `psd2live.view_render_model`:
     1. **Bust Isolation Heatmap**: `ParamBust = -1` vs `+1` — red diff strictly inside chest box (`0 px` on waist/coat/badge).
     2. **Wrist Isolation (`0.0000` forearm MAD)**: Fix Shoulder=0, Elbow=0, sweep `AngleZ = -20 / 0 / +20 / +45°` across Palm, Side, and Back — verify forearm stays 100% stationary, Palm rotates `+1×`, Side dampens `+0.2×`, and Back rotates `-1×` (VTS local-Z compensation) around the same unified wrist pivot.
     3. **Shrug, Shoulder & Elbow**: Single/both-side shrug (`ParamShoulderUp=+1.0`, ~92 px lift with shoulder cloth), fixed upper arm + elbow `+90°`, elbow raised to shoulder height (`Sh=75°`).
     4. **Face Reach, Red-to-Blue Outward Transition & `SIGNAL LOST` Stress Test**: Ipsilateral cheek → face midline → contralateral cheek, continuous Red→Blue swing, plus `Found=0` stress test (`MAD < 0.2`).
     5. **3×4 Hand Gestures**: Palm (`-1`), Side (`0`), Back (`+1`) × Open, Fist, Peace, Thumbs-Up — verify unified curl and crisp thumb tuck/occlusion.
     6. **Back-of-Hand VTS Reality Check**: Verify Back Upright (`aZ=-10°`), Back Tilt Outward (`aZ=+35°`), Max Fold Stress (`Sh=85, El=105, aZ=+42°`, zero eye-poke), and **Back Thumbs-Up 👍 R / L / Both (`Sh=55, El=105, aZ=-40°, F1=1, F2..5=0`)** with thumbs pointing straight UP (`12:00`).
     7. **3×3 Head `AngleX × AngleY` Matrix (`-30/0/+30 × +30/0/-30`)**: Mandatory final face gate! Also **NEVER** assign a head/face `semantic_tag` (`eyewear`, `headwear`, `ears`, `face`, etc.) to a body/leg post-4B overlay (Auto_Vtb stretches `DeformHeadContainer` & `DeformFaceNinePose` down to the overlay, breaking `ParamAngleY` eye tracking — use strictly body-safe unused tags like `wings`/`tail` with unused `side`), and to hide a replaced PSD mesh without shifting `ArtMeshLayer*` numbering, lock Cubism `opacity=0.0` via `keyform_set` across `ParamBreath=[0.0, 1.0]` (`object_edit(visible=False)` only hides the editor UI icon, NOT render/`.moc3` export!).
   - **Critical Rigging & Pre-Export Guardrails**:
     - **Rigid Ball-Joint & Dense Phase-Locked Elbows (`-10°..155°`)**: NEVER use `rig_transform(rotate)` for large angles (`>30°`) in `DeformBodyXY`'s ~`2:1` aspect space (squashes circular elbow gussets into ellipses); use `warp_create` (`DeformArmR/LElbowJoint`) + `rotate_cps_rigid(..., sx, sy, deg)`. Synchronize all three elbow tracks (`DeformArmElbow`, `DeformArmElbowJoint`, and shoulder-pinned `DeformArmUpperElbow` anchored to the upper-arm mesh's exact `localBounds` inside `DeformArmShoulder`) onto an **identical dense `15°` grid** `[-10, 0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 145, 155]` to eliminate mid-angle phase drift and outer-corner protrusions (`126°..155°`).
     - **Zero-Keyform MOC3 Drop Guard**: NEVER leave any `ArtMesh` with `keyformCount == 0` after `keyform_delete` (Auto_Vtb's `.moc3` exporter skips `0`-keyform meshes and fails MOC3 readback!). Restore a valid identity geometry cell (`ParamBreath=[0.0, 1.0]`, `position_deltas=[0.0]*(2*vertexCount)`) and assert every mesh has `keyformCount >= 1` before export.
     - **Alpha-Weighted Seam Blending**: When patching artwork/seams from aligned 3× HD source art, always blend RGB weighted by alpha `(rgb1*a1 + rgb2*a2) / (a1 + a2)` — never linear-blend against `[0, 0, 0]` transparent pixels.
     - **Belt-Pinned Lower-Body / Skirt Physics**: Always inspect `ParamSkirtSwing = ±1.0` combined with `ParamBodyAngleX/Z = ±10` before export! Auto_Vtb's default `DeformSkirtPhysics` can shear horizontally across the waist/belt; pin all rows at and above the belt (`0.0 px` displacement) and apply a gentle `t^1.65` pendulum sway strictly below the belt (`~22–36 px` max at hem on 3840 canvas).
     - **VTS Range Sync & JVM Heap Hygiene**: Whenever `ParamArmL/RShoulder` max is custom-capped (e.g., `35.0°`), sync both `vts-webcam` (`OutputRangeUpper=35.0`) and inverted `mph-android` (`ParamArmLShoulder OutputRangeLower=35.0, OutputRangeUpper=0.0`). On long MCP polishing sessions, save `.psd2live` periodically and restart Auto_Vtb before final export if JVM memory approaches `-Xmx8g`.
4. **Save, Export, Validate & Inject VTS Hand Tracking**:
   - Save (`Ctrl+S` recommended on 70+ layer projects; temp staging runs inside `<CHAR_DIR>\project\.auto_vtb_tmp` on data drive) and export (`project_export` / `Ctrl+Shift+G`).
   - Run **Phase 5** (`pipeline_rename_validate`) + assert all **26** arm/hand/reach/found-gate parameters exist in both `.cdi3.json` and binary `.moc3`.
   - Run **Phase 6** (`pipeline_generate_vts_icon`).
   - Optional live camera calibration: `pipeline_vts_live_calibrate(out_json=<WORK_DIR>/vts_calibration.json)` (records 12s via VTS Public API `ws://127.0.0.1:8001` to auto-compensate L/R `PositionY` camera tilt and `AngleX` Palm/Back thresholds).
   - Inject VTS tracking:
     - Primary webcam config: `pipeline_inject_vts_hand_tracking(model_dir=<MODEL_DIR>, profile="vts-webcam", calibration_json=<OPTIONAL_CALIB>)`
     - Companion Android backup: `pipeline_inject_vts_hand_tracking(model_dir=<MODEL_DIR>, profile="mph-android", output_path=<MODEL_DIR>/<ModelName>.vtube.mph_android.json)`
   - Run **Phase 7** (`pipeline_archive_project`) and deploy clean runtime folder (excluding `.cmo3`).
   - **CRITICAL VTS Rule**: Always remind the user to **completely close VTube Studio before overwriting** the model directory so VTS does not overwrite disk `.vtube.json` from memory on exit.

### Mode C — Pre-Processing Only + Auto_Vtb GUI Handoff
1. Run **Phases 1 → 2 → 3** and visually verify the repaired 3× HD PSD (`<WORK_DIR>\<name>_lrsplit_3x_HD.psd`).
2. Attempt to launch Auto_Vtb and load the repaired 3× HD PSD automatically via `live2d-pipeline.auto_vtb_open_psd(psd_path=<3X_PSD>)`.
   - If desktop window focus is restricted (non-interactive session or SendKeys timeout), ensure Auto_Vtb is launched via `auto_vtb_launch` and clearly instruct the user to press **`Ctrl+O`** (or **`Ctrl+Shift+O`**) in Auto_Vtb to open `<3X_PSD>`.
3. Stop and hand over full control of the Auto_Vtb GUI to the user for manual mesh, deformer, physics, and export editing.
4. *(On-demand follow-up)*: Once the user finishes exporting from Auto_Vtb, offer to run Phases 5, 6, and 7 (`pipeline_rename_validate`, `pipeline_generate_vts_icon`, `pipeline_archive_project`) on their exported directory.

---

## Packaging & Archival Gates (Phases 5–7)

- **Phase 5 (`pipeline_rename_validate`)**: Clean ASCII model rename, rewrite all JSON refs, verify `0 leftover references`, valid `4096×4096` RGBA atlas, **and native `Live2DCubismCore.dll` full parameter-sweep crash gate** (`csmHasMocConsistency` + every param min/max + `ALL_MIN`/`ALL_MAX` + heap canary check — fails loudly before deployment if `.moc3` would crash VTube Studio!).
- **Phase 6 (`pipeline_generate_vts_icon`)**: `512×512` `icon.png` + automatic `<ModelName>.vtube.json` binding (`FileReferences.Icon = "icon.png"`).
- **Phase 7 (`pipeline_archive_project` — Mandatory for Modes A & B)**: Preserve `<ModelName>_3x_HD.psd`, **`<ModelName>.psd2live`** (Auto_Vtb native editable project saved via `auto_vtb_save_project_gui` / `Ctrl+S` BEFORE closing Auto_Vtb so future parameter/deformer tweaks take seconds with zero re-rigging!), `<ModelName>.cmo3`, `<ModelName>.psd2live.json`, `layers_3x_repaired/`, repair script, and `PROJECT_MANIFEST.json` inside `<CHAR_DIR>\project\`.
