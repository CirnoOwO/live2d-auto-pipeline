# Live2D Auto Pipeline (Agent Skill + MCP Server)

> **单张正面立绘 → 全自动 3× 高清（3840×3840 / 4K 单页贴图集）Live2D Cubism 5 模型（VTube Studio 开箱即用 + 自动图标绑定 + 可编辑工程留存）**
>
> End-to-end AI Agent Skill & Companion Stdio MCP Server for turning a single front-facing anime character illustration into a production-ready **3× HD Live2D Cubism 5 model** for **VTube Studio**.

---

## ✨ Highlights / 核心特性

- **7-Phase End-to-End Automation / 七阶段完整闭环**：
  1. **Phase 1 — AI 自动拆层**：调用 [`see-through`](https://github.com/shitagaki-lab/see-through)（LayerDiff3D + Marigold 深度估计）将单张正面立绘拆分为含左右分离的 `1280×1280` 分层 PSD。
  2. **Phase 2 — 拆层后即刻 3× GPU 超分锁色**：使用 `RealESRGAN_x4plus_anime_6B` 对全部图层独立进行透明边缘外扩防黑边、RGB+Alpha 双通 4×→3× 超分与低频锁色，生成 `3840×3840` 高清 PSD（先超分再修图绑骨，避免返工）。
  3. **Phase 3 — 3× 高清图层质检与精修清单**：配套 [layer_qa_checklist.md](./references/layer_qa_checklist.md)，系统化修复漏打包鞋履、平顶虹膜下看露白、错误深度排序、幻觉人耳、连体帽/披风拆分、3× 精致张嘴层与防漏缝腰部补丁。
  4. **Phase 4 — 双模式 Auto_Vtb 自动绑骨导出**：
     - **Mode A（零界面无头全自动）**：通过官方 JVM CLI（`--atlas 4096`）无需打开 GUI 窗口，5～10 秒直出全部 18 个 Cubism 5 文件。
     - **Mode B（Studio MCP 深度精修）**：对接 [`Auto_Vtb_beta`（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta) / [`psd2live`](https://github.com/tsunehimatoi/psd2live) 内置 43 个 MCP 工具与 [psd2live_rig_playbook.md](./references/psd2live_rig_playbook.md)，支持严格局部胸部物理隔离（`DeformBustChest` + 像素差分热力图校验）、帽子 3D 跟随、发夹物理挂载、裙摆/刚性配饰曲线优化与嘴唇描边透明度柔化。
  5. **Phase 5 — 标准化重命名与完整性校验**：自动统一文件与 `4096×4096` 贴图集前缀、重写全部 JSON 引用，校验 `0` 残留引用与单页 4K 贴图集。
  6. **Phase 6 — VTube Studio `512×512` 专属图标与 `.vtube.json` 自动绑定**：自动生成圆角适配的 `icon.png`，并**自动写入 `<ModelName>.vtube.json`（绑定 `FileReferences.Icon = "icon.png"` 及默认 15 项面捕参数）**，拖入 VTube Studio 首次加载即直接显示头像，告别 `No Icon`。
  7. **Phase 7 — 可编辑工程强制归档**：自动将修复后 `3× HD PSD`、`.cmo3`、`.psd2live.json`（及 `.psd2live`）、单层 3× PNG 与修复脚本归档至 `<CHAR_DIR>/project/`，方便日后在 Photoshop / CSP / Auto_Vtb / Live2D Cubism Editor 中继续二次编辑。
- **自带零依赖本地 MCP 服务器 (`live2d-pipeline`)**：基于纯 Python 标准库实现 Stdio MCP，向 Antigravity / Claude Code / Cursor / Codex 等 AI 宿主直接暴露 **11 个端到端流程工具**。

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

## 📦 Prerequisites & Setup / 环境准备

### 1. Upstream Dependencies / 依赖的上游工具
本仓库仅包含编排 Skill、精修/校验脚本与伴生 MCP 服务器；请先在本地安装以下上游项目：

1. **[see-through](https://github.com/shitagaki-lab/see-through)**（CUDA GPU Python 虚拟环境 + `seethroughv0.0.2_layerdiff3d` 与 `seethroughv0.0.1_marigold` 权重）。
   - 确保该 Python 环境已安装 `torch`（CUDA）、`pillow`、`opencv-python`、`numpy`、`psd-tools`。
2. **[Auto_Vtb_beta（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta)**（基于母项目 **[psd2live](https://github.com/tsunehimatoi/psd2live)** 的桌面发行版，实测验证版本：`Auto_Vtb 2.4 beta`）。
3. **Java 21+**（用于 Mode A 零界面调用 Auto_Vtb 官方 CLI：`io.github.psd2live.MainKt`）。
4. **RealESRGAN Anime 6B 权重**：
   - 首次运行 `step2_psd_superres_3x.py` 时若本地不存在权重，会自动从官方 Release 下载至 `resources/RealESRGAN_x4plus_anime_6B.pth`；
   - 也可手动下载：[`RealESRGAN_x4plus_anime_6B.pth`](https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth) 并放入 `resources/` 目录。

### 2. Install as an Agent Skill / 安装为 Agent Skill
将本仓库克隆到您的 Agent Skills 目录（例如 `~/.gemini/config/skills/live2d-auto-pipeline` 或项目工作区 `skills/live2d-auto-pipeline`）：

```bash
git clone https://github.com/CirnoOwO/live2d-auto-pipeline.git
```

### 3. Configure MCP Server / 配置 MCP 服务器
参考 [mcp_config.example.json](./mcp_config.example.json)，将 `live2d-pipeline`（以及 Auto_Vtb 的 `psd2live`）添加到您的 MCP 配置文件（例如 Antigravity 的 `~/.gemini/config/mcp_config.json`）：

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
      "command": "E:\\live2d\\see-through\\.venv\\Scripts\\python.exe",
      "args": [
        "<PATH_TO_REPO>\\scripts\\live2d_pipeline_mcp.py"
      ],
      "env": {
        "SEETHROUGH_DIR": "E:\\live2d\\see-through",
        "AUTO_VTB_DIR": "E:\\live2d\\Auto_Vtb_2.4_beta"
      }
    }
  }
}
```

### 4. Environment Variables / 环境变量说明

| Variable | Description | Default |
| :--- | :--- | :--- |
| `SEETHROUGH_DIR` | Path to local `see-through` repository | `E:\live2d\see-through` |
| `AUTO_VTB_DIR` | Path to local `Auto_Vtb` directory (containing `Auto_Vtb.exe` & `app/`) | `E:\live2d\Auto_Vtb_2.4_beta` |
| `REALESRGAN_WEIGHTS` | Path to `RealESRGAN_x4plus_anime_6B.pth` | `<repo>/resources/RealESRGAN_x4plus_anime_6B.pth` |
| `LIVE2D_PYTHON` | Python executable for subprocess stages | Current `sys.executable` |
| `PSD2LIVE_MCP_CONFIG` | Path to `mcp_config.json` containing `psd2live` auth | `~/.gemini/config/mcp_config.json` |
| `PSD2LIVE_MCP_URL` / `PSD2LIVE_MCP_TOKEN` | Optional direct override for Auto_Vtb `psd2live` MCP endpoint & token | Read from `PSD2LIVE_MCP_CONFIG` |

---

## 🛠️ `live2d-pipeline` MCP Tools (11 Tools)

| Tool Name | Phase | Description |
| :--- | :---: | :--- |
| `pipeline_split_seethrough` | 1 | Run `see-through` (LayerDiff3D + Marigold) to split a single illustration into a 1× layered PSD |
| `pipeline_superres_3x` | 2 | GPU RealESRGAN 3× super-resolution (`1280 → 3840`) with edge bleeding & color locking |
| `auto_vtb_headless_export` | 4A | **Zero-GUI** official Auto_Vtb CLI auto-rig & Cubism 5 export (`4096×4096` atlas) |
| `auto_vtb_launch` | 4B | Launch `Auto_Vtb.exe` and wait for `psd2live` MCP on port `23871` |
| `auto_vtb_open_psd` | 4B | Focus Auto_Vtb, open PSD via `Ctrl+Shift+O`, wait for auto-rig completion |
| `pipeline_rig_polish_standard` | 4B | Standard MCP polish: chest-only `DeformBustChest`, monotonic skirt physics, mouth lip opacity |
| `auto_vtb_save_project_gui` | 4B/7 | Save portable `.psd2live` workspace via `Ctrl+Shift+S` |
| `auto_vtb_export_gui` | 4B | Trigger Export To Directory via `Ctrl+Shift+G` and wait for Cubism export |
| `pipeline_rename_validate` | 5 | Clean ASCII rename, rewrite all JSON refs, verify `0` leftovers & 4K RGBA atlas |
| `pipeline_generate_vts_icon` | 6 | Render `512×512` `icon.png` + auto-write `<ModelName>.vtube.json` with `Icon: "icon.png"` |
| `pipeline_archive_project` | 7 | Archive editable `_3x_HD.psd`, `.cmo3`, `.psd2live.json`, repaired PNG layers & script |

---

## 📁 Repository Structure

```text
live2d-auto-pipeline/
├── SKILL.md                             # Main Agent Skill specification (Phases 1–7)
├── README.md                            # Documentation (this file)
├── LICENSE                              # MIT License (for this skill & glue scripts)
├── mcp_config.example.json              # Example MCP registration config
├── references/
│   ├── layer_qa_checklist.md            # Phase 3 3× HD artwork QA & repair checklist
│   └── psd2live_rig_playbook.md         # Phase 4 psd2live MCP rigging & physics playbook
├── resources/
│   └── .gitkeep                         # Place RealESRGAN_x4plus_anime_6B.pth here (auto-downloaded)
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

## 🙏 Acknowledgements & Upstream Credits / 致谢与上游项目

This skill orchestrates and integrates the following amazing open-source projects — please visit, star, and respect the original licenses of every upstream project:

| Project | Role in Pipeline | License |
| :--- | :--- | :---: |
| **[Auto_Vtb_beta (2.4 beta)](https://github.com/lTwTlol/Auto_Vtb_beta)** by `@lTwTlol` | Desktop Live2D auto-rigging, Cubism 5 export & local MCP runtime (tested on **2.4 beta**) | `GPL-3.0` |
| **[psd2live](https://github.com/tsunehimatoi/psd2live)** by `@tsunehimatoi` | Parent project of Auto_Vtb — automated PSD-to-Live2D mesh/deformer/physics/animation engine | `GPL-3.0` |
| **[see-through](https://github.com/shitagaki-lab/see-through)** by `shitagaki-lab` | Single-image anime character layer decomposition (LayerDiff3D + Marigold, SIGGRAPH 2026) | `Apache-2.0` |
| **[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)** by `@xinntao` | `RealESRGAN_x4plus_anime_6B` neural super-resolution model | `BSD-3-Clause` |

## 📄 License

The skill instructions, checklists, MCP bridge, and orchestration scripts in this repository are licensed under the **[MIT License](./LICENSE)**.  
Upstream tools and model weights (`Auto_Vtb_beta`, `psd2live`, `see-through`, `Real-ESRGAN`) are NOT bundled in this repository and remain subject to their respective upstream licenses (`GPL-3.0`, `Apache-2.0`, `BSD-3-Clause`).
