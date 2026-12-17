# Custom Anime Expression Pack & `.psd2live` Anti-OOM Compaction Playbook (v2.3)

This optional add-on playbook applies to **any execution mode (Mode A / Mode B / Mode D)** whenever a user asks to replace Auto_Vtb's generic built-in expressions with custom hand-crafted anime overlays (e.g., Star Eyes, Blush, Gloom Shadow, Tears, Happy Crescent Eyes, Sweatdrop, Angry Vein, Dizzy Spirals, Heart Eyes), or when a long iterative MCP rigging session causes `.psd2live` save freezes or `Java heap space` OOM crashes.

---

## 1. `Java heap space` Anti-OOM Dual-Guard (Auto `-Xmx` Floor + Lossless `.psd2live` Compaction)

### Why It Happens
Every `psd2live` MCP mutation (`keyform_set`, `rig_transform`, `layer_add_from_asset`, etc.) appends a full revision snapshot JSON (`~7–9 MB` uncompressed) inside `workspace/<projectId>/history/snapshots/`. After hundreds or thousands of iterative calls, a `.psd2live` archive can bloat to `1.5–2.5 GB` compressed — expanding to **`15–20+ GB` uncompressed** when Auto_Vtb loads or saves it, triggering `Java heap space` OOM crashes or 10+ minute save hangs even if `-Xmx` is raised to `14g`.

### Guard 1 — Automatic RAM-Aware JVM `-Xmx` Floor (`step4_auto_vtb_bridge.py`)
`ensure_auto_vtb_cfg_workspace()` (invoked automatically on `auto_vtb_launch` / `project_open`) inspects host physical RAM and ensures `Auto_Vtb/app/Auto_Vtb.cfg` has an adequate `-Xmx` floor (`>= 32 GB` RAM → `-Xmx12g`, `>= 24 GB` → `-Xmx10g`, `>= 16 GB` → `-Xmx8g`, never downgrading a higher user-configured value).

### Guard 2 — Lossless `.psd2live` History Compaction (`pipeline_compact_psd2live`)
Run before starting a major new add-on session, whenever `.psd2live` exceeds `~500 MB` / `>200` history nodes, or immediately after any `Java heap space` OOM / save hang:
```bash
python scripts/step4d_expressions_and_compact.py compact-psd2live \
  --input <CHAR_DIR>/project/<Model>_v2.psd2live \
  --output <CHAR_DIR>/project/<Model>_v3_compact.psd2live
```
- Retains **100%** of the current rig state (HEAD snapshot, all layers, meshes, deformers, parameters, keyforms, physics, source PSD, images, assets, blobs, `workspace.json`).
- Collapses all obsolete historical snapshots down to a single clean root HEAD node (`parentId` removed, `nodeOrder: [headNodeId]`), optionally prunes cached `views/` & `view-images/`, recalculates every SHA-256 entry in `manifest.json`, and verifies zip integrity via `zipfile.testzip()`.
- Typical result: **`2,069 MB` zip (`20.28 GB` uncompressed, 2,778 snapshots) → `352 MB` zip (`435 MB` uncompressed, 1 clean root node) — 48× lower RAM footprint**, opening and saving in seconds.

---

## 2. Custom Anime Expression Pack Architecture (9 Classic Expressions)

### Pre-Flight Face Inspection
1. Render the isolated face without eyes (`include_layer_ids=["face#..."]`) to confirm the skin layer underneath both eyes is clean and uninterrupted (required for full-eye-replacement expressions such as Happy Crescent Eyes and Dizzy Spirals).
2. Draw all expression overlays at **4× supersampling** with premultiplied-alpha downsampling (`INTER_AREA`) so strokes have razor-sharp anime anti-aliasing and zero halo fringes.
3. For **Happy Crescent Eyes (`^ ^` / `◠ ◠`)**, use a **clean, smooth upward-curving parabolic/circular rainbow arch** matching the character's native dark-brown eyelash tone (plus subtle warm inner core). Avoid wavy S-curve outer wing hooks or dark floating double-eyelid crease lines that look uncanny when animated.
4. For **Gloom Shadow (`黑脸 / 阴脸`)**, clip a **wide, velvety cool dark violet-slate upper-face shadow** (`RGB≈32,22,52`, `alpha≈0.68`) strictly to the `face` silhouette covering from the top of the forehead all the way down across both brows and eyes to just above the nose bridge (with a smooth `~48 px` cosine-feathered horizontal lower edge fading into the warm cheeks). Avoid noisy vertical black bars over bright bangs — let the bangs pop cleanly in front of the shadowed upper face!

