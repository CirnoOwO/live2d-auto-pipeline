<h1 align="center">
  <img src="./assets/banner.jpg" width="100%" alt="Live2D Auto Pipeline · Agent Skill + MCP">
</h1>

<p align="center">
  <a href="./README.md">English</a> | <b>简体中文</b> | <a href="./README.ja.md">日本語</a>
</p>

<p align="center"><strong>Live2D Auto Pipeline v2.0</strong> · 从一张正面立绘出发，生成可在 VTube Studio 中使用的 Live2D Cubism 5 模型，也可以在拆层和修图后接手绑定。</p>

<p align="center"><a href="#setup">安装配置</a> &nbsp; · &nbsp; <a href="#preview">动作预览</a> &nbsp; · &nbsp; <a href="#tools">MCP 工具</a> &nbsp; · &nbsp; <a href="./SKILL.md">技能说明</a></p>

## 选一条适合你的路线

![三种模式都先拆层、放大至 3 倍、检查并修复图层。A 和 B 导出模型，C 将分层 PSD 交给 Auto_Vtb。](./assets/workflow-zh-CN.png)

- **A · 标准绑定（推荐）**　日常面捕选 A，包含头身联动和头发、服装物理。可以用命令行快速导出，也可以打开图形界面精修。
- **B · 实验手追**　需要手臂和十指跟踪时选 B。绑定耗时更长，消耗更多 Token，导出前要逐一检查动作。
- **C · 手动绑定**　想自己绑模型，选 C。程序会在 Auto_Vtb 中打开修好的 3840 × 3840 分层 PSD。手动导出后仍可运行校验、生成图标和归档工程。

<details>
<summary>查看拆层、绑定和导出参数</summary>

