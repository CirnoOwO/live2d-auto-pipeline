#!/usr/bin/env python3
"""Phase 5: Rename an exported Auto_Vtb / Cubism 5 Live2D model directory cleanly and validate all references.

Usage:
    E:/live2d/see-through/.venv/Scripts/python.exe step5_rename_cubism_model.py \
        --model-dir "E:/live2d/MyChar/MyChar" \
        --name "MyChar"
"""

import argparse
import ctypes
import glob
import json
import os
import os.path as osp
import pathlib
from PIL import Image


def _find_cubism_core_dll(explicit_path: str = "") -> str | None:
    if explicit_path:
        return explicit_path if osp.isfile(explicit_path) else None
    candidates = [
        os.environ.get("CUBISM_CORE_DLL", ""),
        r"D:\GamePlatform\Steam\steamapps\common\VTube Studio\VTube Studio_Data\Plugins\x86_64\Live2DCubismCore.dll",
        r"C:\Program Files (x86)\Steam\steamapps\common\VTube Studio\VTube Studio_Data\Plugins\x86_64\Live2DCubismCore.dll",
        r"D:\SteamLibrary\steamapps\common\VTube Studio\VTube Studio_Data\Plugins\x86_64\Live2DCubismCore.dll",
        r"E:\SteamLibrary\steamapps\common\VTube Studio\VTube Studio_Data\Plugins\x86_64\Live2DCubismCore.dll",
    ]
    vts_models = os.environ.get("VTS_MODELS_DIR", "")
    if vts_models:
        vts_root = osp.abspath(osp.join(vts_models, "..", "..", ".."))
        candidates.insert(1, osp.join(vts_root, "VTube Studio_Data", "Plugins", "x86_64", "Live2DCubismCore.dll"))
    for c in candidates:
        if c and osp.isfile(c):
            return c
    return None


