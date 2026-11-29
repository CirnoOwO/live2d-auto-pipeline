#!/usr/bin/env python3
"""Lightweight Streamable-HTTP MCP client for Auto_Vtb's built-in psd2live MCP server."""

import json
import os
import socket
import urllib.error
import urllib.request

DEFAULT_MCP_CONFIG = os.environ.get(
    "PSD2LIVE_MCP_CONFIG",
    os.path.join(os.path.expanduser("~"), ".gemini", "config", "mcp_config.json"),
)


def is_port_open(host: str = "127.0.0.1", port: int = 23871, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def load_psd2live_config(config_path: str = DEFAULT_MCP_CONFIG):
    env_url = os.environ.get("PSD2LIVE_MCP_URL")
    env_tok = os.environ.get("PSD2LIVE_MCP_TOKEN")
    if env_url:
        auth = f"Bearer {env_tok}" if env_tok and not env_tok.startswith("Bearer ") else (env_tok or "")
        return env_url, auth
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)["mcpServers"]["psd2live"]
    url = cfg["url"]
    auth = cfg.get("headers", {}).get("Authorization", "")
    return url, auth


class Psd2LiveMCP:
    """Minimal zero-dependency Streamable HTTP client for Auto_Vtb psd2live MCP."""

    def __init__(self, config_path: str = DEFAULT_MCP_CONFIG, timeout: int = 120):
        self.url, self.auth = load_psd2live_config(config_path)
        self.timeout = timeout
        self.session_id = None
        self._req_id = 0
        self.initialize()

    def _post(self, payload: dict, expect_response: bool = True):
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.auth:
            headers["Authorization"] = self.auth
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id

        req = urllib.request.Request(self.url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
            if sid:
                self.session_id = sid
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read().decode("utf-8", errors="replace")
            if not expect_response or not raw.strip():
                return None
            if "text/event-stream" in ctype:
                msgs = []
                for line in raw.splitlines():
                    if line.startswith("data:"):
                        s = line[5:].strip()
                        if s:
                            msgs.append(json.loads(s))
                return msgs[-1] if msgs else None
            return json.loads(raw)

    def initialize(self):
        self._req_id += 1
        res = self._post({
            "jsonrpc": "2.0",
            "id": self._req_id,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "live2d-auto-pipeline", "version": "2.0"},
            },
        })
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, expect_response=False)
        except Exception:
            pass
        return res

    def list_tools(self):
        self._req_id += 1
        res = self._post({"jsonrpc": "2.0", "id": self._req_id, "method": "tools/list", "params": {}})
        return res["result"]["tools"]

    def call(self, name: str, arguments: dict | None = None):
        self._req_id += 1
        res = self._post({
            "jsonrpc": "2.0",
            "id": self._req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        })
        if "error" in res:
            raise RuntimeError(f"MCP error on {name}: {res['error']}")
        result = res["result"]
        if result.get("isError"):
            raise RuntimeError(f"Tool error on {name}: {result}")
        content = result.get("content", [])
        parsed = []
        for item in content:
            if item.get("type") == "text":
                t = item["text"]
                try:
                    parsed.append(json.loads(t))
                except Exception:
                    parsed.append(t)
            else:
                parsed.append(item)
        return parsed[0] if len(parsed) == 1 else parsed

    def get_head(self) -> str:
        return self.call("project_get_state")["historyHeadNodeId"]

    def next_head(self, res) -> str:
        if isinstance(res, dict):
            for k in ("historyHeadNodeId", "headNodeId", "newHistoryHeadNodeId"):
                if res.get(k):
                    return res[k]
        return self.get_head()
