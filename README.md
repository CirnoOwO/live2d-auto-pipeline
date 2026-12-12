<h1 align="center">
  <img src="./assets/banner.jpg" width="100%" alt="Live2D Auto Pipeline · Agent Skill + MCP">
</h1>

<p align="center">
  <b>English</b> | <a href="./README.zh-CN.md">简体中文</a> | <a href="./README.ja.md">日本語</a>
</p>

<p align="center"><strong>Live2D Auto Pipeline v2.0</strong> · Turn a single front-facing illustration into a Live2D Cubism 5 model for VTube Studio, or take the layered PSD into Auto_Vtb for manual rigging.</p>

<p align="center"><a href="#setup">Setup</a> &nbsp; · &nbsp; <a href="#preview">Rig previews</a> &nbsp; · &nbsp; <a href="#tools">MCP tools</a> &nbsp; · &nbsp; <a href="./SKILL.md">Agent skill</a></p>

## Choose a workflow

![All modes split the illustration into layers, upscale them 3× and repair the PSD. A and B export models. C opens the PSD in Auto_Vtb.](./assets/workflow-en.png)

- **A · Standard** is the recommended starting point for face and body tracking with hair and clothing physics. Use the headless CLI for a quick export or refine the rig in the GUI.
- **B · Experimental** adds articulated arms and ten-finger tracking. Allow extra time and tokens for the rig and check the poses manually.
- **C · Manual** opens the repaired 3840 × 3840 PSD in Auto_Vtb. After exporting your rig, you can still run validation, icon generation and archiving.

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
- **Zero-Dependency Companion MCP Server (`live2d-pipeline` v2.0)**: Pure Python stdlib Stdio MCP server exposing **20 workflow tools** (including portable workspace discovery & UIA `project_open`/`project_export`).

</details>

<details>
<summary>Step-by-step MCP calls for each mode</summary>

```text
[Source Front-Facing Anime Illustration]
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

## Mode B in motion

![Eight rig tests with Hoshimi Akino, from a cheek pose to outstretched arms and tracking loss](./assets/arm-poses.jpg)

Follow Akino’s right hand from her cheek to full extension across the top row. In the bottom-right frame, tracking drops out and both hands return to a relaxed, open pose.

<details>
<summary>See wrist rotation and thumbs-up tests</summary>

![Back-of-hand views showing inward and outward tilt, a bent elbow and upright thumbs](./assets/wrist-poses.jpg)

The top row tests wrist tilt and elbow flexion. The bottom row checks that the thumbs stay upright when the backs of the hands face the camera.

</details>

<a id="setup"></a>

## 📦 Prerequisites & Setup

### 1. Upstream Dependencies
1. **[see-through](https://github.com/shitagaki-lab/see-through)**: CUDA GPU Python venv (`torch`, `pillow`, `opencv-python`, `numpy`, `scipy`, `psd-tools`) with `seethroughv0.0.2_layerdiff3d` and `seethroughv0.0.1_marigold`.
2. **[Auto_Vtb_beta (2.4 beta)](https://github.com/lTwTlol/Auto_Vtb_beta)** (based on **[psd2live](https://github.com/tsunehimatoi/psd2live)**).
3. **Java 21+**: Required for Mode A zero-GUI headless CLI export.
4. **RealESRGAN Anime 6B Weights**: Auto-downloaded on first run into `resources/RealESRGAN_x4plus_anime_6B.pth`.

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
      "command": "<PATH_TO_SEETHROUGH_VENV>\\Scripts\\python.exe",
      "args": ["<PATH_TO_REPO>\\scripts\\live2d_pipeline_mcp.py"],
      "env": {
        "SEETHROUGH_DIR": "<PATH_TO_SEETHROUGH_REPO>",
        "AUTO_VTB_DIR": "<PATH_TO_AUTO_VTB_2.4_BETA>"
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

## 🛠️ `live2d-pipeline` MCP Tools (20 Tools)

| Tool Name | Mode / Phase | Description |
| :--- | :---: | :--- |
| `pipeline_discover_environment` | Discovery | Auto-discover local `Auto_Vtb`, `see-through`, CUDA Python venv, `Project` root & VTS `Live2DModels` |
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

---

## 📁 Repository Structure

```text
live2d-auto-pipeline/
├── README.md                                  # English documentation (default)
├── README.zh-CN.md                            # Simplified Chinese documentation
├── README.ja.md                               # Japanese documentation
├── SKILL.md                                   # Main 3-Mode Agent Skill specification
├── LICENSE                                    # MIT License
├── mcp_config.example.json                    # Example MCP registration config
├── assets/                                    # Project icon, banner, workflow diagrams and pose tests
├── references/
│   ├── layer_qa_checklist.md                  # Phase 3: 3× HD artwork QA & repair checklist
│   └── psd2live_rig_playbook.md               # Phase 4: Mode A/B rigging, risk routing & QA playbook
├── resources/
│   └── .gitkeep                               # RealESRGAN_x4plus_anime_6B.pth (auto-downloaded)
└── scripts/
    ├── live2d_pipeline_mcp.py                 # Zero-dependency Stdio MCP server (20 tools)
    ├── psd2live_mcp_client.py                 # Streamable HTTP client for Auto_Vtb psd2live MCP
    ├── workspace_discovery.py                 # Portable cross-user environment & PSD2Live root discovery
    ├── step1_seethrough_split.py              # Phase 1: see-through splitting wrapper
    ├── step2_psd_superres_3x.py               # Phase 2: GPU RealESRGAN 3× color-locked SR
    ├── step3b_detect_rig_risks.py             # Phase 3B (Mode B): Auto interference-risk detector
    ├── step4_auto_vtb_bridge.py               # Phase 4 & 7: Auto_Vtb CLI/GUI/UIA bridge, E:-drive temp guard & archival
    ├── step4a_prep_arm_hand_assets.py         # Phase 4A (Mode B): Generalized arm & 3-view hand prep
    ├── step4b_articulated_arms_hands.py       # Phase 4B (Mode B): Risk-driven articulated arm & 10-finger rig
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
