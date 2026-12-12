<h1 align="center">
  <img src="./assets/banner.jpg" width="100%" alt="Live2D Auto Pipeline · Agent Skill + MCP">
</h1>

<p align="center">
  <a href="./README.md">English</a> | <a href="./README.zh-CN.md">简体中文</a> | <b>日本語</b>
</p>

<p align="center"><strong>Live2D Auto Pipeline v2.0</strong> · 正面イラスト 1 枚から、VTube Studio で使える Live2D Cubism 5 モデルを作成できます。パーツ分けと修正を終えた PSD を使って、自分でリギングすることもできます。</p>

<p align="center"><a href="#setup">セットアップ</a> &nbsp; · &nbsp; <a href="#preview">動作例</a> &nbsp; · &nbsp; <a href="#tools">MCP ツール</a> &nbsp; · &nbsp; <a href="./SKILL.md">スキル仕様</a></p>

## モードの選び方

![全モードでパーツ分け、3 倍への拡大、レイヤーの確認と修正を行います。A と B はモデルを書き出し、C は Auto_Vtb で PSD を開きます。](./assets/workflow-ja.png)

- **A · 標準（推奨）**　顔や体の動きに加え、髪や衣装の物理演算にも対応します。CLI で素早く書き出すか、GUI で細部を調整できます。
- **B · ハンドトラッキング（実験版）**　腕と両手の指を動かしたい場合に選びます。処理時間とトークン消費が増えるため、書き出し前に各ポーズを目視で確認してください。
- **C · 手動リギング**　修正済みの 3840 × 3840 のレイヤー付き PSD を Auto_Vtb で開きます。手動で書き出した後も、検証、アイコン生成、プロジェクトの保存を実行できます。

<details>
<summary>パーツ分け・リギング・書き出しの設定</summary>

