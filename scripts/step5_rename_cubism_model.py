#!/usr/bin/env python3
"""Phase 5: Rename an exported Auto_Vtb / Cubism 5 Live2D model directory cleanly and validate all references.

Usage:
    E:/live2d/see-through/.venv/Scripts/python.exe step5_rename_cubism_model.py \
        --model-dir "E:/live2d/MyChar/MyChar" \
        --name "MyChar"
"""

import argparse
import glob
import json
import os
import os.path as osp
from PIL import Image


def main():
    p = argparse.ArgumentParser(description="Rename Cubism 5 model files and rewrite internal JSON references.")
    p.add_argument("--model-dir", required=True, help="Directory containing exported *.model3.json and assets.")
    p.add_argument("--name", required=True, help="Target clean model name (ASCII/alphanumeric recommended, e.g. Lanora).")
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

    print(f"\nModel '{new_name}' is ready at: {root}")


if __name__ == "__main__":
    main()
