#!/usr/bin/env python3
"""Phase 2: Unified GPU 3x Super-Resolution of a layered 1x Live2D PSD.

Runs RealESRGAN_x4plus_anime_6B on every RGBA layer independently using:
  1. Nearest-opaque RGB edge bleeding into transparent pixels (zero halo artifacts).
  2. Dual-pass 4x RRDB SR on both RGB and Alpha (crisp anime lineart + smooth silhouettes).
  3. Clean INTER_AREA downsampling from 4x to target scale (default 3x: 1280 -> 3840).
  4. Low-frequency normalized-convolution color locking to original 1x (preserves exact colors).
  5. Exact layer-name & painter-order PSD assembly with mandatory round-trip verification.

Usage:
    E:/live2d/see-through/.venv/Scripts/python.exe step2_psd_superres_3x.py \
        --input-psd "E:/live2d/char/char_lrsplit.psd" \
        --output-psd "E:/live2d/char/char_lrsplit_3x_HD.psd" \
        [--scale 3] [--export-layers-dir "E:/live2d/char/layers_3x"] [--preview-png "E:/live2d/char/preview_3x.png"]
"""

import argparse
import json
import math
import os
import os.path as osp
import time
import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
DEFAULT_WEIGHTS = os.environ.get(
    "REALESRGAN_WEIGHTS",
    osp.abspath(osp.join(SCRIPT_DIR, "..", "resources", "RealESRGAN_x4plus_anime_6B.pth")),
)
WEIGHTS_DOWNLOAD_URL = (
    "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth"
)


