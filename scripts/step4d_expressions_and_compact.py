#!/usr/bin/env python3
"""v2.3 Extensions — Lossless .psd2live History Compactor, Custom Anime Expression Engine & 3D Head Polish.

Reusable CLI & library for:
  1. `compact-psd2live`:
       Losslessly collapses bloated Auto_Vtb / PSD2Live `.psd2live` history archives
       (where hundreds or thousands of iterative MCP snapshots can inflate uncompressed
       heap requirements past 15-20 GB and trigger `Java heap space` OOM or multi-minute
       save freezes) down to a single clean root HEAD node while preserving 100% of
       current layers, meshes, deformers, keyforms, parameters, physics, assets, and PSD.
  2. `inject-expressions`:
       Packages a custom anime expression suite (default built-in `anime9` preset or any
       custom `--spec-json`), optionally strips Auto_Vtb's 7 built-in generic presets
       (`neutral`, `smile`, `usume`, `surprise`, `jito`, `winkL`, `winkR`) while strictly
       preserving custom pose add-ons (such as Gamepad Mode `Alt+G`), validates every
       parameter ID against `<Name>.cdi3.json`, updates `<Name>.model3.json`, and binds
       global hotkeys into desktop & Android `.vtube.json` configs using verified VTube
       Studio `UnityRawInput.RawKey` names (`Alt` + `N1..N9` / `N0` for main-row digits,
       or `Alt` + `Numpad1..Numpad9` / `Numpad0` for numpad).
  3. `bind-blink-guards`:
       Applies the mandatory expression rigging laws directly against a live Auto_Vtb
       `psd2live` MCP session:
         - Blink-Proof Native Eye Hiding: zeros ALL existing `ParamEyeL/ROpen` keys
           (e.g. [0.0, 0.1, 0.175, 0.25, 1.0]) on native `eyewhite` & `irides` meshes
           whenever eye-replacement expressions (e.g. Happy Crescent / Dizzy) are active.
         - Blink-Contained Eye-Inside Overlays: binds vertical `rig_transform` eyelid
           squash + 2D/4D opacity fade on iris overlays (Star / Heart / Gloom-pupil)
           so overlays tuck cleanly inside closing eyelids and vanish at `EyeOpen == 0.0`.
         - Blink-Hug Waterline Tears & Expression-Adaptive Tear Cross-Switch: lifts
           normal tears gently up to hug closed eyelids during blinks and cross-switches
           between open-eye tears and curved happy-eye tears on `(ParamExpTears, ParamExpHappyEye)`.
  4. `polish-head-3d`:
       Generalized 3D head/hair/hat polish against a live Auto_Vtb `psd2live` MCP session:
         - Drops scalp-drifting `ParamHeadOX/OY/OZ` axes from `DeformHairFrontFollow` &
           `DeformHairBackFollow` and rebuilds exact symmetric 9-pose (`ParamAngleX × ParamAngleY`)
           3D cylindrical head-wrap on front hair, back hair, and `DeformPair_Headwear` hairpins,
           plus root-locked `DeformHairBackPhysics` sway tightening.
         - Optional 3-plane mid-depth side-hair rigging (`DeformSideHairR/L3D` + `Phys`)
           auto-fitted to each mesh's normalized `DeformHeadContainer` bounds.
         - Optional airtight seam-locked 3D wide-brimmed hat rigging (`DeformHatFront3D` +
           `DeformHatFrontPhys` + `DeformHatBack3D`) sharing an identical `brim_front_delta`
           across a `±0.09` seam-lock plateau for `0.000 px` front/back rim separation.
"""

import argparse
import copy
import hashlib
import json
import math
import os
import os.path as osp
import shutil
import sys
import tempfile
import uuid
import zipfile

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)


AUTOVTB_BUILTIN_PRESET_SLUGS = (
    "neutral",
    "smile",
    "usume",
    "surprise",
    "jito",
    "winkL",
    "winkR",
)

