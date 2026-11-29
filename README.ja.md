<p align="center">
  <a href="./README.md">English</a> | <a href="./README.zh-CN.md">简体中文</a> | <b>日本語</b>
</p>

# Live2D Auto Pipeline（Agent Skill + MCP サーバー）

> **正面立ち絵 1 枚から、VTube Studio ですぐに使える 3× 高解像度（`3840×3840` / 単一 `4096×4096` アトラス）Live2D Cubism 5 モデルを全自動生成（アイコン自動紐付け・編集用プロジェクト保存対応）**

---

## ✨ 主な特徴

- **7 フェーズの一気通貫オートメーション**：
  1. **Phase 1 — AI 自動パーツ分け**：[`see-through`](https://github.com/shitagaki-lab/see-through)（LayerDiff3D + Marigold 深度推定）を用いて、1 枚の正面立ち絵から左右分離済みの `1280×1280` レイヤー PSD を生成します。
  2. **Phase 2 — パーツ分け直後の GPU 3× 高解像度化＆色味ロック**：`RealESRGAN_x4plus_anime_6B` を各レイヤーに独立適用し、透過エッジの色滲み防止・RGB/Alpha デュアル 4×→3× 超解像・低周波色ロックにより、加筆やリギングの**前**に `3840×3840` 高精細 PSD を構築します。
  3. **Phase 3 — 3× 高解像度レイヤー品質チェック＆修正**：[layer_qa_checklist.md](./references/layer_qa_checklist.md) に基づき、欠落した靴パーツの復元、下向き視線で白目が出る平らな瞳の補正、重なり順の修正、不要な幻覚耳の除去、帽子・マントの分離、3× 開口口パーツの作成、腰の隙間対策を行います。
  4. **Phase 4 — デュアルモード Auto_Vtb 自動リギング＆書き出し**：
     - **Mode A（GUI 不要・ヘッドレス全自動）**：Auto_Vtb 公式 JVM CLI（`--atlas 4096`）をバックグラウンド実行し、ウィンドウを開かずに 5〜10 秒で全 18 個の Cubism 5 ファイルを出力します。
     - **Mode B（Studio MCP 詳細調整）**：[`Auto_Vtb_beta`（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta) / [`psd2live`](https://github.com/tsunehimatoi/psd2live) 内蔵の 43 個の MCP ツールと [psd2live_rig_playbook.md](./references/psd2live_rig_playbook.md) を連携し、胸揺れの局所分離（`DeformBustChest`＋ピクセル差分ヒートマップ検証）、帽子の 3D 追従、ヘアピン物理連動、スカート・小物の物理カーブ最適化、口輪郭の透明度調整を行います。
  5. **Phase 5 — リネーム統一＆整合性検証**：モデル一式および `4096×4096` テクスチャフォルダの命名を統一し、全 JSON 内の参照パスを書き換えて残留参照 0 件・4K RGBA アトラスを検証します。
  6. **Phase 6 — VTube Studio 用 `512×512` アイコン生成＆`.vtube.json` 自動設定**：角丸マスクに最適化された `icon.png` を生成し、`<モデル名>.vtube.json`（`FileReferences.Icon = "icon.png"` および標準 15 項目のトラッキング設定）を**自動出力**します。初回読み込み時から `No Icon` にならず自動でアイコンが表示されます。
  7. **Phase 7 — 編集用プロジェクトファイルの自動アーカイブ**：修正済み `3× HD PSD`、`.cmo3`、`.psd2live.json`（および任意の `.psd2live`）、3× 個別レイヤー PNG、修正スクリプトを `<キャラクターフォルダ>/project/` に保存し、後から Photoshop・CLIP STUDIO PAINT・Auto_Vtb・Live2D Cubism Editor で再編集できるようにします。
- **外部依存ゼロのコンパニオン MCP サーバー（`live2d-pipeline`）**：Python 標準ライブラリのみで実装された Stdio MCP サーバーとして、Antigravity・Claude Code・Cursor・Codex などの AI ホストへ **11 個のワークフローツール**を提供します。

---

## 🗺️ パイプライン構成

```text
[正面キャラクター立ち絵（PNG/JPG）]
   │
   ▼  Phase 1: see-through レイヤー分割（1280×1280 レイヤー PSD）
   │           MCP: pipeline_split_seethrough    | scripts/step1_seethrough_split.py
   ▼  Phase 2: GPU RealESRGAN 3× 超解像＆色味ロック（3840×3840 HD PSD）
   │           MCP: pipeline_superres_3x         | scripts/step2_psd_superres_3x.py
   ▼  Phase 3: 3× 高解像度レイヤー検品・加筆修正
   │           references/layer_qa_checklist.md
   ▼  Phase 4: Auto_Vtb リギング＆Cubism 5 書き出し
   │           ├─ Mode A（ヘッドレス）: MCP auto_vtb_headless_export
   │           └─ Mode B（Studio MCP）: MCP auto_vtb_open_psd -> psd2live MCP
   │              + pipeline_rig_polish_standard -> auto_vtb_export_gui
   ▼  Phase 5: モデル名正規化＆JSON / 4K アトラス整合性チェック
   │           MCP: pipeline_rename_validate     | scripts/step5_rename_cubism_model.py
   ▼  Phase 6: 512×512 VTube Studio アイコン生成＆.vtube.json 自動紐付け
   │           MCP: pipeline_generate_vts_icon   | scripts/step6_generate_vts_icon.py
   ▼  Phase 7: 編集用プロジェクトアーカイブ（<キャラクターフォルダ>/project/）
               MCP: pipeline_archive_project     | scripts/step4_auto_vtb_bridge.py archive-project
```

---

## 📦 動作環境とセットアップ

### 1. 必要な外部プロジェクト
本リポジトリにはオーケストレーション用 Agent Skill、検品ガイド、補助スクリプト、およびコンパニオン MCP サーバーのみが含まれます。事前に以下のプロジェクトをローカルへ導入してください。

1. **[see-through](https://github.com/shitagaki-lab/see-through)**：CUDA 対応 Python 仮想環境、`seethroughv0.0.2_layerdiff3d` / `seethroughv0.0.1_marigold` のローカル重み、および `torch`（CUDA）・`pillow`・`opencv-python`・`numpy`・`psd-tools`。
2. **[Auto_Vtb_beta（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta)**：親プロジェクト **[psd2live](https://github.com/tsunehimatoi/psd2live)** に基づくデスクトップ版（動作確認済みバージョン：**Auto_Vtb 2.4 beta**）。
3. **Java 21+**：Mode A のヘッドレス書き出し（`io.github.psd2live.MainKt`）で使用します。
4. **RealESRGAN Anime 6B モデル重み**：
   - `step2_psd_superres_3x.py` の初回実行時、ローカルに重みファイルがない場合は公式リリースから `resources/RealESRGAN_x4plus_anime_6B.pth` を自動ダウンロードします。
   - 手動配置する場合は [`RealESRGAN_x4plus_anime_6B.pth`](https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth) を `resources/` フォルダへ配置してください。

### 2. Agent Skill としてのインストール
お使いのエージェントの Skills ディレクトリ（例：`~/.gemini/config/skills/live2d-auto-pipeline`）にクローンします。

```bash
git clone https://github.com/CirnoOwO/live2d-auto-pipeline.git
```

### 3. MCP サーバーの設定
[mcp_config.example.json](./mcp_config.example.json) を参考に、`live2d-pipeline` と Auto_Vtb 内蔵の `psd2live` を MCP 設定ファイル（例：`~/.gemini/config/mcp_config.json`）へ追加します。

```json
{
  "mcpServers": {
    "psd2live": {
      "url": "http://127.0.0.1:23871/mcp",
      "headers": {
        "Authorization": "Bearer <AUTO_VTB_MCP_TOKEN>"
      }
    },
    "live2d-pipeline": {
      "command": "<SEETHROUGH仮想環境パス>\\Scripts\\python.exe",
      "args": [
        "<本リポジトリのパス>\\scripts\\live2d_pipeline_mcp.py"
      ],
      "env": {
        "SEETHROUGH_DIR": "<SEETHROUGHリポジトリのパス>",
        "AUTO_VTB_DIR": "<AUTO_VTB_2.4_BETAのパス>"
      }
    }
  }
}
```

### 4. 環境変数一覧

| 環境変数 | 説明 | デフォルト値 |
| :--- | :--- | :--- |
| `SEETHROUGH_DIR` | ローカル `see-through` リポジトリのパス | `E:\live2d\see-through` |
| `AUTO_VTB_DIR` | ローカル `Auto_Vtb` フォルダ（`Auto_Vtb.exe` と `app/` を含む） | `E:\live2d\Auto_Vtb_2.4_beta` |
| `REALESRGAN_WEIGHTS` | `RealESRGAN_x4plus_anime_6B.pth` のファイルパス | `<repo>/resources/RealESRGAN_x4plus_anime_6B.pth` |
| `LIVE2D_PYTHON` | サブプロセス実行に使用する Python 実行ファイル | 現在の `sys.executable` |
| `PSD2LIVE_MCP_CONFIG` | `psd2live` 認証情報を含む `mcp_config.json` のパス | `~/.gemini/config/mcp_config.json` |
| `PSD2LIVE_MCP_URL` / `PSD2LIVE_MCP_TOKEN` | 任意：Auto_Vtb `psd2live` MCP の URL・トークンを直接上書き | `PSD2LIVE_MCP_CONFIG` から読み込み |

---

## 🛠️ `live2d-pipeline` MCP ツール一覧（全 11 種）

| ツール名 | フェーズ | 機能概要 |
| :--- | :---: | :--- |
| `pipeline_split_seethrough` | Phase 1 | `see-through`（LayerDiff3D + Marigold）で 1 枚の立ち絵を 1× レイヤー PSD に分割 |
| `pipeline_superres_3x` | Phase 2 | GPU RealESRGAN による 3× 超解像（`1280 → 3840`）・エッジ滲み防止・色味ロック |
| `auto_vtb_headless_export` | Phase 4A | **GUI なし**で Auto_Vtb 公式 CLI を実行し Cubism 5 モデル（`4096×4096`）を書き出し |
| `auto_vtb_launch` | Phase 4B | `Auto_Vtb.exe` を自動起動し、ポート `23871` の `psd2live` MCP 応答を待機 |
| `auto_vtb_open_psd` | Phase 4B | Auto_Vtb をフォーカスし `Ctrl+Shift+O` で PSD を開いて自動リギング完了まで待機 |
| `pipeline_rig_polish_standard` | Phase 4B | 標準 MCP 仕上げ（胸揺れ局所分離・単調スカート物理・口輪郭の透明度調整）を一括実行 |
| `auto_vtb_save_project_gui` | Phase 4B/7 | `Ctrl+Shift+S` でポータブルな `.psd2live` プロジェクトファイルを保存 |
| `auto_vtb_export_gui` | Phase 4B | `Ctrl+Shift+G` で指定フォルダへ Cubism モデルを書き出し完了まで待機 |
| `pipeline_rename_validate` | Phase 5 | ファイル名・JSON 参照を統一リネームし、残留参照 0 件と 4K RGBA アトラスを検証 |
| `pipeline_generate_vts_icon` | Phase 6 | `512×512` の `icon.png` を生成し、`<モデル名>.vtube.json` に自動登録 |
| `pipeline_archive_project` | Phase 7 | `_3x_HD.psd`、`.cmo3`、`.psd2live.json`、修正済み PNG レイヤーとスクリプトを保存 |

---

## 📁 リポジトリ構成

```text
live2d-auto-pipeline/
├── README.md                            # 英語ドキュメント（デフォルト）
├── README.zh-CN.md                      # 簡体字中国語ドキュメント
├── README.ja.md                         # 日本語ドキュメント
├── SKILL.md                             # Agent Skill 仕様書（Phase 1〜7）
├── LICENSE                              # MIT ライセンス（本リポジトリのスクリプト・文書）
├── mcp_config.example.json              # MCP 設定サンプル
├── references/
│   ├── layer_qa_checklist.md            # Phase 3: 3× 高解像度レイヤー検品・修正チェックリスト
│   └── psd2live_rig_playbook.md         # Phase 4: psd2live MCP リギング・物理調整ガイド
├── resources/
│   └── .gitkeep                         # RealESRGAN_x4plus_anime_6B.pth 配置先（自動取得対応）
└── scripts/
    ├── live2d_pipeline_mcp.py           # 依存ゼロ Stdio MCP サーバー（11 ツール）
    ├── psd2live_mcp_client.py           # Auto_Vtb psd2live Streamable HTTP クライアント
    ├── step1_seethrough_split.py        # Phase 1: see-through 分割ラッパー
    ├── step2_psd_superres_3x.py         # Phase 2: GPU RealESRGAN 3× 色ロック超解像
    ├── step4_auto_vtb_bridge.py         # Phase 4 & 7: Auto_Vtb CLI/GUI ブリッジ＆アーカイブ
    ├── step5_rename_cubism_model.py     # Phase 5: Cubism 5 リネーム＆整合性チェッカー
    └── step6_generate_vts_icon.py       # Phase 6: VTube Studio アイコン＆.vtube.json 生成
```

---

## 🙏 謝辞・利用しているオープンソースプロジェクト

本スキルは以下の素晴らしいオープンソースプロジェクトを組み合わせて動作します。各リポジトリへのスターや各ライセンスの遵守をお願いいたします。

| プロジェクト | パイプラインでの役割 | ライセンス |
| :--- | :--- | :---: |
| **[Auto_Vtb_beta（2.4 beta 版）](https://github.com/lTwTlol/Auto_Vtb_beta)** by `@lTwTlol` | デスクトップ版 Live2D 自動リギング・Cubism 5 出力・ローカル MCP ランタイム（**2.4 beta** で検証済み） | `GPL-3.0` |
| **[psd2live](https://github.com/tsunehimatoi/psd2live)** by `@tsunehimatoi` | Auto_Vtb の親プロジェクト — PSD から Live2D メッシュ・デフォーマ・物理・モーションを自動生成 | `GPL-3.0` |
| **[see-through](https://github.com/shitagaki-lab/see-through)** by `shitagaki-lab` | 1 枚のイラストからのアニメキャラクターレイヤー分解（LayerDiff3D + Marigold、SIGGRAPH 2026） | `Apache-2.0` |
| **[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)** by `@xinntao` | `RealESRGAN_x4plus_anime_6B` アニメ向け超解像モデル | `BSD-3-Clause` |

## 📄 ライセンス

本リポジトリに含まれる Skill 定義、チェックリスト、MCP ブリッジおよび連携スクリプトは **[MIT License](./LICENSE)** の下で公開されています。  
各上流ツールおよびモデル重み（`Auto_Vtb_beta`、`psd2live`、`see-through`、`Real-ESRGAN`）は本リポジトリには同梱されておらず、それぞれの原ライセンス（`GPL-3.0`、`Apache-2.0`、`BSD-3-Clause`）に従います。
