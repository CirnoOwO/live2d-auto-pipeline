#!/usr/bin/env python3
"""Phase 6: Generate a crisp 512x512 VTube Studio model icon from a transparent bust render PNG.

Usage:
    E:/live2d/see-through/.venv/Scripts/python.exe step6_generate_vts_icon.py \
        --input-png "bust_render_1024.png" \
        --output-png "E:/live2d/MyChar/MyChar/icon.png" \
        [--size 512] [--style sky-tech] [--shift-y 14] [--preview-png "icon_preview.png"]
"""

import argparse
import glob
import json
import os
import os.path as osp
import uuid
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PALETTES = {
    "sky-tech": {
        "top": (218, 238, 255),
        "bot": (242, 240, 255),
        "vig": (150, 195, 245),
        "dot": (90, 145, 220),
    },
    "soft-warm": {
        "top": (255, 236, 226),
        "bot": (255, 246, 240),
        "vig": (245, 190, 175),
        "dot": (210, 130, 115),
    },
    "clean-mint": {
        "top": (220, 248, 238),
        "bot": (242, 252, 248),
        "vig": (150, 220, 195),
        "dot": (75, 175, 145),
    },
    "clean-white": {
        "top": (245, 247, 252),
        "bot": (252, 252, 255),
        "vig": (215, 222, 235),
        "dot": (140, 155, 180),
    },
}