def verify_moc3_cubism_core(moc3_path: str, dll_path: str) -> None:
    """Load .moc3 directly in Live2DCubismCore.dll and sweep every parameter min/max + ALL_MIN/ALL_MAX."""
    core = ctypes.CDLL(dll_path)
    sigs = [
        ("csmHasMocConsistency", [ctypes.c_void_p, ctypes.c_uint32], ctypes.c_int),
        ("csmReviveMocInPlace", [ctypes.c_void_p, ctypes.c_uint32], ctypes.c_void_p),
        ("csmGetSizeofModel", [ctypes.c_void_p], ctypes.c_uint32),
        ("csmInitializeModelInPlace", [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32], ctypes.c_void_p),
        ("csmGetParameterCount", [ctypes.c_void_p], ctypes.c_int),
        ("csmGetParameterIds", [ctypes.c_void_p], ctypes.POINTER(ctypes.c_char_p)),
        ("csmGetParameterValues", [ctypes.c_void_p], ctypes.POINTER(ctypes.c_float)),
        ("csmGetParameterDefaultValues", [ctypes.c_void_p], ctypes.POINTER(ctypes.c_float)),
        ("csmGetParameterMinimumValues", [ctypes.c_void_p], ctypes.POINTER(ctypes.c_float)),
        ("csmGetParameterMaximumValues", [ctypes.c_void_p], ctypes.POINTER(ctypes.c_float)),
        ("csmUpdateModel", [ctypes.c_void_p], None),
    ]
    for fn, at, rt in sigs:
        f = getattr(core, fn)
        f.argtypes = at
        f.restype = rt

    raw = pathlib.Path(moc3_path).read_bytes()
    buf = (ctypes.c_ubyte * (len(raw) + 64))()
    off = (64 - (ctypes.addressof(buf) % 64)) % 64
    ctypes.memmove(ctypes.addressof(buf) + off, raw, len(raw))

    if core.csmHasMocConsistency(ctypes.c_void_p(ctypes.addressof(buf) + off), len(raw)) != 1:
        raise RuntimeError(f"Live2DCubismCore csmHasMocConsistency FAILED for {moc3_path}")

    moc = core.csmReviveMocInPlace(ctypes.c_void_p(ctypes.addressof(buf) + off), len(raw))
    if not moc:
        raise RuntimeError(f"Live2DCubismCore csmReviveMocInPlace returned NULL for {moc3_path}")

    msz = core.csmGetSizeofModel(moc)
    guard = 4096
    mbuf = (ctypes.c_ubyte * (msz + 64 + guard))()
    moff = (64 - (ctypes.addressof(mbuf) % 64)) % 64
    for i in range(msz + moff, len(mbuf)):
        mbuf[i] = 0xAB

    model = core.csmInitializeModelInPlace(moc, ctypes.c_void_p(ctypes.addressof(mbuf) + moff), msz)
    if not model:
        raise RuntimeError(f"Live2DCubismCore csmInitializeModelInPlace returned NULL for {moc3_path}")

    pc = core.csmGetParameterCount(model)
    pids = core.csmGetParameterIds(model)
    pv = core.csmGetParameterValues(model)
    pdef = core.csmGetParameterDefaultValues(model)
    pmin = core.csmGetParameterMinimumValues(model)
    pmax = core.csmGetParameterMaximumValues(model)

    try:
        core.csmUpdateModel(model)
        for i in range(pc):
            pid = pids[i].decode("utf-8", errors="ignore")
            for tag, val in (("min", pmin[i]), ("max", pmax[i])):
                for j in range(pc):
                    pv[j] = pdef[j]
                pv[i] = val
                try:
                    core.csmUpdateModel(model)
                except OSError as e:
                    raise RuntimeError(
                        f"Live2DCubismCore CRASH on param[{i}] {pid}={tag} ({val}): {e}. "
                        f"(Likely caused by keyframed channels.draw_order in Auto_Vtb!)"
                    ) from e
        for tag, arr in (("ALL_MIN", pmin), ("ALL_MAX", pmax)):
            for j in range(pc):
                pv[j] = arr[j]
            try:
                core.csmUpdateModel(model)
            except OSError as e:
                raise RuntimeError(f"Live2DCubismCore CRASH on {tag}: {e}") from e
    finally:
        corrupted = sum(1 for i in range(msz + moff, len(mbuf)) if mbuf[i] != 0xAB)
        if corrupted > 0:
            raise RuntimeError(f"Live2DCubismCore heap canary corrupted ({corrupted}/{guard} bytes)!")

    print(f"  CubismCore native sweep PASS: {pc} params (min/max + ALL_MIN/ALL_MAX, 0 canary corruption)")


