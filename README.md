<h1 align="center">
  <img src="./assets/banner.jpg" width="100%" alt="Live2D Auto Pipeline · Agent Skill + MCP">
</h1>

<p align="center">
  <b>English</b> | <a href="./README.zh-CN.md">简体中文</a> | <a href="./README.ja.md">日本語</a>
</p>

<p align="center"><strong>Live2D Auto Pipeline v2.3</strong> · Turn a single front-facing illustration into a Live2D Cubism 5 model for VTube Studio using local <code>see-through</code> or zero-local-GPU Nano Banana high-resolution layer splitting — with mode-gated on-demand setup, custom blink-proof anime expression packs, and lossless <code>.psd2live</code> Anti-OOM compaction.</p>

<p align="center"><a href="#setup">Setup</a> &nbsp; · &nbsp; <a href="#preview">Rig previews</a> &nbsp; · &nbsp; <a href="#tools">MCP tools</a> &nbsp; · &nbsp; <a href="./SKILL.md">Agent skill</a></p>

## Choose a workflow

![Start from a single illustration via Local GPU (see-through + RealESRGAN) or Mode D (Nano Banana HD split with zero local split/SR) into a unified 3840 × 3840 HD PSD for Mode A, B, or C, plus optional hotkey pose add-ons.](./assets/workflow-en.png)

- **A · Standard** is the recommended starting point for face and body tracking with hair and clothing physics. Use the headless CLI for a quick export or refine the rig in the GUI.
- **B · Experimental** adds articulated arms and ten-finger tracking. Allow extra time and tokens for the rig and check the poses manually.
- **C · Manual** opens the repaired 3840 × 3840 PSD in Auto_Vtb. After exporting your rig, you can still run validation, icon generation and archiving.
- **D · Nano Banana High-Res Split** bypasses local `see-through` splitting and local GPU super-resolution completely — generating clean high-resolution separated layers directly with Nano Banana (`image-generator`) + lightweight CPU white-matte defringe & ECC alignment, assembling a `3840 × 3840` HD PSD straight into Auto_Vtb for full downstream rigging and 1:1 outline polish. Also supports post-rig hot-swap refinement & sentinel-guarded pruning on existing `.psd2live` projects.
- **Optional Add-ons (Any Mode A / B / D, opt-in only)**:
  - **Custom 9-Expression Anime Pack (`Alt+1..9` / `Alt+0`) & 3D Head/Hair/Hat Polish (`polish-head-3d`)**: 4× supersampled custom overlays (Star Eyes, Blush, Gloom Shadow, Tears, Happy Crescent Eyes, Sweatdrop, Angry Vein, Dizzy Spirals, Heart Eyes) with **blink-contained iris squash/fade**, **5-key blink-proof native eye hiding**, **native `DeformEyeShapeR/L` 3D eye-socket lock + adaptive happy-fitted/blink-hug tears**, **art-style 4× ear replacement**, **3D cylindrical hair/hairpin wrap + 3-plane mid-depth side hair**, **airtight `0.000 px` seam-locked 3D wide-brimmed hat**, and verified VTube Studio `UnityRawInput.RawKey` hotkeys (`N1..N9` / `N0`, or `Numpad1..9`).
  - **Hotkey-Toggled Pose/Prop Modes (e.g. Gamepad Mode `Alt+G`)**: Mandatory `3×` zoomed **5-finger ergonomic grip audit**, enclosed thumb-gap matting, and 3-way sleeve/vest depth split.
  - **`Java heap space` Anti-OOM Dual-Guard (`ensure_auto_vtb_cfg_workspace` + `pipeline_compact_psd2live`)**: Automatically enforces a RAM-aware JVM `-Xmx` floor in `Auto_Vtb.cfg` (`8g`/`10g`/`12g`, never downgrading higher user values) AND losslessly collapses multi-thousand-snapshot `.psd2live` archives down to 1 clean root HEAD node (up to **48× lower uncompressed RAM footprint** — eliminating `Java heap space` OOM crashes and slow saves).

<details>
<summary>Layer preparation, rigging and export settings</summary>

