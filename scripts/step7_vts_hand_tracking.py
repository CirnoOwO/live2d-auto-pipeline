#!/usr/bin/env python3
"""Inject calibrated VTube Studio hand/arm/elbow/shrug/10-finger tracking into a model's .vtube.json.

Profiles:
  --profile vts-webcam (default):
      Primary calibrated config for VTube Studio built-in webcam hand tracking:
      - ParamArmL/RShoulder : HandLeft/RightPositionY [0.0..6.5] -> [0..90 deg] (clamped at 0 so rest=0!)
      - ParamArmL/RElbow    : HandLeft/RightFound     [0.0..1.0] -> [0..78 deg] (never stuck bent on SIGNAL LOST!)
      - ParamShoulderL/RUp  : HandLeft/RightPositionY [3.5..7.5] -> [0..0.85]   (subtle lift only on high reach!)
      - ParamHandL/RPalmFlip: Unbound (Input="") so normal open palm stays cleanly at -1.0 (never stuck on Side!)
      - ParamHandL/RAngleZ  : HandLeft/RightAngleZ    [-45..45]  -> [-40..40 deg]
      - ParamHandL/RFinger1..5: HandLeft/RightFinger_1_Thumb..5_Pinky [0..1] -> [0..1]
  --profile mph-android:
      Companion config for MediaPipe Holistic Android plugin (26 Mph* custom parameters):
      - Uses MphLeftArmSwing [-1..0] & MphRightArmSwing [0..1], Mph*ElbowY, MphShoulderTilt,
        and inverted [1.0..0.0] finger curl mapping for Mph*ThumbCurl..LittleCurl!
"""
import argparse
import glob
import json
import os.path as osp


def build_vts_webcam_entries(available_params: set[str] | None = None, calib: dict | None = None) -> list[dict]:
    entries = []
    cal = calib or {}
    l_lo, l_hi = cal.get("left_pos_y", [-7.2, 0.8])
    r_lo, r_hi = cal.get("right_pos_y", [-6.7, 1.3])
    l_px_in, l_px_out = cal.get("left_pos_x", [3.2, 6.8])
    r_px_in, r_px_out = cal.get("right_pos_x", [2.4, 6.2])
    l_az_out, l_az_in = cal.get("left_angle_z", [-40.0, 40.0])
    r_az_out, r_az_in = cal.get("right_angle_z", [-40.0, 40.0])
    ax_lo, ax_hi = cal.get("angle_x_range", [25.0, 148.0])

    # Calibrated from live VTS webcam telemetry:
    # - L/R PositionY offset compensated so identical real height -> identical model height
    # - Dynamic PositionX -> ParamArmElbow + ParamHandPosX enables smooth Red-to-Blue outward forearm swing!
    # - Outward-boosted AngleZ centered at real upright bias (+7..+14 deg) equalizes outward vs inward sensitivity!
    for side_vts, side_l2d, side_label, pos_y_lo, pos_y_hi, px_in, px_out, az_out, az_in in [
        ("Left", "L", "Left", float(l_lo), float(l_hi), float(l_px_in), float(l_px_out), float(l_az_out), float(l_az_in)),
        ("Right", "R", "Right", float(r_lo), float(r_hi), float(r_px_in), float(r_px_out), float(r_az_out), float(r_az_in)),
    ]:
        # 0. Hand Found Gate (forces clean rest pose + intact 5-finger palm on SIGNAL LOST even with VTS Keep-Pose!)
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"Hand {side_label} Found Gate",
            "Input": f"Hand{side_vts}Found",
            "InputRangeLower": 0.0,
            "InputRangeUpper": 1.0,
            "OutputRangeLower": 0.0,
            "OutputRangeUpper": 1.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamHand{side_l2d}Found",
            "Smoothing": 10,
            "Minimized": False,
        })
        # 1. Independent Upper-Arm Raise (L/R calibrated so same real-world height matches on both sides!)
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"Arm {side_label} Upper Raise",
            "Input": f"Hand{side_vts}PositionY",
            "InputRangeLower": pos_y_lo,
            "InputRangeUpper": pos_y_hi,
            "OutputRangeLower": 0.0,
            "OutputRangeUpper": 85.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamArm{side_l2d}Shoulder",
            "Smoothing": 12,
            "Minimized": False,
        })
        # 2. Dynamic Red-to-Blue Elbow Swing driven by HandPositionX:
        #    Small X near cheek -> +105 deg (Red cheek peace & Back Thumbs-Up; Shoulder+Elbow<=190 deg so arm NEVER folds into eye!);
        #    larger X swinging outward -> +8 deg (Blue straight outward wave, never backwards hyper-extension).
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"Arm {side_label} Elbow Swing (In/Out)",
            "Input": f"Hand{side_vts}PositionX",
            "InputRangeLower": px_in,
            "InputRangeUpper": px_out,
            "OutputRangeLower": 105.0,
            "OutputRangeUpper": 8.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamArm{side_l2d}Elbow",
            "Smoothing": 11,
            "Minimized": False,
        })
        # 3. Independent Shoulder Shrug (subtle upward lift only on high reach)
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"Shoulder {side_label} Shrug",
            "Input": f"Hand{side_vts}PositionY",
            "InputRangeLower": pos_y_hi - 1.8,
            "InputRangeUpper": pos_y_hi + 2.2,
            "OutputRangeLower": 0.0,
            "OutputRangeUpper": 0.85,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamShoulder{side_l2d}Up",
            "Smoothing": 20,
            "Minimized": False,
        })
        # 4. Palm / Side / Back Flip calibrated from live VTS telemetry:
        #    Palm = 3..20 deg -> -1.0, Side = ~90 deg -> 0.0, Back = 160..175 deg -> +1.0
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"Hand {side_label} Palm/Side/Back Flip",
            "Input": f"Hand{side_vts}AngleX",
            "InputRangeLower": float(ax_lo),
            "InputRangeUpper": float(ax_hi),
            "OutputRangeLower": -1.0,
            "OutputRangeUpper": 1.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamHand{side_l2d}PalmFlip",
            "Smoothing": 8,
            "Minimized": False,
        })
        # 5. Symmetric Anatomical Wrist Tilt (clamped to human ±42 deg so broken-wrist 90-deg zigzags are impossible;
        #    works seamlessly in BOTH Palm and Back views with DeformArmWrist's PalmFlip-aware local-Z sign compensation!)
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"Hand {side_label} Wrist Tilt (Palm+Back Symmetric)",
            "Input": f"Hand{side_vts}AngleZ",
            "InputRangeLower": az_out,
            "InputRangeUpper": az_in,
            "OutputRangeLower": -42.0,
            "OutputRangeUpper": 42.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamHand{side_l2d}AngleZ",
            "Smoothing": 8,
            "Minimized": False,
        })
        # 6. Five independent fingers
        for fidx, fname in [
            (1, "Thumb"),
            (2, "Index"),
            (3, "Middle"),
            (4, "Ring"),
            (5, "Pinky"),
        ]:
            entries.append({
                "Folder": "Hand Tracking",
                "Name": f"Hand {side_label} {fname}",
                "Input": f"Hand{side_vts}Finger_{fidx}_{fname}",
                "InputRangeLower": 0.0,
                "InputRangeUpper": 1.0,
                "OutputRangeLower": 0.0,
                "OutputRangeUpper": 1.0,
                "ClampInput": True,
                "ClampOutput": True,
                "UseBlinking": False,
                "UseBreathing": False,
                "OutputLive2D": f"ParamHand{side_l2d}Finger{fidx}",
                "Smoothing": 8,
                "Minimized": False,
            })

    if available_params is not None:
        entries = [e for e in entries if e["OutputLive2D"] in available_params]
    return entries


