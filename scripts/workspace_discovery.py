#!/usr/bin/env python3
"""Portable cross-user environment & project workspace discovery for live2d-auto-pipeline.

Auto-discovers:
  - Auto_Vtb installation directory (env -> running process -> relative to skill/cwd -> common drives)
  - see-through repository & CUDA Python venv (env -> relative to skill/cwd -> common drives)
  - User's Live2D Project root directory (env -> cwd -> relative to skill/workspace)
  - VTube Studio Live2DModels directory (env -> Steam libraryfolders.vdf -> common Steam paths)
"""

import glob
import json
import os
import os.path as osp
import re
import string
import subprocess
import sys

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
SKILL_DIR = osp.dirname(SCRIPT_DIR)


def _iter_ancestor_and_cwd_roots() -> list[str]:
    roots = []
    seen = set()

    def add(p: str):
        if not p:
            return
        ap = osp.abspath(p)
        if osp.isdir(ap):
            k = osp.normcase(ap)
            if k not in seen:
                seen.add(k)
                roots.append(ap)

    for env_k in ("LIVE2D_WORKSPACE", "LIVE2D_PROJECT_ROOT"):
        add(os.environ.get(env_k, ""))
    add(os.getcwd())

    # Walk up from skill dir (handles <workspace>/skills/live2d-auto-pipeline or ~/.gemini/antigravity/skills/...)
    cur = SKILL_DIR
    for _ in range(5):
        add(cur)
        parent = osp.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return roots


def _iter_windows_drives() -> list[str]:
    if os.name != "nt":
        return ["/"]
    drives = []
    for letter in string.ascii_uppercase:
        d = f"{letter}:\\"
        if osp.isdir(d):
            drives.append(d)
    return drives


def _running_auto_vtb_dir() -> str:
    if os.name != "nt":
        return ""
    try:
        p = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-Process -Name 'Auto_Vtb' -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Path)",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        exe = (p.stdout or "").strip()
        if exe and osp.isfile(exe):
            return osp.dirname(exe)
    except Exception:
        pass
    return ""


def discover_auto_vtb_dir() -> str:
    """Locate Auto_Vtb installation folder without assuming a fixed drive or username."""
    env_dir = os.environ.get("AUTO_VTB_DIR", "").strip()
    if env_dir and osp.isfile(osp.join(env_dir, "Auto_Vtb.exe")):
        return osp.abspath(env_dir)

    running = _running_auto_vtb_dir()
    if running and osp.isfile(osp.join(running, "Auto_Vtb.exe")):
        return osp.abspath(running)

    patterns = []
    for r in _iter_ancestor_and_cwd_roots():
        patterns.append(osp.join(r, "Auto_Vtb*"))
        patterns.append(osp.join(r, "tools", "Auto_Vtb*"))

    for env_k in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "USERPROFILE"):
        base = os.environ.get(env_k, "")
        if base and osp.isdir(base):
            patterns.append(osp.join(base, "Auto_Vtb*"))
            patterns.append(osp.join(base, "Programs", "Auto_Vtb*"))

    for drv in _iter_windows_drives():
        patterns.append(osp.join(drv, "Auto_Vtb*"))
        patterns.append(osp.join(drv, "live2d", "Auto_Vtb*"))
        patterns.append(osp.join(drv, "Live2D", "Auto_Vtb*"))
        patterns.append(osp.join(drv, "Tools", "Auto_Vtb*"))
        patterns.append(osp.join(drv, "Software", "Auto_Vtb*"))

    found = []
    for pat in patterns:
        for cand in glob.glob(pat):
            if osp.isfile(osp.join(cand, "Auto_Vtb.exe")):
                found.append(osp.abspath(cand))
    if found:
        # Prefer highest version name / most recent
        found = sorted(set(found), reverse=True)
        return found[0]
    return osp.abspath(env_dir) if env_dir else ""