- **统一高精度前处理（阶段 1–3，三模式共用）**：
  1. **阶段 1 — AI 自动拆层**：调用 [`see-through`](https://github.com/shitagaki-lab/see-through)（LayerDiff3D + Marigold）将单图拆分为含左右分离的 `1280×1280` 分层 PSD。
  2. **阶段 2 — 拆层后即刻 GPU 3× 锁色超分**：使用 `RealESRGAN_x4plus_anime_6B` 对每个图层独立进行防黑边外扩与低频锁色超分（`3840×3840`），彻底避免二次返工。
  3. **阶段 3 — 3× 高清图层质检与立绘修复**：配套 [layer_qa_checklist.md](./references/layer_qa_checklist.md) 排查鞋履缺失、虹膜平顶、深度排序、3× 张嘴层与腰部防漏缝。
- **Mode B 智能干涉风险识别（`step3b_detect_rig_risks.py`）**：
  - 在手臂绑定前自动扫描 3× HD PSD，生成结构化 `rig_risk_profile.json`，按需开启修正模块（**有才修，没有就直接绑**）：
    - **宽帽 / 头饰（`has_wide_hat`）**：自动开启 `DeformHatFollow` 3D 转头联动，并将前臂与手部置顶防穿帽檐。
    - **披风 / 披肩 / 斗篷（`has_cape_or_cloak`）**：**自动测算该角色马甲安全边界（彻底去硬编码）**，同步启用 `topwear` + `cloak-back` `0.84×` 抬臂披风联动。
    - **宽松泡泡袖 / 荷叶边袖口（`has_puffy_sleeve_or_cuff`）**：自动启用延展圆弧肩球根部（防高举脱肩）+ 圆形肘部补球 + **三明治袖口拆分**（宽荷叶边在手后、窄绑带前檐在腕前，零干涉）；紧身袖/无袖自动跳过袖口拆分，防止切碎窄袖。
    - **腰侧刚性挂件 / 挎包 / 魔杖（`has_rigid_side_props`）**：自动提取道具包围盒写入披风背排除区（零重影）。
  - **统一 `PalmFlip` 感知手腕 & `SIGNAL LOST` 门控**：彻底解耦前臂（弯腕时前臂 `0.0000` 像素串扰），自动补偿 VTS 手背视角下局部 Z 轴符号翻转（实现手背竖直点赞 👍 与自然外/内摆，彻底杜绝 90° 折腕戳眼）；`HandPositionX` 动态驱动肘部实现红→蓝骨架顺滑外摆；丢手时（`ParamHandL/RFound = 0`）即使 VTS 开「保持动作」也自动归位为完整五指自然张开的正手。
- **标准化打包、防 C 盘膨胀与工程留存（阶段 5–7）**：英文规范重命名 + 4K 贴图集与 `.cdi3`/`.moc3` 62 参数校验、`512×512` `icon.png` + `.vtube.json` 自动绑定（摄像头主配 + MediaPipe Android 备用配置）、`<角色目录>/project/.auto_vtb_tmp/` 临时目录隔离（零 C 盘膨胀）、`<角色目录>/project/` 强制工程归档。
- **零依赖伴生 MCP 服务器（`live2d-pipeline` v2.0）**：纯 Python 标准库实现，提供 **20 个端到端 MCP 工具**（含跨用户环境自动发现与 UIA `project_open`/`project_export`）。

</details>

<details>
<summary>查看三种模式的 MCP 调用顺序</summary>

```text
[单张正面动漫立绘]
   │
   ▼  阶段 1：see-through 自动拆层（1280×1280 PSD）                  [A / B / C 共用]
   ▼  阶段 2：GPU RealESRGAN 3× 锁色超分（3840×3840 HD PSD）         [A / B / C 共用]
   ▼  阶段 3：3× 高清图层视觉质检与精修                              [A / B / C 共用]
   │
   ├──► Mode C（仅前处理 + GUI 交接）：
   │       auto_vtb_open_psd(3x_HD.psd) -> 保留 Auto_Vtb 图形界面交接（受限时提示 Ctrl+O）
   │
   ├──► Mode A（轻量版本 · 推荐默认，耗时短且 Token 消耗低）：
   │       ├─ 无头极速直出：auto_vtb_headless_export（--atlas 4096）
   │       └─ 常规 MCP 精修：project_open -> pipeline_rig_polish_standard -> project_export
   │       -> 阶段 5（重命名校验）-> 阶段 6（VTS 图标）-> 阶段 7（工程归档）
   │
   └──► Mode B（实验室版本 · 不保证稳定性，耗时与 Token 消耗显著高于 Mode A）：
           阶段 3B：pipeline_detect_rig_risks -> rig_risk_profile.json
           阶段 4A：pipeline_prep_arm_hand_assets（肩球/肘节点/按需三明治袖口/三视角手掌）
           阶段 4B：pipeline_rig_articulated_arms(--risk-profile) -> 6 项目视 QA -> project_export
           阶段 5–7 + pipeline_vts_live_calibrate（可选实时校准）+ pipeline_inject_vts_hand_tracking
```

</details>

<a id="preview"></a>

## Mode B 动作预览

![星见秋乃的八个绑定测试姿势，展示手臂从脸颊向外展开，以及跟踪丢失后的复位](./assets/arm-poses.jpg)

看上排前三帧，秋乃的右手从脸颊旁向外伸，手肘跟着展开。右下角模拟跟踪信号丢失，双手自然放下，五指张开。

<details>
<summary>展开查看手腕翻转与竖拇指测试</summary>

![手背朝向镜头时的手腕内外倾、屈肘和竖拇指姿势](./assets/wrist-poses.jpg)

上排检查手腕倾斜和屈肘，下排检查手背朝向镜头时，左右手的拇指能否保持朝上。

</details>

<a id="setup"></a>

## 📦 环境准备与配置

### 1. 上游依赖项
1. **[see-through](https://github.com/shitagaki-lab/see-through)**：CUDA GPU Python 虚拟环境（`torch`、`pillow`、`opencv-python`、`numpy`、`scipy`、`psd-tools`）及本地模型权重。
2. **[Auto_Vtb_beta（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta)**（基于母项目 **[psd2live](https://github.com/tsunehimatoi/psd2live)**）。
3. **Java 21+**：用于 Mode A 无头 CLI 导出。
4. **RealESRGAN Anime 6B 权重**：首次运行自动下载至 `resources/RealESRGAN_x4plus_anime_6B.pth`。

### 2. 安装与 MCP 注册
```bash
git clone https://github.com/CirnoOwO/live2d-auto-pipeline.git
```
参考 [mcp_config.example.json](./mcp_config.example.json)，在 MCP 配置文件中并列注册 `psd2live` 与 `live2d-pipeline`：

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
      "args": ["<本仓库路径>\\scripts\\live2d_pipeline_mcp.py"],
      "env": {
        "SEETHROUGH_DIR": "<SEETHROUGH仓库路径>",
        "AUTO_VTB_DIR": "<AUTO_VTB_2.4_BETA目录>"
      }
    }
  }
}
```

### 3. 环境变量与统一工程安装根目录存储

所有 PSD2Live 工作区（`agent-workspaces/`、`tmp/`）、VTS 鉴权凭据（`vts_auth_token.txt`）及 `see-through` 模型缓存（`models/.cache/`）均统一收敛在用户 Live2D 安装根目录（`<WORKSPACE_ROOT>\PSD2Live\`）下，并自动向 `Auto_Vtb.cfg` 写入相对路径 `-Dpsd2live.agent.store` / `-Djava.io.tmpdir`，**彻底避免污染 `C:\Users\<User>\AppData\Local`**。

| 环境变量 | 作用说明 | 默认值 |
| :--- | :--- | :--- |
| `LIVE2D_WORKSPACE` | 用户 Live2D 工程安装根目录 | `workspace_discovery.py` 自动发现 |
| `PSD2LIVE_DATA_DIR` | 统一 PSD2Live 工作区与凭据目录 | `<WORKSPACE_ROOT>\PSD2Live` |
| `SEETHROUGH_DIR` | 本地 `see-through` 仓库路径 | 自动发现（`<WORKSPACE_ROOT>\see-through`） |
| `AUTO_VTB_DIR` | 本地 `Auto_Vtb` 目录（含 `Auto_Vtb.exe` 与 `app/`） | 自动发现（`<WORKSPACE_ROOT>\Auto_Vtb*`） |
| `LIVE2D_PROJECT_ROOT` | 角色工程根目录 | 自动发现（`<WORKSPACE_ROOT>\Project`） |
| `VTS_MODELS_DIR` | VTube Studio `StreamingAssets/Live2DModels` 路径 | 自动解析 Steam `libraryfolders.vdf` |
| `REALESRGAN_WEIGHTS` | `RealESRGAN_x4plus_anime_6B.pth` 权重路径 | `<仓库>/resources/RealESRGAN_x4plus_anime_6B.pth` |
| `LIVE2D_PYTHON` | 子进程调用的 Python 解释器 | 自动发现 CUDA venv 或当前 `sys.executable` |
| `PSD2LIVE_MCP_CONFIG` | 含 `psd2live` 鉴权的 `mcp_config.json` 路径 | `~/.gemini/config/mcp_config.json` |
| `PSD2LIVE_MCP_URL` / `PSD2LIVE_MCP_TOKEN` | 可选：直接覆盖 `psd2live` MCP 地址与 Token | 从 `PSD2LIVE_MCP_CONFIG` 读取 |

---

<a id="tools"></a>

## 🛠️ `live2d-pipeline` MCP 工具清单（共 20 个）

| 工具名称 | 模式 / 阶段 | 功能说明 |
| :--- | :---: | :--- |
| `pipeline_discover_environment` | 环境发现 | 自动发现本机 `Auto_Vtb`、`see-through`、CUDA venv、`PSD2Live` 工作区与 VTS 目录 |
| `pipeline_cleanup_auto_vtb_temp` | 防膨胀维护 | 安全清理 `C:` 及工程 `.auto_vtb_tmp` / `PSD2Live/tmp` 残留并汇报 `agent-workspaces` 体积 |
| `project_open` | Mode A/B/C | 通过 Windows UIA 打开 `.psd2live` 或 `.psd`，并强制启用数据盘临时目录隔离 |
| `project_export` | Mode A/B | 通过 Windows UIA（`Ctrl+Shift+G`）导出 Cubism 5 模型并等待 `.moc3` 写入完成 |
| `pipeline_split_seethrough` | 共用 1 | 调用 `see-through` 将单张正面立绘拆分为 1× 分层 PSD |
| `pipeline_superres_3x` | 共用 2 | GPU RealESRGAN 3× 锁色超分（`1280 → 3840`），带透明边缘外扩防黑边 |
| `pipeline_detect_rig_risks` | Mode B / 3B | 自动识别宽帽、披风、宽袖/荷叶边袖口、腰侧挂件与胸章，输出 `rig_risk_profile.json` |
| `auto_vtb_headless_export` | Mode A / 4A | **零界面**调用 Auto_Vtb 官方 CLI 自动绑骨并导出 Cubism 5（`4096×4096`） |
| `auto_vtb_launch` | Mode A/B/C | 自动锁定 `Auto_Vtb.cfg` 工作区路径、启动 `Auto_Vtb.exe` 并等待 `23871` 端口就绪 |
| `auto_vtb_open_psd` | Mode A/B/C | 聚焦 Auto_Vtb 并加载 3× HD PSD（Mode C 直接交接 GUI） |
| `pipeline_rig_polish_standard` | Mode A/B | 常规 MCP 精修：局部胸部物理隔离、单调裙摆物理曲线、嘴唇描边透明度柔化 |
| `pipeline_prep_arm_hand_assets` | Mode B / 4A | 通用手臂分段（圆弧肩球、肘节点、按需三明治袖口）与三视角手掌裁切生成 |
| `pipeline_rig_articulated_arms` | Mode B / 4B | 按风险配置构建全关节手臂、统一 `PalmFlip` 感知手腕、`SIGNAL LOST` 门控与三视角十指绑定 |
| `auto_vtb_save_project_gui` | Mode A/B | 通过 `Ctrl+Shift+S` 保存便携 `.psd2live` 工程 |
| `auto_vtb_export_gui` | Mode A/B | 通过 `Ctrl+Shift+G` 导出 Cubism 5 文件到目标目录 |
| `pipeline_rename_validate` | 阶段 5 | 标准化英文重命名、重写 JSON 引用并校验 0 残留与 4K RGBA 贴图集 |
| `pipeline_generate_vts_icon` | 阶段 6 | 生成 `512×512` `icon.png` 并自动写入 `<模型名>.vtube.json` |
| `pipeline_vts_live_calibrate` | Mode B / 7B | 通过 VTS 公共 API（`ws://127.0.0.1:8001`）实时录窗校准左右高度差、外摆与正反手阈值 |
| `pipeline_inject_vts_hand_tracking` | Mode B / 7B | 注入 VTS 摄像头主配（`vts-webcam`）或手机 App 备用（`mph-android`）手追配置 |
| `pipeline_archive_project` | 阶段 7 | 归档 `_3x_HD.psd`、`.cmo3`、`.psd2live.json`、单层 PNG 与修复脚本 |

