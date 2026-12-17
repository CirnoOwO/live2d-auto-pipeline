#!/usr/bin/env python3
"""Stdio MCP Server (`live2d-pipeline`) for end-to-end automated Live2D model production.

Exposes full workflow tools to Antigravity so the agent can run Phases 1-6 (including
zero-GUI Auto_Vtb headless CLI export, Auto_Vtb GUI launch/open/export automation,
standard psd2live MCP rig polish, Cubism 5 renaming/validation, and VTube Studio icon
generation) directly via MCP tool calls.
"""

import json
import os
import os.path as osp
import subprocess
import sys
import traceback

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import workspace_discovery as wdisc
PYTHON_EXE = wdisc.discover_python_exe()

import step4_auto_vtb_bridge as bridge


TOOLS = [
    {
        "name": "pipeline_split_seethrough",
        "description": (
            "Phase 1: Split a front-facing anime character illustration into a layered 1280x1280 PSD "
            "using see-through (LayerDiff3D + Marigold on CUDA GPU)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "image_path": {"type": "string", "description": "Absolute path to source illustration (PNG/JPG)."},
                "out_dir": {"type": "string", "description": "Working output directory for extracted layers and PSD."},
                "resolution": {"type": "integer", "default": 1280},
                "steps": {"type": "integer", "default": 30},
                "seed": {"type": "integer", "default": 42},
                "no_lrsplit": {"type": "boolean", "default": False},
            },
            "required": ["image_path", "out_dir"],
        },
    },
    {
        "name": "pipeline_superres_3x",
        "description": (
            "Phase 2: GPU RealESRGAN_x4plus_anime_6B 3x super-resolution of every layer in a 1x PSD "
            "(1280x1280 -> 3840x3840) with color locking and round-trip layer-name verification."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_psd": {"type": "string", "description": "Input 1x layered PSD path."},
                "output_psd": {"type": "string", "description": "Output 3x HD layered PSD path."},
                "scale": {"type": "integer", "enum": [2, 3, 4], "default": 3},
                "export_layers_dir": {"type": "string", "default": ""},
                "preview_png": {"type": "string", "default": ""},
            },
            "required": ["input_psd", "output_psd"],
        },
    },
    {
        "name": "auto_vtb_headless_export",
        "description": (
            "Zero-GUI official Auto_Vtb CLI mode: auto-rigs a 3x HD PSD and exports complete Cubism 5 "
            "model files (.moc3, .cmo3, 4096x4096 texture_00.png, .model3.json, .physics3.json, "
            "expressions & motions) without opening any GUI window."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_psd": {"type": "string", "description": "Absolute path to 3x HD PSD."},
                "output_dir": {"type": "string", "description": "Destination directory for exported Cubism files."},
                "atlas": {"type": "integer", "default": 4096},
                "head_strength": {"type": "number", "default": 1.0},
                "body_strength": {"type": "number", "default": 1.0},
                "mesh_spacing": {"type": "integer"},
                "no_cmo3": {"type": "boolean", "default": False},
                "project_dir": {"type": "string", "default": "", "description": "Optional <CHAR_DIR>\\project folder for E:-drive Auto_Vtb temp isolation."},
            },
            "required": ["input_psd", "output_dir"],
        },
    },
    {
        "name": "auto_vtb_launch",
        "description": (
            "Launch Auto_Vtb.exe with TMP/TEMP redirected into <CHAR_DIR>\\project\\.auto_vtb_tmp "
            "(never touching C:\\Users\\...\\Temp), optionally clean stale psd2live-* temp dirs, "
            "and wait until its built-in psd2live MCP server responds on http://127.0.0.1:23871/mcp."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "wait_timeout": {"type": "integer", "default": 45},
                "project_dir": {"type": "string", "default": "", "description": "Model project folder (<CHAR_DIR> or <CHAR_DIR>\\project) to host .auto_vtb_tmp on E:."},
                "clean_stale_tmp": {"type": "boolean", "default": True},
                "restart_if_running": {"type": "boolean", "default": False, "description": "Set true to restart Auto_Vtb cleanly when switching to a new model's project_dir."},
            },
        },
    },
    {
        "name": "project_open",
        "description": (
            "Open either a portable `.psd2live` project (Ctrl+O) or a 3x HD `.psd` (Ctrl+Shift+O) in Auto_Vtb GUI "
            "via Windows UI Automation (#32770 ValuePattern/InvokePattern), enforcing E:-drive per-model temp isolation "
            "and `<CHAR_DIR>\\project\\` PSD staging, then wait until loaded=true and busy=false."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Absolute path to a `.psd2live` project or `.psd` file."},
                "project_dir": {"type": "string", "default": "", "description": "Optional <CHAR_DIR> or <CHAR_DIR>\\project subfolder."},
                "restart_if_running": {"type": "boolean", "default": False},
                "wait_timeout": {"type": "integer", "default": 90},
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "project_export",
        "description": (
            "Export the active Auto_Vtb rig to `output_dir` via Windows UI Automation (Ctrl+Shift+G -> Folder dialog "
            "ValuePattern/InvokePattern) and wait until Cubism `.moc3` + `.model3.json` finish writing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_dir": {"type": "string", "description": "Target export folder path."},
                "wait_timeout": {"type": "integer", "default": 120},
            },
            "required": ["output_dir"],
        },
    },
    {
        "name": "auto_vtb_open_psd",
        "description": (
            "Stage the 3x HD PSD into <CHAR_DIR>\\project\\ (so Auto_Vtb's 'PSD 同目录' save always lands "
            "inside the model's project subfolder, never C:), launch/focus Auto_Vtb with E:-drive temp "
            "isolation, open the PSD via Ctrl+Shift+O, and wait until loaded=true and busy=false."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "psd_path": {"type": "string", "description": "Absolute path to the 3x HD PSD to load."},
                "project_dir": {"type": "string", "default": "", "description": "Optional <CHAR_DIR> or <CHAR_DIR>\\project subfolder."},
                "restart_if_running": {"type": "boolean", "default": False},
                "wait_timeout": {"type": "integer", "default": 90},
            },
            "required": ["psd_path"],
        },
    },
    {
        "name": "auto_vtb_export_gui",
        "description": (
            "Focus the active Auto_Vtb GUI window, trigger Ctrl+Shift+G (Export To Directory) to save "
            "the MCP-polished rig into output_dir, and wait until Cubism export completes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_dir": {"type": "string", "description": "Target export folder path."},
                "wait_timeout": {"type": "integer", "default": 120},
            },
            "required": ["output_dir"],
        },
    },
    {
        "name": "pipeline_rig_polish_standard",
        "description": (
            "Phase 4 standard rig polish via psd2live MCP: strict chest-only DeformBustChest isolation "
            "(16x24 under DeformBodyZBreath), smooth monotonic DeformSkirtPhysics curve, delicate mouth "
            "lip opacity, history checkpoints, and optional 1024x1024 transparent bust render."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "qa_dir": {"type": "string", "description": "Directory for QA outputs."},
                "chest_box": {
                    "type": "array",
                    "items": {"type": "number"},
                    "minItems": 4,
                    "maxItems": 4,
                    "description": "Optional [x0, y0, x1, y1] inner chest bounds on 3840x3840 canvas.",
                },
                "bust_amp_x": {"type": "number", "default": 11.0},
                "bust_amp_y": {"type": "number", "default": 13.0},
                "polish_bust": {"type": "boolean", "default": True},
                "polish_skirt": {"type": "boolean", "default": True},
                "polish_mouth_lips": {"type": "boolean", "default": True},
                "render_bust_out": {"type": "string", "default": ""},
            },
            "required": ["qa_dir"],
        },
    },
    {
        "name": "pipeline_rename_validate",
        "description": (
            "Phase 5: Rename exported Cubism 5 model files & 4096 atlas directory cleanly to <name>.*, "
            "rewrite all internal JSON references, and verify 0 leftover refs + valid 4096x4096 atlas."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_dir": {"type": "string", "description": "Directory containing exported *.model3.json."},
                "name": {"type": "string", "description": "Clean ASCII model name (e.g. CharacterName)."},
            },
            "required": ["model_dir", "name"],
        },
    },
    {
        "name": "pipeline_generate_vts_icon",
        "description": (
            "Phase 6: Generate a crisp 512x512 VTube Studio icon.png and rounded-square preview. "
            "Provide either input_png (1024x1024 transparent bust render) or input_psd (auto-renders "
            "bust headlessly from 3x HD PSD layers)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_png": {"type": "string", "default": "", "description": "Transparent bust render PNG."},
                "input_psd": {"type": "string", "default": "", "description": "Optional 3x HD PSD if input_png omitted."},
                "output_png": {"type": "string", "description": "Destination icon.png path inside model folder."},
                "style": {
                    "type": "string",
                    "enum": ["sky-tech", "soft-warm", "clean-mint", "clean-white"],
                    "default": "soft-warm",
                },
                "size": {"type": "integer", "default": 512},
                "shift_y": {"type": "integer", "default": 14},
                "preview_png": {"type": "string", "default": ""},
            },
            "required": ["output_png"],
        },
    },
    {
        "name": "auto_vtb_save_project_gui",
        "description": (
            "Focus the active Auto_Vtb GUI window and trigger Ctrl+Shift+S (Save Project As) to "
            "persist the editable portable .psd2live workspace archive inside <CHAR_DIR>\\project\\."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_file": {"type": "string", "default": "", "description": "Destination .psd2live file path (optional if project_dir + model_name are set)."},
                "project_dir": {"type": "string", "default": "", "description": "Model project folder (<CHAR_DIR> or <CHAR_DIR>\\project)."},
                "model_name": {"type": "string", "default": "", "description": "Clean model name (creates <project_dir>\\<model_name>.psd2live)."},
                "wait_timeout": {"type": "integer", "default": 90},
            },
        },
    },
    {
        "name": "pipeline_discover_environment",
        "description": (
            "Auto-discover local Auto_Vtb, Python runtime, project root, VTube Studio Live2DModels, and "
            "mode-gated dependency readiness (A/B/C/D) so the agent only installs local modules needed by "
            "the user's chosen mode (e.g., Mode D requires NEITHER local see-through NOR local RealESRGAN!)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {
                    "type": "string",
                    "enum": ["", "A", "B", "C", "D"],
                    "default": "",
                    "description": "Optional chosen mode (A/B/C/D) to evaluate strict on-demand dependency readiness.",
                },
            },
        },
    },
    {
        "name": "pipeline_cleanup_auto_vtb_temp",
        "description": (
            "Safely remove stale multi-GB psd2live-* unpack/staging folders from system %TEMP% on C: "
            "and per-model <CHAR_DIR>\\project\\.auto_vtb_tmp folders (preserves active session if running)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dirs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                    "description": "Optional list of model project folders to scan.",
                },
                "include_system_temp": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "pipeline_detect_rig_risks",
        "description": (
            "Phase 3B (Mode B): Automatically inspect a repaired 3x HD PSD (or layers_dir) to detect "
            "interference-risk parts (wide hat, cape/cloak, puffy sleeves/ruffled cuffs, rigid side props, "
            "outer coats/badges) and output a structured rig_risk_profile.json that toggles Mode B fixes "
            "strictly on demand."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "psd_path": {"type": "string", "default": "", "description": "Path to repaired 3x HD PSD."},
                "layers_dir": {"type": "string", "default": "", "description": "Alternative: layers_3x_repaired directory."},
                "out_json": {"type": "string", "default": "", "description": "Output path for rig_risk_profile.json."},
            },
        },
    },
    {
        "name": "pipeline_prep_arm_hand_assets",
        "description": (
            "Phase 4A (Mode B): Generalized arm segmentation (prep-arms: shoulder bulb, circular elbow gusset, "
            "conditional split cuff sandwich) or 3-view hand builder (prep-hands: Palm/Side/Back 6-part crops)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["prep-arms", "prep-hands"]},
                "out_dir": {"type": "string", "description": "Output directory for generated arm/hand PNGs and metadata JSON."},
                "risk_profile": {"type": "string", "default": "", "description": "Optional rig_risk_profile.json (for prep-arms)."},
                "arm_r": {"type": "string", "default": ""},
                "arm_l": {"type": "string", "default": ""},
                "bbox_r": {"type": "string", "default": "", "description": "x0,y0,x1,y1 for right arm."},
                "bbox_l": {"type": "string", "default": "", "description": "x0,y0,x1,y1 for left arm."},
                "joints_r": {"type": "string", "default": ""},
                "joints_l": {"type": "string", "default": ""},
                "palm_src": {"type": "string", "default": "", "description": "Upright open palm image (for prep-hands)."},
                "dorsal_src": {"type": "string", "default": "", "description": "Optional upright dorsal hand image."},
                "arm_meta": {"type": "string", "default": "", "description": "arm_joints_meta.json path (for prep-hands)."},
                "scale": {"type": "number", "default": 0.34},
            },
            "required": ["action", "out_dir"],
        },
    },
    {
        "name": "pipeline_rig_articulated_arms",
        "description": (
            "Phase 4B (Mode B): Build full articulated arm + elbow joint node + independent shrug + "
            "2-bone IK elbow-wrist coupling + SIGNAL-LOST Found gate + 3-view 10-finger rig in Auto_Vtb, "
            "driven by rig_risk_profile.json so cape/cloak/hat/cuff fixes run ONLY when detected."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "arm_meta": {"type": "string", "description": "Path to arm_joints_meta.json."},
                "hand_meta": {"type": "string", "description": "Path to hand_3view_meta.json."},
                "risk_profile": {"type": "string", "default": "", "description": "Optional rig_risk_profile.json from pipeline_detect_rig_risks."},
                "topwear_layer": {"type": "string", "default": "topwear", "description": "Fallback source name of front topwear layer."},
                "checkout_node": {"type": "string", "default": "", "description": "Optional Auto_Vtb history node ID to roll back to first."},
            },
            "required": ["arm_meta", "hand_meta"],
        },
    },
    {
        "name": "pipeline_inject_vts_hand_tracking",
        "description": (
            "Inject calibrated VTube Studio hand/arm/elbow/shrug/found-gate/10-finger tracking into a model's .vtube.json "
            "(supports vts-webcam primary profile with optional live calibration JSON, or mph-android companion profile)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_dir": {"type": "string", "description": "Exported Live2D model directory containing *.vtube.json."},
                "profile": {"type": "string", "enum": ["vts-webcam", "mph-android"], "default": "vts-webcam"},
                "calibration_json": {"type": "string", "default": "", "description": "Optional vts_calibration.json from pipeline_vts_live_calibrate."},
                "output_path": {"type": "string", "default": "", "description": "Optional alternate output path (keeps main .vtube.json untouched)."},
            },
            "required": ["model_dir"],
        },
    },
    {
        "name": "pipeline_vts_live_calibrate",
        "description": (
            "Phase 7B (Optional Mode B): Record live VTube Studio webcam HandLeft/HandRight telemetry via "
            "VTS Public API (ws://127.0.0.1:8001) to auto-compute L/R height compensation and Palm/Back AngleX bounds."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "out_json": {"type": "string", "description": "Destination vts_calibration.json path."},
                "duration": {"type": "number", "default": 12.0},
                "port": {"type": "integer", "default": 8001},
            },
            "required": ["out_json"],
        },
    },
    {
        "name": "pipeline_archive_project",
        "description": (
            "Phase 7 (Mandatory): Preserve all editable project files for future modification inside "
            "<CHAR_DIR>\\project\\ (<ModelName>_3x_HD.psd, <ModelName>.cmo3, <ModelName>.psd2live.json, "
            "optional <ModelName>.psd2live, repaired 3x PNG layers, and Phase 3 repair script)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dir": {"type": "string", "description": "Destination project archive directory (e.g. <CHAR_DIR>\\project)."},
                "model_name": {"type": "string", "description": "Clean ASCII model name."},
                "hd_psd": {"type": "string", "description": "Path to verified repaired 3x HD PSD."},
                "model_dir": {"type": "string", "description": "Exported Cubism model directory containing .cmo3 and .psd2live.json."},
                "layers_dir": {"type": "string", "default": "", "description": "Optional repaired 3x PNG layers directory."},
                "repair_script": {"type": "string", "default": "", "description": "Optional Phase 3 repair Python script path."},
                "psd2live_file": {"type": "string", "default": "", "description": "Optional Auto_Vtb portable .psd2live file."},
            },
            "required": ["project_dir", "model_name", "hd_psd", "model_dir"],
        },
    },
    {
        "name": "pipeline_matte_align_4k",
        "description": (
            "Mode D: Border-connected pure-white (#FFFFFF) matte removal + color-decontamination defringe + "
            "strict 1-CC (200->128->16) + opaque-interior Affine ECC alignment onto either an isolated "
            "reference RGBA layer OR a crop ROI on the 3840x3840 master illustration. Runs CPU-only by "
            "default (ZERO local RealESRGAN/PyTorch required!); set use_sr=true only if opting into 4x GPU SR."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string", "description": "White-background Nano Banana generated PNG/JPG path."},
                "output_path": {"type": "string", "description": "Output tight-cropped 1-CC RGBA PNG path."},
                "reference_path": {"type": "string", "default": "", "description": "Reference RGBA PNG (isolated layer OR full 3840x3840 master illustration with roi)."},
                "roi": {"type": "string", "default": "", "description": "Optional x0,y0,x1,y1 ROI on reference_path (sets ref_left/ref_top automatically)."},
                "ref_left": {"type": "integer", "default": 0, "description": "Canvas left X of reference image (ignored when roi is set)."},
                "ref_top": {"type": "integer", "default": 0, "description": "Canvas top Y of reference image (ignored when roi is set)."},
                "white_thr": {"type": "integer", "default": 242},
                "chroma_thr": {"type": "integer", "default": 16},
                "use_sr": {"type": "boolean", "default": False, "description": "Optional: run local 4x GPU RealESRGAN before matting (default false; not needed for Mode D)."},
                "meta_json": {"type": "string", "default": "", "description": "Optional bbox metadata JSON to update."},
                "meta_key": {"type": "string", "default": ""},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "pipeline_assemble_hd_psd",
        "description": (
            "Mode D: Assemble Nano Banana aligned 4K RGBA layers directly into an Auto_Vtb-ready 3840x3840 HD PSD "
            "(standalone pure Nano Banana split OR hybrid merging untouched micro facial layers from an optional "
            "base 3x PSD), with mandatory round-trip layer-name assertion and optional lime-green (#DCFA9E) QA composite."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {"type": "string", "description": "JSON manifest listing Nano Banana layers in bottom-to-top painter order."},
                "output_psd": {"type": "string", "description": "Output 3840x3840 HD PSD path (recommended: <CHAR_DIR>\\project\\<Name>_3x_HD.psd)."},
                "base_psd": {"type": "string", "default": "", "description": "Optional base 3x PSD to preserve untouched micro facial layers in hybrid mode."},
                "orig_ref": {"type": "string", "default": "", "description": "Optional 3840x3840 original illustration for side-by-side QA composite."},
                "preview_png": {"type": "string", "default": "", "description": "Optional lime-green (#DCFA9E) QA preview PNG output path."},
                "enforce_1cc": {"type": "boolean", "default": False, "description": "Enforce strict 1-CC on every assembled layer."},
            },
            "required": ["manifest_path", "output_psd"],
        },
    },
    {
        "name": "pipeline_mode_d_sync_prune",
        "description": (
            "Mode D: Execute a manifest-driven live Auto_Vtb layer replacement & dead-layer pruning pass with "
            "dual-zone semantic_tag routing, pixel-verified sentinel-guarded pruning (auto-rollback if any "
            "warp or rendered sentinel bbox shifts), post-prune explicit opacity/visibility locking, and "
            "per-layer rendered bbox audit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {"type": "string", "description": "Absolute path to Mode D sync manifest JSON."},
            },
            "required": ["manifest_path"],
        },
    },
    {
        "name": "pipeline_inject_toggle_mode",
        "description": (
            "Optional Add-on (Any Mode A/B/D): Create a hotkey-toggled pose/prop Live2D expression "
            "(.exp3.json, e.g. Gamepad Mode with optional hand-tracking suppression), register it in "
            "<Model>.model3.json, verify .cdi3.json parameters, and bind a global hotkey (e.g. LeftAlt+G) "
            "in desktop and Android .vtube.json files. Only run when explicitly requested by the user."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_dir": {"type": "string", "description": "Cubism model directory containing .model3.json and .vtube.json."},
                "name": {"type": "string", "description": "Clean ASCII model name (e.g. CharacterName)."},
                "param_id": {"type": "string", "default": "ParamGamepadMode"},
                "slug": {"type": "string", "default": "gamepad"},
                "display_name": {"type": "string", "default": "Gamepad Mode"},
                "trigger_mod": {"type": "string", "default": "Alt"},
                "trigger_key": {"type": "string", "default": "G"},
                "fade_sec": {"type": "number", "default": 0.18},
                "suppress_hand_tracking": {"type": "boolean", "default": True},
            },
            "required": ["model_dir", "name"],
        },
    },
    {
        "name": "auto_vtb_export_hw_gui",
        "description": (
            "Mode D / IME-Safe Export: Focus Auto_Vtb (Per-Monitor-V2 DPI-aware) and trigger export via "
            "PrintWindow purple-button detection or hardware keybd_event(Ctrl+G), then wait until psd2live MCP reports idle."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "wait_timeout": {"type": "integer", "default": 90},
            },
        },
    },
    {
        "name": "pipeline_compact_psd2live",
        "description": (
            "Lossless .psd2live History Compactor (Anti-OOM): Collapses bloated Auto_Vtb / PSD2Live history archives "
            "(hundreds or thousands of iterative MCP snapshots that cause Java heap space OOM or multi-minute save freezes) "
            "down to a single clean root HEAD node while preserving 100% of current layers, meshes, deformers, keyforms, "
            "parameters, physics, assets, and source PSD, recomputing all manifest.json SHA-256 checksums and verifying zip integrity."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string", "description": "Absolute path to the source .psd2live project archive."},
                "output_path": {"type": "string", "description": "Optional output path (defaults to <stem>_compact.psd2live)."},
                "keep_views": {"type": "boolean", "default": False, "description": "Keep cached MCP views/view-images (default false to save space)."},
                "in_place": {"type": "boolean", "default": False, "description": "Atomically overwrite input_path after zip verification."},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "pipeline_inject_custom_expressions",
        "description": (
            "Optional Add-on (Any Mode A/B/D): Package a custom anime expression pack (built-in 9-expression `anime9` suite "
            "or custom spec_json) into an exported Cubism 5 model directory: optionally removes Auto_Vtb's 7 generic built-in "
            "presets while preserving custom pose toggles (e.g. Gamepad Mode Alt+G), validates every parameter ID against .cdi3.json, "
            "updates .model3.json, and binds verified VTube Studio UnityRawInput.RawKey hotkeys (main-row Alt+N1..N9/N0 or numpad) "
            "into desktop and Android .vtube.json configs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_dir": {"type": "string", "description": "Exported Cubism 5 model directory."},
                "name": {"type": "string", "description": "Clean ASCII Cubism model name."},
                "preset": {"type": "string", "enum": ["anime9", "custom"], "default": "anime9"},
                "spec_json": {"type": "string", "description": "Path to custom expression spec JSON (when preset='custom')."},
                "remove_autovtb_presets": {"type": "boolean", "default": True, "description": "Delete Auto_Vtb's 7 built-in presets."},
                "key_mode": {"type": "string", "enum": ["main", "numpad"], "default": "main", "description": "main (N1..N9/N0) or numpad (Numpad1..9/0)."},
                "trigger_mod": {"type": "string", "default": "Alt"},
                "fade_sec": {"type": "number", "default": 0.16},
                "add_clear_hotkey": {"type": "boolean", "default": True, "description": "Also bind Alt+0 (RemoveAllExpressions)."},
            },
            "required": ["model_dir", "name"],
        },
    },
]