def discover_seethrough_dir() -> str:
    """Locate local see-through repository directory."""
    env_dir = os.environ.get("SEETHROUGH_DIR", "").strip()
    if env_dir and osp.isdir(env_dir):
        return osp.abspath(env_dir)

    cands = []
    for r in _iter_ancestor_and_cwd_roots():
        cands.append(osp.join(r, "see-through"))
        cands.append(osp.join(r, "seethrough"))
    for drv in _iter_windows_drives():
        cands.append(osp.join(drv, "live2d", "see-through"))
        cands.append(osp.join(drv, "Live2D", "see-through"))
        cands.append(osp.join(drv, "see-through"))

    for c in cands:
        if osp.isdir(c) and (osp.isdir(osp.join(c, "src")) or osp.isdir(osp.join(c, "models")) or osp.isdir(osp.join(c, ".venv"))):
            return osp.abspath(c)
    return osp.abspath(env_dir) if env_dir else ""


def discover_python_exe(seethrough_dir: str = "") -> str:
    """Locate the preferred Python interpreter (CUDA venv if available, else current sys.executable)."""
    env_py = os.environ.get("LIVE2D_PYTHON", "").strip()
    if env_py and osp.isfile(env_py):
        return osp.abspath(env_py)
    st_dir = seethrough_dir or discover_seethrough_dir()
    if st_dir:
        for rel in (osp.join(".venv", "Scripts", "python.exe"), osp.join(".venv", "bin", "python")):
            cand = osp.join(st_dir, rel)
            if osp.isfile(cand):
                return osp.abspath(cand)
    return sys.executable


def discover_project_root() -> str:
    """Locate the user's Live2D project folder (containing character folders)."""
    env_root = os.environ.get("LIVE2D_PROJECT_ROOT", "").strip()
    if env_root and osp.isdir(env_root):
        return osp.abspath(env_root)

    for r in _iter_ancestor_and_cwd_roots():
        for name in ("Project", "Projects", "projects", "Models"):
            cand = osp.join(r, name)
            if osp.isdir(cand):
                return osp.abspath(cand)
    return osp.abspath(os.getcwd())


def discover_workspace_root() -> str:
    """Locate the user's top-level Live2D installation/workspace root (e.g. `E:\\live2d`).

    Priority:
      1. `LIVE2D_WORKSPACE` env override
      2. Parent of discovered `Auto_Vtb` dir, `see-through` dir, or `Project` dir
      3. Ancestor of this skill directory (`<root>/skills/live2d-auto-pipeline`)
      4. Current working directory
    """
    env_ws = os.environ.get("LIVE2D_WORKSPACE", "").strip()
    if env_ws and osp.isdir(env_ws):
        return osp.abspath(env_ws)

    auto_vtb = discover_auto_vtb_dir()
    if auto_vtb:
        parent = osp.dirname(osp.abspath(auto_vtb))
        if osp.isdir(parent) and osp.basename(parent).lower() not in ("programs", "local", "roaming"):
            return parent

    st_dir = discover_seethrough_dir()
    if st_dir:
        parent = osp.dirname(osp.abspath(st_dir))
        if osp.isdir(parent):
            return parent

    proj_root = discover_project_root()
    if proj_root and osp.basename(proj_root).lower() in ("project", "projects", "models"):
        return osp.dirname(proj_root)

    return osp.abspath(os.getcwd())


def discover_psd2live_data_dir() -> str:
    """Return `<WORKSPACE_ROOT>\\PSD2Live` (env override `PSD2LIVE_DATA_DIR`) so all PSD2Live
    agent-workspaces, temp staging, and VTS auth tokens stay strictly inside the user's install root."""
    env_d = os.environ.get("PSD2LIVE_DATA_DIR", "").strip()
    if env_d:
        return osp.abspath(env_d)
    return osp.join(discover_workspace_root(), "PSD2Live")


def discover_psd2live_agent_store() -> str:
    """Return `<PSD2LIVE_DATA_DIR>\\agent-workspaces` (override `PSD2LIVE_AGENT_STORE`)."""
    env_s = os.environ.get("PSD2LIVE_AGENT_STORE", "").strip()
    if env_s:
        return osp.abspath(env_s)
    return osp.join(discover_psd2live_data_dir(), "agent-workspaces")


