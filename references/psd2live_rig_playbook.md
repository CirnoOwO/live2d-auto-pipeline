# Phase 4: Auto_Vtb (`psd2live` MCP) Rigging, Risk Routing & Verification Playbook

Once the verified 3× HD PSD (`3840×3840`) is loaded in **Auto_Vtb** and auto-rigged, follow this playbook for **Mode A (Studio Polish)** and **Mode B (Pro Articulated Arms + Risk-Aware Interference Fixes)**.

---

## 1. Core `psd2live` MCP Operational Rules & Known Pitfalls

1. **State & History Chaining**:
   - Call `project_get_state` once to read `historyHeadNodeId`.
   - Pass `expected_history_head_node_id` on every mutating call and chain the returned head ID.
   - Always create a clean `history_checkpoint` **before** running Mode B arm/hand rigging so you can roll back cleanly (`--checkout-node`) without redoing face/hat/bust/mouth polish.
2. **Global Body UV Frame Rule (`DeformBodyXY`) & Slim-Body Hand Expansion Rule**:
   - Every `warp_create` deformer created under `DeformBodyZBreath` defines its control points in `[0..1] × [0..1]` mapped to **`DeformBodyXY`'s full-body canvas bounding box** (`bx0, by0, bx1, by1`, `sx = bx1 - bx0`, `sy = by1 - by0`).
   - **CRITICAL (Slim-Body Characters)**: When outstretched 3-view hand layers extend outside a slim character's initial `DeformBodyXY` width, Auto_Vtb automatically expands `DeformBodyXY` upon import. Always import **ALL arm and 3-view hand layers for BOTH `R` and `L` sides FIRST**, and **re-read `get_body_frame()` AFTER import** before creating any warp deformer — otherwise finger/wrist pivots shift outward and detach curled fingertips.
   - Always convert canvas pixel pivots into the finalized `DeformBodyXY` UV space and perform rigid rotations in **isotropic pixel space** `((u - piv_u) * sx, (v - piv_v) * sy)` before mapping back to `(u, v)`.
   - Keep `DeformArm{S}ReachX/Y` at a compact `6×6` grid (not `24×24`), because Auto_Vtb inherits parent warp grid density down to all child warps (`Shoulder`, `Elbow`, `Wrist`, and 30 `Finger` warps).
3. **`layer_add_from_asset` Parent Frame Rule**:
   - Import custom layers directly under `DeformBodyZBreath` (never directly under sub-deformers like `DeformArmSwingContainerL/R`, which fail with `Unknown parent coordinate frame`), then wrap them with custom `warp_create` chains.
   - When obtaining a `spatialReferenceId` via `view_render_model` before `asset_import_png`, set `target_long_edge = max(w, h)` (doubling while `< 128`) so the PNG aspect ratio matches the view rect exactly.
4. **Never Rebind Accessories Across Differently-Sized Deformers via `object_edit(action="bind")`**:
   - Soft-delete (`layer_soft_delete`) and re-import via `asset_import_png` + `layer_add_from_asset` under the target deformer instead.
5. **Pagination, Saving & VTS Overwrite Safety**:
   - `rig_list_objects` caps `limit` around `50`; always paginate via `offset` / `nextOffset`.
   - On large 70+ layer Mode B projects, MCP `project_save` can exceed 3-minute HTTP timeouts — pressing **`Ctrl+S`** directly in Auto_Vtb GUI saves reliably in a few seconds.
   - Always remind the user to **completely close VTube Studio before overwriting** `HoshimiAkino.vtube.json` in VTS's `Live2DModels` folder, otherwise VTS overwrites disk with its in-memory cached config on exit.

---

## 2. Standard Rigging Checklist (Mode A Studio Polish & Mode B Base)

### A. Draw Order & Layer Visibility
- Verify painter order: `skirt-back` < `legwear` < `footwear` < `bottomwear` < `waist` < `topwear` < `badge`; `neck` < `face` < `eyewhite` < `irides` < `eyelash` < `front hair` < `eyebrow`.
- Soft-delete any duplicate layers created during import.

### B. Hair Accessories & Wide Hat (`has_wide_hat`)
- **Bangs hairclips / pins**: Bind to `DeformHairFrontPhysics`.
- **Wide hats / headwear**: Build `DeformHatFollow` 3D head-turn warp (`ParamAngleX/Y/Z`) and verify all 8 extreme head-angle keyforms.

### C. Extreme Head-Turn Eye Bounds & Far-Ear Occlusion (`ParamAngleX = ±45°`)
- Inspect `ParamAngleX = ±45°` with `ParamEyeBallX = ±1.0`: tighten `DeformFeatureDisplacement` if the far eye escapes the cheek.
- Fade far ear to `opacity = 0.0` at full turn on `DeformEarOcclusionR/L`.

