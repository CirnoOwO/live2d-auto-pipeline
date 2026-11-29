<p align="center">
  <a href="./README.md">English</a> | <b>简体中文</b> | <a href="./README.ja.md">日本語</a>
</p>

# Live2D Auto Pipeline（Agent Skill + MCP 服务器）

> **单张正面立绘 → 全自动 3× 高清（`3840×3840` / 单页 `4096×4096` 贴图集）Live2D Cubism 5 模型（VTube Studio 开箱即用 + 自动图标绑定 + 可编辑工程留存）**

---

## ✨ 核心特性

- **七阶段端到端自动化流水线**：
  1. **阶段 1 — AI 自动拆层**：调用 [`see-through`](https://github.com/shitagaki-lab/see-through)（LayerDiff3D + Marigold 深度估计），将单张正面立绘拆分为含左右分离的 `1280×1280` 分层 PSD。
  2. **阶段 2 — 拆层后即刻 3× GPU 超分锁色**：使用 `RealESRGAN_x4plus_anime_6B` 对每个图层独立进行透明边缘外扩防黑边、RGB+Alpha 双通 4×→3× 超分与低频锁色，在修图与绑骨**之前**直接得到 `3840×3840` 高清 PSD，彻底避免二次返工。
  3. **阶段 3 — 3× 高清图层视觉质检与精修**：配套 [layer_qa_checklist.md](./references/layer_qa_checklist.md)，系统化排查并修复漏打包鞋履、平顶虹膜下看露白、错误深度排序、幻觉人耳、连体帽/披风拆分、3× 精致张嘴层与腰部防漏缝补丁。
  4. **阶段 4 — 双模式 Auto_Vtb 自动绑骨与导出**：
     - **模式 A（零界面无头全自动）**：调用 Auto_Vtb 官方 JVM 命令行（`--atlas 4096`），无需打开任何图形窗口，5～10 秒直出全部 18 个 Cubism 5 文件。
     - **模式 B（Studio MCP 深度精修）**：对接 [`Auto_Vtb_beta`（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta) / [`psd2live`](https://github.com/tsunehimatoi/psd2live) 内置的 43 个 MCP 工具与 [psd2live_rig_playbook.md](./references/psd2live_rig_playbook.md)，支持严格局部胸部物理隔离（`DeformBustChest` + 像素差分热力图校验）、帽子 3D 跟随、发夹物理挂载、单调裙摆/配饰物理曲线与嘴唇描边透明度柔化。
  5. **阶段 5 — 标准化重命名与完整性校验**：统一模型文件与 `4096×4096` 贴图集目录命名，重写全部 JSON 内部引用，校验 `0` 残留引用与单页 4K RGBA 贴图集。
  6. **阶段 6 — VTube Studio `512×512` 专属图标与 `.vtube.json` 自动绑定**：自动生成适配圆角遮罩的 `icon.png`，并**自动写入 `<模型名>.vtube.json`**（绑定 `FileReferences.Icon = "icon.png"` 及默认 15 项面捕参数），导入 VTube Studio 即可直接显示头像，告别 `No Icon`。
  7. **阶段 7 — 可编辑工程强制留存**：自动将精修后的 `3× 高清 PSD`、`.cmo3`、`.psd2live.json`（及可选 `.psd2live`）、单层 3× PNG 与修复脚本完整归档至 `<角色目录>/project/`，便于日后在 Photoshop、Clip Studio Paint、Auto_Vtb 或 Live2D Cubism Editor 中继续二次修改。
- **零依赖伴生 MCP 服务器（`live2d-pipeline`）**：基于纯 Python 标准库实现 Stdio MCP，向 Antigravity、Claude Code、Cursor、Codex 等 AI 宿主直接提供 **11 个全流程工具权限**。

---

## 🗺️ 流水线架构

```text
[单张正面动漫立绘]
   │
   ▼  阶段 1：see-through 图层拆分（1280×1280 分层 PSD）
   │           MCP: pipeline_split_seethrough    | scripts/step1_seethrough_split.py
   ▼  阶段 2：GPU RealESRGAN 3× 锁色超分（3840×3840 高清 PSD）
   │           MCP: pipeline_superres_3x         | scripts/step2_psd_superres_3x.py
   ▼  阶段 3：3× 高清图层视觉质检与精修
   │           references/layer_qa_checklist.md
   ▼  阶段 4：Auto_Vtb 自动绑骨与 Cubism 5 导出
   │           ├─ 模式 A（零界面）：MCP auto_vtb_headless_export
   │           └─ 模式 B（Studio MCP）：MCP auto_vtb_open_psd -> psd2live MCP
   │              + pipeline_rig_polish_standard -> auto_vtb_export_gui
   ▼  阶段 5：模型标准化重命名与 JSON / 4K 贴图集校验
   │           MCP: pipeline_rename_validate     | scripts/step5_rename_cubism_model.py
   ▼  阶段 6：512×512 VTube Studio 图标生成与 .vtube.json 自动绑定
   │           MCP: pipeline_generate_vts_icon   | scripts/step6_generate_vts_icon.py
   ▼  阶段 7：可编辑工程归档留存（<角色目录>/project/）
               MCP: pipeline_archive_project     | scripts/step4_auto_vtb_bridge.py archive-project
```

---

## 📦 环境准备与安装

### 1. 上游依赖项
本仓库仅包含流程编排 Skill、质检精修手册、自动化脚本与伴生 MCP 服务器；请先在本地部署以下上游项目：

1. **[see-through](https://github.com/shitagaki-lab/see-through)**：配置好 CUDA GPU Python 虚拟环境及 `seethroughv0.0.2_layerdiff3d`、`seethroughv0.0.1_marigold` 本地权重，并安装 `torch`（CUDA）、`pillow`、`opencv-python`、`numpy`、`psd-tools`。
2. **[Auto_Vtb_beta（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta)**：基于母项目 **[psd2live](https://github.com/tsunehimatoi/psd2live)** 的桌面发行版（实测验证版本：**Auto_Vtb 2.4 beta**）。
3. **Java 21+**：用于模式 A 零界面调用 Auto_Vtb 官方命令行接口（`io.github.psd2live.MainKt`）。
4. **RealESRGAN Anime 6B 权重**：
   - 首次运行 `step2_psd_superres_3x.py` 时若本地缺少权重，会自动从官方 Release 下载至 `resources/RealESRGAN_x4plus_anime_6B.pth`；
   - 也可手动下载 [`RealESRGAN_x4plus_anime_6B.pth`](https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth) 放入 `resources/` 目录。

### 2. 安装为 Agent Skill
将本仓库克隆到您的 Agent Skills 目录（例如 `~/.gemini/config/skills/live2d-auto-pipeline` 或工作区 `skills/live2d-auto-pipeline`）：

```bash
git clone https://github.com/CirnoOwO/live2d-auto-pipeline.git
```

### 3. 配置 MCP 服务器
参考 [mcp_config.example.json](./mcp_config.example.json)，将 `live2d-pipeline` 与 Auto_Vtb 内置的 `psd2live` 并列加入您的 MCP 配置文件（如 `~/.gemini/config/mcp_config.json`）：

```json
{
  "mcpServers": {
    "psd2live": {
      "url": "http://127.0.0.1:23871/mcp",
      "headers": {
        "Authorization": "Bearer <你的_AUTO_VTB_MCP_TOKEN>"
      }
    },
    "live2d-pipeline": {
      "command": "<SEETHROUGH虚拟环境路径>\\Scripts\\python.exe",
      "args": [
        "<本仓库路径>\\scripts\\live2d_pipeline_mcp.py"
      ],
      "env": {
        "SEETHROUGH_DIR": "<SEETHROUGH仓库路径>",
        "AUTO_VTB_DIR": "<AUTO_VTB_2.4_BETA目录>"
      }
    }
  }
}
```

### 4. 环境变量说明

| 环境变量 | 作用说明 | 默认值 |
| :--- | :--- | :--- |
| `SEETHROUGH_DIR` | 本地 `see-through` 仓库路径 | `E:\live2d\see-through` |
| `AUTO_VTB_DIR` | 本地 `Auto_Vtb` 目录（含 `Auto_Vtb.exe` 与 `app/`） | `E:\live2d\Auto_Vtb_2.4_beta` |
| `REALESRGAN_WEIGHTS` | `RealESRGAN_x4plus_anime_6B.pth` 权重路径 | `<仓库>/resources/RealESRGAN_x4plus_anime_6B.pth` |
| `LIVE2D_PYTHON` | 子进程调用的 Python 解释器路径 | 当前 `sys.executable` |
| `PSD2LIVE_MCP_CONFIG` | 包含 `psd2live` 鉴权的 `mcp_config.json` 路径 | `~/.gemini/config/mcp_config.json` |
| `PSD2LIVE_MCP_URL` / `PSD2LIVE_MCP_TOKEN` | 可选：直接覆盖 Auto_Vtb `psd2live` MCP 地址与 Bearer Token | 从 `PSD2LIVE_MCP_CONFIG` 读取 |

---

## 🛠️ `live2d-pipeline` MCP 工具清单（共 11 个）

| 工具名称 | 所属阶段 | 功能说明 |
| :--- | :---: | :--- |
| `pipeline_split_seethrough` | 阶段 1 | 调用 `see-through`（LayerDiff3D + Marigold）将单图拆分为 1× 分层 PSD |
| `pipeline_superres_3x` | 阶段 2 | GPU RealESRGAN 3× 锁色超分（`1280 → 3840`），带透明边缘外扩防黑边 |
| `auto_vtb_headless_export` | 阶段 4A | **零界面**调用 Auto_Vtb 官方 CLI 自动绑骨并导出 Cubism 5（`4096×4096` 贴图集） |
| `auto_vtb_launch` | 阶段 4B | 自动启动 `Auto_Vtb.exe` 并等待 `23871` 端口 `psd2live` MCP 就绪 |
| `auto_vtb_open_psd` | 阶段 4B | 聚焦 Auto_Vtb，通过 `Ctrl+Shift+O` 加载 PSD 并等待自动绑骨完成 |
| `pipeline_rig_polish_standard` | 阶段 4B | 一键执行标准 MCP 精修：局部胸部物理隔离、单调裙摆物理曲线、嘴唇描边透明度柔化 |
| `auto_vtb_save_project_gui` | 阶段 4B/7 | 通过 `Ctrl+Shift+S` 自动保存 `.psd2live` 便携工作区工程 |
| `auto_vtb_export_gui` | 阶段 4B | 通过 `Ctrl+Shift+G` 触发导出到指定目录并等待 Cubism 文件写入完成 |
| `pipeline_rename_validate` | 阶段 5 | 标准化英文重命名、重写全部 JSON 引用并校验 0 残留与 4K RGBA 贴图集 |
| `pipeline_generate_vts_icon` | 阶段 6 | 生成 `512×512` `icon.png` 并自动写入 `<模型名>.vtube.json`（绑定 `Icon: "icon.png"`） |
| `pipeline_archive_project` | 阶段 7 | 归档精修 `_3x_HD.psd`、`.cmo3`、`.psd2live.json`、单层 PNG 与修复脚本 |

---

## 📁 仓库目录结构

```text
live2d-auto-pipeline/
├── README.md                            # 英文文档（默认）
├── README.zh-CN.md                      # 简体中文文档
├── README.ja.md                         # 日文文档
├── SKILL.md                             # Agent Skill 核心流程规范（阶段 1–7）
├── LICENSE                              # MIT 开源协议（适用于本仓库脚本与文档）
├── mcp_config.example.json              # MCP 配置示例文件
├── references/
│   ├── layer_qa_checklist.md            # 阶段 3：3× 高清图层质检与修复清单
│   └── psd2live_rig_playbook.md         # 阶段 4：psd2live MCP 绑骨与物理精修手册
├── resources/
│   └── .gitkeep                         # 放置 RealESRGAN_x4plus_anime_6B.pth（首次运行自动下载）
└── scripts/
    ├── live2d_pipeline_mcp.py           # 零依赖 Stdio MCP 服务器（11 个工具）
    ├── psd2live_mcp_client.py           # Auto_Vtb psd2live Streamable HTTP 客户端
    ├── step1_seethrough_split.py        # 阶段 1：see-through 拆层封装脚本
    ├── step2_psd_superres_3x.py         # 阶段 2：GPU RealESRGAN 3× 锁色超分脚本
    ├── step4_auto_vtb_bridge.py         # 阶段 4 与 7：Auto_Vtb CLI/GUI 桥接与工程归档
    ├── step5_rename_cubism_model.py     # 阶段 5：Cubism 5 重命名与 JSON/贴图集校验
    └── step6_generate_vts_icon.py       # 阶段 6：VTube Studio 图标与 .vtube.json 生成器
```

---

## 🙏 致谢与上游开源项目

本流程编排并集成了以下优秀的开源项目，请支持原作者并遵守各上游项目原有的开源协议：

| 项目名称 | 在流程中的作用 | 原项目协议 |
| :--- | :--- | :---: |
| **[Auto_Vtb_beta（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta)**（`@lTwTlol`） | 桌面端 Live2D 自动绑骨、Cubism 5 导出与本地 MCP 运行时（实测基于 **2.4 beta**） | `GPL-3.0` |
| **[psd2live](https://github.com/tsunehimatoi/psd2live)**（`@tsunehimatoi`） | Auto_Vtb 的母项目——自动化 PSD 转 Live2D 网格、变形器、物理与动画引擎 | `GPL-3.0` |
| **[see-through](https://github.com/shitagaki-lab/see-through)**（`shitagaki-lab`） | 单图动漫角色自动图层拆分（LayerDiff3D + Marigold，SIGGRAPH 2026） | `Apache-2.0` |
| **[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)**（`@xinntao`） | `RealESRGAN_x4plus_anime_6B` 动漫神经网络超分辨率模型 | `BSD-3-Clause` |

## 📄 开源协议

本仓库内的 Skill 指令文档、质检手册、MCP 桥接器及编排脚本采用 **[MIT License](./LICENSE)** 开源。  
上述上游程序与模型权重（`Auto_Vtb_beta`、`psd2live`、`see-through`、`Real-ESRGAN`）**未打包**在本仓库内，使用时请分别遵循各自原有的开源协议（`GPL-3.0`、`Apache-2.0`、`BSD-3-Clause`）。
