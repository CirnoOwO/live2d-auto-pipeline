<p align="center">
  <b>English</b> | <a href="./README.zh-CN.md">简体中文</a> | <a href="./README.ja.md">日本語</a>
</p>

# Live2D Auto Pipeline (Agent Skill + MCP Server)

> **Single front-facing anime illustration → Fully automated 3× HD (`3840×3840` / single `4096×4096` atlas) Live2D Cubism 5 model ready for VTube Studio, with automatic icon binding and editable project archival.**

---

## ✨ Highlights

- **7-Phase End-to-End Automation**:
  1. **Phase 1 — AI Layer Decomposition**: Runs [`see-through`](https://github.com/shitagaki-lab/see-through) (LayerDiff3D + Marigold depth estimation) to decompose a single front-facing anime illustration into a `1280×1280` left/right-split layered PSD.
  2. **Phase 2 — Immediate 3× GPU Super-Resolution with Color Locking**: Runs `RealESRGAN_x4plus_anime_6B` independently per layer with straight-alpha edge bleeding, dual RGB + Alpha 4×→3× upscaling, and low-frequency color locking to produce a crisp `3840×3840` HD PSD *before* artwork touch-ups and rigging.
  3. **Phase 3 — 3× HD Layer Visual QA & Repair**: Guided by [layer_qa_checklist.md](./references/layer_qa_checklist.md) to systematically fix missing footwear, flat-topped irises (downward-gaze gaps), painter-order errors, hallucinated ears, fused hats/cloaks, petite 3× open mouths, and waist gap patches.
  4. **Phase 4 — Dual-Mode Auto_Vtb Rigging & Cubism 5 Export**:
     - **Mode A (Zero-GUI Headless Full-Auto)**: Invokes Auto_Vtb's official JVM CLI (`--atlas 4096`) with zero GUI window to export all 18 Cubism 5 files in 5–10 seconds.
     - **Mode B (Studio MCP Rig Polish)**: Integrates with the 43 built-in MCP tools in [`Auto_Vtb_beta` (2.4 beta)](https://github.com/lTwTlol/Auto_Vtb_beta) / [`psd2live`](https://github.com/tsunehimatoi/psd2live) and [psd2live_rig_playbook.md](./references/psd2live_rig_playbook.md) for chest-only bust bounce isolation (`DeformBustChest` + pixel-diff heatmap verification), 3D hat tracking, hairclip physics binding, monotonic skirt/prop curves, and delicate mouth lip opacity.
  5. **Phase 5 — Clean Renaming & Integrity Validation**: Normalizes all filenames and the `4096×4096` texture atlas folder, rewrites all JSON references, and asserts zero leftover references and a valid RGBA atlas.
  6. **Phase 6 — VTube Studio `512×512` Icon & Automatic `.vtube.json` Binding**: Generates a rounded-square-friendly `icon.png` and automatically writes `<ModelName>.vtube.json` with `FileReferences.Icon = "icon.png"` plus 15 standard face-tracking parameters so VTube Studio displays the model icon automatically on first import.
  7. **Phase 7 — Mandatory Editable Project Archival**: Archives the repaired `3× HD PSD`, editable `.cmo3`, `.psd2live.json` (and optional `.psd2live`), individual 3× layer PNGs, and the Phase 3 repair script into `<CHAR_DIR>/project/` for future edits in Photoshop, Clip Studio Paint, Auto_Vtb, or Live2D Cubism Editor.
- **Zero-Dependency Companion MCP Server (`live2d-pipeline`)**: Pure Python standard-library Stdio MCP server exposing **11 end-to-end workflow tools** to Antigravity, Claude Code, Cursor, Codex, and other MCP hosts.

---

## 🗺️ Pipeline Architecture

```text
[Source Front-Facing Anime Illustration]
   │
   ▼  Phase 1: see-through Layer Splitting (1280×1280 layered PSD)
   │           MCP: pipeline_split_seethrough    | scripts/step1_seethrough_split.py
   ▼  Phase 2: GPU RealESRGAN 3× Super-Resolution (3840×3840 HD PSD, color-locked)
   │           MCP: pipeline_superres_3x         | scripts/step2_psd_superres_3x.py
   ▼  Phase 3: 3× HD Layer Visual QA & Artwork Repair
   │           references/layer_qa_checklist.md
   ▼  Phase 4: Auto_Vtb Rigging & Cubism 5 Export
   │           ├─ Mode A (Zero-GUI): MCP auto_vtb_headless_export
   │           └─ Mode B (Studio MCP): MCP auto_vtb_open_psd -> psd2live MCP
   │              + pipeline_rig_polish_standard -> auto_vtb_export_gui
   ▼  Phase 5: Clean Rename & JSON / 4K Atlas Integrity Check
   │           MCP: pipeline_rename_validate     | scripts/step5_rename_cubism_model.py
   ▼  Phase 6: 512×512 VTube Studio Icon + Auto .vtube.json Binding
   │           MCP: pipeline_generate_vts_icon   | scripts/step6_generate_vts_icon.py
   ▼  Phase 7: Editable Project Archival (<CHAR_DIR>/project/)
               MCP: pipeline_archive_project     | scripts/step4_auto_vtb_bridge.py archive-project
```

---

## 📦 Prerequisites & Setup

### 1. Upstream Dependencies
This repository contains only the orchestration Agent Skill, QA/repair references, helper scripts, and companion MCP server. Please install the upstream tools locally first:

1. **[see-through](https://github.com/shitagaki-lab/see-through)**: CUDA GPU Python virtual environment with local `seethroughv0.0.2_layerdiff3d` and `seethroughv0.0.1_marigold` weights, plus `torch` (CUDA), `pillow`, `opencv-python`, `numpy`, and `psd-tools`.
2. **[Auto_Vtb_beta (2.4 beta)](https://github.com/lTwTlol/Auto_Vtb_beta)**: Desktop distribution based on parent project **[psd2live](https://github.com/tsunehimatoi/psd2live)** (tested and verified on **Auto_Vtb 2.4 beta**).
3. **Java 21+**: Required for Mode A zero-GUI headless export via Auto_Vtb's official CLI (`io.github.psd2live.MainKt`).
4. **RealESRGAN Anime 6B Weights**:
   - On first run, `step2_psd_superres_3x.py` automatically downloads `RealESRGAN_x4plus_anime_6B.pth` from the official release if missing.
   - Or download [`RealESRGAN_x4plus_anime_6B.pth`](https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth) manually and place it in `resources/`.

### 2. Install as an Agent Skill
Clone this repository into your agent's skills directory (for example `~/.gemini/config/skills/live2d-auto-pipeline` or your workspace `skills/live2d-auto-pipeline`):

```bash
git clone https://github.com/CirnoOwO/live2d-auto-pipeline.git
```

### 3. Configure MCP Servers
See [mcp_config.example.json](./mcp_config.example.json) and add `live2d-pipeline` alongside Auto_Vtb's `psd2live` in your MCP configuration (e.g. `~/.gemini/config/mcp_config.json`):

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
      "args": [
        "<PATH_TO_REPO>\\scripts\\live2d_pipeline_mcp.py"
      ],
      "env": {
        "SEETHROUGH_DIR": "<PATH_TO_SEETHROUGH_REPO>",
        "AUTO_VTB_DIR": "<PATH_TO_AUTO_VTB_2.4_BETA>"
      }
    }
  }
}
```

### 4. Environment Variables

| Variable | Description | Default |
| :--- | :--- | :--- |
| `SEETHROUGH_DIR` | Path to local `see-through` repository | `E:\live2d\see-through` |
| `AUTO_VTB_DIR` | Path to local `Auto_Vtb` directory (containing `Auto_Vtb.exe` & `app/`) | `E:\live2d\Auto_Vtb_2.4_beta` |
| `REALESRGAN_WEIGHTS` | Path to `RealESRGAN_x4plus_anime_6B.pth` | `<repo>/resources/RealESRGAN_x4plus_anime_6B.pth` |
| `LIVE2D_PYTHON` | Python executable used for pipeline subprocesses | Current `sys.executable` |
| `PSD2LIVE_MCP_CONFIG` | Path to `mcp_config.json` containing `psd2live` auth | `~/.gemini/config/mcp_config.json` |
| `PSD2LIVE_MCP_URL` / `PSD2LIVE_MCP_TOKEN` | Optional direct override for Auto_Vtb `psd2live` MCP URL & Bearer token | Loaded from `PSD2LIVE_MCP_CONFIG` |

---

## 🛠️ `live2d-pipeline` MCP Tools (11 Tools)

| Tool Name | Phase | Description |
| :--- | :---: | :--- |
| `pipeline_split_seethrough` | 1 | Run `see-through` (LayerDiff3D + Marigold) to split an illustration into a 1× layered PSD |
| `pipeline_superres_3x` | 2 | GPU RealESRGAN 3× super-resolution (`1280 → 3840`) with edge bleeding & color locking |
| `auto_vtb_headless_export` | 4A | **Zero-GUI** official Auto_Vtb CLI auto-rig & Cubism 5 export (`4096×4096` atlas) |
| `auto_vtb_launch` | 4B | Launch `Auto_Vtb.exe` and wait for `psd2live` MCP on port `23871` |
| `auto_vtb_open_psd` | 4B | Focus Auto_Vtb, open PSD via `Ctrl+Shift+O`, and wait for auto-rigging to finish |
| `pipeline_rig_polish_standard` | 4B | Standard MCP polish: chest-only `DeformBustChest`, monotonic skirt physics, mouth lip opacity |
| `auto_vtb_save_project_gui` | 4B/7 | Save portable `.psd2live` workspace archive via `Ctrl+Shift+S` |
| `auto_vtb_export_gui` | 4B | Trigger Export To Directory via `Ctrl+Shift+G` and wait for Cubism export |
| `pipeline_rename_validate` | 5 | Clean ASCII rename, rewrite all JSON references, verify 0 leftovers & 4K RGBA atlas |
| `pipeline_generate_vts_icon` | 6 | Render `512×512` `icon.png` + auto-write `<ModelName>.vtube.json` (`Icon: "icon.png"`) |
| `pipeline_archive_project` | 7 | Archive editable `_3x_HD.psd`, `.cmo3`, `.psd2live.json`, repaired PNG layers & script |

---

## 📁 Repository Structure

```text
live2d-auto-pipeline/
├── README.md                            # English documentation (default)
├── README.zh-CN.md                      # Simplified Chinese documentation
├── README.ja.md                         # Japanese documentation
├── SKILL.md                             # Main Agent Skill specification (Phases 1–7)
├── LICENSE                              # MIT License (for this skill & glue scripts)
├── mcp_config.example.json              # Example MCP registration config
├── references/
│   ├── layer_qa_checklist.md            # Phase 3 3× HD artwork QA & repair checklist
│   └── psd2live_rig_playbook.md         # Phase 4 psd2live MCP rigging & physics playbook
├── resources/
│   └── .gitkeep                         # RealESRGAN_x4plus_anime_6B.pth location (auto-downloaded)
└── scripts/
    ├── live2d_pipeline_mcp.py           # Zero-dependency Stdio MCP server (11 tools)
    ├── psd2live_mcp_client.py           # Streamable HTTP client for Auto_Vtb psd2live MCP
    ├── step1_seethrough_split.py        # Phase 1: see-through layer splitting wrapper
    ├── step2_psd_superres_3x.py         # Phase 2: GPU RealESRGAN 3× color-locked SR
    ├── step4_auto_vtb_bridge.py         # Phase 4 & 7: Auto_Vtb CLI/GUI bridge & archival
    ├── step5_rename_cubism_model.py     # Phase 5: Cubism 5 renaming & JSON/atlas validator
    └── step6_generate_vts_icon.py       # Phase 6: VTube Studio icon + .vtube.json generator
```

---

## 🙏 Acknowledgements & Upstream Credits

This skill orchestrates and integrates the following open-source projects. Please support and respect the original licenses of each upstream repository:

| Project | Role in Pipeline | License |
| :--- | :--- | :---: |
| **[Auto_Vtb_beta (2.4 beta)](https://github.com/lTwTlol/Auto_Vtb_beta)** by `@lTwTlol` | Desktop Live2D auto-rigging, Cubism 5 export & local MCP runtime (tested on **2.4 beta**) | `GPL-3.0` |
| **[psd2live](https://github.com/tsunehimatoi/psd2live)** by `@tsunehimatoi` | Parent project of Auto_Vtb — automated PSD-to-Live2D mesh/deformer/physics/animation engine | `GPL-3.0` |
| **[see-through](https://github.com/shitagaki-lab/see-through)** by `shitagaki-lab` | Single-image anime character layer decomposition (LayerDiff3D + Marigold, SIGGRAPH 2026) | `Apache-2.0` |
| **[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)** by `@xinntao` | `RealESRGAN_x4plus_anime_6B` neural super-resolution model | `BSD-3-Clause` |

## 📄 License

The skill instructions, checklists, MCP bridge, and orchestration scripts in this repository are licensed under the **[MIT License](./LICENSE)**.  
Upstream tools and model weights (`Auto_Vtb_beta`, `psd2live`, `see-through`, `Real-ESRGAN`) are not bundled in this repository and remain subject to their respective upstream licenses (`GPL-3.0`, `Apache-2.0`, `BSD-3-Clause`).