# Built-in 9-Expression Custom Anime Pack (compatible with Gamepad Mode & arbitrary stacking)
ANIME9_PRESET = [
    {
        "slug": "star_eye",
        "slot": 1,
        "name": "星星眼",
        "display_en": "Star Eyes",
        "color": {"r": 1.0, "g": 0.82, "b": 0.22, "a": 1.0},
        "params": [
            {"Id": "ParamExpStarEye", "Value": 1.0, "Blend": "Overwrite"},
            {"Id": "ParamExpHeartEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamExpHappyEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamExpDizzy", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamBrowLY", "Value": 0.30, "Blend": "Add"},
            {"Id": "ParamBrowRY", "Value": 0.30, "Blend": "Add"},
            {"Id": "ParamMouthForm", "Value": 0.55, "Blend": "Add"},
        ],
    },
    {
        "slug": "blush",
        "slot": 2,
        "name": "害羞脸红",
        "display_en": "Blush",
        "color": {"r": 1.0, "g": 0.48, "b": 0.62, "a": 1.0},
        "params": [
            {"Id": "ParamExpBlush", "Value": 1.0, "Blend": "Overwrite"},
        ],
    },
    {
        "slug": "gloom",
        "slot": 3,
        "name": "黑脸阴影",
        "display_en": "Gloom Shadow",
        "color": {"r": 0.34, "g": 0.36, "b": 0.62, "a": 1.0},
        "params": [
            {"Id": "ParamExpGloom", "Value": 1.0, "Blend": "Overwrite"},
            {"Id": "ParamBrowLY", "Value": -0.50, "Blend": "Add"},
            {"Id": "ParamBrowRY", "Value": -0.50, "Blend": "Add"},
            {"Id": "ParamMouthForm", "Value": -0.55, "Blend": "Add"},
        ],
    },
    {
        "slug": "tears",
        "slot": 4,
        "name": "委屈含泪",
        "display_en": "Tears",
        "color": {"r": 0.35, "g": 0.78, "b": 1.0, "a": 1.0},
        "params": [
            {"Id": "ParamExpTears", "Value": 1.0, "Blend": "Overwrite"},
            {"Id": "ParamBrowLY", "Value": -0.40, "Blend": "Add"},
            {"Id": "ParamBrowRY", "Value": -0.40, "Blend": "Add"},
            {"Id": "ParamMouthForm", "Value": -0.45, "Blend": "Add"},
        ],
    },
    {
        "slug": "happy_eye",
        "slot": 5,
        "name": "弯弯月牙笑眼",
        "display_en": "Happy Crescent Eyes",
        "color": {"r": 1.0, "g": 0.68, "b": 0.25, "a": 1.0},
        "params": [
            {"Id": "ParamExpHappyEye", "Value": 1.0, "Blend": "Overwrite"},
            {"Id": "ParamExpDizzy", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamExpStarEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamExpHeartEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamBrowLY", "Value": 0.35, "Blend": "Add"},
            {"Id": "ParamBrowRY", "Value": 0.35, "Blend": "Add"},
            {"Id": "ParamMouthForm", "Value": 0.75, "Blend": "Add"},
        ],
    },
    {
        "slug": "sweat",
        "slot": 6,
        "name": "动漫大汗滴",
        "display_en": "Sweatdrop",
        "color": {"r": 0.45, "g": 0.85, "b": 0.98, "a": 1.0},
        "params": [
            {"Id": "ParamExpSweat", "Value": 1.0, "Blend": "Overwrite"},
            {"Id": "ParamBrowLY", "Value": -0.20, "Blend": "Add"},
            {"Id": "ParamBrowRY", "Value": -0.20, "Blend": "Add"},
        ],
    },
    {
        "slug": "angry",
        "slot": 7,
        "name": "生气红井字",
        "display_en": "Angry Vein",
        "color": {"r": 0.96, "g": 0.28, "b": 0.32, "a": 1.0},
        "params": [
            {"Id": "ParamExpAngry", "Value": 1.0, "Blend": "Overwrite"},
            {"Id": "ParamBrowLY", "Value": -0.80, "Blend": "Add"},
            {"Id": "ParamBrowRY", "Value": -0.80, "Blend": "Add"},
            {"Id": "ParamMouthForm", "Value": -0.65, "Blend": "Add"},
        ],
    },
    {
        "slug": "dizzy",
        "slot": 8,
        "name": "蚊香眼",
        "display_en": "Dizzy Spirals",
        "color": {"r": 0.72, "g": 0.58, "b": 0.96, "a": 1.0},
        "params": [
            {"Id": "ParamExpDizzy", "Value": 1.0, "Blend": "Overwrite"},
            {"Id": "ParamExpHappyEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamExpStarEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamExpHeartEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamBrowLY", "Value": -0.20, "Blend": "Add"},
            {"Id": "ParamBrowRY", "Value": 0.25, "Blend": "Add"},
            {"Id": "ParamMouthForm", "Value": -0.35, "Blend": "Add"},
        ],
    },
    {
        "slug": "heart_eye",
        "slot": 9,
        "name": "爱心眼",
        "display_en": "Heart Eyes",
        "color": {"r": 1.0, "g": 0.32, "b": 0.56, "a": 1.0},
        "params": [
            {"Id": "ParamExpHeartEye", "Value": 1.0, "Blend": "Overwrite"},
            {"Id": "ParamExpStarEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamExpHappyEye", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamExpDizzy", "Value": 0.0, "Blend": "Overwrite"},
            {"Id": "ParamBrowLY", "Value": 0.25, "Blend": "Add"},
            {"Id": "ParamBrowRY", "Value": 0.25, "Blend": "Add"},
            {"Id": "ParamMouthForm", "Value": 0.60, "Blend": "Add"},
        ],
    },
]


# ---------------------------------------------------------------------------
# 1. Lossless .psd2live History Compactor (Prevents Java heap space OOM)
# ---------------------------------------------------------------------------

def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compact_psd2live(
    input_path: str,
    output_path: str = "",
    prune_views: bool = True,
    in_place: bool = False,
) -> dict:
    """Collapse a bloated .psd2live archive down to its single clean root HEAD snapshot.

    Preserves 100% of current rig state (layers, meshes, deformers, keyforms, parameters,
    physics, source PSD, images, assets, blobs, workspace.json) and recalculates every
    SHA-256 checksum inside `manifest.json`.
    """
    src = osp.abspath(input_path)
    if not osp.isfile(src):
        raise FileNotFoundError(f".psd2live file not found: {src}")

    if in_place:
        dst = src
    elif output_path:
        dst = osp.abspath(output_path)
    else:
        stem, ext = osp.splitext(src)
        dst = f"{stem}_compact{ext}"

    before_zip_bytes = osp.getsize(src)
    os.makedirs(osp.dirname(dst), exist_ok=True)
    fd, tmp_zip = tempfile.mkstemp(prefix=".compact_", suffix=".psd2live", dir=osp.dirname(dst))
    os.close(fd)

    try:
        with zipfile.ZipFile(src, "r") as zin:
            names = zin.namelist()
            before_raw_bytes = sum(zin.getinfo(n).file_size for n in names)

            if "manifest.json" not in names:
                raise RuntimeError("Invalid .psd2live archive: missing manifest.json")
            manifest = json.loads(zin.read("manifest.json").decode("utf-8"))

            head_entries = [n for n in names if n.startswith("workspace/") and n.endswith("/HEAD.json")]
            if not head_entries:
                raise RuntimeError("Invalid .psd2live archive: missing workspace/<id>/HEAD.json")

            # Identify kept HEAD node + HEAD snapshot for every workspace inside archive
            ws_keep_nodes = set()
            ws_keep_snaps = set()
            rewritten = {}
            snapshots_before = 0
            nodes_before = 0
            head_summaries = []

            for head_path in head_entries:
                ws_prefix = head_path[: -len("/HEAD.json")]
                head_doc = json.loads(zin.read(head_path).decode("utf-8"))
                head_id = head_doc.get("headNodeId")
                if not head_id:
                    raise RuntimeError(f"Empty headNodeId in {head_path}")

                # Locate HEAD node file (primary: sha256(headNodeId).json; fallback: scan)
                node_hash = hashlib.sha256(head_id.encode("utf-8")).hexdigest()
                node_path = f"{ws_prefix}/history/nodes/{node_hash}.json"
                if node_path not in names:
                    for n in names:
                        if n.startswith(f"{ws_prefix}/history/nodes/") and n.endswith(".json"):
                            cand = json.loads(zin.read(n).decode("utf-8"))
                            if cand.get("id") == head_id:
                                node_path = n
                                break
                if node_path not in names:
                    raise RuntimeError(f"HEAD node JSON not found for {head_id}")

                node_doc = json.loads(zin.read(node_path).decode("utf-8"))
                snap_hash = node_doc.get("snapshotHash") or node_doc.get("revisionId")
                if not snap_hash:
                    raise RuntimeError(f"HEAD node {head_id} has no snapshotHash")

                snap_fname = hashlib.sha256(snap_hash.encode("utf-8")).hexdigest()
                snap_path = f"{ws_prefix}/history/snapshots/{snap_fname}.json"
                if snap_path not in names:
                    raise RuntimeError(f"HEAD snapshot JSON not found: {snap_path}")

                # Convert HEAD node into a clean standalone root node (no dangling parentId)
                node_doc.pop("parentId", None)
                new_head_doc = {
                    "version": head_doc.get("version", 1),
                    "headNodeId": head_id,
                    "nodeOrder": [head_id],
                }
                rewritten[head_path] = json.dumps(new_head_doc, indent=4, ensure_ascii=False).encode("utf-8")
                rewritten[node_path] = json.dumps(node_doc, indent=4, ensure_ascii=False).encode("utf-8")
                ws_keep_nodes.add(node_path)
                ws_keep_snaps.add(snap_path)
                head_summaries.append({"workspace": ws_prefix, "headNodeId": head_id, "snapshotHash": snap_hash})

                nodes_before += sum(1 for n in names if n.startswith(f"{ws_prefix}/history/nodes/"))
                snapshots_before += sum(1 for n in names if n.startswith(f"{ws_prefix}/history/snapshots/"))

            new_files_manifest = {}
            kept_entries = 0
            dropped_entries = 0

            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
                for name in names:
                    if name == "manifest.json":
                        continue
                    # Drop obsolete non-HEAD history nodes & snapshots
                    if "/history/nodes/" in name and name not in ws_keep_nodes:
                        dropped_entries += 1
                        continue
                    if "/history/snapshots/" in name and name not in ws_keep_snaps:
                        dropped_entries += 1
                        continue
                    # Optionally drop cached MCP render views & view-images
                    if prune_views and ("/views/" in name or "/view-images/" in name):
                        dropped_entries += 1
                        continue

                    data = rewritten[name] if name in rewritten else zin.read(name)
                    # Store already-compressed PNG/JPG without wasteful recompression overhead?
                    # Deflate level 6 on JSON gives huge win; standard ZIP_DEFLATED matches Auto_Vtb.
                    zout.writestr(name, data)
                    new_files_manifest[name] = _sha256_bytes(data)
                    kept_entries += 1

                manifest["files"] = dict(sorted(new_files_manifest.items()))
                manifest_bytes = json.dumps(manifest, indent=4, ensure_ascii=False).encode("utf-8")
                zout.writestr("manifest.json", manifest_bytes)

        # Verify output zip integrity before moving into place
        with zipfile.ZipFile(tmp_zip, "r") as zchk:
            bad = zchk.testzip()
            if bad is not None:
                raise RuntimeError(f"Compacted zip integrity failure at entry: {bad}")
            after_raw_bytes = sum(zchk.getinfo(n).file_size for n in zchk.namelist())

        shutil.move(tmp_zip, dst)
        after_zip_bytes = osp.getsize(dst)
        ram_reduction = round(before_raw_bytes / max(1, after_raw_bytes), 2)

        return {
            "ok": True,
            "input_path": src,
            "output_path": dst,
            "heads": head_summaries,
            "nodes_before": nodes_before,
            "nodes_after": len(ws_keep_nodes),
            "snapshots_before": snapshots_before,
            "snapshots_after": len(ws_keep_snaps),
            "entries_kept": kept_entries + 1,
            "entries_dropped": dropped_entries,
            "before_zip_mb": round(before_zip_bytes / (1024 * 1024), 2),
            "after_zip_mb": round(after_zip_bytes / (1024 * 1024), 2),
            "before_raw_mb": round(before_raw_bytes / (1024 * 1024), 2),
            "after_raw_mb": round(after_raw_bytes / (1024 * 1024), 2),
            "uncompressed_reduction_x": ram_reduction,
        }
    except Exception:
        if osp.exists(tmp_zip):
            try:
                os.remove(tmp_zip)
            except OSError:
                pass
        raise


# ---------------------------------------------------------------------------
# 2. Custom Anime Expression Packager & VTS Hotkey Injector
# ---------------------------------------------------------------------------

def _default_vts_hotkey_template() -> dict:
    return {
        "HotkeyID": "",
        "Name": "",
        "Action": "ToggleExpression",
        "File": "",
        "Folder": "",
        "Position": {"X": 0.0, "Y": 0.0, "Z": 0.0, "Rotation": 0.0},
        "ColorOverlay": {
            "On": False,
            "IsStaticColor": False,
            "Display": -1,
            "WindowName": "",
            "IncludeLeft": False,
            "IncludeMid": False,
            "IncludeRight": False,
            "BaseValue": 0,
            "OverlayValue": 0,
            "Smoothing": 0,
            "IncludeItems": False,
            "StaticColor": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0},
        },
        "ColorScreenMultiplyPreset": {"ArtMeshMultiplyAndScreenColors": []},
        "HandGestureSettings": {
            "AnimationBlacklisted": False,
            "AnimationHold": False,
            "AnimationUsed": False,
            "AnimationName": "",
            "AnimationTime": 0.0,
        },
        "LoadModelSettings": {"LoadAtCurrentPosition": True},
        "TwitchTriggers": {
            "Active": False,
            "CooldownActive": False,
            "CooldownSeconds": 30.0,
            "ResetActive": False,
            "HideModelSeconds": 0.0,
            "ForceActive": False,
            "ActiveIfModelNotLoaded": False,
            "Triggers": [],
        },
        "Triggers": {"Trigger1": "Alt", "Trigger2": "", "Trigger3": "", "ScreenButton": -1},
        "IsGlobal": True,
        "IsActive": True,
        "Minimized": False,
        "StopsOnLastFrame": False,
        "DeactivateAfterKeyUp": False,
        "OnlyLoadOneRandomItem": False,
        "DeactivateAfterSeconds": False,
        "DeactivateAfterSecondsAmount": 10.0,
        "FadeSecondsAmount": 0.16,
        "OnScreenHotkeyColor": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0},
    }


def _digit_raw_key(slot: int, key_mode: str) -> tuple[str, str]:
    """Return exact VTube Studio UnityRawInput.RawKey name + human label for digit 0..9."""
    if key_mode == "numpad":
        return f"Numpad{slot}", f"Num{slot}"
    # Default: main-row top keyboard digits use UnityRawInput.RawKey N0..N9 (NOT Alpha0..Alpha9!)
    return f"N{slot}", f"{slot}"


def inject_custom_expressions(
    model_dir: str,
    name: str,
    specs: list[dict],
    remove_autovtb_presets: bool = True,
    key_mode: str = "main",
    trigger_mod: str = "Alt",
    fade_sec: float = 0.16,
    add_clear_hotkey: bool = True,
) -> dict:
    """Create custom .exp3.json files, clean optional Auto_Vtb presets, update model3.json & vtube*.json."""
    mdir = osp.abspath(model_dir)
    if not osp.isdir(mdir):
        raise FileNotFoundError(f"Model directory not found: {mdir}")

    m3_path = osp.join(mdir, f"{name}.model3.json")
    cdi_path = osp.join(mdir, f"{name}.cdi3.json")
    if not osp.isfile(m3_path):
        raise FileNotFoundError(f"Missing {m3_path}")

    cdi_ids = set()
    if osp.isfile(cdi_path):
        with open(cdi_path, encoding="utf-8") as f:
            cdi_ids = {p["Id"] for p in json.load(f).get("Parameters", [])}

    # 1. Remove Auto_Vtb's 7 built-in presets if requested
    removed_presets = []
    removed_set = set()
    if remove_autovtb_presets:
        for slug in AUTOVTB_BUILTIN_PRESET_SLUGS:
            fn = f"{name}.{slug}.exp3.json"
            removed_set.add(fn)
            p = osp.join(mdir, fn)
            if osp.isfile(p):
                os.remove(p)
                removed_presets.append(fn)

    # 2. Validate every expression parameter against cdi3.json & write .exp3.json files
    created_files = []
    managed_exp_files = set()
    for spec in specs:
        slug = spec["slug"]
        exp_fn = spec.get("file") or f"{name}.{slug}.exp3.json"
        managed_exp_files.add(exp_fn)
        params = spec["params"]
        if cdi_ids:
            missing = [p["Id"] for p in params if p["Id"] not in cdi_ids]
            if missing:
                raise RuntimeError(f"Expression '{slug}' references parameters missing from {cdi_path}: {missing}")
        exp_doc = {
            "Type": "Live2D Expression",
            "FadeInTime": float(fade_sec),
            "FadeOutTime": float(fade_sec),
            "Parameters": params,
        }
        with open(osp.join(mdir, exp_fn), "w", encoding="utf-8") as f:
            json.dump(exp_doc, f, ensure_ascii=False, indent=2)
        created_files.append(exp_fn)

    # 3. Rebuild model3.json FileReferences.Expressions (preserving non-preset custom expressions like gamepad!)
    with open(m3_path, encoding="utf-8") as f:
        m3 = json.load(f)
    old_exps = m3.get("FileReferences", {}).get("Expressions", [])
    preserved_exps = [
        e for e in old_exps
        if e.get("File") not in removed_set and e.get("File") not in managed_exp_files
    ]
    new_exps = [
        {"Name": spec["name"], "File": spec.get("file") or f"{name}.{spec['slug']}.exp3.json"}
        for spec in specs
    ] + preserved_exps
    m3.setdefault("FileReferences", {})["Expressions"] = new_exps
    with open(m3_path, "w", encoding="utf-8") as f:
        json.dump(m3, f, ensure_ascii=False, indent="\t")

    # 4. Update all .vtube*.json files in model_dir (desktop + Android)
    updated_vts = []
    for fn in sorted(os.listdir(mdir)):
        if not fn.endswith(".json") or ".vtube." not in fn:
            continue
        vp = osp.join(mdir, fn)
        with open(vp, encoding="utf-8") as f:
            vts = json.load(f)

        existing_hks = vts.get("Hotkeys", [])
        # Use an existing hotkey as schema template if available (preserves VTS version-specific fields!)
        tmpl = copy.deepcopy(existing_hks[0]) if existing_hks else _default_vts_hotkey_template()

        # Preserve custom hotkeys not managed by this expression pack (e.g. Gamepad Mode Alt+G)
        kept_hks = [
            h for h in existing_hks
            if h.get("File") not in removed_set
            and h.get("File") not in managed_exp_files
            and not (add_clear_hotkey and h.get("Action") == "RemoveAllExpressions")
        ]

        added_hks = []
        for idx, spec in enumerate(specs, start=1):
            slot = int(spec.get("slot", idx))
            exp_fn = spec.get("file") or f"{name}.{spec['slug']}.exp3.json"
            key_code, key_lbl = _digit_raw_key(slot, key_mode)
            hk = copy.deepcopy(tmpl)
            hk["HotkeyID"] = spec.get("hotkey_id") or uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}.exp.{spec['slug']}").hex
            hk["Name"] = f"{spec['name']} ({trigger_mod}+{key_lbl})"
            hk["Action"] = "ToggleExpression"
            hk["File"] = exp_fn
            hk["Folder"] = ""
            hk["Triggers"] = {
                "Trigger1": trigger_mod,
                "Trigger2": key_code,
                "Trigger3": "",
                "ScreenButton": -1,
            }
            hk["IsGlobal"] = True
            hk["IsActive"] = True
            hk["FadeSecondsAmount"] = float(fade_sec)
            if "color" in spec:
                hk["OnScreenHotkeyColor"] = spec["color"]
            added_hks.append(hk)

        if add_clear_hotkey:
            key_code, key_lbl = _digit_raw_key(0, key_mode)
            hk0 = copy.deepcopy(tmpl)
            hk0["HotkeyID"] = uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}.exp.clear_all").hex
            hk0["Name"] = f"清除所有表情 ({trigger_mod}+{key_lbl})"
            hk0["Action"] = "RemoveAllExpressions"
            hk0["File"] = ""
            hk0["Folder"] = ""
            hk0["Triggers"] = {
                "Trigger1": trigger_mod,
                "Trigger2": key_code,
                "Trigger3": "",
                "ScreenButton": -1,
            }
            hk0["IsGlobal"] = True
            hk0["IsActive"] = True
            hk0["FadeSecondsAmount"] = float(fade_sec)
            hk0["OnScreenHotkeyColor"] = {"r": 0.65, "g": 0.68, "b": 0.74, "a": 1.0}
            added_hks.append(hk0)

        vts["Hotkeys"] = kept_hks + added_hks
        missing_params = sorted(
            {p["OutputLive2D"] for p in vts.get("ParameterSettings", []) if p.get("OutputLive2D")} - cdi_ids
        ) if cdi_ids else []
        with open(vp, "w", encoding="utf-8") as f:
            json.dump(vts, f, ensure_ascii=False, indent=2)
        updated_vts.append({
            "file": fn,
            "total_hotkeys": len(vts["Hotkeys"]),
            "preserved_hotkeys": len(kept_hks),
            "added_hotkeys": len(added_hks),
            "missing_cdi3_params": missing_params,
        })

    return {
        "ok": True,
        "model_dir": mdir,
        "name": name,
        "key_mode": key_mode,
        "trigger_mod": trigger_mod,
        "removed_autovtb_presets": removed_presets,
        "created_expressions": created_files,
        "total_model3_expressions": len(new_exps),
        "updated_vtube_configs": updated_vts,
    }


