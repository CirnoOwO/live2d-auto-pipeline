#!/usr/bin/env python3
"""Phase 4A (Mode B): Generalized Arm Segmentation & Skin-Matched 3-View Hand Asset Builder.

Subcommands:
  prep-arms  : Auto-detects bare hand pixels at the distal cuff end (preserves curved/diagonal bell & blazer
               cuffs cleanly!), auto-estimates shoulder/elbow/wrist joints, builds:
               - arm_upper_{side}.png      (with extended rounded shoulder-socket bulb!)
               - arm_elbow_joint_{side}.png (color-sampled circular elbow gusset!)
               - arm_forearm_{side}.png    (cleanly stripped of old bare hand!)
               - arm_cuff_front_{side}.png (ONLY when risk_profile enables cuff_sandwich for wide/ruffled sleeves!)
               - qa_arm_prep_{side}.png    (visual QA sheet with joint dots + elbow bend check!)
  prep-hands : Builds 3-view (Palm / 3/4 Side / Back) 6-part (palm + 5 fingers) canvas-aligned PNGs
               with automatic skin-tone palette matching sampled directly from the character's own bare hand!
"""
import argparse
import json
import math
import os
import os.path as osp
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage


NORM_WRIST = (0.465, 0.871)
NORM_PALM = (0.465, 0.584)
NORM_FINGERS = [
    ("finger1_thumb", (0.687, 0.607), (0.982, 0.455), [(0.657, 0.567), (0.727, 0.526), (0.886, 0.399), (1.0, 0.399), (1.0, 0.522), (0.835, 0.685), (0.702, 0.674)]),
    ("finger2_index", (0.623, 0.421), (0.756, 0.079), [(0.558, 0.444), (0.564, 0.365), (0.672, 0.028), (0.820, 0.028), (0.805, 0.219), (0.716, 0.455), (0.635, 0.472)]),
    ("finger3_middle", (0.480, 0.399), (0.470, 0.013), [(0.402, 0.433), (0.402, 0.354), (0.391, 0.0), (0.569, 0.0), (0.569, 0.365), (0.558, 0.433), (0.480, 0.452)]),
    ("finger4_ring", (0.337, 0.425), (0.199, 0.081), [(0.278, 0.445), (0.155, 0.219), (0.133, 0.028), (0.303, 0.028), (0.406, 0.365), (0.406, 0.440), (0.332, 0.463)]),
    ("finger5_pinky", (0.225, 0.497), (0.022, 0.270), [(0.0, 0.219), (0.140, 0.219), (0.281, 0.433), (0.288, 0.517), (0.214, 0.551), (0.118, 0.528), (0.0, 0.382)]),
]
NORM_PALM_POLY = [
    (0.174, 0.511), (0.270, 0.452), (0.337, 0.418), (0.406, 0.393),
    (0.480, 0.391), (0.564, 0.388), (0.628, 0.413), (0.688, 0.447),
    (0.721, 0.548), (0.780, 0.629), (0.761, 0.730), (0.657, 0.854),
    (0.657, 1.000), (0.273, 1.000), (0.273, 0.854), (0.185, 0.697),
]


def _detect_distal_bare_hand(arr: np.ndarray, side: str):
    """Detect the distal bare-skin hand pixels at the bottom-outer end of handwear-r/l.

    Returns (hand_mask_bool, wrist_xy, skin_rgb_median, hand_span_px).
    Works cleanly on dark cyber bell sleeves, navy blazers, plaid cuffs, and pale cream sleeves!
    """
    h, w = arr.shape[:2]
    alpha = arr[..., 3] > 25
    ys, xs = np.where(alpha)
    y_min, y_max = float(ys.min()), float(ys.max())
    h_span = max(y_max - y_min, 1.0)

    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    # Pinkish-fair anime skin heuristic: separates bare skin (G-B < 22, R > 185) cleanly from tan/beige/khaki cuffs (G-B >= 24)!
    is_skin = alpha & (r > 185) & (g > 135) & (b > 125) & (r >= g + 4) & ((g - b) < 22) & ((r + g + b) > 460)
    distal_zone = np.zeros((h, w), dtype=bool)
    distal_zone[int(y_min + 0.74 * h_span):, :] = True
    cand = is_skin & distal_zone

    if np.count_nonzero(cand) > 80:
        # Bridge narrow dark line-art gaps between fingers so the ENTIRE hand merges into ONE component!
        bridged = ndimage.binary_closing(cand, iterations=6) & alpha & distal_zone
        labeled, n_comp = ndimage.label(bridged)
        tip_x = float(xs.min()) if side == "r" else float(xs.max())
        tip_y = y_max
        best_lbl, best_score = 1, 1e18
        for lbl in range(1, n_comp + 1):
            m = labeled == lbl
            if np.count_nonzero(m) < 80:
                continue
            cy, cx = np.where(m)
            # Score by proximity to very bottom-outermost arm tip
            d = math.hypot(float(cx.mean()) - tip_x, float(cy.mean()) - tip_y)
            if d < best_score:
                best_score = d
                best_lbl = lbl
        hand_blob = labeled == best_lbl
        skin_core = hand_blob & cand
        skin_rgb = np.percentile(arr[skin_core, :3], 60, axis=0).tolist() if np.any(skin_core) else [246.0, 212.0, 198.0]
        sy_h, sx_h = np.where(hand_blob)
        hand_span = max(float(sx_h.max() - sx_h.min()), float(sy_h.max() - sy_h.min()), 80.0)

        # Estimate upper arm direction from sleeve centroid -> hand centroid
        mid_sel = (ys >= y_min + 0.35 * h_span) & (ys <= y_min + 0.65 * h_span)
        mx, my = float(np.median(xs[mid_sel])), float(np.median(ys[mid_sel]))
        hx, hy = float(np.mean(sx_h)), float(np.mean(sy_h))
        dx, dy = hx - mx, hy - my
        dlen = max(math.hypot(dx, dy), 1.0)
        ux, uy = dx / dlen, dy / dlen

        # Find exact proximal cuff-to-hand line along arm axis (ux, uy)
        h_proj = (sx_h - mx) * ux + (sy_h - my) * uy
        s_wrist = float(np.percentile(h_proj, 4))
        prox = h_proj <= (s_wrist + 14.0)
        wx = float(np.median(sx_h[prox]))
        wy = float(np.median(sy_h[prox]))

        # Remove the entire hand_blob + its dark outlines + any stray whisker outlines past s_wrist + 5px!
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        all_proj = (xx - mx) * ux + (yy - my) * uy
        dil = ndimage.binary_dilation(hand_blob, iterations=5) & alpha
        hand_mask = hand_blob | (dil & (all_proj >= s_wrist - 3.0)) | (alpha & (all_proj >= s_wrist + 5.0))
        return hand_mask, (wx, wy), [round(float(v), 1) for v in skin_rgb], round(hand_span, 1)

    sel = ys >= (y_min + 0.80 * h_span)
    wx, wy = float(np.median(xs[sel])), float(np.median(ys[sel]))
    return np.zeros((h, w), dtype=bool), (wx, wy), [248.0, 218.0, 204.0], 180.0


