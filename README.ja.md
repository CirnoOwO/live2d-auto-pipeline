<h1 align="center">
  <img src="./assets/banner.jpg" width="100%" alt="Live2D Auto Pipeline · Agent Skill + MCP">
</h1>

<p align="center">
  <a href="./README.md">English</a> | <a href="./README.zh-CN.md">简体中文</a> | <b>日本語</b>
</p>

<p align="center"><strong>Live2D Auto Pipeline v2.3</strong> · 正面イラスト 1 枚から、選択モードに応じたオンデマンド導入で Live2D Cubism 5 モデルを構築。Nano Banana 高解像度分割、瞬き貫通ゼロのカスタムアニメ表情パック（9 種）、<code>.psd2live</code> ロスレス 48× OOM 対策圧縮に対応します。</p>

<p align="center"><a href="#setup">セットアップ</a> &nbsp; · &nbsp; <a href="#preview">動作例</a> &nbsp; · &nbsp; <a href="#tools">MCP ツール</a> &nbsp; · &nbsp; <a href="./SKILL.md">スキル仕様</a></p>

## モードの選び方

![正面イラスト 1 枚から、ローカル GPU（see-through + RealESRGAN）またはローカル分割・超解像不要の Mode D（Nano Banana 高精細分割）で統一 3840 × 3840 HD PSD を生成し、Mode A / B / C へ展開。任意アドオンでホットキー切替ポーズも追加可能。](./assets/workflow-ja.png)

- **A · 標準（推奨）**　顔や体の動きに加え、髪や衣装の物理演算にも対応します。CLI で素早く書き出すか、GUI で細部を調整できます。
- **B · ハンドトラッキング（実験版）**　腕と両手の指を動かしたい場合に選びます。処理時間とトークン消費が増えるため、書き出し前に各ポーズを目視で確認してください。
- **C · 手動リギング**　修正済みの 3840 × 3840 のレイヤー付き PSD を Auto_Vtb で開きます。手動で書き出した後も、検証、アイコン生成、プロジェクトの保存を実行できます。
- **D · Nano Banana 高解像度パーツ生成直結**　**ローカルの `see-through` や `RealESRGAN`（CUDA）の導入不要！** 最初から Nano Banana（`image-generator`）で高解像度パーツを並列生成し、軽量 CPU 処理（白背景デフリンジ＆ECC 位置合わせ）で `3840 × 3840` HD PSD を直接構築して Auto_Vtb へ読み込み、後続リギングと 1:1 輪郭仕上げまで一貫実行します。既存 `.psd2live` のホットスワップ仕上げにも対応。
- **任意アドオン（全モード A / B / D で必要時のみ追加）**：
  - **カスタムアニメ表情パック 9 種（`Alt+1〜9` / `Alt+0`）＆3D 頭部・髪・帽子仕上げ（`polish-head-3d`）**：4× スーパーサンプリング表情オーバーレイ（星目・照れ頬・黒顔影・うるうる涙・三日月笑顔目・大汗・怒りマーク・ぐるぐる目・ハート目）。**瞬き時の縦圧縮＆フェード遮蔽**・**元目の 5 キー完全非表示**・**`DeformEyeShapeR/L` 3D 眼窩涙ロック＆笑顔密着涙膜**・**原画準拠 4× 耳再描画**・**3D 円柱ラップ髪／ヘアピン＋中景立体サイドヘア**・**前後 0 px シームロック 3D ワイドハット**および VTS 正規 `UnityRawInput.RawKey` 自動バインドに対応。
  - **ホットキー切替ポーズ・小物（例：ゲームパッド持ち `Alt+G`）**：必須の **3× 拡大 5 本指グリップ解剖チェック**・親指隙間の閉領域白抜き・袖前後 3 層分割付き。
  - **`Java heap space` OOM 二重防御（自動 `-Xmx` 確保＋`pipeline_compact_psd2live`）**：Auto_Vtb 起動時にホスト RAM に応じて `Auto_Vtb.cfg` の `-Xmx` 下限（`8g`/`10g`/`12g`、既存の上位設定は維持）を自動確保し、さらに数千件の履歴スナップショットを単一ルート HEAD へ無劣化圧縮（展開メモリ最大 **48× 削減**）。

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
- **Mode D Nano Banana 高解像度パーツ生成直結（`step4c_mode_d_studio_refinement.py`）**：
  - **ローカル `see-through`・`RealESRGAN`/CUDA 不要！** Nano Banana（`image-generator`）で白背景の高精細パーツを並列生成 → 軽量 CPU 白背景マット抽出・厳格 1-CC・ROI/参照層 ECC 位置合わせ（`pipeline_matte_align_4k`、デフォルト `use_sr=false`）→ `3840×3840` HD PSD 直接構築（`pipeline_assemble_hd_psd`）→ Auto_Vtb 直接読込・A/B/C リギング・1:1 輪郭仕上げ・ピクセル監視削減（`pipeline_mode_d_sync_prune`）・IME 回避ハードウェア `Ctrl+G` 書き出し（`auto_vtb_export_hw_gui`）を実行します。