# ---------------------------------------------------------------------------
# 3. Live Auto_Vtb Blink-Containment & Blink-Proof Native Eye Guard
# ---------------------------------------------------------------------------

DEFAULT_SQUASH_CURVE = [
    (1.0,  1.00, 1.00, 0.00),
    (0.65, 0.99, 0.72, 0.04),
    (0.40, 0.95, 0.42, 0.09),
    (0.25, 0.90, 0.18, 0.13),
    (0.0,  0.85, 0.04, 0.15),
]

DEFAULT_OPACITY_CURVE = [
    (0.0,   0.0),
    (0.175, 0.0),
    (0.25,  0.30),
    (0.40,  0.80),
    (0.65,  1.0),
    (1.0,   1.0),
]


def bind_blink_guards_live(manifest_path: str) -> dict:
    """Apply blink-proof native eye hiding + blink-contained iris overlay squash/fade in live Auto_Vtb.

    Manifest schema:
    {
      "hide_native_eyes": {
        "params": ["ParamExpHappyEye", "ParamExpDizzy"],
        "meshes": [
          {"layer_id": "eyewhite-r#22", "open_param": "ParamEyeROpen"},
          {"layer_id": "irides-r#24",   "open_param": "ParamEyeROpen"},
          {"layer_id": "eyewhite-l#23", "open_param": "ParamEyeLOpen"},
          {"layer_id": "irides-l#25",   "open_param": "ParamEyeLOpen"}
        ]
      },
      "blink_contain_overlays": [
        {"layer_id": "agent:exp-star-r",      "exp_param": "ParamExpStarEye",  "open_param": "ParamEyeROpen"},
        {"layer_id": "agent:exp-heart-r",     "exp_param": "ParamExpHeartEye", "open_param": "ParamEyeROpen", "hide_when_params": ["ParamExpStarEye"]},
        {"layer_id": "agent:exp-gloom-eye-r", "exp_param": "ParamExpGloom",    "open_param": "ParamEyeROpen", "hide_when_params": ["ParamExpHappyEye", "ParamExpDizzy"]}
      ],
      "yield_mutex_pairs": [
        {"layer_id": "agent:exp-dizzy-r", "yield_to": "ParamExpHappyEye", "own_param": "ParamExpDizzy"},
        {"layer_id": "agent:exp-dizzy-l", "yield_to": "ParamExpHappyEye", "own_param": "ParamExpDizzy"}
      ],
      "checkpoint_summary": "v2.3 blink guards & composite mutual exclusion bound"
    }
    """
    import itertools
    from step4b_articulated_arms_hands import Psd2LiveMCP, safe_keyform_set

    cfg = json.load(open(manifest_path, encoding="utf-8"))
    mcp = Psd2LiveMCP(timeout=90)
    head = mcp.call("project_get_state", {})["historyHeadNodeId"]

    # Map layer_id -> current mesh ID via full pagination
    lid_to_mid = {}
    offset = 0
    while True:
        r = mcp.call("rig_list_objects", {"limit": 200, "offset": offset})
        for o in r.get("objects", []):
            if o.get("kind") == "mesh":
                lid_to_mid[o.get("layerId", "")] = o["id"]
        nxt = r.get("nextOffset")
        if nxt is None:
            break
        offset = nxt

    hidden_done = []
    hide_cfg = cfg.get("hide_native_eyes") or {}
    hide_params = hide_cfg.get("params") or []
    if len(hide_params) == 2:
        p1, p2 = hide_params
        for item in hide_cfg.get("meshes", []):
            lid = item["layer_id"]
            open_param = item["open_param"]
            mid = lid_to_mid[lid]
            # Discover EVERY existing open_param opacity key so blinking never leaks back in!
            info = mcp.call("object_get", {"target": {"kind": "mesh", "id": mid}})
            open_keys = [0.0, 0.1, 0.175, 0.25, 1.0]
            for ch in info.get("channels", []):
                if ch.get("channel") == "opacity":
                    for ax in ch.get("axes", []):
                        if ax.get("parameterId") == open_param and ax.get("keys"):
                            open_keys = list(ax["keys"])
            for ov in open_keys:
                for v1, v2 in [(1.0, 0.0), (0.0, 1.0), (1.0, 1.0)]:
                    head = safe_keyform_set(
                        mcp, head,
                        {"kind": "mesh", "id": mid},
                        {open_param: ov, p1: v1, p2: v2},
                        channels={"opacity": 0.0},
                    )
            hidden_done.append({"layer_id": lid, "mesh_id": mid, "zeroed_open_keys": open_keys})

    contained_done = []
    for item in cfg.get("blink_contain_overlays", []):
        lid = item["layer_id"]
        exp_param = item["exp_param"]
        open_param = item["open_param"]
        mid = lid_to_mid[lid]
        pivot_y = float(item.get("pivot_y", 0.72))

        for ov, sx, sy, dy in DEFAULT_SQUASH_CURVE:
            ops = [{"type": "scale", "factors": [sx, sy], "pivot": [0.5, pivot_y]}]
            if dy != 0.0:
                ops.append({"type": "translate", "delta": [0.0, dy]})
            res = mcp.call("rig_transform", {
                "target": {"kind": "mesh", "id": mid},
                "coordinate": {open_param: ov},
                "operations": ops,
                "expected_history_head_node_id": head,
            })
            head = mcp.next_head(res)

        hide_when = list(item.get("hide_when_params") or [])
        for ov, op_active in DEFAULT_OPACITY_CURVE:
            if not hide_when:
                head = safe_keyform_set(
                    mcp, head, {"kind": "mesh", "id": mid},
                    {exp_param: 0.0, open_param: ov}, channels={"opacity": 0.0},
                )
                head = safe_keyform_set(
                    mcp, head, {"kind": "mesh", "id": mid},
                    {exp_param: 1.0, open_param: ov}, channels={"opacity": op_active},
                )
            else:
                for combo in itertools.product((0.0, 1.0), repeat=len(hide_when)):
                    extra = dict(zip(hide_when, combo))
                    any_block = any(v > 0.5 for v in combo)
                    c0 = {exp_param: 0.0, open_param: ov, **extra}
                    c1 = {exp_param: 1.0, open_param: ov, **extra}
                    head = safe_keyform_set(mcp, head, {"kind": "mesh", "id": mid}, c0, channels={"opacity": 0.0})
                    head = safe_keyform_set(mcp, head, {"kind": "mesh", "id": mid}, c1, channels={"opacity": 0.0 if any_block else op_active})
        contained_done.append({"layer_id": lid, "mesh_id": mid, "open_param": open_param, "hide_when_params": hide_when})

    mutex_done = []
    for item in cfg.get("yield_mutex_pairs", []):
        lid = item["layer_id"]
        mid = lid_to_mid[lid]
        head = safe_keyform_set(
            mcp, head, {"kind": "mesh", "id": mid},
            {item["yield_to"]: 1.0, item["own_param"]: 1.0},
            channels={"opacity": 0.0},
        )
        mutex_done.append({"layer_id": lid, "mesh_id": mid, "yield_to": item["yield_to"]})

    # Optional: Blink-hug waterline tears (lifts normal tears onto closed lash seam on blink)
    blink_hug_done = []
    for item in cfg.get("blink_hug_overlays", []):
        lid = item["layer_id"]
        open_param = item["open_param"]
        mid = lid_to_mid[lid]
        dy_closed = float(item.get("dy_closed", -0.40))
        sy_closed = float(item.get("sy_closed", 0.88))
        dy_mid = float(item.get("dy_mid", dy_closed * 0.40))
        sy_mid = float(item.get("sy_mid", 1.0 - (1.0 - sy_closed) * 0.42))
        for ov, sy, dy in [(1.0, 1.0, 0.0), (0.45, sy_mid, dy_mid), (0.0, sy_closed, dy_closed)]:
            ops = [{"type": "scale", "factors": [1.0, sy], "pivot": [0.5, 0.5]}]
            if dy != 0.0:
                ops.append({"type": "translate", "delta": [0.0, dy]})
            res = mcp.call("rig_transform", {
                "target": {"kind": "mesh", "id": mid},
                "coordinate": {open_param: ov},
                "operations": ops,
                "expected_history_head_node_id": head,
            })
            head = mcp.next_head(res)
        blink_hug_done.append({"layer_id": lid, "mesh_id": mid, "open_param": open_param})

    # Optional: Expression-adaptive pair cross-switches (e.g., normal tears vs happy-fitted tears)
    adaptive_done = []
    for item in cfg.get("adaptive_pair_switches", []):
        p_main = item["main_param"]
        p_alt = item["alt_param"]
        mid_norm = lid_to_mid[item["normal_layer_id"]]
        mid_alt = lid_to_mid[item["alt_layer_id"]]
        for v_main, v_alt in [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)]:
            op_norm = 1.0 if (v_main > 0.5 and v_alt < 0.5) else 0.0
            op_alt = 1.0 if (v_main > 0.5 and v_alt > 0.5) else 0.0
            head = safe_keyform_set(
                mcp, head, {"kind": "mesh", "id": mid_norm},
                {p_main: v_main, p_alt: v_alt}, channels={"opacity": op_norm},
            )
            head = safe_keyform_set(
                mcp, head, {"kind": "mesh", "id": mid_alt},
                {p_main: v_main, p_alt: v_alt}, channels={"opacity": op_alt},
            )
        adaptive_done.append({
            "normal_layer_id": item["normal_layer_id"],
            "alt_layer_id": item["alt_layer_id"],
            "axes": [p_main, p_alt],
        })

    cp = mcp.call("history_checkpoint", {
        "summary": cfg.get("checkpoint_summary", "v2.3 blink guards & composite mutex bound"),
        "expected_history_head_node_id": head,
    })
    head = mcp.next_head(cp)
    return {
        "ok": True,
        "historyHeadNodeId": head,
        "hidden_native_eyes": hidden_done,
        "blink_contained_overlays": contained_done,
        "yield_mutex_pairs": mutex_done,
        "blink_hug_overlays": blink_hug_done,
        "adaptive_pair_switches": adaptive_done,
    }


