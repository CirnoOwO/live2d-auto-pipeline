#!/usr/bin/env python3
"""Phase 4 Automation Bridge for Auto_Vtb (Headless CLI + Automated GUI/MCP + Standard Rig Polish).

Subcommands:
  headless-export   Zero-GUI official Auto_Vtb CLI export (PSD -> Cubism 5 moc3/cmo3/4096 atlas)
  launch            Launch Auto_Vtb.exe in background and wait for psd2live MCP on port 23871
  open-psd          Launch/focus Auto_Vtb, trigger Ctrl+Shift+O, open PSD, wait until loaded
  export-gui        Focus Auto_Vtb, trigger Ctrl+Shift+G, export to target folder, wait until done
  polish            Run standard Phase 4 MCP rig polish (chest-only bust isolation, skirt curve,
                    mouth lip opacity, multi-pose QA sheets, 1024x1024 transparent bust render)
  render-bust-psd   Render a 1024x1024 transparent bust portrait directly from a 3x HD PSD (no GUI)
"""

import argparse
import base64
import ctypes
import ctypes.wintypes as wt
import glob
import io
import json
import math
import os
import os.path as osp
import shutil
import subprocess
import sys
import time
import numpy as np
from PIL import Image, ImageDraw

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from psd2live_mcp_client import Psd2LiveMCP, is_port_open

AUTO_VTB_DIR = os.environ.get("AUTO_VTB_DIR", r"E:\live2d\Auto_Vtb_2.4_beta")
AUTO_VTB_EXE = osp.join(AUTO_VTB_DIR, "Auto_Vtb.exe")
AUTO_VTB_APP_DIR = osp.join(AUTO_VTB_DIR, "app")


# ---------------------------------------------------------------------------
# 1. Official Zero-GUI Headless CLI Export (via Java 21 + Auto_Vtb app jars)
# ---------------------------------------------------------------------------
def find_java_exe() -> str:
    bundled = osp.join(AUTO_VTB_DIR, "runtime", "bin", "java.exe")
    if osp.isfile(bundled):
        return bundled
    found = shutil.which("java")
    if found:
        return found
    raise FileNotFoundError("java.exe not found in PATH or Auto_Vtb runtime.")


def run_headless_export(
    input_psd: str,
    output_dir: str,
    atlas: int = 4096,
    head_strength: float = 1.0,
    body_strength: float = 1.0,
    mesh_spacing: int | None = None,
    no_cmo3: bool = False,
    no_motions: bool = False,
    no_expressions: bool = False,
    no_physics: bool = False,
):
    input_psd = osp.abspath(input_psd)
    output_dir = osp.abspath(output_dir)
    if not osp.isfile(input_psd):
        raise FileNotFoundError(f"Input PSD not found: {input_psd}")
    os.makedirs(output_dir, exist_ok=True)

    java_exe = find_java_exe()
    cmd = [
        java_exe,
        "-Xmx8g",
        "-Dfile.encoding=UTF-8",
        f"-Dskiko.library.path={AUTO_VTB_APP_DIR}",
        "-cp",
        osp.join(AUTO_VTB_APP_DIR, "*"),
        "io.github.psd2live.MainKt",
        "--input",
        input_psd,
        "--output",
        output_dir,
        "--atlas",
        str(atlas),
        "--head-strength",
        str(head_strength),
        "--body-strength",
        str(body_strength),
    ]
    if mesh_spacing is not None:
        cmd += ["--mesh-spacing", str(mesh_spacing)]
    if no_cmo3:
        cmd.append("--no-cmo3")
    if no_motions:
        cmd.append("--no-motions")
    if no_expressions:
        cmd.append("--no-expressions")
    if no_physics:
        cmd.append("--no-physics")

    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    elapsed = round(time.time() - t0, 2)

    exported = sorted(
        [
            osp.relpath(p, output_dir).replace("\\", "/")
            for p in glob.glob(osp.join(output_dir, "**", "*"), recursive=True)
            if osp.isfile(p)
        ]
    )
    model3_files = [f for f in exported if f.endswith(".model3.json")]
    moc3_files = [f for f in exported if f.endswith(".moc3")]

    result = {
        "ok": proc.returncode == 0 and len(model3_files) >= 1 and len(moc3_files) >= 1,
        "returncode": proc.returncode,
        "elapsed_seconds": elapsed,
        "input_psd": input_psd,
        "output_dir": output_dir,
        "exported_count": len(exported),
        "exported_files": exported,
        "stderr_tail": proc.stderr[-1000:] if proc.stderr else "",
    }
    if not result["ok"]:
        result["stdout_tail"] = proc.stdout[-1500:] if proc.stdout else ""
    return result


