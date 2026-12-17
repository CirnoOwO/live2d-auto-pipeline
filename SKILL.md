---
name: live2d-auto-pipeline
description: >-
  End-to-end 4-mode Live2D Cubism 5 production pipeline turning a single front-facing anime
  illustration into a 3x HD (3840x3840 / 4096x4096 atlas) VTube Studio model.
  Mode A (Lightweight / Recommended Stable): see-through split -> 3x SR -> classic face/body/physics rig
  (no articulated arm/hand rig; fast headless CLI or standard MCP polish with low runtime and token cost).
  Mode B (Experimental / Lab): see-through split -> 3x SR -> full articulated arms, elbow joint node,
  independent shrug, SIGNAL-LOST Found gate, 3-view 10-finger hand tracking, and automatic interference-risk
  detection (stability is not guaranteed; substantially higher wall-clock time and token usage than Mode A).
  Mode C: Pre-processing only (see-through split -> GPU 3x SR -> 3x QA/repair -> auto-launch Auto_Vtb GUI
  and load 3x HD PSD for user manual rigging).
  Mode D (Nano Banana High-Res Generative Split): Directly uses Nano Banana (image-generator) to generate
  clean high-resolution separated layers with hand-painted hidden areas and razor-sharp outlines -> CPU-only
  pure-white matte defringe, strict 1-CC & ECC alignment (ZERO local see-through or RealESRGAN/CUDA install
  required!) -> direct 3x HD PSD assembly -> immediate Auto_Vtb import and full downstream rigging, outline
  polish & IME-safe export (also supports iterative post-rig hot-swap refinement on existing .psd2live
  projects).
  On-Demand Setup Rule: Always confirm the user's chosen Mode (A/B/C/D) FIRST and install ONLY the local
  modules required by that mode (Mode D skips see-through and RealESRGAN completely).
  Optional Add-ons (Any Mode A/B/D, opt-in only): Hotkey-toggled pose/prop modes (e.g. Gamepad Mode with
  Alt+G), custom 4x-supersampled anime expression packs (e.g. 9 expressions on Alt+1..9 / Alt+0 with
  blink-contained iris overlays and blink-proof 5-key native eye hiding), and lossless .psd2live history
  compaction (Anti-OOM). Use whenever the user asks to split, upscale, rig, refine, use Nano Banana for
  clean layer splitting, fix outlines, add custom anime expressions or toggleable pose modes, compact
  bloated .psd2live archives, calibrate, or package a Live2D VTuber model.
---

# Live2D Auto Pipeline v2.3 (4-Mode Architecture · On-Demand Setup · Custom Expressions & Anti-OOM)

This skill orchestrates the complete workflow from a single front-facing anime illustration (or an existing `.psd2live` project) into a verified `3840×3840` (`4096×4096` atlas) **Live2D Cubism 5** model ready for **VTube Studio**, structured into **four explicit execution modes** with **mode-gated on-demand dependency installation**.