### D. Mouth Lip-Line Refinement
- Soften `ArtMeshMouth_lip_0` (`0.82 -> 0.40`) and `ArtMeshMouth_lip_1` (`0.0 -> 0.22`) across `ParamMouthOpenY` (`0.0 -> 1.0`).

### E. Strict Chest-Only Bust Bounce Isolation (`has_outer_coat_or_badge`)
- Create dense `DeformBustChest` (`16×24`) **directly under `DeformBodyZBreath`** (never under an emptied `DeformBust`, which stops child deformation completely), clear `ParamBust`/`ParamBustX` from old `DeformBust`, move only interior chest grid vertices, keep rigid badges directly under `DeformBodyZBreath`, and verify via pixel-diff heatmap (`> 0 px` inside chest, `0 px` on coat/waist/badge).

---

## 3. Mode B (Experimental / Lab): Risk-Aware Articulated Arms & 3-View 10-Finger Rig

> **Experimental / Lab Warning**: Mode B is an experimental workflow whose stability is **not guaranteed** across arbitrary outfits and arm silhouettes, and its wall-clock runtime and LLM token usage are **significantly higher than Mode A (Lightweight)**. Use Mode A as the default unless the user explicitly opts into experimental hand tracking.

### Step 3B — Automatic Interference-Risk Detection (`step3b_detect_rig_risks.py`)
Always scan the 3× HD PSD first to produce `rig_risk_profile.json`. Fixes activate **strictly when detected**:

| Risk Flag | Condition Triggered | Mode B Action Enabled | When False (Direct Rig) |
| :--- | :--- | :--- | :--- |
| `has_wide_hat` | `headwear`/`hat-back` width ≥ `1.38×` face width above face | `DeformHatFollow` + insert forearm/hands at `mode="top"` above hat brim | Forearm/hands sit cleanly above `topwear` (default draw order) |
| `has_cape_or_cloak` | `cloak`/`cape` layer exists OR `topwear` has lateral shoulder wings (`span ≥ 1.75×` vest) | Auto-measures central vest safe X bounds (`vest_x_bounds_canvas`), builds synchronized Found-gated `0.84×` `DeformCapeArmFollowR/L` (+ `DeformCloakBackArmFollowR/L` if `cloak-back` exists) | Skips cape arm-follow warps; creates clean `DeformShoulderShrug` only |
| `has_puffy_sleeve_or_cuff` | Arm cross-section width ≥ `24%` of arm length | Builds **3-layer cuff sandwich** (`arm-forearm` back petals → 18 hand layers → narrow `arm-cuff-front` ribbon/lip) + circular elbow gusset + extended rounded shoulder bulb | Skips cuff front-cap splitting so slim/bare sleeves are never shredded |
| `has_rigid_side_props` | `satchel`/`bag`/`wand`/`prop` overlaps `cloak-back` | Extracts padded `cloak_exclude_bboxes_canvas` so `DeformCloakBackArmFollow` keeps props 100% still (zero ghosting) | No prop exclusion mask needed |

### Step 4A & 4B — Articulated Chain Architecture (`step4a_prep_arm_hand_assets.py` + `step4b_articulated_arms_hands.py`)
1. **26 Dedicated Cubism Parameters** (13 Left + 13 Right):
   - `ParamHandL/RFound` (`0..1`, **default `1.0`** so manual Cubism/Auto_Vtb dragging works immediately while VTS actively sends `0.0` on `SIGNAL LOST`!)
   - `ParamShoulderL/RUp` (`-1..+1`, independent shoulder shrug — synchronized `-92 px` lift / `+38 px` drop across arm root + shoulder cloth + cloak-back)
   - `ParamArmL/RShoulder` (`-45..+130°`, Found-gated; VTS webcam capped to `[0..85°]` so upper arm never rises above cheek to fold forearm into eyes)
   - `ParamArmL/RElbow` (`-10..+155°`, Found-gated independent elbow bend + `0.5×` circular elbow joint node; VTS webcam driven by `HandPositionX` across `[105°..+8°]` for smooth Red-to-Blue outward swing without backwards hyper-extension)
   - `ParamHandL/RPosX`, `ParamHandL/RPosY` (`-1..+1`, Found-gated `24×24` pinned-shoulder grid with `r_pin=160px`, `r_full=360px` — zero shoulder socket detachment; kept unbound on webcam so `HandPositionX` only swings the elbow cleanly)
   - `ParamHandL/RAngleZ` (`-85..+85°`, Found-gated; VTS webcam clamped symmetrically to human `[-42°..+42°]` across `HandAngleZ [-40..+40]`)
   - `ParamHandL/RPalmFlip` (`-1` Palm / `0` 3/4 Side / `+1` Back, Found-gated; VTS webcam `HandAngleX [25..148°]`)
   - `ParamHandL/RFinger1..5` (`0..1`, default `0.85`, Palm fingers Found-gated)