# ---------------------------------------------------------------------------
# 2. Launch Auto_Vtb GUI & Wait for psd2live MCP
# ---------------------------------------------------------------------------
def launch_auto_vtb(wait_timeout: int = 45, port: int = 23871) -> dict:
    already_running = is_port_open("127.0.0.1", port)
    if not already_running:
        if not osp.isfile(AUTO_VTB_EXE):
            raise FileNotFoundError(f"Auto_Vtb.exe not found: {AUTO_VTB_EXE}")
        creation_flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([AUTO_VTB_EXE], cwd=AUTO_VTB_DIR, creationflags=creation_flags)

    deadline = time.time() + wait_timeout
    last_err = ""
    while time.time() < deadline:
        if is_port_open("127.0.0.1", port):
            try:
                mcp = Psd2LiveMCP(timeout=15)
                state = mcp.call("project_get_state")
                return {
                    "ok": True,
                    "already_running": already_running,
                    "port": port,
                    "state": state,
                }
            except Exception as e:
                last_err = str(e)
        time.sleep(1.0)
    return {"ok": False, "error": f"Timed out waiting for Auto_Vtb MCP on port {port}: {last_err}"}


# ---------------------------------------------------------------------------
# 3. Interactive Desktop Win32 Helpers (used when running in user desktop session)
# ---------------------------------------------------------------------------
def _find_auto_vtb_hwnd():
    u = ctypes.windll.user32
    u.IsWindowVisible.argtypes = [wt.HWND]
    u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetWindowTextLengthW.argtypes = [wt.HWND]
    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    u.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]

    found = []

    def cb(hwnd, _):
        if u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            if n > 0:
                buf = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, buf, n + 1)
                if "Auto_Vtb" in buf.value or "PSD2Live" in buf.value:
                    found.append((hwnd, buf.value))
        return True

    u.EnumWindows(WNDENUMPROC(cb), 0)
    return found[0] if found else (None, "")