> **First-Step Mode Routing & On-Demand Local Setup Rule (Mandatory)**:
> 1. **Pick Mode BEFORE Installing Local Modules**: Whenever a user starts a character or imports this skill for the first time, confirm (or route from intent) which mode to run **FIRST**: **Mode A (Lightweight Classic)**, **Mode B (Experimental Articulated Hands)**, **Mode C (Pre-Process & GUI Handoff)**, or **Mode D (Nano Banana High-Res Generative Split)**.
> 2. **Install ONLY What the Chosen Mode Needs**: Run `live2d-pipeline.pipeline_discover_environment(mode=<A|B|C|D>)` and install **strictly** the missing local modules for that mode:
>    - **Mode D**: Requires **NO local `see-through`** and **NO local `RealESRGAN` / CUDA PyTorch**! Only lightweight CPU Python (`pillow`, `numpy`, `scipy`, `opencv-python`, `psd-tools`) + `Auto_Vtb` + Nano Banana (`image-generator`).
>    - **Modes A / B / C**: Require local `see-through` (CUDA venv) + `RealESRGAN_x4plus_anime_6B.pth` + `Auto_Vtb` (+ `Java 21+` only for Mode A headless CLI).
> 3. **Optional Add-ons Stay Opt-In**: Hotkey-toggled streaming pose/prop add-ons (such as **Gamepad Mode** `Alt+G`) and **Custom Anime Expression Packs** (e.g. 9 custom expressions on `Alt+1..9` / `Alt+0`) are strictly **optional add-ons** available for **any** mode (A / B / D) only when explicitly requested by the user. Use `pipeline_compact_psd2live` proactively whenever a `.psd2live` archive bloats across long MCP sessions (`>500 MB` / `>200` history snapshots).
> 4. Always inform the user of Mode B's experimental status/higher cost before starting Mode B.
> **Pre-Processing Principle (Modes A/B/C)**: For `see-through`-based modes, run **3× GPU Super-Resolution immediately after `see-through` splitting** (Phase 2), BEFORE artwork repairs (Phase 3) and BEFORE Auto_Vtb rigging (Phase 4). (Mode D skips `see-through` and local SR completely!)
> **Unified Install-Root Storage & Zero-`C:` Rule (Mandatory)**:
> - All runtime state, PSD2Live workspaces, caches, and auth tokens MUST live inside the user's Live2D install/project root (`<WORKSPACE_ROOT>`, auto-discovered via `workspace_discovery.py` or `LIVE2D_WORKSPACE`), NEVER under `C:\Users\<User>\AppData\Local`:
>   - **`<WORKSPACE_ROOT>\PSD2Live\agent-workspaces\`**: Auto_Vtb / PSD2Live persistent agent history store (pinned via `-Dpsd2live.agent.store=$APPDIR\..\..\PSD2Live\agent-workspaces` in `Auto_Vtb.cfg`, automatically ensured by `step4_auto_vtb_bridge.py`).
>   - **`<WORKSPACE_ROOT>\PSD2Live\tmp\`** & **`<CHAR_DIR>\project\.auto_vtb_tmp\`**: Auto_Vtb temp staging (`-Djava.io.tmpdir` + `TMP`/`TEMP`), automatically cleaned of stale `psd2live-*` dirs.
>   - **`<WORKSPACE_ROOT>\PSD2Live\vts_auth_token.txt`**: VTS Public API calibration token (`step7b_vts_live_calibrate.py`).
>   - **`<SEETHROUGH_DIR>\models\.cache\`**: Default `HF_HOME` / `TORCH_HOME` cache for `see-through`.
> - Always stage the working 3× HD PSD inside **`<CHAR_DIR>\project\<ModelName>_3x_HD.psd`** BEFORE opening it in Auto_Vtb, so even Auto_Vtb's `"PSD 同目录"` option ALWAYS saves `<ModelName>.psd2live` inside `<CHAR_DIR>\project\`.
> **`Java heap space` Anti-OOM Dual-Guard Rule (Mandatory Across ALL Modes A / B / C / D)**:
> - **Guard 1 — Automatic JVM `-Xmx` Floor (`step4_auto_vtb_bridge.py:ensure_auto_vtb_cfg_workspace`)**: On every `auto_vtb_launch` / `project_open`, Auto_Vtb's `app/Auto_Vtb.cfg` automatically enforces a RAM-aware JVM heap floor (`>= 32 GB` host RAM → `-Xmx12g`; `>= 24 GB` → `-Xmx10g`; `>= 16 GB` → `-Xmx8g`, never downgrading a higher user-configured `-Xmx`).
> - **Guard 2 — Lossless `.psd2live` History Compaction (`live2d-pipeline.pipeline_compact_psd2live`)**: Every MCP mutation appends a full `~7–9 MB` JSON revision snapshot inside `.psd2live` (2,778 snapshots = `20.28 GB` uncompressed, crashing JVM with `Java heap space` or freezing `Ctrl+S` for 10+ minutes even at `-Xmx14g`!). **Immediately run `pipeline_compact_psd2live`** whenever a `.psd2live` exceeds `~500 MB` / `>200` snapshots, before starting any major new refinement/add-on session, or the instant `Java heap space` OOM / slow save occurs — collapsing history losslessly to 1 clean root HEAD node (up to **48× lower RAM footprint**).

---

## Execution Modes (Mode A / Mode B / Mode C / Mode D)

| Mode | Tier & Stability | Scope | Arm / Shoulder / 10-Finger Rig? | Auto_Vtb GUI Handling | Best For |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Mode A — Lightweight Classic** | **Lightweight / Stable (Recommended)** — fast, low runtime & low token cost | Phases 1 → 2 → 3 → 4A → 5 → 6 → 7 | **No** (face, eyes, mouth, head/body XYZ, hair/bust/skirt physics only) | Zero-GUI headless CLI (`auto_vtb_headless_export`), OR optional GUI + `psd2live` MCP for standard face/bust/skirt polish | Daily reliable production models with fast turnaround and minimal token usage |
| **Mode B — Experimental Articulated Hands (Lab)** | **Experimental / Lab** — stability **not guaranteed**; significantly **higher runtime & token consumption** than Mode A | Phases 1 → 2 → 3 → **3B (Risk Scan)** → **4A/4B (Arm+Hand Rig)** → 5 → 6 → 7 → **VTS Hand Injection** | **Yes** (`ParamHandL/RFound`, `ParamShoulderL/RUp`, `ParamArmL/RShoulder`, `ParamArmL/RElbow` + elbow node, `PalmFlip`-aware wrist, 3-view 10 fingers) | Auto_Vtb GUI + `psd2live` MCP (with `Ctrl+S` / `Ctrl+Shift+G` fallback for large 70+ layer models) | Exploratory webcam / MediaPipe hand-tracking experiments when user explicitly accepts higher cost & manual visual QA |
| **Mode C — Pre-Process & GUI Handoff** | **Pre-Process Only** | Phases 1 → 2 → 3 → **GUI Handoff** *(Phases 5/6/7 available on demand after manual export)* | User's choice inside Auto_Vtb GUI | Automatically launches Auto_Vtb and loads the repaired 3× HD PSD (`auto_vtb_open_psd`); if desktop focus is restricted, prompts the user to press **`Ctrl+O`** | Users who want crisp 3× repaired PSDs delivered straight into Auto_Vtb GUI for custom manual rigging |
| **Mode D — Nano Banana High-Res Split** | **Studio Quality · Zero Local Split/SR Install** — uses Nano Banana (`image-generator`) directly; **NO local `see-through` or `RealESRGAN`/CUDA required!** | **D1 (Master Canvas & Layer Plan)** → **D2 (Parallel Nano Banana + CPU Matte/ECC)** → **D3 (Direct 3× HD PSD Assembly & 1:1 Outline QA)** → **D4 (Direct Auto_Vtb Import + A/B/C Rig)** → **D5 (HW Export & Phases 5–7)** | User's choice after Auto_Vtb import (Classic A, Articulated B, or Manual C) | Direct `auto_vtb_open_psd` of clean Nano Banana 3× HD PSD + `psd2live` MCP + IME-safe hardware `Ctrl+G` export (`auto_vtb_export_hw_gui`) | Complex layered outfits (capes, cloaks, belts, props, hair) or machines without CUDA/local `see-through` needing studio-grade hidden areas & crisp outlines from frame 1 |

---

## Mode-Gated On-Demand Local Module Matrix

Install **only** the local modules required by the user's chosen mode (verified automatically by `live2d-pipeline.pipeline_discover_environment(mode=<A|B|C|D>)`):

| Local Module | Mode A | Mode B | Mode C | Mode D | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Lightweight Python** (`pillow`, `numpy`, `scipy`, `opencv-python`, `psd-tools`) | Required | Required | Required | **Required** | Pure CPU (~150 MB, `pip install` in seconds) |
| **`Auto_Vtb` (2.4 beta)** | Required | Required | Required | **Required** | Core Live2D rigging & Cubism 5 exporter |
| **`see-through` + CUDA PyTorch** | Required | Required | Required | **NOT needed** | Skipped completely in Mode D! |
| **`RealESRGAN_x4plus_anime_6B.pth`** | Required | Required | Required | **NOT needed** | Skipped by default in Mode D (`use_sr=false`; opt-in only) |
| **Java 21+** | Headless A1 only | Optional | Not needed | Optional | Only for zero-GUI headless CLI export |
| **Nano Banana (`image-generator`)** | Optional add-on | Recommended (hands) | Not needed | **Required** | Built-in agent image generator (zero local weights) |

---

## Environment, MCP Servers & Prerequisites

- **Environment Auto-Discovery (Mode-Aware & Portable)**: Call `live2d-pipeline.pipeline_discover_environment(mode=<A|B|C|D>)` (or `scripts/workspace_discovery.py --mode D`) FIRST to inspect local readiness strictly for the chosen mode and avoid installing unneeded modules. Env overrides: `AUTO_VTB_DIR`, `LIVE2D_PYTHON`, `LIVE2D_PROJECT_ROOT`, `VTS_MODELS_DIR`, plus `SEETHROUGH_DIR` / `REALESRGAN_WEIGHTS` only when using Modes A/B/C.
- **Python Runtime**: Standard Python 3.10+ (`pillow`, `numpy`, `scipy`, `opencv-python`, `psd-tools`) is sufficient for **Mode D**; CUDA venv inside `see-through` is required only for **Modes A/B/C**.
- **RealESRGAN Weights (Modes A/B/C only)**: [RealESRGAN_x4plus_anime_6B.pth](./resources/RealESRGAN_x4plus_anime_6B.pth) (not downloaded or required in Mode D).
- **Registered MCP Servers (`~/.gemini/config/mcp_config.json`)**:
  1. **`live2d-pipeline`** ([live2d_pipeline_mcp.py](./scripts/live2d_pipeline_mcp.py), **27 tools**):
     - Discovery & E:-drive temp / Anti-OOM guard: `pipeline_discover_environment`, `pipeline_cleanup_auto_vtb_temp`, `pipeline_compact_psd2live`
     - Shared pre-process (A/B/C): `pipeline_split_seethrough`, `pipeline_superres_3x`
     - Mode A: `auto_vtb_headless_export`, `pipeline_rig_polish_standard`
     - Mode B: `pipeline_detect_rig_risks`, `pipeline_prep_arm_hand_assets`, `pipeline_rig_articulated_arms`, `pipeline_vts_live_calibrate`, `pipeline_inject_vts_hand_tracking`
     - Mode C / GUI bridge: `auto_vtb_launch`, `project_open`, `project_export`, `auto_vtb_open_psd`, `auto_vtb_save_project_gui`, `auto_vtb_export_gui`
     - Mode D (Nano Banana High-Res Split & Studio Polish): `pipeline_matte_align_4k`, `pipeline_assemble_hd_psd`, `pipeline_mode_d_sync_prune`, `auto_vtb_export_hw_gui`
     - Optional Add-ons (Any Mode A/B/D): `pipeline_inject_toggle_mode`, `pipeline_inject_custom_expressions`
     - Packaging: `pipeline_rename_validate`, `pipeline_generate_vts_icon`, `pipeline_archive_project`
  2. **`psd2live`** (`http://127.0.0.1:23871/mcp`): Auto_Vtb's built-in 43 live rigging tools.

