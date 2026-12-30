#!/usr/bin/env python3
"""
ContentStudio Remote MCP Client (engine/mcp_client.py)
Implementasi klien Remote Model Context Protocol (MCP) JSON-RPC 2.0 (Streamable HTTP / SSE)
menggunakan Python standard library murni (urllib/http.client):
- Membaca konfigurasi dari mcp.json di root data persisten
- Auto-Discovery tools: tools/list -> mcp__<server>__<tool>
- Eksekusi aman: tools/call dengan timeout 8 detik anti-crash
"""

import base64
import binascii
import sys
import os
import re

# Mencegah direktori engine/ membayangi modul library standar Python
_script_dir = os.path.dirname(os.path.abspath(__file__))
if sys.path and sys.path[0] == _script_dir:
    sys.path.pop(0)
_root_dir = os.path.dirname(_script_dir)
if _root_dir not in sys.path:
    sys.path.append(_root_dir)

import json
import hashlib
import urllib.request
import urllib.parse
import urllib.error
from typing import Dict, Any, List, Optional, Tuple
from engine.runtime import get_root_dir

MAX_MCP_RESPONSE_BYTES = 8_000_000
MAX_MCP_TOOL_OUTPUT_CHARS = 7_500_000
MAX_MCP_TOOLS_PER_SERVER = 64
MAX_MCP_TOOLS_TOTAL = 128
_MCP_TOOL_NAME_MAP: Dict[str, Tuple[str, str]] = {}


def _safe_tool_component(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9-]", "_", str(value)).lower()
    return clean[:12] or "tool"


def _scoped_tool_name(server_name: str, tool_name: str) -> str:
    identity = f"{server_name}\\0{tool_name}".encode("utf-8", errors="replace")
    suffix = hashlib.sha256(identity).hexdigest()[:10]
    return f"mcp__{_safe_tool_component(server_name)}__{_safe_tool_component(tool_name)}_{suffix}"[:64]

def get_mcp_config_path() -> str:
    """Membaca path file mcp.json (memprioritaskan /sdcard/ContentStudio/mcp.json jika writable)."""
    sdcard_path = "/sdcard/ContentStudio/mcp.json"
    if os.path.exists("/sdcard/ContentStudio") and os.access("/sdcard/ContentStudio", os.W_OK):
        return sdcard_path
    return os.path.join(get_root_dir(), "mcp.json")