def _estimate_sleeve_joints(sleeve_alpha: np.ndarray, wrist_xy, side: str):
    """Auto-estimate (shoulder, elbow) along the sleeve centerline above wrist_xy."""
    ys, xs = np.where(sleeve_alpha > 25)
    y_min, y_max = float(ys.min()), float(ys.max())
    h_span = max(y_max - y_min, 1.0)

    def band_center(f0, f1):
        sel = (ys >= y_min + f0 * h_span) & (ys <= y_min + f1 * h_span)
        if not np.any(sel):
            return float(xs.mean()), float(ys.mean())
        return float(np.median(xs[sel])), float(np.median(ys[sel]))

    sh = band_center(0.06, 0.15)
    el = band_center(0.46, 0.56)
    return sh, el, wrist_xy


def _build_one_arm(
    side: str,
    arm_png: str,
    canvas_bbox: list[int],
    out_dir: str,
    joints=None,
    enable_shoulder_bulb: bool = True,
    enable_cuff_sandwich: bool = False,
    cuff_flare_ratio: float = 0.6,
    strip_hand_end: bool = True,
) -> dict:
    im = Image.open(arm_png).convert("RGBA")
    w, h = im.size
    arr = np.array(im, dtype=np.float32)
    alpha = arr[..., 3]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    hand_mask, det_wrist, skin_rgb, hand_span = _detect_distal_bare_hand(arr, side)

    sleeve_alpha = alpha.copy()
    if strip_hand_end and np.any(hand_mask):
        # Smooth 1.5px feather on the exact bare-hand mask boundary -> preserves diagonal bell & plaid cuffs!
        keep = 1.0 - ndimage.gaussian_filter(hand_mask.astype(np.float32), sigma=1.2)
        sleeve_alpha = sleeve_alpha * np.clip(keep, 0.0, 1.0)
        bin_mask = sleeve_alpha > 20
        labeled, n_comp = ndimage.label(bin_mask)
        if n_comp > 1:
            sizes = ndimage.sum(bin_mask, labeled, range(1, n_comp + 1))
            sleeve_alpha = np.where(labeled == int(np.argmax(sizes)) + 1, sleeve_alpha, 0.0)

    if joints is None:
        shoulder_xy, elbow_xy, wrist_xy = _estimate_sleeve_joints(sleeve_alpha, det_wrist, side)
    else:
        shoulder_xy, elbow_xy, wrist_xy = joints

    sx, sy = shoulder_xy
    ex, ey = elbow_xy
    wx, wy = wrist_xy

    sleeve_arr = arr.copy()
    sleeve_arr[..., 3] = sleeve_alpha

    # Axes
    vx, vy = ex - sx, ey - sy
    vlen = max(math.hypot(vx, vy), 1.0)
    ux, uy = vx / vlen, vy / vlen  # shoulder -> elbow
    fwx, fwy = wx - ex, wy - ey
    fwlen = max(math.hypot(fwx, fwy), 1.0)
    fux, fuy = fwx / fwlen, fwy / fwlen  # elbow -> wrist
    fpx, fpy = -fuy, fux

    proj = (xx - ex) * ux + (yy - ey) * uy
    dist_el = np.hypot(xx - ex, yy - ey)
    band = (sleeve_alpha > 128) & (np.abs(proj) < 18)
    perp = np.abs((xx - ex) * (-uy) + (yy - ey) * ux)
    elbow_r = float(np.percentile(perp[band], 94)) if band.any() else max(w * 0.14, 60.0)

    # 1. UPPER ARM (+ extended rounded shoulder-socket bulb matching local sleeve color!)
    upper_half = np.clip((-proj + 12.0) / 24.0, 0.0, 1.0)
    upper_cap = np.clip((elbow_r * 0.95 - dist_el) / 14.0, 0.0, 1.0)
    upper_mask = np.maximum(
        upper_half * np.where(proj <= 18, 1.0, 0.0),
        upper_cap * np.clip((-proj + elbow_r * 0.55) / 26.0, 0.0, 1.0),
    )
    up_src = sleeve_arr.copy()
    up_src[..., 3] = np.clip(sleeve_alpha * upper_mask, 0, 255)

    if enable_shoulder_bulb:
        pad_in = int(round(max(elbow_r * 1.4, 150)))
        pad_t = int(round(max(elbow_r * 0.8, 90)))
        pad_l = 0 if side == "r" else pad_in
        pad_r = pad_in if side == "r" else 0
        uw, uh = w + pad_l + pad_r, h + pad_t
        up_canvas_bb = [canvas_bbox[0] - pad_l, canvas_bbox[1] - pad_t, canvas_bbox[2] + pad_r, canvas_bbox[3]]
        up_arr = np.zeros((uh, uw, 4), dtype=np.float32)
        up_arr[pad_t:pad_t + h, pad_l:pad_l + w] = up_src

        sh_sample = (up_src[..., 3] > 200) & (np.hypot(xx - sx, yy - sy) < max(elbow_r * 1.2, 120))
        sh_rgb_mid = np.percentile(arr[sh_sample, :3], 55, axis=0) if sh_sample.any() else np.array([60.0, 60.0, 75.0])
        sh_rgb_dark = np.percentile(arr[sh_sample, :3], 18, axis=0) if sh_sample.any() else np.array([40.0, 40.0, 55.0])
        sh_rgb_hi = np.percentile(arr[sh_sample, :3], 85, axis=0) if sh_sample.any() else np.array([90.0, 90.0, 105.0])
        outline_rgb = np.clip(sh_rgb_dark * 0.35, 12, 75)

        uyy, uxx = np.mgrid[0:uh, 0:uw].astype(np.float32)
        shx_p, shy_p = sx + pad_l, sy + pad_t
        inward = 1.0 if side == "r" else -1.0
        r1 = max(min(elbow_r * 1.05, 130.0), 82.0)
        r2 = r1 * 0.86
        bx1, by1 = shx_p + 0.16 * r1 * inward, shy_p + 0.34 * r1
        bx2, by2 = shx_p + 0.48 * r1 * inward, shy_p + 0.12 * r1

        d1 = np.hypot((uxx - bx1) / r1, (uyy - by1) / (r1 * 1.12))
        d2 = np.hypot((uxx - bx2) / r2, (uyy - by2) / (r2 * 1.05))
        d_bulb = np.minimum(d1, d2)
        bulb_alpha = np.clip((1.0 - d_bulb) * 18.0, 0.0, 1.0)

        t_sh = np.clip(((uxx - bx1) * inward + (uyy - by1) * 0.4) / max(r1 * 1.15, 1.0) + 0.45, 0.0, 1.0)[..., None]
        bulb_rgb = (sh_rgb_hi * (1.0 - t_sh) + sh_rgb_dark * t_sh) * 0.65 + sh_rgb_mid * 0.35

        rim_sh = np.clip(1.0 - np.abs(d_bulb - 0.97) / 0.032, 0.0, 1.0)
        armpit_arc = np.clip((uyy - (shy_p + 0.28 * r1)) / (0.36 * r1), 0.0, 1.0) * np.clip(((uxx - shx_p) * inward + 0.65 * r1) / (0.65 * r1), 0.0, 1.0)
        ol_sh = (rim_sh * armpit_arc * 0.85)[..., None]
        bulb_rgb = bulb_rgb * (1.0 - ol_sh) + outline_rgb * ol_sh

        # Preserve 100% of original upper-sleeve silhouette; composite rounded armpit/shoulder bulb cleanly BEHIND it!
        up_a_orig = up_arr[..., 3] / 255.0
        out_a = up_a_orig + bulb_alpha * (1.0 - up_a_orig)
        safe_a = np.maximum(out_a, 1e-5)
        out_rgb = (up_arr[..., :3] * up_a_orig[..., None] + bulb_rgb * (bulb_alpha * (1.0 - up_a_orig))[..., None]) / safe_a[..., None]

        up_final = np.zeros_like(up_arr)
        up_final[..., :3] = np.clip(out_rgb, 0, 255)
        up_final[..., 3] = np.clip(out_a * 255.0, 0, 255)
        up_im = Image.fromarray(up_final.astype(np.uint8), "RGBA")
    else:
        up_canvas_bb = list(canvas_bbox)
        up_im = Image.fromarray(up_src.astype(np.uint8), "RGBA")

    up_path = osp.join(out_dir, f"arm_upper_{side}.png")
    up_im.save(up_path)

    # 2. FOREARM (+ conditional split cuff front cap ONLY for wide/ruffled/bell sleeves!)
    forearm_half = np.clip((proj + 12.0) / 24.0, 0.0, 1.0)
    forearm_cap = np.clip((elbow_r * 0.95 - dist_el) / 14.0, 0.0, 1.0)
    forearm_mask = np.maximum(
        forearm_half * np.where(proj >= -18, 1.0, 0.0),
        forearm_cap * np.clip((proj + elbow_r * 0.55) / 26.0, 0.0, 1.0),
    )
    fa_arr = sleeve_arr.copy()
    fa_arr[..., 3] = np.clip(sleeve_alpha * forearm_mask, 0, 255)
    fa_im = Image.fromarray(fa_arr.astype(np.uint8), "RGBA")
    fa_path = osp.join(out_dir, f"arm_forearm_{side}.png")
    fa_im.save(fa_path)

    cuff_path = ""
    cuff_canvas_bb = None
    if enable_cuff_sandwich:
        s_wr = (xx - wx) * fux + (yy - wy) * fuy
        p_wr = (xx - wx) * fpx + (yy - wy) * fpy
        # Bell sleeves (cuff_flare_ratio >= 1.0) flare wide cleanly right at s_wr <= 0:
        # keep narrow central front lip [-90 .. +18] x |p_wr| < 72 so wide bell corners stay behind fingers!
        # Cinched ruffle cuffs (cuff_flare_ratio < 1.0): keep narrow ribbon [-88 .. -6] x |p_wr| < 52!
        if cuff_flare_ratio >= 0.95:
            cuff_s = np.clip((s_wr - (-95.0)) / 12.0, 0.0, 1.0) * np.clip((18.0 - s_wr) / 10.0, 0.0, 1.0)
            cuff_p = np.clip((72.0 - np.abs(p_wr)) / 14.0, 0.0, 1.0)
        else:
            cuff_s = np.clip((s_wr - (-88.0)) / 10.0, 0.0, 1.0) * np.clip(((-6.0) - s_wr) / 14.0, 0.0, 1.0)
            half_w = np.where(s_wr < -40.0, 62.0, 44.0)
            cuff_p = np.clip((half_w - np.abs(p_wr)) / 10.0, 0.0, 1.0)
        cuff_arr = fa_arr.copy()
        cuff_arr[..., 3] = np.clip(fa_arr[..., 3] * cuff_s * cuff_p, 0, 255)
        cuff_full = Image.fromarray(cuff_arr.astype(np.uint8), "RGBA")
        c_bb = cuff_full.getbbox()
        if c_bb:
            cuff_path = osp.join(out_dir, f"arm_cuff_front_{side}.png")
            cuff_full.crop(c_bb).save(cuff_path)
            cuff_canvas_bb = [canvas_bbox[0] + c_bb[0], canvas_bbox[1] + c_bb[1], canvas_bbox[0] + c_bb[2], canvas_bbox[1] + c_bb[3]]

    # 3. CIRCULAR ELBOW JOINT GUSSET (auto-sampled sleeve color & dark outline!)
    out_nx, out_ny = (-uy, ux) if side == "r" else (uy, -ux)
    if out_ny < 0:
        out_nx, out_ny = -out_nx, -out_ny
    out_proj = (xx - ex) * out_nx + (yy - ey) * out_ny
    sleeve_at_el = (sleeve_alpha > 180) & (np.abs(proj) < 18) & (out_proj > 0)
    r_outer = float(np.percentile(out_proj[sleeve_at_el], 98)) if sleeve_at_el.any() else elbow_r * 0.95
    sleeve_in = (sleeve_alpha > 180) & (np.abs(proj) < 18) & (out_proj < 0)
    r_inner = float(np.percentile((-out_proj)[sleeve_in], 95)) if sleeve_in.any() else elbow_r * 0.85

    ball_shift = 0.5 * (r_outer - r_inner)
    bx, by = ex + out_nx * ball_shift, ey + out_ny * ball_shift
    r_ball = max(0.5 * (r_outer + r_inner) - 1.5, 25.0)
    dist_ball = np.hypot(xx - bx, yy - by)

    el_sample = (sleeve_alpha > 200) & (dist_el < elbow_r * 0.65)
    cream_rgb = np.percentile(arr[el_sample, :3], 72, axis=0) if el_sample.any() else np.array([80.0, 80.0, 95.0])
    shadow_rgb = np.percentile(arr[el_sample, :3], 20, axis=0) if el_sample.any() else np.array([45.0, 45.0, 60.0])
    el_outline_rgb = np.clip(shadow_rgb * 0.30, 12, 75)

    out_dir_dot = ((xx - bx) * out_nx + (yy - by) * out_ny) / np.maximum(dist_ball, 1.0)
    t_shade = np.clip((out_dir_dot + 0.3) / 1.3, 0.0, 1.0)[..., None]
    ball_rgb = cream_rgb * (1.0 - t_shade * 0.72) + shadow_rgb * (t_shade * 0.72)

    rim_band = np.clip(1.0 - np.abs(dist_ball - (r_ball - 2.2)) / 2.6, 0.0, 1.0)
    outer_arc = np.clip((out_dir_dot - 0.10) / 0.30, 0.0, 1.0)
    outline_w = (rim_band * outer_arc)[..., None]
    ball_rgb = ball_rgb * (1.0 - outline_w) + el_outline_rgb * outline_w

    outer_alpha = np.clip((r_ball - dist_ball) / 2.5, 0.0, 1.0)
    inner_fade = np.clip((r_ball * 0.88 - dist_ball) / 26.0, 0.0, 1.0)
    w_arc = np.clip((out_dir_dot + 0.15) / 0.35, 0.0, 1.0)
    ball_alpha = outer_alpha * w_arc + inner_fade * (1.0 - w_arc)

    j_arr = np.zeros_like(sleeve_arr)
    j_arr[..., :3] = np.clip(ball_rgb, 0, 255)
    j_arr[..., 3] = np.clip(ball_alpha * 255.0, 0, 255)
    j_full = Image.fromarray(j_arr.astype(np.uint8), "RGBA")
    j_bb = j_full.getbbox()
    j_path = osp.join(out_dir, f"arm_elbow_joint_{side}.png")
    j_full.crop(j_bb).save(j_path)
    j_canvas_bb = [canvas_bbox[0] + j_bb[0], canvas_bbox[1] + j_bb[1], canvas_bbox[0] + j_bb[2], canvas_bbox[1] + j_bb[3]]

    # Quick visual QA sheet
    qa_w = up_im.width + w + 260
    qa_h = max(up_im.height, h)
    qa = Image.new("RGBA", (qa_w, qa_h), (234, 240, 232, 255))
    qa.alpha_composite(up_im, (0, 0))
    ox_fa = up_canvas_bb[0] - canvas_bbox[0]
    oy_fa = up_canvas_bb[1] - canvas_bbox[1]
    qa.alpha_composite(fa_im, (-ox_fa, -oy_fa))
    dr = ImageDraw.Draw(qa)
    for nm, (px, py), col in [("SH", shoulder_xy, (255, 0, 0, 255)), ("EL", elbow_xy, (0, 160, 0, 255)), ("WR", wrist_xy, (0, 80, 255, 255))]:
        gx, gy = px - ox_fa, py - oy_fa
        dr.ellipse((gx - 8, gy - 8, gx + 8, gy + 8), fill=col)
        dr.text((gx + 10, gy - 10), nm, fill=col)
    if cuff_path:
        qa.alpha_composite(Image.open(cuff_path).convert("RGBA"), (up_im.width + 20, 80))
    qa.save(osp.join(out_dir, f"qa_arm_prep_{side}.png"))

    return {
        "side": side,
        "canvas_bbox": list(canvas_bbox),
        "upper_bbox": up_canvas_bb,
        "size": [w, h],
        "shoulder_local": [round(sx, 1), round(sy, 1)],
        "elbow_local": [round(ex, 1), round(ey, 1)],
        "wrist_local": [round(wx, 1), round(wy, 1)],
        "shoulder_canvas": [round(canvas_bbox[0] + sx, 1), round(canvas_bbox[1] + sy, 1)],
        "elbow_canvas": [round(canvas_bbox[0] + ex, 1), round(canvas_bbox[1] + ey, 1)],
        "wrist_canvas": [round(canvas_bbox[0] + wx, 1), round(canvas_bbox[1] + wy, 1)],
        "detected_skin_rgb": skin_rgb,
        "detected_hand_span_px": hand_span,
        "upper_path": up_path,
        "forearm_path": fa_path,
        "cuff_front_path": cuff_path,
        "cuff_front_bbox": cuff_canvas_bb,
        "elbow_joint_path": j_path,
        "elbow_joint_bbox": j_canvas_bb,
    }