---

## Pipeline Overview

```text
[Source Front-Facing Illustration]
   │
   ├──► Mode D (Nano Banana High-Res Split -> Direct Auto_Vtb Import · ZERO Local see-through / SR Install):
   │       1. Phase D1: 3840×3840 Master Canvas & Auto_Vtb Layer Blueprint
   │       2. Phase D2: Parallel Nano Banana (`image-generator`) clean isolated layers on #FFFFFF
   │          -> pipeline_matte_align_4k (CPU-only white-matte defringe + strict 1-CC + ROI/layer ECC; optional use_sr)
   │       3. Phase D3: Direct 3× HD PSD Assembly (pipeline_assemble_hd_psd -> <CHAR_DIR>\project\<Name>_3x_HD.psd)
   │          + 1:1 Full-Model Outline Pre-Flight Audit on VTS lime-green (#DCFA9E)
   │       4. Phase D4: Direct Auto_Vtb Import (auto_vtb_open_psd) -> Chosen Rigging Tier (Classic A / Articulated B / Manual C)
   │          + Optional post-rig live hot-swap (pipeline_mode_d_sync_prune)
   │       5. Phase D5: IME-Safe Hardware Export (auto_vtb_export_hw_gui) -> Phases 5–7
   │       [Optional Add-on for ANY Mode A/B/D: Hotkey-Toggled Pose/Prop Modes e.g. Gamepad Mode Alt+G]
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

### Mode D — Nano Banana High-Res Generative Layer Split → Direct Auto_Vtb Import (Zero Local Split/SR Required)
> Follow [mode_d_refinement_playbook.md](./references/mode_d_refinement_playbook.md) and use `scripts/step4c_mode_d_studio_refinement.py` (or its MCP tools). **Mode D requires ZERO local `see-through` and ZERO local `RealESRGAN`/CUDA PyTorch installation** — check readiness via `pipeline_discover_environment(mode="D")` first!

1. **Phase D1 — `3840×3840` Master Canvas & Layer Blueprint**:
   - Place/scale the source illustration onto a `3840×3840` master reference canvas (`orig_3x_hd.png`, clean Lanczos — no local GPU SR required) as the unified coordinate anchor.
   - Plan the standard Auto_Vtb painter-order layer set (`hat-back`, `back hair`, `cloak-back`, `legwear-r/l`, `footwear-r/l`, `waist`, `bottomwear`, `satchel`/props, `collar-back`, `neck`, `arm-r/l`, `topwear`, `ears-r/l`, `face`, `nose`, `mouth`, `eyewhite-r/l`, `irides-r/l`, `eyelash-r/l`, `front hair`, `eyebrow-r/l`, `headwear`).
2. **Phase D2 — Parallel Nano Banana High-Res Layer Splitting + CPU Matte & ECC Alignment**:
   - Launch parallel `image-generator` (Nano Banana) subagents to generate each isolated high-resolution layer on pure flat `#FFFFFF` white background with complete hand-painted hidden areas (behind arms/vest/skirt/props) and razor-sharp continuous dark anime outlines (`#4A261F`).
   - Run **`live2d-pipeline.pipeline_matte_align_4k`** (`step4c_mode_d_studio_refinement.py matte-align --reference <orig_3x_hd.png> --roi x0,y0,x1,y1`, **`use_sr=false` by default — zero `torch`/RealESRGAN needed!**): border-connected pure-white flood-fill matte + nearest-interior color-decontamination defringe → strict `1-CC` (`200→128→16`) → opaque-interior Affine ECC alignment onto `3840×3840`. *(Only pass `use_sr=true` if the user already has local GPU RealESRGAN and explicitly wants extra 4× neural upscaling.)*