def _run_script(script_name: str, args: list[str], timeout: int = 900) -> dict:
    script_path = osp.join(SCRIPT_DIR, script_name)
    cmd = [PYTHON_EXE, script_path] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout": proc.stdout[-4000:] if proc.stdout else "",
        "stderr": proc.stderr[-2000:] if proc.stderr else "",
    }


def dispatch_tool(name: str, arguments: dict) -> dict:
    args = arguments or {}

    if name == "pipeline_split_seethrough":
        cli = [
            "--image", args["image_path"],
            "--out-dir", args["out_dir"],
            "--resolution", str(args.get("resolution", 1280)),
            "--steps", str(args.get("steps", 30)),
            "--seed", str(args.get("seed", 42)),
        ]
        if args.get("no_lrsplit"):
            cli.append("--no-lrsplit")
        res = _run_script("step1_seethrough_split.py", cli, timeout=1200)
        srcname = osp.basename(osp.splitext(args["image_path"])[0])
        for cand in (f"{srcname}_lrsplit.psd", f"{srcname}.psd"):
            p = osp.join(osp.abspath(args["out_dir"]), cand)
            if osp.isfile(p):
                res["psd_path"] = p
                break
        return res

    if name == "pipeline_superres_3x":
        cli = [
            "--input-psd", args["input_psd"],
            "--output-psd", args["output_psd"],
            "--scale", str(args.get("scale", 3)),
        ]
        if args.get("export_layers_dir"):
            cli += ["--export-layers-dir", args["export_layers_dir"]]
        if args.get("preview_png"):
            cli += ["--preview-png", args["preview_png"]]
        return _run_script("step2_psd_superres_3x.py", cli, timeout=600)

    if name == "auto_vtb_headless_export":
        return bridge.run_headless_export(
            input_psd=args["input_psd"],
            output_dir=args["output_dir"],
            atlas=int(args.get("atlas", 4096)),
            head_strength=float(args.get("head_strength", 1.0)),
            body_strength=float(args.get("body_strength", 1.0)),
            mesh_spacing=args.get("mesh_spacing"),
            no_cmo3=bool(args.get("no_cmo3", False)),
            project_dir=args.get("project_dir", ""),
        )

    if name == "auto_vtb_launch":
        return bridge.launch_auto_vtb(
            wait_timeout=int(args.get("wait_timeout", 45)),
            project_dir=args.get("project_dir", ""),
            clean_stale_tmp=bool(args.get("clean_stale_tmp", True)),
            restart_if_running=bool(args.get("restart_if_running", False)),
        )

    if name == "project_open":
        return bridge.open_project_in_gui(
            file_path=args["file_path"],
            wait_timeout=int(args.get("wait_timeout", 90)),
            project_dir=args.get("project_dir", ""),
            restart_if_running=bool(args.get("restart_if_running", False)),
        )

    if name == "project_export":
        return bridge.export_model_in_gui(
            output_dir=args["output_dir"],
            wait_timeout=int(args.get("wait_timeout", 120)),
        )

    if name == "auto_vtb_open_psd":
        return bridge.open_psd_in_gui(
            psd_path=args["psd_path"],
            wait_timeout=int(args.get("wait_timeout", 90)),
            project_dir=args.get("project_dir", ""),
            restart_if_running=bool(args.get("restart_if_running", False)),
        )

    if name == "pipeline_discover_environment":
        return wdisc.discover_environment(mode=args.get("mode", ""))

    if name == "pipeline_cleanup_auto_vtb_temp":
        return bridge.cleanup_auto_vtb_temp(
            project_dirs=args.get("project_dirs") or [],
            include_system_temp=bool(args.get("include_system_temp", True)),
        )

    if name == "auto_vtb_export_gui":
        return bridge.export_model_in_gui(
            output_dir=args["output_dir"],
            wait_timeout=int(args.get("wait_timeout", 120)),
        )

    if name == "pipeline_rig_polish_standard":
        return bridge.run_standard_rig_polish(
            qa_out_dir=args["qa_dir"],
            chest_box=args.get("chest_box"),
            bust_amp_x=float(args.get("bust_amp_x", 11.0)),
            bust_amp_y=float(args.get("bust_amp_y", 13.0)),
            polish_bust=bool(args.get("polish_bust", True)),
            polish_skirt=bool(args.get("polish_skirt", True)),
            polish_mouth_lips=bool(args.get("polish_mouth_lips", True)),
            render_bust_out=args.get("render_bust_out", ""),
        )

    if name == "pipeline_detect_rig_risks":
        cli = []
        if args.get("psd_path"):
            cli += ["--psd", args["psd_path"]]
        if args.get("layers_dir"):
            cli += ["--layers-dir", args["layers_dir"]]
        if args.get("out_json"):
            cli += ["--out", args["out_json"]]
        return _run_script("step3b_detect_rig_risks.py", cli, timeout=180)

    if name == "pipeline_prep_arm_hand_assets":
        act = args["action"]
        if act == "prep-arms":
            cli = [
                "prep-arms",
                "--arm-r", args["arm_r"],
                "--arm-l", args["arm_l"],
                "--bbox-r", args["bbox_r"],
                "--bbox-l", args["bbox_l"],
                "--out-dir", args["out_dir"],
            ]
            if args.get("risk_profile"):
                cli += ["--risk-profile", args["risk_profile"]]
            if args.get("joints_r"):
                cli += ["--joints-r", args["joints_r"]]
            if args.get("joints_l"):
                cli += ["--joints-l", args["joints_l"]]
        else:
            cli = [
                "prep-hands",
                "--palm-src", args["palm_src"],
                "--arm-meta", args["arm_meta"],
                "--out-dir", args["out_dir"],
                "--scale", str(args.get("scale", 0.34)),
            ]
            if args.get("dorsal_src"):
                cli += ["--dorsal-src", args["dorsal_src"]]
        return _run_script("step4a_prep_arm_hand_assets.py", cli, timeout=180)

    if name == "pipeline_rig_articulated_arms":
        cli = [
            "--arm-meta", args["arm_meta"],
            "--hand-meta", args["hand_meta"],
            "--topwear-layer", args.get("topwear_layer", "topwear"),
        ]
        if args.get("risk_profile"):
            cli += ["--risk-profile", args["risk_profile"]]
        if args.get("checkout_node"):
            cli += ["--checkout-node", args["checkout_node"]]
        return _run_script("step4b_articulated_arms_hands.py", cli, timeout=600)

    if name == "pipeline_inject_vts_hand_tracking":
        cli = [args["model_dir"], "--profile", args.get("profile", "vts-webcam")]
        if args.get("calibration_json"):
            cli += ["--calibration", args["calibration_json"]]
        if args.get("output_path"):
            cli += ["--output", args["output_path"]]
        return _run_script("step7_vts_hand_tracking.py", cli, timeout=60)

    if name == "pipeline_vts_live_calibrate":
        cli = [
            "--out", args["out_json"],
            "--duration", str(args.get("duration", 12.0)),
            "--port", str(args.get("port", 8001)),
        ]
        return _run_script("step7b_vts_live_calibrate.py", cli, timeout=120)

    if name == "pipeline_rename_validate":
        return _run_script(
            "step5_rename_cubism_model.py",
            ["--model-dir", args["model_dir"], "--name", args["name"]],
            timeout=120,
        )

    if name == "pipeline_generate_vts_icon":
        input_png = args.get("input_png", "")
        if not input_png:
            input_psd = args.get("input_psd", "")
            if not input_psd:
                raise ValueError("Provide either input_png or input_psd.")
            tmp_bust = osp.join(osp.dirname(osp.abspath(args["output_png"])), "_bust_1024_tmp.png")
            bridge.render_bust_from_psd(input_psd, tmp_bust, size=1024)
            input_png = tmp_bust
        cli = [
            "--input-png", input_png,
            "--output-png", args["output_png"],
            "--size", str(args.get("size", 512)),
            "--style", args.get("style", "soft-warm"),
            "--shift-y", str(args.get("shift_y", 14)),
        ]
        if args.get("preview_png"):
            cli += ["--preview-png", args["preview_png"]]
        res = _run_script("step6_generate_vts_icon.py", cli, timeout=120)
        if not args.get("input_png") and osp.isfile(input_png):
            try:
                os.remove(input_png)
            except OSError:
                pass
        return res

    if name == "auto_vtb_save_project_gui":
        return bridge.save_project_in_gui(
            project_file=args.get("project_file", ""),
            wait_timeout=int(args.get("wait_timeout", 90)),
            project_dir=args.get("project_dir", ""),
            model_name=args.get("model_name", ""),
        )

    if name == "pipeline_archive_project":
        return bridge.archive_project_files(
            project_dir=args["project_dir"],
            model_name=args["model_name"],
            hd_psd=args["hd_psd"],
            model_dir=args["model_dir"],
            layers_dir=args.get("layers_dir", ""),
            repair_script=args.get("repair_script", ""),
            psd2live_file=args.get("psd2live_file", ""),
        )

    if name == "pipeline_matte_align_4k":
        cli = [
            "matte-align",
            "--input", args["input_path"],
            "--output", args["output_path"],
            "--ref-left", str(args.get("ref_left", 0)),
            "--ref-top", str(args.get("ref_top", 0)),
            "--white-thr", str(args.get("white_thr", 242)),
            "--chroma-thr", str(args.get("chroma_thr", 16)),
        ]
        if args.get("reference_path"):
            cli += ["--reference", args["reference_path"]]
        if args.get("roi"):
            cli += ["--roi", args["roi"]]
        if args.get("use_sr"):
            cli.append("--use-sr")
        if args.get("meta_json"):
            cli += ["--meta-json", args["meta_json"]]
        if args.get("meta_key"):
            cli += ["--meta-key", args["meta_key"]]
        return _run_script("step4c_mode_d_studio_refinement.py", cli, timeout=300)

    if name == "pipeline_assemble_hd_psd":
        cli = [
            "assemble-hd-psd",
            "--manifest", args["manifest_path"],
            "--output-psd", args["output_psd"],
        ]
        if args.get("base_psd"):
            cli += ["--base-psd", args["base_psd"]]
        if args.get("orig_ref"):
            cli += ["--orig-ref", args["orig_ref"]]
        if args.get("preview_png"):
            cli += ["--preview-png", args["preview_png"]]
        if args.get("enforce_1cc"):
            cli.append("--enforce-1cc")
        return _run_script("step4c_mode_d_studio_refinement.py", cli, timeout=300)

    if name == "pipeline_mode_d_sync_prune":
        return _run_script(
            "step4c_mode_d_studio_refinement.py",
            ["sync-import-prune", "--manifest", args["manifest_path"]],
            timeout=600,
        )

    if name == "pipeline_inject_toggle_mode":
        cli = [
            "inject-toggle-mode",
            "--model-dir", args["model_dir"],
            "--name", args["name"],
            "--param-id", args.get("param_id", "ParamGamepadMode"),
            "--slug", args.get("slug", "gamepad"),
            "--display-name", args.get("display_name", "Gamepad Mode"),
            "--trigger-mod", args.get("trigger_mod", "Alt"),
            "--trigger-key", args.get("trigger_key", "G"),
            "--fade-sec", str(args.get("fade_sec", 0.18)),
        ]
        if args.get("suppress_hand_tracking", True):
            cli.append("--suppress-hand-tracking")
        return _run_script("step4c_mode_d_studio_refinement.py", cli, timeout=60)

    if name == "auto_vtb_export_hw_gui":
        return _run_script(
            "step4c_mode_d_studio_refinement.py",
            ["export-hw-ctrl-g", "--wait-timeout", str(args.get("wait_timeout", 90))],
            timeout=int(args.get("wait_timeout", 90)) + 30,
        )

    if name == "pipeline_compact_psd2live":
        cli = ["compact-psd2live", "--input", args["input_path"]]
        if args.get("output_path"):
            cli += ["--output", args["output_path"]]
        if args.get("keep_views"):
            cli.append("--keep-views")
        if args.get("in_place"):
            cli.append("--in-place")
        return _run_script("step4d_expressions_and_compact.py", cli, timeout=300)

    if name == "pipeline_inject_custom_expressions":
        cli = [
            "inject-expressions",
            "--model-dir", args["model_dir"],
            "--name", args["name"],
            "--preset", args.get("preset", "anime9"),
            "--key-mode", args.get("key_mode", "main"),
            "--trigger-mod", args.get("trigger_mod", "Alt"),
            "--fade-sec", str(args.get("fade_sec", 0.16)),
        ]
        if args.get("spec_json"):
            cli += ["--spec-json", args["spec_json"]]
        if args.get("remove_autovtb_presets", True):
            cli.append("--remove-autovtb-presets")
        if not args.get("add_clear_hotkey", True):
            cli.append("--no-clear-hotkey")
        return _run_script("step4d_expressions_and_compact.py", cli, timeout=60)

    raise ValueError(f"Unknown tool: {name}")