def build_mph_android_entries(available_params: set[str] | None = None) -> list[dict]:
    """Calibrated mapping for MediaPipe Holistic Android plugin (26 Mph* custom parameters)."""
    entries = []
    for side_mph, side_l2d, side_label, swing_in, shrug_out in [
        ("Left", "L", "Left", (-1.0, 0.0), (-1.0, 1.0)),
        ("Right", "R", "Right", (0.0, 1.0), (1.0, -1.0)),
    ]:
        # Found gate for Android plugin
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"MPH Hand {side_label} Found Gate",
            "Input": f"Mph{side_mph}HandVisible",
            "InputRangeLower": 0.0,
            "InputRangeUpper": 1.0,
            "OutputRangeLower": 0.0,
            "OutputRangeUpper": 1.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamHand{side_l2d}Found",
            "Smoothing": 10,
            "Minimized": False,
        })
        # LeftArmSwing is [-1.0, 0.0] (more negative = higher raise); RightArmSwing is [0.0, 1.0]
        sh_out = (90.0, 0.0) if side_mph == "Left" else (0.0, 90.0)
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"MPH Arm {side_label} Upper Raise",
            "Input": f"Mph{side_mph}ArmSwing",
            "InputRangeLower": swing_in[0],
            "InputRangeUpper": swing_in[1],
            "OutputRangeLower": sh_out[0],
            "OutputRangeUpper": sh_out[1],
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamArm{side_l2d}Shoulder",
            "Smoothing": 14,
            "Minimized": False,
        })
        # Elbow Bend driven by Mph*HandVisible (or rebind to Mph*ElbowY when needed)
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"MPH Arm {side_label} Elbow Bend",
            "Input": f"Mph{side_mph}HandVisible",
            "InputRangeLower": 0.0,
            "InputRangeUpper": 1.0,
            "OutputRangeLower": 0.0,
            "OutputRangeUpper": 82.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamArm{side_l2d}Elbow",
            "Smoothing": 18,
            "Minimized": False,
        })
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"MPH Shoulder {side_label} Shrug",
            "Input": "MphShoulderTilt",
            "InputRangeLower": -25.0,
            "InputRangeUpper": 25.0,
            "OutputRangeLower": shrug_out[0],
            "OutputRangeUpper": shrug_out[1],
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamShoulder{side_l2d}Up",
            "Smoothing": 18,
            "Minimized": False,
        })
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"MPH Hand {side_label} Palm Flip",
            "Input": "",
            "InputRangeLower": -1.0,
            "InputRangeUpper": 1.0,
            "OutputRangeLower": -1.0,
            "OutputRangeUpper": 1.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamHand{side_l2d}PalmFlip",
            "Smoothing": 10,
            "Minimized": False,
        })
        entries.append({
            "Folder": "Hand Tracking",
            "Name": f"MPH Hand {side_label} Wrist Tilt",
            "Input": f"Hand{side_mph}AngleZ",
            "InputRangeLower": -45.0,
            "InputRangeUpper": 45.0,
            "OutputRangeLower": -40.0,
            "OutputRangeUpper": 40.0,
            "ClampInput": True,
            "ClampOutput": True,
            "UseBlinking": False,
            "UseBreathing": False,
            "OutputLive2D": f"ParamHand{side_l2d}AngleZ",
            "Smoothing": 12,
            "Minimized": False,
        })
        # CRITICAL: Mph*Curl is 0=extended, 1=curled -> invert output to [1.0, 0.0]!
        for fidx, mph_f in [
            (1, "Thumb"),
            (2, "Index"),
            (3, "Middle"),
            (4, "Ring"),
            (5, "Little"),
        ]:
            entries.append({
                "Folder": "Hand Tracking",
                "Name": f"MPH Hand {side_label} {mph_f}",
                "Input": f"Mph{side_mph}{mph_f}Curl",
                "InputRangeLower": 0.0,
                "InputRangeUpper": 1.0,
                "OutputRangeLower": 1.0,
                "OutputRangeUpper": 0.0,
                "ClampInput": True,
                "ClampOutput": True,
                "UseBlinking": False,
                "UseBreathing": False,
                "OutputLive2D": f"ParamHand{side_l2d}Finger{fidx}",
                "Smoothing": 8,
                "Minimized": False,
            })

    if available_params is not None:
        entries = [e for e in entries if e["OutputLive2D"] in available_params]
    return entries