3. **Phase D3 — Direct 3× HD PSD Assembly & 1:1 Outline Pre-Flight Audit**:
   - Call **`live2d-pipeline.pipeline_assemble_hd_psd`** (`step4c_mode_d_studio_refinement.py assemble-hd-psd`) to assemble all aligned Nano Banana layers directly into **`<CHAR_DIR>\project\<ModelName>_3x_HD.psd`** using `PixelLayer.frompil(..., name=...)` with automatic round-trip layer-name assertion and a side-by-side lime-green (`#DCFA9E`) QA composite vs `orig_3x_hd.png`. *(Optional `--base-psd` is supported only if a user already has an existing base PSD and wants hybrid reuse.)*
   - Visually verify 1:1 outlines across every zone via `read_file` before opening Auto_Vtb (zero chipped hat rims, zero detached hair specks, zero collar bars/spikes, continuous monotonic `PchipInterpolator` thigh outlines with `fade_end_px=0`, clean tapered armpit/upper-arm `4.6 px` outlines, crisp front cuffs, clean side props).
4. **Phase D4 — Direct Auto_Vtb Import & Downstream Rigging**:
   - Import `<ModelName>_3x_HD.psd` straight into Auto_Vtb (`auto_vtb_open_psd` / `project_open`) so every deformer (`DeformSkirtPhysics`, `DeformLegRotContainer`, `DeformHeadContainer`, `DeformPair_BackHair`) binds directly to clean Nano Banana layers from frame 1 (zero legacy duplicate bloat!).
   - Execute the user's chosen downstream rigging tier: Classic Mode A polish (`pipeline_rig_polish_standard`), Mode B articulated arms & 3-view 10-finger tracking, or Mode C manual handoff.
   - *(Iterative Post-Rig Hot-Swap)*: When refining an existing `.psd2live` project later, run **`live2d-pipeline.pipeline_mode_d_sync_prune`** (enforcing dual-zone `semantic_tag` `neckwear`/`handwear`, pixel-verified sentinel-guarded dead-layer pruning with auto-rollback, post-prune explicit opacity/visibility locking, and per-layer rendered bbox audit).