def discover_psd2live_tmp_dir() -> str:
    """Return `<PSD2LIVE_DATA_DIR>\\tmp` for shared Auto_Vtb temp staging inside the install root."""
    return osp.join(discover_psd2live_data_dir(), "tmp")


def discover_vts_token_file() -> str:
    """Return `<PSD2LIVE_DATA_DIR>\\vts_auth_token.txt` so VTS API auth never writes to C:\\Users."""
    return osp.join(discover_psd2live_data_dir(), "vts_auth_token.txt")


def discover_vts_models_dir() -> str:
    """Auto-discover VTube Studio's StreamingAssets/Live2DModels folder from Steam libraries."""
    env_vts = os.environ.get("VTS_MODELS_DIR", "").strip()
    if env_vts and osp.isdir(env_vts):
        return osp.abspath(env_vts)

    steam_roots = []
    for base in (
        os.environ.get("PROGRAMFILES(X86)", ""),
        os.environ.get("PROGRAMFILES", ""),
    ):
        if base:
            steam_roots.append(osp.join(base, "Steam"))
    for drv in _iter_windows_drives():
        steam_roots.append(osp.join(drv, "Steam"))
        steam_roots.append(osp.join(drv, "SteamLibrary"))
        steam_roots.append(osp.join(drv, "Games", "SteamLibrary"))
        steam_roots.append(osp.join(drv, "Game", "SteamLibrary"))

    # Parse libraryfolders.vdf if present to find custom Steam libraries on any drive
    lib_paths = list(steam_roots)
    for sr in steam_roots:
        vdf = osp.join(sr, "steamapps", "libraryfolders.vdf")
        if osp.isfile(vdf):
            try:
                txt = open(vdf, encoding="utf-8", errors="replace").read()
                for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                    p = m.group(1).replace("\\\\", "\\")
                    if osp.isdir(p):
                        lib_paths.append(p)
            except OSError:
                pass

    rel_models = osp.join("steamapps", "common", "VTube Studio", "VTube Studio_Data", "StreamingAssets", "Live2DModels")
    seen = set()
    for lp in lib_paths:
        if not lp:
            continue
        cand = osp.join(lp, rel_models)
        k = osp.normcase(osp.abspath(cand))
        if k in seen:
            continue
        seen.add(k)
        if osp.isdir(cand):
            return osp.abspath(cand)
    return ""


def _check_python_modules(py_exe: str, modules: list[str]) -> dict[str, bool]:
    """Check whether required lightweight Python packages are importable in py_exe."""
    if not py_exe:
        return {m: False for m in modules}
    code = (
        "import importlib.util, json; "
        f"mods = {modules!r}; "
        "print(json.dumps({m: bool(importlib.util.find_spec(m)) for m in mods}))"
    )
    try:
        p = subprocess.run([py_exe, "-c", code], capture_output=True, text=True, timeout=8)
        if p.returncode == 0 and p.stdout.strip():
            return json.loads(p.stdout.strip())
    except Exception:
        pass
    return {m: False for m in modules}


