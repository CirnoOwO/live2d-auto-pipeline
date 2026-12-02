#!/usr/bin/env python3
"""Phase 4B (v3): Pro-Grade Articulated Arm + Elbow Node + Shrug + 3-View Palm/Side/Back 10-Finger Rig.

Parameters per side (L / R):
  - ParamShoulder{S}Up      [-1.0 .. +1.0, def  0.0] : Independent shoulder shrug (lifts shoulder cape + arm root)
  - ParamArm{S}Shoulder     [-30.0 .. 110.0, def 0.0]: Independent upper-arm raise (full 90°+ verified range!)
  - ParamArm{S}Elbow        [-25.0 .. 135.0, def 0.0]: Independent elbow bend (with 0.5x half-angle Elbow Joint Node!)
  - ParamHand{S}AngleZ      [-50.0 .. +50.0, def 0.0]: In-plane 2D wrist rotation
  - ParamHand{S}PalmFlip    [-1.0 .. +1.0, def -1.0] : Forearm pronation / hand orientation (-1=Palm, 0=Side, +1=Back)
  - ParamHand{S}Finger1..5  [0.0 .. 1.0, def 0.85]   : 10 independent fingers shared across Palm / Side / Back views!

Hierarchy per side (all arm/hand layers kept contiguously BELOW topwear/cape, zero sandwich clipping):
  DeformBodyZBreath
    -> DeformArm{S}PhysicsSway     (ParamArmSwing{S})
      -> DeformArm{S}Shrug         (ParamShoulder{S}Up: translates entire arm root upward with shoulder cloth!)
        -> DeformArm{S}Shoulder    (ParamArm{S}Shoulder: -30..+110 deg)
          - arm-upper-{s}
          -> DeformArm{S}ElbowJoint (ParamArm{S}Elbow * 0.5: dedicated half-angle elbow joint node!)
            - arm-elbow-joint-{s}
          -> DeformArm{S}Elbow     (ParamArm{S}Elbow: -25..+135 deg)
            - arm-forearm-{s}
            -> DeformArm{S}Wrist   (ParamHand{S}AngleZ: -50..+50 deg)
              - Palm view (6 layers: palm -> pinky..index -> thumb on top)
              - Side view (6 layers: pinky, ring -> palm -> middle, index -> thumb on top)
              - Back view (6 layers: thumb, pinky..index BELOW -> dorsal palm on top!)
              -> DeformHand{S}_{view}_Finger1..5 (ParamHand{S}Finger1..5)
  And on ArtMeshTopwear (under DeformBustChest):
    -> DeformShoulderShrug (ParamShoulderLUp, ParamShoulderRUp: lifts L/R shoulder cloth smoothly!)
"""
import argparse
import base64
import json
import math
import os
import os.path as osp
import sys

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from psd2live_mcp_client import Psd2LiveMCP

FINGER_NAMES = [
    ("finger1_thumb", 1, "拇指"),
    ("finger2_index", 2, "食指"),
    ("finger3_middle", 3, "中指"),
    ("finger4_ring", 4, "无名指"),
    ("finger5_pinky", 5, "小指"),
]

# View-specific painter order (back to front) so thumb occlusion works in Palm, Side, AND Back views!
VIEW_LAYER_ORDERS = {
    "palm": ["palm", "finger5_pinky", "finger4_ring", "finger3_middle", "finger2_index", "finger1_thumb"],
    "side": ["finger5_pinky", "finger4_ring", "palm", "finger3_middle", "finger2_index", "finger1_thumb"],
    "back": ["finger1_thumb", "finger5_pinky", "finger4_ring", "finger3_middle", "finger2_index", "palm"],
}

# Crisp opacity curves over ParamHand{S}PalmFlip (-1.0=Palm, 0.0=Side, +1.0=Back)
VIEW_OPACITY_CURVES = {
    "palm": [(-1.0, 1.0), (-0.55, 1.0), (-0.42, 0.0), (0.0, 0.0), (1.0, 0.0)],
    "side": [(-1.0, 0.0), (-0.55, 0.0), (-0.42, 1.0), (0.0, 1.0), (0.42, 1.0), (0.55, 0.0), (1.0, 0.0)],
    "back": [(-1.0, 0.0), (0.0, 0.0), (0.42, 0.0), (0.55, 1.0), (1.0, 1.0)],
}


def get_body_frame(mcp: Psd2LiveMCP):
    o = mcp.call("object_get", {"target": {"kind": "warp", "id": "DeformBodyXY"}})
    c0 = [c for c in o["geometry"]["cells"] if all(v == 0.0 for v in c["coordinate"].values())][0]
    pts = c0["controlPoints"]
    bx0, bx1 = min(pts[0::2]), max(pts[0::2])
    by0, by1 = min(pts[1::2]), max(pts[1::2])
    sx, sy = bx1 - bx0, by1 - by0

    def c2l(px, py):
        return (px - bx0) / sx, (py - by0) / sy

    return c2l, sx, sy, (bx0, by0, bx1, by1)


def get_uniform_rest_grid(mcp: Psd2LiveMCP, warp_id: str) -> tuple[list[float], int, int]:
    o = mcp.call("object_get", {"target": {"kind": "warp", "id": warp_id}})
    rows = int(o["topologyInfo"]["rows"])
    cols = int(o["topologyInfo"]["columns"])
    pts = []
    for r in range(rows + 1):
        v = r / float(rows)
        for c in range(cols + 1):
            u = c / float(cols)
            pts.append(u)
            pts.append(v)
    return pts, rows, cols


def rotate_cps_rigid(rest_cps: list[float], piv_local, sx: float, sy: float, angle_deg_cw: float) -> list[float]:
    if abs(angle_deg_cw) < 1e-6:
        return list(rest_cps)
    rad = math.radians(angle_deg_cw)
    ca, sa = math.cos(rad), math.sin(rad)
    px, py = piv_local
    out = []
    for i in range(0, len(rest_cps), 2):
        u, v = rest_cps[i], rest_cps[i + 1]
        dx_px = (u - px) * sx
        dy_px = (v - py) * sy
        rx_px = dx_px * ca - dy_px * sa
        ry_px = dx_px * sa + dy_px * ca
        out.append(px + rx_px / sx)
        out.append(py + ry_px / sy)
    return out


def translate_cps(rest_cps: list[float], dx_px: float, dy_px: float, sx: float, sy: float) -> list[float]:
    du, dv = dx_px / sx, dy_px / sy
    out = []
    for i in range(0, len(rest_cps), 2):
        out.append(rest_cps[i] + du)
        out.append(rest_cps[i + 1] + dv)
    return out