5. **Phase D5 — Multi-Pose Visual QA, IME-Safe Hardware Export & Packaging (Phases 5–7)**:
   - Visually inspect live renders on `#DCFA9E` lime-green across neutral, head tilts (`±18°`), raised/bent arms, wrist rotations, and skirt sway.
   - Export via **`live2d-pipeline.auto_vtb_export_hw_gui`** (Per-Monitor-V2 DPI-aware `PrintWindow` purple-button click + Win32 hardware `keybd_event(Ctrl+G)` fallback, immune to Windows Chinese IME swallowing UIA `SendKeys`), run **Phases 5–7** (`pipeline_rename_validate` with `Live2DCubismCore.dll` full-parameter canary sweep, `pipeline_generate_vts_icon`, `pipeline_archive_project`), and remind the user to press `Ctrl+S` in Auto_Vtb and fully exit VTube Studio before overwriting `Live2DModels`.

---

## Optional Add-on 1 (Opt-In Only, Any Mode A / B / D): Hotkey-Toggled Pose & Prop Modes

> **Strictly Optional**: Only execute this add-on when the user explicitly requests a toggleable pose or prop mode (e.g., holding a **game controller / Gamepad Mode**, microphone, mug, or plushie for streaming). Works on top of any rigged Auto_Vtb model (Mode A, B, or D).