2. **Unified PalmFlip-Aware Wrist Decoupling (Zero Forearm Leak + Exact Back-of-Hand Tracking)**:
   - Forearm (`arm-forearm`) sits directly under `DeformArm{S}Elbow` (`0.0000` pixel MAD when `AngleZ` sweeps — zero forearm distortion!).
   - All 18 hand layers (`Palm + Side + Back`) share ONE unified `DeformArm{S}Wrist` (identical pivot, zero crossfade double-hand ghosting) keyed on `(Found, PalmFlip, AngleZ)`:
     - `Palm (Flip = -1)`: `+1.0 × sign × az` (1:1 screen-space tilt)
     - `Side (Flip =  0)`: `+0.20 × sign × az` (damped edge-on transition, zero 90° flip jitter)
     - `Back (Flip = +1)`: **`-1.0 × sign × az`** (compensates VTS's hand-local Z-axis sign inversion when palm normal flips 180° into the camera, so **Back-of-Hand Thumbs-Up 👍 points straight UP (12 o'clock)** and Back outward/inward tilts match the user's real hand with zero broken-wrist zigzags!).
   - Optional `DeformArm{S}CuffFollow` (`0.15×`, max `±9°`, same `PalmFlip`-aware sign) applies ONLY to `arm-cuff-front` when `enable_cuff_sandwich = true`.
3. **`SIGNAL LOST` Zero-Deformity Gate (`ParamHand{S}Found = 0.0`)**:
   - Forces `Shoulder = 0°`, `Elbow = 0°`, `ReachX/Y = 0`, `Wrist = 0°`, `CuffFollow = 0°`, `CapeArmFollow = 0°`, `Palm opacity = 1.0` (`Side/Back = 0.0`), and all 5 Palm fingers = `0.85` (intact open resting palm) — eliminating missing/stump fingers even when VTS's tracking-lost setting is `Keep Pose`.
4. **3-View Painter Order (Thumb Occlusion Across Open / Ciallo ✌️ / Fist ✊ / Thumbs-Up 👍)**:
   - `palm`: `palm` → `pinky..index` → `thumb` (front)
   - `side`: `pinky, ring` → `palm` → `middle, index` → `thumb` (front)
   - `back`: `thumb, pinky..index` (behind) → dorsal `palm` (front)

---

## 4. Mandatory Visual QA Matrix (Before Export)

1. **Head & Face (Mode A & B)**: 9-pose head grid (`AngleX ∈ {-45, 0, +45} × AngleY ∈ {-30, 0, +30}`), downward eye gaze (`EyeBallY = -1.0`), blink (`EyeOpen = 0`), mouth matrix, bust isolation heatmap (`qa_01_bust_isolation.png`), skirt physics.
2. **Mode B Articulated Arms (6 Mandatory QA Sheets via `qa_mode_b_universal.py`)**:
   - **Sheet 1 (`qa_01_bust_isolation.png`)**: `ParamBust = -1` vs `+1` + pixel diff heatmap verifying strict chest-only motion.
   - **Sheet 2 (`qa_02_wrist_isolation.png`)**: `Shoulder=0, Elbow=0`, `AngleZ ∈ {-20, 0, +20, +45}` across Palm/Side/Back — verify `0.0000` forearm MAD & clean Palm (+1×) / Side (0.2×) / Back (-1×) wrist response.
   - **Sheet 3 (`qa_03_shrug_shoulder.png`)**: Rest, R-Shrug, Both-Shrug (`-92 px`), Fixed-Sh + El90, Sh75, Sh105 — verify intact shoulder sockets and synchronized cloth lift.
   - **Sheet 4 (`qa_04_red_to_blue_reach.png`)**: Red Cheek Peace → Mid → Blue Outward Swing → Contralateral Cheek + **`SIGNAL LOST` Stress Test** (`Found=0` with extreme frozen values → `MAD < 0.2`).
   - **Sheet 5 (`qa_05_hands_3x3.png`)**: Palm / Side / Back × Open / Fist / Peace / Thumbs-Up — verify clean knuckle curl and thumb occlusion.
   - **Sheet 6 (`qa_06_back_hand_vts.png`)**: Real-world VTS Back-of-Hand poses — **Back Upright (`aZ=-10°`)**, **Back Tilt Outward (`aZ=+35°`)**, **Max Fold Stress (`Sh=85, El=105, aZ=+42°`)**, and **Back Thumbs-Up 👍 R / L / Both (`Sh=55, El=105, aZ=-40°, F1=1, F2..5=0`)** verifying both thumbs point straight UP (`12:00`) with zero eye-poke!
