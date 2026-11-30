#!/usr/bin/env python3
"""Phase 7B (Optional Mode B Helper): Live VTube Studio Webcam Hand Calibration Recorder.

Zero external dependencies (stdlib RFC 6455 WebSocket client for VTS Public API v1.0 on ws://127.0.0.1:8001).
Records 12-14s of live HandLeft* / HandRight* telemetry while the user holds:
  1. Both open palms level at comfortable face/cheek height (measures L/R PositionY offset!)
  2. Both palms flipping Front -> Back (measures exact HandAngleX Palm & Back thresholds!)
  3. Both wrists tilting inward -> outward (confirms HandAngleZ range & symmetry!)

Outputs a `vts_calibration.json` consumed directly by `step7_vts_hand_tracking.py --calibration`.
"""
import argparse
import base64
import json
import os
import os.path as osp
import socket
import struct
import sys
import time

SCRIPT_DIR = osp.dirname(osp.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from workspace_discovery import discover_vts_token_file

KEYS = [
    "HandLeftFound", "HandRightFound",
    "HandLeftPositionX", "HandRightPositionX",
    "HandLeftPositionY", "HandRightPositionY",
    "HandLeftAngleX", "HandRightAngleX",
    "HandLeftAngleZ", "HandRightAngleZ",
]


class MinimalWS:
    def __init__(self, host="127.0.0.1", port=8001, timeout=60):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET / HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket handshake failed")
            buf += chunk
        if b"101" not in buf.split(b"\r\n")[0]:
            raise RuntimeError(f"Bad WS handshake: {buf[:200]}")

    def send_text(self, text: str):
        payload = text.encode("utf-8")
        mask = os.urandom(4)
        header = bytearray([0x81])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise RuntimeError("WebSocket closed unexpectedly")
            buf.extend(chunk)
        return bytes(buf)

    def recv_text(self) -> str:
        chunks = []
        while True:
            b1, b2 = self._recv_exact(2)
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if masked else None
            data = self._recv_exact(length)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:
                raise RuntimeError("WebSocket closed by server")
            if opcode == 0x9:
                pmask = os.urandom(4)
                phead = bytearray([0x8A, 0x80 | len(data)])
                phead.extend(pmask)
                pmasked = bytes(b ^ pmask[i % 4] for i, b in enumerate(data))
                self.sock.sendall(bytes(phead) + pmasked)
                continue
            if opcode == 0xA:
                continue
            if opcode in (0x1, 0x0):
                chunks.append(data)
                if fin:
                    return b"".join(chunks).decode("utf-8", errors="replace")

    def rpc(self, msg_type: str, data: dict | None = None) -> dict:
        req = {"apiName": "VTubeStudioPublicAPI", "apiVersion": "1.0", "requestID": msg_type, "messageType": msg_type}
        if data is not None:
            req["data"] = data
        self.send_text(json.dumps(req))
        return json.loads(self.recv_text())

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def calibrate(duration: float, out_json: str, port: int = 8001, token_file: str = "") -> dict:
    tok_path = token_file or discover_vts_token_file()
    os.makedirs(osp.dirname(osp.abspath(tok_path)), exist_ok=True)
    ws = MinimalWS("127.0.0.1", port=port, timeout=60)
    token = open(tok_path, "r", encoding="utf-8").read().strip() if osp.isfile(tok_path) else ""
    authed = False
    if token:
        r = ws.rpc("AuthenticationRequest", {"pluginName": "Live2D Auto Pipeline Calibrator", "pluginDeveloper": "live2d-auto-pipeline", "authenticationToken": token})
        authed = bool(r.get("data", {}).get("authenticated"))
    if not authed:
        print("Waiting for VTS plugin permission popup approval...", flush=True)
        tr = ws.rpc("AuthenticationTokenRequest", {"pluginName": "Live2D Auto Pipeline Calibrator", "pluginDeveloper": "live2d-auto-pipeline"})
        token = tr.get("data", {}).get("authenticationToken", "")
        if not token:
            raise RuntimeError(f"VTS token request failed: {tr}")
        with open(tok_path, "w", encoding="utf-8") as f:
            f.write(token)
        ar = ws.rpc("AuthenticationRequest", {"pluginName": "Live2D Auto Pipeline Calibrator", "pluginDeveloper": "live2d-auto-pipeline", "authenticationToken": token})
        if not ar.get("data", {}).get("authenticated"):
            raise RuntimeError(f"VTS authentication failed: {ar}")

    t0 = time.time()
    samples = []
    while time.time() - t0 < duration:
        res = ws.rpc("InputParameterListRequest")
        row = {p["name"]: float(p["value"]) for p in res["data"]["defaultParameters"] if p["name"] in KEYS}
        row["t"] = round(time.time() - t0, 2)
        samples.append(row)
        time.sleep(0.25)
    ws.close()

    # Compute L/R level-height PosY compensation from frames where both hands are visible & upright
    both_y_l = [s["HandLeftPositionY"] for s in samples if s.get("HandLeftFound", 0) > 0.5 and s.get("HandRightFound", 0) > 0.5 and abs(s.get("HandLeftAngleZ", 0)) < 25]
    both_y_r = [s["HandRightPositionY"] for s in samples if s.get("HandLeftFound", 0) > 0.5 and s.get("HandRightFound", 0) > 0.5 and abs(s.get("HandRightAngleZ", 0)) < 25]

    if both_y_l and both_y_r:
        med_l = sorted(both_y_l)[len(both_y_l) // 2]
        med_r = sorted(both_y_r)[len(both_y_r) // 2]
        # Place comfortable cheek height (~med) at ~25 deg of a 90 deg raise over an 8.0-unit span
        l_lo, l_hi = round(med_l - 2.2, 2), round(med_l + 5.8, 2)
        r_lo, r_hi = round(med_r - 2.2, 2), round(med_r + 5.8, 2)
    else:
        l_lo, l_hi = -7.2, 0.8
        r_lo, r_hi = -6.7, 1.3

    ax_vals = [s[k] for s in samples for k in ("HandLeftAngleX", "HandRightAngleX") if s.get(k.replace("AngleX", "Found"), 0) > 0.5]
    ax_lo = round(max(20.0, min(ax_vals) + 12.0), 1) if ax_vals else 25.0
    ax_hi = round(min(152.0, max(ax_vals) - 12.0), 1) if (ax_vals and max(ax_vals) > 120.0) else 148.0

    # Compute L/R PositionX (Red inward -> Blue outward) & symmetric AngleZ (Palm + Back compatible)
    def _px_range(side_k: str, default_rng):
        fk = f"Hand{side_k}Found"
        pk = f"Hand{side_k}PositionX"
        vals = [s[pk] for s in samples if s.get(fk, 0) > 0.5 and pk in s]
        if len(vals) >= 6 and (max(vals) - min(vals)) >= 1.2:
            return [round(min(vals) - 0.6, 2), round(max(vals) + 0.4, 2)]
        return list(default_rng)

    def _az_range(side_k: str, default_rng):
        fk = f"Hand{side_k}Found"
        ak = f"Hand{side_k}AngleZ"
        vals = [abs(s[ak]) for s in samples if s.get(fk, 0) > 0.5 and ak in s]
        if len(vals) >= 6 and max(vals) >= 25.0:
            lim = round(min(50.0, max(32.0, max(vals) + 2.0)), 1)
            return [-lim, lim]
        return list(default_rng)

    calib = {
        "left_pos_y": [l_lo, l_hi],
        "right_pos_y": [r_lo, r_hi],
        "left_pos_x": _px_range("Left", [3.2, 6.8]),
        "right_pos_x": _px_range("Right", [2.4, 6.2]),
        "left_angle_z": _az_range("Left", [-40.0, 40.0]),
        "right_angle_z": _az_range("Right", [-40.0, 40.0]),
        "angle_x_range": [ax_lo, ax_hi],
        "sample_count": len(samples),
    }
    if out_json:
        os.makedirs(osp.dirname(osp.abspath(out_json)), exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(calib, f, ensure_ascii=False, indent=2)
    return calib


def main():
    ap = argparse.ArgumentParser(description="Live VTube Studio webcam hand calibration recorder")
    ap.add_argument("--duration", type=float, default=12.0)
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--out", required=True, help="Output vts_calibration.json path")
    ap.add_argument("--token-file", default="")
    args = ap.parse_args()
    res = calibrate(args.duration, args.out, args.port, args.token_file)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