1. **Generate Prop + Ergonomic 5-Finger Hands via Nano Banana (`image-generator`)**:
   - Verify exact prop facing (e.g., a held gamepad faces the character, so the camera sees the rear/top triggers & USB-C port).
   - **Mandatory 5-Finger Biomechanical Grip Audit Gate (NEVER skip!)**: Before matting or importing into Auto_Vtb, inspect a **`3×` zoomed crop of BOTH hands via `read_file`** and explicitly count **`1–2–3–4–5`** on **both** left and right hands:
     - **Strict count = exactly 5 fingers per hand** (reject immediately if 4 fingers, 6 fingers, merged tips, or extra lower finger stubs appear).
     - **Ergonomic rear-view grip posture** (for Gamepad Mode): `1 = thumb` curving over top shoulder onto thumbstick; `2 = index` resting squarely on bumper/trigger; `3 = middle` wrapping under lower grip; `4 = ring` stacked snugly below middle; `5 = petite pinky` stacked snugly right below ring **hugging the bottom curve of the grip** (NEVER splayed awkwardly downward floating in mid-air!).
     - Crisp unbroken dark anime outlines (`#4A261F`) around every finger and both upper & lower ruffle cuff rims on flat `#FFFFFF`.
2. **Matte, Clean Enclosed White Pockets, Align & 3-Way Depth Split**:
   - Run `pipeline_matte_align_4k` (CPU-only by default), **explicitly punching & color-decontaminating enclosed pure-white background pockets trapped between thumbs and thumbsticks/prop handles** (border-only flood fill leaves opaque white triangles inside closed thumb loops!).
   - When hot-swapping an improved prop/hand sprite against an existing aligned rig, anchor ECC strictly on the **prop + lower forearm region** (immune to upper-sleeve dome shape changes) and preserve already-verified shoulder-cape `upper_r/l` sleeves.
   - Depth-split via `step4c_mode_d_studio_refinement.py split-pose-overlay` into `upper-r/l` (behind `topwear` shoulder capes) + `forearms-prop` (100% solid in front of vest, strictly outside cape arches so vest tips never bleed onto hands), and visually inspect the pre-import composite closeup on `#DCFA9E` lime-green before importing.
3. **Bind Parameter, Mutual-Exclusion Opacity & VTS Hotkey**:
   - Create a dedicated parameter (e.g., `ParamGamepadMode` `0..1`) + gentle breathing/sway warp (`DeformGamepadSway` under `DeformBodyZBreath`), lock mutual-exclusion opacity against normal arms/hands, inspect a **live Auto_Vtb `3×` closeup render** confirming 5 ergonomic fingers on both hands + transparent thumb gaps, and register the `.exp3.json` + global VTS hotkey (e.g., `Alt+G`, with optional `ParamHandR/LFound=0` suppression) via **`live2d-pipeline.pipeline_inject_toggle_mode`**.

---

## Optional Add-on 2 (Opt-In Only, Any Mode A / B / D): Custom Anime Expression Pack, 3D Head/Hair/Hat Polish & `.psd2live` Anti-OOM Compaction