def check_mode_dependencies(mode: str, env: dict) -> dict:
    """Evaluate strictly the local dependencies required for the chosen mode (A/B/C/D).

    Prevents unnecessary installation of heavy local modules (e.g., Mode D requires
    NEITHER local `see-through` NOR local `RealESRGAN`/CUDA PyTorch!).
    """
    m = (mode or "").strip().upper()
    if m.startswith("MODE "):
        m = m[5:].strip()
    if m not in ("A", "B", "C", "D"):
        return {}

    realesrgan_weights = os.environ.get(
        "REALESRGAN_WEIGHTS",
        osp.join(SKILL_DIR, "resources", "RealESRGAN_x4plus_anime_6B.pth"),
    )
    has_auto_vtb = bool(env.get("auto_vtb_exe") and osp.isfile(env["auto_vtb_exe"]))
    has_seethrough = bool(env.get("seethrough_dir") and osp.isdir(env["seethrough_dir"]))
    has_sr_weights = bool(realesrgan_weights and osp.isfile(realesrgan_weights))

    py_exe = env.get("python_exe", sys.executable)
    light_mods = _check_python_modules(py_exe, ["PIL", "numpy", "scipy", "cv2", "psd_tools"])
    missing_py = [k for k, ok in light_mods.items() if not ok]

    missing_required = []
    skipped_modules = []
    install_hints = []

    if not has_auto_vtb:
        missing_required.append("Auto_Vtb")
        install_hints.append("Install Auto_Vtb_beta (2.4 beta) and set AUTO_VTB_DIR if not auto-discovered.")

    if missing_py:
        pkg_map = {"PIL": "pillow", "cv2": "opencv-python", "psd_tools": "psd-tools"}
        pip_pkgs = " ".join(pkg_map.get(k, k) for k in missing_py)
        missing_required.append(f"python_packages({','.join(missing_py)})")
        install_hints.append(f"pip install {pip_pkgs}")

    if m in ("A", "B", "C"):
        if not has_seethrough:
            missing_required.append("see-through")
            install_hints.append("Clone and set up https://github.com/shitagaki-lab/see-through (CUDA venv) and set SEETHROUGH_DIR.")
        if not has_sr_weights:
            missing_required.append("RealESRGAN_x4plus_anime_6B.pth")
            install_hints.append("Download RealESRGAN_x4plus_anime_6B.pth (auto-downloaded on first Mode A/B/C run into resources/).")
    elif m == "D":
        # Mode D uses Nano Banana directly — ZERO local see-through or RealESRGAN/CUDA required!
        skipped_modules = ["see-through (not required for Mode D)", "RealESRGAN / CUDA PyTorch (not required for Mode D; optional opt-in via --use-sr)"]

    return {
        "mode": m,
        "ready": len(missing_required) == 0,
        "required_installed": {
            "auto_vtb": has_auto_vtb,
            "python_lightweight_pkgs": light_mods,
            **({"see_through": has_seethrough, "realesrgan_weights": has_sr_weights} if m in ("A", "B", "C") else {}),
        },
        "skipped_not_needed": skipped_modules,
        "missing_required": missing_required,
        "install_hints": install_hints,
    }


def discover_environment(mode: str = "") -> dict:
    auto_vtb = discover_auto_vtb_dir()
    seethrough = discover_seethrough_dir()
    py_exe = discover_python_exe(seethrough)
    proj_root = discover_project_root()
    ws_root = discover_workspace_root()
    psd2live_data = discover_psd2live_data_dir()
    vts_models = discover_vts_models_dir()
    env = {
        "ok": True,
        "skill_dir": SKILL_DIR,
        "cwd": os.getcwd(),
        "workspace_root": ws_root,
        "auto_vtb_dir": auto_vtb,
        "auto_vtb_exe": osp.join(auto_vtb, "Auto_Vtb.exe") if auto_vtb else "",
        "psd2live_data_dir": psd2live_data,
        "psd2live_agent_store": discover_psd2live_agent_store(),
        "psd2live_tmp_dir": discover_psd2live_tmp_dir(),
        "vts_token_file": discover_vts_token_file(),
        "seethrough_dir": seethrough,
        "python_exe": py_exe,
        "project_root": proj_root,
        "vts_models_dir": vts_models,
    }
    if mode:
        env["mode_readiness"] = check_mode_dependencies(mode, env)
    else:
        env["mode_readiness"] = {m: check_mode_dependencies(m, env) for m in ("A", "B", "C", "D")}
    return env


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Discover local Live2D environment and mode-gated dependency readiness")
    ap.add_argument("--mode", default="", help="Optional mode filter: A, B, C, or D")
    a = ap.parse_args()
    print(json.dumps(discover_environment(mode=a.mode), indent=2, ensure_ascii=False))