### Safe Layer Import, Empty Semantic Tag Map & Deformer Routing
- **Verified Auto_Vtb Empty Semantic Tag Zero-Shift Map** (`SemanticTag.class`):
  Use an **empty** semantic tag for each post-rig add-on family to guarantee **0 base-rig mesh ID shifts** regardless of draw order:
  - `eyewear` — paired iris/cheek overlays (`side="right"`/`"left"`) + unique unsided 1-CC wide upper-face shadow (`side="none"` → `ArtMeshEyewear`)
  - `face_detail` — eye-socket overlays mounted directly inside `DeformEyeShapeR/L` (`exp-tears-r/l`, `exp-tears-happy-r/l`, `exp-happy-r/l`, `exp-dizzy-r/l`)
  - `earwear` — art-style-matched replacement ears mounted directly inside `DeformEarOcclusionR/L`
  - `side_hair` — 3-plane mid-depth side-hair locks placed `below front hair` (above `exp-gloom-shadow`, `face`, `ears`)
  - `mid_hair`, `ahoge`, `extra` — additional unused head/body add-on slots
  - Passing explicit `side="right"` or `side="left"` (instead of `side="none"`) **prevents Auto_Vtb's bilateral auto-splitter** from breaking multi-component overlays (like Star Eyes with 2 mini sparkles, or Tears with pool + hanging drop) into `:r`/`:l` sublayers!
- **CRITICAL — `DeformEyeShapeR/L` vs `DeformEyes` (And the `object_edit(bind, space="local")` Trap!)**:
  - Auto_Vtb's native `eyewhite` & `eyelash` live inside **`DeformEyeShapeR` / `DeformEyeShapeL`** (each carries a 9-pose `ParamAngleX × ParamAngleY` 3D eye-socket warp!), whereas their grandparent `DeformEyes` has **NO** `AngleX × AngleY` eye-socket pitch warp. Placing tears, happy crescents, or dizzy spirals on `DeformEyes` causes tears to **drift upward across the eyeball** when looking down (`AngleY=-30`) or drop onto the cheek when looking up (`AngleY=+30`)!
  - **NEVER** migrate an existing mesh from `DeformEyes` to `DeformEyeShapeR/L` via `object_edit(action="bind", space="local")` — Auto_Vtb preserves the old normalized `(0..1)` UV coordinates inside the much smaller child warp, shrinking and teleporting the mesh! Always **mute** the obsolete mesh (`opacity=0.0` across all keys) and **natively import** the PNG via `layer_add_from_asset(..., semantic_tag="face_detail", parent_deformer_id="DeformEyeShapeR"/"DeformEyeShapeL")`.
- **Parent Deformer & Draw-Order Placement (Symmetrical Composite & 3D Eye-Socket Lock)**:
  | Expression / Head Add-on Category | Example Layers | Parent Deformer | Draw-Order Insertion | Why |
  | :--- | :--- | :--- | :--- | :--- |
  | **Iris-inside overlays** | `exp-star-r/l`, `exp-heart-r/l`, `exp-gloom-eye-r/l` | `DeformEyeGazeR` / `DeformEyeGazeL` | `above` `irides-r` / `irides-l` | Tracks eyeball gaze (`ParamEyeBallX/Y`) naturally |
  | **Eye-socket replacements & tears** | `exp-happy-r/l`, `exp-dizzy-r/l`, `exp-tears-r/l`, `exp-tears-happy-r/l` | **`DeformEyeShapeR` / `DeformEyeShapeL`** *(via `face_detail`)* | `above` `eyelash-r` / `eyelash-l` | Inherits native 9-pose 3D eye-socket pitch/yaw warp — **0 px drift** at `AngleY=±30` / `AngleX=±45`! |
  | **Cheek blush** | `exp-blush-r/l` | `DeformFaceContour` | `above` `face` | Stacks cleanly underneath eyes & lower cheek shadow transition |
  | **Wide upper-face gloom shadow** | `exp-gloom-shadow` (`side="none"`, 1-CC) | `DeformFaceContour` | **`below` `front hair`** *(ABOVE ALL R/L eye expressions!)* | Shades BOTH L/R eyes, happy arcs, dizzy spirals & tears 100% symmetrically while bright bangs stay crisp in front! |
  | **Over-bangs anime symbols** | `exp-sweat`, `exp-angry` | `DeformHeadContainer` | `above` `front hair` (below hairpins/hat) | Follows 3D head rotation cleanly on top of bangs |
  | **Art-style replacement ears** | `ears-r/l-v2` (`earwear`) | `DeformEarOcclusionR` / `DeformEarOcclusionL` | `above` muted `ears-r/l` | Keeps native 3D ear occlusion on yaw turns with 0 base-rig mesh shifts |
  | **3-plane mid-depth side hair** | `side-hair-r/l` (`side_hair`) | `DeformSideHairR/L3D` → `DeformSideHairR/LPhys` | `below` `front hair` *(above `gloom-shadow`/`face`/`ears`)* | True 3-plane `Front > Side > Back` side-view parallax while bright side locks stay un-darkened under Gloom |

