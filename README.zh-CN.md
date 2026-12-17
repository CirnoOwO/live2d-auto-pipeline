<h1 align="center">
  <img src="./assets/banner.jpg" width="100%" alt="Live2D Auto Pipeline · Agent Skill + MCP">
</h1>

<p align="center">
  <a href="./README.md">English</a> | <b>简体中文</b> | <a href="./README.ja.md">日本語</a>
</p>

<p align="center"><strong>Live2D Auto Pipeline v2.3</strong> · 从一张正面立绘出发，按需安装本地模块：支持本地 <code>see-through</code> 或免本地拆图/超分的 Nano Banana 高清拆图直导 Auto_Vtb，内置可选 9 套眨眼零穿模二次元定制表情包与 <code>.psd2live</code> 48× 无损防 OOM 压缩。</p>

<p align="center"><a href="#setup">安装配置</a> &nbsp; · &nbsp; <a href="#preview">动作预览</a> &nbsp; · &nbsp; <a href="#tools">MCP 工具</a> &nbsp; · &nbsp; <a href="./SKILL.md">技能说明</a></p>

## 选一条适合你的路线

![从单张正面立绘出发，可选本地 GPU（see-through + RealESRGAN）或免本地拆图与超分的 Mode D（Nano Banana 高清拆图）生成统一 3840 × 3840 HD PSD，进入 Mode A / B / C 绑骨，并可按需附加快捷键姿态扩展。](./assets/workflow-zh-CN.png)

- **A · 标准绑定（推荐）**　日常面捕选 A，包含头身联动和头发、服装物理。可以用命令行快速导出，也可以打开图形界面精修。
- **B · 实验手追**　需要手臂和十指跟踪时选 B。绑定耗时更长，消耗更多 Token，导出前要逐一检查动作。
- **C · 手动绑定**　想自己绑模型，选 C。程序会在 Auto_Vtb 中打开修好的 3840 × 3840 分层 PSD。手动导出后仍可运行校验、生成图标和归档工程。
- **D · Nano Banana 高清生成式拆图直导**　**无需安装本地 `see-through` 拆图与 `RealESRGAN` 超分**！直接启用 Nano Banana（`image-generator`）并行生成高分辨率干净拆图，经轻量 CPU 白底去边与 ECC 对齐直接组装 `3840 × 3840` HD PSD 导入 Auto_Vtb 并衔接后续绑骨与全模型 1:1 轮廓精修；同样支持对已有 `.psd2live` 工程做热替换精修与哨兵瘦身。
- **可选扩展项（任意模式 A / B / D 按需启用）**：
  - **9 套定制二次元表情包（`Alt+1~9` / `Alt+0`）与 3D 头部立体精修（`polish-head-3d`）**：4× 超采样手绘质感贴图（星星眼 / 脸红 / 黑脸 / 含泪 / 月牙笑眼 / 汗滴 / 生气 / 蚊香 / 爱心），内置**闭眼纵向压扁防穿模**、**5 档眨眼全清零防漏原生眼**、**`DeformEyeShapeR/L` 3D 眼眶锁泪 + 笑眼贴合弧形泪膜与闭眼贴合**、**原画风 4× 耳朵重绘**、**3D 圆柱包头头发/发卡 + 中景三层立体侧发**、**前后 0 px 锁缝 3D 宽檐帽**，并按 VTube Studio 原生 `UnityRawInput.RawKey` 自动绑定双端热键。
  - **快捷键切换姿态/道具模式（如手柄模式 `Alt+G`）**：内置强制 **3× 放大五指握持解剖复核**、拇指缝封闭白底抠除与袖口三层前后拆叠。
  - **`Java heap space` 防 OOM 双保险（自动 `-Xmx` 扩容 + `pipeline_compact_psd2live`）**：启动 Auto_Vtb 时自动按宿主机内存保障 `Auto_Vtb.cfg` 的 `-Xmx` 堆下限（`8g`/`10g`/`12g`，不降级用户更高配置），并可将数千份历史快照无损收敛为单个干净根 HEAD 节点（最高 **48× 内存解压瘦身**，彻底根治 `Java heap space` 闪退与保存卡死）。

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
- **Mode D Nano Banana 高清拆图直导与商业级精修（`step4c_mode_d_studio_refinement.py`）**：
  - **免安装本地 `see-through` 与 `RealESRGAN`/CUDA**！直接启用 Nano Banana（`image-generator`）并行生成纯白底高清分层原件 → 轻量 CPU 白底联通抠图去边 + 严格 1-CC + 主立绘 ROI/参考层 ECC 对齐（`pipeline_matte_align_4k`，默认 `use_sr=false`）→ 直接组装 `3840×3840` HD PSD（`pipeline_assemble_hd_psd`）→ 一步导入 Auto_Vtb 衔接常规/手追/手动绑骨、全模型 1:1 轮廓精修、像素哨兵防漂移热替换瘦身（`pipeline_mode_d_sync_prune`）及硬件 `Ctrl+G` 导出（`auto_vtb_export_hw_gui`）。