# ---------------------------------------------------------------------------
# 4. Generalized 3D Head / Hair / Side-Hair / Airtight Wide-Hat Polish (v2.3)
# ---------------------------------------------------------------------------

def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def _bilerp_table(table: list[list[float]], s: float, t: float) -> float:
    """Bilinearly sample a 2D displacement table at normalized (s=col_frac, t=row_frac) in [0..1]."""
    R = len(table)
    C = len(table[0])
    rf = _clamp01(t) * (R - 1)
    cf = _clamp01(s) * (C - 1)
    r0 = min(R - 1, int(math.floor(rf)))
    c0 = min(C - 1, int(math.floor(cf)))
    r1 = min(R - 1, r0 + 1)
    c1 = min(C - 1, c0 + 1)
    dr = rf - r0
    dc = cf - c0
    v00 = table[r0][c0]
    v01 = table[r0][c1]
    v10 = table[r1][c0]
    v11 = table[r1][c1]
    return (
        v00 * (1.0 - dr) * (1.0 - dc)
        + v01 * (1.0 - dr) * dc
        + v10 * dr * (1.0 - dc)
        + v11 * dr * dc
    )


# Symmetric 3D cylindrical head-wrap templates at AngleX=-45 / AngleY=±30 (normalized warp space)
_FRONT_DX_LEFT = [
    [+0.0000, -0.0235, -0.0225, -0.0115],
    [+0.0015, -0.0255, -0.0245, -0.0135],
    [+0.0025, -0.0265, -0.0255, -0.0145],
    [+0.0035, -0.0245, -0.0245, -0.0155],
    [+0.0040, -0.0220, -0.0230, -0.0155],
]
_FRONT_DY_LEFT = [
    [-0.0015, +0.0000, +0.0005, +0.0015],
    [-0.0015, +0.0000, +0.0005, +0.0015],
    [-0.0020, +0.0000, +0.0005, +0.0020],
    [-0.0015, +0.0000, +0.0005, +0.0015],
    [-0.0010, +0.0000, +0.0000, +0.0010],
]
_FRONT_DY_DOWN = [
    [+0.0105, +0.0165, +0.0165, +0.0105],
    [+0.0115, +0.0185, +0.0185, +0.0115],
    [+0.0115, +0.0190, +0.0190, +0.0115],
    [+0.0105, +0.0170, +0.0170, +0.0105],
    [+0.0090, +0.0145, +0.0145, +0.0090],
]
_FRONT_DY_UP = [
    [-0.0130, -0.0225, -0.0225, -0.0130],
    [-0.0135, -0.0235, -0.0235, -0.0135],
    [-0.0125, -0.0215, -0.0215, -0.0125],
    [-0.0110, -0.0185, -0.0185, -0.0110],
    [-0.0090, -0.0155, -0.0155, -0.0090],
]