> Follow [custom_expressions_playbook.md](./references/custom_expressions_playbook.md) and use `scripts/step4d_expressions_and_compact.py` (`pipeline_compact_psd2live`, `pipeline_inject_custom_expressions`, `bind-blink-guards`, and `polish-head-3d`).

1. **Lossless `.psd2live` History Compaction (`pipeline_compact_psd2live`) & Silent Background Save**:
   - Long iterative MCP sessions accumulate hundreds or thousands of `~8 MB` history snapshots inside `.psd2live` zips, expanding to `15–20+ GB` uncompressed in JVM memory (`Java heap space` OOM / 10+ minute save hangs).
   - Run `pipeline_compact_psd2live(input_path=...)` to collapse history down to a single clean root HEAD node (recomputing every SHA-256 checksum in `manifest.json` + zip verification) with **100% lossless rig preservation** and up to **48× lower RAM footprint** (`2.07 GB / 20.28 GB raw → 352 MB / 435 MB raw`). Prefer `psd2live.project_save` for silent background saves without stealing OS focus, and confirm zip integrity via `zipfile.testzip()`.
2. **4× Supersampled Custom Anime Expression Overlays, 3D Eye-Socket Lock & Empty Semantic Tag Map**:
   - Built-in 9-expression preset (`anime9`): **Star Eyes (`Alt+1`)**, **Blush (`Alt+2`)**, **Wide Upper-Face Gloom Shadow (`Alt+3`)**, **Tears (`Alt+4`)**, **Happy Crescent Eyes (`Alt+5`)**, **Sweatdrop (`Alt+6`)**, **Angry Vein (`Alt+7`)**, **Dizzy Spirals (`Alt+8`)**, **Heart Eyes (`Alt+9`)**, plus **`Alt+0` Clear All (`RemoveAllExpressions`)** — optionally stripping all 7 Auto_Vtb generic presets while preserving custom pose toggles (`Alt+G` Gamepad Mode).
   - **Zero-Shift Empty Semantic Tag Map**: Route paired iris/cheek overlays to `eyewear` (`side="right"`/`"left"`), 1-CC wide upper-face Gloom Shadow to `eyewear` (`side="none"` → unique `ArtMeshEyewear` directly `below front hair`), **eye-socket overlays (`exp-tears`, `exp-tears-happy`, `exp-happy`, `exp-dizzy`) natively into `DeformEyeShapeR/L` via `face_detail`** (NEVER leave tears on static `DeformEyes` or they drift off the lower eyelid on `AngleY=±30`; NEVER reparent across mismatched warps via `object_edit(bind, space="local")` — mute old + natively import!), replacement ears to `earwear` under `DeformEarOcclusionR/L`, and mid-depth side hair to `side_hair` `below front hair`.
   - Keep **Happy Crescent Eyes** as a clean, smooth upward rainbow arch matching native lash colors (no wavy outer wing hooks or floating crease lines).
3. **Five Mandatory Blink, Slot-Swap, Composite & Adaptive-Tear Guardrails (`step4d_expressions_and_compact.py bind-blink-guards`)**:
   - **Blink Containment on Iris Overlays (Star / Heart / Gloom-Pupil)**: Bind BOTH `rig_transform` vertical squash toward the closed-eyelid pivot (`y≈0.72`) AND a 2D opacity curve `(ParamExp*, ParamEyeL/ROpen)` across `[0.0, 0.175, 0.25, 0.40, 0.65, 1.0]` (`opacity=0.0` at `<=0.175`) so stars and hearts tuck smoothly inside half-blinks and **never poke through closed eyelids**.
   - **Blink-Proof 5-Key Native Eye Hiding (Happy Crescent / Dizzy)**: Native `ArtMeshEyewhite*` and `ArtMeshIrides*` carry a 5-key `ParamEyeL/ROpen` opacity axis (`[0.0, 0.1, 0.175, 0.25, 1.0]`). Zero **ALL 5 keys** across `(Happy=1, Dizzy=0)`, `(Happy=0, Dizzy=1)`, `(Happy=1, Dizzy=1)` so blinking never leaks native eyes back in at `Open=0.25`!
   - **Composite Expression Symmetry & All-Pairs Mutual Exclusion**: Hide `exp-gloom-eye-r/l` across all 6 blink keys whenever `ParamExpHappyEye==1` OR `ParamExpDizzy==1` (eliminates dark oval blobs in `Gloom+Happy` / `Gloom+Dizzy` while keeping the wide gloom shadow active!); enforce dual-layer `.exp3.json` + rig-level mutex on `Star ↔ Heart` and `Happy ↔ Dizzy`; verify with a **12-combo composite QA render matrix**!
   - **Display-ID Slot-Swap & Delta-Protected Mute Audit**: Never `layer_soft_delete` an `ArtMeshEyewearR/L*` sitting above another `ArtMeshEyewearR/L*` carrying `rig_transform` geometry deltas (mute to `opacity=0.0` instead); audit sibling `object_get` channels + live renders after any replacement.
   - **Adaptive Happy-Eye Tears & Blink-Hug Waterline Tears**: Cross-switch open-eye tears vs 4× curved happy-fitted tears (`exp-tears-happy-r/l`) on `(ParamExpTears, ParamExpHappyEye)` (`adaptive_pair_switches`), and bind blink-hug lift (`blink_hug_overlays`, `dy=-0.40, sy=0.88` at `Open=0.0`) on normal tears so closed eyes hug the lash seam with 0 gap.