---

## 3. Five Mandatory Rigging Laws (Blink Containment, Blink-Proof Hiding, Slot-Swap Audit, Composite Mutex & Adaptive/Blink-Hug Tears)

### Law 1 — Blink Containment for Iris-Inside Overlays (Zero Poke-Out When Blinking!)
Iris overlays placed in `DeformEyeGazeR/L` do NOT inherit `ArtMeshIrides`'s native clipping mask automatically. If left with only a 1D `ParamExp*` opacity axis, stars and hearts will **poke straight out of closed eyelids** whenever the user blinks!

**Mandatory Fix (`step4d_expressions_and_compact.py bind-blink-guards`)**:
1. Bind **`rig_transform`** vertical squash toward the closed-eyelid pivot (`pivot=[0.5, 0.72]`) on `ParamEyeROpen` (for `-r`) / `ParamEyeLOpen` (for `-l`):
   - `Open = 1.00`: `scale=[1.00, 1.00], dy=0.00`
   - `Open = 0.65`: `scale=[0.99, 0.72], dy=+0.04`
   - `Open = 0.40`: `scale=[0.95, 0.42], dy=+0.09`
   - `Open = 0.25`: `scale=[0.90, 0.18], dy=+0.13`
   - `Open = 0.00`: `scale=[0.85, 0.04], dy=+0.15`
2. Bind a **2D opacity grid** `(ParamExp*, ParamEyeL/ROpen)` across `[0.0, 0.175, 0.25, 0.40, 0.65, 1.0]`:
   - `ParamExp* = 0.0` → `0.0` at all 6 keys.
   - `ParamExp* = 1.0` → `1.0` at `1.0/0.65`, `0.80` at `0.40`, `0.30` at `0.25`, **`0.0` at `0.175` and `0.0`**.

### Law 2 — Blink-Proof Native Eye Hiding (Zero Native-Eye Bleed-Through!)
Auto_Vtb's native `ArtMeshEyewhiteR/L` and `ArtMeshIridesR/L` ALREADY carry a 5-key opacity axis on `ParamEyeL/ROpen` (`[0.0, 0.1, 0.175, 0.25, 1.0]`). Setting `opacity = 0.0` at only the default `Open = 1.0` leaves `Open = 0.25 / 0.175 / 0.1` untouched — causing original eyes to **fade right back in behind Happy Crescent or Dizzy eyes whenever the user blinks**!

**Mandatory Fix**: Always inspect `object_get` for the exact `ParamEyeL/ROpen` opacity keys and zero **EVERY SINGLE ONE** (`[0.0, 0.1, 0.175, 0.25, 1.0]`) across all active states `(Happy=1, Dizzy=0)`, `(Happy=0, Dizzy=1)`, `(Happy=1, Dizzy=1)` on all 4 meshes (`eyewhite-r/l`, `irides-r/l`).

### Law 3 — Display-ID Slot-Swap Audit & Delta-Protected Mute Rule
Auto_Vtb numbers `ArtMeshEyewearR*` / `L*` sequentially by draw order and attaches both channel AND geometry delta tables to display IDs.
- **NEVER `layer_soft_delete` an `ArtMeshEyewearR/L*` mesh sitting ABOVE another `ArtMeshEyewearR/L*` mesh that already carries `rig_transform` geometry deltas** (shifting IDs triggers `position deltas size mismatch`!). Mute the obsolete mesh (`opacity = 0.0` across all keys) instead, or put single-CC face-wide overlays on the unique unsided `side="none"` slot (`ArtMeshEyewear`).
- After any layer replacement, snapshot before/after mesh IDs and inspect `object_get` channels + live renders of ALL sibling expressions.

