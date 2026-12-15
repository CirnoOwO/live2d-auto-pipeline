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
import re
import shutil
import subprocess
import sys
import time
import numpy as np
from PIL import Image, ImageDraw

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from psd2live_mcp_client import Psd2LiveMCP, is_port_open
from workspace_discovery import (
    discover_auto_vtb_dir,
    discover_project_root,
    discover_psd2live_agent_store,
    discover_psd2live_data_dir,
    discover_psd2live_tmp_dir,
)

AUTO_VTB_DIR = discover_auto_vtb_dir() or os.environ.get("AUTO_VTB_DIR", "")
AUTO_VTB_EXE = osp.join(AUTO_VTB_DIR, "Auto_Vtb.exe") if AUTO_VTB_DIR else ""
AUTO_VTB_APP_DIR = osp.join(AUTO_VTB_DIR, "app") if AUTO_VTB_DIR else ""
PSD2LIVE_DATA_DIR = discover_psd2live_data_dir()
PSD2LIVE_AGENT_STORE = discover_psd2live_agent_store()
PSD2LIVE_TMP_DIR = discover_psd2live_tmp_dir()
AUTO_VTB_FALLBACK_PROJECTS_DIR = (
    osp.join(AUTO_VTB_DIR, "projects") if AUTO_VTB_DIR else osp.join(discover_project_root(), "project")
)
AUTO_VTB_TMP_SUBDIR = ".auto_vtb_tmp"
_TEMP_PREFIXES = ("psd2live-project-", "psd2live-cubism-", "psd2live-export-")


def _detect_host_ram_gb() -> float:
    """Detect total host physical RAM in GiB using stdlib only (Windows / Linux / macOS)."""
    try:
        if os.name == "nt":
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = _MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.ullTotalPhys / (1024.0 ** 3)
        elif osp.isfile("/proc/meminfo"):
            with open("/proc/meminfo", encoding="utf-8", errors="ignore") as f:
                for ln in f:
                    if ln.startswith("MemTotal:"):
                        return int(ln.split()[1]) / (1024.0 ** 2)
        elif sys.platform == "darwin":
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
            return int(out) / (1024.0 ** 3)
    except Exception:
        pass
    return 16.0


def _recommended_xmx_gb(ram_gb: float) -> int:
    if ram_gb >= 31.0:
        return 12
    if ram_gb >= 23.0:
        return 10
    if ram_gb >= 15.0:
        return 8
    if ram_gb >= 11.0:
        return 6
    return 4