def _extract_transparent_from_white(src_path: str) -> Image.Image:
    im = Image.open(src_path)
    if im.mode == "RGBA":
        a = np.array(im)[..., 3]
        if a.min() < 20:
            bb = im.getbbox()
            return im.crop(bb) if bb else im
    arr = np.array(im.convert("RGB"), dtype=np.float32)
    near_white = (arr[..., 0] > 235) & (arr[..., 1] > 235) & (arr[..., 2] > 235)
    seed = np.zeros_like(near_white)
    seed[0, :] = near_white[0, :]
    seed[-1, :] = near_white[-1, :]
    seed[:, 0] = near_white[:, 0]
    seed[:, -1] = near_white[:, -1]
    bg = ndimage.binary_propagation(seed, mask=near_white)
    dist_bg = ndimage.distance_transform_edt(~bg)
    whiteness = arr.min(axis=2)
    alpha = np.where(bg, 0.0, 255.0)
    edge = (~bg) & (dist_bg <= 2.5)
    alpha = np.where(edge & (whiteness > 215), np.clip((255.0 - whiteness) / 38.0, 0.0, 1.0) * 255.0, alpha)
    a01 = np.clip(alpha / 255.0, 0.0, 1.0)[..., None]
    rgb = np.where((a01 > 0.05) & (a01 < 0.98), np.clip((arr - 255.0 * (1.0 - a01)) / np.maximum(a01, 0.15), 0, 255), arr)
    rgba = Image.fromarray(np.dstack([rgb, alpha]).astype(np.uint8), "RGBA")
    bb = rgba.getbbox()
    return rgba.crop(bb) if bb else rgba