- **任意アドオン＆保守（全モード A / B / D 共通）**：ゲームパッド持ち等のホットキー切替ポーズ（`pipeline_inject_toggle_mode`）、瞬き防貫通カスタム表情パック 9 種（`step4d_expressions_and_compact.py` + `pipeline_inject_custom_expressions`）、`.psd2live` ロスレス履歴圧縮（`pipeline_compact_psd2live`）。
- **外部依存ゼロの MCP サーバー（`live2d-pipeline` v2.3）**：Python 標準ライブラリのみで **27 個のワークフローツール**（環境自動検出・C ドライブ肥大化防止・UIA `project_open`/`project_export`・Mode D・カスタム表情・OOM 対策圧縮含む）を提供。

</details>

<details>
<summary>モード別の MCP 呼び出し順</summary>

```text
[正面キャラクター立ち絵（PNG/JPG）]
   │
   ├──► Mode D（Nano Banana 高解像度パーツ生成 -> Auto_Vtb 直結 · ローカル see-through / SR 不要）:
   │       Phase D1〜D2: pipeline_discover_environment(mode="D") -> Nano Banana 並列生成 -> pipeline_matte_align_4k（CPU）
   │       Phase D3    : pipeline_assemble_hd_psd -> 3840×3840 HD PSD 構築 + 1:1 輪郭検品
   │       Phase D4    : auto_vtb_open_psd -> 標準(A) / 手追(B) / 手動(C) リギング（＋任意ホットスワップ）
   │       Phase D5    : auto_vtb_export_hw_gui -> Phase 5〜7
   │       [任意アドオン（A/B/D 共通・要望時のみ）：ホットキー切替ポーズ／小物追加 -> pipeline_inject_toggle_mode]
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

## 動作・仕上げプレビュー

### Mode D · Nano Banana 4K 分割＆1:1 輪郭仕上げ

![Mode D 仕上げ後の星見秋乃 4 枚比較：3840 HD 全身リグ、帽子のつば・後ろ髪・襟の輪郭、挙上時の脇・肘・袖口、太もも・スカート裾の連続輪郭](./assets/mode-d-showcase.jpg)

**Mode D**（Nano Banana 高精細パーツ生成＋全モデル 1:1 輪郭仕上げ）による仕上がり。帽子のつば・後ろ髪・襟・挙上時の脇や肘の袖口・太ももとスカート裾まで途切れのない均一な輪郭線を保っています。

### 任意アドオン · カスタムアニメ表情 9 種（`Alt+1〜9`）＆瞬き・複合表情対策

![Auto_Vtb ライブレンダリングの 4× 超精細カスタム表情 9 種：星目・照れ・広域陰り顔・涙・三日月笑顔・汗・怒り・ぐるぐる目・ハート目](./assets/expressions-addon.jpg)

汎用プリセットを 9 種の高品質アニメ表情へ置き換え、メイン数字キー **`Alt+1`〜`Alt+9`**（＋**`Alt+0`** 全解除、ゲームパッド `Alt+G` との重ね掛け対応）へ自動バインド。瞳内オーバーレイの瞬き縦圧縮＆非表示化、笑顔目・ぐるぐる目の元目 5 キー完全ゼロ化に加え、広域陰り顔の前髪直下対称配置・4D 暗瞳自動隠蔽・星↔ハート／笑顔↔ぐるぐる目の二重排他制御まで完備：

![瞬き貫通と笑顔目の修正前後比較：閉眼時のハート・星突き抜けを縦圧縮＋透明化で解消、不自然な笑顔目と元目透けを滑らかな三日月 v2＋5 キー完全消去で解消](./assets/blink-fix-v23.jpg)

![複合表情の修正前後比較：陰り顔＋笑顔目の黒楕円ゴースト、陰り顔＋ぐるぐる目の左右非対称影、星＆ハート・笑顔＆ぐるぐる目の重複を対称配置と 4D 隠蔽・二重排他で完全解消](./assets/composite-fix-v23.jpg)

### 3D 眼窩ロック・原画準拠耳・中景立体サイドヘア＆シームロック 3D 帽子（`polish-head-3d`）

![涙密着・3D 眼窩ロック・原画準拠耳の修正前後比較：三日月笑顔に密着する 4× 曲面涙膜、DeformEyeShapeR/L 移行による上下首振り時の涙ズレ解消、原画線画に合わせた暖色桃肌 4× 耳リメイク](./assets/tears-ears-v23.jpg)

![3D 円柱ラップ髪・中景サイドヘア・シームロック 3D 魔女帽の修正前後比較：横向き時の平面浮きと静止ヘアピンを解消し、前・中・後の 3 層視差サイドヘアと前後隙間 0 px の 3D つば広帽を構築](./assets/head-3d-wrap-v23.jpg)

眼窩系オーバーレイを空タグ `face_detail` で `DeformEyeShapeR/L` へ直接配置して上下左右の首振り時でも涙ズレ 0 px を実現し、笑顔密着涙膜と閉眼追従を追加。さらに `earwear` スロットでの原画準拠 4× 耳差し替えと、`step4d_expressions_and_compact.py polish-head-3d` による 3D 円柱ラップ髪・中景サイドヘア・前後 `0.000 px` シームロック 3D ワイドハット仕上げまで汎用化しました。

### 任意アドオン · ホットキー切替 5 本指ゲームパッドモード（`Alt+G`）

![通常モード、Alt+G ゲームパッドモード、3× 拡大 5 本指グリップ解剖チェックの 3 枚比較](./assets/gamepad-addon.jpg)

Mode A / B / D いずれのリグにも要望時のみ追加可能。VTube Studio で **`Alt+G`** を押すと手追従を自動停止してコントローラー保持ポーズへ滑らかに切り替わり、**3× 拡大 5 本指チェック**で両手 5 本の自然なグリップと親指隙間の透過を保証します。

### Mode B · 多関節腕＆10 本指ハンドトラッキング

![星見秋乃の動作テスト。頬に添えた手を外側へ伸ばす動きと、追跡が途切れたときの姿勢など全 8 例](./assets/arm-poses.jpg)

上段の最初の 3 コマでは、秋乃が右手を頬から離すにつれて肘が伸びていきます。右下は追跡が途切れた場面で、両腕が下がり、指が自然に開きます。

<details>
<summary>手首の傾き・サムズアップ・Auto_Vtb ライブ画面を見る</summary>

![手の甲をカメラに向けた状態での手首の傾き、肘の曲げ伸ばし、サムズアップの例](./assets/wrist-poses.jpg)

上段では手首の傾きと肘の曲がり方を、下段では手の甲をカメラに向けても左右の親指が上を向くかを確認しています。

![123 デフォーマ・113 レイヤー・63 パラメータと MCP ライブレンダリングログを備えた Auto_Vtb 画面](./assets/auto-vtb-studio.jpg)

**Auto_Vtb** ライブ画面：`123` デフォーマ、`113` レイヤー、`63` パラメータ、MCP レンダリング検品ログ、Cubism 5（`moc3` / `cmo3` / `json`）書き出し UI。

</details>

<a id="setup"></a>

## 📦 セットアップ & 環境変数

1. **選択モード別オンデマンド導入**（エージェントが `pipeline_discover_environment(mode=<A|B|C|D>)` で必要分のみ判定）：
   - **Mode D（Nano Banana）**：**[Auto_Vtb_beta（2.4 beta）](https://github.com/lTwTlol/Auto_Vtb_beta)**＋軽量 CPU Python（`pillow`・`numpy`・`scipy`・`opencv-python`・`psd-tools`）のみ。**ローカルの `see-through` や `RealESRGAN`/CUDA は不要**です。
   - **Mode A / B / C**：上記に加えて **[see-through](https://github.com/shitagaki-lab/see-through)**（CUDA Python venv）・`RealESRGAN_x4plus_anime_6B.pth`（初回自動取得）・Mode A ヘッドレス時のみ **Java 21+**。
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

## 🛠️ `live2d-pipeline` MCP ツール一覧（全 27 種）

| ツール名 | モード / 段階 | 機能概要 |
| :--- | :---: | :--- |
| `pipeline_discover_environment` | 環境検出 | ローカルの `Auto_Vtb`・Python・`PSD2Live`・VTS フォルダと**選択モード別の必要モジュール状態**（`A/B/C/D`）を自動検出 |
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
| `pipeline_matte_align_4k` | Mode D | CPU 白背景マット抽出・厳格 1-CC・ROI/参照層 ECC 位置合わせ（デフォルト超解像不要・`use_sr` 任意） |
| `pipeline_assemble_hd_psd` | Mode D | Nano Banana パーツを `3840×3840` Auto_Vtb HD PSD へ直接組み立て＆検品画像出力 |
| `pipeline_mode_d_sync_prune` | Mode D | マニフェスト一括差し替え・ピクセル監視ロールバック付き不要レイヤー削減・不透明度ロック・BBox 監査 |
| `pipeline_inject_toggle_mode` | 任意アドオン | *（A/B/D 共通・要望時のみ）* ホットキー切替ポーズ表情（例：ゲームパッド `Alt+G`）を `.model3.json` / `.vtube.json` へ登録 |
| `auto_vtb_export_hw_gui` | Mode D / 書き出し | Per-Monitor-V2 DPI 対応 `PrintWindow` 書き出しボタン直接クリック＋Win32 ハードウェア `Ctrl+G` フォールバック |
| `pipeline_compact_psd2live` | OOM 対策 | 肥大化した `.psd2live` 履歴を単一ルート HEAD へ無劣化圧縮（最大 `48×` メモリ削減・SHA-256 検証付き） |
| `pipeline_inject_custom_expressions` | 任意アドオン | *（A/B/D 共通・要望時のみ）* 9 種 `anime9`（または任意 JSON）表情を書き出し・旧プリセット削除・`.cdi3.json` 検証＆VTS `RawKey`（`Alt+1〜9`/`0`）登録 |

---

## 📁 リポジトリ構成

```text
live2d-auto-pipeline/
├── README.md                                  # 英語ドキュメント（デフォルト）
├── README.zh-CN.md                            # 簡体字中国語ドキュメント
├── README.ja.md                               # 日本語ドキュメント
├── SKILL.md                                   # 4 モード Agent Skill 仕様書
├── LICENSE                                    # MIT ライセンス
├── mcp_config.example.json                    # MCP 設定サンプル
├── assets/                                    # アイコン、バナー、工程図、動作テスト画像
├── references/
│   ├── layer_qa_checklist.md                  # Phase 3: 3× HD レイヤー検品・修正ガイド
│   ├── psd2live_rig_playbook.md               # Phase 4: Mode A/B リギング・リスク分岐・QA 手順書
│   ├── mode_d_refinement_playbook.md          # Mode D: 生成 4K 仕上げ・輪郭監査・切替ポーズ手順書
│   └── custom_expressions_playbook.md         # v2.3: カスタム表情 9 種・瞬き貫通対策・.psd2live OOM 圧縮手順書
├── resources/
│   └── .gitkeep                               # RealESRGAN_x4plus_anime_6B.pth（自動取得）
└── scripts/
    ├── live2d_pipeline_mcp.py                 # 依存ゼロ Stdio MCP サーバー（27 ツール）
    ├── psd2live_mcp_client.py                 # Auto_Vtb psd2live HTTP クライアント
    ├── workspace_discovery.py                 # 環境・PSD2Live ルート自動検出モジュール
    ├── step1_seethrough_split.py              # Phase 1: see-through 分割ラッパー
    ├── step2_psd_superres_3x.py               # Phase 2: GPU RealESRGAN 3× 色ロック超解像
    ├── step3b_detect_rig_risks.py             # Phase 3B（Mode B）: 干渉リスク自動検出
    ├── step4_auto_vtb_bridge.py               # Phase 4 & 7: Auto_Vtb CLI/GUI/UIA ブリッジ＆アーカイブ
    ├── step4a_prep_arm_hand_assets.py         # Phase 4A（Mode B）: 汎用腕・3 視点手パーツ生成
    ├── step4b_articulated_arms_hands.py       # Phase 4B（Mode B）: リスク連動多関節腕＆10 本指リギング
    ├── step4c_mode_d_studio_refinement.py     # Mode D: 4K マット位置合わせ・ポーズ分割・監視削減・切替注入
    ├── step4d_expressions_and_compact.py      # v2.3: .psd2live 圧縮・瞬き/涙防御・3D 頭部/髪/帽子仕上げ＆表情パッケージャ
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