def _run_ps_uia(script: str, timeout: int = 45) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-STA", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def open_psd_in_gui(psd_path: str, wait_timeout: int = 90) -> dict:
    psd_path = osp.abspath(psd_path)
    if not osp.isfile(psd_path):
        raise FileNotFoundError(f"PSD not found: {psd_path}")

    launch_res = launch_auto_vtb()
    if not launch_res.get("ok"):
        return launch_res

    hwnd, title = _find_auto_vtb_hwnd()
    if not hwnd:
        return {
            "ok": False,
            "error": (
                "Auto_Vtb MCP is active, but the current process runs in an isolated non-interactive "
                "Windows desktop station (EnumWindows sees 0 desktop windows). "
                "Use `headless-export` for 100% zero-GUI automation, or call this tool from the "
                "registered `live2d-pipeline` MCP server running in the user desktop session."
            ),
        }

    mcp = Psd2LiveMCP()
    before_state = mcp.call("project_get_state")
    before_rev = before_state.get("revisionId")

    # Use STA PowerShell + SendKeys + Windows Clipboard for exact Unicode path entry into FileDialog
    escaped_path = psd_path.replace("'", "''")
    ps = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32Focus {{
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}}
"@
$hwnd = [IntPtr]{int(hwnd)}
[Win32Focus]::ShowWindow($hwnd, 9) | Out-Null
[Win32Focus]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Milliseconds 350
[System.Windows.Forms.Clipboard]::SetText('{escaped_path}')
[System.Windows.Forms.SendKeys]::SendWait('^+o')
Start-Sleep -Milliseconds 1200
[System.Windows.Forms.SendKeys]::SendWait('^v')
Start-Sleep -Milliseconds 250
[System.Windows.Forms.SendKeys]::SendWait('{{ENTER}}')
Write-Output 'SENT_OPEN_PSD'
"""
    rc, out, err = _run_ps_uia(ps, timeout=30)
    if rc != 0:
        return {"ok": False, "error": f"UI automation failed: {err or out}"}

    # Poll psd2live MCP until new PSD is loaded and auto-rigging finishes (busy == False)
    target_name = osp.basename(psd_path)
    deadline = time.time() + wait_timeout
    saw_change = False
    while time.time() < deadline:
        time.sleep(1.5)
        try:
            st = mcp.call("project_get_state")
        except Exception:
            continue
        if st.get("revisionId") != before_rev or st.get("inputName") == target_name:
            saw_change = True
        if saw_change and st.get("loaded") and not st.get("busy"):
            return {"ok": True, "state": st}
    return {"ok": False, "error": f"Timed out waiting for '{target_name}' to finish loading in Auto_Vtb."}


def export_model_in_gui(output_dir: str, wait_timeout: int = 120) -> dict:
    output_dir = osp.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    if not is_port_open("127.0.0.1", 23871):
        return {"ok": False, "error": "Auto_Vtb is not running (port 23871 closed)."}

    hwnd, title = _find_auto_vtb_hwnd()
    if not hwnd:
        return {
            "ok": False,
            "error": (
                "Cannot focus Auto_Vtb window from an isolated non-interactive desktop station. "
                "Use `headless-export` for zero-GUI export or invoke via the desktop-session MCP server."
            ),
        }

    mcp = Psd2LiveMCP()
    t_start = time.time()
    escaped_dir = output_dir.replace("'", "''")
    ps = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32Focus2 {{
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}}
"@
$hwnd = [IntPtr]{int(hwnd)}
[Win32Focus2]::ShowWindow($hwnd, 9) | Out-Null
[Win32Focus2]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Milliseconds 350
[System.Windows.Forms.Clipboard]::SetText('{escaped_dir}')
[System.Windows.Forms.SendKeys]::SendWait('^+g')
Start-Sleep -Milliseconds 1500
# Focus folder Edit box in Windows FolderBrowserDialog (Alt+F or direct Edit in modern dialog)
[System.Windows.Forms.SendKeys]::SendWait('^v')
Start-Sleep -Milliseconds 300
[System.Windows.Forms.SendKeys]::SendWait('{{ENTER}}')
Start-Sleep -Milliseconds 350
[System.Windows.Forms.SendKeys]::SendWait('{{ENTER}}')
Write-Output 'SENT_EXPORT_TO'
"""
    rc, out, err = _run_ps_uia(ps, timeout=30)
    if rc != 0:
        return {"ok": False, "error": f"UI automation failed: {err or out}"}

    deadline = time.time() + wait_timeout
    while time.time() < deadline:
        time.sleep(1.5)
        model3s = glob.glob(osp.join(output_dir, "*.model3.json"))
        moc3s = glob.glob(osp.join(output_dir, "*.moc3"))
        if model3s and moc3s and osp.getmtime(model3s[0]) >= t_start - 2:
            try:
                st = mcp.call("project_get_state")
                if not st.get("busy"):
                    return {"ok": True, "output_dir": output_dir, "model3": model3s[0], "state": st}
            except Exception:
                return {"ok": True, "output_dir": output_dir, "model3": model3s[0]}
    return {"ok": False, "error": f"Timed out waiting for Cubism export in {output_dir}."}


