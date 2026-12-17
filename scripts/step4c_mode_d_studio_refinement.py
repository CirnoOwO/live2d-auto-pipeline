#!/usr/bin/env python3
"""Mode D — Nano Banana High-Res Generative Layer Split, Direct Auto_Vtb Import & Optional Add-ons.

Reusable CLI & library for building (or upgrading) 3840x3840 Live2D models using
Nano Banana (image-generator) high-resolution layer separation — with ZERO local
see-through or RealESRGAN/CUDA dependency by default — followed directly by
Auto_Vtb import, rigging, outline QA, optional toggleable pose add-ons, and export:

Subcommands:
  matte-align        Pure-white flood-fill matte + color-decontamination defringe +
                     strict 1-CC (200->128->16) + opaque-interior Affine ECC align
                     (CPU-only by default — zero PyTorch/RealESRGAN needed! Pass
                     --use-sr only if opting into local 4x GPU RealESRGAN).
  assemble-hd-psd    Assemble Nano Banana aligned HD RGBA layers directly into an
                     Auto_Vtb-ready 3840x3840 HD PSD (standalone or optional hybrid)
                     with round-trip layer-name assertion and lime-green QA preview.
  split-pose-overlay [Optional Add-on] Split an aligned chest-pose/prop overlay
                     (e.g. Gamepad arms + controller) cleanly against `topwear` into
                     `upper_r`, `upper_l` (behind capes) + `forearms_prop` (in front).
  sync-import-prune  Import a JSON manifest of replacement/add-on PNGs into a live
                     Auto_Vtb project with dual-zone `semantic_tag` routing,
                     pixel-verified sentinel-guarded dead-layer pruning, explicit
                     post-prune opacity/visibility locking, and bbox verification.
  inject-toggle-mode [Optional Add-on] Generate & register a hotkey-toggled Cubism
                     expression (e.g. ParamGamepadMode + Alt+G) in model3/vtube JSON.
  export-hw-ctrl-g   IME-safe Windows hardware keybd_event(Ctrl+G) Auto_Vtb export.
"""

import argparse
import base64
import io
import json
import os
import os.path as osp
import subprocess
import sys
import time
import uuid

import numpy as np
from PIL import Image

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)


# ---------------------------------------------------------------------------
# 1. Strict 1-CC, White-Background Matte Defringe & Opaque-Interior ECC Align
# ---------------------------------------------------------------------------

def enforce_strict_1cc(rgba: np.ndarray, thresholds=(200, 128, 16)) -> np.ndarray:
    """Keep strictly the single largest connected component from highest threshold down.

    Ordering highest-to-lowest prevents removing small >200 islands from leaving
    orphaned 128..200 semi-transparent halo islands behind.
    """
    from scipy import ndimage

    out = rgba.copy()
    for thr in thresholds:
        mask = out[..., 3] > thr
        lbl, n = ndimage.label(mask)
        if n > 1:
            sizes = ndimage.sum(mask, lbl, range(1, n + 1))
            main_id = int(np.argmax(sizes)) + 1
            out[mask & (lbl != main_id), 3] = 0
    return out


def white_matte_defringe(rgb: np.ndarray, white_thr: int = 242, chroma_thr: int = 16) -> np.ndarray:
    """Remove exterior pure-white (#FFFFFF) background via border-connected flood fill
    and decontaminate white anti-aliased edge halos from nearest interior colors.

    Preserves 100% of enclosed white highlights inside the artwork (cuffs, speculars).
    """
    import cv2
    from scipy import ndimage

    h, w = rgb.shape[:2]
    r = rgb[..., 0].astype(np.int16)
    g = rgb[..., 1].astype(np.int16)
    b = rgb[..., 2].astype(np.int16)
    mn = np.minimum(np.minimum(r, g), b)
    mx = np.maximum(np.maximum(r, g), b)
    is_white = (mn >= white_thr) & ((mx - mn) <= chroma_thr)

    seed = np.zeros((h, w), dtype=bool)
    seed[0, :] = is_white[0, :]
    seed[-1, :] = is_white[-1, :]
    seed[:, 0] = is_white[:, 0]
    seed[:, -1] = is_white[:, -1]
    lbl, _ = ndimage.label(is_white)
    border_labels = np.unique(lbl[seed])
    border_labels = border_labels[border_labels > 0]
    bg = np.isin(lbl, border_labels)
    fg = ~bg

    lbl_f, nf = ndimage.label(fg)
    if nf > 1:
        sizes = ndimage.sum(fg, lbl_f, range(1, nf + 1))
        keep = [i + 1 for i, s in enumerate(sizes) if s >= 500]
        fg = np.isin(lbl_f, keep) if keep else (lbl_f == (int(np.argmax(sizes)) + 1))
    bg = ~fg

    dist_in = ndimage.distance_transform_edt(fg)
    alpha = np.where(fg, 255.0, 0.0).astype(np.float32)
    core = fg & (dist_in > 3.5)
    if core.any():
        _, idxs = ndimage.distance_transform_edt(~core, return_indices=True)
        nearest_rgb = rgb[idxs[0], idxs[1]].astype(np.float32)
    else:
        nearest_rgb = rgb.astype(np.float32)

    cur_rgb = rgb.astype(np.float32)
    lum_cur = 0.299 * cur_rgb[..., 0] + 0.587 * cur_rgb[..., 1] + 0.114 * cur_rgb[..., 2]
    lum_core = 0.299 * nearest_rgb[..., 0] + 0.587 * nearest_rgb[..., 1] + 0.114 * nearest_rgb[..., 2]
    denom = np.maximum(255.0 - lum_core, 25.0)
    est_a = np.clip((255.0 - lum_cur) / denom, 0.0, 1.0)

    rim_blend = fg & (dist_in <= 2.5) & (lum_cur > lum_core + 12.0) & (lum_cur > 190.0)
    alpha[rim_blend] = np.clip(est_a[rim_blend] * 255.0, 0.0, 255.0)

    out_rgb = cur_rgb.copy()
    out_rgb[rim_blend] = nearest_rgb[rim_blend]
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0.55)
    alpha[bg] = 0.0
    alpha[core] = 255.0

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return rgba