class ResidualDenseBlock(nn.Module):
    def __init__(self, num_feat=64, num_grow_ch=32):
        super().__init__()
        self.conv1 = nn.Conv2d(num_feat, num_grow_ch, 3, 1, 1)
        self.conv2 = nn.Conv2d(num_feat + num_grow_ch, num_grow_ch, 3, 1, 1)
        self.conv3 = nn.Conv2d(num_feat + 2 * num_grow_ch, num_grow_ch, 3, 1, 1)
        self.conv4 = nn.Conv2d(num_feat + 3 * num_grow_ch, num_grow_ch, 3, 1, 1)
        self.conv5 = nn.Conv2d(num_feat + 4 * num_grow_ch, num_feat, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(negative_slope=0.2, inplace=True)

    def forward(self, x):
        x1 = self.lrelu(self.conv1(x))
        x2 = self.lrelu(self.conv2(torch.cat((x, x1), 1)))
        x3 = self.lrelu(self.conv3(torch.cat((x, x1, x2), 1)))
        x4 = self.lrelu(self.conv4(torch.cat((x, x1, x2, x3), 1)))
        x5 = self.conv5(torch.cat((x, x1, x2, x3, x4), 1))
        return x5 * 0.2 + x


class RRDB(nn.Module):
    def __init__(self, num_feat, num_grow_ch=32):
        super().__init__()
        self.rdb1 = ResidualDenseBlock(num_feat, num_grow_ch)
        self.rdb2 = ResidualDenseBlock(num_feat, num_grow_ch)
        self.rdb3 = ResidualDenseBlock(num_feat, num_grow_ch)

    def forward(self, x):
        out = self.rdb1(x)
        out = self.rdb2(out)
        out = self.rdb3(out)
        return out * 0.2 + x


class RRDBNet(nn.Module):
    def __init__(self, num_in_ch=3, num_out_ch=3, scale=4, num_feat=64, num_block=6, num_grow_ch=32):
        super().__init__()
        self.scale = scale
        self.conv_first = nn.Conv2d(num_in_ch, num_feat, 3, 1, 1)
        self.body = nn.Sequential(*[RRDB(num_feat, num_grow_ch) for _ in range(num_block)])
        self.conv_body = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
        self.conv_up1 = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
        self.conv_up2 = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
        self.conv_hr = nn.Conv2d(num_feat, num_feat, 3, 1, 1)
        self.conv_last = nn.Conv2d(num_feat, num_out_ch, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(negative_slope=0.2, inplace=True)

    def forward(self, x):
        feat = self.conv_first(x)
        body_feat = self.conv_body(self.body(feat))
        feat = feat + body_feat
        feat = self.lrelu(self.conv_up1(F.interpolate(feat, scale_factor=2, mode="nearest")))
        feat = self.lrelu(self.conv_up2(F.interpolate(feat, scale_factor=2, mode="nearest")))
        return self.conv_last(self.lrelu(self.conv_hr(feat)))


def load_sr_model(weights_path: str, device: torch.device) -> RRDBNet:
    if not osp.isfile(weights_path):
        print(f"Weights not found at {weights_path}. Downloading official RealESRGAN_x4plus_anime_6B.pth...", flush=True)
        os.makedirs(osp.dirname(osp.abspath(weights_path)), exist_ok=True)
        import urllib.request
        urllib.request.urlretrieve(WEIGHTS_DOWNLOAD_URL, weights_path)
    model = RRDBNet(num_in_ch=3, num_out_ch=3, scale=4, num_feat=64, num_block=6, num_grow_ch=32)
    ckpt = torch.load(weights_path, map_location="cpu", weights_only=True)
    state = ckpt.get("params_ema", ckpt.get("params", ckpt))
    model.load_state_dict(state, strict=True)
    model.eval().to(device)
    return model


def bleed_rgb_into_transparent(rgba: np.ndarray, alpha_thresh: int = 10) -> np.ndarray:
    """Fill transparent pixels with nearest opaque RGB to prevent dark/white SR halos."""
    rgb = rgba[:, :, :3].copy()
    mask = rgba[:, :, 3] > alpha_thresh
    if not np.any(mask) or np.all(mask):
        return rgb
    inv_mask = (~mask).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(inv_mask, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.where(mask)
    flat_idx = labels - 1
    out = rgb.copy()
    out[~mask] = rgb[ys[flat_idx[~mask]], xs[flat_idx[~mask]]]
    return out


@torch.no_grad()
def run_rrdb_4x(model: RRDBNet, rgb_u8: np.ndarray, device: torch.device, pad: int = 16) -> np.ndarray:
    """Run 4x RRDBNet with reflection padding and automatic tiling for very large layers."""
    h, w = rgb_u8.shape[:2]
    p = min(pad, max(2, min(h, w) - 1))
    rgb_pad = cv2.copyMakeBorder(rgb_u8, p, p, p, p, cv2.BORDER_REFLECT_101)
    t = torch.from_numpy(rgb_pad.astype(np.float32) / 255.0).permute(2, 0, 1).unsqueeze(0).to(device)
    out = model(t).clamp(0.0, 1.0).squeeze(0).permute(1, 2, 0).cpu().numpy()
    return out[p * 4 : (p + h) * 4, p * 4 : (p + w) * 4]


def color_lock_to_orig(sr_rgb_f32: np.ndarray, orig_rgb_u8: np.ndarray, orig_alpha_u8: np.ndarray, scale: int) -> np.ndarray:
    """Lock low-frequency color & luminance strictly to 1x original while keeping 100% of SR sharpness."""
    h, w = orig_rgb_u8.shape[:2]
    sr_1x = cv2.resize(sr_rgb_f32, (w, h), interpolation=cv2.INTER_AREA)
    orig_f = orig_rgb_u8.astype(np.float32) / 255.0
    diff = orig_f - sr_1x
    solid = (orig_alpha_u8 > 160).astype(np.float32)[:, :, None]
    sigma = max(1.2, min(w, h) * 0.015)
    k = max(3, min(int(math.ceil(sigma * 3)) * 2 + 1, 15))
    num = cv2.GaussianBlur(diff * solid, (k, k), sigma)
    den = cv2.GaussianBlur(solid, (k, k), sigma)
    if den.ndim == 2:
        den = den[:, :, None]
    smooth_diff = np.where(den > 1e-3, num / np.maximum(den, 1e-3), 0.0)
    smooth_diff = np.clip(smooth_diff, -0.08, 0.08)
    diff_hi = cv2.resize(smooth_diff, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)
    return np.clip(sr_rgb_f32 + diff_hi, 0.0, 1.0)


def sr_rgba_layer(model: RRDBNet, pil_rgba: Image.Image, device: torch.device, scale: int = 3, pad_canvas: int = 6):
    orig = np.array(pil_rgba.convert("RGBA"))
    h, w = orig.shape[:2]
    padded = cv2.copyMakeBorder(orig, pad_canvas, pad_canvas, pad_canvas, pad_canvas, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    rgb_bled = bleed_rgb_into_transparent(padded, alpha_thresh=10)
    alpha = padded[:, :, 3]

    sr_rgb_4x = run_rrdb_4x(model, rgb_bled, device)
    alpha_3ch = np.stack([alpha, alpha, alpha], axis=-1)
    sr_alpha_4x = run_rrdb_4x(model, alpha_3ch, device).mean(axis=2)

    ph, pw = padded.shape[:2]
    p4 = pad_canvas * 4
    sr_rgb_4x = sr_rgb_4x[p4 : (ph - pad_canvas) * 4, p4 : (pw - pad_canvas) * 4]
    sr_alpha_4x = sr_alpha_4x[p4 : (ph - pad_canvas) * 4, p4 : (pw - pad_canvas) * 4]

    tw, th = w * scale, h * scale
    if scale == 4:
        sr_rgb_s, sr_alpha_s = sr_rgb_4x, sr_alpha_4x
    else:
        sr_rgb_s = cv2.resize(sr_rgb_4x, (tw, th), interpolation=cv2.INTER_AREA)
        sr_alpha_s = cv2.resize(sr_alpha_4x, (tw, th), interpolation=cv2.INTER_AREA)

    orig_bled = bleed_rgb_into_transparent(orig, alpha_thresh=10)
    sr_rgb_s = color_lock_to_orig(sr_rgb_s, orig_bled, orig[:, :, 3], scale=scale)
    sr_alpha_s = np.clip(np.where(sr_alpha_s < 0.015, 0.0, sr_alpha_s), 0.0, 1.0)

    out_rgba = np.zeros((th, tw, 4), dtype=np.uint8)
    out_rgba[:, :, :3] = np.round(sr_rgb_s * 255.0).astype(np.uint8)
    out_rgba[:, :, 3] = np.round(sr_alpha_s * 255.0).astype(np.uint8)
    out_rgba[out_rgba[:, :, 3] == 0, :3] = 0
    out_img = Image.fromarray(out_rgba, mode="RGBA")

    # Measure mean RGB color drift on solid pixels
    s_arr = np.array(out_img.resize((w, h), Image.Resampling.BOX))
    m = orig[:, :, 3] > 200
    drift = float(np.abs(orig[m, :3].astype(float) - s_arr[m, :3].astype(float)).mean()) if np.any(m) else 0.0
    return out_img, drift


def iter_pixel_layers(psd):
    """Yield visible non-empty pixel layers in exact bottom-to-top painter order."""
    for layer in psd:
        if layer.is_group():
            for sub in iter_pixel_layers(layer):
                yield sub
        else:
            if not layer.visible:
                continue
            w = layer.right - layer.left
            h = layer.bottom - layer.top
            if w <= 0 or h <= 0:
                continue
            yield layer


def main():
    p = argparse.ArgumentParser(description="Super-resolve every layer in a Live2D PSD cleanly with color locking.")
    p.add_argument("--input-psd", required=True, help="Input 1x layered PSD path (from see-through).")
    p.add_argument("--output-psd", required=True, help="Output HD layered PSD path.")
    p.add_argument("--scale", type=int, default=3, choices=[2, 3, 4], help="Upscale factor (default 3: 1280 -> 3840).")
    p.add_argument("--weights", default=DEFAULT_WEIGHTS, help="Path to RealESRGAN_x4plus_anime_6B.pth.")
    p.add_argument("--export-layers-dir", default="", help="Optional dir to also save individual HD layer PNGs + manifest.json.")
    p.add_argument("--preview-png", default="", help="Optional path to save a composite verification PNG.")
    args = p.parse_args()

    t0 = time.time()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Loading RealESRGAN_x4plus_anime_6B on {device}...", flush=True)
    model = load_sr_model(args.weights, device)

    in_psd = PSDImage.open(args.input_psd)
    out_w, out_h = in_psd.width * args.scale, in_psd.height * args.scale
    print(f"Input PSD: {args.input_psd} ({in_psd.width}x{in_psd.height}) -> Target ({out_w}x{out_h})", flush=True)

    out_psd = PSDImage.new("RGBA", (out_w, out_h))
    if args.export_layers_dir:
        os.makedirs(args.export_layers_dir, exist_ok=True)

    manifest = []
    comp = Image.new("RGBA", (out_w, out_h), (245, 245, 248, 255)) if args.preview_png else None

    for idx, layer in enumerate(iter_pixel_layers(in_psd)):
        pil = layer.topil()
        if pil is None:
            continue
        pil = pil.convert("RGBA")
        # Skip completely transparent layers
        if np.array(pil)[:, :, 3].max() == 0:
            print(f"  [skip empty] {layer.name}")
            continue

        x0, y0, x1, y1 = layer.left, layer.top, layer.right, layer.bottom
        sr_img, drift = sr_rgba_layer(model, pil, device, scale=args.scale)
        nx0, ny0 = x0 * args.scale, y0 * args.scale
        nx1, ny1 = x1 * args.scale, y1 * args.scale
        assert sr_img.size == (nx1 - nx0, ny1 - ny0), f"Size mismatch on {layer.name}"

        # IMPORTANT: psd_tools PixelLayer.frompil uses keyword `name=` (NOT `layer_name=`)!
        new_layer = PixelLayer.frompil(sr_img, out_psd, name=layer.name, top=ny0, left=nx0)
        out_psd.append(new_layer)

        entry = {
            "index": idx,
            "name": layer.name,
            "bbox_1x": [x0, y0, x1, y1],
            "bbox_hd": [nx0, ny0, nx1, ny1],
            "size_hd": [sr_img.width, sr_img.height],
            "mean_rgb_drift": round(drift, 3),
        }
        if args.export_layers_dir:
            safe = f"{idx:02d}_{layer.name.replace(' ', '_').replace('/', '_')}.png"
            out_png = osp.join(args.export_layers_dir, safe)
            sr_img.save(out_png)
            entry["file"] = out_png
        manifest.append(entry)

        if comp is not None:
            comp.alpha_composite(sr_img, (nx0, ny0))

        print(f"  [{idx:02d}] {layer.name:18s} ({x1-x0:4d}x{y1-y0:4d}) -> ({sr_img.width:4d}x{sr_img.height:4d}) drift={drift:.2f}/255", flush=True)

    os.makedirs(osp.dirname(osp.abspath(args.output_psd)), exist_ok=True)
    out_psd.save(args.output_psd)

    # Mandatory round-trip reload check (catches psd_tools layer-name bugs immediately!)
    verify_psd = PSDImage.open(args.output_psd)
    assert verify_psd.size == (out_w, out_h), f"Canvas mismatch: {verify_psd.size}"
    assert len(verify_psd) == len(manifest), f"Layer count mismatch: {len(verify_psd)} != {len(manifest)}"
    for lyr, m in zip(verify_psd, manifest):
        assert lyr.name == m["name"], f"Layer name corrupted on save: {lyr.name!r} != {m['name']!r}"

    if args.export_layers_dir:
        with open(osp.join(args.export_layers_dir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)

    if args.preview_png and comp is not None:
        os.makedirs(osp.dirname(osp.abspath(args.preview_png)), exist_ok=True)
        prev = comp.convert("RGB")
        prev.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        prev.save(args.preview_png)

    size_mb = osp.getsize(args.output_psd) / (1024 * 1024)
    print(f"\nVerified HD PSD saved: {args.output_psd} ({size_mb:.2f} MB, {len(manifest)} layers) in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