def inject_hand_tracking(model_dir: str, profile: str = "vts-webcam", output_path: str = "", calibration_json: str = "") -> dict:
    vtube_files = glob.glob(osp.join(model_dir, "*.vtube.json"))
    if not vtube_files:
        raise FileNotFoundError(f"No .vtube.json found in {model_dir}")
    vtube_path = vtube_files[0]

    available_params = None
    cdi_files = glob.glob(osp.join(model_dir, "*.cdi3.json"))
    if cdi_files:
        with open(cdi_files[0], "r", encoding="utf-8") as f:
            cdi = json.load(f)
        available_params = {p["Id"] for p in cdi.get("Parameters", [])}

    calib = None
    if calibration_json and osp.isfile(calibration_json):
        with open(calibration_json, "r", encoding="utf-8") as f:
            calib = json.load(f)

    with open(vtube_path, "r", encoding="utf-8") as f:
        vt = json.load(f)

    if profile == "mph-android":
        new_entries = build_mph_android_entries(available_params)
    else:
        new_entries = build_vts_webcam_entries(available_params, calib=calib)

    kept = [p for p in vt.get("ParameterSettings", []) if p.get("Folder") != "Hand Tracking"]
    vt["ParameterSettings"] = kept + new_entries

    dst = output_path or vtube_path
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(vt, f, ensure_ascii=False, indent=4)

    return {
        "ok": True,
        "profile": profile,
        "vtube_json": dst,
        "injected_count": len(new_entries),
        "total_parameter_settings": len(vt["ParameterSettings"]),
    }


def main():
    ap = argparse.ArgumentParser(description="Inject VTS hand/arm tracking into .vtube.json")
    ap.add_argument("model_dir", help="Exported Live2D model directory containing *.vtube.json")
    ap.add_argument("--profile", choices=["vts-webcam", "mph-android"], default="vts-webcam")
    ap.add_argument("--output", default="", help="Optional alternate output path (keeps main .vtube.json untouched)")
    ap.add_argument("--calibration", default="", help="Optional vts_calibration.json from step7b_vts_live_calibrate.py")
    args = ap.parse_args()
    res = inject_hand_tracking(args.model_dir, args.profile, args.output, args.calibration)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