### Law 4 — Composite Expression Symmetry & All-Pairs Mutual Exclusion (Zero Ghost Blobs or Collisions!)
When users stack multiple expressions simultaneously (e.g., **Gloom + Happy Crescent** for a yandere smile, **Gloom + Dizzy**, **Gloom + Heart Eyes**, **Happy + Tears**, or pressing **Star** then **Heart**), four hidden composite failures occur unless guarded at both rig and `.exp3.json` level:
1. **Hide `exp-gloom-eye-r/l` under `HappyEye` & `Dizzy`**: Even though `ParamExpGloom` stays `1.0` so the dramatic upper-face shadow remains active during `Gloom + Happy` or `Gloom + Dizzy`, the iris-darkening ovals (`exp-gloom-eye-r/l`) MUST bind a 4D opacity table `(ParamExpGloom, ParamEyeOpen, ParamExpHappyEye, ParamExpDizzy)` that zeros them across ALL 6 blink keys whenever `ParamExpHappyEye == 1.0` OR `ParamExpDizzy == 1.0` — otherwise two dark oval blobs float behind the smile arcs / dizzy spirals!
2. **Symmetrical Shadow Draw Order (`below front hair`)**: NEVER insert `exp-gloom-shadow` `above eyelash-l` if `happy-r` / `dizzy-r` / `tears-r` were inserted `above eyelash-r` (below `eyelash-l`) — that splits R & L eyes across the shadow plane (one eye dark, one eye bright!). Always insert `exp-gloom-shadow` directly **`below front hair`** (above ALL L & R eye expressions) for 100% left-right symmetry.
3. **Dual-Layer `Star ↔ Heart` & `Happy ↔ Dizzy` Mutual Exclusion**:
   - `.exp3.json` level: `star_eye` overwrites `ParamExpHeartEye=0.0` (and vice versa), `happy_eye` overwrites `ParamExpDizzy=0.0` (and vice versa).
   - Rig level (`step4d_expressions_and_compact.py bind-blink-guards` via `hide_when_params` & `yield_mutex_pairs`): `exp-dizzy-r/l` yields to `HappyEye` at `(1,1)->0.0`, and `exp-heart-r/l` yields to `StarEye` at `ParamExpStarEye==1.0` across all blink keys — zero overlap even if both parameters are driven simultaneously!

### Law 5 — Expression-Adaptive Happy Tears & Blink-Hug Waterline Tears
Straight horizontal open-eye tear pools look detached and floating when stacked with curved `◠ ◠` **Happy Crescent Eyes** (`笑哭`) or when the user blinks (`ParamEyeOpen = 0.0`):
1. **Curved Happy-Eye Tear Variant (`exp-tears-happy-r/l`)**: Draw a 4× supersampled curved tear arch hugging the exact underside of the `◠` happy-eye curve with a `0 px` gap + seamless liquid-union outer teardrop, import into `DeformEyeShapeR/L` on `semantic_tag="face_detail"`, and cross-switch on `(ParamExpTears, ParamExpHappyEye)` via `bind-blink-guards` (`adaptive_pair_switches`): normal tears show at `(1, 0)`, happy-fitted tears show exclusively at `(1, 1)`.
2. **Blink-Hug Lift on Normal Tears**: Bind `blink_hug_overlays` (`dy_closed=-0.40, sy_closed=0.88` at `ParamEyeOpen=0.0`) on normal `exp-tears-r/l` so closing eyes smoothly lifts the tear meniscus to hug the closed eyelash seam with zero air gap.

---

## 4. 3D Head, Ears, Hair, Mid-Depth Side Hair & Airtight Wide-Hat Polish (`polish-head-3d`)

Auto_Vtb's default head rigging often leaves flat 2D side-views, detached back hair, static hairpins, low-res generic ears, or rigid flat wide-brimmed hats. Use `scripts/step4d_expressions_and_compact.py polish-head-3d` (and the zero-shift empty semantic tags above) to upgrade any rigged model cleanly:

```bash
python scripts/step4d_expressions_and_compact.py polish-head-3d \
  --back-physics-scale 0.68 \
  --side-hair-r-layer agent:side-hair-r --side-hair-l-layer agent:side-hair-l \
  --hat-front-layer headwear#33 --hat-back-layer agent:hat-back-v9 \
  --hat-seam-y 0.30 --hat-seam-tilt 0.36 --hat-cone-start-u 0.28
```