4. **3D Head, Ears, Cylindrical Hair, 3-Plane Side Hair & Airtight 3D Hat Polish (`step4d_expressions_and_compact.py polish-head-3d`)**:
   - **Art-Style 4× Ear Replacement**: Sample native `face` jawline color/stroke and warm skin tones, paint 4× ears with `~24 px` cheek-tuck margin, mute legacy `ears-r/l` (`opacity=0.0`), and import on `earwear` under `DeformEarOcclusionR/L` (0 shifts).
   - **3D Cylindrical Hair & Hairpin Wrap**: Drop scalp-sliding `ParamHeadOX/OY/OZ` from `DeformHairFrontFollow`/`DeformHairBackFollow`, rebuild symmetric 9-pose cylindrical wrap on front hair, back hair, and `DeformPair_Headwear` hairpins, and tighten `DeformHairBackPhysics` sway (`0.68×`, root-locked).
   - **3-Plane Mid-Depth Side Hair & Airtight Seam-Locked 3D Hat**: Optionally rig auto-bounded `DeformSideHairR/L3D` + `Phys` (`Front > Side > Back` side-view volume reveal) and `DeformHatFront3D` / `DeformHatFrontPhys` / `DeformHatBack3D` sharing an identical `brim_front_delta` across a `±0.09` seam-lock plateau (`0.000 px` front/back rim gap across all 9 pitch/yaw poses).
5. **Package & Bind Verified VTube Studio `RawKey` Hotkeys (`pipeline_inject_custom_expressions`)**:
   - Uses verified VTube Studio `UnityRawInput.RawKey` strings: **`Alt` + `N1..N9` / `N0`** for main-row top digits (default; NOT `Alpha1..9`), or **`Alt` + `Numpad1..Numpad9` / `Numpad0`** via `key_mode="numpad"`, synced to both desktop and Android `.vtube.json`.

---

## Packaging & Archival Gates (Phases 5–7)

- **Phase 5 (`pipeline_rename_validate`)**: Clean ASCII model rename, rewrite all JSON refs, verify `0 leftover references`, valid `4096×4096` RGBA atlas, **and native `Live2DCubismCore.dll` full parameter-sweep crash gate** (`csmHasMocConsistency` + every param min/max + `ALL_MIN`/`ALL_MAX` + heap canary check — fails loudly before deployment if `.moc3` would crash VTube Studio!).
- **Phase 6 (`pipeline_generate_vts_icon`)**: `512×512` `icon.png` + automatic `<ModelName>.vtube.json` binding (`FileReferences.Icon = "icon.png"`).
- **Phase 7 (`pipeline_archive_project` — Mandatory for Modes A & B)**: Preserve `<ModelName>_3x_HD.psd`, **`<ModelName>.psd2live`** (Auto_Vtb native editable project saved via `auto_vtb_save_project_gui` / `Ctrl+S` BEFORE closing Auto_Vtb so future parameter/deformer tweaks take seconds with zero re-rigging!), `<ModelName>.cmo3`, `<ModelName>.psd2live.json`, `layers_3x_repaired/`, repair script, and `PROJECT_MANIFEST.json` inside `<CHAR_DIR>\project\`.