def shrug_topwear_cps(
    rest_cps: list[float],
    c2l,
    sx: float,
    sy: float,
    shrug_r: float,
    shrug_l: float,
    sh_r_canvas,
    sh_l_canvas,
    lift_px: float = 92.0,
    drop_px: float = 38.0,
    inward_px: float = 16.0,
) -> list[float]:
    """Smoothly lift L/R shoulder cloth on ArtMeshTopwear/CloakBack with localized Gaussian falloff.
    Synchronized 1:1 with DeformArm{S}Shrug (92px lift / 38px drop) while keeping neck bow & lower vest grounded!
    """
    ru, rv = c2l(*sh_r_canvas)
    lu, lv = c2l(*sh_l_canvas)
    rad_x, rad_y = 430.0, 360.0
    out = []
    for i in range(0, len(rest_cps), 2):
        u, v = rest_cps[i], rest_cps[i + 1]
        dy_total = 0.0
        dx_total = 0.0
        if abs(shrug_r) > 1e-4:
            dxp = (u - ru) * sx
            dyp = (v - rv) * sy
            center_guard = max(0.0, min(1.0, (0.482 - u) / 0.075))
            w = math.exp(-0.5 * ((dxp / rad_x) ** 2 + (dyp / rad_y) ** 2)) * center_guard
            amp = lift_px if shrug_r > 0 else drop_px
            dy_total += -amp * shrug_r * w
            dx_total += (inward_px if shrug_r > 0 else 8.0) * shrug_r * w
        if abs(shrug_l) > 1e-4:
            dxp = (u - lu) * sx
            dyp = (v - lv) * sy
            center_guard = max(0.0, min(1.0, (u - 0.518) / 0.075))
            w = math.exp(-0.5 * ((dxp / rad_x) ** 2 + (dyp / rad_y) ** 2)) * center_guard
            amp = lift_px if shrug_l > 0 else drop_px
            dy_total += -amp * shrug_l * w
            dx_total += -(inward_px if shrug_l > 0 else 8.0) * shrug_l * w
        out.append(u + dx_total / sx)
        out.append(v + dy_total / sy)
    return out


def pinned_reach_cps(
    rest_cps: list[float],
    sh_piv_local,
    sx: float,
    sy: float,
    dx_px: float,
    dy_px: float,
    r_pin: float = 160.0,
    r_full: float = 360.0,
) -> list[float]:
    """Screen-space cross-body reach offset: pins shoulder socket strictly (dist <= 160px -> 0 across
    multiple 24x24 grid knots so shoulder NEVER detaches on non-cape characters!) and translates forearm/hand."""
    if abs(dx_px) < 1e-6 and abs(dy_px) < 1e-6:
        return list(rest_cps)
    pu, pv = sh_piv_local
    out = []
    for i in range(0, len(rest_cps), 2):
        u, v = rest_cps[i], rest_cps[i + 1]
        dist = math.hypot((u - pu) * sx, (v - pv) * sy)
        if dist <= r_pin:
            w = 0.0
        elif dist >= r_full:
            w = 1.0
        else:
            t = (dist - r_pin) / (r_full - r_pin)
            w = t * t * (3.0 - 2.0 * t)
        out.append(u + (dx_px * w) / sx)
        out.append(v + (dy_px * w) / sy)
    return out