def main():
    p = argparse.ArgumentParser(description="Create a VTube Studio 512x512 rounded-square-friendly icon.")
    p.add_argument("--input-png", required=True, help="Transparent square bust render PNG (e.g. 1024x1024 from view_render_model).")
    p.add_argument("--output-png", required=True, help="Destination icon.png path inside the model folder.")
    p.add_argument("--size", type=int, default=512, help="Final icon resolution (default 512).")
    p.add_argument("--style", choices=list(PALETTES.keys()), default="sky-tech", help="Background palette style.")
    p.add_argument("--shift-y", type=int, default=14, help="Vertical downward offset in 1024-space for rounded-corner breathing room.")
    p.add_argument("--preview-png", default="", help="Optional VTube Studio rounded-square preview output path.")
    args = p.parse_args()

    work_s = 1024
    fg = Image.open(args.input_png).convert("RGBA")
    if fg.size != (work_s, work_s):
        fg = fg.resize((work_s, work_s), Image.Resampling.LANCZOS)

    pal = PALETTES[args.style]
    yy, xx = np.mgrid[0:work_s, 0:work_s].astype(np.float32) / (work_s - 1)
    t = np.clip(0.65 * yy + 0.35 * xx, 0.0, 1.0)
    c_top = np.array(pal["top"], dtype=np.float32)
    c_bot = np.array(pal["bot"], dtype=np.float32)
    bg_rgb = c_top * (1.0 - t[..., None]) + c_bot * t[..., None]

    dist = np.sqrt(((xx - 0.50) ** 2) + ((yy - 0.44) ** 2))
    glow = np.exp(-((dist / 0.42) ** 2))[..., None]
    bg_rgb = bg_rgb * (1.0 - 0.45 * glow) + 255.0 * (0.45 * glow)

    vig = np.clip((dist - 0.45) / 0.45, 0.0, 1.0)[..., None] ** 1.6
    bg_rgb = bg_rgb * (1.0 - 0.22 * vig) + np.array(pal["vig"], dtype=np.float32) * (0.22 * vig)

    bg = Image.fromarray(np.clip(bg_rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

    # Subtle background dot grid fading near center
    dots = Image.new("RGBA", (work_s, work_s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dots)
    dr, dg, db = pal["dot"]
    for y in range(24, work_s, 48):
        for x in range(24, work_s, 48):
            d = ((x / work_s - 0.5) ** 2 + (y / work_s - 0.45) ** 2) ** 0.5
            a = int(np.clip((d - 0.22) * 75, 0, 32))
            if a > 2:
                draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(dr, dg, db, a))
    bg = Image.alpha_composite(bg, dots)

    # White silhouette halo for crisp icon readability
    fg_shifted = Image.new("RGBA", (work_s, work_s), (0, 0, 0, 0))
    fg_shifted.paste(fg, (0, args.shift_y))
    halo_mask = fg_shifted.split()[3].filter(ImageFilter.GaussianBlur(radius=18))
    halo = Image.new("RGBA", (work_s, work_s), (255, 255, 255, 0))
    halo_a = np.clip(np.array(halo_mask, dtype=np.float32) * 0.65, 0, 255).astype(np.uint8)
    halo.putalpha(Image.fromarray(halo_a, mode="L"))
    bg = Image.alpha_composite(bg, halo)

    comp = Image.alpha_composite(bg, fg_shifted).convert("RGB")
    icon = comp.resize((args.size, args.size), Image.Resampling.LANCZOS)

    os.makedirs(osp.dirname(osp.abspath(args.output_png)), exist_ok=True)
    icon.save(args.output_png, format="PNG", optimize=True)
    print(f"Saved VTS icon: {args.output_png} ({args.size}x{args.size}, {osp.getsize(args.output_png):,} bytes)")

    # Auto-create or update <ModelName>.vtube.json so VTube Studio loads icon.png automatically!
    model_dir = osp.dirname(osp.abspath(args.output_png))
    icon_rel = osp.basename(args.output_png)
    vtube_path = ensure_vtube_json_icon(model_dir, icon_rel)
    if vtube_path:
        print(f"Bound icon in VTube Studio config: {vtube_path} (Icon={icon_rel!r})")

    if args.preview_png:
        os.makedirs(osp.dirname(osp.abspath(args.preview_png)), exist_ok=True)
        prev = Image.new("RGB", (args.size + 300, args.size), (240, 252, 232))
        prev.paste(icon, (0, 0))
        thumb = icon.resize((220, 220), Image.Resampling.LANCZOS)
        mask = Image.new("L", (220, 220), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, 219, 219], radius=48, fill=255)
        prev.paste(thumb, (args.size + 40, (args.size - 220) // 2), mask)
        ImageDraw.Draw(prev).rounded_rectangle(
            [args.size + 40, (args.size - 220) // 2, args.size + 259, (args.size - 220) // 2 + 219],
            radius=48,
            outline=(30, 30, 30),
            width=4,
        )
        prev.save(args.preview_png)
        print(f"Saved preview: {args.preview_png}")


def build_default_vtube_json(model_name: str, model3_file: str, icon_file: str) -> dict:
    """Create a VTube Studio v1 .vtube.json with Icon bound and standard 15 tracking parameters."""
    def p(name, inp, in_lo, in_hi, out_lo, out_hi, out_id, smooth, breath=False):
        return {
            "Folder": "",
            "Name": name,
            "Input": inp,
            "InputRangeLower": in_lo,
            "InputRangeUpper": in_hi,
            "OutputRangeLower": out_lo,
            "OutputRangeUpper": out_hi,
            "ClampInput": False,
            "ClampOutput": False,
            "UseBlinking": False,
            "UseBreathing": breath,
            "OutputLive2D": out_id,
            "Smoothing": smooth,
            "Minimized": False,
        }

    return {
        "Version": 1,
        "Name": model_name,
        "ModelID": uuid.uuid4().hex,
        "FileReferences": {
            "Icon": icon_file,
            "Model": model3_file,
            "IdleAnimation": "",
            "IdleAnimationWhenTrackingLost": "",
        },
        "SavedModelPosition": {
            "Position": {"x": 0.0, "y": 0.0, "z": 0.0},
            "Rotation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
            "Scale": {"x": 1.0, "y": 1.0, "z": 1.0},
        },
        "ModelPositionMovement": {
            "Use": True,
            "X": 6,
            "Y": 8,
            "Z": 11,
            "SmoothingX": 10,
            "SmoothingY": 10,
            "SmoothingZ": 10,
        },
        "PhysicsSettings": {
            "Use": True,
            "UseLegacyPhysics": False,
            "Live2DPhysicsFPS": 3,
            "PhysicsStrength": 50,
            "WindStrength": 0,
            "DraggingPhysicsStrength": 10,
        },
        "GeneralSettings": {
            "ModelVolume": 90,
            "TimeUntilTrackingLostIdleAnimation": 0.0,
            "WorkshopSharingForbidden": True,
            "EnableExpressionSaving": True,
        },
        "ParameterSettings": [
            p("Face Left/Right Rotation", "FaceAngleX", -30.0, 30.0, -30.0, 30.0, "ParamAngleX", 15),
            p("Face Up/Down Rotation", "FaceAngleY", -20.0, 20.0, -30.0, 30.0, "ParamAngleY", 15),
            p("Face Lean Rotation", "FaceAngleZ", -30.0, 30.0, -30.0, 30.0, "ParamAngleZ", 30),
            p("Body Rotation X", "FaceAngleX", -30.0, 30.0, -10.0, 10.0, "ParamBodyAngleX", 20),
            p("Body Rotation Y", "FaceAngleY", -30.0, 30.0, -10.0, 10.0, "ParamBodyAngleY", 20),
            p("Body Rotation Z", "FaceAngleZ", -30.0, 30.0, -10.0, 10.0, "ParamBodyAngleZ", 20),
            p("Eye Open Left", "EyeOpenLeft", 0.0, 1.0, 0.0, 1.9, "ParamEyeLOpen", 10),
            p("Eye Open Right", "EyeOpenRight", 0.0, 1.0, 0.0, 1.9, "ParamEyeROpen", 10),
            p("Eye X", "EyeRightX", -1.0, 1.0, 1.0, -1.0, "ParamEyeBallX", 8),
            p("Eye Y", "EyeRightY", -1.0, 1.0, -1.0, 1.0, "ParamEyeBallY", 8),
            p("Brow Height Left", "Brows", 0.0, 1.0, -1.0, 1.0, "ParamBrowLY", 10),
            p("Brow Height Right", "Brows", 0.0, 1.0, -1.0, 1.0, "ParamBrowRY", 10),
            p("Mouth Smile", "MouthSmile", 0.0, 1.0, -1.0, 1.0, "ParamMouthForm", 0),
            p("Mouth Open", "MouthOpen", 0.0, 1.0, 0.0, 2.1, "ParamMouthOpenY", 0),
            p("Auto Breath", "", 0.0, 1.0, 0.0, 1.0, "ParamBreath", 0, breath=True),
        ],
        "Hotkeys": [],
        "ModelFolder": "<VTS_MODEL_BASE_PATH_PLACEHOLDER>",
    }


def ensure_vtube_json_icon(model_dir: str, icon_filename: str = "icon.png") -> str | None:
    """Create or update <ModelName>.vtube.json inside model_dir so VTS auto-displays icon.png."""
    existing = sorted(glob.glob(osp.join(model_dir, "*.vtube.json")))
    if existing:
        vtube_path = existing[0]
        with open(vtube_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("FileReferences", {})["Icon"] = icon_filename
        with open(vtube_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        return vtube_path

    model3s = sorted(glob.glob(osp.join(model_dir, "*.model3.json")))
    if not model3s:
        return None
    model3_name = osp.basename(model3s[0])
    model_name = model3_name[: -len(".model3.json")]
    vtube_path = osp.join(model_dir, f"{model_name}.vtube.json")
    data = build_default_vtube_json(model_name, model3_name, icon_filename)
    with open(vtube_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    return vtube_path


if __name__ == "__main__":
    main()