---

## 📁 仓库目录结构

```text
live2d-auto-pipeline/
├── README.md                                  # 英文文档（默认）
├── README.zh-CN.md                            # 简体中文文档
├── README.ja.md                               # 日文文档
├── SKILL.md                                   # 三模式 Agent Skill 核心规范
├── LICENSE                                    # MIT 开源协议
├── mcp_config.example.json                    # MCP 配置示例
├── assets/                                    # 项目图标、页眉、流程图与动作测试图
├── references/
│   ├── layer_qa_checklist.md                  # 阶段 3：3× 高清图层质检与修复清单
│   └── psd2live_rig_playbook.md               # 阶段 4：Mode A/B 绑骨、风险路由与 QA 手册
├── resources/
│   └── .gitkeep                               # 放置 RealESRGAN_x4plus_anime_6B.pth（自动下载）
└── scripts/
    ├── live2d_pipeline_mcp.py                 # 零依赖 Stdio MCP 服务器（20 个工具）
    ├── psd2live_mcp_client.py                 # Auto_Vtb psd2live Streamable HTTP 客户端
    ├── workspace_discovery.py                 # 跨用户环境与 PSD2Live 工程安装根目录自动发现
    ├── step1_seethrough_split.py              # 阶段 1：see-through 拆层封装
    ├── step2_psd_superres_3x.py               # 阶段 2：GPU RealESRGAN 3× 锁色超分
    ├── step3b_detect_rig_risks.py             # 阶段 3B（Mode B）：干涉风险部件自动识别
    ├── step4_auto_vtb_bridge.py               # 阶段 4 与 7：Auto_Vtb CLI/GUI/UIA 桥接、防 C 盘膨胀与归档
    ├── step4a_prep_arm_hand_assets.py         # 阶段 4A（Mode B）：通用手臂分段与三视角手掌构建
    ├── step4b_articulated_arms_hands.py       # 阶段 4B（Mode B）：风险驱动全关节手臂与十指绑定
    ├── step5_rename_cubism_model.py           # 阶段 5：Cubism 5 重命名与完整性校验
    ├── step6_generate_vts_icon.py             # 阶段 6：VTube Studio 图标与 .vtube.json 生成
    ├── step7_vts_hand_tracking.py             # 阶段 7B（Mode B）：VTS 摄像头/手机手追注入
    └── step7b_vts_live_calibrate.py           # 阶段 7B（Mode B）：VTS WebSocket 实时摄像头校准
```

---

## 🙏 致谢与开源协议

| 项目名称 | 在流程中的作用 | 原项目协议 |
| :--- | :--- | :---: |
| **[Auto_Vtb_beta（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta)**（`@lTwTlol`） | 桌面端 Live2D 自动绑骨、Cubism 5 导出与本地 MCP 运行时 | `GPL-3.0` |
| **[psd2live](https://github.com/tsunehimatoi/psd2live)**（`@tsunehimatoi`） | Auto_Vtb 母项目——自动化 PSD 转 Live2D 引擎 | `GPL-3.0` |
| **[see-through](https://github.com/shitagaki-lab/see-through)**（`shitagaki-lab`） | 单图动漫角色自动拆层（SIGGRAPH 2026） | `Apache-2.0` |
| **[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)**（`@xinntao`） | `RealESRGAN_x4plus_anime_6B` 动漫超分辨率模型 | `BSD-3-Clause` |

本仓库内的 Skill 指令文档、手册、MCP 桥接器及脚本采用 **[MIT License](./LICENSE)** 开源；上述上游程序与权重未打包在内，请遵守各自原有协议。
