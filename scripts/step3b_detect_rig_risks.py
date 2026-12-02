#!/usr/bin/env python3
"""Phase 3B (Mode B): Automatic Interference-Risk Part Detector for Articulated Arm/Shoulder Rigging.

Scans a character's repaired 3x HD PSD (or layer directory) to automatically detect parts that
can clip or interfere with articulated shoulder/arm/hand motion:
  1. Wide hat / large headwear (has_wide_hat)
     -> Enables DeformHatFollow & promotes raised forearms/hands above hat brim.
  2. Cape / cloak / shoulder mantle (has_cape_or_cloak)
     -> Auto-measures central vest/torso safe bounds (zero hardcoded character coords!) and enables
        synchronized topwear + cloak-back arm-raise follow (0.84x lift).
  3. Puffy sleeves / ruffled wide cuffs (has_puffy_sleeve_or_cuff)
     -> Enables extended rounded shoulder bulb, circular elbow joint gusset, and 3-layer split cuff
        sandwich (wide ruffle behind hand, narrow front ribbon above wrist stem).
     -> Slim/bare arms skip cuff splitting so slim sleeves are never shredded.
  4. Rigid side props / hip bags / wands overlapping cloak-back (has_rigid_side_props)
     -> Automatically extracts padded canvas exclusion bboxes so cloak-back lift never ghosts props.
  5. Outer coat / rigid chest badge (has_outer_coat_or_badge)
     -> Recommends strict interior DeformBustChest isolation.

Outputs a human-editable `rig_risk_profile.json` consumed by step4a_prep_arm_hand_assets.py
and step4b_articulated_arms_hands.py.
"""
import argparse
import json
import math
import os
import os.path as osp
import re
import numpy as np
from PIL import Image


HAT_KEYWORDS = ("hat", "headwear", "cap", "beret", "hood", "witch", "crown", "veil")
CLOAK_KEYWORDS = ("cloak", "cape", "mantle", "shawl", "poncho", "wing")
PROP_KEYWORDS = ("satchel", "bag", "pouch", "wand", "staff", "sword", "prop", "bottle", "lantern", "instrument")
BADGE_KEYWORDS = ("badge", "brooch", "card", "coat", "jacket", "vest", "blazer", "cardigan")


def _load_layers_from_psd(psd_path: str):
    from psd_tools import PSDImage

    psd = PSDImage.open(psd_path)
    cw, ch = psd.width, psd.height
    layers = []

    def walk(node):
        for child in node:
            if child.is_group():
                walk(child)
            else:
                if not child.is_visible():
                    continue
                im = child.topil()
                if im is None:
                    continue
                im = im.convert("RGBA")
                bb = (int(child.left), int(child.top), int(child.right), int(child.bottom))
                layers.append({"name": child.name, "bbox": bb, "image": im})

    walk(psd)
    return cw, ch, layers


def _load_layers_from_dir(layers_dir: str):
    manifest_p = osp.join(layers_dir, "manifest.json")
    cw, ch = 3840, 3840
    layers = []
    if osp.isfile(manifest_p):
        with open(manifest_p, "r", encoding="utf-8") as f:
            mf = json.load(f)
        cw = int(mf.get("width", cw))
        ch = int(mf.get("height", ch))
        for entry in mf.get("layers", []):
            fp = osp.join(layers_dir, entry["file"])
            if not osp.isfile(fp):
                continue
            im = Image.open(fp).convert("RGBA")
            bb = tuple(int(v) for v in entry["bbox"])
            layers.append({"name": entry["name"], "bbox": bb, "image": im})
    else:
        for fn in sorted(os.listdir(layers_dir)):
            if not fn.lower().endswith(".png"):
                continue
            im = Image.open(osp.join(layers_dir, fn)).convert("RGBA")
            bb = im.getbbox()
            if not bb:
                continue
            name = re.sub(r"^\d+_", "", osp.splitext(fn)[0])
            layers.append({"name": name, "bbox": bb, "image": im.crop(bb)})
    return cw, ch, layers