def _match_skin_palette(im_rgba: Image.Image, target_rgb: list[float]) -> Image.Image:
    """Shift base hand skin pixels smoothly toward target_rgb while preserving line-art darkness."""
    arr = np.array(im_rgba, dtype=np.float32)
    a = arr[..., 3] > 180
    luma = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    skin_px = a & (luma > 165)
    if np.count_nonzero(skin_px) < 100:
        return im_rgba
    src_med = np.percentile(arr[skin_px, :3], 60, axis=0)
    tgt = np.array(target_rgb, dtype=np.float32)
    # Soft per-channel gain clamped cleanly to [0.85, 1.15] so shading never clips
    gain = np.clip(tgt / np.maximum(src_med, 1.0), 0.86, 1.15)
    # Apply stronger on skin (luma > 150), fade gently to 1.0 on dark outlines
    w_skin = np.clip((luma - 110.0) / 70.0, 0.0, 1.0)[..., None]
    arr[..., :3] = np.clip(arr[..., :3] * (1.0 + (gain - 1.0) * w_skin), 0, 255)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def _extract_hand_parts(im_rgba: Image.Image):
    w, h = im_rgba.size
    arr = np.array(im_rgba, dtype=np.float32)
    alpha = arr[..., 3]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    parts = {}
    palm_poly = [(x * w, y * h) for x, y in NORM_PALM_POLY]
    pmask_im = Image.new("L", (w, h), 0)
    ImageDraw.Draw(pmask_im).polygon(palm_poly, fill=255)
    pmask = np.array(pmask_im.filter(ImageFilter.GaussianBlur(radius=3.5)), dtype=np.float32) / 255.0
    p_arr = arr.copy()
    p_arr[..., 3] = np.clip(alpha * pmask, 0, 255)
    parts["palm"] = Image.fromarray(p_arr.astype(np.uint8), "RGBA")

    specs = {}
    for fname, (nrx, nry), (ntx, nty), npoly in NORM_FINGERS:
        rx, ry, tx, ty = nrx * w, nry * h, ntx * w, nty * h
        poly = [(x * w, y * h) for x, y in npoly]
        fmask_im = Image.new("L", (w, h), 0)
        ImageDraw.Draw(fmask_im).polygon(poly, fill=255)
        fmask_blur = np.array(fmask_im.filter(ImageFilter.GaussianBlur(radius=1.2)), dtype=np.float32) / 255.0
        vx, vy = tx - rx, ty - ry
        vlen = max(math.hypot(vx, vy), 1.0)
        ux, uy = vx / vlen, vy / vlen
        proj = (xx - rx) * ux + (yy - ry) * uy
        root_fade = np.clip((proj + 0.03 * h) / (0.04 * h), 0.0, 1.0)
        f_arr = arr.copy()
        f_arr[..., 3] = np.clip(alpha * fmask_blur * root_fade, 0, 255)
        parts[fname] = Image.fromarray(f_arr.astype(np.uint8), "RGBA")
        specs[fname] = {"root": (rx, ry), "tip": (tx, ty)}
    return parts, specs


