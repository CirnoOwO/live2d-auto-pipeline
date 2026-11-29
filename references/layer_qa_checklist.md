# Phase 3: 3× HD Layer QA & Pre-Rigging Repair Checklist

Perform these visual checks **on the 3× HD PSD (`3840×3840`) BEFORE importing into Auto_Vtb**. Fixing artwork at 3× resolution avoids double work and ensures Auto_Vtb generates clean meshes and draw order on the very first import.

> **Important PSD Rule (`psd_tools`)**: Whenever rebuilding a PSD in Python, always pass `PixelLayer.frompil(img, psd, name=layer_name, top=y0, left=x0)` — NEVER `layer_name=`, or every layer silently defaults to `"Layer"` and breaks Auto_Vtb auto-recognition. Always reload and assert `layer.name` matches for every layer.

---

## 1. Eyes (`eyewhite-r/l`, `irides-r/l`, `eyelash-r/l`, `eyebrow-r/l`)

1. **Missing or incomplete sclera (`eyewhite-r/l`)**:
   - `see-through` often clips one eye's sclera or leaves a blurry outer halo.
   - Verify both `eyewhite-r` and `eyewhite-l` are symmetrical, opaque pure soft-white shapes with crisp anti-aliased contours (zero grey background smudge).
2. **Flat-topped irises (`irides-r/l`) — Downward-gaze defect**:
   - Because upper eyelashes occlude the top of the iris in neutral art, `see-through` frequently outputs flat-topped irises. When the model looks down (`ParamEyeBallY = -1.0`), a glaring white gap appears inside the eye socket!
   - **Fix**: Extend the upper ~20% of each iris into a full, rounded oval dome matching the iris color/shading. In Live2D, `irides` is clipped to `eyewhite`, so the extra top dome stays hidden at neutral and slides smoothly into view when looking down.
3. **Blurry eyelashes (`eyelash-r/l`)**:
   - Sharpen eyelash lineart and clean stray alpha specks (`alpha < 10 -> 0`) so upper/lower lash lines read crisp in close-ups.

## 2. Mouth (`mouth`)

- `see-through`'s extracted `mouth` layer is often tiny, muddy, or just a closed line that stretches poorly when Auto_Vtb synthesizes open-mouth lip meshes (`ArtMeshMouth_lip_0/1`).
- **Fix**: Replace `mouth` at 3× resolution with a clean petite anime open-mouth asset (roughly `55–70 px` wide on a `3840×3840` canvas):
  - Soft berry/rose inner mouth cavity
  - Subtle ivory upper teeth highlight strip
  - Warm coral-pink lower tongue curve
  - Clean alpha silhouette so Auto_Vtb's auto-lip generator creates neat closed-to-open transitions.

## 3. Face, Chin Outline, Ears & Neck (`face`, `ears-r/l`, `neck`)

1. **Continuous chin outline**:
   - `see-through` sometimes erodes the bottom tip of the chin lineart, leaving a pale gap between `face` and `neck`.
   - **Fix**: Inspect `face` over `neck` at 3× zoom; restore a smooth, continuous, uniform-width chin contour stroke across the jaw tip.
2. **Cheek/ear grey artifacts**:
   - Check the outer edges of `face` and both `ears-r` / `ears-l` for leftover hair shadow blocks or grey mud. Clean alpha and inpaint clean skin tone.
3. **Neck extension**:
   - Ensure `neck` extends slightly upward under the chin and slightly downward behind the shirt collar so head tilt/nod (`ParamAngleY/Z`) never exposes a gap.

## 4. Clothing & Accessories (`bottomwear`, `skirt-back`, `waist`, `topwear`, `headwear-r/l`, custom logos/badges)

1. **Waist gap patch (`waist`)**:
   - Add or verify a `waist` overlap patch behind `topwear` / `bottomwear` so breathing and body Z-tilt never open a transparent crack at the belt line.
2. **Skirt front/back split (`bottomwear` + `skirt-back`)**:
   - If legs (`legwear`) poke over or awkwardly behind a single flat skirt layer, split the rear inner hem into a dedicated `skirt-back` layer placed **below** `legwear` in PSD painter order, while `bottomwear` (front skirt) sits **above** `legwear`.
3. **Accessories & custom emblems (`headwear-r/l`, badges, hairpins)**:
   - Compare every hairclip, antenna, earring, and chest badge against the original character reference.
   - Replace degraded or mis-generated small props directly at 3× resolution (e.g., native high-res vector/logo render downscaled cleanly to 3×).
   - Remove any duplicate prop fragments left by `see-through` (e.g., stray `headwear` scraps baked into `front hair` or duplicated on another layer).

## 5. Mandatory Pre-Import Composite Check

Render a full-canvas composite (with `irides` masked by `eyewhite`) plus 3× close-up crops of:
- Eyes & eyebrows
- Mouth & chin outline
- Ears & hair accessories
- Chest badge / collar / waist / skirt-leg boundary

Inspect visually via `read_file` before opening the 3× HD PSD in **Auto_Vtb**.