1. **Art-Style-Matched 4× Ear Replacement (`earwear`)**:
   - Sample exact `face` jawline stroke color/width and warm skin tones; paint 4× supersampled `ears_r/l_v2.png` with a `~24 px` cheek-tuck margin so `AngleX = ±45°` turns never expose a gap behind the jaw.
   - Mute old `ears-r/l` (`opacity=0.0`, never delete) and natively import replacements on empty `semantic_tag="earwear"` under `DeformEarOcclusionR/L` (0 shifts).
2. **3D Cylindrical Hair & Hairpin Head-Wrap Overhaul**:
   - Drops scalp-sliding `ParamHeadOX/OY/OZ` axes (collapsing 243-cell 5D bloat) from `DeformHairFrontFollow` & `DeformHairBackFollow`.
   - Rebuilds exact symmetric 9-pose (`ParamAngleX × ParamAngleY`) cylindrical wrap on `DeformHairFrontFollow` (fixes inverted outer-column cheek rips), `DeformHairBackFollow` (tucks far side smoothly behind turned cheek, wraps near side WITH the skull to eliminate detachment gaps), and `DeformPair_Headwear` (locks hairpins to exact temple-wrap motion), plus tightens `DeformHairBackPhysics` sway (`0.68×`, root-locked).
3. **3-Plane Mid-Depth Side Hair (`side_hair`)**:
   - Paint 4× side locks matching the character's hair gradient and import on empty `semantic_tag="side_hair"` directly `below front hair`.
   - `polish-head-3d` auto-reads each mesh's `localBounds` inside `DeformHeadContainer` and builds `DeformSideHairR/L3D` → `DeformSideHairR/LPhys` (near side sweeps over ear & widens `+18%` for true `Front > Side > Back` parallax; far side cosine-foreshortens; roots locked with gentle tip sway on `ParamHairFront`).
4. **Airtight Seam-Locked 3D Wide-Brimmed Hat (`0.000 px` Front/Back Brim Gap)**:
   - Creates `DeformHatFront3D` → `DeformHatFrontPhys` and `DeformHatBack3D` under `DeformHeadContainer` (`warp_create` creates a `6×5` lattice spanning full `[0..1, 0..1]` of `DeformHeadContainer`; always evaluate continuous `(u, v)` functions over any `rows × cols`).
   - Both front and back warps share an **identical `brim_front_delta(u, ax, ay)`** across a `±0.09` **seam-lock plateau** around `v_seam(u)` (with `cone_mask` preventing wing damping where no cone exists) — guaranteeing `0.000 px` seam opening across all 9 pitch/yaw angles, dramatic brim dip/lift, cone pitch foreshortening, opposite starry/underside dome opening, and brim-locked tip bounce on `ParamHairBack`.
5. **Silent Background Save Tip**:
   - Call `psd2live.project_save({"expected_history_head_node_id": head})` to write `.psd2live` silently in the background without stealing OS window focus (unlike GUI `Ctrl+S`). For large histories, verify disk completion via `zipfile.testzip()`.

---

## 5. Packaging, VTube Studio `RawKey` Hotkeys & Mandatory Live QA

Use `pipeline_inject_custom_expressions` (or `step4d_expressions_and_compact.py inject-expressions`) after exporting and renaming:
- **Verified VTube Studio Key Names (`UnityRawInput.RawKey`)**:
  - Modifier: **`"Alt"`** (matches VTS's normalized saved format)
  - Main-row top keyboard digits `0..9`: **`"N0"` .. `"N9"`** *(NOT `"Alpha0"`..`"Alpha9"`!)*
  - Numpad digits `0..9`: **`"Numpad0"` .. `"Numpad9"`**
  - Clear all expressions: `Action: "RemoveAllExpressions"` bound to **`Alt + N0`** (`Alt+0`)
- **Mandatory Live Render Verification Before Export**:
  - Render ALL 9 expressions + multi-stop blink sweep (`Open = 1.0, 0.50, 0.25, 0.0`) for Star, Heart, Gloom, Happy Crescent, Dizzy, and Tears + **12-pose 3D pitch/yaw tear-lock check (`AngleX=±45, AngleY=±30`)** + **12-combo composite matrix** (`Gloom+Happy+Blush`, `Gloom+Dizzy`, `Gloom+Heart`, `Gloom+Star`, `Gloom+Tears`, `Gloom+Happy@Open=0.25`, `Star+Heart` mutex, `Happy+Dizzy` mutex, `Happy+Tears` fitted arc, 3D head/hair/hat 9-pose sweep, Gamepad stacking).
  - Run `pipeline_rename_validate` (`Live2DCubismCore.dll` full-parameter canary sweep) on the final deployed model directory.