def ecc_align_rgba(src_rgba: np.ndarray, ref_rgba: np.ndarray, allow_affine: bool = True):
    """Sub-pixel Affine/Euclidean ECC alignment of src_rgba onto ref_rgba using opaque mask."""
    import cv2

    rh, rw = ref_rgba.shape[:2]
    ys_s, xs_s = np.where(src_rgba[..., 3] > 128)
    ys_r, xs_r = np.where(ref_rgba[..., 3] > 128)
    if not len(xs_s) or not len(xs_r):
        raise RuntimeError("Source or reference RGBA has no opaque pixels for ECC alignment.")

    sx0, sy0, sx1, sy1 = xs_s.min(), ys_s.min(), xs_s.max() + 1, ys_s.max() + 1
    rx0, ry0, rx1, ry1 = xs_r.min(), ys_r.min(), xs_r.max() + 1, ys_r.max() + 1
    sc_x = (rx1 - rx0) / max(1.0, float(sx1 - sx0))
    sc_y = (ry1 - ry0) / max(1.0, float(sy1 - sy0))
    tx = rx0 - sx0 * sc_x
    ty = ry0 - sy0 * sc_y
    M0 = np.array([[sc_x, 0.0, tx], [0.0, sc_y, ty]], dtype=np.float32)

    pre = cv2.warpAffine(
        src_rgba, M0, (rw, rh),
        flags=cv2.INTER_AREA,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )

    def to_gray(im):
        a = im[..., 3:4].astype(np.float32) / 255.0
        comp = im[..., :3].astype(np.float32) * a + 128.0 * (1.0 - a)
        return cv2.cvtColor(comp.astype(np.uint8), cv2.COLOR_RGB2GRAY)

    g_ref = to_gray(ref_rgba)
    g_pre = to_gray(pre)
    # Restrict ECC strictly to opaque foreground interior (prevents background bias)
    mask = ((ref_rgba[..., 3] > 128) | (pre[..., 3] > 128)).astype(np.uint8) * 255
    mask = cv2.dilate(mask, np.ones((15, 15), np.uint8))

    warp_mat = np.eye(2, 3, dtype=np.float32)
    motion = cv2.MOTION_AFFINE if allow_affine else cv2.MOTION_EUCLIDEAN
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 150, 1e-5)
    try:
        cc, warp_mat = cv2.findTransformECC(g_ref, g_pre, warp_mat, motion, crit, mask, 5)
    except Exception:
        cc = 0.0
        warp_mat = np.eye(2, 3, dtype=np.float32)

    W3_inv = np.linalg.inv(np.vstack([warp_mat, [0, 0, 1]]))
    M_tot = (W3_inv @ np.vstack([M0, [0, 0, 1]]))[:2, :].astype(np.float32)
    aligned = cv2.warpAffine(
        src_rgba, M_tot, (rw, rh),
        flags=cv2.INTER_LANCZOS4,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )
    aligned[..., 3] = np.where(aligned[..., 3] < 6, 0, aligned[..., 3])
    return aligned, float(cc)


def stroke_smooth_outline(
    rgba: np.ndarray,
    pts,
    color=(58, 28, 21),
    width: float = 4.5,
    fade_end_px: int = 0,
) -> np.ndarray:
    """Supersampled (4x) anti-aliased anime lineart stroke helper for surgical repairs."""
    import cv2

    h, w = rgba.shape[:2]
    ss = 4
    mask_ss = np.zeros((h * ss, w * ss), dtype=np.float32)
    pts_ss = np.array([[int(round(x * ss)), int(round(y * ss))] for x, y in pts], dtype=np.int32)
    cv2.polylines(mask_ss, [pts_ss], False, 1.0, thickness=max(1, int(round(width * ss))), lineType=cv2.LINE_AA)
    mask = np.clip(cv2.resize(mask_ss, (w, h), interpolation=cv2.INTER_AREA), 0.0, 1.0)
    if fade_end_px > 0 and len(pts) >= 2:
        ex, ey = pts[-1]
        yy, xx = np.mgrid[0:h, 0:w]
        mask *= np.clip(np.hypot(xx - ex, yy - ey) / float(fade_end_px), 0.0, 1.0)

    out = rgba.astype(np.float32)
    old_a = out[..., 3] / 255.0
    new_a = mask + old_a * (1.0 - mask)
    col = np.array(color, dtype=np.float32)[None, None, :]
    num = col * mask[..., None] + out[..., :3] * (old_a * (1.0 - mask))[..., None]
    out_rgb = np.where(new_a[..., None] > 1e-4, num / np.maximum(new_a[..., None], 1e-4), out[..., :3])
    out[..., :3] = np.clip(out_rgb, 0, 255)
    out[..., 3] = np.clip(new_a * 255.0, 0, 255)
    return out.astype(np.uint8)


def tight_crop_1cc_save(rgba: np.ndarray, canvas_x0: int, canvas_y0: int, out_path: str, pad: int = 4):
    """Enforce strict 1-CC, tight-crop with padding, assert cc=(1,1), save PNG, return canvas bbox."""
    from scipy import ndimage

    clean = enforce_strict_1cc(rgba)
    ys, xs = np.where(clean[..., 3] > 6)
    if not len(xs):
        raise RuntimeError(f"Empty alpha after 1-CC cleanup for {out_path}")
    h, w = clean.shape[:2]
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(w, int(xs.max()) + 1 + pad)
    y1 = min(h, int(ys.max()) + 1 + pad)
    crop = clean[y0:y1, x0:x1]
    cc128 = int(ndimage.label(crop[..., 3] > 128)[1])
    cc200 = int(ndimage.label(crop[..., 3] > 200)[1])
    if cc128 != 1 or cc200 != 1:
        raise RuntimeError(f"Strict 1-CC check failed for {out_path}: cc128={cc128}, cc200={cc200}")
    os.makedirs(osp.dirname(osp.abspath(out_path)), exist_ok=True)
    Image.fromarray(crop).save(out_path)
    return [canvas_x0 + x0, canvas_y0 + y0, canvas_x0 + x1, canvas_y0 + y1], (crop.shape[1], crop.shape[0])