- **Shared High-Precision Pre-Processing (Phases 1–3)**:
  1. **Phase 1 — AI Layer Decomposition**: Runs [`see-through`](https://github.com/shitagaki-lab/see-through) (LayerDiff3D + Marigold) to split a single front-facing illustration into a `1280×1280` layered PSD.
  2. **Phase 2 — Immediate 3× GPU Super-Resolution with Color Locking**: Runs `RealESRGAN_x4plus_anime_6B` per layer with edge bleeding and low-frequency color locking (`3840×3840`) *before* artwork repair and rigging.
  3. **Phase 3 — 3× HD Layer Visual QA & Repair**: Guided by [layer_qa_checklist.md](./references/layer_qa_checklist.md) (footwear, rounded top iris domes, painter order, petite 3× open mouth, waist gap patch).
- **Mode B — Smart Interference-Risk Detection (`step3b_detect_rig_risks.py`)**:
  - Scans the 3× HD PSD automatically before arm rigging to produce `rig_risk_profile.json`:
    - **Wide hat (`has_wide_hat`)** → enables `DeformHatFollow` & promotes forearm/hands above hat brim.
    - **Cape / cloak (`has_cape_or_cloak`)** → auto-measures central vest safe X bounds (zero hardcoded coordinates) and builds synchronized `0.84×` `topwear` + `cloak-back` arm-raise follow.
    - **Puffy sleeves / wide ruffled cuffs (`has_puffy_sleeve_or_cuff`)** → enables extended rounded shoulder bulb, circular elbow gusset, and **3-layer split cuff sandwich** (wide ruffle petals behind hand, narrow wrist ribbon in front). Slim/bare sleeves skip cuff splitting cleanly.
    - **Rigid side props (`has_rigid_side_props`)** → auto-extracts padded exclusion bboxes so hip bags/wands never ghost behind lifted cloaks.
  - **Unified PalmFlip-Aware Wrist & `SIGNAL LOST` Gate**: Decouples forearm (`0.0000` MAD on wrist tilt), compensates VTS's hand-local Z-axis sign inversion in Back-of-Hand view (so **Back-of-Hand Thumbs-Up 👍 points straight UP** and Back outward/inward tilt matches real hands with zero broken-wrist zigzags), drives dynamic Red-to-Blue elbow swing via `HandPositionX`, and forces intact 5-finger open resting palms when tracking is lost (`ParamHandL/RFound = 0`).
- **Packaging & Archival (Phases 5–7)**: Clean ASCII rename + JSON/4K atlas validation, `512×512` VTube Studio `icon.png` + `.vtube.json` auto-binding (`vts-webcam` primary + `mph-android` companion backup), zero-`C:`-bloat per-model `project/.auto_vtb_tmp` isolation, and mandatory editable project archival (`<CHAR_DIR>/project/`).
- **Mode D — Nano Banana High-Res Generative Layer Split → Direct Auto_Vtb Import (`step4c_mode_d_studio_refinement.py`)**:
  - **Zero local `see-through` or `RealESRGAN`/CUDA required!** Generates clean isolated layers on `#FFFFFF` with Nano Banana (`image-generator`) → lightweight CPU white-matte defringe + strict 1-CC + ROI/layer ECC alignment (`pipeline_matte_align_4k`, `use_sr=false` by default) → direct `3840×3840` HD PSD assembly (`pipeline_assemble_hd_psd`) → immediate Auto_Vtb import for Mode A/B/C rigging, 1:1 full-model outline polish, sentinel-guarded live pruning (`pipeline_mode_d_sync_prune`), and IME-safe hardware `Ctrl+G` export (`auto_vtb_export_hw_gui`).
- **Optional Add-ons & Maintenance (Any Mode A / B / D)**: Hotkey-toggled pose/prop modes (`pipeline_inject_toggle_mode`, e.g., Gamepad Mode `Alt+G`), 9-expression custom anime packs with blink containment & blink-proof 5-key hiding (`step4d_expressions_and_compact.py` + `pipeline_inject_custom_expressions`), and lossless `.psd2live` history compaction (`pipeline_compact_psd2live`).
- **Zero-Dependency Companion MCP Server (`live2d-pipeline` v2.3)**: Pure Python stdlib Stdio MCP server exposing **27 workflow tools** (including portable workspace discovery, UIA `project_open`/`project_export`, Mode D Nano Banana tools, custom expression packaging, and Anti-OOM `.psd2live` compaction).

</details>

<details>
<summary>Step-by-step MCP calls for each mode</summary>

```text
[Source Front-Facing Anime Illustration]
   │
   ├──► Mode D (Nano Banana High-Res Split -> Direct Auto_Vtb Import · ZERO Local see-through / SR):
   │       Phase D1–D2: pipeline_discover_environment(mode="D") -> Parallel Nano Banana layers -> pipeline_matte_align_4k (CPU)
   │       Phase D3   : pipeline_assemble_hd_psd -> 3840×3840 HD PSD + 1:1 outline pre-flight QA
   │       Phase D4   : auto_vtb_open_psd -> Classic (A) / Articulated (B) / Manual (C) rig (+ optional pipeline_mode_d_sync_prune)
   │       Phase D5   : auto_vtb_export_hw_gui -> Phases 5–7
   │       [Optional Add-on for ANY Mode A/B/D: Hotkey-Toggled Pose/Prop Mode -> pipeline_inject_toggle_mode]
   │
   ▼  Phase 1: see-through Layer Splitting (1280×1280 PSD)              [A / B / C]
   ▼  Phase 2: GPU RealESRGAN 3× Super-Resolution (3840×3840 HD PSD)    [A / B / C]
   ▼  Phase 3: 3× HD Layer Visual QA & Artwork Repair                   [A / B / C]
   │
   ├──► Mode C (GUI Handoff):
   │       auto_vtb_open_psd(3x_HD.psd) -> Hand over Auto_Vtb GUI (fallback: Ctrl+O)
   │
   ├──► Mode A (Lightweight Classic / Recommended Stable — Low Runtime & Token Cost):
   │       ├─ Headless CLI: auto_vtb_headless_export (--atlas 4096)
   │       └─ Studio MCP  : project_open -> pipeline_rig_polish_standard -> project_export
   │       -> Phases 5 (Rename/Validate) -> 6 (VTS Icon) -> 7 (Project Archive)
   │
   └──► Mode B (Experimental / Lab — Stability Not Guaranteed, High Runtime & Token Cost):
           Phase 3B: pipeline_detect_rig_risks -> rig_risk_profile.json
           Phase 4A: pipeline_prep_arm_hand_assets (shoulder bulb / elbow node / conditional cuff / 3-view hands)
           Phase 4B: pipeline_rig_articulated_arms(--risk-profile) -> 6-sheet visual QA -> project_export
           Phases 5–7 + pipeline_vts_live_calibrate (optional) + pipeline_inject_vts_hand_tracking
```

</details>

<a id="preview"></a>

## Rig & refinement previews

### Mode D · Nano Banana 4K split & 1:1 outline polish

![Four live Auto_Vtb renders of Hoshimi Akino after Mode D Nano Banana 4K layer splitting and 1:1 outline repair: full 3840 HD rig, hat brim/hair/collar details, raised armpit/elbow/cuff continuity, and continuous thigh/skirt outlines](./assets/mode-d-showcase.jpg)

Built with **Mode D** (Nano Banana high-resolution layer splitting + 1:1 outline cleanup) — continuous dark anime outlines across the hat rim, back hair, collar arch, raised sleeves, ruffled cuffs, thighs, and skirt hem.

### Optional Add-on · Custom 9-Expression Anime Pack (`Alt+1..9`) & Blink / Composite Guards

![Nine 4× supersampled custom anime expressions rendered live in Auto_Vtb: Star Eyes, Blush, Wide Upper-Face Gloom Shadow, Tears, Happy Crescent Eyes, Sweatdrop, Angry Vein, Dizzy Spirals, and Heart Eyes](./assets/expressions-addon.jpg)

Replaces generic built-in presets with 9 crisp 4× supersampled overlays bound to main-row **`Alt+1`–`Alt+9`** (+ **`Alt+0`** Clear All, fully stackable with Gamepad Mode `Alt+G`). Iris overlays squash and fade inside closing eyelids, Happy Crescent and Dizzy eyes zero all 5 native blink keys, wide upper-face Gloom Shadow sits symmetrically `below front hair` while hiding dimmed iris ovals under Happy/Dizzy, and competing eye overlays enforce dual-layer `.exp3.json` + rig mutex:

![Before vs After blink containment and happy-eye fix: closed-eye heart and star poke-out resolved with vertical eyelid squash and zero opacity, and uncanny leaky smile eye replaced by clean crescent v2 with zero native eye bleed-through](./assets/blink-fix-v23.jpg)

![Before vs After composite expression audit: Gloom+Happy dark oval blobs and Gloom+Dizzy left-right shading asymmetry fixed with symmetrical shadow placement below front hair, 4D gloom-eye hiding, and Star/Heart & Happy/Dizzy dual-layer mutex](./assets/composite-fix-v23.jpg)

### 3D Eye-Socket Lock, Art-Style Ears, 3-Plane Side Hair & Airtight 3D Hat (`polish-head-3d`)

![Before vs After tears fitting, 3D eye-socket lock and art-style ear redraw: floating straight tears replaced with 4× crescent-hugging happy tears, pitch-drifting tears moved into DeformEyeShapeR/L for 0 px drift, and low-res grey ears replaced with warm peach anime-outlined ears](./assets/tears-ears-v23.jpg)

![Before vs After 3D head polish: flat detached side-turn hair and static hairpins rebuilt with 3D cylindrical head-wrap and 3-plane mid-depth side hair, plus an airtight 0 px seam-locked 3D witch hat with pitch brim dip/lift and starry underside dome reveal](./assets/head-3d-wrap-v23.jpg)

Natively mounts eye-socket overlays into `DeformEyeShapeR/L` (via empty `face_detail`) so tears stay pixel-locked across `AngleY=±30°` / `AngleX=±45°` with curved happy-eye tears and blink-hug lift; upgrades legacy ears on `earwear`; and runs `step4d_expressions_and_compact.py polish-head-3d` for symmetric 3D cylindrical hair/hairpin wrapping, 3-plane `Front > Side > Back` side hair, and `0.000 px` seam-locked 3D wide-brimmed hats with tip physics.

### Optional Add-on · Hotkey-toggled 5-finger Gamepad Mode (`Alt+G`)

![Side-by-side comparison of Normal Mode, Alt+G Gamepad Mode, and a 3× zoomed 5-finger ergonomic grip audit showing strictly five anatomically natural fingers per hand and transparent thumb-to-thumbstick gaps](./assets/gamepad-addon.jpg)

Strictly opt-in on top of any Mode A / B / D rig: press **`Alt+G`** in VTube Studio to switch smoothly into a chest-height rear-view controller pose with gentle breathing sway, automatic hand-tracking suppression, and a verified **3× 5-finger ergonomic grip** on both hands.

### Mode B · Articulated arms & ten-finger tracking

![Eight rig tests with Hoshimi Akino, from a cheek pose to outstretched arms and tracking loss](./assets/arm-poses.jpg)

Follow Akino’s right hand from her cheek to full extension across the top row. In the bottom-right frame, tracking drops out and both hands return to a relaxed, open pose.

<details>
<summary>See wrist rotation, thumbs-up tests & Auto_Vtb live studio view</summary>

![Back-of-hand views showing inward and outward tilt, a bent elbow and upright thumbs](./assets/wrist-poses.jpg)

The top row tests wrist tilt and elbow flexion. The bottom row checks that the thumbs stay upright when the backs of the hands face the camera.

![Auto_Vtb desktop studio running live with 123 deformers, 113 layers, 63 parameters, and real-time MCP render logs](./assets/auto-vtb-studio.jpg)

Live **Auto_Vtb** workspace with `123` deformers, `113` layers, `63` parameters, MCP render inspection, and one-click Cubism 5 (`moc3` / `cmo3` / `json`) export.

</details>

<a id="setup"></a>

## 📦 Prerequisites & Setup

### 1. On-Demand Mode-Gated Local Dependencies
Install **only** what your chosen mode needs (the agent checks `pipeline_discover_environment(mode=<A|B|C|D>)` first and skips unnecessary installs):

| Module | Mode A / B / C | Mode D (Nano Banana) |
| :--- | :---: | :---: |
| **[Auto_Vtb_beta (2.4 beta)](https://github.com/lTwTlol/Auto_Vtb_beta)** (based on **[psd2live](https://github.com/tsunehimatoi/psd2live)**) | Required | **Required** |
| **Lightweight Python** (`pillow`, `numpy`, `scipy`, `opencv-python`, `psd-tools`) | Included in `see-through` venv | **Required** (~150 MB CPU-only) |
| **[see-through](https://github.com/shitagaki-lab/see-through)** (CUDA PyTorch + LayerDiff3D + Marigold) | Required | **Not required** |
| **`RealESRGAN_x4plus_anime_6B.pth`** (local 3×/4× GPU SR) | Required | **Not required** *(optional opt-in via `--use-sr`)* |
| **Java 21+** | Mode A headless CLI only | Optional |

### 2. Install & Configure MCP Servers
```bash
git clone https://github.com/CirnoOwO/live2d-auto-pipeline.git
```
Register `live2d-pipeline` alongside Auto_Vtb's `psd2live` in your MCP config (see [mcp_config.example.json](./mcp_config.example.json)):

```json
{
  "mcpServers": {
    "psd2live": {
      "url": "http://127.0.0.1:23871/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_AUTO_VTB_MCP_TOKEN>"
      }
    },
    "live2d-pipeline": {
      "command": "<PATH_TO_PYTHON_OR_SEETHROUGH_VENV>\\python.exe",
      "args": ["<PATH_TO_REPO>\\scripts\\live2d_pipeline_mcp.py"],
      "env": {
        "AUTO_VTB_DIR": "<PATH_TO_AUTO_VTB_2.4_BETA>",
        "SEETHROUGH_DIR": "<OPTIONAL_ONLY_FOR_MODES_A_B_C>"
      }
    }
  }
}
```

### 3. Environment Variables & Unified Install-Root Storage

All PSD2Live workspaces (`agent-workspaces/`, `tmp/`), VTS auth tokens (`vts_auth_token.txt`), and `see-through` model caches (`models/.cache/`) are unified inside the user's Live2D install root (`<WORKSPACE_ROOT>\PSD2Live\`), and `Auto_Vtb.cfg` is automatically pinned via relative `-Dpsd2live.agent.store` / `-Djava.io.tmpdir` so **`C:\Users\<User>\AppData\Local` is never polluted**.

| Variable | Description | Default |
| :--- | :--- | :--- |
| `LIVE2D_WORKSPACE` | Top-level Live2D install/workspace root | Auto-discovered via `workspace_discovery.py` |
| `PSD2LIVE_DATA_DIR` | Unified PSD2Live workspace & token dir | `<WORKSPACE_ROOT>\PSD2Live` |
| `SEETHROUGH_DIR` | Path to local `see-through` repository | Auto-discovered (`<WORKSPACE_ROOT>\see-through`) |
| `AUTO_VTB_DIR` | Path to local `Auto_Vtb` directory (`Auto_Vtb.exe` & `app/`) | Auto-discovered (`<WORKSPACE_ROOT>\Auto_Vtb*`) |
| `LIVE2D_PROJECT_ROOT` | Character projects root folder | Auto-discovered (`<WORKSPACE_ROOT>\Project`) |
| `VTS_MODELS_DIR` | VTube Studio `StreamingAssets/Live2DModels` path | Auto-discovered from Steam `libraryfolders.vdf` |
| `REALESRGAN_WEIGHTS` | Path to `RealESRGAN_x4plus_anime_6B.pth` | `<repo>/resources/RealESRGAN_x4plus_anime_6B.pth` |
| `LIVE2D_PYTHON` | Python executable for subprocesses | Auto-discovered CUDA venv or `sys.executable` |
| `PSD2LIVE_MCP_CONFIG` | Path to `mcp_config.json` with `psd2live` auth | `~/.gemini/config/mcp_config.json` |
| `PSD2LIVE_MCP_URL` / `PSD2LIVE_MCP_TOKEN` | Direct override for Auto_Vtb `psd2live` MCP URL/token | Loaded from `PSD2LIVE_MCP_CONFIG` |

---

<a id="tools"></a>

## 🛠️ `live2d-pipeline` MCP Tools (27 Tools)

| Tool Name | Mode / Phase | Description |
| :--- | :---: | :--- |
| `pipeline_discover_environment` | Discovery | Auto-discover local `Auto_Vtb`, Python, `Project` root, VTS & **mode-gated dependency readiness** (`A/B/C/D`) |
| `pipeline_cleanup_auto_vtb_temp` | Safety | Purge stale `psd2live-*` temp dirs on `C:` & `<CHAR_DIR>/project/.auto_vtb_tmp` |
| `project_open` | Mode A/B/C | Open `.psd2live` or `.psd` in Auto_Vtb GUI via Windows UIA with E:-drive temp isolation |
| `project_export` | Mode A/B | Export Cubism 5 model via Windows UIA (`Ctrl+Shift+G`) and wait for `.moc3` completion |
| `pipeline_split_seethrough` | Shared 1 | Split single illustration into 1× layered PSD via `see-through` |
| `pipeline_superres_3x` | Shared 2 | GPU RealESRGAN 3× super-resolution (`1280 → 3840`) with color locking |
| `pipeline_detect_rig_risks` | Mode B / 3B | Auto-detect wide hat, cape/cloak, puffy sleeves/cuffs, rigid side props & badges (`rig_risk_profile.json`) |
| `auto_vtb_headless_export` | Mode A / 4A | Zero-GUI official Auto_Vtb CLI auto-rig & Cubism 5 export (`4096×4096`) |
| `auto_vtb_launch` | Mode A/B/C | Launch `Auto_Vtb.exe` and wait for `psd2live` MCP on port `23871` |
| `auto_vtb_open_psd` | Mode A/B/C | Focus Auto_Vtb and load 3× HD PSD (`Ctrl+Shift+O`); Mode C hands GUI directly to user |
| `pipeline_rig_polish_standard` | Mode A/B | Standard MCP polish: chest-only `DeformBustChest`, monotonic skirt curve, delicate mouth lips |
| `pipeline_prep_arm_hand_assets` | Mode B / 4A | Generalized arm segmentation (shoulder bulb, elbow gusset, conditional cuff sandwich) & 3-view hands |
| `pipeline_rig_articulated_arms` | Mode B / 4B | Risk-profile-driven articulated arms, unified `PalmFlip`-aware wrist, `SIGNAL LOST` gate & 3-view 10-finger rig |
| `auto_vtb_save_project_gui` | Mode A/B | Save portable `.psd2live` project via `Ctrl+Shift+S` |
| `auto_vtb_export_gui` | Mode A/B | Export Cubism 5 model to directory via `Ctrl+Shift+G` |
| `pipeline_rename_validate` | 5 | Clean ASCII rename, rewrite JSON refs, verify 0 leftovers & 4K RGBA atlas |
| `pipeline_generate_vts_icon` | 6 | Render `512×512` `icon.png` + auto-bind `<ModelName>.vtube.json` |
| `pipeline_vts_live_calibrate` | Mode B / 7B | Live VTS Public API (`ws://127.0.0.1:8001`) webcam calibration for L/R height & `AngleX` bounds |
| `pipeline_inject_vts_hand_tracking` | Mode B / 7B | Inject `vts-webcam` (primary) or `mph-android` (backup) hand-tracking config into `.vtube.json` |
| `pipeline_archive_project` | 7 | Archive editable `_3x_HD.psd`, `.cmo3`, `.psd2live.json`, repaired PNG layers & script |
| `pipeline_matte_align_4k` | Mode D | CPU-only white-matte defringe + strict 1-CC + ROI/layer ECC align (`use_sr=false` by default; zero local SR needed) |
| `pipeline_assemble_hd_psd` | Mode D | Assemble aligned Nano Banana layers directly into a `3840×3840` Auto_Vtb HD PSD (standalone or optional hybrid) + QA preview |
| `pipeline_mode_d_sync_prune` | Mode D | Manifest-driven live import + pixel-verified sentinel-guarded dead-layer prune + opacity lock + bbox audit |
| `pipeline_inject_toggle_mode` | Optional Add-on | *(Opt-in, any Mode A/B/D)* Generate & register hotkey-toggled pose expression (e.g. `ParamGamepadMode` + `Alt+G`) in `.model3.json` & `.vtube.json` |
| `auto_vtb_export_hw_gui` | Mode D / Export | Per-Monitor-V2 DPI-aware `PrintWindow` button-click + Win32 hardware `Ctrl+G` Auto_Vtb export (immune to Chinese IME) |
| `pipeline_compact_psd2live` | Anti-OOM | Losslessly compact bloated `.psd2live` history archives down to 1 clean root HEAD node (up to `48×` less RAM, SHA-256 manifest verified) |
| `pipeline_inject_custom_expressions` | Optional Add-on | *(Opt-in, any Mode A/B/D)* Package 9-expression `anime9` (or custom JSON) `.exp3.json` suite, strip old presets, validate `.cdi3.json` & bind VTS `RawKey` hotkeys (`Alt+1..9`/`0`) |

---

## 📁 Repository Structure

```text
live2d-auto-pipeline/
├── README.md                                  # English documentation (default)
├── README.zh-CN.md                            # Simplified Chinese documentation
├── README.ja.md                               # Japanese documentation
├── SKILL.md                                   # Main 4-Mode Agent Skill specification
├── LICENSE                                    # MIT License
├── mcp_config.example.json                    # Example MCP registration config
├── assets/                                    # Project icon, banner, workflow diagrams and pose tests
├── references/
│   ├── layer_qa_checklist.md                  # Phase 3: 3× HD artwork QA & repair checklist
│   ├── psd2live_rig_playbook.md               # Phase 4: Mode A/B rigging, risk routing & QA playbook
│   ├── mode_d_refinement_playbook.md          # Mode D: Generative 4K layer polish, outline audit & toggle poses
│   └── custom_expressions_playbook.md         # v2.3: Custom anime expressions, blink guards & .psd2live Anti-OOM
├── resources/
│   └── .gitkeep                               # RealESRGAN_x4plus_anime_6B.pth (auto-downloaded)
└── scripts/
    ├── live2d_pipeline_mcp.py                 # Zero-dependency Stdio MCP server (27 tools)
    ├── psd2live_mcp_client.py                 # Streamable HTTP client for Auto_Vtb psd2live MCP
    ├── workspace_discovery.py                 # Portable cross-user environment & PSD2Live root discovery
    ├── step1_seethrough_split.py              # Phase 1: see-through splitting wrapper
    ├── step2_psd_superres_3x.py               # Phase 2: GPU RealESRGAN 3× color-locked SR
    ├── step3b_detect_rig_risks.py             # Phase 3B (Mode B): Auto interference-risk detector
    ├── step4_auto_vtb_bridge.py               # Phase 4 & 7: Auto_Vtb CLI/GUI/UIA bridge, E:-drive temp guard & archival
    ├── step4a_prep_arm_hand_assets.py         # Phase 4A (Mode B): Generalized arm & 3-view hand prep
    ├── step4b_articulated_arms_hands.py       # Phase 4B (Mode B): Risk-driven articulated arm & 10-finger rig
    ├── step4c_mode_d_studio_refinement.py     # Mode D: 4K matte/ECC align, pose split, sentinel prune & toggle inject
    ├── step4d_expressions_and_compact.py      # v2.3: .psd2live compactor, blink/tear guards, 3D head/hair/hat polish & expressions
    ├── step5_rename_cubism_model.py           # Phase 5: Cubism 5 renaming & JSON/atlas validator
    ├── step6_generate_vts_icon.py             # Phase 6: VTube Studio icon + .vtube.json generator
    ├── step7_vts_hand_tracking.py             # Phase 7B (Mode B): VTS webcam & Android tracking injector
    └── step7b_vts_live_calibrate.py           # Phase 7B (Mode B): Live VTS WebSocket camera calibrator
```

---

## 🙏 Acknowledgements & License

| Project | Role in Pipeline | License |
| :--- | :--- | :---: |
| **[Auto_Vtb_beta (2.4 beta)](https://github.com/lTwTlol/Auto_Vtb_beta)** (`@lTwTlol`) | Desktop Live2D auto-rigging, Cubism 5 export & local MCP runtime | `GPL-3.0` |
| **[psd2live](https://github.com/tsunehimatoi/psd2live)** (`@tsunehimatoi`) | Parent project of Auto_Vtb — automated PSD-to-Live2D engine | `GPL-3.0` |
| **[see-through](https://github.com/shitagaki-lab/see-through)** (`shitagaki-lab`) | Single-image anime character layer decomposition (SIGGRAPH 2026) | `Apache-2.0` |
| **[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)** (`@xinntao`) | `RealESRGAN_x4plus_anime_6B` neural super-resolution model | `BSD-3-Clause` |

This repository's skill instructions, references, MCP server, and glue scripts are licensed under the **[MIT License](./LICENSE)**. Upstream tools and model weights are not bundled and remain subject to their own licenses.