_BACK_DX_LEFT = [
    [+0.0240, +0.0050, -0.0080, -0.0170],
    [+0.0330, +0.0080, -0.0080, -0.0185],
    [+0.0400, +0.0100, -0.0075, -0.0175],
    [+0.0400, +0.0110, -0.0055, -0.0145],
    [+0.0350, +0.0110, -0.0035, -0.0115],
]
_BACK_DY_LEFT = [
    [-0.0020, -0.0005, +0.0005, +0.0020],
    [-0.0020, -0.0005, +0.0005, +0.0020],
    [-0.0015, +0.0000, +0.0005, +0.0015],
    [-0.0010, +0.0000, +0.0000, +0.0010],
    [+0.0000, +0.0000, +0.0000, +0.0000],
]
_BACK_DY_DOWN = [
    [-0.0055, -0.0070, -0.0070, -0.0055],
    [-0.0045, -0.0060, -0.0060, -0.0045],
    [-0.0035, -0.0050, -0.0050, -0.0035],
    [-0.0025, -0.0035, -0.0035, -0.0025],
    [-0.0015, -0.0025, -0.0025, -0.0015],
]
_BACK_DY_UP = [
    [+0.0055, +0.0075, +0.0075, +0.0055],
    [+0.0050, +0.0065, +0.0065, +0.0050],
    [+0.0040, +0.0055, +0.0055, +0.0040],
    [+0.0030, +0.0040, +0.0040, +0.0030],
    [+0.0020, +0.0030, +0.0030, +0.0020],
]