def _synthesize_side_view(palm_parts: dict, palm_specs: dict, orig_size: tuple[int, int]):
    w, h = orig_size
    cx, cy = NORM_WRIST[0] * w, NORM_WRIST[1] * h
    scale_x = 0.62
    sw = int(round(w * scale_x))
    palm_sq = palm_parts["palm"].resize((sw, h), Image.LANCZOS)
    side_palm = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    side_palm.alpha_composite(palm_sq, (int(round(cx - cx * scale_x)), 0))
    sp_arr = np.array(side_palm, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    shade = np.clip((cx - 10.0 - xx) / (0.16 * w), 0.0, 1.0) * (sp_arr[..., 3] > 180)
    shade_s = ndimage.gaussian_filter(shade.astype(np.float32), sigma=8.0)[..., None]
    skin_px = sp_arr[sp_arr[..., 3] > 200, :3]
    shadow_col = (np.percentile(skin_px, 15, axis=0) * 0.92) if len(skin_px) else np.array([235.0, 170.0, 145.0])
    sp_arr[..., :3] = sp_arr[..., :3] * (1.0 - shade_s * 0.28) + shadow_col * (shade_s * 0.28)

    side_parts = {"palm": Image.fromarray(np.clip(sp_arr, 0, 255).astype(np.uint8), "RGBA")}
    side_specs = {}
    tweaks = {
        "finger1_thumb": (-0.024 * w, -0.009 * h, -4.0, 0.98),
        "finger2_index": (-0.006 * w, 0.002 * h, -5.0, 1.00),
        "finger3_middle": (-0.003 * w, 0.0, 4.0, 0.98),
        "finger4_ring": (-0.009 * w, 0.007 * h, 9.0, 0.94),
        "finger5_pinky": (-0.009 * w, 0.013 * h, 12.0, 0.88),
    }
    for fname, sp in palm_specs.items():
        rx, ry = sp["root"]
        tx, ty = sp["tip"]
        edx, edy, rot_ccw, sc = tweaks[fname]
        nrx, nry = cx + (rx - cx) * scale_x + edx, ry + edy
        pad = int(max(w, h) * 0.55)
        buf = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
        buf.alpha_composite(palm_parts[fname], (int(round(pad - rx)), int(round(pad - ry))))
        if abs(sc - 1.0) > 1e-3:
            nw_b = int(round(pad * 2 * sc))
            buf_s = buf.resize((nw_b, nw_b), Image.LANCZOS)
            buf = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
            buf.alpha_composite(buf_s, (pad - nw_b // 2, pad - nw_b // 2))
        buf_r = buf.rotate(rot_ccw, resample=Image.BICUBIC, center=(pad, pad))
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.alpha_composite(buf_r, (int(round(nrx - pad)), int(round(nry - pad))))
        side_parts[fname] = canvas

        dx, dy = (tx - rx) * sc, (ty - ry) * sc
        rad = math.radians(rot_ccw)
        c, s = math.cos(rad), math.sin(rad)
        side_specs[fname] = {"root": (nrx, nry), "tip": (nrx + dx * c + dy * s, nry - dx * s + dy * c)}
    return side_parts, side_specs, (cx, cy), (cx + 0.015 * w, NORM_PALM[1] * h)


def _transform_pt(pt, orig_size, wrist_pivot, scale, rot_deg_ccw, dst_xy, mirror_x=False):
    w, _ = orig_size
    x, y = pt
    wx, wy = wrist_pivot
    if mirror_x:
        x, wx = w - x, w - wx
    dx, dy = (x - wx) * scale, (y - wy) * scale
    rad = math.radians(rot_deg_ccw)
    c, s = math.cos(rad), math.sin(rad)
    return [dst_xy[0] + dx * c + dy * s, dst_xy[1] - dx * s + dy * c]


def _transform_crop(part_im, orig_size, wrist_pivot, scale, rot_deg_ccw, dst_xy, mirror_x=False):
    w, h = orig_size
    im = part_im.transpose(Image.FLIP_LEFT_RIGHT) if mirror_x else part_im
    wx = (w - wrist_pivot[0]) if mirror_x else wrist_pivot[0]
    wy = wrist_pivot[1]
    sw, sh = max(int(round(w * scale)), 1), max(int(round(h * scale)), 1)
    im_s = im.resize((sw, sh), Image.LANCZOS)
    pad = max(sw, sh) + 80
    sq = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
    sq.alpha_composite(im_s, (int(round(pad - wx * scale)), int(round(pad - wy * scale))))
    rot = sq.rotate(rot_deg_ccw, resample=Image.BICUBIC, center=(pad, pad))
    bb = rot.getbbox()
    if bb is None:
        return None, None
    crop = rot.crop(bb)
    cx0, cy0 = int(round(dst_xy[0] - pad + bb[0])), int(round(dst_xy[1] - pad + bb[1]))
    return crop, [cx0, cy0, cx0 + crop.width, cy0 + crop.height]


def cmd_prep_arms(args) -> dict:
    os.makedirs(args.out_dir, exist_ok=True)
    enable_bulb = True
    enable_cuff = False
    flare_r, flare_l = 0.6, 0.6
    if args.risk_profile and osp.isfile(args.risk_profile):
        rp = json.load(open(args.risk_profile, "r", encoding="utf-8"))
        acts = rp.get("actions", {})
        ev = rp.get("evidence", {}).get("arm_sleeve_profiles", {})
        enable_bulb = bool(acts.get("enable_extended_shoulder_bulb", True))
        enable_cuff = bool(acts.get("enable_cuff_sandwich", False))
        flare_r = float(ev.get("r", {}).get("cuff_flare_ratio", 0.6))
        flare_l = float(ev.get("l", {}).get("cuff_flare_ratio", 0.6))

    def parse_nums(s):
        return [float(x) for x in s.split(",")] if s else None

    bb_r = [int(v) for v in parse_nums(args.bbox_r)]
    bb_l = [int(v) for v in parse_nums(args.bbox_l)]
    jr = parse_nums(args.joints_r)
    jl = parse_nums(args.joints_l)
    joints_r = ((jr[0], jr[1]), (jr[2], jr[3]), (jr[4], jr[5])) if jr and len(jr) == 6 else None
    joints_l = ((jl[0], jl[1]), (jl[2], jl[3]), (jl[4], jl[5])) if jl and len(jl) == 6 else None

    meta = {
        "r": _build_one_arm("r", args.arm_r, bb_r, args.out_dir, joints_r, enable_bulb, enable_cuff, flare_r, not args.keep_hand_end),
        "l": _build_one_arm("l", args.arm_l, bb_l, args.out_dir, joints_l, enable_bulb, enable_cuff, flare_l, not args.keep_hand_end),
    }
    out_meta = osp.join(args.out_dir, "arm_joints_meta.json")
    with open(out_meta, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return {"ok": True, "arm_meta": out_meta, "enable_shoulder_bulb": enable_bulb, "enable_cuff_sandwich": enable_cuff}


def cmd_prep_hands(args) -> dict:
    os.makedirs(args.out_dir, exist_ok=True)
    arm_meta = json.load(open(args.arm_meta, "r", encoding="utf-8"))
    palm_im = _extract_transparent_from_white(args.palm_src)

    # Auto-match skin palette from character's detected bare hand pixels!
    tgt_skin = arm_meta["r"].get("detected_skin_rgb")
    if tgt_skin and not args.no_skin_match:
        palm_im = _match_skin_palette(palm_im, tgt_skin)

    orig_size = palm_im.size
    w, h = orig_size
    palm_parts, palm_specs = _extract_hand_parts(palm_im)
    palm_wrist = (NORM_WRIST[0] * w, NORM_WRIST[1] * h)
    palm_center = (NORM_PALM[0] * w, NORM_PALM[1] * h)

    if args.dorsal_src and osp.isfile(args.dorsal_src):
        dorsal_im = _extract_transparent_from_white(args.dorsal_src).resize((w, h), Image.LANCZOS)
        if tgt_skin and not args.no_skin_match:
            dorsal_im = _match_skin_palette(dorsal_im, tgt_skin)
        raw_back, _ = _extract_hand_parts(dorsal_im)
        back_parts = {k: v.transpose(Image.FLIP_LEFT_RIGHT) for k, v in raw_back.items()}
    else:
        back_parts = {k: v.transpose(Image.FLIP_LEFT_RIGHT) for k, v in palm_parts.items()}
    back_specs = {fn: {"root": (w - sp["root"][0], sp["root"][1]), "tip": (w - sp["tip"][0], sp["tip"][1])} for fn, sp in palm_specs.items()}
    back_wrist = (w - palm_wrist[0], palm_wrist[1])
    back_center = (w - palm_center[0], palm_center[1])

    side_parts, side_specs, side_wrist, side_center = _synthesize_side_view(palm_parts, palm_specs, orig_size)

    # Auto-estimate natural anime hand scale if scale <= 0
    scale = float(args.scale)
    if scale <= 0:
        span = float(arm_meta["r"].get("detected_hand_span_px", 240.0))
        scale = max(0.24, min(0.42, (span * 1.15) / float(h)))

    views_cfg = {
        "palm": (palm_parts, palm_specs, palm_wrist, palm_center),
        "side": (side_parts, side_specs, side_wrist, side_center),
        "back": (back_parts, back_specs, back_wrist, back_center),
    }

    hand3_meta = {}
    for side in ("r", "l"):
        am = arm_meta[side]
        ex, ey = am["elbow_canvas"]
        wx, wy = am["wrist_canvas"]
        fdx, fdy = wx - ex, wy - ey
        flen = max(math.hypot(fdx, fdy), 1.0)
        fux, fuy = fdx / flen, fdy / flen
        attach_x, attach_y = wx - fux * 10.0, wy - fuy * 10.0
        rot_deg = math.degrees(math.atan2(-fux, -fuy)) + (-8.0 if side == "r" else 8.0)
        mirror = (side == "l")

        side_entry = {
            "side": side,
            "scale": round(scale, 3),
            "rot_deg_ccw": rot_deg,
            "mirror_x": mirror,
            "wrist_attach_canvas": [attach_x, attach_y],
            "views": {},
        }
        for vname, (pdict, specs, wpiv, pcenter) in views_cfg.items():
            v_info = {
                "palm_center_canvas": _transform_pt(pcenter, orig_size, wpiv, scale, rot_deg, (attach_x, attach_y), mirror),
                "layers": {},
            }
            for pname, pim in pdict.items():
                crop, bbox = _transform_crop(pim, orig_size, wpiv, scale, rot_deg, (attach_x, attach_y), mirror)
                out_p = osp.join(args.out_dir, f"hand3_{vname}_{pname}_{side}.png")
                crop.save(out_p)
                le = {"file": out_p, "canvas_bbox": bbox, "size": [crop.width, crop.height]}
                if pname in specs:
                    le["root_canvas"] = _transform_pt(specs[pname]["root"], orig_size, wpiv, scale, rot_deg, (attach_x, attach_y), mirror)
                    le["tip_canvas"] = _transform_pt(specs[pname]["tip"], orig_size, wpiv, scale, rot_deg, (attach_x, attach_y), mirror)
                v_info["layers"][pname] = le
            side_entry["views"][vname] = v_info
        hand3_meta[side] = side_entry

    out_meta = osp.join(args.out_dir, "hand_3view_meta.json")
    with open(out_meta, "w", encoding="utf-8") as f:
        json.dump(hand3_meta, f, ensure_ascii=False, indent=2)
    return {"ok": True, "hand_meta": out_meta, "scale": round(scale, 3), "matched_skin_rgb": tgt_skin}


def main():
    ap = argparse.ArgumentParser(description="Generalized Mode B arm segmentation & skin-matched 3-view hand builder")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pa = sub.add_parser("prep-arms")
    pa.add_argument("--arm-r", required=True)
    pa.add_argument("--arm-l", required=True)
    pa.add_argument("--bbox-r", required=True, help="x0,y0,x1,y1")
    pa.add_argument("--bbox-l", required=True, help="x0,y0,x1,y1")
    pa.add_argument("--out-dir", required=True)
    pa.add_argument("--risk-profile", default="", help="Optional rig_risk_profile.json from step3b")
    pa.add_argument("--joints-r", default="", help="Optional sx,sy,ex,ey,wx,wy local coords")
    pa.add_argument("--joints-l", default="", help="Optional sx,sy,ex,ey,wx,wy local coords")
    pa.add_argument("--keep-hand-end", action="store_true")

    ph = sub.add_parser("prep-hands")
    ph.add_argument("--palm-src", required=True, help="Upright open palm image (thumb on right)")
    ph.add_argument("--dorsal-src", default="", help="Optional upright dorsal back-of-hand image")
    ph.add_argument("--arm-meta", required=True, help="Path to arm_joints_meta.json")
    ph.add_argument("--out-dir", required=True)
    ph.add_argument("--scale", type=float, default=0.0, help="Hand scale (<=0 auto-fits to character bare hand span)")
    ph.add_argument("--no-skin-match", action="store_true")

    args = ap.parse_args()
    res = cmd_prep_arms(args) if args.cmd == "prep-arms" else cmd_prep_hands(args)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