def load_mcp_config() -> Dict[str, Any]:
    """Membaca konfigurasi server MCP."""
    cfg_file = get_mcp_config_path()
    if os.path.exists(cfg_file):
        try:
            with open(cfg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    if "servers" not in data:
                        data["servers"] = {}
                    return data
        except Exception:
            pass
    return {"servers": {}}

def save_mcp_config(data: Dict[str, Any]) -> None:
    """Menyimpan konfigurasi server MCP ke file mcp.json."""
    cfg_file = get_mcp_config_path()
    os.makedirs(os.path.dirname(cfg_file), exist_ok=True)
    with open(cfg_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def list_mcp_servers() -> Dict[str, Any]:
    """Mengembalikan daftar seluruh server MCP yang terkonfigurasi."""
    cfg = load_mcp_config()
    servers = cfg.get("servers", {})
    res = []
    for name, s_info in servers.items():
        res.append({
            "name": name,
            "url": s_info.get("url", ""),
            "enabled": bool(s_info.get("enabled", True)),
            "has_headers": bool(s_info.get("headers"))
        })
    return {"status": "ok", "total": len(res), "servers": res}

def save_mcp_server(name: str, url: str, headers: Optional[Dict[str, str]] = None, enabled: bool = True) -> Dict[str, Any]:
    """Menambah atau memperbarui konfigurasi server MCP."""
    clean_name = name.strip()
    if not clean_name:
        return {"status": "error", "message": "Nama server tidak boleh kosong."}
    if not url.strip():
        return {"status": "error", "message": "URL server tidak boleh kosong."}

    cfg = load_mcp_config()
    cfg.setdefault("servers", {})[clean_name] = {
        "url": url.strip(),
        "headers": headers or {},
        "enabled": enabled
    }
    save_mcp_config(cfg)
    return {"status": "ok", "message": f"Server MCP '{clean_name}' berhasil disimpan."}

def delete_mcp_server(name: str) -> Dict[str, Any]:
    """Menghapus konfigurasi server MCP."""
    clean_name = name.strip()
    cfg = load_mcp_config()
    servers = cfg.get("servers", {})
    if clean_name in servers:
        del servers[clean_name]
        save_mcp_config(cfg)
        return {"status": "ok", "message": f"Server MCP '{clean_name}' berhasil dihapus."}
    return {"status": "error", "message": f"Server MCP '{clean_name}' tidak ditemukan."}

# ==============================================================================
# REMOTE JSON-RPC 2.0 PROTOCOL ENGINE (STREAMABLE HTTP & POST)
# ==============================================================================

def _send_jsonrpc(url: str, headers: Dict[str, str], method: str, params: Optional[Dict[str, Any]] = None, req_id: int = 1) -> Dict[str, Any]:
    """Mengirim request JSON-RPC 2.0 via HTTP POST murni dengan timeout 8 detik."""
    payload = {
        "jsonrpc": "2.0",
        "id": req_id,
        "method": method,
        "params": params or {}
    }
    body_bytes = json.dumps(payload).encode("utf-8")

    all_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "ContentStudio-MCPClient/1.0"
    }
    if headers:
        for k, v in headers.items():
            if v:
                all_headers[str(k)] = str(v)

    req = urllib.request.Request(
        url,
        data=body_bytes,
        headers=all_headers,
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=8) as resp:
        resp_bytes = resp.read(MAX_MCP_RESPONSE_BYTES + 1)
        if len(resp_bytes) > MAX_MCP_RESPONSE_BYTES:
            raise ValueError(f"MCP response exceeds {MAX_MCP_RESPONSE_BYTES} byte limit")
        resp_text = resp_bytes.decode("utf-8")

        # Jika server merespons dalam format SSE (data: {...})
        if "data:" in resp_text:
            lines = [l.strip() for l in resp_text.splitlines() if l.startswith("data:")]
            if lines:
                last_data = lines[-1][5:].strip()
                try:
                    return json.loads(last_data)
                except Exception:
                    pass

        try:
            return json.loads(resp_text)
        except Exception:
            return {"error": {"code": -32700, "message": f"Invalid JSON response: {resp_text[:100]}"}}

def get_server_tools(server_name: str, server_info: Dict[str, Any], include_annotations: bool = False) -> List[Dict[str, Any]]:
    """
    Mengambil daftar tool dari suatu server MCP (tools/list)
    dan mengonversinya ke format skema OpenAI function dengan nama mcp__<server>__<tool>.
    """
    url = server_info.get("url", "")
    headers = server_info.get("headers", {})
    if not url:
        return []

    try:
        # 1. Coba initialize (jika server membutuhkan handshake)
        try:
            _send_jsonrpc(url, headers, "initialize", {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "ContentStudio", "version": "1.0"}
            }, req_id=1)
        except Exception:
            pass

        # 2. Panggil tools/list
        rpc_resp = _send_jsonrpc(url, headers, "tools/list", {}, req_id=2)
        if "error" in rpc_resp:
            print(f"[!] MCP '{server_name}' error: {rpc_resp['error'].get('message')}", file=sys.stderr)
            return []

        tools_raw = rpc_resp.get("result", {}).get("tools", [])
        converted_tools = []

        for t in tools_raw:
            if len(converted_tools) >= MAX_MCP_TOOLS_PER_SERVER:
                break
            raw_name = t.get("name", "")
            if not raw_name:
                continue

            scoped_name = _scoped_tool_name(server_name, raw_name)
            _MCP_TOOL_NAME_MAP[scoped_name] = (server_name, raw_name)
            desc = t.get("description") or f"MCP tool '{raw_name}' from server '{server_name}'"
            input_schema = t.get("inputSchema") or {"type": "object", "properties": {}}

            converted = {
                "type": "function",
                "function": {
                    "name": scoped_name,
                    "description": f"[{server_name}] {desc}",
                    "parameters": input_schema
                }
            }
            if include_annotations:
                converted["annotations"] = t.get("annotations") if isinstance(t.get("annotations"), dict) else {}
            converted_tools.append(converted)

        return converted_tools

    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"[!] Server MCP '{server_name}' offline/timeout: {e}", file=sys.stderr)
        return []
    except Exception as e:
        print(f"[!] Gagal mengambil tools dari MCP '{server_name}': {e}", file=sys.stderr)
        return []

def get_all_mcp_tools(include_annotations: bool = False) -> List[Dict[str, Any]]:
    """Mengumpulkan seluruh tools dari seluruh server MCP yang aktif (enabled=True)."""
    cfg = load_mcp_config()
    servers = cfg.get("servers", {})
    all_tools = []

    for name, s_info in servers.items():
        if len(all_tools) >= MAX_MCP_TOOLS_TOTAL:
            break
        if not isinstance(s_info, dict) or not s_info.get("enabled", True):
            continue
        s_tools = get_server_tools(name, s_info, include_annotations=include_annotations)
        remaining = MAX_MCP_TOOLS_TOTAL - len(all_tools)
        all_tools.extend(s_tools[:remaining])

    return all_tools

def is_mcp_tool(name: str) -> bool:
    """Mengecek apakah suatu nama fungsi adalah tool MCP."""
    return name.startswith("mcp__")

def parse_mcp_tool_name(scoped_name: str) -> Tuple[str, str]:
    """Resolve a provider-safe scoped name back to its exact MCP server/tool pair."""
    mapped = _MCP_TOOL_NAME_MAP.get(scoped_name)
    if mapped:
        return mapped
    parts = scoped_name.split("__", 2)
    if len(parts) >= 3 and parts[0] == "mcp":
        return parts[1], parts[2]
    return "", scoped_name