def save_project_in_gui(project_file: str, wait_timeout: int = 90) -> dict:
    """Focus Auto_Vtb GUI and trigger Ctrl+Shift+S (Save Project As) to save portable .psd2live."""
    project_file = osp.abspath(project_file)
    if not project_file.lower().endswith(".psd2live"):
        project_file += ".psd2live"
    os.makedirs(osp.dirname(project_file), exist_ok=True)

    if not is_port_open("127.0.0.1", 23871):
        return {"ok": False, "error": "Auto_Vtb is not running (port 23871 closed)."}

    hwnd, _ = _find_auto_vtb_hwnd()
    if not hwnd:
        return {
            "ok": False,
            "error": (
                "Cannot focus Auto_Vtb window from an isolated non-interactive desktop station. "
                "Call via desktop-session MCP or save manually with Ctrl+Shift+S."
            ),
        }

    t_start = time.time()
    escaped_file = project_file.replace("'", "''")
    ps = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32FocusSave {{
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}}
"@
$hwnd = [IntPtr]{int(hwnd)}
[Win32FocusSave]::ShowWindow($hwnd, 9) | Out-Null
[Win32FocusSave]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Milliseconds 350
[System.Windows.Forms.Clipboard]::SetText('{escaped_file}')
[System.Windows.Forms.SendKeys]::SendWait('^+s')
Start-Sleep -Milliseconds 1300
[System.Windows.Forms.SendKeys]::SendWait('^v')
Start-Sleep -Milliseconds 250
[System.Windows.Forms.SendKeys]::SendWait('{{ENTER}}')
Write-Output 'SENT_SAVE_PROJECT'
"""
    rc, out, err = _run_ps_uia(ps, timeout=30)
    if rc != 0:
        return {"ok": False, "error": f"UI automation failed: {err or out}"}

    deadline = time.time() + wait_timeout
    while time.time() < deadline:
        time.sleep(1.5)
        if osp.isfile(project_file) and osp.getsize(project_file) > 0 and osp.getmtime(project_file) >= t_start - 2:
            return {"ok": True, "project_file": project_file, "size_bytes": osp.getsize(project_file)}
    return {"ok": False, "error": f"Timed out waiting for .psd2live save at {project_file}."}


def archive_project_files(
    project_dir: str,
    model_name: str,
    hd_psd: str,
    model_dir: str,
    layers_dir: str = "",
    repair_script: str = "",
    psd2live_file: str = "",
) -> dict:
    """Preserve all editable source & rig project files in a clean dedicated project/ archive."""
    project_dir = osp.abspath(project_dir)
    os.makedirs(project_dir, exist_ok=True)
    saved = []

    def copy_item(src: str, dst_name: str, kind: str):
        if src and osp.isfile(src):
            dst = osp.join(project_dir, dst_name)
            if osp.abspath(src) != osp.abspath(dst):
                shutil.copy2(src, dst)
            saved.append({"kind": kind, "path": dst, "size_bytes": osp.getsize(dst)})
            return dst
        return None

    # 1. Repaired 3x HD Layered PSD (Photoshop / CSP / Auto_Vtb re-import source)
    if not hd_psd or not osp.isfile(hd_psd):
        raise FileNotFoundError(f"Repaired 3x HD PSD not found: {hd_psd}")
    copy_item(hd_psd, f"{model_name}_3x_HD.psd", "hd_psd")

    # 2. Cubism Editor editable project (.cmo3) & rig metadata (.psd2live.json)
    cmo3_src = osp.join(model_dir, f"{model_name}.cmo3")
    if not osp.isfile(cmo3_src):
        cands = glob.glob(osp.join(model_dir, "*.cmo3"))
        cmo3_src = cands[0] if cands else ""
    copy_item(cmo3_src, f"{model_name}.cmo3", "cubism_cmo3")

    p2l_json_src = osp.join(model_dir, f"{model_name}.psd2live.json")
    if not osp.isfile(p2l_json_src):
        cands = glob.glob(osp.join(model_dir, "*.psd2live.json"))
        p2l_json_src = cands[0] if cands else ""
    copy_item(p2l_json_src, f"{model_name}.psd2live.json", "psd2live_metadata")

    # 3. Optional Auto_Vtb portable workspace (.psd2live)
    if psd2live_file and osp.isfile(psd2live_file):
        copy_item(psd2live_file, f"{model_name}.psd2live", "auto_vtb_project")

    # 4. Optional Phase 3 reproducible repair script
    if repair_script and osp.isfile(repair_script):
        copy_item(repair_script, f"repair_{model_name}_3x.py", "repair_script")

    # 5. Repaired 3x individual PNG layers (for quick single-layer touchups)
    if layers_dir and osp.isdir(layers_dir):
        dst_layers = osp.join(project_dir, "layers_3x_repaired")
        if osp.abspath(layers_dir) != osp.abspath(dst_layers):
            if osp.exists(dst_layers):
                shutil.rmtree(dst_layers)
            shutil.copytree(layers_dir, dst_layers)
        png_count = len(glob.glob(osp.join(dst_layers, "*.png")))
        saved.append({"kind": "layers_3x_repaired", "path": dst_layers, "png_count": png_count})

    manifest = {
        "model_name": model_name,
        "archived_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "project_dir": project_dir,
        "runtime_model_dir": osp.abspath(model_dir),
        "artifacts": saved,
    }
    manifest_path = osp.join(project_dir, "PROJECT_MANIFEST.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    return {"ok": True, "manifest_path": manifest_path, "manifest": manifest}


# ---------------------------------------------------------------------------
# 4. Automated Standard Phase 4 Rig Polish via psd2live MCP
# ---------------------------------------------------------------------------
def _get_all_warp_points(mcp: Psd2LiveMCP, oid: str, space: str = "local"):
    pts = []
    offset = 0
    while True:
        res = mcp.call("rig_inspect", {
            "target": {"kind": "warp", "id": oid},
            "coordinate": {},
            "detail": "points",
            "space": space,
            "offset": offset,
            "limit": 256,
        })
        batch = res.get("points", [])
        pts.extend([(p[1], p[2]) for p in batch])
        total = res.get("pointCount", len(pts))
        if len(pts) >= total or not batch:
            return pts, res["rows"], res["columns"]
        offset += len(batch)


def run_standard_rig_polish(
    qa_out_dir: str,
    chest_box: list[float] | None = None,
    bust_amp_x: float = 11.0,
    bust_amp_y: float = 13.0,
    polish_bust: bool = True,
    polish_skirt: bool = True,
    polish_mouth_lips: bool = True,
    render_bust_out: str = "",
) -> dict:
    os.makedirs(qa_out_dir, exist_ok=True)
    mcp = Psd2LiveMCP()
    head = mcp.get_head()
    report = {"start_head": head, "steps": []}

    objs = mcp.call("rig_list_objects").get("objects", [])
    obj_ids = {o["id"] for o in objs}

    # A. Chest-only bust bounce isolation (DeformBustChest under DeformBodyZBreath)
    if polish_bust and "ArtMeshTopwear" in obj_ids and "DeformBust" in obj_ids and "DeformBodyZBreath" in obj_ids:
        if "DeformBustChest" not in obj_ids:
            r = mcp.call("warp_create", {
                "id": "DeformBustChest",
                "name": "胸部局部晃动",
                "parent_id": "DeformBust",
                "mesh_ids": ["ArtMeshTopwear"],
                "rows": 16,
                "columns": 24,
                "expected_history_head_node_id": head,
            })
            head = mcp.next_head(r)
            r = mcp.call("object_edit", {
                "expected_history_head_node_id": head,
                "edits": [{
                    "action": "move",
                    "kind": "warp",
                    "id": "DeformBustChest",
                    "parent_id": "DeformBodyZBreath",
                    "space": "local",
                }],
            })
            head = mcp.next_head(r)
            for pid in ("ParamBust", "ParamBustX"):
                try:
                    r = mcp.call("keyform_delete", {
                        "target": {"kind": "warp", "id": "DeformBust"},
                        "parameter_id": pid,
                        "expected_history_head_node_id": head,
                    })
                    head = mcp.next_head(r)
                except Exception:
                    pass

        loc_pts, nr, nc = _get_all_warp_points(mcp, "DeformBustChest", "local")
        can_pts, _, _ = _get_all_warp_points(mcp, "DeformBustChest", "canvas")
        lx0, lx1 = min(x for x, _ in loc_pts), max(x for x, _ in loc_pts)
        ly0, ly1 = min(y for _, y in loc_pts), max(y for _, y in loc_pts)
        cx0, cx1 = min(x for x, _ in can_pts), max(x for x, _ in can_pts)
        cy0, cy1 = min(y for _, y in can_pts), max(y for _, y in can_pts)
        sx = (lx1 - lx0) / max(cx1 - cx0, 1.0)
        sy = (ly1 - ly0) / max(cy1 - cy0, 1.0)

        # Auto-estimate inner chest box on 3840x3840 if not provided
        if chest_box and len(chest_box) == 4:
            bx0, by0, bx1, by1 = [float(v) for v in chest_box]
        else:
            # Default centered upper-torso inner chest region on 3840x3840
            bx0, by0, bx1, by1 = 1720.0, 1250.0, 2100.0, 1490.0

        def bweight(cx, cy):
            if cx <= bx0 or cx >= bx1 or cy <= by0 or cy >= by1:
                return 0.0
            u = (cx - bx0) / (bx1 - bx0)
            v = (cy - by0) / (by1 - by0)
            return (math.sin(math.pi * u) ** 2) * (math.sin(math.pi * v) ** 2)

        for pb in (-1.0, 0.0, 1.0):
            for pbx in (-1.0, 0.0, 1.0):
                flat = []
                for (lx, ly), (cx, cy) in zip(loc_pts, can_pts):
                    w = bweight(cx, cy)
                    flat.append(lx + pbx * bust_amp_x * w * sx)
                    flat.append(ly + pb * bust_amp_y * w * sy)
                r = mcp.call("keyform_set", {
                    "target": {"kind": "warp", "id": "DeformBustChest"},
                    "coordinate": {"ParamBust": pb, "ParamBustX": pbx},
                    "geometry": {"control_points": flat},
                    "expected_history_head_node_id": head,
                })
                head = mcp.next_head(r)

        r = mcp.call("history_checkpoint", {"summary": "Auto_BustChestIsolation", "expected_history_head_node_id": head})
        head = mcp.next_head(r)
        report["steps"].append({"step": "bust_isolation", "chest_box": [bx0, by0, bx1, by1], "head": head})

    # B. Smooth monotonic skirt physics (pins belt/waist rows 0..1)
    if polish_skirt and "DeformSkirtPhysics" in obj_ids:
        s_loc, snr, snc = _get_all_warp_points(mcp, "DeformSkirtPhysics", "local")
        s_can, _, _ = _get_all_warp_points(mcp, "DeformSkirtPhysics", "canvas")
        slx0, slx1 = min(x for x, _ in s_loc), max(x for x, _ in s_loc)
        sly0, sly1 = min(y for _, y in s_loc), max(y for _, y in s_loc)
        scx0, scx1 = min(x for x, _ in s_can), max(x for x, _ in s_can)
        scy0, scy1 = min(y for _, y in s_can), max(y for _, y in s_can)
        ssx = (slx1 - slx0) / max(scx1 - scx0, 1.0)
        ssy = (sly1 - sly0) / max(scy1 - scy0, 1.0)
        w_cols = snc + 1
        for sw in (-1.0, 0.0, 1.0):
            for swy in (-1.0, 0.0, 1.0):
                flat = []
                for idx, (lx, ly) in enumerate(s_loc):
                    r_idx = idx // w_cols
                    t = max(0.0, (r_idx - 1) / max(snr - 1, 1))
                    dx_px = sw * 120.0 * (t ** 1.25)
                    dy_px = -abs(sw) * abs(dx_px) * 0.06 + swy * 22.0 * (t ** 1.2)
                    flat.append(lx + dx_px * ssx)
                    flat.append(ly + dy_px * ssy)
                r = mcp.call("keyform_set", {
                    "target": {"kind": "warp", "id": "DeformSkirtPhysics"},
                    "coordinate": {"ParamSkirtSwing": sw, "ParamSkirtSwingY": swy},
                    "geometry": {"control_points": flat},
                    "expected_history_head_node_id": head,
                })
                head = mcp.next_head(r)
        r = mcp.call("history_checkpoint", {"summary": "Auto_SkirtPhysicsPolish", "expected_history_head_node_id": head})
        head = mcp.next_head(r)
        report["steps"].append({"step": "skirt_physics", "head": head})

    # C. Delicate mouth lip opacity
    if polish_mouth_lips and "ArtMeshMouth_lip_0" in obj_ids and "ArtMeshMouth_lip_1" in obj_ids:
        for open_y, op0, op1 in [(0.0, 0.85, 0.0), (0.25, 0.68, 0.10), (0.5, 0.55, 0.16), (1.0, 0.42, 0.22)]:
            r = mcp.call("keyform_set", {
                "target": {"kind": "mesh", "id": "ArtMeshMouth_lip_0"},
                "coordinate": {"ParamMouthOpenY": open_y},
                "channels": {"opacity": op0},
                "expected_history_head_node_id": head,
            })
            head = mcp.next_head(r)
            r = mcp.call("keyform_set", {
                "target": {"kind": "mesh", "id": "ArtMeshMouth_lip_1"},
                "coordinate": {"ParamMouthOpenY": open_y},
                "channels": {"opacity": op1},
                "expected_history_head_node_id": head,
            })
            head = mcp.next_head(r)
        r = mcp.call("history_checkpoint", {"summary": "Auto_MouthLipOpacity", "expected_history_head_node_id": head})
        head = mcp.next_head(r)
        report["steps"].append({"step": "mouth_lip_opacity", "head": head})

    # D. Optional 1024x1024 bust render for VTS icon
    if render_bust_out:
        vp = {"mode": "canvas_rect", "left": 1040, "top": 0, "width": 1760, "height": 1760}
        res = mcp.call("view_render_model", {
            "viewport": vp,
            "parameters": {
                "ParamAngleZ": 3.5,
                "ParamAngleX": -3.5,
                "ParamAngleY": 2.0,
                "ParamMouthForm": 0.8,
                "ParamMouthOpenY": 0.14,
            },
            "target_long_edge": 1024,
            "background": "transparent",
        })
        for it in (res if isinstance(res, list) else [res]):
            if isinstance(it, dict) and it.get("type") == "image":
                im = Image.open(io.BytesIO(base64.b64decode(it["data"]))).convert("RGBA")
                os.makedirs(osp.dirname(osp.abspath(render_bust_out)), exist_ok=True)
                im.save(render_bust_out)
                report["bust_render_png"] = render_bust_out
                break

    report["final_head"] = head
    report["ok"] = True
    return report


# ---------------------------------------------------------------------------
# 5. Headless 1024x1024 Transparent Bust Render directly from 3x HD PSD
# ---------------------------------------------------------------------------
def render_bust_from_psd(psd_path: str, output_png: str, size: int = 1024) -> dict:
    from psd_tools import PSDImage

    psd = PSDImage.open(psd_path)
    W, H = psd.size
    comp = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # Collect eyewhite masks so irides clip cleanly just like Live2D
    ew_masks = {}
    layers = [l for l in psd if not l.is_group() and l.visible]
    for lyr in layers:
        if lyr.name in ("eyewhite-r", "eyewhite-l"):
            full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            pil = lyr.topil()
            if pil:
                full.paste(pil.convert("RGBA"), (lyr.left, lyr.top))
                ew_masks[lyr.name] = np.array(full)[:, :, 3].astype(np.float32) / 255.0

    for lyr in layers:
        pil = lyr.topil()
        if pil is None:
            continue
        pil = pil.convert("RGBA")
        if lyr.name in ("irides-r", "irides-l"):
            ew_key = "eyewhite-r" if lyr.name == "irides-r" else "eyewhite-l"
            if ew_key in ew_masks:
                full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                full.paste(pil, (lyr.left, lyr.top))
                arr = np.array(full)
                arr[:, :, 3] = np.round(arr[:, :, 3].astype(np.float32) * ew_masks[ew_key]).astype(np.uint8)
                comp.alpha_composite(Image.fromarray(arr, "RGBA"))
                continue
        comp.alpha_composite(pil, (lyr.left, lyr.top))

    # Auto-frame upper bust (top of character crown/hat down to ~44% of character height)
    arr = np.array(comp)
    ys, xs = np.where(arr[:, :, 3] > 20)
    if len(xs) == 0:
        raise RuntimeError("PSD composite is completely empty.")
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    char_h = y1 - y0
    crop_h = int(round(char_h * 0.46))
    top = max(0, y0 - int(crop_h * 0.04))
    cx = (x0 + x1) // 2
    left = max(0, min(W - crop_h, cx - crop_h // 2))
    bust = comp.crop((left, top, left + crop_h, top + crop_h)).resize((size, size), Image.Resampling.LANCZOS)
    os.makedirs(osp.dirname(osp.abspath(output_png)), exist_ok=True)
    bust.save(output_png)
    return {"ok": True, "output_png": output_png, "crop_rect": [left, top, crop_h, crop_h], "size": [size, size]}


def main():
    p = argparse.ArgumentParser(description="Auto_Vtb CLI + MCP Automation Bridge.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_hl = sub.add_parser("headless-export", help="Official zero-GUI Auto_Vtb CLI export.")
    p_hl.add_argument("--input-psd", required=True)
    p_hl.add_argument("--output-dir", required=True)
    p_hl.add_argument("--atlas", type=int, default=4096)
    p_hl.add_argument("--head-strength", type=float, default=1.0)
    p_hl.add_argument("--body-strength", type=float, default=1.0)
    p_hl.add_argument("--mesh-spacing", type=int, default=None)
    p_hl.add_argument("--no-cmo3", action="store_true")

    p_la = sub.add_parser("launch", help="Launch Auto_Vtb.exe and wait for psd2live MCP.")
    p_la.add_argument("--wait-timeout", type=int, default=45)

    p_op = sub.add_parser("open-psd", help="Focus/launch Auto_Vtb and open PSD via Ctrl+Shift+O.")
    p_op.add_argument("--psd", required=True)
    p_op.add_argument("--wait-timeout", type=int, default=90)

    p_ex = sub.add_parser("export-gui", help="Focus Auto_Vtb and export to folder via Ctrl+Shift+G.")
    p_ex.add_argument("--output-dir", required=True)
    p_ex.add_argument("--wait-timeout", type=int, default=120)

    p_po = sub.add_parser("polish", help="Run standard Phase 4 MCP rig polish.")
    p_po.add_argument("--qa-dir", required=True)
    p_po.add_argument("--chest-box", type=float, nargs=4, default=None)
    p_po.add_argument("--render-bust-out", default="")

    p_rb = sub.add_parser("render-bust-psd", help="Render 1024x1024 transparent bust from 3x HD PSD.")
    p_rb.add_argument("--input-psd", required=True)
    p_rb.add_argument("--output-png", required=True)
    p_rb.add_argument("--size", type=int, default=1024)

    p_sp = sub.add_parser("save-project-gui", help="Focus Auto_Vtb and save portable .psd2live via Ctrl+Shift+S.")
    p_sp.add_argument("--project-file", required=True)
    p_sp.add_argument("--wait-timeout", type=int, default=90)

    p_ar = sub.add_parser("archive-project", help="Archive all editable project files (.cmo3, 3x HD PSD, layers, script).")
    p_ar.add_argument("--project-dir", required=True)
    p_ar.add_argument("--model-name", required=True)
    p_ar.add_argument("--hd-psd", required=True)
    p_ar.add_argument("--model-dir", required=True)
    p_ar.add_argument("--layers-dir", default="")
    p_ar.add_argument("--repair-script", default="")
    p_ar.add_argument("--psd2live-file", default="")

    args = p.parse_args()
    if args.cmd == "headless-export":
        res = run_headless_export(
            args.input_psd,
            args.output_dir,
            atlas=args.atlas,
            head_strength=args.head_strength,
            body_strength=args.body_strength,
            mesh_spacing=args.mesh_spacing,
            no_cmo3=args.no_cmo3,
        )
    elif args.cmd == "launch":
        res = launch_auto_vtb(wait_timeout=args.wait_timeout)
    elif args.cmd == "open-psd":
        res = open_psd_in_gui(args.psd, wait_timeout=args.wait_timeout)
    elif args.cmd == "export-gui":
        res = export_model_in_gui(args.output_dir, wait_timeout=args.wait_timeout)
    elif args.cmd == "polish":
        res = run_standard_rig_polish(
            qa_out_dir=args.qa_dir,
            chest_box=args.chest_box,
            render_bust_out=args.render_bust_out,
        )
    elif args.cmd == "render-bust-psd":
        res = render_bust_from_psd(args.input_psd, args.output_png, size=args.size)
    elif args.cmd == "save-project-gui":
        res = save_project_in_gui(args.project_file, wait_timeout=args.wait_timeout)
    elif args.cmd == "archive-project":
        res = archive_project_files(
            project_dir=args.project_dir,
            model_name=args.model_name,
            hd_psd=args.hd_psd,
            model_dir=args.model_dir,
            layers_dir=args.layers_dir,
            repair_script=args.repair_script,
            psd2live_file=args.psd2live_file,
        )
    else:
        raise ValueError(args.cmd)

    print(json.dumps(res, indent=2, ensure_ascii=False))
    sys.exit(0 if res.get("ok") else 1)


if __name__ == "__main__":
    main()