def _parse_xmx_mb(line: str) -> int:
    m = re.match(r"^java-options=-Xmx(\d+)([kKmMgG]?)$", line.strip())
    if not m:
        return 0
    val = int(m.group(1))
    unit = m.group(2).lower()
    if unit == "g":
        return val * 1024
    if unit == "m":
        return val
    if unit == "k":
        return max(1, val // 1024)
    return max(1, val // (1024 * 1024))


def ensure_auto_vtb_cfg_workspace(
    auto_vtb_dir: str = "",
    agent_store_dir: str = "",
    tmp_dir: str = "",
    min_xmx_gb: int = 0,
) -> dict:
    """Ensure `<AUTO_VTB_DIR>\\app\\Auto_Vtb.cfg` pins `-Dpsd2live.agent.store` and `-Djava.io.tmpdir`
    inside the user's install root (`<WORKSPACE_ROOT>\\PSD2Live\\`) instead of `C:\\Users\\...\\AppData\\Local`,
    AND enforces a RAM-aware JVM `-Xmx` floor to prevent `Java heap space` OOM crashes (never downgrading a
    higher user-configured `-Xmx`)."""
    av_dir = osp.abspath(auto_vtb_dir or AUTO_VTB_DIR)
    if not av_dir or not osp.isdir(av_dir):
        return {"ok": False, "reason": "auto_vtb_dir_not_found"}
    cfg_path = osp.join(av_dir, "app", "Auto_Vtb.cfg")
    if not osp.isfile(cfg_path):
        return {"ok": False, "reason": "cfg_not_found", "cfg_path": cfg_path}

    store_dir = osp.abspath(agent_store_dir or discover_psd2live_agent_store())
    shared_tmp = osp.abspath(tmp_dir or discover_psd2live_tmp_dir())
    os.makedirs(store_dir, exist_ok=True)
    os.makedirs(shared_tmp, exist_ok=True)

    # Prefer portable $APPDIR-relative paths when PSD2Live lives as a sibling of Auto_Vtb
    ws_parent = osp.dirname(av_dir)
    if osp.normcase(store_dir) == osp.normcase(osp.join(ws_parent, "PSD2Live", "agent-workspaces")):
        store_opt = r"$APPDIR\..\..\PSD2Live\agent-workspaces"
    else:
        store_opt = store_dir
    if osp.normcase(shared_tmp) == osp.normcase(osp.join(ws_parent, "PSD2Live", "tmp")):
        tmp_opt = r"$APPDIR\..\..\PSD2Live\tmp"
    else:
        tmp_opt = shared_tmp

    host_ram_gb = _detect_host_ram_gb()
    target_xmx_gb = int(min_xmx_gb) if min_xmx_gb > 0 else _recommended_xmx_gb(host_ram_gb)
    target_xmx_mb = target_xmx_gb * 1024

    with open(cfg_path, "rb") as f:
        raw = f.read()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    lines = raw.decode("utf-8", errors="replace").splitlines()

    xmx_before = ""
    xmx_after = ""
    xmx_found = False
    filtered = []
    for ln in lines:
        if ln.startswith("java-options=-Dpsd2live.agent.store=") or ln.startswith("java-options=-Djava.io.tmpdir="):
            continue
        cur_mb = _parse_xmx_mb(ln)
        if cur_mb > 0:
            xmx_found = True
            xmx_before = ln.split("=", 1)[1]
            if cur_mb < target_xmx_mb:
                filtered.append(f"java-options=-Xmx{target_xmx_gb}g")
                xmx_after = f"-Xmx{target_xmx_gb}g"
            else:
                filtered.append(ln)
                xmx_after = xmx_before
            continue
        filtered.append(ln)

    new_lines = list(filtered)
    if not xmx_found:
        xmx_after = f"-Xmx{target_xmx_gb}g"
        new_lines.append(f"java-options={xmx_after}")
    new_lines += [
        f"java-options=-Dpsd2live.agent.store={store_opt}",
        f"java-options=-Djava.io.tmpdir={tmp_opt}",
    ]
    updated_text = eol.join(new_lines) + eol
    changed = updated_text.encode("utf-8") != raw
    if changed:
        with open(cfg_path, "wb") as f:
            f.write(updated_text.encode("utf-8"))
    return {
        "ok": True,
        "cfg_path": cfg_path,
        "changed": changed,
        "host_ram_gb": round(host_ram_gb, 1),
        "xmx_before": xmx_before or "(unset)",
        "xmx_after": xmx_after,
        "agent_store": store_dir,
        "agent_store_opt": store_opt,
        "tmp_dir": shared_tmp,
        "tmp_dir_opt": tmp_opt,
    }


# ---------------------------------------------------------------------------
# 0. Unified Per-Model Project Subfolder & Zero-C:-Drive Temp Isolation
# ---------------------------------------------------------------------------
def _is_unsafe_temp_or_agent_path(path: str) -> bool:
    """Return True if path points into C:\\Users\\...\\AppData/Temp or agent internal dirs."""
    if not path:
        return True
    norm = osp.abspath(path).replace("/", "\\").lower()
    sys_temp = osp.abspath(os.environ.get("LOCALAPPDATA", r"C:\Users")).replace("/", "\\").lower()
    if "\\appdata\\local\\temp" in norm or "\\.gemini\\" in norm or "\\temp\\psd2live-" in norm:
        return True
    if norm.startswith(osp.join(sys_temp, "temp")):
        return True
    return False


def resolve_project_dir(project_dir: str = "", source_path: str = "") -> str:
    """Resolve the unified per-model `<CHAR_DIR>\\project` folder on the model's data drive.

    Never resolves into Windows `%TEMP%` or agent internal `.gemini` folders on `C:`.
    """
    cand = ""
    if project_dir:
        p = osp.abspath(project_dir)
        base = osp.basename(p).lower()
        if base == "project":
            cand = p
        elif base == AUTO_VTB_TMP_SUBDIR.lower():
            cand = osp.dirname(p)
        else:
            cand = osp.join(p, "project")
    elif source_path:
        sp = osp.abspath(source_path)
        cur = sp if osp.isdir(sp) else osp.dirname(sp)
        # Walk up up to 4 levels to find an existing `project` or sibling `work` folder
        probe = cur
        for _ in range(4):
            b = osp.basename(probe).lower()
            if b == "project":
                cand = probe
                break
            if b == "work":
                cand = osp.join(osp.dirname(probe), "project")
                break
            if osp.isdir(osp.join(probe, "project")):
                cand = osp.join(probe, "project")
                break
            parent = osp.dirname(probe)
            if parent == probe:
                break
            probe = parent
        if not cand:
            cand = osp.join(cur, "project")

    if not cand or _is_unsafe_temp_or_agent_path(cand):
        cand = AUTO_VTB_FALLBACK_PROJECTS_DIR

    os.makedirs(cand, exist_ok=True)
    return cand


def resolve_auto_vtb_tmp_dir(project_dir: str = "", source_path: str = "") -> str:
    """Return `<CHAR_DIR>\\project\\.auto_vtb_tmp` so Auto_Vtb NEVER unpacks multi-GB projects to C:."""
    proj = resolve_project_dir(project_dir=project_dir, source_path=source_path)
    tmp_dir = osp.join(proj, AUTO_VTB_TMP_SUBDIR)
    os.makedirs(tmp_dir, exist_ok=True)
    return tmp_dir


def ensure_psd_in_project_dir(psd_path: str, project_dir: str = "") -> tuple[str, str, bool]:
    """Guarantee the PSD opened in Auto_Vtb lives inside `<CHAR_DIR>\\project\\`.

    Because Auto_Vtb's default save option ('PSD 同目录') writes `.psd2live` next to the opened PSD,
    keeping the working 3x HD PSD inside `<CHAR_DIR>\\project\\` ensures both Auto_Vtb saves and
    `.auto_vtb_tmp` staging stay cleanly inside the current model's subfolder (never on C:).
    """
    src = osp.abspath(psd_path)
    if not osp.isfile(src):
        raise FileNotFoundError(f"PSD not found: {src}")
    proj = resolve_project_dir(project_dir=project_dir, source_path=src)
    dst = osp.join(proj, osp.basename(src))
    if osp.normcase(osp.abspath(src)) == osp.normcase(osp.abspath(dst)):
        return src, proj, False
    # Copy into `<CHAR_DIR>\\project\\` if missing or newer/different size
    need_copy = (
        not osp.isfile(dst)
        or osp.getsize(dst) != osp.getsize(src)
        or osp.getmtime(src) > osp.getmtime(dst) + 1.0
    )
    if need_copy:
        shutil.copy2(src, dst)
    return dst, proj, need_copy


def _is_auto_vtb_process_running() -> bool:
    try:
        p = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Auto_Vtb.exe", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        return "auto_vtb.exe" in (p.stdout or "").lower()
    except Exception:
        return is_port_open("127.0.0.1", 23871)


def _dir_size_bytes(path: str) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for fn in files:
            try:
                total += osp.getsize(osp.join(root, fn))
            except OSError:
                pass
    return total


def cleanup_auto_vtb_temp(
    project_dirs: list[str] | None = None,
    include_system_temp: bool = True,
) -> dict:
    """Safely remove stale `psd2live-*` temp directories from model `.auto_vtb_tmp` and system `%TEMP%`.

    When Auto_Vtb is NOT running, removes all `psd2live-*` directories.
    When Auto_Vtb IS running, preserves the single most recently modified `psd2live-project-*` dir
    and skips any locked folders so the active GUI session is never disrupted.
    """
    running = _is_auto_vtb_process_running()
    scan_roots = []
    if include_system_temp:
        sys_tmp = os.environ.get("LOCALAPPDATA", "")
        if sys_tmp:
            scan_roots.append(osp.join(sys_tmp, "Temp"))
        for env_k in ("TEMP", "TMP"):
            v = os.environ.get(env_k, "")
            if v and osp.isdir(v):
                scan_roots.append(v)

    for pd in (project_dirs or []):
        if pd:
            proj = resolve_project_dir(project_dir=pd)
            scan_roots.append(osp.join(proj, AUTO_VTB_TMP_SUBDIR))
            scan_roots.append(proj)
    if PSD2LIVE_TMP_DIR and osp.isdir(PSD2LIVE_TMP_DIR):
        scan_roots.append(PSD2LIVE_TMP_DIR)

    # Deduplicate roots preserving order
    uniq_roots = []
    seen = set()
    for r in scan_roots:
        if not r or not osp.isdir(r):
            continue
        k = osp.normcase(osp.abspath(r))
        if k not in seen:
            seen.add(k)
            uniq_roots.append(osp.abspath(r))

    # Collect matching candidate dirs
    cands = []
    for root in uniq_roots:
        try:
            for entry in os.scandir(root):
                if entry.is_dir() and entry.name.startswith(_TEMP_PREFIXES):
                    try:
                        mtime = entry.stat().st_mtime
                    except OSError:
                        mtime = 0.0
                    cands.append((entry.path, entry.name, mtime))
        except OSError:
            continue

    # If Auto_Vtb is active, keep the newest psd2live-project-* dir untouched
    protected = set()
    if running:
        proj_cands = [c for c in cands if c[1].startswith("psd2live-project-")]
        if proj_cands:
            newest = max(proj_cands, key=lambda x: x[2])
            protected.add(osp.normcase(newest[0]))

    removed = []
    skipped = []
    freed_bytes = 0
    for full_path, name, _ in cands:
        if osp.normcase(full_path) in protected:
            skipped.append({"path": full_path, "reason": "active_auto_vtb_session"})
            continue
        sz = _dir_size_bytes(full_path)
        try:
            shutil.rmtree(full_path)
            removed.append({"path": full_path, "freed_mb": round(sz / (1024 * 1024), 2)})
            freed_bytes += sz
        except Exception as e:
            skipped.append({"path": full_path, "reason": f"locked_or_error: {e}"})

    agent_store_mb = (
        round(_dir_size_bytes(PSD2LIVE_AGENT_STORE) / (1024 * 1024), 2)
        if PSD2LIVE_AGENT_STORE and osp.isdir(PSD2LIVE_AGENT_STORE)
        else 0.0
    )
    return {
        "ok": True,
        "auto_vtb_running": running,
        "scanned_roots": uniq_roots,
        "removed_count": len(removed),
        "skipped_count": len(skipped),
        "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        "psd2live_agent_store": PSD2LIVE_AGENT_STORE,
        "psd2live_agent_store_mb": agent_store_mb,
        "removed": removed[:30],
        "skipped": skipped[:20],
    }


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
    project_dir: str = "",
):
    input_psd = osp.abspath(input_psd)
    output_dir = osp.abspath(output_dir)
    if not osp.isfile(input_psd):
        raise FileNotFoundError(f"Input PSD not found: {input_psd}")
    os.makedirs(output_dir, exist_ok=True)

    base_tmp = resolve_auto_vtb_tmp_dir(project_dir=project_dir, source_path=input_psd)
    run_tmp = osp.join(base_tmp, f"headless_{os.getpid()}_{int(time.time())}")
    os.makedirs(run_tmp, exist_ok=True)

    java_exe = find_java_exe()
    os.makedirs(PSD2LIVE_AGENT_STORE, exist_ok=True)
    cmd = [
        java_exe,
        "-Xmx8g",
        "-Dfile.encoding=UTF-8",
        f"-Dpsd2live.agent.store={PSD2LIVE_AGENT_STORE}",
        f"-Djava.io.tmpdir={run_tmp}",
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

    env = os.environ.copy()
    env["TMP"] = run_tmp
    env["TEMP"] = run_tmp

    t0 = time.time()
    try:
        proc = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    finally:
        shutil.rmtree(run_tmp, ignore_errors=True)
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
        "tmp_root": base_tmp,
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
def launch_auto_vtb(
    wait_timeout: int = 45,
    port: int = 23871,
    project_dir: str = "",
    clean_stale_tmp: bool = True,
    restart_if_running: bool = False,
) -> dict:
    proj_dir = resolve_project_dir(project_dir=project_dir)
    tmp_dir = osp.join(proj_dir, AUTO_VTB_TMP_SUBDIR)
    os.makedirs(tmp_dir, exist_ok=True)

    already_running = is_port_open("127.0.0.1", port) or _is_auto_vtb_process_running()
    if already_running and restart_if_running:
        subprocess.run(
            ["taskkill", "/IM", "Auto_Vtb.exe", "/F"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        t_wait = time.time() + 8.0
        while time.time() < t_wait:
            if not is_port_open("127.0.0.1", port) and not _is_auto_vtb_process_running():
                break
            time.sleep(0.5)
        already_running = False

    cleanup_res = None
    if not already_running:
        if clean_stale_tmp:
            cleanup_res = cleanup_auto_vtb_temp(project_dirs=[proj_dir], include_system_temp=True)
        if not osp.isfile(AUTO_VTB_EXE):
            raise FileNotFoundError(f"Auto_Vtb.exe not found: {AUTO_VTB_EXE}")

        # Permanently pin Auto_Vtb.cfg's -Dpsd2live.agent.store and -Djava.io.tmpdir inside <WORKSPACE_ROOT>\PSD2Live\
        ensure_auto_vtb_cfg_workspace(AUTO_VTB_DIR, PSD2LIVE_AGENT_STORE, PSD2LIVE_TMP_DIR)

        env = os.environ.copy()
        # Windows OpenJDK resolves java.io.tmpdir via GetTempPathW() -> TMP / TEMP (native UTF-16).
        # Redirecting TMP/TEMP into `<CHAR_DIR>\project\.auto_vtb_tmp` prevents C: drive bloat!
        env["TMP"] = tmp_dir
        env["TEMP"] = tmp_dir
        env["PSD2LIVE_DATA_DIR"] = PSD2LIVE_DATA_DIR
        env["PSD2LIVE_AGENT_STORE"] = PSD2LIVE_AGENT_STORE
        with open(osp.join(tmp_dir, ".active_tmp_owner.json"), "w", encoding="utf-8") as f:
            json.dump(
                {
                    "project_dir": proj_dir,
                    "tmp_dir": tmp_dir,
                    "launched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                },
                f,
                indent=2,
                ensure_ascii=False,
            )

        creation_flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([AUTO_VTB_EXE], cwd=proj_dir, env=env, creationflags=creation_flags)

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
                    "project_dir": proj_dir,
                    "tmp_dir": tmp_dir,
                    "cleaned_stale_mb": cleanup_res["freed_mb"] if cleanup_res else 0.0,
                    "state": state,
                }
            except Exception as e:
                last_err = str(e)
        time.sleep(1.0)
    return {
        "ok": False,
        "project_dir": proj_dir,
        "tmp_dir": tmp_dir,
        "error": f"Timed out waiting for Auto_Vtb MCP on port {port}: {last_err}",
    }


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


def _uia_focus_and_drive_dialog(
    hwnd: int,
    hotkey: str,
    target_path: str,
    is_folder_dialog: bool = False,
    timeout: int = 35,
) -> tuple[int, str, str]:
    """Focus Auto_Vtb reliably (with AttachThreadInput unlock), send hotkey, wait for
    Windows File/Folder dialog (#32770), fill the path via UIA ValuePattern (clipboard fallback),
    and confirm cleanly."""
    escaped = target_path.replace("'", "''")
    folder_flag = "$true" if is_folder_dialog else "$false"
    ps = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32UiaFocus {{
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    public static void ForceFocus(IntPtr hWnd) {{
        uint cur = GetCurrentThreadId();
        IntPtr fg = GetForegroundWindow();
        uint dummy;
        uint fgTid = fg != IntPtr.Zero ? GetWindowThreadProcessId(fg, out dummy) : 0;
        uint tgtTid = GetWindowThreadProcessId(hWnd, out dummy);
        if (fgTid != 0 && fgTid != cur) AttachThreadInput(cur, fgTid, true);
        if (tgtTid != 0 && tgtTid != cur) AttachThreadInput(cur, tgtTid, true);
        ShowWindow(hWnd, 9);
        BringWindowToTop(hWnd);
        SetForegroundWindow(hWnd);
        if (tgtTid != 0 && tgtTid != cur) AttachThreadInput(cur, tgtTid, false);
        if (fgTid != 0 && fgTid != cur) AttachThreadInput(cur, fgTid, false);
    }}
}}
"@
$hwnd = [IntPtr]{int(hwnd)}
$target = '{escaped}'
$isFolder = {folder_flag}
[Win32UiaFocus]::ForceFocus($hwnd)
Start-Sleep -Milliseconds 350
[System.Windows.Forms.Clipboard]::SetText($target)
[System.Windows.Forms.SendKeys]::SendWait('{hotkey}')

# Wait up to 4.5s for a native Win32 File/Folder dialog (#32770) to appear
$root = [System.Windows.Automation.AutomationElement]::RootElement
$dlgCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ClassNameProperty, "#32770"
)
$dlg = $null
for ($i = 0; $i -lt 30; $i++) {{
    Start-Sleep -Milliseconds 150
    $dlg = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $dlgCond)
    if ($dlg -ne $null) {{ break }}
}}

if ($dlg -ne $null) {{
    # Try direct UIA ValuePattern on Filename / Folder Edit box (AutomationId 1148 or 1152)
    $filled = $false
    foreach ($aid in @("1148", "1152")) {{
        $c1 = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::AutomationIdProperty, $aid
        )
        $c2 = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::Edit
        )
        $edit = $dlg.FindFirst([System.Windows.Automation.TreeScope]::Descendants,
            (New-Object System.Windows.Automation.AndCondition($c1, $c2)))
        if ($edit -ne $null) {{
            $vp = $null
            if ($edit.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vp)) {{
                $vp.SetValue($target)
                $filled = $true
                break
            }}
        }}
    }}
    if (-not $filled) {{
        [System.Windows.Forms.SendKeys]::SendWait('^v')
    }}
    Start-Sleep -Milliseconds 250
    # Click primary confirm button (AutomationId "1") or press Enter
    $btnCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::AutomationIdProperty, "1"
    )
    $btn = $dlg.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $btnCond)
    if ($btn -ne $null) {{
        $ip = $null
        if ($btn.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$ip)) {{
            $ip.Invoke()
            if ($isFolder) {{
                Start-Sleep -Milliseconds 400
                # Modern Vista folder dialog may navigate on first click, confirm on second
                $dlg2 = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $dlgCond)
                if ($dlg2 -ne $null) {{
                    $btn2 = $dlg2.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $btnCond)
                    if ($btn2 -ne $null) {{
                        $ip2 = $null
                        if ($btn2.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$ip2)) {{
                            $ip2.Invoke()
                        }}
                    }}
                }}
            }}
            Write-Output 'UIA_DIALOG_CONFIRMED'
            exit 0
        }}
    }}
    [System.Windows.Forms.SendKeys]::SendWait('{{ENTER}}')
    if ($isFolder) {{
        Start-Sleep -Milliseconds 350
        [System.Windows.Forms.SendKeys]::SendWait('{{ENTER}}')
    }}
    Write-Output 'UIA_DIALOG_ENTER'
    exit 0
}} else {{
    # Fallback for non-standard/Compose file pickers
    Start-Sleep -Milliseconds 800
    [System.Windows.Forms.SendKeys]::SendWait('^v')
    Start-Sleep -Milliseconds 250
    [System.Windows.Forms.SendKeys]::SendWait('{{ENTER}}')
    if ($isFolder) {{
        Start-Sleep -Milliseconds 350
        [System.Windows.Forms.SendKeys]::SendWait('{{ENTER}}')
    }}
    Write-Output 'FALLBACK_SENDKEYS'
    exit 0
}}
"""
    return _run_ps_uia(ps, timeout=timeout)


def open_project_in_gui(
    file_path: str,
    wait_timeout: int = 90,
    project_dir: str = "",
    restart_if_running: bool = False,
) -> dict:
    """Open either a `.psd2live` portable project (Ctrl+O) OR a `.psd` file (Ctrl+Shift+O) in Auto_Vtb GUI.

    - For `.psd`: ensures the PSD is staged inside `<CHAR_DIR>\\project\\` so 'PSD 同目录' never hits C:.
    - For `.psd2live`: opens directly with TMP/TEMP isolated in `<CHAR_DIR>\\project\\.auto_vtb_tmp`.
    """
    raw_path = osp.abspath(file_path)
    if not osp.isfile(raw_path):
        raise FileNotFoundError(f"Project/PSD file not found: {raw_path}")

    is_psd2live = raw_path.lower().endswith(".psd2live")
    if is_psd2live:
        proj_dir = resolve_project_dir(project_dir=project_dir, source_path=raw_path)
        target_path = raw_path
        copied_to_project = False
        hotkey = "^o"
    else:
        target_path, proj_dir, copied_to_project = ensure_psd_in_project_dir(raw_path, project_dir=project_dir)
        hotkey = "^+o"

    launch_res = launch_auto_vtb(project_dir=proj_dir, restart_if_running=restart_if_running)
    if not launch_res.get("ok"):
        return launch_res

    hwnd, title = _find_auto_vtb_hwnd()
    if not hwnd:
        return {
            "ok": False,
            "file_path": target_path,
            "project_dir": proj_dir,
            "tmp_dir": launch_res.get("tmp_dir", ""),
            "copied_to_project": copied_to_project,
            "error": (
                "Auto_Vtb MCP is active, but the current process runs in an isolated non-interactive "
                "Windows desktop station (EnumWindows sees 0 desktop windows). "
                f"Call `live2d-pipeline.project_open` from the desktop-session MCP server, or press "
                f"{'Ctrl+O' if is_psd2live else 'Ctrl+Shift+O'} in Auto_Vtb and open: {target_path}"
            ),
        }

    mcp = Psd2LiveMCP()
    before_state = mcp.call("project_get_state")
    before_rev = before_state.get("revisionId")

    rc, out, err = _uia_focus_and_drive_dialog(hwnd, hotkey=hotkey, target_path=target_path, is_folder_dialog=False)
    if rc != 0:
        return {"ok": False, "file_path": target_path, "error": f"UI automation failed: {err or out}"}

    target_name = osp.basename(target_path)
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
            return {
                "ok": True,
                "mode": "psd2live" if is_psd2live else "psd",
                "file_path": target_path,
                "staged_psd": target_path,
                "project_dir": proj_dir,
                "tmp_dir": launch_res.get("tmp_dir", ""),
                "copied_to_project": copied_to_project,
                "uia_result": out,
                "state": st,
            }
    return {
        "ok": False,
        "file_path": target_path,
        "project_dir": proj_dir,
        "tmp_dir": launch_res.get("tmp_dir", ""),
        "uia_result": out,
        "error": (
            f"Timed out waiting for '{target_name}' to finish loading in Auto_Vtb. "
            f"Please press {'Ctrl+O' if is_psd2live else 'Ctrl+Shift+O'} in Auto_Vtb and open: {target_path}"
        ),
    }


def open_psd_in_gui(
    psd_path: str,
    wait_timeout: int = 90,
    project_dir: str = "",
    restart_if_running: bool = False,
) -> dict:
    return open_project_in_gui(
        file_path=psd_path,
        wait_timeout=wait_timeout,
        project_dir=project_dir,
        restart_if_running=restart_if_running,
    )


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
                "Call `live2d-pipeline.project_export` via the desktop-session MCP server, or press Ctrl+Shift+G."
            ),
        }

    mcp = Psd2LiveMCP()
    t_start = time.time()
    rc, out, err = _uia_focus_and_drive_dialog(hwnd, hotkey="^+g", target_path=output_dir, is_folder_dialog=True)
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
                    return {"ok": True, "output_dir": output_dir, "model3": model3s[0], "uia_result": out, "state": st}
            except Exception:
                return {"ok": True, "output_dir": output_dir, "model3": model3s[0], "uia_result": out}
    return {"ok": False, "uia_result": out, "error": f"Timed out waiting for Cubism export in {output_dir}."}


def save_project_in_gui(
    project_file: str = "",
    wait_timeout: int = 90,
    project_dir: str = "",
    model_name: str = "",
) -> dict:
    """Focus Auto_Vtb GUI and trigger Ctrl+Shift+S (Save Project As) to save portable .psd2live.

    Enforces saving inside `<CHAR_DIR>\\project\\<ModelName>.psd2live` and refuses C: temp/agent paths.
    """
    if not project_file:
        if not project_dir or not model_name:
            raise ValueError("Provide either project_file or both project_dir and model_name.")
        proj_dir = resolve_project_dir(project_dir=project_dir)
        project_file = osp.join(proj_dir, f"{model_name}.psd2live")
    project_file = osp.abspath(project_file)
    if not project_file.lower().endswith(".psd2live"):
        project_file += ".psd2live"
    if _is_unsafe_temp_or_agent_path(project_file):
        return {
            "ok": False,
            "error": (
                f"Refusing to save .psd2live into system temp / agent directory on C:: {project_file}. "
                "Save inside <CHAR_DIR>\\project\\<ModelName>.psd2live instead."
            ),
        }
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

    # B. Belt-pinned pendulum skirt physics (pins waist/belt 100% fixed; gentle hem-only sway)
    if polish_skirt and "DeformSkirtPhysics" in obj_ids:
        s_loc, snr, snc = _get_all_warp_points(mcp, "DeformSkirtPhysics", "local")
        s_can, _, _ = _get_all_warp_points(mcp, "DeformSkirtPhysics", "canvas")
        slx0, slx1 = min(x for x, _ in s_loc), max(x for x, _ in s_loc)
        sly0, sly1 = min(y for _, y in s_loc), max(y for _, y in s_loc)
        scx0, scx1 = min(x for x, _ in s_can), max(x for x, _ in s_can)
        scy0, scy1 = min(y for _, y in s_can), max(y for _, y in s_can)
        ssx = (slx1 - slx0) / max(scx1 - scx0, 1.0)
        ssy = (sly1 - sly0) / max(scy1 - scy0, 1.0)
        # Anchor pin strictly at/below the waist & rigid belt line:
        # Auto_Vtb often extends DeformSkirtPhysics up into the torso, so pin at least the top 50%
        # (or bottomwear top + 16% of bottomwear height when bottomwear bounds are available).
        st_info = mcp.call("project_get_state", {})
        canvas_h = float(st_info.get("canvasHeight", 3840) or 3840)
        layers = mcp.call("project_list_layers", {}).get("layers", [])
        y_pin_can = scy0 + 0.50 * (scy1 - scy0)
        bw_layer = next(
            (l for l in layers if "bottomwear" in (l.get("name", "") + l.get("id", "")).lower()),
            None,
        )
        if bw_layer and isinstance(bw_layer.get("bounds"), dict):
            bwb = bw_layer["bounds"]
            bw_top = float(bwb.get("y", bwb.get("top", scy0)))
            bw_h = float(bwb.get("height", max(scy1 - bw_top, 1.0)))
            y_pin_can = max(y_pin_can, bw_top + 0.16 * bw_h)
        y_pin_can = min(y_pin_can, scy1 - max(0.25 * (scy1 - scy0), 1.0))
        scale_3840 = max(float(canvas_h), 1280.0) / 3840.0
        max_dx_px = 36.0 * scale_3840   # ~22px at ruffled hem, 0px at belt/waist (never detaches!)
        max_dy_px = 14.0 * scale_3840   # gentle vertical bounce strictly below belt
        for sw in (-1.0, 0.0, 1.0):
            for swy in (-1.0, 0.0, 1.0):
                flat = []
                for idx, (lx, ly) in enumerate(s_loc):
                    cy = s_can[idx][1]
                    if cy <= y_pin_can + 1.0:
                        w = 0.0
                    else:
                        t = max(0.0, min(1.0, (cy - y_pin_can) / max(scy1 - y_pin_can, 1.0)))
                        w = t ** 1.65   # zero slope at belt -> smooth C1 pendulum curve
                    dx_px = sw * max_dx_px * w
                    dy_px = (-abs(sw) * abs(dx_px) * 0.08) + (swy * max_dy_px * w)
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
        report["steps"].append({"step": "skirt_physics", "y_pin_can": round(y_pin_can, 1), "max_dx_px": round(max_dx_px, 1), "head": head})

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
    p_hl.add_argument("--project-dir", default="")

    p_la = sub.add_parser("launch", help="Launch Auto_Vtb.exe with per-model E:-drive temp dir and wait for MCP.")
    p_la.add_argument("--wait-timeout", type=int, default=45)
    p_la.add_argument("--project-dir", default="")
    p_la.add_argument("--no-clean-stale", action="store_true")
    p_la.add_argument("--restart", action="store_true")

    p_op = sub.add_parser("open-psd", help="Stage PSD into <CHAR_DIR>\\project\\, launch/focus Auto_Vtb, and open via Ctrl+Shift+O.")
    p_op.add_argument("--psd", required=True)
    p_op.add_argument("--project-dir", default="")
    p_op.add_argument("--restart", action="store_true")
    p_op.add_argument("--wait-timeout", type=int, default=90)

    p_cl = sub.add_parser("cleanup-temp", help="Safely clean stale psd2live-* temp folders on C: and model project folders.")
    p_cl.add_argument("--project-dir", action="append", default=[])
    p_cl.add_argument("--skip-system-temp", action="store_true")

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
    p_sp.add_argument("--project-file", default="")
    p_sp.add_argument("--project-dir", default="")
    p_sp.add_argument("--model-name", default="")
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
            project_dir=args.project_dir,
        )
    elif args.cmd == "launch":
        res = launch_auto_vtb(
            wait_timeout=args.wait_timeout,
            project_dir=args.project_dir,
            clean_stale_tmp=not args.no_clean_stale,
            restart_if_running=args.restart,
        )
    elif args.cmd == "open-psd":
        res = open_psd_in_gui(
            args.psd,
            wait_timeout=args.wait_timeout,
            project_dir=args.project_dir,
            restart_if_running=args.restart,
        )
    elif args.cmd == "cleanup-temp":
        res = cleanup_auto_vtb_temp(
            project_dirs=args.project_dir,
            include_system_temp=not args.skip_system_temp,
        )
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
        res = save_project_in_gui(
            project_file=args.project_file,
            wait_timeout=args.wait_timeout,
            project_dir=args.project_dir,
            model_name=args.model_name,
        )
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
