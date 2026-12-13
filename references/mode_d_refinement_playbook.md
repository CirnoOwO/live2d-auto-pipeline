# Mode D: Nano Banana High-Res Generative Layer Split → Direct Auto_Vtb Import Playbook

**Mode D** replaces local `see-through` splitting and local `RealESRGAN` super-resolution right at the start of the pipeline with **Nano Banana (`image-generator`) high-resolution generative layer splitting**, producing razor-sharp, hand-painted occluded layers that assemble directly into a clean `3840×3840` Auto_Vtb HD PSD — importing straight into **Auto_Vtb** for full rigging, 1:1 outline verification, and export.

> **Zero Local Split/SR Dependency**: Choosing **Mode D** requires **NO local `see-through` installation** and **NO local `RealESRGAN` / CUDA PyTorch weights**! Only lightweight CPU Python (`pillow`, `numpy`, `scipy`, `opencv-python`, `psd-tools`) + `Auto_Vtb` + Nano Banana (`image-generator`) are needed. Verify readiness with `pipeline_discover_environment(mode="D")`.
> **Optional Pose/Prop Add-ons**: Hotkey-toggled pose/prop modes (such as **Gamepad Mode** `Alt+G`) are strictly **optional add-ons** (Section 7) and can be added to any Mode A, B, or D model only when explicitly requested.

---

## 1. End-to-End Mode D Workflow (Phases D1 → D5)

```text
[Source Front-Facing Anime Illustration]
   │
   ▼  Phase D1: On-Demand Check (`pipeline_discover_environment(mode="D")`) & 3840×3840 Master Canvas
   │            (Zero local see-through or RealESRGAN install! Place source art on 3840×3840 canvas
   │             and plan standard Auto_Vtb painter-order Nano Banana layer set)
   │
   ▼  Phase D2: Parallel Nano Banana (`image-generator`) High-Res Layer Splitting
   │            -> pipeline_matte_align_4k (CPU-only border-connected #FFFFFF flood-fill matte +
   │               color-decontamination defringe + strict 1-CC + opaque-interior Affine ECC;
   │               use_sr=false by default — optional opt-in only)
   │
   ▼  Phase D3: Direct 3× HD PSD Assembly & 1:1 Outline Pre-Flight Audit
   │            -> pipeline_assemble_hd_psd (builds <CHAR_DIR>\project\<ModelName>_3x_HD.psd with
   │               round-trip layer-name verification + lime-green #DCFA9E QA composite vs original)
   │
   ▼  Phase D4: Direct Auto_Vtb Import (`auto_vtb_open_psd` / `project_open`) & Downstream Rigging
   │            -> Auto-rig immediately on the clean Nano Banana 3× HD PSD
   │            -> Apply user's chosen rig tier:
   │               • Classic face/body/physics polish (Mode A-style)
   │               • OR Articulated arms & 3-view 10-finger tracking (Mode B-style)
   │               • OR Manual user rigging in Auto_Vtb GUI (Mode C-style)
   │            -> Optional Post-Rig Hot-Swap & Sentinel-Guarded Pruning (`pipeline_mode_d_sync_prune`)
   │
   ▼  Phase D5: IME-Safe Hardware Export & Packaging (Phases 5–7)
                -> auto_vtb_export_hw_gui (Win32 Ctrl+G) -> pipeline_rename_validate (CubismCore sweep)
                -> pipeline_generate_vts_icon -> pipeline_archive_project

[Strictly Optional Add-on (Any Mode A / B / D, Opt-In Only)]:
   └──► Hotkey-Toggled Pose / Prop Mode (e.g. Gamepad Mode Alt+G -> split-pose-overlay + pipeline_inject_toggle_mode)
```