def cape_arm_follow_cps(
    rest_cps: list[float],
    c2l,
    sx: float,
    sy: float,
    arm_r_deg: float,
    arm_l_deg: float,
    sh_r_canvas,
    sh_l_canvas,
    is_cloak_back: bool = False,
    vest_x_bounds_canvas=None,
    cloak_exclude_bboxes_canvas=None,
    lift_ratio: float = 0.84,
) -> list[float]:
    """Lift left/right outer shoulder cape flaps smoothly upward when ParamArmL/RShoulder raises,
    keeping the central vest/torso (auto-detected via risk_profile) and any rigid side props
    (satchels, bags, wands, swords) 100% locked (weight = 0).

    Zero character-specific hardcoded coordinates: vest bounds and prop exclusion boxes come
    from rig_risk_profile.json (with safe shoulder-derived fallback if omitted).
    """
    hrx, hry = sh_r_canvas[0] + 28.0, sh_r_canvas[1] - 48.0
    hlx, hly = sh_l_canvas[0] - 28.0, sh_l_canvas[1] - 48.0
    hru, hrv = c2l(hrx, hry)
    hlu, hlv = c2l(hlx, hly)

    if vest_x_bounds_canvas and len(vest_x_bounds_canvas) == 2:
        vest_u_r, _ = c2l(float(vest_x_bounds_canvas[0]), sh_r_canvas[1])
        vest_u_l, _ = c2l(float(vest_x_bounds_canvas[1]), sh_l_canvas[1])
    else:
        vest_u_r, _ = c2l(sh_r_canvas[0] + 15.0, sh_r_canvas[1])
        vest_u_l, _ = c2l(sh_l_canvas[0] - 15.0, sh_l_canvas[1])

    # Pre-convert rigid prop exclusion bboxes from canvas pixels to DeformBodyXY UV space
    excl_uvs = []
    if is_cloak_back and cloak_exclude_bboxes_canvas:
        for bx0, by0, bx1, by1 in cloak_exclude_bboxes_canvas:
            eu0, ev0 = c2l(float(bx0), float(by0))
            eu1, ev1 = c2l(float(bx1), float(by1))
            excl_uvs.append((min(eu0, eu1), min(ev0, ev1), max(eu0, eu1), max(ev0, ev1)))

    def _ss(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    # UNIFIED WELDED CLOAK ARCH: BOTH front orange shoulder-cape (topwear) AND back starry cloak
    # share the EXACT SAME shoulder pivot, wx ramp, and upper-cape angle (~24 deg tanh cap),
    # so the front outer cape and back inner lining NEVER split apart at high arm raises (Sh=+65..+90),
    # curving smoothly downward behind raised sleeves into a single continuous A-line silhouette!
    hru, hrv = c2l(sh_r_canvas[0] + 18.0, sh_r_canvas[1] - 24.0)
    hlu, hlv = c2l(sh_l_canvas[0] - 18.0, sh_l_canvas[1] - 24.0)

    def _u_ang(deg: float) -> float:
        if deg <= 0.0:
            return -15.0 * math.tanh(abs(deg) / 28.0)
        return 24.0 * math.tanh(deg / 26.0)

    out = []
    for i in range(0, len(rest_cps), 2):
        u, v = rest_cps[i], rest_cps[i + 1]
        nu, nv = u, v
        wy = (0.28 + 0.72 * _ss((0.85 - v) / (0.85 - 0.48))) if is_cloak_back else 1.0
        if abs(arm_r_deg) > 0.5 and u < vest_u_r:
            w = _ss((vest_u_r - u) / 0.055) * wy
            if w > 1e-4:
                rot = math.radians(_u_ang(arm_r_deg) * w)
                ca, sa = math.cos(rot), math.sin(rot)
                dx_px, dy_px = (u - hru) * sx, (v - hrv) * sy
                nu = hru + (dx_px * ca - dy_px * sa) / sx
                nv = hrv + (dx_px * sa + dy_px * ca) / sy
        elif abs(arm_l_deg) > 0.5 and u > vest_u_l:
            w = _ss((u - vest_u_l) / 0.055) * wy
            if w > 1e-4:
                rot = math.radians(-_u_ang(arm_l_deg) * w)
                ca, sa = math.cos(rot), math.sin(rot)
                dx_px, dy_px = (u - hlu) * sx, (v - hlv) * sy
                nu = hlu + (dx_px * ca - dy_px * sa) / sx
                nv = hlv + (dx_px * sa + dy_px * ca) / sy
        out.append(nu)
        out.append(nv)
    return out


def finger_affine_cps(
    rest_cps: list[float],
    root_canvas,
    tip_canvas,
    palm_canvas,
    c2l,
    sx: float,
    sy: float,
    open_val: float,
    finger_idx: int,
    side: str,
    view_name: str,
) -> list[float]:
    """View-aware knuckle-anchored finger curl + Ciallo V-splay in full-body [0..1] UV space.

    - Palm & Side views: fingers curl visibly onto the front of the palm (plump curled tips,
      thumb folds 48 deg across front of palm/fingers).
    - Back (dorsal) view: curled fingers tuck cleanly BEHIND the dorsal back of the hand
      (strong foreshortening + tucked behind knuckle line) so Back-Fist & Back-Ciallo look crisp!
    """
    rx, ry = root_canvas
    tx, ty = tip_canvas
    pcx, pcy = palm_canvas

    vx, vy = tx - rx, ty - ry
    L = max(math.hypot(vx, vy), 1.0)
    ux, uy = vx / L, vy / L
    px_u, py_u = -uy, ux

    pdx, pdy = pcx - rx, pcy - ry
    plen = max(math.hypot(pdx, pdy), 1.0)
    pux, puy = pdx / plen, pdy / plen

    piv_u, piv_v = c2l(rx, ry)
    curl = 1.0 - open_val
    cross_palm = ux * puy - uy * pux
    palm_rot_sign = 1.0 if cross_palm >= 0 else -1.0

    # V-splay direction for Index (#2) & Middle (#3) flips in dorsal (back) view because thumb flipped sides!
    v_sign = (1.0 if side == "r" else -1.0) * (-1.0 if view_name == "back" else 1.0)

    if view_name == "back":
        # Dorsal view: fingers sit BEHIND dorsal palm; curling pulls them tightly behind knuckles!
        if finger_idx == 1:
            # Gently tuck extended dorsal thumb 12 deg more upright so Back Thumbs-Up points cleanly UP
            rot_deg = palm_rot_sign * (12.0 * (1.0 - curl) + 64.0 * curl)
            axial_scale = 1.0 - 0.80 * (curl ** 1.08)
            perp_scale = 1.0 - 0.14 * curl
            shift_palm = 38.0 * curl
        else:
            splay = 0.0
            if open_val > 0.75:
                amt = (open_val - 0.75) / 0.25
                if finger_idx == 2:
                    splay = (5.0 * v_sign) * amt
                elif finger_idx == 3:
                    splay = (-4.0 * v_sign) * amt
            rot_deg = splay + palm_rot_sign * (8.0 * curl)
            axial_scale = 1.0 - 0.88 * (curl ** 1.10)
            perp_scale = 1.0 - 0.14 * curl
            shift_palm = 28.0 * curl
    elif view_name == "side":
        if finger_idx == 1:
            rot_deg = palm_rot_sign * (44.0 * curl)
            axial_scale = 1.0 - 0.36 * curl
            perp_scale = 1.0 - 0.08 * curl
            shift_palm = 8.0 * curl
        else:
            splay = 0.0
            if open_val > 0.75:
                amt = (open_val - 0.75) / 0.25
                if finger_idx == 2:
                    splay = (5.0 * v_sign) * amt
                elif finger_idx == 3:
                    splay = (-4.0 * v_sign) * amt
            rot_deg = splay + palm_rot_sign * (10.0 * curl)
            axial_scale = 1.0 - 0.76 * (curl ** 1.12)
            perp_scale = 1.0 - 0.08 * curl
            shift_palm = 16.0 * curl
    else:
        # Palm view: thumb wraps snugly across palm/curled knuckles
        if finger_idx == 1:
            rot_deg = palm_rot_sign * (56.0 * curl)
            axial_scale = 1.0 - 0.36 * curl
            perp_scale = 1.0 - 0.06 * curl
            shift_palm = 20.0 * curl
        else:
            splay = 0.0
            if open_val > 0.75:
                amt = (open_val - 0.75) / 0.25
                if finger_idx == 2:
                    splay = (5.0 * v_sign) * amt
                elif finger_idx == 3:
                    splay = (-4.0 * v_sign) * amt
            rot_deg = splay + palm_rot_sign * (10.0 * curl)
            axial_scale = 1.0 - 0.76 * (curl ** 1.12)
            perp_scale = 1.0 - 0.08 * curl
            shift_palm = 16.0 * curl

    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    out = []
    for i in range(0, len(rest_cps), 2):
        u, v = rest_cps[i], rest_cps[i + 1]
        dx_px = (u - piv_u) * sx
        dy_px = (v - piv_v) * sy
        along = dx_px * ux + dy_px * uy
        perp = dx_px * px_u + dy_px * py_u
        fx = ux * (along * axial_scale) + px_u * (perp * perp_scale)
        fy = uy * (along * axial_scale) + py_u * (perp * perp_scale)
        rfx = fx * ca - fy * sa + pux * shift_palm
        rfy = fx * sa + fy * ca + puy * shift_palm
        out.append(piv_u + rfx / sx)
        out.append(piv_v + rfy / sy)
    return out


def safe_keyform_set(mcp: Psd2LiveMCP, head: str, target: dict, coord: dict, geometry: dict | None = None, channels: dict | None = None) -> str:
    payload = {
        "expected_history_head_node_id": head,
        "target": target,
        "coordinate": coord,
    }
    if geometry is not None:
        payload["geometry"] = geometry
    if channels is not None:
        payload["channels"] = channels
    try:
        r = mcp.call("keyform_set", payload)
        return mcp.next_head(r)
    except RuntimeError as e:
        if "did not change the workspace" in str(e):
            return head
        raise


def import_layer_exact(
    mcp: Psd2LiveMCP,
    head: str,
    png_path: str,
    canvas_bbox: list[int],
    layer_name: str,
    parent_deformer_id: str,
    insertion: dict,
    side_str: str,
    opacity: float = 1.0,
) -> tuple[str, str]:
    x0, y0, x1, y1 = canvas_bbox
    w, h = x1 - x0, y1 - y0
    long_edge = int(max(w, h))
    while long_edge < 128:
        long_edge *= 2
    v_res = mcp.call("view_render_model", {
        "viewport": {"mode": "canvas_rect", "left": float(x0), "top": float(y0), "width": float(w), "height": float(h)},
        "target_long_edge": long_edge,
        "include_layer_ids": [],
    })
    sref = None
    for item in (v_res if isinstance(v_res, list) else [v_res]):
        if isinstance(item, dict) and "spatial" in item:
            sref = item["spatial"]["spatialReferenceId"]
            break
    if not sref:
        raise RuntimeError(f"Failed to obtain spatialReferenceId for {layer_name}")

    with open(png_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")

    imp = mcp.call("asset_import_png", {"png_base64": b64, "spatial_reference_id": sref})
    asset_id = imp.get("assetId") or imp.get("asset_id")
    stable_lid = f"agent:{layer_name}"
    add_res = mcp.call("layer_add_from_asset", {
        "asset_id": asset_id,
        "expected_history_head_node_id": head,
        "name": layer_name,
        "layer_id": stable_lid,
        "semantic_tag": "unknown",
        "side": side_str,
        "insertion": insertion,
        "visible": True,
        "opacity": opacity,
        "trim_transparent": True,
        "parent_deformer_id": parent_deformer_id,
    })
    return mcp.next_head(add_res), stable_lid


def resolve_mesh_ids(mcp: Psd2LiveMCP, layer_ids: list[str]) -> dict[str, str]:
    by_lid = {}
    offset = 0
    while True:
        resp = mcp.call("rig_list_objects", {"limit": 50, "offset": offset})
        objs = resp.get("objects", [])
        for o in objs:
            if o.get("kind") == "mesh" and o.get("layerId"):
                by_lid[o["layerId"]] = o["id"]
        next_off = resp.get("nextOffset")
        if next_off is None or not objs:
            break
        offset = int(next_off)
    missing = [lid for lid in layer_ids if lid not in by_lid]
    if missing:
        raise RuntimeError(f"Could not resolve mesh IDs for: {missing}")
    return {lid: by_lid[lid] for lid in layer_ids}


def rig_v3_pro(
    arm_meta_path: str,
    hand3_meta_path: str,
    topwear_layer_name: str = "topwear",
    checkout_node: str = "",
    risk_profile_path: str = "",
) -> dict:
    with open(arm_meta_path, "r", encoding="utf-8") as f:
        arm_meta = json.load(f)
    with open(hand3_meta_path, "r", encoding="utf-8") as f:
        hand3_meta = json.load(f)

    # Load optional Mode B risk profile (auto-switches cape/cloak/hat/cuff fixes on ONLY when detected!)
    actions = {}
    if risk_profile_path and osp.isfile(risk_profile_path):
        with open(risk_profile_path, "r", encoding="utf-8") as f:
            actions = json.load(f).get("actions", {})
    enable_cape = bool(actions.get("enable_cape_arm_follow", False)) if actions else True
    enable_cloak_back = bool(actions.get("enable_cloak_back_follow", False)) if actions else True
    cape_lift_ratio = float(actions.get("cape_lift_ratio", 0.84))
    forearm_above_hat = bool(actions.get("forearm_above_hat", True))
    enable_cuff_sandwich = bool(actions.get("enable_cuff_sandwich", True))
    # CRITICAL SAFETY: Auto_Vtb 2.4's .moc3 exporter corrupts Live2DCubismCore.dll memory
    # (native Access Violation in csmUpdateModel) whenever channels.draw_order is keyframed
    # on ArtMeshes with ParamArmShoulder. Keep dynamic draw_order OFF permanently and resolve
    # waist-prop Z-order via consistent static layer placement or hip-prop front overlays!
    enable_dynamic_draw_order = False
    vest_x_bounds = actions.get("vest_x_bounds_canvas")
    cloak_excl_bboxes = actions.get("cloak_exclude_bboxes_canvas")
    if actions.get("topwear_layer"):
        topwear_layer_name = actions["topwear_layer"]
    cloak_back_name = actions.get("cloak_back_layer", "cloak-back")

    mcp = Psd2LiveMCP(timeout=180)
    head = mcp.get_head()

    if checkout_node:
        rb = mcp.call("history_checkout", {
            "node_id": checkout_node,
            "expected_history_head_node_id": head,
        })
        head = mcp.next_head(rb)
        print(f"[0] Rolled back to clean checkpoint: {checkout_node}")

    cp = mcp.call("history_checkpoint", {
        "expected_history_head_node_id": head,
        "summary": "Before Mode B articulated arm/hand rig (risk-profile driven)",
    })
    head = mcp.next_head(cp)

    c2l, sx, sy, body_bounds = get_body_frame(mcp)

    # 1. Create all 26 Cubism parameters (13 Left + 13 Right)
    params_resp = mcp.call("project_list_parameters")
    existing = {p["id"] for p in (params_resp.get("parameters", []) if isinstance(params_resp, dict) else params_resp)}
    for S, side_cn in [("L", "左"), ("R", "右")]:
        specs = [
            (f"ParamHand{S}Found", f"{side_cn}手识别门控", 0.0, 1.0, 1.0),
            (f"ParamShoulder{S}Up", f"{side_cn}耸肩", -1.0, 1.0, 0.0),
            (f"ParamArm{S}Shoulder", f"{side_cn}上臂抬起", -45.0, 130.0, 0.0),
            (f"ParamArm{S}Elbow", f"{side_cn}肘弯曲", -10.0, 155.0, 0.0),
            (f"ParamHand{S}AngleZ", f"{side_cn}手腕旋转", -85.0, 85.0, 0.0),
            (f"ParamHand{S}PosX", f"{side_cn}手水平移位", -1.0, 1.0, 0.0),
            (f"ParamHand{S}PosY", f"{side_cn}手垂直移位", -1.0, 1.0, 0.0),
            (f"ParamHand{S}PalmFlip", f"{side_cn}掌面朝向", -1.0, 1.0, -1.0),
        ] + [(f"ParamHand{S}Finger{idx}", f"{side_cn}{fcn}", 0.0, 1.0, 0.85) for _, idx, fcn in FINGER_NAMES]
        for pid, pname, pmin, pmax, pdef in specs:
            if pid not in existing:
                res = mcp.call("parameter_create", {
                    "parameter_id": pid,
                    "expected_history_head_node_id": head,
                    "name": pname,
                    "min": pmin,
                    "max": pmax,
                    "default": pdef,
                })
                head = mcp.next_head(res)
                existing.add(pid)
    print("[1] Created all 26 arm/shrug/reach/found-gate/palm-flip/finger parameters.")

    # 2. Identify topwear (+ cloak-back ONLY when cape/cloak risk detected!)
    layers_resp = mcp.call("project_list_layers")["layers"]
    layer_by_name = {l["sourceName"]: l["id"] for l in layers_resp if not l.get("deleted")}
    topwear_id = layer_by_name.get(topwear_layer_name)
    if not topwear_id:
        for k, v in layer_by_name.items():
            if "topwear" in k.lower():
                topwear_id = v
                break
    # Forearms + hands always sit cleanly IN FRONT OF face & bangs so raised hands never clip behind cheeks/hair!
    forearm_insert = {"mode": "top"}
    body_parent = "DeformBodyZBreath"

    # 2A. Import ALL arm + 3-view hand layers for BOTH sides (R and L) FIRST!
    #     CRITICAL: On slim-body characters, outstretched hand layers can extend outside the initial
    #     DeformBodyXY bounding box, causing Auto_Vtb to auto-expand DeformBodyXY. Importing both sides
    #     FIRST and re-reading get_body_frame() AFTER guarantees 100% pixel-exact pivots for every warp & finger!
    imported_sides = {}
    for side, S, side_word in [("r", "R", "right"), ("l", "L", "left")]:
        am = arm_meta[side]
        hm = hand3_meta[side]
        old_lid = layer_by_name.get(f"handwear-{side}")
        use_sandwich = bool(enable_cuff_sandwich and am.get("cuff_front_path") and osp.isfile(am["cuff_front_path"]))
        print(f"\n=== Importing Mode B Layers for Side {S} (cape={enable_cape}, cuff_sandwich={use_sandwich}) ===", flush=True)

        # Avoid sandwiching waist props (e.g. satchel/wand) between arm-upper and arm-forearm:
        # if a rigid side prop (satchel/wand) sits below topwear, place arm-upper cleanly ABOVE it
        # (still strictly below topwear/cape so shoulder stays tucked behind cape/vest!).
        if topwear_id:
            ref_ej = {"mode": "below", "reference_layer_id": topwear_id}
        elif old_lid:
            ref_ej = {"mode": "above", "reference_layer_id": old_lid}
        else:
            ref_ej = {"mode": "below", "reference_layer_id": topwear_id}
        head, lid_ejoint = import_layer_exact(mcp, head, am["elbow_joint_path"], am["elbow_joint_bbox"], f"arm-elbow-joint-{side}", body_parent, ref_ej, side_word)
        head, lid_upper = import_layer_exact(mcp, head, am["upper_path"], am.get("upper_bbox", am["canvas_bbox"]), f"arm-upper-{side}", body_parent, {"mode": "above", "reference_layer_id": lid_ejoint}, side_word)

        view_lids = {}
        all_hand_lids = []
        lid_cuff_front = None

        if use_sandwich:
            head, lid_forearm = import_layer_exact(mcp, head, am["forearm_path"], am["canvas_bbox"], f"arm-forearm-{side}", body_parent, forearm_insert, side_word)
            prev_lid = lid_forearm
            for vname in ("palm", "side", "back"):
                view_lids[vname] = {}
                v_layers = hm["views"][vname]["layers"]
                init_op = 1.0 if vname == "palm" else 0.0
                for pname in VIEW_LAYER_ORDERS[vname]:
                    le = v_layers[pname]
                    head, lid = import_layer_exact(
                        mcp, head, le["file"], le["canvas_bbox"],
                        f"hand-{vname}-{pname}-{side}", body_parent,
                        {"mode": "above", "reference_layer_id": prev_lid}, side_word,
                        opacity=init_op,
                    )
                    view_lids[vname][pname] = lid
                    all_hand_lids.append(lid)
                    prev_lid = lid
            head, lid_cuff_front = import_layer_exact(
                mcp, head, am["cuff_front_path"], am["cuff_front_bbox"],
                f"arm-cuff-front-{side}", body_parent,
                {"mode": "above", "reference_layer_id": prev_lid}, side_word,
            )
        else:
            prev_lid = None
            for vname in ("palm", "side", "back"):
                view_lids[vname] = {}
                v_layers = hm["views"][vname]["layers"]
                init_op = 1.0 if vname == "palm" else 0.0
                for pname in VIEW_LAYER_ORDERS[vname]:
                    le = v_layers[pname]
                    ins = forearm_insert if prev_lid is None else {"mode": "above", "reference_layer_id": prev_lid}
                    head, lid = import_layer_exact(
                        mcp, head, le["file"], le["canvas_bbox"],
                        f"hand-{vname}-{pname}-{side}", body_parent,
                        ins, side_word,
                        opacity=init_op,
                    )
                    view_lids[vname][pname] = lid
                    all_hand_lids.append(lid)
                    prev_lid = lid
            head, lid_forearm = import_layer_exact(
                mcp, head, am["forearm_path"], am["canvas_bbox"],
                f"arm-forearm-{side}", body_parent,
                {"mode": "above", "reference_layer_id": prev_lid}, side_word,
            )

        if old_lid:
            head = mcp.next_head(mcp.call("layer_soft_delete", {"layer_id": old_lid, "expected_history_head_node_id": head}))

        imported_sides[side] = {
            "lid_upper": lid_upper,
            "lid_ejoint": lid_ejoint,
            "lid_forearm": lid_forearm,
            "lid_cuff_front": lid_cuff_front,
            "view_lids": view_lids,
            "all_hand_lids": all_hand_lids,
            "use_sandwich": use_sandwich,
        }

    # Re-read finalized DeformBodyXY coordinate frame AFTER both sides' hands have been imported!
    c2l, sx, sy, body_bounds = get_body_frame(mcp)
    print(f"[2A] Finalized DeformBodyXY bounds after importing both arms/hands: {body_bounds}", flush=True)

    # Compute exact 1-based draw_order map of active layers (bottom=1.0 .. top=N.0) for dynamic Z-order switching
    active_layers_after = [l for l in mcp.call("project_list_layers")["layers"] if not l.get("deleted")]
    layer_draw_order = {l["id"]: float(idx + 1) for idx, l in enumerate(active_layers_after)}

    # 2B. Build Shrug (+ conditional CapeArmFollow) on Topwear / CloakBack using finalized body_bounds!
    cloak_back_id = None
    if enable_cloak_back:
        cloak_back_id = layer_by_name.get(cloak_back_name)
        if not cloak_back_id:
            for k, v in layer_by_name.items():
                if "cloak" in k.lower() or "cape" in k.lower():
                    cloak_back_id = v
                    break

    cloth_targets = [("Topwear", topwear_id, False)] if topwear_id else []
    if cloak_back_id:
        cloth_targets.append(("CloakBack", cloak_back_id, True))

    cloth_mids = resolve_mesh_ids(mcp, [lid for _, lid, _ in cloth_targets]) if cloth_targets else {}
    for tag, lid, is_cb in cloth_targets:
        mid = cloth_mids[lid]
        m_obj = mcp.call("object_get", {"target": {"kind": "mesh", "id": mid}})
        m_parent = m_obj.get("parentId") or "DeformBodyZBreath"

        shrug_w = "DeformShoulderShrug" if not is_cb else "DeformCloakBackShrug"
        head = mcp.next_head(mcp.call("warp_create", {
            "id": shrug_w,
            "name": f"{'披风背' if is_cb else '肩部衣料'}耸肩",
            "expected_history_head_node_id": head,
            "parent_id": m_parent,
            "mesh_ids": [mid],
            "rows": 8,
            "columns": 12,
        }))
        sh_rest, _, _ = get_uniform_rest_grid(mcp, shrug_w)
        for sr in (-1.0, 0.0, 1.0):
            for sl in (-1.0, 0.0, 1.0):
                cps = shrug_topwear_cps(
                    sh_rest, c2l, sx, sy, sr, sl,
                    arm_meta["r"]["shoulder_canvas"],
                    arm_meta["l"]["shoulder_canvas"],
                    lift_px=92.0, drop_px=38.0, inward_px=16.0,
                )
                head = safe_keyform_set(
                    mcp, head,
                    {"kind": "warp", "id": shrug_w},
                    {"ParamShoulderRUp": sr, "ParamShoulderLUp": sl},
                    geometry={"control_points": cps},
                )

        # Conditional cape-arm-follow: ONLY created when has_cape_or_cloak is True!
        if enable_cape:
            prev_parent = shrug_w
            for side_s, S_up, side_cn in [("r", "R", "右"), ("l", "L", "左")]:
                cf_id = f"Deform{'CloakBack' if is_cb else 'Cape'}ArmFollow{S_up}"
                head = mcp.next_head(mcp.call("warp_create", {
                    "id": cf_id,
                    "name": f"{'披风背' if is_cb else '披肩'}{side_cn}随抬臂联动",
                    "expected_history_head_node_id": head,
                    "parent_id": prev_parent,
                    "mesh_ids": [mid],
                    "rows": 12 if is_cb else 10,
                    "columns": 18,
                }))
                cf_rest, _, _ = get_uniform_rest_grid(mcp, cf_id)
                for found_v in (0.0, 1.0):
                    for deg in (-45.0, 0.0, 35.0, 70.0, 100.0, 130.0):
                        eff = deg if found_v > 0.5 else 0.0
                        ar = eff if side_s == "r" else 0.0
                        al = eff if side_s == "l" else 0.0
                        cps = cape_arm_follow_cps(
                            cf_rest, c2l, sx, sy, ar, al,
                            arm_meta["r"]["shoulder_canvas"],
                            arm_meta["l"]["shoulder_canvas"],
                            is_cloak_back=is_cb,
                            vest_x_bounds_canvas=vest_x_bounds,
                            cloak_exclude_bboxes_canvas=cloak_excl_bboxes,
                            lift_ratio=cape_lift_ratio,
                        )
                        head = safe_keyform_set(
                            mcp, head,
                            {"kind": "warp", "id": cf_id},
                            {f"ParamHand{S_up}Found": found_v, f"ParamArm{S_up}Shoulder": deg},
                            geometry={"control_points": cps},
                        )
                prev_parent = cf_id
            print(f"[2B] Built Shrug + Found-gated CapeArmFollow L/R (ratio={cape_lift_ratio}) on {tag} ({mid}).", flush=True)
        else:
            print(f"[2B] Built clean Shrug ONLY on {tag} ({mid}) [no cape/cloak detected -> direct rig].", flush=True)

    # 3. Build full articulated warp chains for BOTH arms (R and L) using finalized body_bounds!
    built = {}

    for side, S, side_word in [("r", "R", "right"), ("l", "L", "left")]:
        am = arm_meta[side]
        hm = hand3_meta[side]
        sign = 1.0 if side == "r" else -1.0
        imp = imported_sides[side]
        lid_upper = imp["lid_upper"]
        lid_ejoint = imp["lid_ejoint"]
        lid_forearm = imp["lid_forearm"]
        lid_cuff_front = imp["lid_cuff_front"]
        view_lids = imp["view_lids"]
        all_hand_lids = imp["all_hand_lids"]
        print(f"\n=== Building Mode B Warp Chain for Side {S} (cape={enable_cape}, cuff_sandwich={imp['use_sandwich']}) ===", flush=True)

        extra_cuff = [lid_cuff_front] if lid_cuff_front else []
        all_arm_lids = [lid_upper, lid_ejoint, lid_forearm] + all_hand_lids + extra_cuff
        lid_to_mid = resolve_mesh_ids(mcp, all_arm_lids)

        all_21_mids = [lid_to_mid[lid] for lid in all_arm_lids]
        mid_ejoint = lid_to_mid[lid_ejoint]
        forearm_mids = [lid_to_mid[lid_forearm]] + [lid_to_mid[lid] for lid in all_hand_lids] + [lid_to_mid[lid] for lid in extra_cuff]
        all_18_hand_mids = [lid_to_mid[lid] for lid in all_hand_lids]
        mid_cuff_front = lid_to_mid[lid_cuff_front] if lid_cuff_front else None

        sh_piv = c2l(*am["shoulder_canvas"])
        el_piv = c2l(*am["elbow_canvas"])
        # Recess wrist rotation pivot 24px deeper INSIDE the sleeve cuff along (elbow - wrist)
        # so the 35-40px wrist stub NEVER swings out past the side wall of narrow cuffs at large AngleZ!
        _el_c = am["elbow_canvas"]
        _wr_c = hm["wrist_attach_canvas"]
        _fvx, _fvy = _wr_c[0] - _el_c[0], _wr_c[1] - _el_c[1]
        _flen = max(math.hypot(_fvx, _fvy), 1e-4)
        _fux, _fuy = _fvx / _flen, _fvy / _flen
        wr_recessed_canvas = (_wr_c[0] - 24.0 * _fux, _wr_c[1] - 24.0 * _fuy)
        wr_piv = c2l(*wr_recessed_canvas)

        # Level 0: Idle PhysicsSway
        sw_id = f"DeformArm{S}PhysicsSway"
        head = mcp.next_head(mcp.call("warp_create", {"id": sw_id, "name": f"{'左' if S=='L' else '右'}臂物理摆动", "expected_history_head_node_id": head, "parent_id": body_parent, "mesh_ids": all_21_mids, "rows": 2, "columns": 2}))
        rest, _, _ = get_uniform_rest_grid(mcp, sw_id)
        for pval, deg in [(-30.0, -8.0), (0.0, 0.0), (30.0, 8.0)]:
            head = safe_keyform_set(mcp, head, {"kind": "warp", "id": sw_id}, {f"ParamArmSwing{S}": pval}, geometry={"control_points": rotate_cps_rigid(rest, sh_piv, sx, sy, deg)})

        # Level 1: Independent SHOULDER SHRUG (synchronized 92px lift / 38px drop with shoulder cloth!)
        shrug_id = f"DeformArm{S}Shrug"
        head = mcp.next_head(mcp.call("warp_create", {"id": shrug_id, "name": f"{'左' if S=='L' else '右'}肩耸肩位移", "expected_history_head_node_id": head, "parent_id": sw_id, "mesh_ids": all_21_mids, "rows": 2, "columns": 2}))
        rest, _, _ = get_uniform_rest_grid(mcp, shrug_id)
        inward_sign = 1.0 if side == "r" else -1.0
        for s_val, dx_p, dy_p in [(-1.0, -inward_sign * 8.0, 38.0), (0.0, 0.0, 0.0), (1.0, inward_sign * 18.0, -92.0)]:
            cps = translate_cps(rest, dx_p, dy_p, sx, sy)
            head = safe_keyform_set(mcp, head, {"kind": "warp", "id": shrug_id}, {f"ParamShoulder{S}Up": s_val}, geometry={"control_points": cps})

        # Level 1B: Found-Gated Cross-Body ReachX (-50px outward .. +420px inward) & ReachY on compact 6x6 grid
        #           (avoids Auto_Vtb child warp inheritance bloat from 24x24 -> 925 pts while keeping shoulder pinned!)
        rx_id = f"DeformArm{S}ReachX"
        head = mcp.next_head(mcp.call("warp_create", {"id": rx_id, "name": f"{'左' if S=='L' else '右'}手水平跨脸移位", "expected_history_head_node_id": head, "parent_id": shrug_id, "mesh_ids": all_21_mids, "rows": 6, "columns": 6}))
        rest, _, _ = get_uniform_rest_grid(mcp, rx_id)
        for found_v in (0.0, 1.0):
            for pv, dx_px in [(-1.0, -inward_sign * 50.0), (0.0, 0.0), (1.0, inward_sign * 420.0)]:
                eff_dx = dx_px if found_v > 0.5 else 0.0
                head = safe_keyform_set(mcp, head, {"kind": "warp", "id": rx_id}, {f"ParamHand{S}Found": found_v, f"ParamHand{S}PosX": pv}, geometry={"control_points": pinned_reach_cps(rest, sh_piv, sx, sy, eff_dx, 0.0)})

        ry_id = f"DeformArm{S}ReachY"
        head = mcp.next_head(mcp.call("warp_create", {"id": ry_id, "name": f"{'左' if S=='L' else '右'}手垂直移位", "expected_history_head_node_id": head, "parent_id": rx_id, "mesh_ids": all_21_mids, "rows": 6, "columns": 6}))
        rest, _, _ = get_uniform_rest_grid(mcp, ry_id)
        for found_v in (0.0, 1.0):
            for pv, dy_px in [(-1.0, 140.0), (0.0, 0.0), (1.0, -180.0)]:
                eff_dy = dy_px if found_v > 0.5 else 0.0
                head = safe_keyform_set(mcp, head, {"kind": "warp", "id": ry_id}, {f"ParamHand{S}Found": found_v, f"ParamHand{S}PosY": pv}, geometry={"control_points": pinned_reach_cps(rest, sh_piv, sx, sy, 0.0, eff_dy)})

        # Level 2: Found-Gated Independent SHOULDER RAISE (-45 .. +130 deg; Found=0 forces 0 deg rest!)
        sh_id = f"DeformArm{S}Shoulder"
        head = mcp.next_head(mcp.call("warp_create", {"id": sh_id, "name": f"{'左' if S=='L' else '右'}肩关节抬臂", "expected_history_head_node_id": head, "parent_id": ry_id, "mesh_ids": all_21_mids, "rows": 2, "columns": 2}))
        rest, _, _ = get_uniform_rest_grid(mcp, sh_id)
        for found_v in (0.0, 1.0):
            for deg in (-45.0, -25.0, 0.0, 20.0, 40.0, 60.0, 80.0, 100.0, 115.0, 130.0):
                eff = deg if found_v > 0.5 else 0.0
                cps = rotate_cps_rigid(rest, sh_piv, sx, sy, sign * eff)
                head = safe_keyform_set(mcp, head, {"kind": "warp", "id": sh_id}, {f"ParamHand{S}Found": found_v, f"ParamArm{S}Shoulder": deg}, geometry={"control_points": cps})

        # Level 3A: Found-Gated ELBOW JOINT NODE (pure 0.5x half-angle gusset, resets to 0 on SIGNAL LOST!)
        ej_id = f"DeformArm{S}ElbowJoint"
        head = mcp.next_head(mcp.call("warp_create", {"id": ej_id, "name": f"{'左' if S=='L' else '右'}手肘节点", "expected_history_head_node_id": head, "parent_id": sh_id, "mesh_ids": [mid_ejoint], "rows": 2, "columns": 2}))
        rest, _, _ = get_uniform_rest_grid(mcp, ej_id)
        for found_v in (0.0, 1.0):
            for deg in (-10.0, 0.0, 20.0, 45.0, 70.0, 95.0, 115.0, 135.0, 155.0):
                eff = deg if found_v > 0.5 else 0.0
                cps = rotate_cps_rigid(rest, el_piv, sx, sy, sign * (0.5 * eff))
                head = safe_keyform_set(mcp, head, {"kind": "warp", "id": ej_id}, {f"ParamHand{S}Found": found_v, f"ParamArm{S}Elbow": deg}, geometry={"control_points": cps})

        # Level 3B: Found-Gated Independent ELBOW BEND (-10 .. +155 deg; forearm NEVER rotates on HandAngleZ!)
        el_id = f"DeformArm{S}Elbow"
        head = mcp.next_head(mcp.call("warp_create", {"id": el_id, "name": f"{'左' if S=='L' else '右'}肘关节弯曲", "expected_history_head_node_id": head, "parent_id": sh_id, "mesh_ids": forearm_mids, "rows": 2, "columns": 2}))
        rest, _, _ = get_uniform_rest_grid(mcp, el_id)
        for found_v in (0.0, 1.0):
            for deg in (-10.0, 0.0, 20.0, 45.0, 70.0, 95.0, 115.0, 135.0, 155.0):
                eff = deg if found_v > 0.5 else 0.0
                cps = rotate_cps_rigid(rest, el_piv, sx, sy, sign * eff)
                head = safe_keyform_set(mcp, head, {"kind": "warp", "id": el_id}, {f"ParamHand{S}Found": found_v, f"ParamArm{S}Elbow": deg}, geometry={"control_points": cps})

        # Level 4A: Optional subtle Cuff-Seam Follow (0.15x, max ±9 deg, PalmFlip-aware!) on arm-cuff-front ONLY
        if mid_cuff_front:
            cuff_w = f"DeformArm{S}CuffFollow"
            head = mcp.next_head(mcp.call("warp_create", {"id": cuff_w, "name": f"{'左' if S=='L' else '右'}袖口接缝柔顺随动", "expected_history_head_node_id": head, "parent_id": el_id, "mesh_ids": [mid_cuff_front], "rows": 2, "columns": 2}))
            rest, _, _ = get_uniform_rest_grid(mcp, cuff_w)
            for found_v in (0.0, 1.0):
                for flip_v, flip_mult in [(-1.0, 1.0), (0.0, 0.20), (1.0, -1.0)]:
                    for az in (-85.0, -45.0, 0.0, 45.0, 85.0):
                        cuff_deg = max(-9.0, min(9.0, 0.15 * flip_mult * az)) if found_v > 0.5 else 0.0
                        head = safe_keyform_set(
                            mcp, head,
                            {"kind": "warp", "id": cuff_w},
                            {f"ParamHand{S}Found": found_v, f"ParamHand{S}PalmFlip": flip_v, f"ParamHand{S}AngleZ": az},
                            geometry={"control_points": rotate_cps_rigid(rest, wr_piv, sx, sy, sign * cuff_deg)},
                        )

        # Level 4B: UNIFIED PalmFlip-Aware WRIST ROTATION shared by ALL 3 views (Palm + Side + Back, identical pivot!)
        #           VTube Studio reports HandAngleZ in hand-local roll coordinates (around palm normal):
        #           - Palm (Flip=-1): +1.0x sign (normal screen-space roll)
        #           - Side (Flip= 0): +0.20x damped (prevents edge-on 90-deg flip jitter)
        #           - Back (Flip=+1): -1.0x sign (compensates 180-deg inverted palm normal so Back Thumbs-Up & Back Tilt match real hand!)
        wr_id = f"DeformArm{S}Wrist"
        head = mcp.next_head(mcp.call("warp_create", {"id": wr_id, "name": f"{'左' if S=='L' else '右'}手腕统一旋转", "expected_history_head_node_id": head, "parent_id": el_id, "mesh_ids": all_18_hand_mids, "rows": 2, "columns": 2}))
        rest, _, _ = get_uniform_rest_grid(mcp, wr_id)
        for found_v in (0.0, 1.0):
            for flip_v, flip_mult in [(-1.0, 1.0), (0.0, 0.20), (1.0, -1.0)]:
                for az in (-85.0, -45.0, -20.0, 0.0, 20.0, 45.0, 85.0):
                    # Natural wrist clamp + dynamic cuff-tuck along -u_arm proportional to |sin(eff)|:
                    # prevents the inner wrist stub corner from ever poking out of narrow cuffs ("断手")!
                    if flip_v < -0.5:
                        raw_deg = max(-38.0, min(38.0, 0.85 * az))
                    elif flip_v > 0.5:
                        raw_deg = min(46.0, -1.10 * az) if az < 0.0 else max(-38.0, -0.85 * az)
                    else:
                        raw_deg = max(-14.0, min(14.0, 0.20 * az))
                    eff = (sign * raw_deg) if found_v > 0.5 else 0.0
                    cps = rotate_cps_rigid(rest, wr_piv, sx, sy, eff)
                    if abs(eff) > 1e-4:
                        tuck = 16.0 * abs(math.sin(math.radians(eff)))
                        cps = translate_cps(cps, -tuck * _fux, -tuck * _fuy, sx, sy)
                    head = safe_keyform_set(
                        mcp, head,
                        {"kind": "warp", "id": wr_id},
                        {f"ParamHand{S}Found": found_v, f"ParamHand{S}PalmFlip": flip_v, f"ParamHand{S}AngleZ": az},
                        geometry={"control_points": cps},
                    )

        # Level 5: Found-Gated 3-View Opacity Switching + 5 Independent Fingers per view!
        for vname in ("palm", "side", "back"):
            v_info = hm["views"][vname]
            v_layers = v_info["layers"]
            op_curve = VIEW_OPACITY_CURVES[vname]
            wr_parent = wr_id

            # Found-gated opacity: when Found=0 (SIGNAL LOST), ALWAYS force palm=1.0, side=0.0, back=0.0!
            for pname in VIEW_LAYER_ORDERS[vname]:
                mid = lid_to_mid[view_lids[vname][pname]]
                for found_v in (0.0, 1.0):
                    for flip_val, op_val in op_curve:
                        eff_op = op_val if found_v > 0.5 else (1.0 if vname == "palm" else 0.0)
                        head = safe_keyform_set(
                            mcp, head,
                            {"kind": "mesh", "id": mid},
                            {f"ParamHand{S}Found": found_v, f"ParamHand{S}PalmFlip": flip_val},
                            channels={"opacity": eff_op},
                        )

            # Bind 5 independent finger curl warps (Palm gated by Found so SIGNAL LOST = intact open hand!)
            for fname, fidx, fcn in FINGER_NAMES:
                fg_id = f"DeformHand{S}_{vname}_Finger{fidx}"
                fmid = lid_to_mid[view_lids[vname][fname]]
                head = mcp.next_head(mcp.call("warp_create", {
                    "id": fg_id,
                    "name": f"{'左' if S=='L' else '右'}{vname}_{fcn}",
                    "expected_history_head_node_id": head,
                    "parent_id": wr_parent,
                    "mesh_ids": [fmid],
                    "rows": 2,
                    "columns": 2,
                }))
                rest, _, _ = get_uniform_rest_grid(mcp, fg_id)
                fe = v_layers[fname]
                if vname == "palm":
                    for found_v in (0.0, 1.0):
                        for val in (0.0, 0.35, 0.70, 1.0):
                            eff_val = val if found_v > 0.5 else 0.85
                            cps = finger_affine_cps(
                                rest, fe["root_canvas"], fe["tip_canvas"],
                                v_info["palm_center_canvas"], c2l, sx, sy, eff_val, fidx, side, vname,
                            )
                            head = safe_keyform_set(
                                mcp, head,
                                {"kind": "warp", "id": fg_id},
                                {f"ParamHand{S}Found": found_v, f"ParamHand{S}Finger{fidx}": val},
                                geometry={"control_points": cps},
                            )
                else:
                    for val in (0.0, 0.35, 0.70, 1.0):
                        cps = finger_affine_cps(
                            rest, fe["root_canvas"], fe["tip_canvas"],
                            v_info["palm_center_canvas"], c2l, sx, sy, val, fidx, side, vname,
                        )
                        head = safe_keyform_set(mcp, head, {"kind": "warp", "id": fg_id}, {f"ParamHand{S}Finger{fidx}": val}, geometry={"control_points": cps})
            print(f"  [OK] Side {S} view={vname}: Found-gated opacity + 5 fingers rigged!")

        # Level 5B: Dynamic Found x Shoulder draw_order switching for forearm + hand + cuff_front!
        # - At rest (Found=0 OR Shoulder<=8 deg): sits immediately above arm-upper (strictly below bottomwear/topwear),
        #   so crossbody bags, waist wands, coat lapels & aprons stay 100% naturally IN FRONT of resting sleeves!
        # - When raised (Found=1 AND Shoulder>=14 deg): pops cleanly above topwear/hair/hat for waving/peace/thumbs-up!
        if enable_dynamic_draw_order and lid_upper in layer_draw_order:
            upper_do = layer_draw_order[lid_upper]
            if imp["use_sandwich"]:
                forearm_stack_lids = [lid_forearm] + all_hand_lids + ([lid_cuff_front] if lid_cuff_front else [])
            else:
                forearm_stack_lids = all_hand_lids + [lid_forearm]
            for idx_s, f_lid in enumerate(forearm_stack_lids):
                f_mid = lid_to_mid[f_lid]
                rest_do = round(upper_do + 0.03 * (idx_s + 1), 3)
                raised_do = layer_draw_order.get(f_lid, float(len(active_layers_after)))
                for found_v in (0.0, 1.0):
                    # CRITICAL: MUST explicitly include 0.0 (parameter default!) so Auto_Vtb does not
                    # auto-insert a stale top-of-stack static draw_order spike at (Found=0, Shoulder=0)!
                    for sh_v in (-45.0, 0.0, 8.0, 14.0, 130.0):
                        do_val = raised_do if (found_v > 0.5 and sh_v >= 12.0) else rest_do
                        head = safe_keyform_set(
                            mcp, head,
                            {"kind": "mesh", "id": f_mid},
                            {f"ParamHand{S}Found": found_v, f"ParamArm{S}Shoulder": sh_v},
                            channels={"draw_order": do_val},
                        )
            print(f"  [OK] Side {S}: Dynamic Found x Shoulder draw_order rigged ({len(forearm_stack_lids)} meshes: rest={upper_do+0.03:.2f}..{upper_do+0.03*len(forearm_stack_lids):.2f}, raised={layer_draw_order.get(forearm_stack_lids[0], 0):.1f}..{layer_draw_order.get(forearm_stack_lids[-1], 0):.1f})!")

        built[S] = {
            "shrug": shrug_id,
            "reach_x": rx_id,
            "reach_y": ry_id,
            "shoulder": sh_id,
            "elbow_joint": ej_id,
            "elbow": el_id,
            "wrist": wr_id,
        }

    cp2 = mcp.call("history_checkpoint", {
        "expected_history_head_node_id": head,
        "summary": "Mode B articulated arm/hand rig complete (risk-profile driven)",
    })
    return {
        "ok": True,
        "body_bounds": body_bounds,
        "applied_risk_actions": {
            "enable_cape_arm_follow": enable_cape,
            "enable_cloak_back_follow": bool(cloak_back_id),
            "forearm_above_hat": forearm_above_hat,
            "enable_cuff_sandwich": enable_cuff_sandwich,
            "enable_dynamic_forearm_draw_order": enable_dynamic_draw_order,
        },
        "built": built,
        "checkpoint": cp2.get("historyNodeId"),
    }


def main():
    ap = argparse.ArgumentParser(description="Build Mode B articulated arm, elbow node, shrug, IK & 3-view hand rig")
    ap.add_argument("--arm-meta", required=True, help="Path to arm_joints_meta.json")
    ap.add_argument("--hand-meta", required=True, help="Path to hand_3view_meta.json")
    ap.add_argument("--topwear-layer", default="topwear", help="Source layer name of front topwear/torso")
    ap.add_argument("--checkout-node", default="", help="Optional history node ID to roll back to before rigging")
    ap.add_argument("--risk-profile", default="", help="Optional rig_risk_profile.json from step3b_detect_rig_risks.py")
    args = ap.parse_args()
    res = rig_v3_pro(args.arm_meta, args.hand_meta, args.topwear_layer, args.checkout_node, args.risk_profile)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