- **可选扩展项与防 OOM 维护（任意模式 A / B / D 通用）**：手柄等快捷键姿态扩展（`pipeline_inject_toggle_mode`）、9 套眨眼防穿模二次元定制表情包（`step4d_expressions_and_compact.py` + `pipeline_inject_custom_expressions`）以及 `.psd2live` 历史无损压缩防 OOM 工具（`pipeline_compact_psd2live`）。
- **零依赖伴生 MCP 服务器（`live2d-pipeline` v2.3）**：纯 Python 标准库实现，提供 **27 个端到端 MCP 工具**（含跨用户环境自动发现、UIA `project_open`/`project_export`、Mode D 工具集、定制表情注入与 `.psd2live` 无损防 OOM 压缩）。

</details>

<details>
<summary>查看四种模式的 MCP 调用顺序</summary>

```text
[单张正面动漫立绘]
   │
   ├──► Mode D（Nano Banana 高清拆图直导 Auto_Vtb · 免装本地 see-through 与超分）：
   │       阶段 D1–D2：pipeline_discover_environment(mode="D") -> 并行 Nano Banana 拆图 -> pipeline_matte_align_4k（纯 CPU）
   │       阶段 D3   ：pipeline_assemble_hd_psd -> 直接组装 3840×3840 HD PSD + 1:1 轮廓预检
   │       阶段 D4   ：auto_vtb_open_psd 直导 Auto_Vtb -> 衔接标准(A)/手追(B)/手动(C)绑骨（及可选热替换瘦身）
   │       阶段 D5   ：auto_vtb_export_hw_gui -> 阶段 5–7
   │       [纯可选扩展（任意模式 A/B/D 按需添加）：快捷键姿态/道具模式，如手柄模式 Alt+G -> pipeline_inject_toggle_mode]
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

## 实测效果预览

### Mode D · Nano Banana 4K 拆图与全模型 1:1 轮廓精修

![星见秋乃在 Mode D 精修后的四联实拍：3840 高清全身绑定、帽檐/后发/衣领细节、抬手腋下/肘部/袖口连贯描边，以及连续平滑的大腿与裙摆轮廓](./assets/mode-d-showcase.jpg)

基于 **Mode D**（Nano Banana 高清分层 + 全模型 1:1 轮廓清理）制作：帽檐、后发发梢、领口弧线、抬手腋下与肘部袖口、大腿与裙摆边缘均保持干净连续的动漫暗色描边，无断线、杂块与穿模。

### 可选扩展 · 9 套定制二次元表情包（`Alt+1~9`）与眨眼 / 复合防穿模闭环

![Auto_Vtb 实时渲染的 9 套 4× 超采样定制二次元表情九宫格：星星眼、害羞脸红、大面积阴脸阴影、委屈含泪、弯弯月牙笑眼、动漫大汗滴、生气红井字、蚊香眼、爱心眼](./assets/expressions-addon.jpg)

一键替换 Auto_Vtb 旧预设为 9 套高质感二次元叠加表情，自动绑定主键盘 **`Alt+1`~`Alt+9`**（及 **`Alt+0`** 一键清除，可与 `Alt+G` 手柄模式自由叠加）。内置瞳孔叠层眨眼压扁隐身、月牙/蚊香 5 档眨眼全清零、大面积阴脸置刘海下方对称着色与 4D 瞳孔自动隐身，以及星心 / 笑蚊双重互斥：

![眨眼穿模与笑眼漏眼修复前后对比：闭眼穿出眼皮的爱心与星星修复为随眼睑压扁并全闭归零，旧笑眼弧度怪与眨眼漏原生眼修复为纯圆弧月牙 v2 且 5 档眨眼零漏出](./assets/blink-fix-v23.jpg)

![复合表情冲突修复前后对比：阴脸+笑眼漏黑斑、阴脸+蚊香左右明暗不对称及星心/笑蚊重叠通过对称阴脸层级、4D 瞳孔隐身与双重互斥彻底根治](./assets/composite-fix-v23.jpg)

### 3D 眼眶锁泪、原画风耳朵重绘、三层立体侧发与前后锁缝 3D 宽檐帽（`polish-head-3d`）

![泪水贴合、3D 眼眶锁泪与原画风耳朵重绘前后对比：笑眼弧形贴合泪膜、迁入 DeformEyeShapeR/L 消除低头抬头泪水漂移，以及 4× 重绘暖桃色原画线稿耳朵](./assets/tears-ears-v23.jpg)

![侧脸头发 3D 圆柱包头、中景立体侧发与锁缝 3D 魔女帽前后对比：消除侧转扁平脱头与静止发卡，补齐前/中/后三层立体侧发视差，并实现低头压檐与抬头展开星空帽底的 0 px 锁缝 3D 立体帽](./assets/head-3d-wrap-v23.jpg)

将眼眶类表情原生迁入 `DeformEyeShapeR/L`（独占空标签 `face_detail`，0 移位）彻底解决俯仰/转头泪水脱眶，配合笑眼弧形泪膜与闭眼贴合；在 `earwear` 槽原画风 4× 重绘双耳；并通过 `step4d_expressions_and_compact.py polish-head-3d` 一键完成 3D 圆柱包头头发/发卡重构、前/中/后三层立体侧发与前后 `0.000 px` 锁缝 3D 宽檐帽及帽尖物理。

### 可选扩展 · 快捷键切换五指手柄直播模式（`Alt+G`）

![常规模式、Alt+G 手柄模式与 3× 放大五指握持解剖复核三联对比图，展示双手完整自然的五指握持与透明拇指缝](./assets/gamepad-addon.jpg)

任意 Mode A / B / D 模型均可按需附加：在 VTube Studio 中按 **`Alt+G`** 丝滑切入手柄直播姿态（自动屏蔽双手追踪、保留呼吸微晃），并经 **3× 放大五指握持复核**确保双手均为自然贴合的 5 根手指与透视背心的干净拇指缝。

### Mode B · 全关节手臂与十指手追

![星见秋乃的八个绑定测试姿势，展示手臂从脸颊向外展开，以及跟踪丢失后的复位](./assets/arm-poses.jpg)

看上排前三帧，秋乃的右手从脸颊旁向外伸，手肘跟着展开。右下角模拟跟踪信号丢失，双手自然放下，五指张开。

<details>
<summary>展开查看手腕翻转、竖拇指测试与 Auto_Vtb 实时工作区截图</summary>

![手背朝向镜头时的手腕内外倾、屈肘和竖拇指姿势](./assets/wrist-poses.jpg)

上排检查手腕倾斜和屈肘，下排检查手背朝向镜头时，左右手的拇指能否保持朝上。

![Auto_Vtb 桌面工作区实时运行截图：123 个变形器、113 个图层、63 个参数与 Agent MCP 实时渲染日志](./assets/auto-vtb-studio.jpg)

**Auto_Vtb** 实时工作区总览：包含 `123` 个变形器、`113` 个图层、`63` 个参数、MCP 渲染预览日志与 Cubism 5（`moc3` / `cmo3` / `json`）一键导出面板。

</details>

<a id="setup"></a>

## 📦 环境准备与配置

### 1. 按所选模式按需安装本地模块（避免多余下载）
导入 Skill 后**先确定使用模式**，Agent 会调用 `pipeline_discover_environment(mode=<A|B|C|D>)` 仅检查并提示安装该模式真正需要的本地组件：

| 本地模块 | Mode A / B / C | Mode D（Nano Banana） |
| :--- | :---: | :---: |
| **[Auto_Vtb_beta（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta)**（基于 **[psd2live](https://github.com/tsunehimatoi/psd2live)**） | 必需 | **必需** |
| **轻量 Python 依赖**（`pillow`、`numpy`、`scipy`、`opencv-python`、`psd-tools`） | 随 `see-through` 环境安装 | **必需**（纯 CPU ~150 MB） |
| **[see-through](https://github.com/shitagaki-lab/see-through)**（CUDA PyTorch + LayerDiff3D + Marigold） | 必需 | **无需安装** |
| **`RealESRGAN_x4plus_anime_6B.pth`**（本地 3×/4× GPU 超分） | 必需 | **无需安装** *（仅手动 `--use-sr` 时可选）* |
| **Java 21+** | 仅 Mode A 无头 CLI 需要 | 可选 |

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
      "command": "<PYTHON或SEETHROUGH虚拟环境路径>\\python.exe",
      "args": ["<本仓库路径>\\scripts\\live2d_pipeline_mcp.py"],
      "env": {
        "AUTO_VTB_DIR": "<AUTO_VTB_2.4_BETA目录>",
        "SEETHROUGH_DIR": "<仅Mode_A/B/C需要，Mode_D可留空>"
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

## 🛠️ `live2d-pipeline` MCP 工具清单（共 27 个）

| 工具名称 | 模式 / 阶段 | 功能说明 |
| :--- | :---: | :--- |
| `pipeline_discover_environment` | 环境发现 | 自动发现本机 `Auto_Vtb`、Python、`PSD2Live` 工作区、VTS 目录及**按模式按需依赖检查**（`A/B/C/D`） |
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
| `pipeline_matte_align_4k` | Mode D | 纯 CPU 白底联通抠图去边 + 严格 1-CC + 主立绘 ROI/参考层 ECC 对齐（默认免本地超分，可选 `use_sr`） |
| `pipeline_assemble_hd_psd` | Mode D | 将 Nano Banana 对齐后的高清图层直接组装为 `3840×3840` Auto_Vtb HD PSD 并输出质检图 |
| `pipeline_mode_d_sync_prune` | Mode D | 清单驱动热替换图层 + 像素哨兵防漂移安全删废层 + 透明度锁定 + 逐层包围盒审计 |
| `pipeline_inject_toggle_mode` | 可选扩展 | *（任意模式 A/B/D 按需启用）* 生成并注册快捷键切换姿态表情（如手柄模式 `Alt+G`）至 `.model3.json` 与 `.vtube.json` |
| `auto_vtb_export_hw_gui` | Mode D / 导出 | Per-Monitor-V2 DPI 感知 `PrintWindow` 紫色导出按钮直击 + Win32 硬件 `Ctrl+G` 兜底（免受中文输入法吞键） |
| `pipeline_compact_psd2live` | 防 OOM 维护 | 无损压缩膨胀的 `.psd2live` 历史快照为单个干净根 HEAD 节点（最高 `48×` 解压内存瘦身，重算 SHA-256 清单并校验完整性） |
| `pipeline_inject_custom_expressions` | 可选扩展 | *（任意模式 A/B/D 按需启用）* 打包 `anime9` 9 套（或自定义 JSON）表情 `.exp3.json`、清理旧预设、校验 `.cdi3.json` 并注入 VTS `RawKey` 热键（`Alt+1~9`/`0`） |

---

## 📁 仓库目录结构

```text
live2d-auto-pipeline/
├── README.md                                  # 英文文档（默认）
├── README.zh-CN.md                            # 简体中文文档
├── README.ja.md                               # 日文文档
├── SKILL.md                                   # 四模式 Agent Skill 核心规范
├── LICENSE                                    # MIT 开源协议
├── mcp_config.example.json                    # MCP 配置示例
├── assets/                                    # 项目图标、页眉、流程图与动作测试图
├── references/
│   ├── layer_qa_checklist.md                  # 阶段 3：3× 高清图层质检与修复清单
│   ├── psd2live_rig_playbook.md               # 阶段 4：Mode A/B 绑骨、风险路由与 QA 手册
│   ├── mode_d_refinement_playbook.md          # Mode D：生成式 4K 精修、全模型轮廓审计与快捷键姿态手册
│   └── custom_expressions_playbook.md         # v2.3：9 套定制表情、眨眼防穿模规范与 .psd2live 防 OOM 手册
├── resources/
│   └── .gitkeep                               # 放置 RealESRGAN_x4plus_anime_6B.pth（自动下载）
└── scripts/
    ├── live2d_pipeline_mcp.py                 # 零依赖 Stdio MCP 服务器（27 个工具）
    ├── psd2live_mcp_client.py                 # Auto_Vtb psd2live Streamable HTTP 客户端
    ├── workspace_discovery.py                 # 跨用户环境与 PSD2Live 工程安装根目录自动发现
    ├── step1_seethrough_split.py              # 阶段 1：see-through 拆层封装
    ├── step2_psd_superres_3x.py               # 阶段 2：GPU RealESRGAN 3× 锁色超分
    ├── step3b_detect_rig_risks.py             # 阶段 3B（Mode B）：干涉风险部件自动识别
    ├── step4_auto_vtb_bridge.py               # 阶段 4 与 7：Auto_Vtb CLI/GUI/UIA 桥接、防 C 盘膨胀与归档
    ├── step4a_prep_arm_hand_assets.py         # 阶段 4A（Mode B）：通用手臂分段与三视角手掌构建
    ├── step4b_articulated_arms_hands.py       # 阶段 4B（Mode B）：风险驱动全关节手臂与十指绑定
    ├── step4c_mode_d_studio_refinement.py     # Mode D：4K 抠图对齐、姿态拆分、哨兵瘦身与热键模式注入
    ├── step4d_expressions_and_compact.py      # v2.3：.psd2live 防 OOM 压缩、眨眼/泪膜防穿模、3D 头部/发帽精修与表情注入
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