*(Note: Mode D's Phases D2 + D4/D5 tools also work seamlessly as an iterative post-rig upgrade directly on an existing `.psd2live` project without rebuilding from scratch.)*

---

## 2. Phase D1 — Mode-Gated Check, `3840×3840` Master Canvas & Layer Blueprint

1. **Verify Lightweight Mode D Environment FIRST**:
   - Call `live2d-pipeline.pipeline_discover_environment(mode="D")`. Confirm only `Auto_Vtb` and lightweight CPU Python (`pillow`, `numpy`, `scipy`, `opencv-python`, `psd-tools`) are installed — **skip `see-through` and `RealESRGAN` completely**.
2. **Prepare the `3840×3840` Master Reference (`orig_3x_hd.png`)**:
   - Fit the source front-facing illustration cleanly onto a `3840×3840` RGBA canvas (high-quality Lanczos resize — zero local SR required) so every Nano Banana layer ECC-aligns into one unified coordinate space.
3. **Pure Nano Banana Split (Default — Zero `see-through`) vs. Optional Hybrid**:
   - **Default Pure Nano Banana (Zero local `see-through` / SR)**: Generate every required Auto_Vtb layer directly via parallel Nano Banana (`image-generator`) calls and assemble directly via `pipeline_assemble_hd_psd` (no `--base-psd`).
   - **Optional Hybrid (Only if user already has an existing `see-through` PSD)**: Pass `--base-psd <existing_3x_psd>` to `pipeline_assemble_hd_psd` to preserve untouched micro facial layers while replacing all major garment/cloak/hair/hat/limb/prop layers with Nano Banana outputs.
3. **Standard Auto_Vtb Layer Names (Bottom-to-Top Painter Order)**:
   - `hat-back` → `back hair` → `cloak-back` → `footwear-back-r/l` → `legwear-r/l` → `footwear-r/l` → `waist` → `bottomwear` → `satchel` (side props) → `collar-back` → `neck` → `arm-r/l` → `topwear` → `ears-r/l` → `face` → `nose` → `mouth` → `eyewhite-r/l` → `irides-r/l` → `eyelash-r/l` → `front hair` → `eyebrow-r/l` → `headwear-r/l` → `headwear`.

---

## 3. Phase D2 — Parallel Nano Banana Layer Generation & 4K Matte/ECC Alignment

Launch parallel `image-generator` (Nano Banana) subagents — one per major garment/occluded layer — following this strict prompting contract:

1. **Strict Prompting Contract**:
   - Feed the `3840×3840` master illustration (or relevant zoomed crop) as reference.
   - Demand a **single isolated layer on pure solid flat `#FFFFFF` white background** (no drop shadows, no background elements, no text, no other overlapping garments).
   - Anchor **exact silhouette, scale, tilt angle, colors, cel shading, and uniform dark-brown anime outlines (`#4A261F`)** to the source illustration.
   - Explicitly specify **every occluded area to hand-paint seamlessly**:
     - `cloak-back`: complete continuous midnight/inner drapery folds behind removed arms, vest, skirt, and legs + unbroken bottom/side hem trims.
     - `topwear`: complete vest, bow/collar, and smooth tapered shoulder capes with zero holes, zero arm bleed, and zero whiskers.
     - `bottomwear`: complete waistband, belt, buckle, and layered skirt seamlessly painted behind removed side props (`satchel`, `wand`).
     - `hat-back`: complete smooth outer & inner golden/colored brim trim with zero notches and clean interior gradient (zero hair stains).
     - `legwear-r/l` & `arm-r/l`: complete smooth limbs extending cleanly behind skirt hem / sleeve cuffs / shoulder sockets with unbroken continuous outlines.
2. **CPU-Only White-Matte Defringe + Strict 1-CC + Opaque-Interior ECC (Zero Local SR Required)**:
   - Run **`live2d-pipeline.pipeline_matte_align_4k`** (CLI: `scripts/step4c_mode_d_studio_refinement.py matte-align`, **`use_sr=false` by default** — requires NO `torch` or `RealESRGAN`!) on each Nano Banana output:
     - Remove exterior `#FFFFFF` via **border-connected flood fill ONLY** (preserves 100% of enclosed white highlights, cuffs, and speculars) + nearest-interior color-decontamination defringing (`dist <= 2.5 px`).
     - Enforce **strict `1-CC`** at thresholds `(200, 128, 16)` (**highest threshold first** so dropping small `>200` specks never leaves orphaned `128..200` halo islands).
     - Align onto the `3840×3840` master canvas via `cv2.findTransformECC` (`MOTION_AFFINE`) restricted strictly to the **opaque foreground mask** (use `--reference <orig_3x_hd.png> --roi x0,y0,x1,y1` directly against the master illustration, or an isolated reference PNG; target `corr >= 0.90`).
     - *(Optional)* Only pass `use_sr=true` (`--use-sr`) if the user already has local CUDA `RealESRGAN` installed and explicitly wants extra 4× neural upscaling on low-res inputs.

---

## 4. Phase D3 — Direct 3× HD PSD Assembly & 1:1 Full-Model Outline Pre-Flight Audit

1. **Assemble Directly into `<CHAR_DIR>\project\<ModelName>_3x_HD.psd`**:
   - Call **`live2d-pipeline.pipeline_assemble_hd_psd`** (`step4c_mode_d_studio_refinement.py assemble-hd-psd --manifest <layers_manifest.json> --output-psd <CHAR_DIR>\project\<ModelName>_3x_HD.psd [--base-psd <optional_3x_psd>] --orig-ref <orig_3x_hd.png> --preview-png <qa_composite.png> --enforce-1cc`).
   - Always uses `PixelLayer.frompil(img, psd, name=layer_name, top=y0, left=x0)` with an automatic round-trip layer-name assertion and generates a side-by-side QA composite vs `orig_3x_hd.png` on VTS lime-green (`#DCFA9E`).
2. **1:1 Outline, Silhouette & Limb-Joint Pre-Flight Checklist** (Inspect via `read_file` BEFORE Auto_Vtb import AND again in live dynamic poses after rigging):

| Body Zone | Common Defects to Eliminate | Exact Studio Fix |
| :--- | :--- | :--- |
| **Hat underside (`hat-back`)** | Chipped rim notches; muddy hair stains inside underside | Nano Banana 4K restore + ECC align; verify unbroken brim lineart at `ParamAngleZ = ±18°` |
| **Back hair (`back hair`)** | Tiny detached `10–20 px` speck sub-layers (`back hair#1:r`); grey muddy clumps under tips; faded tip outlines | Drop/hide speck sub-layers; erase desaturated grey pockets while protecting vivid hair; darken un-outlined outer `2.8 px` tip rim |
| **Collar / Neck (`collar-back`)** | Horizontal grey/purple stray bars above collar rim; vertical tabs; outer corner spikes | Fit monotonic `PchipInterpolator` arch along top black collar outline and shave everything above it (`1.2 px` AA) |
| **Thighs / Legs (`legwear-r/l`)** | Missing `50–120 px` outline dropouts across cloak/skirt hem; mismatched black-vs-brown lineart; horizontal hem ticks & cloak blotches | Fit **`PchipInterpolator`** (never `CubicSpline`, which overshoots!) across clean upper-thigh & knee anchors, erase outer ticks/blotches, and stroke one continuous `4.0 px` warm-brown outline (`fade_end_px=0`) |
| **Side Props (`satchel`, `wand`, `badge`)** | Stray skirt-colored fringes stuck to outer borders; stray dark chips on straps; chipped flap corners | Erase color-filtered outer scraps; restore chipped corner fill + continuous `4.0 px` dark outline |
| **Raised Upper Arms (`arm-upper-r/l`, Mode B)** | Hanging flat-tan armpit flaps & V-notches poking below vest at `+35°`; missing `200+ px` underside outlines; double-line borders | Clip strictly to smooth tapered sleeve silhouette (dome strictly *above* armpit under cape); clear old dark remnants within `26 px` inside perimeter BEFORE stroking one continuous `4.6 px` `#3A1C15` outline (`fade_end_px=0`) |
| **Forearms & Elbows (`arm-forearm-r/l`, Mode B)** | Harsh dark vertical cut-off line slicing across inner elbow crease at `Elbow = 95°`; faded outer elbow outline | Erase ONLY the topmost `~55 px` inner-crease dark edge + gently fade raw top opening (`~35 px`); keep 100% of the outer-bottom elbow curve razor-sharp |
| **Front Wrist Cuffs (`arm-cuff-front-r/l`, Mode B)** | Stray salmon/pink inner-cuff shadow blob extending past dark wavy ruffle line across palm during wrist rotation | Erase all pixels on the palm side past the wavy dark ruffle outline (keep strictly the crisp outlined cream ruffle lip; mirror spotless R -> L) |

---

## 5. Phase D4 — Direct Auto_Vtb Import, Downstream Rigging & Post-Rig Hot-Swap

1. **Direct Import into Auto_Vtb**:
   - Call `live2d-pipeline.auto_vtb_open_psd(psd_path=<CHAR_DIR>\project\<ModelName>_3x_HD.psd)` (or `project_open`; fallback `Ctrl+O`).
   - Run standard polish (`pipeline_rig_polish_standard`), OR Mode B articulated arm/hand rigging (`pipeline_detect_rig_risks` → `pipeline_prep_arm_hand_assets` → `pipeline_rig_articulated_arms`), OR hand over GUI to the user if manual rigging was requested.
2. **Drift-Proof Live Hot-Swap & Sentinel-Guarded Pruning (`pipeline_mode_d_sync_prune`)**:
   - Whenever replacing layers or pruning superseded drafts inside an already-rigged `.psd2live` project, ALWAYS obey these four empirically proven guardrails (automated inside `step4c_mode_d_studio_refinement.py sync-import-prune`):
     1. **Dual-Zone `semantic_tag` Rule**: Use `semantic_tag="neckwear", side="none"` below the first existing `ArtMeshNeckwear`, and unused `semantic_tag="handwear", side="none"` above it (prevents `ArtMeshNeckwear` ID shifts that trigger `All meshes must share parent DeformBodyZBreath`).
     2. **Pixel-Verified Sentinel-Guarded Pruning**: Never trust `object_get(warp).controlPoints` alone — deleting an `initialBounds` contributor (e.g., `bottomwear#12`, `legwear-r/l#5/#6`, `footwear-r/l#7/#8`, or `agent:cloak-back-clean`) silently stretches child meshes by `1.5×` while stored `controlPoints` look identical! Snapshot BOTH critical warps AND live rendered pixel bboxes of non-renumbering sentinel layers across every deformer branch, soft-delete one-by-one, and auto-rollback if ANY warp (`> 0.05`) or rendered sentinel bbox (`> 12 px`) shifts.
     3. **Post-Prune Explicit Opacity & Visibility Locking**: Explicitly re-lock `opacity` keyforms (`[(0.0, op0), (1.0, op1)]`) AND `visibility` across all active AND kept-hidden anchor meshes AFTER all imports/deletes finish (`visible=False` alone does NOT hide meshes in `.moc3`!).
     4. **Per-Layer Rendered BBox Audit**: Individually render every imported/active layer at `960 px` and assert canvas bbox matches `bbox_meta` within `<= 28 px`.

---

## 6. Phase D5 — IME-Safe Hardware Export & Packaging (Phases 5–7)

1. **Live Multi-Pose Visual QA**: Inspect close-ups rendered on VTS lime-green (`#DCFA9E`) across neutral, head tilts (`±18°`), raised/bent arms (`+35° / 95°`), rotated wrist (`±30°`), and skirt sway (`±1.0`) via `read_file`.
2. **IME-Safe Export**: Call **`live2d-pipeline.auto_vtb_export_hw_gui`** (Win32 hardware `keybd_event(Ctrl+G)`, immune to Windows Chinese IME swallowing UIA `SendKeys`), or standard `project_export`.
3. **Validate, Package & Archive**:
   - Run `pipeline_rename_validate` (**mandatory `Live2DCubismCore.dll` full-parameter canary sweep**).
   - Run `pipeline_generate_vts_icon` (and `pipeline_inject_vts_hand_tracking` if articulated hands are enabled), confirming `0` missing `.cdi3.json` parameters across both desktop and Android `.vtube.json`.
   - Run `pipeline_archive_project` to preserve `<ModelName>_3x_HD.psd`, `<ModelName>.cmo3`, `<ModelName>.psd2live.json`, and Nano Banana PNG assets inside `<CHAR_DIR>\project\`.
   - Always remind the user to press **`Ctrl+S`** in Auto_Vtb (saving `.psd2live`) and **completely exit VTube Studio** before overwriting `Live2DModels`.

---

## 7. Strictly Optional Add-on (Any Mode A / B / D): Hotkey-Toggled Pose & Prop Modes (e.g., Gamepad Mode)

> **Opt-In Only**: Build this add-on **only** when the user explicitly requests a hotkey-toggled streaming pose or prop (holding a game controller, microphone, mug, plushie, etc.). Works cleanly on top of any Mode A, B, or D Auto_Vtb rig.

1. **Generate Prop + Ergonomic 5-Finger Hands via Nano Banana**:
   - Verify exact prop orientation (e.g., a held gamepad faces the character, so the camera sees the rear/top triggers & USB-C port).
   - **Mandatory 5-Finger Biomechanical Grip Verification Gate**: Never accept a generated prop-holding sprite at full-frame scale! Crop and visually inspect a **`3×` zoom of BOTH hands via `read_file`** and explicitly count **`1–2–3–4–5`** on each hand before proceeding:

| Finger | Exact Rear-View Gamepad Grip Placement | Reject Immediately If... |
| :--- | :--- | :--- |
| **1 · Thumb** | Curves cleanly over the top shoulder toward the thumbstick | Clipped tip, fused to bumper, or floating away from stick |
| **2 · Index** | Rests squarely on the upper bumper / trigger | Merged with thumb or missing knuckle outline |
| **3 · Middle** | Wraps snugly beneath the lower controller grip | Detached gap or double-outlined ghost finger |
| **4 · Ring** | Stacked neatly and snugly directly underneath the middle finger | Unnatural wide fork gap or fused into a mitten |
| **5 · Pinky** | Petite, tucked snugly right underneath the ring finger **hugging the bottom curve of the grip** | Missing (4 fingers), extra stub (6 fingers!), or **splayed awkwardly downward floating in mid-air** |

   - Require razor-sharp unbroken dark anime outlines (`#4A261F`) around every finger and both upper and lower ruffle cuff rims on pure flat `#FFFFFF`.
2. **Matte, Punch Enclosed Thumb-Gap Pockets, Align & 3-Way Depth Split**:
   - Run `pipeline_matte_align_4k` (CPU-only by default), then **explicitly detect & punch enclosed `#FFFFFF` background pockets** trapped inside closed loops between the thumbs and thumbsticks/prop body (`min(R,G,B) >= 232, max-min <= 22` strictly inside the thumb-to-prop gap band) with `2.5 px` nearest-interior color decontamination so the vest/torso shows cleanly through!
   - **Prop/Forearm-Anchored ECC for Iterative Swaps**: When upgrading an existing Gamepad pose's hands/prop while keeping verified shoulder-cape sleeves (`upper_r/l`), anchor pre-scale & ECC strictly on the **controller + lower forearm region** (never full-image bbox, which stretches slightly if upper-sleeve domes vary in height), then keep the proven `upper_r/l` layers untouched and hot-swap only `forearms_prop`!
   - Run `step4c_mode_d_studio_refinement.py split-pose-overlay` to split cleanly into `upper_r/l` (behind `topwear` shoulder capes) + `forearms_prop` (100% solid in front of vest, strictly outside cape arches so vest tips never bleed onto hands), and visually inspect the pre-import composite closeup on `#DCFA9E` lime-green via `read_file`.
3. **Bind Parameter, Mutual-Exclusion Opacity, Live 3× QA & VTS Hotkey**:
   - Create a dedicated Cubism parameter (e.g., `ParamGamepadMode` `0..1`) + gentle `DeformGamepadSway` under `DeformBodyZBreath`, mutually exclude normal arms/hands at `1.0`, and explicitly re-lock opacity & visibility across all active and hidden meshes after any hot-swap/prune.
   - Render and inspect a **live Auto_Vtb `3×` hands closeup** (`ParamGamepadMode=1, ParamHandR/LFound=0`) plus Normal Mode full-body regression check (`ParamGamepadMode=0`) on `#DCFA9E` before exporting.
   - Run **`live2d-pipeline.pipeline_inject_toggle_mode`** (`--suppress-hand-tracking`) to register `<Model>.gamepad.exp3.json` + global `Alt+G` hotkey in both desktop and Android `.vtube.json`.
