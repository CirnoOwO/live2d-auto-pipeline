#!/usr/bin/env python3
"""Phase 1: Split a single character illustration into a layered 1x Live2D PSD using see-through.

Usage:
    E:/live2d/see-through/.venv/Scripts/python.exe step1_seethrough_split.py \
        --image "E:/live2d/character/front.jpg" \
        --out-dir "E:/live2d/character/work" \
        [--seed 42] [--steps 30] [--resolution 1280] [--no-lrsplit]
"""

import argparse
import gc
import os
import os.path as osp
import sys
import time
import torch

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from workspace_discovery import discover_seethrough_dir

DEFAULT_REPO_ROOT = discover_seethrough_dir() or os.environ.get("SEETHROUGH_DIR", "")


def parse_args():
    p = argparse.ArgumentParser(description="Run see-through (LayerDiff3D + Marigold) to generate a layered PSD.")
    p.add_argument("--image", required=True, help="Path to source front-facing character image (PNG/JPG).")
    p.add_argument("--out-dir", required=True, help="Output directory for extracted layers and PSD.")
    p.add_argument("--seethrough-dir", default=DEFAULT_REPO_ROOT, help="Local path to see-through repository (or set SEETHROUGH_DIR).")
    p.add_argument("--layerdiff-dir", default="", help="Local path to seethroughv0.0.2_layerdiff3d (defaults to <seethrough-dir>/models/...).")
    p.add_argument("--marigold-dir", default="", help="Local path to seethroughv0.0.1_marigold (defaults to <seethrough-dir>/models/...).")
    p.add_argument("--seed", type=int, default=42, help="Random seed.")
    p.add_argument("--steps", type=int, default=30, help="Denoising steps for LayerDiff3D.")
    p.add_argument("--resolution", type=int, default=1280, help="Base working resolution (default 1280).")
    p.add_argument("--depth-resolution", type=int, default=768, help="Marigold depth resolution (default 768).")
    p.add_argument("--no-lrsplit", action="store_true", help="Disable left/right splitting (not recommended for Live2D).")
    return p.parse_args()


def main():
    args = parse_args()
    repo_root = osp.abspath(args.seethrough_dir)
    layerdiff_dir = args.layerdiff_dir or osp.join(repo_root, "models", "seethroughv0.0.2_layerdiff3d")
    marigold_dir = args.marigold_dir or osp.join(repo_root, "models", "seethroughv0.0.1_marigold")

    src_img = osp.abspath(args.image)
    out_dir = osp.abspath(args.out_dir)
    if not osp.isfile(src_img):
        raise FileNotFoundError(f"Input image not found: {src_img}")
    if not osp.isdir(repo_root):
        raise FileNotFoundError(f"see-through repo not found: {repo_root} (pass --seethrough-dir or set SEETHROUGH_DIR)")
    os.makedirs(out_dir, exist_ok=True)

    # Keep HuggingFace / PyTorch caches inside the user's install root (never pollute C:\Users\.cache)
    cache_root = osp.join(repo_root, "models", ".cache")
    os.makedirs(cache_root, exist_ok=True)
    os.environ.setdefault("HF_HOME", osp.join(cache_root, "huggingface"))
    os.environ.setdefault("TORCH_HOME", osp.join(cache_root, "torch"))

    os.chdir(repo_root)
    sys.path.insert(0, osp.join(repo_root, "inference", "scripts"))
    sys.path.insert(0, repo_root)

    from modules.layerdiffuse.vae import TransparentVAE
    from modules.layerdiffuse.layerdiff3d import UNetFrameConditionModel
    from inference_psd_blockswap import KDiffusionStableDiffusionXLPipelineBlockSwap
    from inference_psd_quantized import build_marigold_pipeline, run_layerdiff, run_marigold
    from utils.inference_utils import further_extr

    t_start = time.time()
    srcname = osp.basename(osp.splitext(src_img)[0])
    saved = osp.join(out_dir, srcname)
    os.makedirs(saved, exist_ok=True)

    print(f"[1/3] Loading LayerDiff3D (bf16 + blockswap) from {layerdiff_dir}...", flush=True)
    trans_vae = TransparentVAE.from_pretrained(layerdiff_dir, subfolder="trans_vae", local_files_only=True)
    unet = UNetFrameConditionModel.from_pretrained(layerdiff_dir, subfolder="unet", local_files_only=True)
    pipeline = KDiffusionStableDiffusionXLPipelineBlockSwap.from_pretrained(
        layerdiff_dir, trans_vae=trans_vae, unet=unet, scheduler=None, local_files_only=True
    )
    pipeline.enable_blockswap(device="cuda")
    pipeline.cache_tag_embeds()

    print(f"[1/3] Running LayerDiff3D (res={args.resolution}, steps={args.steps}, seed={args.seed})...", flush=True)
    t1 = time.time()
    run_layerdiff(pipeline, src_img, out_dir, args.seed, args.steps, args.resolution)
    print(f"[1/3] LayerDiff3D done in {time.time() - t1:.1f}s", flush=True)

    del pipeline, unet, trans_vae
    gc.collect()
    torch.cuda.empty_cache()

    print(f"\n[2/3] Loading Marigold depth from {marigold_dir}...", flush=True)
    marigold_args = argparse.Namespace(
        quant_mode="none",
        cpu_offload=False,
        group_offload=True,
        repo_id_depth=marigold_dir,
    )
    marigold_pipe = build_marigold_pipeline(marigold_args)

    print(f"[2/3] Running Marigold depth (res={args.depth_resolution})...", flush=True)
    t2 = time.time()
    run_marigold(marigold_pipe, src_img, out_dir, args.seed, args.depth_resolution)
    print(f"[2/3] Marigold depth done in {time.time() - t2:.1f}s", flush=True)

    del marigold_pipe
    gc.collect()
    torch.cuda.empty_cache()

    tblr_split = not args.no_lrsplit
    print(f"\n[3/3] Assembling layered PSD (tblr_split={tblr_split})...", flush=True)
    further_extr(saved, rotate=False, save_to_psd=True, tblr_split=tblr_split)

    suffix = "_lrsplit.psd" if tblr_split else ".psd"
    expected_psd = osp.join(out_dir, f"{srcname}{suffix}")
    fallback_psd = osp.join(out_dir, f"{srcname}.psd")
    actual_psd = expected_psd if osp.isfile(expected_psd) else (fallback_psd if osp.isfile(fallback_psd) else expected_psd)
    print(f"\nALL DONE in {time.time() - t_start:.1f}s!", flush=True)
    print(f"Resolved PSD: {actual_psd} (exists={osp.isfile(actual_psd)})", flush=True)


if __name__ == "__main__":
    main()