_HAIRPIN_DX_LEFT = [
    [+0.0040, -0.0170, -0.0235, -0.0150],
    [+0.0045, -0.0175, -0.0240, -0.0155],
    [+0.0050, -0.0175, -0.0240, -0.0155],
    [+0.0055, -0.0170, -0.0235, -0.0155],
]
_HAIRPIN_DY_LEFT = [
    [-0.0020, -0.0005, +0.0005, +0.0020],
    [-0.0020, -0.0005, +0.0005, +0.0020],
    [-0.0020, -0.0005, +0.0005, +0.0020],
    [-0.0015, -0.0005, +0.0005, +0.0015],
]
_HAIRPIN_DY_DOWN = [[+0.0140, +0.0165, +0.0165, +0.0140]] * 4
_HAIRPIN_DY_UP = [[-0.0180, -0.0215, -0.0215, -0.0180]] * 4


def _safe_warp_keyform(mcp, head: str, wid: str, coord: dict, pts: list[float]) -> str:
    try:
        res = mcp.call("keyform_set", {
            "target": {"kind": "warp", "id": wid},
            "coordinate": coord,
            "geometry": {"control_points": pts},
            "expected_history_head_node_id": head,
        })
        return mcp.next_head(res)
    except RuntimeError as exc:
        if "did not change" in str(exc):
            return head
        raise


def _get_warp_neutral(mcp, wid: str) -> tuple[int, int, list[str], list[float]]:
    d = mcp.call("object_get", {"target": {"kind": "warp", "id": wid}})
    g = d["geometry"]
    rows = int(d["topologyInfo"]["rows"]) + 1
    cols = int(d["topologyInfo"]["columns"]) + 1
    axes = [a["parameterId"] for a in g.get("axes", [])]
    base = next(c["controlPoints"] for c in g["cells"] if all(v == 0.0 for v in c["coordinate"].values()))
    return rows, cols, axes, base


def _ensure_warp(mcp, head: str, wid: str, name: str, parent_id: str, mesh_ids: list[str], rows: int, cols: int) -> str:
    try:
        mcp.call("object_get", {"target": {"kind": "warp", "id": wid}})
        return head
    except Exception:
        pass
    res = mcp.call("warp_create", {
        "id": wid,
        "name": name,
        "expected_history_head_node_id": head,
        "parent_id": parent_id,
        "mesh_ids": mesh_ids,
        "rows": rows,
        "columns": cols,
    })
    return mcp.next_head(res)


def _apply_symmetric_9pose_table(
    mcp,
    head: str,
    wid: str,
    dx_left: list[list[float]],
    dy_left: list[list[float]],
    dy_down: list[list[float]],
    dy_up: list[list[float]],
    scale: float = 1.0,
) -> str:
    rows, cols, _, base = _get_warp_neutral(mcp, wid)
    for ax in (-45.0, 0.0, 45.0):
        for ay in (-30.0, 0.0, 30.0):
            pts = list(base)
            for r in range(rows):
                tf = r / max(1, rows - 1)
                for c in range(cols):
                    sf = c / max(1, cols - 1)
                    idx = 2 * (r * cols + c)
                    dx = 0.0
                    dy = 0.0
                    if ax == -45.0:
                        dx += _bilerp_table(dx_left, sf, tf) * scale
                        dy += _bilerp_table(dy_left, sf, tf) * scale
                    elif ax == 45.0:
                        dx += -_bilerp_table(dx_left, 1.0 - sf, tf) * scale
                        dy += _bilerp_table(dy_left, 1.0 - sf, tf) * scale
                    if ay == -30.0:
                        dy += _bilerp_table(dy_down, sf, tf) * scale
                    elif ay == 30.0:
                        dy += _bilerp_table(dy_up, sf, tf) * scale
                    pts[idx] = base[idx] + dx
                    pts[idx + 1] = base[idx + 1] + dy
            head = _safe_warp_keyform(mcp, head, wid, {"ParamAngleX": ax, "ParamAngleY": ay}, pts)
    return head