def main():
    p = argparse.ArgumentParser(description="Rename Cubism 5 model files and rewrite internal JSON references.")
    p.add_argument("--model-dir", required=True, help="Directory containing exported *.model3.json and assets.")
    p.add_argument("--name", required=True, help="Target clean model name (ASCII/alphanumeric recommended, e.g. Lanora).")
    p.add_argument("--cubism-core-dll", default="", help="Optional path to Live2DCubismCore.dll for native crash sweep.")
    p.add_argument("--skip-cubism-core", action="store_true", help="Skip Live2DCubismCore.dll native crash sweep.")
    args = p.parse_args()

    root = osp.abspath(args.model_dir)
    new_name = args.name.strip()
    if not osp.isdir(root):
        raise FileNotFoundError(f"Model directory not found: {root}")

    model3_candidates = sorted(glob.glob(osp.join(root, "*.model3.json")))
    if len(model3_candidates) != 1:
        raise RuntimeError(f"Expected exactly 1 *.model3.json in {root}, found: {model3_candidates}")

    old_model3 = osp.basename(model3_candidates[0])
    old_name = old_model3[: -len(".model3.json")]
    old_prefix = f"{old_name}."
    new_prefix = f"{new_name}."

    if old_name != new_name:
        entries = sorted(os.listdir(root))
        renamed = 0
        for entry in entries:
            if entry.startswith(old_prefix):
                src = osp.join(root, entry)
                dst_name = new_prefix + entry[len(old_prefix) :]
                dst = osp.join(root, dst_name)
                if osp.exists(dst):
                    raise FileExistsError(f"Destination already exists: {dst}")
                os.rename(src, dst)
                print(f"  {entry} -> {dst_name}")
                renamed += 1
        print(f"Renamed {renamed} entries from '{old_name}.*' to '{new_name}.*'.")
    else:
        print(f"Model already named '{new_name}', running validation only.")

    # Rewrite FileReferences in <new_name>.model3.json
    model3_path = osp.join(root, f"{new_name}.model3.json")
    with open(model3_path, "r", encoding="utf-8") as f:
        m3 = json.load(f)

    def swap(val: str) -> str:
        return val.replace(old_prefix, new_prefix) if old_name != new_name else val

    fr = m3["FileReferences"]
    fr["Moc"] = swap(fr["Moc"])
    fr["Textures"] = [swap(t) for t in fr["Textures"]]
    if "Physics" in fr:
        fr["Physics"] = swap(fr["Physics"])
    if "DisplayInfo" in fr:
        fr["DisplayInfo"] = swap(fr["DisplayInfo"])
    for expr in fr.get("Expressions", []):
        expr["File"] = swap(expr["File"])
    for _, items in fr.get("Motions", {}).items():
        for item in items:
            item["File"] = swap(item["File"])

    with open(model3_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(m3, f, ensure_ascii=False, indent="\t")

    # Update optional <new_name>.psd2live.json
    p2l_path = osp.join(root, f"{new_name}.psd2live.json")
    if osp.isfile(p2l_path):
        with open(p2l_path, "r", encoding="utf-8") as f:
            p2l = json.load(f)
        p2l["model"] = new_name
        with open(p2l_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(p2l, f, ensure_ascii=False, indent=2)

    # Full validation
    print("\n--- Validation ---")
    json_files = sorted(glob.glob(osp.join(root, "*.json")))
    for jf in json_files:
        with open(jf, "r", encoding="utf-8") as f:
            raw = f.read()
        if old_name != new_name and old_prefix in raw:
            raise AssertionError(f"Leftover old prefix '{old_prefix}' in {jf}")
        json.loads(raw)
    print(f"OK: {len(json_files)} JSON files parsed cleanly with 0 leftover references.")

    refs = [fr["Moc"]] + list(fr["Textures"])
    for key in ("Physics", "DisplayInfo"):
        if key in fr:
            refs.append(fr[key])
    refs += [e["File"] for e in fr.get("Expressions", [])]
    for _, items in fr.get("Motions", {}).items():
        refs += [it["File"] for it in items]

    for rel in refs:
        full = osp.join(root, rel.replace("/", os.sep))
        if not osp.isfile(full) or osp.getsize(full) == 0:
            raise AssertionError(f"Missing or empty referenced file: {full}")
        print(f"  OK [{osp.getsize(full):>10,} bytes] {rel}")

    for tex_rel in fr["Textures"]:
        tex_full = osp.join(root, tex_rel.replace("/", os.sep))
        im = Image.open(tex_full)
        print(f"  Atlas verified: {tex_rel} {im.size} {im.mode}")

    if not args.skip_cubism_core:
        moc_full = osp.join(root, fr["Moc"].replace("/", os.sep))
        dll_path = _find_cubism_core_dll(args.cubism_core_dll)
        if dll_path:
            verify_moc3_cubism_core(moc_full, dll_path)
        else:
            print("  [WARN] Live2DCubismCore.dll not found; skipping native crash sweep.")

    print(f"\nModel '{new_name}' is ready at: {root}")


if __name__ == "__main__":
    main()