- **共通の高精細前処理（Phase 1〜3）**：
  1. **Phase 1 — AI 自動パーツ分け**：[`see-through`](https://github.com/shitagaki-lab/see-through)（LayerDiff3D + Marigold）で左右分離済みの `1280×1280` レイヤー PSD を生成。
  2. **Phase 2 — パーツ分け直後の GPU 3× 色ロック超解像**：`RealESRGAN_x4plus_anime_6B` をレイヤー単位で適用し、加筆やリギングの前に `3840×3840` HD PSD を構築。
  3. **Phase 3 — 3× HD レイヤー検品＆修正**：[layer_qa_checklist.md](./references/layer_qa_checklist.md) に沿って靴・瞳ドーム・重なり順・3× 開口口・腰隙間を整備。
- **Mode B 干渉リスクパーツ自動検出（`step3b_detect_rig_risks.py`）**：
  - 腕リギング前に 3× HD PSD を自動スキャンし、`rig_risk_profile.json` を出力して必要な補正だけをオンにします：
    - **大きな帽子（`has_wide_hat`）**：`DeformHatFollow` 3D 追従を有効化し、前腕と手を最前面へ配置してつば貫通を防止。
    - **マント・ケープ（`has_cape_or_cloak`）**：**キャラクターごとのベスト安全境界を自動計測（ハードコード撤廃）**し、`topwear` と `cloak-back` の同期 `0.84×` 持ち上げ連動を生成。
    - **ゆったり袖・フリル袖口（`has_puffy_sleeve_or_cuff`）**：延長ラウンド肩球（挙上時の肩分離防止）＋円形肘ノード＋**3 層サンドイッチ袖口分割**（広いフリルを手の後ろ、細いリボン前縁のみ手首前へ）。細袖・ノースリーブは分割せずそのまま自然に構築。
    - **腰の剛体小物・バッグ・杖（`has_rigid_side_props`）**：除外バウンディングボックスを自動抽出し、マント連動時のゴースト二重映りを防止。
  - **統一 `PalmFlip` 連動手首＆`SIGNAL LOST` ゲート**：前腕を完全分離（手首回転時の前腕変形 `0.0000` MAD）しつつ、VTS の手の甲視点におけるローカル Z 軸符号反転を自動補正（手の甲サムズアップ 👍 の正立と自然な内外傾きを実現、90° 折れを完全防止）。`HandPositionX` で肘を滑らかに外振り制御し、認識ロスト時（`ParamHandL/RFound = 0`）も綺麗な 5 本指パーへ自動復帰。
- **外部依存ゼロの MCP サーバー（`live2d-pipeline` v2.0）**：Python 標準ライブラリのみで **20 個のワークフローツール**（環境自動検出・C ドライブ肥大化防止・UIA `project_open`/`project_export` 含む）を提供。

</details>

<details>
<summary>モード別の MCP 呼び出し順</summary>

```text
[正面キャラクター立ち絵（PNG/JPG）]
   │
   ▼  Phase 1: see-through レイヤー分割（1280×1280 PSD）               [A / B / C 共通]
   ▼  Phase 2: GPU RealESRGAN 3× 超解像＆色味ロック（3840×3840 HD PSD） [A / B / C 共通]
   ▼  Phase 3: 3× 高解像度レイヤー検品・加筆修正                        [A / B / C 共通]
   │
   ├──► Mode C（前処理のみ＋GUI 引き継ぎ）:
   │       auto_vtb_open_psd(3x_HD.psd) -> Auto_Vtb GUI をユーザーへ引き渡し（制限時は Ctrl+O）
   │
   ├──► Mode A（軽量版・推奨 — 高速・低トークン消費）:
   │       ├─ ヘッドレス CLI: auto_vtb_headless_export（--atlas 4096）
   │       └─ Studio MCP    : project_open -> pipeline_rig_polish_standard -> project_export
   │       -> Phase 5（リネーム検証）-> Phase 6（VTS アイコン）-> Phase 7（プロジェクト保存）
   │
   └──► Mode B（ラボ実験版 — 安定性非保証・処理時間＆トークン消費増）:
           Phase 3B: pipeline_detect_rig_risks -> rig_risk_profile.json
           Phase 4A: pipeline_prep_arm_hand_assets（肩球/肘ノード/条件付き袖口分割/3 視点手パーツ）
           Phase 4B: pipeline_rig_articulated_arms(--risk-profile) -> 6 項目目視 QA -> project_export
           Phase 5〜7 + pipeline_vts_live_calibrate（任意）+ pipeline_inject_vts_hand_tracking
```

</details>

<a id="preview"></a>

## Mode B の動作例

![星見秋乃の動作テスト。頬に添えた手を外側へ伸ばす動きと、追跡が途切れたときの姿勢など全 8 例](./assets/arm-poses.jpg)

上段の最初の 3 コマでは、秋乃が右手を頬から離すにつれて肘が伸びていきます。右下は追跡が途切れた場面で、両腕が下がり、指が自然に開きます。

<details>
<summary>手首の傾きとサムズアップのテストを見る</summary>

![手の甲をカメラに向けた状態での手首の傾き、肘の曲げ伸ばし、サムズアップの例](./assets/wrist-poses.jpg)

上段では手首の傾きと肘の曲がり方を、下段では手の甲をカメラに向けても左右の親指が上を向くかを確認しています。

</details>

<a id="setup"></a>

## 📦 セットアップ & 環境変数

1. 必要な外部環境：**[see-through](https://github.com/shitagaki-lab/see-through)**（CUDA Python venv + `scipy`/`psd-tools`）、**[Auto_Vtb_beta（2.4 beta）](https://github.com/lTwTlol/Auto_Vtb_beta)**（親プロジェクト **[psd2live](https://github.com/tsunehimatoi/psd2live)**）、**Java 21+**、`RealESRGAN_x4plus_anime_6B.pth`（初回自動取得）。
2. クローンと MCP 登録（[mcp_config.example.json](./mcp_config.example.json) 参照）：
   ```bash
   git clone https://github.com/CirnoOwO/live2d-auto-pipeline.git
   ```

3. **統一インストールルート管理（C ドライブ肥大化ゼロ）**：PSD2Live の `agent-workspaces/`・`tmp/`・`vts_auth_token.txt` は `<WORKSPACE_ROOT>\PSD2Live\` に統一され、`Auto_Vtb.cfg` へ相対パス `-Dpsd2live.agent.store` / `-Djava.io.tmpdir` が自動設定されます。

| 環境変数 | 説明 | デフォルト値 |
| :--- | :--- | :--- |
| `LIVE2D_WORKSPACE` | ユーザーの Live2D 導入ルート | `workspace_discovery.py` で自動検出 |
| `PSD2LIVE_DATA_DIR` | PSD2Live ワークスペース＆トークン保存先 | `<WORKSPACE_ROOT>\PSD2Live` |
| `SEETHROUGH_DIR` | ローカル `see-through` パス | 自動検出（`<WORKSPACE_ROOT>\see-through`） |
| `AUTO_VTB_DIR` | ローカル `Auto_Vtb` フォルダ | 自動検出（`<WORKSPACE_ROOT>\Auto_Vtb*`） |
| `LIVE2D_PROJECT_ROOT` | キャラクタープロジェクトルート | 自動検出（`<WORKSPACE_ROOT>\Project`） |
| `VTS_MODELS_DIR` | VTube Studio `StreamingAssets/Live2DModels` | Steam `libraryfolders.vdf` から自動検出 |
| `REALESRGAN_WEIGHTS` | `RealESRGAN_x4plus_anime_6B.pth` パス | `<repo>/resources/RealESRGAN_x4plus_anime_6B.pth` |
| `LIVE2D_PYTHON` | サブプロセス用 Python | 自動検出 CUDA venv または `sys.executable` |
| `PSD2LIVE_MCP_CONFIG` | `psd2live` 認証を含む `mcp_config.json` | `~/.gemini/config/mcp_config.json` |
| `PSD2LIVE_MCP_URL` / `PSD2LIVE_MCP_TOKEN` | 任意：URL / Token 直接上書き | `PSD2LIVE_MCP_CONFIG` から読み込み |

---

<a id="tools"></a>

## 🛠️ `live2d-pipeline` MCP ツール一覧（全 20 種）

| ツール名 | モード / 段階 | 機能概要 |
| :--- | :---: | :--- |
| `pipeline_discover_environment` | 環境検出 | ローカルの `Auto_Vtb`・`see-through`・CUDA venv・`PSD2Live`・VTS フォルダを自動検出 |
| `pipeline_cleanup_auto_vtb_temp` | 保守管理 | `C:` や `.auto_vtb_tmp` / `PSD2Live/tmp` の残留キャッシュを安全削除し使用量を報告 |
| `project_open` | Mode A/B/C | Windows UIA で `.psd2live` / `.psd` を開き、データドライブ一時ディレクトリ隔離を適用 |
| `project_export` | Mode A/B | Windows UIA（`Ctrl+Shift+G`）で Cubism 5 モデルを書き出し `.moc3` 完了を待機 |
| `pipeline_split_seethrough` | 共通 1 | `see-through` で立ち絵を 1× レイヤー PSD に分割 |
| `pipeline_superres_3x` | 共通 2 | GPU RealESRGAN 3× 色ロック超解像（`1280 → 3840`） |
| `pipeline_detect_rig_risks` | Mode B / 3B | 帽子・マント・ゆったり袖/袖口・腰小物・バッジを自動検出し `rig_risk_profile.json` を出力 |
| `auto_vtb_headless_export` | Mode A / 4A | **GUI なし**で Auto_Vtb CLI 書き出し（`4096×4096`） |
| `auto_vtb_launch` | Mode A/B/C | `Auto_Vtb.cfg` の保存先を固定した上で `Auto_Vtb.exe` を起動し `23871` 番ポートを待機 |
| `auto_vtb_open_psd` | Mode A/B/C | Auto_Vtb で 3× HD PSD を読み込み（Mode C はこのまま GUI をユーザーへ引き渡し） |
| `pipeline_rig_polish_standard` | Mode A/B | 標準 MCP 仕上げ（胸揺れ局所分離・単調スカート物理・口輪郭透明度） |
| `pipeline_prep_arm_hand_assets` | Mode B / 4A | 汎用腕分割（肩球・肘ノード・条件付き袖口サンドイッチ）＆ 3 視点手パーツ生成 |
| `pipeline_rig_articulated_arms` | Mode B / 4B | リスクプロファイル連動の多関節腕・統一 `PalmFlip` 連動手首・`SIGNAL LOST` ゲート・10 本指リギング |
| `auto_vtb_save_project_gui` | Mode A/B | `Ctrl+Shift+S` で `.psd2live` プロジェクトを保存 |
| `auto_vtb_export_gui` | Mode A/B | `Ctrl+Shift+G` で Cubism 5 モデルを書き出し |
| `pipeline_rename_validate` | Phase 5 | 統一リネーム・JSON 参照書き換え・残留 0 件＆4K RGBA アトラス検証 |
| `pipeline_generate_vts_icon` | Phase 6 | `512×512` `icon.png` 生成＆`.vtube.json` 自動登録 |
| `pipeline_vts_live_calibrate` | Mode B / 7B | VTS Public API（`ws://127.0.0.1:8001`）で左右高さ差・外振り・正反手 `AngleX` をライブ計測 |
| `pipeline_inject_vts_hand_tracking` | Mode B / 7B | `vts-webcam`（主）または `mph-android`（予備）のハンドトラッキング設定を注入 |
| `pipeline_archive_project` | Phase 7 | `_3x_HD.psd`・`.cmo3`・`.psd2live.json`・修正済み PNG・スクリプトをアーカイブ |

---

## 📁 リポジトリ構成

```text
live2d-auto-pipeline/
├── README.md                                  # 英語ドキュメント（デフォルト）
├── README.zh-CN.md                            # 簡体字中国語ドキュメント
├── README.ja.md                               # 日本語ドキュメント
├── SKILL.md                                   # 3 モード Agent Skill 仕様書
├── LICENSE                                    # MIT ライセンス
├── mcp_config.example.json                    # MCP 設定サンプル
├── assets/                                    # アイコン、バナー、工程図、動作テスト画像
├── references/
│   ├── layer_qa_checklist.md                  # Phase 3: 3× HD レイヤー検品・修正ガイド
│   └── psd2live_rig_playbook.md               # Phase 4: Mode A/B リギング・リスク分岐・QA 手順書
├── resources/
│   └── .gitkeep                               # RealESRGAN_x4plus_anime_6B.pth（自動取得）
└── scripts/
    ├── live2d_pipeline_mcp.py                 # 依存ゼロ Stdio MCP サーバー（20 ツール）
    ├── psd2live_mcp_client.py                 # Auto_Vtb psd2live HTTP クライアント
    ├── workspace_discovery.py                 # 環境・PSD2Live ルート自動検出モジュール
    ├── step1_seethrough_split.py              # Phase 1: see-through 分割ラッパー
    ├── step2_psd_superres_3x.py               # Phase 2: GPU RealESRGAN 3× 色ロック超解像
    ├── step3b_detect_rig_risks.py             # Phase 3B（Mode B）: 干渉リスク自動検出
    ├── step4_auto_vtb_bridge.py               # Phase 4 & 7: Auto_Vtb CLI/GUI/UIA ブリッジ＆アーカイブ
    ├── step4a_prep_arm_hand_assets.py         # Phase 4A（Mode B）: 汎用腕・3 視点手パーツ生成
    ├── step4b_articulated_arms_hands.py       # Phase 4B（Mode B）: リスク連動多関節腕＆10 本指リギング
    ├── step5_rename_cubism_model.py           # Phase 5: Cubism 5 リネーム＆整合性チェッカー
    ├── step6_generate_vts_icon.py             # Phase 6: VTube Studio アイコン＆.vtube.json 生成
    ├── step7_vts_hand_tracking.py             # Phase 7B（Mode B）: VTS カメラ/Android ハンド追従注入
    └── step7b_vts_live_calibrate.py           # Phase 7B（Mode B）: VTS WebSocket ライブキャリブレーション
```

---

## 🙏 謝辞＆ライセンス

| プロジェクト | パイプラインでの役割 | ライセンス |
| :--- | :--- | :---: |
| **[Auto_Vtb_beta（2.4 beta）](https://github.com/lTwTlol/Auto_Vtb_beta)** (`@lTwTlol`) | Live2D 自動リギング・Cubism 5 出力・ローカル MCP ランタイム | `GPL-3.0` |
| **[psd2live](https://github.com/tsunehimatoi/psd2live)** (`@tsunehimatoi`) | Auto_Vtb の親プロジェクト — 自動 PSD→Live2D エンジン | `GPL-3.0` |
| **[see-through](https://github.com/shitagaki-lab/see-through)** (`shitagaki-lab`) | 立ち絵 1 枚からのアニメレイヤー分解（SIGGRAPH 2026） | `Apache-2.0` |
| **[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)** (`@xinntao`) | `RealESRGAN_x4plus_anime_6B` 超解像モデル | `BSD-3-Clause` |

本リポジトリの Skill 仕様・ガイド・MCP サーバー・スクリプトは **[MIT License](./LICENSE)** で提供されます。上流ツールおよび重みファイルは同梱されず、それぞれのライセンスに従います。