def polish_head_3d_live(
    fix_hair_wrap: bool = True,
    back_physics_scale: float = 0.68,
    side_hair_r_layer: str = "",
    side_hair_l_layer: str = "",
    hat_front_layer: str = "",
    hat_back_layer: str = "",
    hat_seam_y: float = 0.30,
    hat_seam_tilt: float = 0.36,
    hat_cone_start_u: float = 0.28,
    hat_tip_physics: bool = True,
    checkpoint_summary: str = "v2.3 generalized 3D head/hair/hat polish",
) -> dict:
    """Apply reusable 3D cylindrical hair/hairpin wrap, 3-plane side hair & airtight seam-locked 3D hat."""
    from step4b_articulated_arms_hands import Psd2LiveMCP

    mcp = Psd2LiveMCP(timeout=90)
    head = mcp.call("project_get_state", {})["historyHeadNodeId"]

    # Build layer_id -> mesh_id map + existing warp set
    lid_to_mid = {}
    existing_warps = set()
    offset = 0
    while True:
        r = mcp.call("rig_list_objects", {"limit": 200, "offset": offset})
        for o in r.get("objects", []):
            if o.get("kind") == "mesh":
                lid_to_mid[o.get("layerId", "")] = o["id"]
            elif o.get("kind") == "warp":
                existing_warps.add(o["id"])
        nxt = r.get("nextOffset")
        if nxt is None:
            break
        offset = nxt

    summary = {"dropped_axes": [], "updated_warps": [], "side_hair_warps": [], "hat_warps": []}

    # 1. 3D Cylindrical Hair & Hairpin Head-Wrap Overhaul
    if fix_hair_wrap:
        for wid in ("DeformHairFrontFollow", "DeformHairBackFollow"):
            if wid not in existing_warps:
                continue
            _, _, axes, _ = _get_warp_neutral(mcp, wid)
            for drop_pid in ("ParamHeadOX", "ParamHeadOY", "ParamHeadOZ"):
                if drop_pid in axes:
                    res = mcp.call("keyform_delete", {
                        "target": {"kind": "warp", "id": wid},
                        "parameter_id": drop_pid,
                        "expected_history_head_node_id": head,
                    })
                    head = mcp.next_head(res)
                    summary["dropped_axes"].append(f"{wid}:{drop_pid}")

        if "DeformHairFrontFollow" in existing_warps:
            head = _apply_symmetric_9pose_table(
                mcp, head, "DeformHairFrontFollow",
                _FRONT_DX_LEFT, _FRONT_DY_LEFT, _FRONT_DY_DOWN, _FRONT_DY_UP,
            )
            summary["updated_warps"].append("DeformHairFrontFollow")

        if "DeformHairBackFollow" in existing_warps:
            head = _apply_symmetric_9pose_table(
                mcp, head, "DeformHairBackFollow",
                _BACK_DX_LEFT, _BACK_DY_LEFT, _BACK_DY_DOWN, _BACK_DY_UP,
            )
            summary["updated_warps"].append("DeformHairBackFollow")

        if "DeformPair_Headwear" in existing_warps:
            head = _apply_symmetric_9pose_table(
                mcp, head, "DeformPair_Headwear",
                _HAIRPIN_DX_LEFT, _HAIRPIN_DY_LEFT, _HAIRPIN_DY_DOWN, _HAIRPIN_DY_UP,
            )
            summary["updated_warps"].append("DeformPair_Headwear")

        if "DeformHairBackPhysics" in existing_warps and 0.0 < back_physics_scale < 1.0:
            d_pb = mcp.call("object_get", {"target": {"kind": "warp", "id": "DeformHairBackPhysics"}})["geometry"]
            by_c = {c["coordinate"].get("ParamHairBack", 0.0): c["controlPoints"] for c in d_pb["cells"]}
            if 0.0 in by_c:
                base_pb = by_c[0.0]
                for pv in (-1.0, 1.0):
                    if pv in by_c:
                        orig = by_c[pv]
                        scaled = [base_pb[i] + back_physics_scale * (orig[i] - base_pb[i]) for i in range(len(base_pb))]
                        head = _safe_warp_keyform(mcp, head, "DeformHairBackPhysics", {"ParamHairBack": pv}, scaled)
                summary["updated_warps"].append(f"DeformHairBackPhysics({back_physics_scale:.2f}x)")

    # 2. Optional 3-Plane Mid-Depth Side Hair (auto-fitted to each mesh's normalized bounds!)
    for lid, is_left, w3d, wphys in [
        (side_hair_r_layer, False, "DeformSideHairR3D", "DeformSideHairRPhys"),
        (side_hair_l_layer, True, "DeformSideHairL3D", "DeformSideHairLPhys"),
    ]:
        if not lid:
            continue
        mid = lid_to_mid.get(lid) or lid
        info = mcp.call("object_get", {"target": {"kind": "mesh", "id": mid}})
        lb = info.get("localBounds") or {}
        u_min = float(lb.get("minX", 0.66 if is_left else 0.23))
        u_max = float(lb.get("maxX", 0.77 if is_left else 0.34))
        v_min = float(lb.get("minY", 0.30))
        v_max = float(lb.get("maxY", 0.86))
        u_in, u_out = (u_min, u_max) if is_left else (u_max, u_min)
        v_span = max(0.15, v_max - v_min)
        sgn = 1.0 if is_left else -1.0

        head = _ensure_warp(mcp, head, w3d, w3d, "DeformHeadContainer", [mid], 4, 3)
        head = _ensure_warp(mcp, head, wphys, wphys, w3d, [mid], 4, 2)

        rows, cols, _, base = _get_warp_neutral(mcp, w3d)
        for ax in (-45.0, 0.0, 45.0):
            for ay in (-30.0, 0.0, 30.0):
                pts = list(base)
                is_near = (ax == -45.0 and is_left) or (ax == 45.0 and not is_left)
                is_far = (ax == -45.0 and not is_left) or (ax == 45.0 and is_left)
                for r in range(rows):
                    for c in range(cols):
                        idx = 2 * (r * cols + c)
                        u, v = base[idx], base[idx + 1]
                        s = _clamp01((u - u_in) / (u_out - u_in)) if abs(u_out - u_in) > 1e-4 else 0.5
                        t = _clamp01((v - v_min) / v_span)
                        belly = 0.80 + 0.20 * (1.0 - (2.0 * t - 1.0) ** 2)
                        dx = 0.0
                        dy = 0.0
                        if is_near:
                            dx += sgn * (-0.0235 * (1.0 - s) - 0.0050 * s) * belly
                            dy += +0.0018
                        elif is_far:
                            dx += sgn * (-0.0020 * (1.0 - s) - 0.0285 * s) * belly
                            dy += -0.0018
                        if ay == -30.0:
                            dy += 0.0098 - 0.0022 * t
                        elif ay == 30.0:
                            dy += -0.0108 + 0.0028 * t
                        pts[idx] = u + dx
                        pts[idx + 1] = v + dy
                head = _safe_warp_keyform(mcp, head, w3d, {"ParamAngleX": ax, "ParamAngleY": ay}, pts)

        rows, cols, _, base = _get_warp_neutral(mcp, wphys)
        for pv in (-1.0, 1.0):
            pts = list(base)
            for r in range(rows):
                for c in range(cols):
                    idx = 2 * (r * cols + c)
                    u, v = base[idx], base[idx + 1]
                    t = _clamp01((v - (v_min + 0.14 * v_span)) / max(0.12, 0.86 * v_span))
                    w = t ** 1.75
                    pts[idx] = u + pv * 0.017 * w
                    pts[idx + 1] = v - 0.003 * abs(pv) * w
            head = _safe_warp_keyform(mcp, head, wphys, {"ParamHairFront": pv}, pts)
        summary["side_hair_warps"].extend([w3d, wphys])

    # 3. Optional Airtight Seam-Locked 3D Wide-Brimmed Hat (0.000 px front/back rim seam!)
    if hat_front_layer and hat_back_layer:
        mid_hf = lid_to_mid.get(hat_front_layer) or hat_front_layer
        mid_hb = lid_to_mid.get(hat_back_layer) or hat_back_layer

        head = _ensure_warp(mcp, head, "DeformHatFront3D", "DeformHatFront3D", "DeformHeadContainer", [mid_hf], 5, 4)
        if hat_tip_physics:
            head = _ensure_warp(mcp, head, "DeformHatFrontPhys", "DeformHatFrontPhys", "DeformHatFront3D", [mid_hf], 5, 4)
        head = _ensure_warp(mcp, head, "DeformHatBack3D", "DeformHatBack3D", "DeformHeadContainer", [mid_hb], 5, 4)

        def v_seam(u: float) -> float:
            return hat_seam_y + hat_seam_tilt * (max(0.0, u - 0.22) ** 1.55)

        def brim_front_delta(u: float, ax: float, ay: float) -> tuple[float, float]:
            dx = 0.0
            dy = 0.0
            nx = ax / 45.0
            ny = ay / 30.0
            center_w = math.exp(-((u - 0.48) / 0.36) ** 2)
            if nx < 0:
                far_tuck = (_clamp01((0.32 - u) / 0.32) ** 1.4) * 0.024
                dx += (-0.014 - 0.028 * center_w + far_tuck) * (-nx)
                dy += (-0.010 * (1.0 - u) + 0.012 * u) * (-nx)
            elif nx > 0:
                far_tuck = (_clamp01((u - 0.68) / 0.32) ** 1.4) * 0.024
                dx += (+0.014 + 0.028 * center_w - far_tuck) * nx
                dy += (+0.012 * (1.0 - u) - 0.010 * u) * nx
            pitch_arch = 0.52 + 0.48 * center_w
            if ny < 0:
                dy += +0.048 * pitch_arch * (-ny)
            elif ny > 0:
                dy += -0.052 * pitch_arch * ny
            return dx, dy

        # Front Hat 3D (shared seam-lock plateau at v >= vs - 0.08 + cone_mask on wing)
        rows, cols, _, base = _get_warp_neutral(mcp, "DeformHatFront3D")
        for ax in (-45.0, 0.0, 45.0):
            for ay in (-30.0, 0.0, 30.0):
                pts = list(base)
                for r in range(rows):
                    for c in range(cols):
                        idx = 2 * (r * cols + c)
                        u, v = base[idx], base[idx + 1]
                        vs = v_seam(u)
                        bdx, bdy = brim_front_delta(u, ax, ay)
                        cone_mask = _clamp01((u - hat_cone_start_u) / 0.18) if hat_cone_start_u > 0.0 else 1.0
                        h = _clamp01(((vs - 0.08) - v) / max(0.18, vs - 0.08)) * cone_mask
                        pts[idx] = u + bdx * (1.0 - 0.78 * (h ** 1.10))
                        pts[idx + 1] = v + bdy * (1.0 - 0.84 * (h ** 1.05))
                head = _safe_warp_keyform(mcp, head, "DeformHatFront3D", {"ParamAngleX": ax, "ParamAngleY": ay}, pts)
        summary["hat_warps"].append("DeformHatFront3D")

        # Back Hat 3D (identical brim_front_delta across v <= vs + 0.09 -> 0.000 px seam gap!)
        rows, cols, _, base = _get_warp_neutral(mcp, "DeformHatBack3D")
        for ax in (-45.0, 0.0, 45.0):
            for ay in (-30.0, 0.0, 30.0):
                pts = list(base)
                nx = ax / 45.0
                ny = ay / 30.0
                for r in range(rows):
                    for c in range(cols):
                        idx = 2 * (r * cols + c)
                        u, v = base[idx], base[idx + 1]
                        vs = v_seam(u)
                        bdx, bdy = brim_front_delta(u, ax, ay)
                        vs_lock = vs + 0.09
                        d = _clamp01((v - vs_lock) / max(0.20, 0.95 - vs_lock)) ** 0.92
                        center_w = math.exp(-((u - 0.50) / 0.38) ** 2)
                        rear_dx = 0.0
                        rear_dy = 0.0
                        if nx < 0:
                            far_tuck = (_clamp01((0.35 - u) / 0.35) ** 1.3) * 0.030
                            rear_dx = (+0.022 + 0.024 * center_w + far_tuck) * (-nx)
                            rear_dy = (-0.012 * (1.0 - u) + 0.014 * u) * (-nx)
                        elif nx > 0:
                            far_tuck = (_clamp01((u - 0.65) / 0.35) ** 1.3) * 0.030
                            rear_dx = (-0.022 - 0.024 * center_w - far_tuck) * nx
                            rear_dy = (+0.014 * (1.0 - u) - 0.012 * u) * nx
                        pitch_arch = 0.55 + 0.45 * center_w
                        if ny < 0:
                            rear_dy += -0.050 * pitch_arch * (-ny)
                        elif ny > 0:
                            rear_dy += +0.052 * pitch_arch * ny
                        pts[idx] = u + bdx * (1.0 - d) + rear_dx * d
                        pts[idx + 1] = v + bdy * (1.0 - d) + rear_dy * d
                head = _safe_warp_keyform(mcp, head, "DeformHatBack3D", {"ParamAngleX": ax, "ParamAngleY": ay}, pts)
        summary["hat_warps"].append("DeformHatBack3D")

        if hat_tip_physics:
            rows, cols, _, base = _get_warp_neutral(mcp, "DeformHatFrontPhys")
            for pv in (-1.0, 1.0):
                pts = list(base)
                for r in range(rows):
                    for c in range(cols):
                        idx = 2 * (r * cols + c)
                        u, v = base[idx], base[idx + 1]
                        w_tip = (_clamp01((0.26 - v) / 0.26) ** 1.6) * _clamp01((u - 0.35) / 0.30)
                        w_end = (_clamp01((u - 0.76) / 0.20) ** 1.5) * _clamp01((0.58 - v) / 0.25)
                        w = max(w_tip * 0.75, w_end)
                        pts[idx] = u + pv * 0.022 * w
                        pts[idx + 1] = v - 0.008 * abs(pv) * w + pv * 0.010 * w_end
                head = _safe_warp_keyform(mcp, head, "DeformHatFrontPhys", {"ParamHairBack": pv}, pts)
            summary["hat_warps"].append("DeformHatFrontPhys")

    cp = mcp.call("history_checkpoint", {
        "summary": checkpoint_summary,
        "expected_history_head_node_id": head,
    })
    head = mcp.next_head(cp)
    summary["ok"] = True
    summary["historyHeadNodeId"] = head
    return summary