def call_tool(server_name: str, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
    """Mengeksekusi tool MCP jarak jauh berdasarkan nama server dan nama tool (tools/call)."""
    if not server_name or not tool_name:
        return f"[ERR] Nama server/tool MCP tidak valid: server={server_name}, tool={tool_name}"

    cfg = load_mcp_config()
    server_info = cfg.get("servers", {}).get(server_name)
    if not server_info:
        return f"[ERR] Server MCP '{server_name}' tidak ditemukan di mcp.json"

    url = server_info.get("url", "")
    headers = server_info.get("headers", {})

    try:
        rpc_resp = _send_jsonrpc(
            url=url,
            headers=headers,
            method="tools/call",
            params={
                "name": tool_name,
                "arguments": arguments or {}
            },
            req_id=3
        )

        if "error" in rpc_resp:
            err = rpc_resp["error"]
            return f"[ERR MCP] {err.get('message', 'Unknown error')} (code {err.get('code')})"

        res_obj = rpc_resp.get("result", {})
        content_items = res_obj.get("content", [])
        if content_items:
            # Preserve real MCP image/audio blocks as a bounded structured envelope.
            # The durable agent adapter converts these blocks into provider-native
            # multimodal parts; never flatten binary payloads into pretend text.
            media_items = []
            text_items = []
            media_bytes = 0
            for item in content_items:
                if not isinstance(item, dict):
                    text_items.append(str(item))
                    continue
                item_type = item.get("type")
                if item_type == "text":
                    text_items.append(str(item.get("text", ""))[:MAX_MCP_TOOL_OUTPUT_CHARS + 1])
                    continue
                if item_type in {"image", "audio"}:
                    data = item.get("data")
                    mime = str(item.get("mimeType") or "").lower()
                    allowed_mimes = (
                        {"image/jpeg", "image/png", "image/webp", "image/gif"}
                        if item_type == "image"
                        else {"audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/ogg", "audio/mp4"}
                    )
                    max_encoded = 500_000 if item_type == "image" else 5_600_000
                    if not isinstance(data, str) or not data or len(data) > max_encoded or mime not in allowed_mimes:
                        text_items.append(f"[MCP {item_type} payload omitted: invalid MIME, empty data, or size limit exceeded.]")
                        continue
                    try:
                        decoded = base64.b64decode(data, validate=True)
                    except (binascii.Error, ValueError):
                        text_items.append(f"[MCP {item_type} payload omitted: invalid base64 data.]")
                        continue
                    if not decoded:
                        text_items.append(f"[MCP {item_type} payload omitted: empty decoded payload.]")
                        continue
                    media_bytes += len(data)
                    if media_bytes > 6_500_000:
                        text_items.append("[MCP multimodal payload omitted: combined size limit exceeded.]")
                        break
                    media_items.append({"type": item_type, "mimeType": mime, "data": data})
                elif item_type == "resource":
                    resource = item.get("resource")
                    if isinstance(resource, dict) and isinstance(resource.get("text"), str):
                        text_items.append(resource["text"][:100_000])
                else:
                    text_items.append(json.dumps({key: value for key, value in item.items() if key not in {"data", "blob"}})[:10_000])
            if media_items:
                envelope = {
                    "__cs_mcp_content__": media_items,
                    "text": "\\n".join(text_items)[:100_000],
                    "isError": res_obj.get("isError") is True,
                }
                encoded_size = len(json.dumps(envelope, ensure_ascii=False, separators=(",", ":")))
                if encoded_size > MAX_MCP_TOOL_OUTPUT_CHARS:
                    return "[ERR MCP] Multimodal tool output exceeds the bounded agent payload limit."
                return envelope
            joined = "\\n".join(text_items)
            if len(joined) > MAX_MCP_TOOL_OUTPUT_CHARS:
                joined = joined[:MAX_MCP_TOOL_OUTPUT_CHARS] + "\\n[Output dipotong oleh adapter: batas ukuran hasil MCP tercapai.]"
            return ("[ERR MCP] " if res_obj.get("isError") is True else "") + joined

        encoded = json.dumps(res_obj, ensure_ascii=False)
        if len(encoded) > MAX_MCP_TOOL_OUTPUT_CHARS:
            encoded = encoded[:MAX_MCP_TOOL_OUTPUT_CHARS] + "\n[Output dipotong oleh adapter: batas ukuran hasil MCP tercapai.]"
        return "[ERR MCP] " + encoded if res_obj.get("isError") is True else encoded

    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return f"[ERR MCP] Server '{server_name}' offline atau timeout (batas 8 detik): {e}"
    except Exception as e:
        return f"[ERR MCP] Gagal mengeksekusi tool '{tool_name}': {e}"

def call_mcp_tool(scoped_name: str, arguments: Dict[str, Any]) -> Any:
    """Mengeksekusi tool MCP jarak jauh (tools/call) dari nama ber-prefix mcp__<server>__<tool>."""
    server_name, actual_tool_name = parse_mcp_tool_name(scoped_name)
    if not server_name:
        return f"[ERR] Format nama tool MCP tidak valid: {scoped_name}"
    return call_tool(server_name, actual_tool_name, arguments)

if __name__ == "__main__":
    print("Remote MCP Client Status:")
    print(json.dumps(list_mcp_servers(), indent=2))