def cmd_matte_align(args):
    rgb = np.array(Image.open(args.input).convert("RGB"))
    if args.use_sr and not args.no_sr:
        import torch
        from step2_psd_superres_3x import DEFAULT_WEIGHTS, load_sr_model, run_rrdb_4x

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        weights = args.weights or DEFAULT_WEIGHTS
        model = load_sr_model(weights, device)
        sr_rgb = np.clip(run_rrdb_4x(model, rgb, device) * 255.0, 0, 255).astype(np.uint8)
    else:
        sr_rgb = rgb

    rgba = white_matte_defringe(sr_rgb, white_thr=args.white_thr, chroma_thr=args.chroma_thr)
    ecc_corr = None
    ref_left = args.ref_left
    ref_top = args.ref_top
    if args.reference:
        ref_pil = Image.open(args.reference).convert("RGBA")
        if args.roi:
            rx0, ry0, rx1, ry1 = [int(v) for v in args.roi.split(",")]
            ref_pil = ref_pil.crop((rx0, ry0, rx1, ry1))
            ref_left, ref_top = rx0, ry0
        ref = np.array(ref_pil)
        rgba, ecc_corr = ecc_align_rgba(rgba, ref, allow_affine=not args.euclidean_only)

    bbox, sz = tight_crop_1cc_save(rgba, ref_left, ref_top, args.output, pad=args.pad)
    result = {
        "ok": True,
        "output": osp.abspath(args.output),
        "size": list(sz),
        "canvas_bbox": bbox,
        "ecc_corr": round(ecc_corr, 5) if ecc_corr is not None else None,
        "strict_1cc": True,
    }
    if args.meta_json:
        meta = {}
        if osp.isfile(args.meta_json):
            with open(args.meta_json, encoding="utf-8") as f:
                meta = json.load(f)
        key = args.meta_key or osp.splitext(osp.basename(args.output))[0]
        meta[key] = bbox
        with open(args.meta_json, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


# ---------------------------------------------------------------------------
# 1B. Direct 3x HD PSD Assembly from Nano Banana Layers (Auto_Vtb Ready!)
# ---------------------------------------------------------------------------

def cmd_assemble_hd_psd(args):
    """Assemble aligned Nano Banana 4K PNG layers into a clean 3840x3840 HD PSD
    ready for immediate Auto_Vtb import, with optional hybrid base-PSD fallback
    for untouched facial micro-layers (eyewhite/irides/eyelash/eyebrow/mouth).

    Manifest JSON schema:
    {
      "canvas_size": [3840, 3840],
      "layers": [
        {"name": "hat-back", "png_path": "E:/.../hat_back.png", "bbox": [1180, 321, 2643, 1036]},
        {"name": "cloak-back", "png_path": "E:/.../cloak_back.png", "bbox": [998, 982, 2809, 2662]},
        ...
      ],
      "drop_base_layers": ["back hair#1:r"]
    }
    Layers in `layers` are listed bottom-to-top in Live2D painter order. When
    `--base-psd` is provided, matching layer names are replaced in-place by the
    Nano Banana 4K PNGs while any extra manifest layers are inserted cleanly.
    """
    from psd_tools import PSDImage
    from psd_tools.api.layers import PixelLayer

    with open(args.manifest, encoding="utf-8") as f:
        cfg = json.load(f)

    cw, ch = cfg.get("canvas_size", [3840, 3840])
    nb_specs = cfg.get("layers", [])
    drop_names = set(cfg.get("drop_base_layers", []))
    nb_by_name = {sp["name"]: sp for sp in nb_specs}

    ordered_entries = []  # list of (name, PIL.Image RGBA, left, top, source_tag)
    used_nb = set()

    if args.base_psd and osp.isfile(args.base_psd):
        base_psd = PSDImage.open(args.base_psd)
        cw, ch = base_psd.width, base_psd.height
        for lyr in base_psd:
            lname = lyr.name
            if lname in drop_names:
                continue
            if lname in nb_by_name:
                sp = nb_by_name[lname]
                im = Image.open(sp["png_path"]).convert("RGBA")
                bx0, by0 = int(sp["bbox"][0]), int(sp["bbox"][1])
                ordered_entries.append((lname, im, bx0, by0, "nanobanana"))
                used_nb.add(lname)
            else:
                im = lyr.composite().convert("RGBA")
                ordered_entries.append((lname, im, int(lyr.left), int(lyr.top), "base_psd"))
        # Append any brand-new Nano Banana layers not present in base PSD
        for sp in nb_specs:
            if sp["name"] not in used_nb:
                im = Image.open(sp["png_path"]).convert("RGBA")
                ordered_entries.append((sp["name"], im, int(sp["bbox"][0]), int(sp["bbox"][1]), "nanobanana_new"))
    else:
        for sp in nb_specs:
            im = Image.open(sp["png_path"]).convert("RGBA")
            ordered_entries.append((sp["name"], im, int(sp["bbox"][0]), int(sp["bbox"][1]), "nanobanana"))

    if not ordered_entries:
        raise RuntimeError("No layers provided to assemble-hd-psd.")

    # Build clean RGBA PSD using mandatory `name=` kwarg (NEVER `layer_name=`!)
    out_psd = PSDImage.new("RGBA", (cw, ch))
    for lname, im, lx, ly, _ in ordered_entries:
        if args.enforce_1cc:
            im = Image.fromarray(enforce_strict_1cc(np.array(im)))
        pl = PixelLayer.frompil(im, out_psd, name=lname, top=ly, left=lx)
        out_psd.append(pl)

    os.makedirs(osp.dirname(osp.abspath(args.output_psd)), exist_ok=True)
    out_psd.save(args.output_psd)

    # Mandatory round-trip layer-name assertion!
    reloaded = PSDImage.open(args.output_psd)
    got_names = [l.name for l in reloaded]
    exp_names = [e[0] for e in ordered_entries]
    if got_names != exp_names:
        raise RuntimeError(f"PSD round-trip layer-name mismatch! got={got_names} vs exp={exp_names}")

    # Optional VTS lime-green (#DCFA9E) QA composite (side-by-side vs orig if provided)
    preview_saved = ""
    if args.preview_png:
        comp = Image.new("RGBA", (cw, ch), (220, 250, 158, 255))
        for _, im, lx, ly, _ in ordered_entries:
            comp.alpha_composite(im, dest=(lx, ly))
        comp_rgb = comp.convert("RGB")
        if args.orig_ref and osp.isfile(args.orig_ref):
            orig_im = Image.open(args.orig_ref).convert("RGBA").resize((cw, ch), Image.LANCZOS)
            orig_bg = Image.new("RGBA", (cw, ch), (220, 250, 158, 255))
            orig_bg.alpha_composite(orig_im)
            pw = 1024
            ph = int(round(pw * ch / cw))
            sheet = Image.new("RGB", (pw * 2 + 16, ph), (28, 30, 38))
            sheet.paste(orig_bg.convert("RGB").resize((pw, ph), Image.LANCZOS), (0, 0))
            sheet.paste(comp_rgb.resize((pw, ph), Image.LANCZOS), (pw + 16, 0))
            sheet.save(args.preview_png)
        else:
            comp_rgb.resize((1280, int(round(1280 * ch / cw))), Image.LANCZOS).save(args.preview_png)
        preview_saved = osp.abspath(args.preview_png)

    res = {
        "ok": True,
        "output_psd": osp.abspath(args.output_psd),
        "canvas_size": [cw, ch],
        "layer_count": len(got_names),
        "nanobanana_layers": [e[0] for e in ordered_entries if e[4].startswith("nanobanana")],
        "base_psd_layers": [e[0] for e in ordered_entries if e[4] == "base_psd"],
        "roundtrip_verified": True,
        "preview_png": preview_saved,
    }
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return res


# ---------------------------------------------------------------------------
# 2. Clean 3-Way Depth Split for Chest-Height Pose / Prop Overlays
# ---------------------------------------------------------------------------

def cmd_split_pose_overlay(args):
    """Split a unified aligned arms+prop RGBA overlay against `topwear` into:
      - upper_r / upper_l (behind topwear shoulder capes)
      - forearms_prop (100% solid in front of vest, strictly below cape arch & thumbs)
    """
    from scipy import ndimage

    gp = np.array(Image.open(args.aligned_rgba).convert("RGBA"))
    h, w = gp.shape[:2]
    tw = np.array(Image.open(args.topwear_png).convert("RGBA"))
    tx0, ty0, tx1, ty1 = [int(v) for v in args.topwear_bbox.split(",")]
    ox, oy = args.origin_x, args.origin_y

    tw_local = np.zeros((h, w, 4), dtype=np.uint8)
    ix0, iy0 = max(ox, tx0), max(oy, ty0)
    ix1, iy1 = min(ox + w, tx1), min(oy + h, ty1)
    if ix1 > ix0 and iy1 > iy0:
        tw_local[iy0 - oy:iy1 - oy, ix0 - ox:ix1 - ox] = tw[iy0 - ty0:iy1 - ty0, ix0 - tx0:ix1 - tx0]
    tw_a = tw_local[..., 3] > 128

    yy, xx = np.mgrid[0:h, 0:w]
    cx = w // 2
    vest_half = int(args.vest_half_width)
    cape_max_y = int(args.cape_max_y)

    # Outer shoulder capes ONLY (strictly outside vest_half so vest tips never bleed onto hands)
    cape_forbid = np.zeros((h, w), dtype=bool)
    for x in range(w):
        if x < (cx - vest_half) or x > (cx + vest_half):
            ys = np.where(tw_a[:cape_max_y, x])[0]
            if len(ys):
                cape_forbid[:int(ys.max()) + 2, x] = True

    # Auto-detect highest Y of hands/prop in central window
    mid_ys = np.where(gp[:, cx - int(vest_half * 0.55):cx + int(vest_half * 0.55), 3] > 128)[0]
    prop_top_y = int(args.prop_top_y) if args.prop_top_y > 0 else (int(mid_ys.min()) if len(mid_ys) else int(h * 0.4))

    upper_forbid = (yy < (prop_top_y - 8)) & ((xx < cx - int(vest_half * 0.65)) | (xx > cx + int(vest_half * 0.65)))
    forbid = cape_forbid | upper_forbid
    dist_ok = ndimage.distance_transform_edt(~forbid)
    fc_scale = np.clip((dist_ok - 0.5) / 5.0, 0.0, 1.0)
    gp_fc = gp.copy()
    gp_fc[..., 3] = (gp_fc[..., 3].astype(np.float32) * fc_scale).astype(np.uint8)

    fade_u = np.clip(1.0 - (yy - (prop_top_y + 125.0)) / 50.0, 0.0, 1.0)
    gp_ur = gp.copy()
    gp_ur[:, cx - int(vest_half * 0.62):, 3] = 0
    gp_ur[..., 3] = (gp_ur[..., 3].astype(np.float32) * fade_u).astype(np.uint8)

    gp_ul = gp.copy()
    gp_ul[:, :cx + int(vest_half * 0.62), 3] = 0
    gp_ul[..., 3] = (gp_ul[..., 3].astype(np.float32) * fade_u).astype(np.uint8)

    os.makedirs(args.out_dir, exist_ok=True)
    p = args.prefix
    bb_ur, _ = tight_crop_1cc_save(gp_ur, ox, oy, osp.join(args.out_dir, f"{p}_upper_r.png"))
    bb_ul, _ = tight_crop_1cc_save(gp_ul, ox, oy, osp.join(args.out_dir, f"{p}_upper_l.png"))
    bb_fc, _ = tight_crop_1cc_save(gp_fc, ox, oy, osp.join(args.out_dir, f"{p}_forearms_prop.png"))

    meta = {
        f"{p}_upper_r": bb_ur,
        f"{p}_upper_l": bb_ul,
        f"{p}_forearms_prop": bb_fc,
    }
    meta_path = osp.join(args.out_dir, f"{p}_split_meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(json.dumps({"ok": True, "meta_path": meta_path, "bboxes": meta}, indent=2))
    return meta


# ---------------------------------------------------------------------------
# 3. Drift-Proof Live Auto_Vtb Import, Sentinel-Guarded Prune & BBox Audit
# ---------------------------------------------------------------------------

def cmd_sync_import_prune(args):
    """Execute a Mode D live Auto_Vtb layer-replacement & safe-pruning manifest.

    Manifest JSON schema:
    {
      "toggle_param": "ParamGamepadMode",       // or "ParamBreath" if no toggle mode
      "imports": [
        {
          "name": "hat-back-v9",
          "png_path": "E:/.../hat_back_v9.png",
          "bbox": [1180, 321, 2643, 1036],
          "parent_deformer_id": "DeformHeadContainer",
          "reference_layer_id": "hat-back#0",
          "insertion_mode": "above",
          "semantic_tag": "neckwear",           // use "handwear" above first ArtMeshNeckwear!
          "opacity_pairs": [[0.0, 1.0], [1.0, 1.0]]
        }
      ],
      "try_prune": ["agent:old-draft-layer"],
      "always_on": ["agent:hat-back-v9", ...],
      "normal_only": ["agent:arm-upper-r-v9b", ...],
      "toggle_only": ["agent:gamepad-forearms-ctrl-v5", ...],
      "force_hidden": ["hat-back#0", ...],
      "critical_warps": ["DeformHeadContainer", "DeformSkirtPhysics", ...],
      "sentinel_layers": ["face#19", "waist#11", "footwear-back-r#3", ...],
      "bbox_tolerance_px": 28
    }
    """
    from step4b_articulated_arms_hands import Psd2LiveMCP, safe_keyform_set

    with open(args.manifest, encoding="utf-8") as f:
        cfg = json.load(f)

    mcp = Psd2LiveMCP(timeout=240)
    head = mcp.get_head()
    toggle_param = cfg.get("toggle_param", "ParamGamepadMode")
    tol_px = int(cfg.get("bbox_tolerance_px", 28))

    def snapshot_meshes():
        objs, off = [], 0
        while True:
            r = mcp.call("rig_list_objects", {"limit": 64, "offset": off})
            objs += r.get("objects", [])
            off = r.get("nextOffset")
            if off is None:
                break
        return {o["layerId"]: (o["id"], o.get("parentId")) for o in objs if o.get("kind") == "mesh" and o.get("layerId")}

    def get_warp_rest_pts(wid):
        o = mcp.call("object_get", {"kind": "warp", "id": wid})
        cells = o["geometry"]["cells"]
        c0 = [c for c in cells if all(v == 0.0 for v in c["coordinate"].values())]
        c = c0[0] if c0 else cells[0]
        return [round(float(v), 2) for v in c["controlPoints"]]

    def render_bbox(lid, param_val=0.0, long_edge=480):
        res = mcp.call("view_render_model", {
            "viewport": {"mode": "canvas_rect", "left": 0, "top": 0, "width": 3840, "height": 3840},
            "target_long_edge": long_edge,
            "include_layer_ids": [lid],
            "parameters": {toggle_param: param_val} if toggle_param else {},
            "background": "transparent",
        })
        items = res if isinstance(res, list) else [res]
        b64 = next(it["data"] for it in items if isinstance(it, dict) and it.get("type") == "image")
        arr = np.array(Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGBA"))
        ys, xs = np.where(arr[..., 3] > 20)
        if not len(xs):
            return None
        sc = 3840.0 / long_edge
        return [
            int(round(xs.min() * sc)),
            int(round(ys.min() * sc)),
            int(round((xs.max() + 1) * sc)),
            int(round((ys.max() + 1) * sc)),
        ]

    # 1. Pre-import safety checkpoint + warp & sentinel baselines
    head = mcp.next_head(mcp.call("history_checkpoint", {
        "summary": cfg.get("pre_checkpoint_summary", "Mode D pre-refinement checkpoint"),
        "expected_history_head_node_id": head,
    }))
    warp_base = {}
    for w in cfg.get("critical_warps", []):
        try:
            warp_base[w] = get_warp_rest_pts(w)
        except Exception:
            pass
    sent_base = {s: render_bbox(s, 0.0, 480) for s in cfg.get("sentinel_layers", [])}

    # 2. Import manifest layers (idempotent: skips if layerId already exists)
    cur_m = snapshot_meshes()
    want_parents = {}
    imported = []
    for sp in cfg.get("imports", []):
        lid = sp.get("layer_id") or f"agent:{sp['name']}"
        want_parents[lid] = sp["parent_deformer_id"]
        if lid in cur_m:
            continue
        x0, y0, x1, y1 = sp["bbox"]
        w, h = x1 - x0, y1 - y0
        png_path = sp["png_path"]
        if Image.open(png_path).size != (w, h):
            raise RuntimeError(f"PNG size {Image.open(png_path).size} != bbox {(w, h)} for {lid}")
        v_res = mcp.call("view_render_model", {
            "viewport": {"mode": "canvas_rect", "left": float(x0), "top": float(y0), "width": float(w), "height": float(h)},
            "target_long_edge": max(128, min(2048, int(max(w, h)))),
            "include_layer_ids": [],
        })
        sref = next(
            it["spatial"]["spatialReferenceId"]
            for it in (v_res if isinstance(v_res, list) else [v_res])
            if isinstance(it, dict) and "spatial" in it
        )
        with open(png_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        imp = mcp.call("asset_import_png", {"png_base64": b64, "spatial_reference_id": sref})
        aid = imp.get("assetId") or imp.get("asset_id")
        res = mcp.call("layer_add_from_asset", {
            "asset_id": aid,
            "expected_history_head_node_id": head,
            "name": sp["name"],
            "layer_id": lid,
            "semantic_tag": sp.get("semantic_tag", "neckwear"),
            "side": sp.get("side", "none"),
            "insertion": {"mode": sp.get("insertion_mode", "above"), "reference_layer_id": sp["reference_layer_id"]},
            "visible": True,
            "opacity": 1.0,
            "trim_transparent": True,
            "parent_deformer_id": sp["parent_deformer_id"],
        })
        head = mcp.next_head(res)
        got_par = snapshot_meshes().get(lid, (None, None))[1]
        if got_par != sp["parent_deformer_id"]:
            raise RuntimeError(f"Parent mismatch for {lid}: got {got_par}, expected {sp['parent_deformer_id']}")
        imported.append(lid)

    # 3. Pixel-verified sentinel-guarded dead-layer pruning
    deleted, rolled_back = [], []
    for lid in cfg.get("try_prune", []):
        cur_m = snapshot_meshes()
        if lid not in cur_m:
            continue
        saved_head = head
        try:
            res = mcp.call("layer_soft_delete", {"layer_id": lid, "expected_history_head_node_id": head})
            new_head = mcp.next_head(res)
            m_now = snapshot_meshes()
            bad_p = [k for k, wp in want_parents.items() if m_now.get(k, (None, None))[1] != wp]
            bad_w = [
                w for w, bpts in warp_base.items()
                if max((abs(a - b) for a, b in zip(get_warp_rest_pts(w), bpts)), default=0.0) > 0.05
            ]
            bad_s = []
            for s, bbb in sent_base.items():
                if bbb is None:
                    continue
                cbb = render_bbox(s, 0.0, 480)
                if cbb is None or max(abs(a - b) for a, b in zip(cbb, bbb)) > 12:
                    bad_s.append({"layer": s, "before": bbb, "after": cbb})
            if bad_p or bad_w or bad_s:
                head = mcp.next_head(mcp.call("history_checkout", {
                    "node_id": saved_head,
                    "expected_history_head_node_id": new_head,
                }))
                rolled_back.append({"layer": lid, "bad_p": bad_p, "bad_w": bad_w, "bad_s": bad_s})
            else:
                head = new_head
                deleted.append(lid)
        except Exception as e:
            head = mcp.get_head()
            rolled_back.append({"layer": lid, "error": str(e)[:160]})

    # 4. Post-prune explicit opacity & visibility locking (eliminates ArtMesh ID renumbering leaks)
    final_m = snapshot_meshes()
    def set_op(lid, pairs):
        nonlocal head
        if lid not in final_m:
            return
        mid = final_m[lid][0]
        for pv, op in pairs:
            head = safe_keyform_set(mcp, head, {"kind": "mesh", "id": mid}, {toggle_param: pv}, channels={"opacity": op})

    for lid in cfg.get("always_on", []):
        set_op(lid, [(0.0, 1.0), (1.0, 1.0)])
    for lid in cfg.get("normal_only", []):
        set_op(lid, [(0.0, 1.0), (1.0, 0.0)])
    for lid in cfg.get("toggle_only", []):
        set_op(lid, [(0.0, 0.0), (1.0, 1.0)])

    hidden_candidates = set(cfg.get("force_hidden", [])) | set(cfg.get("try_prune", []))
    vis_edits = []
    for sk in sorted(hidden_candidates):
        if sk in final_m:
            set_op(sk, [(0.0, 0.0), (1.0, 0.0)])
            vis_edits.append({"action": "visibility", "kind": "mesh", "id": final_m[sk][0], "visible": False})
    for lid in cfg.get("always_on", []) + cfg.get("normal_only", []) + cfg.get("toggle_only", []):
        if lid in final_m:
            vis_edits.append({"action": "visibility", "kind": "mesh", "id": final_m[lid][0], "visible": True})
    if vis_edits:
        head = mcp.next_head(mcp.call("object_edit", {"expected_history_head_node_id": head, "edits": vis_edits}))

    # 5. Per-layer rendered bbox audit
    audit_failures = []
    audit_passed = []
    for sp in cfg.get("imports", []):
        lid = sp.get("layer_id") or f"agent:{sp['name']}"
        exp_bb = sp["bbox"]
        gp_v = 1.0 if lid in cfg.get("toggle_only", []) else 0.0
        got_bb = render_bbox(lid, gp_v, 960)
        if got_bb is None:
            audit_failures.append({"layer": lid, "reason": "EMPTY"})
            continue
        mx = max(abs(a - b) for a, b in zip(got_bb, exp_bb))
        entry = {"layer": lid, "got": got_bb, "exp": exp_bb, "max_diff_px": mx}
        if mx > tol_px:
            audit_failures.append(entry)
        else:
            audit_passed.append(entry)

    head = mcp.next_head(mcp.call("history_checkpoint", {
        "summary": cfg.get("post_checkpoint_summary", "Mode D refinement complete"),
        "expected_history_head_node_id": head,
    }))

    out = {
        "ok": len(audit_failures) == 0,
        "head": head,
        "mesh_count": len(final_m),
        "imported": imported,
        "pruned": deleted,
        "kept_hidden_due_to_drift": rolled_back,
        "audit_passed": len(audit_passed),
        "audit_failures": audit_failures,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if audit_failures:
        sys.exit(1)
    return out


# ---------------------------------------------------------------------------
# 4. Toggleable Pose / Prop Expression & Global VTS Hotkey Injection
# ---------------------------------------------------------------------------

def cmd_inject_toggle_mode(args):
    """Create `<Model>.<slug>.exp3.json`, register in `<Model>.model3.json`, and
    inject a toggle hotkey (e.g., Alt+G) into desktop & Android `.vtube.json`.
    """
    model_dir = osp.abspath(args.model_dir)
    name = args.name
    exp_file = f"{name}.{args.slug}.exp3.json"
    exp_path = osp.join(model_dir, exp_file)

    params_out = [{"Id": args.param_id, "Value": 1.0, "Blend": "Overwrite"}]
    if args.suppress_hand_tracking:
        for pid, val in [
            ("ParamHandRFound", 0.0),
            ("ParamHandLFound", 0.0),
            ("ParamArmRShoulder", 0.0),
            ("ParamArmLShoulder", 0.0),
            ("ParamArmRElbow", 0.0),
            ("ParamArmLElbow", 0.0),
        ]:
            params_out.append({"Id": pid, "Value": val, "Blend": "Overwrite"})

    exp_obj = {
        "Type": "Live2D Expression",
        "FadeInTime": float(args.fade_sec),
        "FadeOutTime": float(args.fade_sec),
        "Parameters": params_out,
    }
    with open(exp_path, "w", encoding="utf-8") as f:
        json.dump(exp_obj, f, indent=2, ensure_ascii=False)

    # Register in model3.json
    m3_path = osp.join(model_dir, f"{name}.model3.json")
    with open(m3_path, encoding="utf-8") as f:
        m3 = json.load(f)
    exps = m3.setdefault("FileReferences", {}).setdefault("Expressions", [])
    if not any(e.get("File") == exp_file for e in exps):
        exps.append({"Name": args.display_name, "File": exp_file})
    with open(m3_path, "w", encoding="utf-8") as f:
        json.dump(m3, f, indent="\t", ensure_ascii=False)

    # Validate cdi3.json parameter existence
    cdi_path = osp.join(model_dir, f"{name}.cdi3.json")
    cdi_ids = set()
    if osp.isfile(cdi_path):
        with open(cdi_path, encoding="utf-8") as f:
            cdi_ids = {p["Id"] for p in json.load(f).get("Parameters", [])}
        if args.param_id not in cdi_ids:
            raise RuntimeError(f"Parameter '{args.param_id}' missing from {cdi_path}!")

    # Inject global toggle hotkey into all existing .vtube.json files in model_dir
    updated_vts = []
    for fn in sorted(os.listdir(model_dir)):
        if not fn.endswith(".vtube.json"):
            continue
        vp = osp.join(model_dir, fn)
        with open(vp, encoding="utf-8") as f:
            vts = json.load(f)
        hotkeys = vts.setdefault("Hotkeys", [])
        hotkeys = [h for h in hotkeys if h.get("File") != exp_file]
        hotkeys.append({
            "HotkeyID": uuid.uuid4().hex,
            "Name": args.display_name,
            "Action": "ToggleExpression",
            "File": exp_file,
            "Folder": "",
            "Position": {"X": 0.0, "Y": 0.0, "Z": 0.0, "Rotation": 0.0},
            "ColorOverlay": {"On": False, "IsStaticColor": False, "Display": -1, "WindowName": "", "IncludeLeft": False, "IncludeMid": False, "IncludeRight": False, "BaseValue": 0, "OverlayValue": 0, "Smoothing": 0, "IncludeItems": False, "StaticColor": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0}},
            "ColorScreenMultiplyPreset": {"ArtMeshMultiplyAndScreenColors": []},
            "HandGestureSettings": {"GestureLeft": "", "GestureRight": "", "GestureCombinator": "AND", "AllowMirroredGesture": False, "DeactivateExpWhenGestureNotDetected": False, "SecondsUntilDetection": 0.5, "SecondsDetected": 0.0, "PercentDetected": 0.0},
            "LoadModelSettings": {"LoadAtCurrentPosition": True},
            "TwitchTriggers": {"Active": False, "CooldownActive": False, "CooldownSeconds": 30.0, "ResetActive": False, "HideModelSeconds": 0.0, "ResetPhysics": False, "ResetMouth": False, "FollowActive": False, "SubActive": False, "SubMonths": 1, "GiftSubActive": False, "GiftSubCount": 1, "BitActive": False, "BitCount": 100, "BitExact": False, "RaidActive": False, "RaidViewers": 1, "RedeemActive": False, "RedeemID": "", "RedeemName": "", "ChatCommandActive": False, "ChatCommand": ""},
            "Triggers": {
                "Trigger1": args.trigger_mod,
                "Trigger2": args.trigger_key,
                "Trigger3": "",
                "ScreenButton": -1,
            },
            "IsGlobal": True,
            "IsActive": True,
            "Minimized": False,
            "StopsOnLastFrame": False,
            "DeactivateAfterKeyUp": False,
            "OnlyLoadOneRandomItem": False,
            "DeactivateAfterSeconds": False,
            "DeactivateAfterSecondsAmount": 10.0,
            "FadeSecondsAmount": float(args.fade_sec),
            "OnScreenHotkeyColor": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0},
        })
        vts["Hotkeys"] = hotkeys
        missing = sorted({p["OutputLive2D"] for p in vts.get("ParameterSettings", []) if p.get("OutputLive2D")} - cdi_ids) if cdi_ids else []
        with open(vp, "w", encoding="utf-8") as f:
            json.dump(vts, f, indent=4, ensure_ascii=False)
        updated_vts.append({"file": fn, "missing_cdi3_params": missing})

    res = {"ok": True, "exp_file": exp_file, "updated_vtube_configs": updated_vts}
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return res


# ---------------------------------------------------------------------------
# 5. IME-Safe Hardware Ctrl+G Auto_Vtb Export Helper
# ---------------------------------------------------------------------------

def cmd_export_hw_ctrl_g(args):
    """Focus Auto_Vtb (with SetWindowPos TOPMOST->NOTOPMOST foreground unlock) and trigger
    export cleanly: tries hardware Ctrl+G AND falls back to clicking the purple '生成并导出'
    button detected via PrintWindow if an inner widget swallowed the hotkey, then waits until
    psd2live MCP reports idle completion.
    """
    from step4b_articulated_arms_hands import Psd2LiveMCP

    ps_script = r"""
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinExportHW {
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpiContext);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
    [DllImport("user32.dll")] public static extern bool GetCursorPos(out PT p);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, uint d, UIntPtr e);
    [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
    [StructLayout(LayoutKind.Sequential)] public struct PT { public int X,Y; }
    public static bool ForceFocus(IntPtr hWnd) {
        uint cur = GetCurrentThreadId();
        IntPtr fg = GetForegroundWindow();
        uint d; uint fgt = fg != IntPtr.Zero ? GetWindowThreadProcessId(fg, out d) : 0;
        uint tgt = GetWindowThreadProcessId(hWnd, out d);
        if (fgt != 0 && fgt != cur) AttachThreadInput(cur, fgt, true);
        if (tgt != 0 && tgt != cur) AttachThreadInput(cur, tgt, true);
        ShowWindow(hWnd, 9);
        SetWindowPos(hWnd, new IntPtr(-1), 0, 0, 0, 0, 0x0003);
        SetWindowPos(hWnd, new IntPtr(-2), 0, 0, 0, 0, 0x0003);
        BringWindowToTop(hWnd);
        SetForegroundWindow(hWnd);
        if (tgt != 0 && tgt != cur) AttachThreadInput(cur, tgt, false);
        if (fgt != 0 && fgt != cur) AttachThreadInput(cur, fgt, false);
        System.Threading.Thread.Sleep(220);
        return GetForegroundWindow() == hWnd;
    }
    public static void ClickRel(IntPtr hWnd, int relX, int relY) {
        PT orig; GetCursorPos(out orig);
        RECT r; GetWindowRect(hWnd, out r);
        SetCursorPos(r.L + relX, r.T + relY);
        System.Threading.Thread.Sleep(50);
        mouse_event(0x0002, 0, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(45);
        mouse_event(0x0004, 0, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(60);
        SetCursorPos(orig.X, orig.Y);
    }
    public static void SendCtrlG() {
        keybd_event(0x11, 0, 0, UIntPtr.Zero);
        keybd_event(0x47, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(70);
        keybd_event(0x47, 0, 2, UIntPtr.Zero);
        keybd_event(0x11, 0, 2, UIntPtr.Zero);
    }
}
"@
[void][WinExportHW]::SetThreadDpiAwarenessContext([IntPtr](-4))
$p = Get-Process | Where-Object { ($_.ProcessName -eq "Auto_Vtb" -or $_.MainWindowTitle -like "*Auto_Vtb*") -and $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $p) { throw "Auto_Vtb window not found!" }
$hwnd = $p.MainWindowHandle
$focused = [WinExportHW]::ForceFocus($hwnd)
if (-not $focused) { Start-Sleep -Milliseconds 200; $focused = [WinExportHW]::ForceFocus($hwnd) }
if (-not $focused) { throw "Could not focus Auto_Vtb foreground window." }

# Detect purple 'Generate & Export' button directly via PrintWindow (immune to inner widget focus / IME)
$r = New-Object WinExportHW+RECT
[void][WinExportHW]::GetWindowRect($hwnd, [ref]$r)
$w = $r.R - $r.L; $h = $r.B - $r.T
$clicked = $false
if ($w -gt 600 -and $h -gt 400) {
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [void][WinExportHW]::PrintWindow($hwnd, $hdc, 2)
    $g.ReleaseHdc($hdc); $g.Dispose()
    $sumX = 0L; $sumY = 0L; $cnt = 0
    $xStart = [int]($w * 0.58); $yStart = [int]($h * 0.24); $yEnd = [int]($h * 0.42)
    for ($y = $yStart; $y -lt $yEnd; $y += 2) {
        for ($x = $xStart; $x -lt ($w - 6); $x += 4) {
            $c = $bmp.GetPixel($x, $y)
            if ($c.B -gt 210 -and $c.R -gt 90 -and $c.R -lt 170 -and $c.G -gt 70 -and $c.G -lt 140) {
                $sumX += $x; $sumY += $y; $cnt++
            }
        }
    }
    $bmp.Dispose()
    if ($cnt -gt 120) {
        $cx = [int]($sumX / $cnt); $cy = [int]($sumY / $cnt)
        [WinExportHW]::ClickRel($hwnd, $cx, $cy)
        Write-Output "TRIGGER=BUTTON($cx,$cy)"
        $clicked = $true
    }
}
if (-not $clicked) {
    [WinExportHW]::SendCtrlG()
    Write-Output "TRIGGER=HW_CTRL_G"
}
"""
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps_script], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f"Hardware Auto_Vtb export trigger failed: {r.stderr or r.stdout}")

    mcp = Psd2LiveMCP(timeout=60)
    deadline = time.time() + float(args.wait_timeout)
    time.sleep(2.5)
    last_state = {}
    while time.time() < deadline:
        st = mcp.call("project_get_state", {})
        last_state = st
        if not st.get("busy", False):
            break
        time.sleep(1.5)

    res = {
        "ok": not last_state.get("busy", True),
        "trigger": (r.stdout or "").strip(),
        "status": last_state.get("status", ""),
        "historyHeadNodeId": last_state.get("historyHeadNodeId", ""),
        "projectFile": last_state.get("projectFile", ""),
    }
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return res


def main():
    ap = argparse.ArgumentParser(description="Mode D: Studio Polish, Generative 4K Layer Refinement & Toggleable Pose Add-ons")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("matte-align", help="White-matte defringe + strict 1-CC + ECC align (CPU-only by default; optional --use-sr)")
    p1.add_argument("--input", required=True, help="White-background PNG/JPG generated by Nano Banana / image-generator")
    p1.add_argument("--output", required=True, help="Output tight-cropped 1-CC RGBA PNG")
    p1.add_argument("--reference", default="", help="Reference RGBA PNG (isolated layer OR full 3840x3840 master illustration with --roi)")
    p1.add_argument("--roi", default="", help="Optional x0,y0,x1,y1 crop ROI on --reference (e.g. master 3840 illustration)")
    p1.add_argument("--ref-left", type=int, default=0, help="Canvas left X of reference image (overridden by --roi)")
    p1.add_argument("--ref-top", type=int, default=0, help="Canvas top Y of reference image (overridden by --roi)")
    p1.add_argument("--white-thr", type=int, default=242)
    p1.add_argument("--chroma-thr", type=int, default=16)
    p1.add_argument("--pad", type=int, default=4)
    p1.add_argument("--weights", default="")
    p1.add_argument("--use-sr", action="store_true", help="Optional: run local 4x GPU RealESRGAN SR before matting (NOT required for Mode D)")
    p1.add_argument("--no-sr", action="store_true", help="Backward-compatible no-op (SR is already off by default)")
    p1.add_argument("--euclidean-only", action="store_true")
    p1.add_argument("--meta-json", default="")
    p1.add_argument("--meta-key", default="")
    p1.set_defaults(func=cmd_matte_align)

    p1b = sub.add_parser("assemble-hd-psd", help="Assemble aligned Nano Banana 4K layers directly into a 3840x3840 Auto_Vtb HD PSD")
    p1b.add_argument("--manifest", required=True, help="JSON manifest listing Nano Banana layers in bottom-to-top painter order")
    p1b.add_argument("--output-psd", required=True, help="Output 3840x3840 HD PSD path (e.g. <CHAR_DIR>/project/<Name>_3x_HD.psd)")
    p1b.add_argument("--base-psd", default="", help="Optional base 3x PSD to retain untouched facial micro-layers in hybrid mode")
    p1b.add_argument("--orig-ref", default="", help="Optional 3840x3840 original illustration for side-by-side QA composite")
    p1b.add_argument("--preview-png", default="", help="Optional lime-green (#DCFA9E) QA preview output PNG")
    p1b.add_argument("--enforce-1cc", action="store_true", help="Enforce strict 1-CC on each layer during PSD assembly")
    p1b.set_defaults(func=cmd_assemble_hd_psd)

    p2 = sub.add_parser("split-pose-overlay", help="3-way depth split of chest-height pose/prop overlay against topwear")
    p2.add_argument("--aligned-rgba", required=True)
    p2.add_argument("--topwear-png", required=True)
    p2.add_argument("--topwear-bbox", required=True, help="x0,y0,x1,y1 in 3840 canvas")
    p2.add_argument("--origin-x", type=int, required=True)
    p2.add_argument("--origin-y", type=int, required=True)
    p2.add_argument("--out-dir", required=True)
    p2.add_argument("--prefix", default="gamepad")
    p2.add_argument("--vest-half-width", type=int, default=245)
    p2.add_argument("--cape-max-y", type=int, default=385)
    p2.add_argument("--prop-top-y", type=int, default=0)
    p2.set_defaults(func=cmd_split_pose_overlay)

    p3 = sub.add_parser("sync-import-prune", help="Manifest-driven live Auto_Vtb layer replacement + sentinel-guarded prune + bbox audit")
    p3.add_argument("--manifest", required=True, help="Path to Mode D sync manifest JSON")
    p3.set_defaults(func=cmd_sync_import_prune)

    p4 = sub.add_parser("inject-toggle-mode", help="Create & register hotkey-toggled Cubism expression in model3.json & vtube.json")
    p4.add_argument("--model-dir", required=True)
    p4.add_argument("--name", required=True, help="Cubism model ASCII name (e.g. CharacterName)")
    p4.add_argument("--param-id", default="ParamGamepadMode")
    p4.add_argument("--slug", default="gamepad")
    p4.add_argument("--display-name", default="Gamepad Mode")
    p4.add_argument("--trigger-mod", default="Alt")
    p4.add_argument("--trigger-key", default="G")
    p4.add_argument("--fade-sec", type=float, default=0.18)
    p4.add_argument("--suppress-hand-tracking", action="store_true")
    p4.set_defaults(func=cmd_inject_toggle_mode)

    p5 = sub.add_parser("export-hw-ctrl-g", help="IME-safe Windows hardware Ctrl+G export in Auto_Vtb")
    p5.add_argument("--wait-timeout", type=int, default=90)
    p5.set_defaults(func=cmd_export_hw_ctrl_g)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