def main():
    ap = argparse.ArgumentParser(description="Live2D Auto Pipeline v2.3: Lossless .psd2live Compactor & Custom Expression Packager")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("compact-psd2live", help="Losslessly compact bloated .psd2live history down to 1 clean root HEAD node")
    p1.add_argument("--input", required=True, help="Input .psd2live file path")
    p1.add_argument("--output", default="", help="Output .psd2live path (default: <stem>_compact.psd2live)")
    p1.add_argument("--keep-views", action="store_true", help="Keep cached MCP views/ and view-images/ (default: prune them too)")
    p1.add_argument("--in-place", action="store_true", help="Atomically replace the input .psd2live file after zip verification")

    p2 = sub.add_parser("inject-expressions", help="Package custom .exp3.json suite, strip old presets, and bind VTS hotkeys")
    p2.add_argument("--model-dir", required=True, help="Exported Cubism 5 model directory")
    p2.add_argument("--name", required=True, help="Cubism model ASCII name (e.g. CharacterName)")
    p2.add_argument("--preset", default="anime9", choices=["anime9", "custom"], help="Built-in preset or custom --spec-json")
    p2.add_argument("--spec-json", default="", help="Optional JSON file containing custom expression specs array")
    p2.add_argument("--remove-autovtb-presets", action="store_true", help="Delete Auto_Vtb's 7 built-in presets (preserves custom pose toggles)")
    p2.add_argument("--key-mode", default="main", choices=["main", "numpad"], help="VTS RawKey digit row: main (N0..N9) or numpad (Numpad0..Numpad9)")
    p2.add_argument("--trigger-mod", default="Alt", help="VTS modifier key (default: Alt)")
    p2.add_argument("--fade-sec", type=float, default=0.16)
    p2.add_argument("--no-clear-hotkey", action="store_true", help="Skip adding Alt+0 RemoveAllExpressions hotkey")

    p3 = sub.add_parser("bind-blink-guards", help="Bind blink-proof native eye hiding, blink-contained iris squash/fade & blink-hug/adaptive tears in live Auto_Vtb")
    p3.add_argument("--manifest", required=True, help="JSON manifest describing native eyes, iris overlays, and optional blink-hug/adaptive tears")

    p4 = sub.add_parser("polish-head-3d", help="Apply generalized 3D cylindrical hair/hairpin head-wrap, optional 3-plane side hair & airtight seam-locked 3D hat")
    p4.add_argument("--no-hair-wrap", action="store_true", help="Skip front/back hair & hairpin 3D head-wrap overhaul")
    p4.add_argument("--back-physics-scale", type=float, default=0.68, help="Scale factor for DeformHairBackPhysics sway (default: 0.68)")
    p4.add_argument("--side-hair-r-layer", default="", help="Optional layer_id or mesh_id for right mid-depth side hair")
    p4.add_argument("--side-hair-l-layer", default="", help="Optional layer_id or mesh_id for left mid-depth side hair")
    p4.add_argument("--hat-front-layer", default="", help="Optional layer_id or mesh_id for front hat crown/rim")
    p4.add_argument("--hat-back-layer", default="", help="Optional layer_id or mesh_id for rear hat underside")
    p4.add_argument("--hat-seam-y", type=float, default=0.30, help="Normalized DeformHeadContainer Y of front/back hat brim seam (default: 0.30)")
    p4.add_argument("--hat-seam-tilt", type=float, default=0.36, help="Diagonal tilt drop of hat brim seam across U (default: 0.36; use 0.0 for level brims)")
    p4.add_argument("--hat-cone-start-u", type=float, default=0.28, help="Normalized U where hat cone rises above brim wing (default: 0.28)")
    p4.add_argument("--no-hat-tip-physics", action="store_true", help="Skip DeformHatFrontPhys brim-locked tip bounce")
    p4.add_argument("--checkpoint-summary", default="v2.3 generalized 3D head/hair/hat polish")

    args = ap.parse_args()
    if args.cmd == "compact-psd2live":
        res = compact_psd2live(
            input_path=args.input,
            output_path=args.output,
            prune_views=not args.keep_views,
            in_place=args.in_place,
        )
    elif args.cmd == "inject-expressions":
        if args.spec_json:
            specs = json.load(open(args.spec_json, encoding="utf-8"))
        elif args.preset == "anime9":
            specs = ANIME9_PRESET
        else:
            raise ValueError("Provide --spec-json when --preset custom")
        res = inject_custom_expressions(
            model_dir=args.model_dir,
            name=args.name,
            specs=specs,
            remove_autovtb_presets=args.remove_autovtb_presets,
            key_mode=args.key_mode,
            trigger_mod=args.trigger_mod,
            fade_sec=args.fade_sec,
            add_clear_hotkey=not args.no_clear_hotkey,
        )
    elif args.cmd == "bind-blink-guards":
        res = bind_blink_guards_live(args.manifest)
    elif args.cmd == "polish-head-3d":
        res = polish_head_3d_live(
            fix_hair_wrap=not args.no_hair_wrap,
            back_physics_scale=args.back_physics_scale,
            side_hair_r_layer=args.side_hair_r_layer,
            side_hair_l_layer=args.side_hair_l_layer,
            hat_front_layer=args.hat_front_layer,
            hat_back_layer=args.hat_back_layer,
            hat_seam_y=args.hat_seam_y,
            hat_seam_tilt=args.hat_seam_tilt,
            hat_cone_start_u=args.hat_cone_start_u,
            hat_tip_physics=not args.no_hat_tip_physics,
            checkpoint_summary=args.checkpoint_summary,
        )
    else:
        raise ValueError(args.cmd)

    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