def _alpha_stats(layer: dict):
    arr = np.array(layer["image"], dtype=np.uint8)
    a = arr[..., 3] > 20
    ys, xs = np.where(a)
    x0, y0, x1, y1 = layer["bbox"]
    if len(xs) == 0:
        return {"area": 0, "bbox": [x0, y0, x1, y1], "w": 0, "h": 0}
    rx0, rx1 = int(x0 + xs.min()), int(x0 + xs.max() + 1)
    ry0, ry1 = int(y0 + ys.min()), int(y0 + ys.max() + 1)
    return {
        "area": int(len(xs)),
        "bbox": [rx0, ry0, rx1, ry1],
        "w": rx1 - rx0,
        "h": ry1 - ry0,
        "alpha_mask": a,
    }


def _measure_arm_sleeve_profile(layer: dict) -> dict:
    """Measure arm silhouette length and cross-section width ratio to detect puffy sleeves / wide cuffs."""
    st = _alpha_stats(layer)
    if st["area"] < 500:
        return {"valid": False, "width_ratio": 0.0, "cuff_flare_ratio": 0.0, "arm_length_px": 0.0}
    a = st["alpha_mask"]
    ys, xs = np.where(a)
    pts = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=1)
    mean = pts.mean(axis=0)
    centered = pts - mean
    cov = np.cov(centered.T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    major = eigvecs[:, int(np.argmax(eigvals))]
    minor = np.array([-major[1], major[0]])

    proj = centered @ major
    perp = centered @ minor
    p_lo, p_hi = float(np.percentile(proj, 2)), float(np.percentile(proj, 98))
    arm_len = max(p_hi - p_lo, 1.0)

    # Measure slice widths along arm axis (10 segments)
    widths = []
    for k in range(10):
        t0 = p_lo + (k / 10.0) * arm_len
        t1 = p_lo + ((k + 1) / 10.0) * arm_len
        sel = (proj >= t0) & (proj < t1)
        if np.count_nonzero(sel) > 30:
            w_slice = float(np.percentile(perp[sel], 97) - np.percentile(perp[sel], 3))
            widths.append(w_slice)
        else:
            widths.append(0.0)

    max_w = max(widths) if widths else 0.0
    mid_w = max(widths[3:8]) if len(widths) >= 8 else max_w
    end_w = max(widths[1], widths[8]) if len(widths) >= 9 else 0.0
    width_ratio = mid_w / arm_len
    cuff_flare_ratio = end_w / max(mid_w, 1.0)
    return {
        "valid": True,
        "arm_length_px": round(arm_len, 1),
        "max_width_px": round(max_w, 1),
        "mid_width_px": round(mid_w, 1),
        "width_ratio": round(width_ratio, 3),
        "cuff_flare_ratio": round(cuff_flare_ratio, 3),
        "bbox": st["bbox"],
    }


def _measure_vest_and_cape_bounds(topwear_layer: dict, cw: int, ch: int, has_cloak_back: bool) -> dict:
    """Detect whether topwear has lateral shoulder cape wings extending beyond the central vest,
    and automatically measure the central vest's exact safe X bounds (no hardcoded character coords!).
    """
    st = _alpha_stats(topwear_layer)
    x0, y0, x1, y1 = topwear_layer["bbox"]
    a = st["alpha_mask"]
    h, w = a.shape
    rx0, ry0, rx1, ry1 = st["bbox"]
    tw_w = max(rx1 - rx0, 1)
    tw_h = max(ry1 - ry0, 1)

    # Scan horizontal alpha runs across vertical quartiles of topwear:
    # - Central vest sits around the lower-middle torso (45%..85% of topwear height), contiguous near center!
    # - Outer cape wings appear as separate outer runs OR dramatic widening in upper-middle band!
    cx_canvas = 0.5 * (rx0 + rx1)
    central_lefts, central_rights = [], []
    split_wing_rows = 0
    sampled_rows = 0

    for frac in np.linspace(0.25, 0.85, 25):
        cy = int(round(ry0 + frac * tw_h))
        ly = cy - y0
        if ly < 0 or ly >= h:
            continue
        xs = np.where(a[ly])[0]
        if len(xs) < 10:
            continue
        sampled_rows += 1
        splits = np.where(np.diff(xs) > 12)[0]
        runs = np.split(xs, splits + 1)
        sig_runs = [r for r in runs if len(r) >= 12]
        if len(sig_runs) >= 3:
            split_wing_rows += 1
        # Find the run containing or closest to horizontal center cx_canvas
        best_run = min(sig_runs, key=lambda r: abs((x0 + 0.5 * (r[0] + r[-1])) - cx_canvas))
        rl = x0 + int(best_run[0])
        rr = x0 + int(best_run[-1])
        # Lower-middle torso rows reliably define the vest width
        if 0.45 <= frac <= 0.82:
            central_lefts.append(rl)
            central_rights.append(rr)

    if central_lefts and central_rights:
        vest_x0 = int(np.percentile(central_lefts, 20))
        vest_x1 = int(np.percentile(central_rights, 80))
    else:
        vest_x0 = int(cx_canvas - 0.22 * tw_w)
        vest_x1 = int(cx_canvas + 0.22 * tw_w)

    vest_w = max(vest_x1 - vest_x0, 1)
    wing_span_ratio = tw_w / float(vest_w)
    # Cape/mantle present if cloak-back layer exists, OR >=3 rows have 3+ separated runs (vest + 2 wings),
    # OR total topwear span is > 1.75x the central vest width!
    has_cape = bool(has_cloak_back or split_wing_rows >= 3 or wing_span_ratio >= 1.75)

    # Add small 16px safety margin outside central vest so vest buttons/edges stay 100% locked
    safe_left = max(rx0, vest_x0 - 16)
    safe_right = min(rx1, vest_x1 + 16)
    return {
        "has_cape_wings": has_cape,
        "topwear_bbox": [rx0, ry0, rx1, ry1],
        "vest_x_bounds_canvas": [safe_left, safe_right],
        "wing_span_ratio": round(wing_span_ratio, 3),
        "split_wing_rows": int(split_wing_rows),
    }


def _bboxes_overlap(b1, b2, pad: int = 24) -> bool:
    return not (b1[2] + pad < b2[0] or b2[2] + pad < b1[0] or b1[3] + pad < b2[1] or b2[3] + pad < b1[1])


def _detect_roi_edge_clip(layer: dict, min_run_px: int = 18) -> list[str]:
    """Detect straight-line alpha cuts flush against a layer's bbox boundary (e.g. see-through headwear ROI clip)."""
    arr = np.array(layer["image"], dtype=np.uint8)
    a = arr[..., 3] > 128
    if not np.any(a):
        return []
    ys, xs = np.where(a)
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    clipped = []
    # Check longest contiguous run of solid pixels along left, right, and top outer edges
    def longest_run(vec: np.ndarray) -> int:
        best = cur = 0
        for v in vec:
            if v:
                cur += 1
                if cur > best:
                    best = cur
            else:
                cur = 0
        return best

    if longest_run(a[y0:y1 + 1, x0]) >= min_run_px:
        clipped.append("left")
    if longest_run(a[y0:y1 + 1, x1]) >= min_run_px:
        clipped.append("right")
    if longest_run(a[y0, x0:x1 + 1]) >= min_run_px:
        clipped.append("top")
    return clipped


def detect_rig_risks(psd_path: str = "", layers_dir: str = "", out_json: str = "") -> dict:
    if psd_path:
        cw, ch, layers = _load_layers_from_psd(psd_path)
        source_ref = osp.abspath(psd_path)
    elif layers_dir:
        cw, ch, layers = _load_layers_from_dir(layers_dir)
        source_ref = osp.abspath(layers_dir)
    else:
        raise ValueError("Provide either psd_path or layers_dir.")

    by_lower = {l["name"].lower(): l for l in layers}

    # Locate face for scale reference
    face_layer = by_lower.get("face")
    if not face_layer:
        for l in layers:
            if "face" in l["name"].lower():
                face_layer = l
                break
    face_st = _alpha_stats(face_layer) if face_layer else {"w": int(cw * 0.14), "h": int(ch * 0.14), "area": 1, "bbox": [0, 0, 1, 1]}
    face_w = max(face_st["w"], 1)
    face_y0 = face_st["bbox"][1]

    # 1. Detect wide hat / large headwear + ROI straight-edge clips (see-through headwear crop bug!)
    hat_layers = []
    clipped_headwear = []
    max_hat_ratio = 0.0
    for l in layers:
        ln = l["name"].lower()
        if any(k in ln for k in HAT_KEYWORDS):
            st = _alpha_stats(l)
            edges = _detect_roi_edge_clip(l, min_run_px=max(18, int(cw * 0.008)))
            if edges:
                clipped_headwear.append({"name": l["name"], "clipped_edges": edges, "bbox": st["bbox"]})
            # Ignore small hairclips like headwear-r / headwear-l unless truly large
            ratio = st["w"] / float(face_w)
            extends_above_face = st["bbox"][1] < face_y0
            if ratio >= 1.38 and extends_above_face and st["area"] >= face_st["area"] * 0.35:
                hat_layers.append({"name": l["name"], "bbox": st["bbox"], "width_to_face": round(ratio, 2)})
                max_hat_ratio = max(max_hat_ratio, ratio)
    has_wide_hat = len(hat_layers) > 0
    has_clipped_headwear = len(clipped_headwear) > 0

    # 2. Detect cloak-back & topwear shoulder cape wings
    cloak_back_layer = None
    for l in layers:
        ln = l["name"].lower()
        if any(k in ln for k in CLOAK_KEYWORDS):
            cloak_back_layer = l
            break

    topwear_layer = by_lower.get("topwear")
    if not topwear_layer:
        for l in layers:
            if "topwear" in l["name"].lower():
                topwear_layer = l
                break

    cloak_st = _alpha_stats(cloak_back_layer) if cloak_back_layer else None
    vest_info = (
        _measure_vest_and_cape_bounds(topwear_layer, cw, ch, has_cloak_back=(cloak_back_layer is not None))
        if topwear_layer
        else {"has_cape_wings": cloak_back_layer is not None, "vest_x_bounds_canvas": [int(cw * 0.43), int(cw * 0.57)], "wing_span_ratio": 1.0}
    )
    has_cape_or_cloak = bool(vest_info["has_cape_wings"])

    # 3. Detect puffy sleeves & cinched ruffled cuffs from handwear-r / handwear-l
    arm_profiles = {}
    max_width_ratio = 0.0
    min_cuff_flare = 2.0
    for side in ("r", "l"):
        arm_l = by_lower.get(f"handwear-{side}") or by_lower.get(f"arm-{side}")
        if not arm_l:
            for l in layers:
                ln = l["name"].lower()
                if ("handwear" in ln or "arm" in ln) and (ln.endswith(f"-{side}") or ln.endswith(f"_{side}")):
                    arm_l = l
                    break
        if arm_l:
            prof = _measure_arm_sleeve_profile(arm_l)
            prof["layer_name"] = arm_l["name"]
            arm_profiles[side] = prof
            if prof["valid"]:
                max_width_ratio = max(max_width_ratio, prof["width_ratio"])
                min_cuff_flare = min(min_cuff_flare, prof["cuff_flare_ratio"])
    # Puffy / wide sleeve: cross-section >= 24% of arm length
    has_puffy_sleeve_or_cuff = bool(max_width_ratio >= 0.24)
    # 3-layer cuff sandwich is ONLY needed for cinched ruffled cuffs (wide puff + cinched wrist < 0.90),
    # NOT straight-rimmed bell sleeves (cuff_flare >= 0.95) or slim sleeves!
    has_cinched_ruffle_cuff = bool(has_puffy_sleeve_or_cuff and min_cuff_flare < 0.90)

    # 4. Detect rigid side props (satchel, bag, wand, sword, bottles) that could ghost behind cloak-back
    rigid_side_props = []
    cloak_exclude_bboxes = []
    for l in layers:
        ln = l["name"].lower()
        if any(k in ln for k in PROP_KEYWORDS):
            st = _alpha_stats(l)
            if st["area"] < 400:
                continue
            overlaps_cloak = bool(cloak_st and _bboxes_overlap(st["bbox"], cloak_st["bbox"]))
            rigid_side_props.append({"name": l["name"], "bbox": st["bbox"], "overlaps_cloak": overlaps_cloak})
            if overlaps_cloak:
                # Pad 28px around prop bbox so cloak-back deformer stays 100% still behind prop
                b = st["bbox"]
                cloak_exclude_bboxes.append([
                    max(0, b[0] - 28),
                    max(0, b[1] - 28),
                    min(cw, b[2] + 28),
                    min(ch, b[3] + 28),
                ])
    has_rigid_side_props = len(rigid_side_props) > 0

    # 5. Detect outer coat / rigid chest badge for strict bust isolation
    badge_or_coat_layers = []
    for l in layers:
        ln = l["name"].lower()
        if any(k in ln for k in BADGE_KEYWORDS) and ln != "topwear":
            st = _alpha_stats(l)
            if st["area"] >= 200:
                badge_or_coat_layers.append({"name": l["name"], "bbox": st["bbox"]})
    has_outer_coat_or_badge = bool(len(badge_or_coat_layers) > 0 or has_cape_or_cloak)

    profile = {
        "schema_version": "2.0",
        "source": source_ref,
        "canvas_size": [cw, ch],
        "layer_count": len(layers),
        "risks": {
            "has_wide_hat": has_wide_hat,
            "has_clipped_headwear": has_clipped_headwear,
            "has_cape_or_cloak": has_cape_or_cloak,
            "has_puffy_sleeve_or_cuff": has_puffy_sleeve_or_cuff,
            "has_rigid_side_props": has_rigid_side_props,
            "has_outer_coat_or_badge": has_outer_coat_or_badge,
        },
        "actions": {
            "enable_hat_follow": has_wide_hat,
            "forearm_above_hat": has_wide_hat,
            "enable_dynamic_forearm_draw_order": False,
            "enable_cape_arm_follow": has_cape_or_cloak,
            "enable_cloak_back_follow": bool(has_cape_or_cloak and cloak_back_layer is not None),
            "cape_lift_ratio": 0.84 if has_cape_or_cloak else 0.0,
            "enable_cuff_sandwich": has_cinched_ruffle_cuff,
            "enable_extended_shoulder_bulb": True,
            "enable_elbow_joint_node": True,
            "enable_ik_elbow_wrist_coupling": True,
            "enable_signal_lost_found_gate": True,
            "strict_bust_isolation": has_outer_coat_or_badge,
            "topwear_layer": topwear_layer["name"] if topwear_layer else "topwear",
            "cloak_back_layer": cloak_back_layer["name"] if cloak_back_layer else "",
            "vest_x_bounds_canvas": vest_info["vest_x_bounds_canvas"],
            "cloak_exclude_bboxes_canvas": cloak_exclude_bboxes,
        },
        "evidence": {
            "face_width_px": face_w,
            "hat_layers": hat_layers,
            "clipped_headwear": clipped_headwear,
            "max_hat_to_face_ratio": round(max_hat_ratio, 2),
            "topwear_vest_analysis": vest_info,
            "arm_sleeve_profiles": arm_profiles,
            "max_sleeve_width_ratio": round(max_width_ratio, 3),
            "rigid_side_props": rigid_side_props,
            "badge_or_coat_layers": badge_or_coat_layers,
        },
    }

    if out_json:
        os.makedirs(osp.dirname(osp.abspath(out_json)), exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(profile, f, ensure_ascii=False, indent=2)
    return profile


def main():
    ap = argparse.ArgumentParser(description="Auto-detect hat/cape/puffy-sleeve/prop interference risks for Mode B rigging")
    ap.add_argument("--psd", default="", help="Path to repaired 3x HD PSD")
    ap.add_argument("--layers-dir", default="", help="Alternative: path to layers_3x_repaired directory")
    ap.add_argument("--out", default="", help="Output path for rig_risk_profile.json")
    args = ap.parse_args()
    prof = detect_rig_risks(args.psd, args.layers_dir, args.out)
    print(json.dumps(prof, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