def send_json(obj: dict):
    line = json.dumps(obj, ensure_ascii=False)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def handle_message(msg: dict):
    method = msg.get("method")
    req_id = msg.get("id")

    # Notifications have no id -> do not send a response
    if req_id is None:
        return

    try:
        if method == "initialize":
            proto = msg.get("params", {}).get("protocolVersion", "2024-11-05")
            send_json({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": proto,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "live2d-pipeline", "version": "2.3.0"},
                    "instructions": (
                        "End-to-end 4-mode Live2D Cubism 5 production pipeline MCP server with mode-gated on-demand "
                        "dependency checking (call pipeline_discover_environment(mode=...) AFTER the user picks A/B/C/D "
                        "so unnecessary local modules are never installed). "
                        "Mode A: see-through + 3x SR + classic face/body/physics rig. "
                        "Mode B: see-through + 3x SR + experimental articulated arms & 3-view 10-finger hand tracking. "
                        "Mode C: see-through + 3x SR pre-processing only, then hand off Auto_Vtb GUI for manual rigging. "
                        "Mode D: Nano Banana high-res generative layer splitting (ZERO local see-through or RealESRGAN "
                        "required by default!) -> matte/ECC align -> direct 3840x3840 HD PSD assembly -> immediate "
                        "Auto_Vtb import & downstream rigging/export. Optional add-ons (any mode, opt-in): hotkey-toggled "
                        "pose/prop modes (e.g. Gamepad Mode Alt+G), custom anime expression packs with blink containment "
                        "(pipeline_inject_custom_expressions), and lossless .psd2live history compaction (pipeline_compact_psd2live)."
                    ),
                },
            })
        elif method == "ping":
            send_json({"jsonrpc": "2.0", "id": req_id, "result": {}})
        elif method == "tools/list":
            send_json({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            params = msg.get("params", {})
            tname = params.get("name", "")
            targs = params.get("arguments", {})
            result = dispatch_tool(tname, targs)
            is_err = isinstance(result, dict) and result.get("ok") is False
            send_json({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, indent=2, ensure_ascii=False)}],
                    "isError": is_err,
                },
            })
        else:
            send_json({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })
    except Exception as e:
        send_json({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{
                    "type": "text",
                    "text": json.dumps({"ok": False, "error": str(e), "traceback": traceback.format_exc()[-1500:]}, ensure_ascii=False),
                }],
                "isError": True,
            },
        })


def main():
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as e:
            sys.stderr.write(f"[live2d-pipeline] invalid json: {e}\n")
            sys.stderr.flush()
            continue
        handle_message(msg)


if __name__ == "__main__":
    main()
