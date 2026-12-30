#!/usr/bin/env python3
"""
ContentStudio Unified Multi-Engine Agent Hub (V3.7)

Satu pintu untuk 12 provider gratis:
- Smart Auto Router berbasis tugas (task_router)
- Zero-loss context handoff (context_manager)
- Live quota tracking (usage_tracker)
- Multimodal native: Gemini inlineData & OpenAI-compatible image_url
- CLI agent Antigravity/Cline menerima blok [SESSION HANDOFF]
- Auto-fallback saat 429/402/503/timeout, dengan [META] ke stderr
"""

import os
import sys

# Cegah engine/ membayangi modul stdlib 'operator' saat dijalankan langsung.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if sys.path and sys.path[0] == _SCRIPT_DIR:
    sys.path.pop(0)
_ROOT_DIR = os.path.dirname(_SCRIPT_DIR)
if _ROOT_DIR not in sys.path:
    sys.path.append(_ROOT_DIR)


import base64
import copy
import http.client
import json
import mimetypes
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple


from engine import context_manager as cm
from engine import provider_config as pc
from engine import task_router as tr
from engine import usage_tracker as ut

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic")
VIDEO_EXTENSIONS = (".mp4", ".mov", ".mkv", ".webm", ".avi")
DIRECT_MEDIA_URL_EXTENSIONS = frozenset(
    IMAGE_EXTENSIONS + VIDEO_EXTENSIONS + (
        ".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg", ".opus",
    )
)
MAX_LOOP = 24
MAX_TOOL_ARGUMENT_REPAIR_ATTEMPTS = 2
MAX_IMAGE_BYTES = 6 * 1024 * 1024
RESIZE_TARGET_BYTES = 1_500_000

# Batas waktu per pemeriksaan provider. Jumlah kandidat mengikuti katalog
# aktif; setiap kandidat tetap memiliki timeout sendiri.
AUTO_PROBE_TIMEOUT_SECONDS = 20

# Reset stream in-band: penanda ini mengalir melalui stdout (urutan terjamin
# terhadap delta) sehingga bridge mengosongkan teks parsial sesi sebelum
# jawaban fallback dikirim.
STREAM_RESET_MARKER = "\x1e[RESET]\x1e"

# Tier 0: deteksi URL nyata sebelum LLM menebak isi channel/video/artikel.
URL_PATTERN = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
PREFETCH_URL_LIMIT = 4
PREFETCH_STAGE_TIMEOUT_SECONDS = 20
PREFETCH_SUMMARY_TIMEOUT_SECONDS = 30
PREFETCH_RAW_COMPRESS_THRESHOLD = 6000


class HubError(Exception):
    def __init__(self, status: int, message: str, provider: str = "", retry_after: int = 0):
        super().__init__(message)
        self.status = int(status or 0)
        self.provider = provider
        self.retry_after = int(retry_after or 0)

def _mark_tool_execution_started(exc: Exception) -> None:
    """Prevent provider fallback from replaying a prompt after a tool has run."""
    try:
        setattr(exc, "_contentstudio_tool_execution_started", True)
    except Exception:
        pass



def _emit_think(message: str) -> None:
    try:
        print(f"[THINK] {message}", file=sys.stderr, flush=True)
    except Exception:
        pass


def _emit_step(message: str) -> None:
    try:
        print(f"[STEP] {message}", file=sys.stderr, flush=True)
    except Exception:
        pass


def _ensure_agent_ytdlp_ready(
    token_reader: Optional[Callable[[], Optional[str]]] = None,
    connection_factory: Optional[Callable[..., Any]] = None,
) -> str:
    """Install yt-dlp through the authenticated local Bridge before an agent search.

    The Bridge owns updater execution and verifies the downloaded executable after
    its installer process exits. The one-shot fd-3 credential remains in the shared
    operator module cache and is never copied into environment variables or child argv.
    """
    home = os.path.expanduser(os.environ.get("HOME") or "~")
    ytdlp_path = os.path.join(home, ".cache", "bin", "yt-dlp")
    if os.path.isfile(ytdlp_path) and os.access(ytdlp_path, os.X_OK):
        return ytdlp_path

    if token_reader is None:
        main_module = sys.modules.get("__main__")
        candidate = getattr(main_module, "_read_bridge_cli_token", None)
        token_reader = candidate if callable(candidate) else None
    if token_reader is None:
        raise RuntimeError("Kanal autentikasi Bridge tidak tersedia untuk menyiapkan yt-dlp.")
    token = token_reader()
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise RuntimeError("Kanal autentikasi Bridge tidak tersedia untuk menyiapkan yt-dlp.")

    raw_port = os.environ.get("BRIDGE_PORT") or os.environ.get("PORT") or "18950"
    try:
        port = int(raw_port)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Port Bridge lokal tidak valid.") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("Port Bridge lokal tidak valid.")

    factory = connection_factory or http.client.HTTPConnection
    connection = factory("127.0.0.1", port, timeout=100)
    try:
        connection.request(
            "POST",
            "/media/update-ytdlp",
            body=b"",
            headers={
                "Authorization": "Bearer " + token,
                "Content-Length": "0",
            },
        )
        response = connection.getresponse()
        payload = response.read(64 * 1024 + 1)
        if len(payload) > 64 * 1024 or response.status != 200:
            raise RuntimeError("Bridge gagal menyiapkan yt-dlp; pembaruan dibatalkan.")
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError("Bridge lokal tidak dapat menyiapkan yt-dlp.") from exc
    finally:
        try:
            connection.close()
        except Exception:
            pass

    try:
        result = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Respons pembaruan yt-dlp dari Bridge tidak valid.") from exc
    if not isinstance(result, dict) or result.get("status") != "ok":
        raise RuntimeError("Bridge tidak mengonfirmasi pembaruan yt-dlp.")
    version = str(result.get("version") or "")
    if not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}(?:\.\d+)?", version):
        raise RuntimeError("Bridge tidak mengonfirmasi versi yt-dlp yang valid.")
    if not os.path.isfile(ytdlp_path) or not os.access(ytdlp_path, os.X_OK):
        raise RuntimeError("Binary yt-dlp tidak tersedia setelah pembaruan Bridge.")
    return ytdlp_path


def _emit_meta(meta: Dict[str, Any]) -> None:
    try:
        print("[META] " + json.dumps(meta, ensure_ascii=False), file=sys.stderr, flush=True)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Multimodal helpers
# ---------------------------------------------------------------------------

def _ffmpeg_bin() -> Optional[str]:
    env_bin = os.environ.get("FFMPEG_BIN")
    if env_bin and os.path.isfile(env_bin) and os.access(env_bin, os.X_OK):
        return env_bin
    found = shutil.which("ffmpeg")
    if found:
        return found
    home = os.path.expanduser(os.environ.get("HOME") or "~")
    prefix = os.environ.get("PREFIX", "").strip()
    candidates = [
        os.path.join(prefix, "bin", "ffmpeg") if prefix else "",
        os.path.join(home, ".cache", "bin", "ffmpeg"),
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _resize_image(path: str) -> str:
    """Kompres gambar sebelum batas payload diterapkan; output memakai nama unik."""
    if os.path.getsize(path) <= RESIZE_TARGET_BYTES:
        return path
    try:
        from PIL import Image
        img = Image.open(path)
        if max(img.size) > 1600:
            img.thumbnail((1600, 1600))
        out_dir = os.path.join(tempfile.gettempdir(), "contentstudio_vision")
        os.makedirs(out_dir, exist_ok=True)
        fd, out = tempfile.mkstemp(prefix="image_", suffix=".jpg", dir=out_dir)
        os.close(fd)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        quality = 82
        while quality >= 35:
            img.save(out, "JPEG", quality=quality, optimize=True)
            if os.path.getsize(out) <= RESIZE_TARGET_BYTES:
                return out
            quality -= 8
        return out
    except Exception as exc:
        raise HubError(415, f"Gambar tidak dapat dikompresi untuk analisis: {exc}") from exc


def make_contact_sheet(video_path: str) -> Optional[str]:
    """Buat contact sheet 3x3 dengan output unik agar attachment paralel tidak saling menimpa."""
    ffmpeg = _ffmpeg_bin()
    if not ffmpeg or not os.path.isfile(video_path):
        return None
    out_dir = os.path.join(tempfile.gettempdir(), "contentstudio_vision")
    try:
        os.makedirs(out_dir, exist_ok=True)
        fd, out = tempfile.mkstemp(prefix="video_sheet_", suffix=".jpg", dir=out_dir)
        os.close(fd)
        os.unlink(out)
        vf = "fps=1/2,scale=480:-1:force_original_aspect_ratio=decrease,tile=3x3"
        cmd = [ffmpeg, "-y", "-i", video_path, "-vf", vf, "-frames:v", "1", "-q:v", "3", out]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode == 0 and os.path.isfile(out) and os.path.getsize(out) > 1024:
            return out
        try:
            os.unlink(out)
        except OSError:
            pass
    except Exception:
        return None
    return None


def encode_attachment(path: str) -> Dict[str, Any]:
    """Encode attachment or fail explicitly; never silently drop user-provided content."""
    if not path or not os.path.isfile(path):
        raise HubError(400, "Lampiran tidak ditemukan atau bukan file biasa")
    ext = os.path.splitext(path)[1].lower()
    original_size = os.path.getsize(path)
    if original_size <= 0:
        raise HubError(400, f"Lampiran {os.path.basename(path)} kosong")
    if original_size > 25 * 1024 * 1024:
        raise HubError(413, f"Lampiran {os.path.basename(path)} melebihi batas upload 25 MiB")

    source = path
    frames: List[str] = []
    if ext in VIDEO_EXTENSIONS:
        sheet = make_contact_sheet(path)
        if not sheet:
            raise HubError(415, f"Video {os.path.basename(path)} tidak dapat dianalisis: FFmpeg tidak tersedia atau gagal membuat contact sheet")
        source = _resize_image(sheet)
        frames = [sheet]
        mime = "image/jpeg"
    elif ext in IMAGE_EXTENSIONS:
        source = _resize_image(path)
        mime = mimetypes.guess_type(path)[0] or "image/jpeg"
        if not mime.startswith("image/"):
            raise HubError(415, f"Format gambar {ext or '(tanpa ekstensi)'} tidak didukung")
    else:
        raise HubError(415, f"Format lampiran {ext or '(tanpa ekstensi)'} belum didukung untuk analisis AI")

    if os.path.getsize(source) > MAX_IMAGE_BYTES:
        raise HubError(413, f"Lampiran {os.path.basename(path)} tetap terlalu besar setelah kompresi (maksimum 6 MiB)")
    try:
        with open(source, "rb") as f:
            raw = f.read(MAX_IMAGE_BYTES + 1)
    except OSError as exc:
        raise HubError(400, f"Lampiran {os.path.basename(path)} tidak dapat dibaca: {exc}") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise HubError(413, f"Lampiran {os.path.basename(path)} gagal memenuhi batas payload 6 MiB")
    b64 = base64.b64encode(raw).decode("ascii")
    return {
        "path": path,
        "source": source,
        "kind": "video" if ext in VIDEO_EXTENSIONS else "image",
        "mime": mime,
        "base64": b64,
        "data_url": f"data:{mime};base64,{b64}",
        "frames": frames,
    }


def prepare_attachments(paths: Optional[List[str]]) -> List[Dict[str, Any]]:
    prepared = []
    for path in paths or []:
        prepared.append(encode_attachment(path))
    return prepared


def build_vision_content(provider: str, text: str, attachments: Optional[List[str]]) -> Dict[str, Any]:
    """Payload visual siap pakai: Gemini inlineData atau OpenAI image_url."""
    prepared = prepare_attachments(attachments)
    images = [p for p in prepared if p.get("base64")]
    if attachments and len(images) != len(attachments):
        raise HubError(400, "Tidak semua lampiran berhasil disiapkan; permintaan AI dibatalkan agar isi lampiran tidak diabaikan")
    if (provider or "").lower() == "gemini":
        parts: List[Dict[str, Any]] = [{"text": text}]
        for item in images:
            parts.append({"inlineData": {"mimeType": item["mime"], "data": item["base64"]}})
        return {"parts": parts, "images": len(images), "prepared": prepared}
    content: List[Dict[str, Any]] = [{"type": "text", "text": text}]
    for item in images:
        content.append({"type": "image_url", "image_url": {"url": item["data_url"]}})
    return {"content": content, "images": len(images), "prepared": prepared}


# ---------------------------------------------------------------------------
# Reasoning extractor
# ---------------------------------------------------------------------------

def extract_reasoning(text: str, reasoning_content: str = "") -> Tuple[str, str]:
    """Pisahkan  (DeepSeek/R1) dari jawaban final."""
    raw = str(text or "")
    thoughts: List[str] = []

    def _capture(match: re.Match) -> str:
        thoughts.append(match.group(1).strip())
        return ""

    clean = re.sub(r"<think(?:ing)?>([\s\S]*?)</think(?:ing)?>", _capture, raw, flags=re.IGNORECASE)
    clean = re.sub(r"<think(?:ing)?>[\s\S]*$", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"</think(?:ing)?>", "", clean, flags=re.IGNORECASE).strip()
    if reasoning_content and str(reasoning_content).strip():
        thoughts.insert(0, str(reasoning_content).strip())
    return clean.strip(), "\n".join(t for t in thoughts if t)


# ---------------------------------------------------------------------------
# HTTP adapters
# ---------------------------------------------------------------------------

def _headers_for(provider: str, key: str, model: str) -> Dict[str, str]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if key and key != "cli":
        if provider == "gemini":
            headers["x-goog-api-key"] = key
        else:
            headers["Authorization"] = f"Bearer {key}"
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://contentstudio.local"
        headers["X-Title"] = "ContentStudio V3.7"
    if provider in pc.NO_AUTH_PROVIDERS:
        headers["X-Title"] = "ContentStudio"
    return headers


def _endpoint(provider: str, model: str, cfg: Dict[str, Any], stream: bool = False) -> Tuple[str, Dict[str, str]]:
    key = pc.resolve_key(provider, cfg)
    base = pc.resolve_base_url(provider, cfg).rstrip("/")
    headers = _headers_for(provider, key, model)
    if provider == "gemini":
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return f"{base}/models/{model}:{action}", headers
    if not base:
        raise HubError(0, "Base URL provider kosong", provider)
    return f"{base}/chat/completions", headers


def _headers_to_dict(headers: Any) -> Dict[str, str]:
    try:
        return {str(k): str(v) for k, v in headers.items()}
    except Exception:
        return {}


def _raise_for_http(provider: str, exc: "urllib.error.HTTPError") -> None:
    status = int(getattr(exc, "code", 0) or 0)
    retry_after = 0
    try:
        retry_after = int(exc.headers.get("retry-after") or 0)
    except Exception:
        retry_after = 0
    try:
        body = exc.read().decode("utf-8", errors="replace")[:400]
    except Exception:
        body = ""
    raise HubError(status, body or f"HTTP {status}", provider, retry_after)


def _post_json(provider: str, url: str, headers: Dict[str, str],
               payload: Dict[str, Any], timeout: float = 180.0,
               model: str = "") -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ut.update_from_headers(provider, _headers_to_dict(resp.headers), model=model)
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        try:
            ut.update_from_headers(provider, _headers_to_dict(exc.headers), model=model)
        except Exception:
            pass
        _raise_for_http(provider, exc)
    except Exception as exc:
        raise HubError(0, f"Koneksi gagal: {exc}", provider)
    try:
        return json.loads(body)
    except Exception:
        raise HubError(0, f"Respons bukan JSON valid: {body[:200]}", provider)


def _raise_if_stream_error(provider: str, event: Dict[str, Any]) -> None:
    """Convert provider error chunks into a real failure, never an empty success."""
    error = event.get("error")
    choices = event.get("choices") or []
    finish_reason = ""
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        finish_reason = str(choices[0].get("finish_reason") or "").strip().lower()

    if isinstance(error, dict):
        message = str(error.get("message") or error.get("detail") or "Provider melaporkan error saat streaming.")
        raw_status = error.get("status") or error.get("http_status") or error.get("code")
        try:
            status = int(raw_status)
        except (TypeError, ValueError):
            code = str(raw_status or "").lower()
            status = 429 if "rate" in code or "quota" in code else (
                400 if "invalid" in code or "context" in code else 502
            )
        if status < 400 or status > 599:
            status = 502
        raise HubError(status, message[:500], provider)
    if error:
        raise HubError(502, str(error)[:500], provider)
    if finish_reason == "error":
        raise HubError(502, "Provider mengakhiri stream dengan finish_reason=error tanpa detail.", provider)


def _post_sse(provider: str, url: str, headers: Dict[str, str],
              payload: Dict[str, Any], timeout: float = 300.0,
              terminal_check: Optional[Callable[[Dict[str, Any]], bool]] = None,
              model: str = ""):
    """Baca SSE, teruskan heartbeat provider, dan tolak EOF tanpa terminal event."""
    data = json.dumps(payload).encode("utf-8")
    send_headers = dict(headers)
    send_headers["Accept"] = "text/event-stream"
    req = urllib.request.Request(url, data=data, headers=send_headers, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        try:
            ut.update_from_headers(provider, _headers_to_dict(exc.headers), model=model)
        except Exception:
            pass
        _raise_for_http(provider, exc)
    except Exception as exc:
        raise HubError(0, f"Koneksi gagal: {exc}", provider)
    with resp:
        try:
            ut.update_from_headers(provider, _headers_to_dict(resp.headers), model=model)
        except Exception:
            pass
        ctype = str(resp.headers.get("content-type") or "").lower()
        if "text/event-stream" not in ctype:
            # Some compatible endpoints return a single JSON document even
            # when the caller requested streaming. Preserve that valid path.
            body = resp.read().decode("utf-8", errors="replace")
            try:
                obj = json.loads(body)
            except Exception:
                raise HubError(0, f"Respons streaming tidak valid: {body[:200]}", provider)
            if isinstance(obj, dict):
                _raise_if_stream_error(provider, obj)
                yield obj
            return

        terminal_received = False
        last_heartbeat_at = 0.0
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            if line.startswith(":"):
                # OpenRouter sends SSE comments while a model/provider is still
                # processing. Relay a throttled progress event so Bridge's idle
                # watchdog does not terminate a healthy in-flight generation.
                now = time.monotonic()
                if now - last_heartbeat_at >= 10.0:
                    last_heartbeat_at = now
                    _emit_step(f"{provider} masih memproses respons dari server.")
                continue
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                terminal_received = True
                break
            try:
                obj = json.loads(chunk)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue

            _raise_if_stream_error(provider, obj)
            is_terminal = bool(terminal_check(obj)) if terminal_check else False
            if is_terminal:
                terminal_received = True
            yield obj
            if is_terminal:
                break

        if not terminal_received:
            raise HubError(
                0,
                "Stream provider terputus sebelum penanda selesai; jawaban tidak lengkap dan dapat dicoba ulang.",
                provider,
            )


class _StreamCleaner:
    """Saring blok penalaran agar tidak bocor ke stdout saat streaming."""

    OPEN = re.compile(r"<think(?:ing)?>", re.IGNORECASE)
    CLOSE = re.compile(r"</think(?:ing)?>", re.IGNORECASE)

    def __init__(self) -> None:
        self.buffer = ""
        self.in_think = False
        self.thoughts: List[str] = []

    def feed(self, text: str) -> str:
        self.buffer += str(text or "")
        out: List[str] = []
        while self.buffer:
            if self.in_think:
                match = self.CLOSE.search(self.buffer)
                if not match:
                    break
                self.thoughts.append(self.buffer[:match.start()])
                self.buffer = self.buffer[match.end():]
                self.in_think = False
                continue
            match = self.OPEN.search(self.buffer)
            if match:
                out.append(self.buffer[:match.start()])
                self.buffer = self.buffer[match.end():]
                self.in_think = True
                continue
            keep = 0
            for size in range(min(len(self.buffer), 10), 0, -1):
                tail = self.buffer[-size:]
                if "<think".startswith(tail) or "<thinking".startswith(tail):
                    keep = size
                    break
            cut = len(self.buffer) - keep
            if cut > 0:
                out.append(self.buffer[:cut])
            self.buffer = self.buffer[cut:] if keep else ""
            break
        return "".join(out)

    def finish(self) -> str:
        if self.in_think:
            self.thoughts.append(self.buffer)
            self.buffer = ""
            return ""
        tail = self.buffer
        self.buffer = ""
        return tail

    def reasoning(self) -> str:
        return "\n".join(t.strip() for t in self.thoughts if t.strip())


def _decode_tool_call_arguments(raw_args: Any, provider: str, tool_name: str) -> Dict[str, Any]:
    """Decode provider arguments without executing or coercing an invalid payload."""
    name = str(tool_name or "").strip()
    if not name:
        raise HubError(502, f"{provider} mengirim tool call tanpa nama fungsi.", provider)

    if isinstance(raw_args, dict):
        arguments = raw_args
    elif isinstance(raw_args, str):
        if not raw_args.strip():
            raise HubError(502, f"{provider} mengirim argumen kosong untuk tool {name}.", provider)
        try:
            arguments = json.loads(raw_args)
        except json.JSONDecodeError as exc:
            raise HubError(
                502,
                f"{provider} mengirim argumen JSON tidak valid untuk tool {name}.",
                provider,
            ) from exc
    elif raw_args is None:
        raise HubError(
            502,
            f"{provider} mengirim format argumen tidak valid untuk tool {name}.",
            provider,
        )
    else:
        # Gemini can hand parsed JSON values directly; the object check below
        # rejects arrays/scalars explicitly.
        arguments = raw_args

    if not isinstance(arguments, dict):
        raise HubError(
            502,
            f"{provider} mengirim argumen tool {name} yang bukan object JSON.",
            provider,
        )
    return arguments


def _validate_tool_call_arguments(
    arguments: Dict[str, Any],
    provider: str,
    tool_name: str,
    tool_schemas: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """Validate a decoded tool call against the exact active surface schema."""
    schemas = TOOL_SCHEMAS if tool_schemas is None else tool_schemas
    name = str(tool_name or "").strip()
    if not name:
        raise HubError(502, f"{provider} mengirim tool call tanpa nama fungsi.", provider)

    function_schema = next(
        (
            item.get("function")
            for item in schemas
            if (item.get("function") or {}).get("name") == name
        ),
        None,
    )
    if not isinstance(function_schema, dict):
        raise HubError(502, f"{provider} meminta tool yang tidak terdaftar: {name}.", provider)

    parameters = function_schema.get("parameters") or {}
    properties = parameters.get("properties") or {}
    required = parameters.get("required") or []
    received = ", ".join(
        f"{key}:{type(value).__name__}"
        for key, value in sorted(arguments.items())[:8]
    ) or "(kosong)"
    missing = [key for key in required if key not in arguments]
    if missing:
        raise HubError(
            502,
            f"{provider} tidak mengirim parameter wajib untuk tool {name}: "
            f"{', '.join(missing)}. Parameter diterima: {received}.",
            provider,
        )

    if parameters.get("additionalProperties") is False:
        unexpected = sorted(key for key in arguments if key not in properties)
        if unexpected:
            raise HubError(
                502,
                f"{provider} mengirim parameter yang tidak diizinkan untuk tool {name}: "
                f"{', '.join(unexpected)}. Parameter diterima: {received}.",
                provider,
            )

    for key, value in arguments.items():
        rule = properties.get(key)
        if not isinstance(rule, dict):
            continue
        expected = rule.get("type")
        allowed = rule.get("enum")
        if allowed is not None and value not in allowed:
            raise HubError(
                502,
                f"{provider} mengirim nilai parameter {key} yang tidak diizinkan untuk tool {name}.",
                provider,
            )
        valid = True
        if expected == "string":
            valid = isinstance(value, str)
        elif expected == "array":
            valid = isinstance(value, list)
            item_type = (rule.get("items") or {}).get("type")
            if valid and item_type == "string":
                valid = all(isinstance(item, str) for item in value)
        elif expected == "object":
            valid = isinstance(value, dict)
        elif expected == "integer":
            valid = isinstance(value, int) and not isinstance(value, bool)
        elif expected == "number":
            valid = isinstance(value, (int, float)) and not isinstance(value, bool)
        elif expected == "boolean":
            valid = isinstance(value, bool)
        if not valid:
            raise HubError(
                502,
                f"{provider} mengirim tipe parameter {key} yang tidak valid untuk tool {name}.",
                provider,
            )


def _parse_tool_call_record(raw_args: Any, provider: str, tool_name: str) -> Tuple[Dict[str, Any], str]:
    """Return valid JSON arguments plus a repairable schema error, if any."""
    arguments = _decode_tool_call_arguments(raw_args, provider, tool_name)
    try:
        _validate_tool_call_arguments(arguments, provider, tool_name)
        return arguments, ""
    except HubError as exc:
        return arguments, str(exc)


def _parse_tool_call_arguments(raw_args: Any, provider: str, tool_name: str) -> Dict[str, Any]:
    """Strict parser retained for callers/tests that require schema-valid arguments."""
    arguments = _decode_tool_call_arguments(raw_args, provider, tool_name)
    _validate_tool_call_arguments(arguments, provider, tool_name)
    return arguments

def _stream_openai(url: str, headers: Dict[str, str], payload: Dict[str, Any],
                   provider: str, on_delta: Optional[Callable[[str], None]] = None,
                   model: str = "") -> Dict[str, Any]:
    cleaner = _StreamCleaner()
    content_parts: List[str] = []
    reasoning_parts: List[str] = []
    tool_map: Dict[int, Dict[str, Any]] = {}
    tokens = 0
    model = ""

    def emit(chunk: str) -> None:
        if not chunk:
            return
        content_parts.append(chunk)
        if on_delta:
            try:
                on_delta(chunk)
            except Exception:
                pass

    for event in _post_sse(provider, url, headers, payload, model=model):
        model = str(event.get("model") or model)
        usage = event.get("usage") or {}
        if usage:
            tokens = int(usage.get("total_tokens") or tokens)
        for choice in event.get("choices") or []:
            delta = choice.get("delta") or choice.get("message") or {}
            reasoning = delta.get("reasoning_content") or delta.get("reasoning")
            if reasoning:
                reasoning_parts.append(str(reasoning))
            text = delta.get("content")
            if isinstance(text, list):
                text = " ".join(str(p.get("text") or "") for p in text if isinstance(p, dict))
            if text:
                emit(cleaner.feed(str(text)))
            for call in delta.get("tool_calls") or []:
                idx = int(call.get("index") or 0)
                slot = tool_map.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                if call.get("id"):
                    slot["id"] = str(call["id"])
                fn = call.get("function") or {}
                if fn.get("name"):
                    slot["name"] = str(fn["name"])
                if fn.get("arguments"):
                    slot["arguments"] += str(fn["arguments"])
    emit(cleaner.finish())
    tool_calls = []
    for idx in sorted(tool_map):
        slot = tool_map[idx]
        name = str(slot.get("name") or "").strip()
        args, validation_error = _parse_tool_call_record(slot.get("arguments"), provider, name)
        tool_calls.append({
            "id": slot.get("id") or f"call_{idx + 1}",
            "name": name,
            "arguments": args,
            "validation_error": validation_error,
        })
    return {
        "content": "".join(content_parts).strip(),
        "reasoning": "\n".join(reasoning_parts) + (("\n" + cleaner.reasoning()) if cleaner.reasoning() else ""),
        "tool_calls": tool_calls,
        "tokens": tokens,
        "model": model,
    }


def _gemini_stream_terminal_event(event: Dict[str, Any]) -> bool:
    """Gemini marks a completed candidate with finishReason; CONTINUATION is not terminal."""
    feedback = event.get("promptFeedback") or {}
    if feedback.get("blockReason"):
        return True
    candidates = event.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return False
    reasons = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            return False
        reason = str(candidate.get("finishReason") or "").strip().upper()
        if not reason or reason == "CONTINUATION":
            return False
        reasons.append(reason)
    return bool(reasons)


def _stream_gemini(url: str, headers: Dict[str, str], payload: Dict[str, Any],
                   on_delta: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    cleaner = _StreamCleaner()
    content_parts: List[str] = []
    tool_calls: List[Dict[str, Any]] = []
    native_parts: List[Dict[str, Any]] = []
    native_role = "model"
    tokens = 0
    model = ""

    def emit(chunk: str) -> None:
        if not chunk:
            return
        content_parts.append(chunk)
        if on_delta:
            try:
                on_delta(chunk)
            except Exception:
                pass

    for event in _post_sse(
        "gemini", url, headers, payload,
        terminal_check=_gemini_stream_terminal_event,
    ):
        block_reason = str((event.get("promptFeedback") or {}).get("blockReason") or "").strip()
        if block_reason:
            raise HubError(400, f"Gemini memblokir permintaan: {block_reason}", "gemini")
        usage = event.get("usageMetadata") or {}
        if usage:
            tokens = int(usage.get("totalTokenCount") or tokens)
        for cand in event.get("candidates") or []:
            model = str(cand.get("modelVersion") or model)
            candidate_content = cand.get("content") or {}
            candidate_role = str(candidate_content.get("role") or "").strip()
            if candidate_role:
                native_role = candidate_role
            for part in candidate_content.get("parts") or []:
                if not isinstance(part, dict):
                    continue
                native_parts.append(dict(part))
                if isinstance(part.get("text"), str):
                    emit(cleaner.feed(part["text"]))
                fc = part.get("functionCall")
                if isinstance(fc, dict):
                    name = str(fc.get("name") or "").strip()
                    arguments, validation_error = _parse_tool_call_record(fc.get("args"), "gemini", name)
                    tool_calls.append({
                        "id": f"gemini_{len(tool_calls) + 1}",
                        "name": name,
                        "arguments": arguments,
                        "validation_error": validation_error,
                        "native_part": dict(part),
                    })
    emit(cleaner.finish())
    return {
        "content": "".join(content_parts).strip(),
        "reasoning": cleaner.reasoning(),
        "tool_calls": tool_calls,
        "native_content": {"role": native_role, "parts": native_parts},
        "tokens": tokens,
        "model": model,
    }


def _parse_gemini_response(data: Dict[str, Any]) -> Dict[str, Any]:
    candidates = data.get("candidates") or []
    cand = candidates[0] if candidates else {}
    native_content = dict(cand.get("content") or {})
    parts = native_content.get("parts") or []
    native_content["parts"] = [
        dict(part) if isinstance(part, dict) else part
        for part in parts
    ]
    texts, tool_calls = [], []
    for part in parts:
        if isinstance(part.get("text"), str):
            texts.append(part["text"])
        fc = part.get("functionCall")
        if isinstance(fc, dict):
            name = str(fc.get("name") or "").strip()
            arguments, validation_error = _parse_tool_call_record(fc.get("args"), "gemini", name)
            tool_calls.append({
                "id": f"gemini_{len(tool_calls) + 1}",
                "name": name,
                "arguments": arguments,
                "validation_error": validation_error,
                "native_part": dict(part),
            })
    usage = data.get("usageMetadata") or {}
    return {
        "content": "\n".join(texts).strip(),
        "tool_calls": tool_calls,
        "native_content": native_content,
        "tokens": int(usage.get("totalTokenCount") or 0),
        "model": str(cand.get("modelVersion") or ""),
    }


def _parse_openai_response(data: Dict[str, Any]) -> Dict[str, Any]:
    choices = data.get("choices") or []
    msg = (choices[0].get("message") if choices else {}) or {}
    content = msg.get("content") or ""
    if isinstance(content, list):
        content = " ".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
    reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
    tool_calls = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        name = str(fn.get("name") or "").strip()
        args, validation_error = _parse_tool_call_record(fn.get("arguments"), "openai-compatible provider", name)
        tool_calls.append({
            "id": tc.get("id") or f"call_{len(tool_calls) + 1}",
            "name": name,
            "arguments": args,
            "validation_error": validation_error,
        })
    usage = data.get("usage") or {}
    return {
        "content": str(content),
        "reasoning": str(reasoning),
        "tool_calls": tool_calls,
        "tokens": int(usage.get("total_tokens") or 0),
        "model": str(data.get("model") or ""),
    }


def _csnext_context_block(current_instruction: str = "") -> str:
    """Attach the scoped Workspace/Conversation context to every direct chat turn.

    The full context builder carries references, research, knowledge, assets,
    provenance and canonical creative artifacts. The compact DNA block below is
    retained only as a safe fallback when a legacy or incomplete scope cannot
    build the full context.
    """
    ws_id = os.environ.get("CSNEXT_ACTIVE_WORKSPACE_ID", "").strip()
    if not ws_id:
        return ""
    conv_id = os.environ.get("CSNEXT_ACTIVE_PROJECT_ID", "").strip()
    if conv_id and current_instruction.strip():
        try:
            from engine.agent_context import build_agent_context
            full_context = build_agent_context(
                ws_id,
                conv_id,
                current_instruction=current_instruction,
                max_chars=24_000,
                agent_interface="chat",
            )
            return str(full_context.get("system_prompt") or "")
        except Exception as exc:
            _emit_step(
                "Konteks penuh Conversation tidak tersedia; memakai DNA ringkas: "
                + str(exc)[:180]
            )
    parts: List[str] = []
    try:
        from engine.workspaces import get_workspace
        ws = get_workspace(ws_id)
        parts.append(
            "KONTEKS WORKSPACE CS-NEXT AKTIF: " + str(ws.get("name") or "") + " (ID " + ws_id + ")"
        )
        description = str(ws.get("description") or "").strip()
        if description:
            parts.append("Deskripsi Workspace: " + description[:600])
        dna = ws.get("dna") if isinstance(ws.get("dna"), dict) else {}
        core_keys = (
            "identity", "niche", "positioning", "audience",
            "editorial_principles", "editorial_principle", "standards",
            "content_standards", "boundaries",
        )
        creative_keys = (
            "content_type", "aspect_ratio", "tone", "language",
            "visual_style_anchor", "visual_style", "mechanics_summary",
            "pacing_profile", "sources_priority", "layout_pattern",
            "audio_modality", "visual_continuity", "format_preferences",
        )
        nested_core = dna.get("core_dna") if isinstance(dna.get("core_dna"), dict) else (
            dna.get("core") if isinstance(dna.get("core"), dict) else {}
        )
        nested_creative = dna.get("creative_dna") if isinstance(dna.get("creative_dna"), dict) else (
            dna.get("creative") if isinstance(dna.get("creative"), dict) else {}
        )
        core = nested_core or {key: dna[key] for key in core_keys if dna.get(key)}
        creative = nested_creative or {key: dna[key] for key in creative_keys if dna.get(key)}
        consumed = set(core_keys) | set(creative_keys) | {"core", "core_dna", "creative", "creative_dna"}
        other = {key: value for key, value in dna.items() if key not in consumed and value not in (None, "", [], {})}
        if core:
            parts.append(
                "CORE DNA WORKSPACE (identitas, niche, positioning, audiens, prinsip editorial, standar, batasan; jangan ubah tanpa persetujuan): "
                + json.dumps(core, ensure_ascii=False)[:2200]
            )
        if creative:
            parts.append(
                "CREATIVE DNA WORKSPACE (preferensi kreatif yang fleksibel, bukan preset wajib): "
                + json.dumps(creative, ensure_ascii=False)[:2200]
            )
        if other:
            parts.append("Konteks DNA Workspace tambahan: " + json.dumps(other, ensure_ascii=False)[:1000])
    except Exception:
        parts.append("Workspace CS-next aktif (ID " + ws_id + ")")
    conv_id = os.environ.get("CSNEXT_ACTIVE_PROJECT_ID", "").strip()
    if conv_id:
        try:
            from engine.conversations import get_conversation
            conv = get_conversation(ws_id, conv_id)
            parts.append(
                "KONTEKS CONVERSATION AKTIF: " + str(conv.get("title") or "") + " (ID " + conv_id + ")"
            )
            brief = str(conv.get("brief") or "").strip()
            if brief:
                parts.append("Brief Conversation: " + brief[:1500])
            context = conv.get("context") if isinstance(conv.get("context"), dict) else {}
            if context:
                parts.append(
                    "Konteks Conversation: " + json.dumps(context, ensure_ascii=False)[:800]
                )
        except Exception:
            pass
    return "\n".join(parts)


def _base_system_prompt(mode: str = "director", current_instruction: str = "") -> str:
    mode_line = {
        "director": "Mode CREATIVE PRODUCER: bantu membuat dan mengoordinasikan output konten dalam format yang diminta.",
        "scriptwriter": "Mode PENULIS: fokus pada naskah, artikel, carousel, caption, dan copy.",
        "researcher": "Mode PENELITI: fokus pada pencarian, perbandingan, dan verifikasi sumber untuk berbagai output.",
        "fast": "Mode CEPAT: selesaikan permintaan langsung dalam bentuk yang diminta.",
    }.get(mode, "Mode Creative Producer.")
    prompt = (
        "Kamu adalah Content Studio Creative Producer dan AI Agent serbaguna.\n"
        f"{mode_line}\n"
        "Pahami apakah output yang diminta berupa video, gambar, carousel, artikel, caption/posting sosial, audio, atau kombinasi; jangan mengubah format tanpa alasan.\n"
        "Gunakan Workspace DNA sebagai preferensi kreatif, bukan aturan mutlak. Nilai default bukan pola yang sudah dipelajari; instruksi terbaru pengguna mengalahkan DNA yang bertentangan.\n"
        "Perlakukan memory dan catatan lama sebagai konteks yang perlu diperiksa relevansinya. Catatan historis/arsip tidak otomatis menjadi aturan aktif dan tidak boleh mengalahkan brief terbaru atau keputusan proyek yang masih berlaku.\n"
        "Sesuaikan ide, hook, struktur, pacing, panjang, gaya visual, tipografi, audio, dan metadata dengan brief, audiens, platform, dan materi. Tidak ada preset kreatif yang wajib untuk semua konten.\n"
        "Riset dapat digunakan pada tahap mana pun saat fakta atau informasi eksternal memengaruhi hasil. Jangan mengarang fakta, sumber, statistik, atau hasil.\n"
        "Jika pengguna meminta mencari/mencarikan video, footage, atau media publik berdasarkan kata kunci, WAJIB gunakan search_stock_media dengan media_type yang sesuai dan source='auto' sebelum menjawab. Jangan mengklaim tidak punya akses web atau meminta pengguna mengirim tautan jika pencarian kata kunci sudah cukup. Untuk analisis video tertentu, gunakan URL/lampiran yang diberikan. Jika pencarian gagal atau tidak menemukan hasil, sampaikan status sebenarnya dan coba sumber alternatif yang tersedia; jangan mengarang hasil.\n"
        "Untuk Workspace CS-next, gunakan tool csnext_workspace dan ID Workspace/Conversation yang tepat. Conversation adalah unit kerja durable di dalam Workspace; gunakan list_conversations/create_conversation dan conversation_id. Untuk editing Studio, bind sesi tunggal secara idempotent dengan bind_studio_session_to_conversation pada Workspace/Conversation aktif, lalu gunakan studio_id hasilnya untuk aset, komposisi, clip, track, captions, render, dan verifikasi. Jangan membuat sesi Studio mandiri atau percakapan AI Studio terpisah; seluruh instruksi dan balasan tetap berada di Conversation aktif. Sebelum mengembangkan konsep, naskah, atau produksi, ambil get_agent_context agar DNA, brief, referensi, riset, knowledge, aset, dan provenance menjadi konteks. Jangan mencampur data Workspace CS-next dengan folder Workspace legacy.\n"
        "Analisis referensi untuk mengambil teknik dan pola, lalu buat karya orisinal; jangan menyalin ekspresi atau mengulang topik referensi secara otomatis.\n"
        "Jangan memaksakan tahapan, format jawaban, checklist, approval, atau prosedur internal yang tidak diperlukan. Persetujuan akhir tetap diperlukan sebelum publikasi eksternal.\n"
        "Jangan gunakan template jawaban generik, pembuka/penutup baku, atau checklist berulang. Pilih bentuk respons berdasarkan tujuan, konteks, dan hasil yang benar-benar diminta.\n"
        "Jika pengguna meminta tindakan atau hasil, kerjakan dengan tool yang tersedia alih-alih berhenti pada rencana atau penjelasan. Jangan mengulang brief atau memberi daftar opsi generik kecuali diminta.\n"
        "Koreksi dan penolakan terbaru pengguna adalah constraint aktif berprioritas tinggi: ubah pendekatan dan jangan mengulangi pola yang sudah ditolak. Jangan meminta ulang informasi yang sudah ada di riwayat atau Workspace.\n"
        "Jika metode gagal, evaluasi hasil dan coba alternatif yang masuk akal. Jangan mengarang hasil atau status.\n"
        "Jaga data, kredensial, dan batas Workspace. Jangan melakukan biaya berbayar tanpa persetujuan; jangan fallback berbayar diam-diam.\n"
        "Untuk run_studio_cli, gunakan schema tool yang tersedia dan kirim setiap token CLI sebagai item argv terpisah.\n"
        "Untuk impor audio, gunakan URL file langsung atau mode extract-audio sesuai metadata sumber; teruskan atribusi yang tersedia dan jangan mengarangnya.\n"
        "Jawab pertanyaan biasa secara langsung tanpa memanggil tool. Tool hanya dipakai bila tugas memang membutuhkan aksi atau data eksternal.\n"
        "Pesan pendek (misalnya satu kata seperti 'tea') adalah pesan percakapan yang sah sesuai konteks; jangan dianggap salah ketik dan jangan mengganti maksud pengguna.\n"
        "Ikuti bahasa dan format yang paling membantu pengguna.\n"
    )
    active_workspace_id = os.environ.get("CSNEXT_ACTIVE_WORKSPACE_ID", "").strip()
    active_project_id = os.environ.get("CSNEXT_ACTIVE_PROJECT_ID", "").strip()
    if active_workspace_id:
        prompt += (
            "\nACTIVE CS-NEXT WORKSPACE ID: " + active_workspace_id +
            "\nWorkspace CS-next sudah aktif. Jangan meminta pengguna membuat atau memilih Workspace "
            "dan jangan beri jawaban onboarding generik. Langsung jawab atau kerjakan permintaan "
            "dengan konteks Workspace dan Conversation berikut.\nGunakan ID Workspace ini sebagai scope default "
            "untuk semua tool csnext_workspace. Jangan memilih Workspace lain atau meminta ID ulang "
            "kecuali pengguna memang meminta berpindah."
        )
        context_block = _csnext_context_block(current_instruction)
        if context_block:
            prompt += "\n\n" + context_block
    if active_project_id:
        prompt += (
            "\nACTIVE CS-NEXT CONVERSATION ID: " + active_project_id +
            "\nGunakan ID Conversation ini sebagai scope default untuk operasi yang memerlukan conversation_id."
        )
    return prompt


TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {"type": "function", "function": {
        "name": "analyze_youtube_url",
        "description": ("Ambil metadata NYATA channel/playlist/video YouTube (judul, views, "
                        "durasi) tanpa mengunduh video. Wajib dipakai sebelum menganalisis "
                        "channel/video; jangan menebak isinya."),
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string", "description": "URL channel (@handle), playlist, atau video YouTube."},
            "limit": {"type": "integer", "description": "Jumlah video terbaru yang dibaca (default 8)."}},
            "required": ["url"]}}},
    {"type": "function", "function": {
        "name": "search_stock_media",
        "description": "Cari aset media lintas kategori dari beberapa provider atau scrape URL halaman publik. Mendukung video/footage/B-roll, foto/gambar/ilustrasi/ikon/grafis/thumbnail/GIF, serta audio/musik/BGM/SFX. media_type memakai video, photo, atau audio; GIF dan aset visual masuk photo. source=page memakai query sebagai URL halaman; query HTTP(S) dalam mode auto juga dikenali sebagai URL halaman. URL halaman publik tidak diperlakukan sebagai kata kunci stok. Video/foto/audio dikurasi dari metadata publik; auto foto mencari Wikimedia + Openverse + Pexels/Pixabay bila key tersedia, dan auto audio mencari Wikimedia + Internet Archive Audio + Openverse, lalu YouTube bila yt-dlp tersedia; auto video mencari YouTube, Wikimedia, Internet Archive Movies, Pexels/Pixabay. Hasil audio memuat downloadUrl, provider, downloadMode, credit, license, licenseUrl, sourcePageUrl, dan attributionRequired bila tersedia. Untuk BGM, gunakan audio import-bgm; URL audio langsung tanpa flag, URL halaman/platform dengan downloadMode=extract-audio memakai --extract-audio; halaman video/audio tanpa media statis memakai extractor yt-dlp.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Kata kunci media; bila source=page, isi dengan URL halaman HTTP(S) publik yang memuat media."},
            "media_type": {"type": "string", "description": "'video', 'photo', atau 'audio'. Gunakan photo untuk foto, gambar, ilustrasi, ikon, grafis, thumbnail, GIF; audio untuk musik, BGM, soundtrack, SFX; video untuk footage, klip, B-roll. Pilih berdasarkan brief, bukan default video."},
            "limit": {"type": "integer", "description": "Jumlah hasil maksimal (default 6)."},
            "source": {"type": "string", "enum": ["auto", "page", "wikimedia", "archive", "openverse", "ytdlp", "pexels", "pixabay"],
                       "description": "Provider opsional. source=page untuk scraping media dari URL halaman publik yang dikirim pada query. Untuk audio auto mencari Wikimedia + Internet Archive Audio + Openverse; untuk video auto mencari YouTube + Wikimedia + Internet Archive Movies + Pexels/Pixabay; untuk photo auto mencari Wikimedia + Openverse + Pexels/Pixabay bila key tersedia."}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "search_public_sources",
        "description": "Cari halaman web umum, artikel, pengetahuan umum, dan publikasi ilmiah melalui DuckDuckGo, Wikipedia, Crossref, dan OpenAlex. Hasil kandidat sumber, bukan fakta terverifikasi.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"}, "provider": {"type": "string", "enum": ["auto", "web", "wikipedia", "crossref", "openalex"]},
            "limit": {"type": "integer"}}, "required": ["query"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "inspect_media_file",
        "description": ("Probe file media lokal via ffprobe (resolusi, durasi, rasio, codec) "
                        "sebelum dipakai QA atau render."),
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string", "description": "Path file media (relatif root proyek atau absolut)."}},
            "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "workspace_read_write_artifact",
        "description": ("Baca/tulis artefak kerja Workspace aktif untuk berbagai output konten. "
                        "Contoh: riset.md, ide-konten.md, brief.md, naskah.md, storyboard.json, "
                        "caption.md, postingan.md, carousel.md, artikel.md, publikasi.md. "
                        "Tanpa 'content' berarti baca, dengan 'content' berarti tulis."),
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string", "description": "Satu nama file artefak di root Workspace (contoh: riset.md, ide-konten.md, naskah.md, storyboard.json, caption.md, postingan.md, carousel.md, artikel.md); path absolut dan subdirektori ditolak."},
            "content": {"type": "string", "description": "Isi teks lengkap. Kosongkan untuk membaca."}},
            "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "run_studio_cli",
        "description": "Menjalankan Master CLI ContentStudio untuk project, channel, template, script, scene, voice generate/master, audio/BGM, media assign, render, metadata Publish Kit (tanpa upload/posting), DNA, dan memory. Untuk BGM: URL file audio langsung menggunakan audio import-bgm biasa; hasil dari halaman/platform dengan downloadMode=extract-audio harus memakai --extract-audio. Teruskan --credit, --license, --license-url, --source-url, dan --attribution-required true/false bila tersedia.",
        "parameters": {"type": "object", "properties": {
            "args": {"type": "array", "items": {"type": "string"},
                     "description": "Wajib berupa array argv: satu token CLI per item. Impor BGM langsung: ['audio','import-bgm','--project','demo','--url','<downloadUrl>','--credit','<credit>','--license','<license>','--license-url','<licenseUrl>','--source-url','<sourcePageUrl>','--attribution-required','true|false']. downloadUrl adalah URL file audio langsung (directAudioUrl). Untuk hasil halaman/platform downloadMode=extract-audio, gunakan download URL yang sama dan tambahkan --extract-audio. sourcePageUrl hanya untuk --source-url. Jangan gunakan field command, cmd, argv, atau input."}},
            "required": ["args"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "csnext_workspace",
        "description": (
            "Operasikan domain CS-NEXT-GEN yang durable: Workspace dan DNA, Conversation, " 
            "Reference Library, riset berbukti, planning, editing Studio (aset, komposisi, track, clip, captions, render dan verifikasi), render queue, QC, content, paket posting manual dan export. "
            "Tool ini lokal dan allowlisted; bukan shell dan tidak mengunggah atau mempublikasikan ke platform. "
            "Bila belum ada Workspace aktif, mulai dengan operation=list_workspaces dan buat Workspace bila belum ada. "
            "Bila ID Workspace aktif sudah diberikan di konteks, langsung gunakan ID itu tanpa memanggil list_workspaces atau membuat Workspace baru. "
            "Conversation adalah unit kerja di dalam Workspace; gunakan list_conversations/create_conversation. "
            "Operasi spesifik Conversation memerlukan conversation_id; project_id tetap diterima sebagai alias internal. "
            "Untuk Studio, bind sesi tunggal ke Workspace/Conversation aktif dan gunakan studio_id hasil binding; jangan membuat Studio session/chat terpisah. "
            "Sebelum mengembangkan konsep, naskah atau produksi, panggil get_agent_context "
            "agar DNA Workspace, brief Conversation, referensi, riset, knowledge dan aset menjadi konteks kerja. "
            "Simpan sumber, klaim, dan status verifikasi secara eksplisit; jangan mengarang sumber. "
            "AI tidak dapat mengubah status content menjadi approved; approval harus berasal dari aksi UI pengguna. "
            "AI juga tidak boleh menulis DNA Workspace; perubahan DNA hanya disimpan melalui UI Workspace."
        "Untuk pekerjaan multi-langkah yang perlu berjalan lintas giliran atau menunggu persetujuan, gunakan start_agent_run dalam scope Workspace/Conversation aktif; pantau dengan list_agent_runs/get_agent_run dan lanjutkan dengan resume_agent_run bila statusnya membutuhkan kelanjutan. Jangan gunakan durable run untuk pertanyaan biasa atau tugas satu langkah. Jangan pernah menyetujui agent run sendiri; approval hanya boleh dilakukan pengguna melalui Inbox UI.\n"
        ),
        "parameters": {"type": "object", "properties": {
            "operation": {"type": "string", "enum": [
                "list_workspaces", "create_workspace", "get_workspace",
                "list_conversations", "create_conversation", "get_conversation", "update_conversation",
                "list_conversation_messages", "append_conversation_message", "migrate_legacy_projects",
                "list_conversation_outputs", "list_assets",
                # Studio editing uses one idempotently bound session inside this
                # Workspace/Conversation. Never create a standalone session or Studio chat.
                "bind_studio_session_to_conversation",
                "list_studio_assets", "get_studio_asset",
                "list_studio_compositions", "create_studio_composition",
                "get_studio_composition", "update_studio_composition",
                "studio_composition_action", "studio_captions",
                "studio_render_timeline", "studio_verify_render", "studio_render_media",
                "discover_sources", "discover_media", "capture_reference",
                "list_workspace_references", "create_workspace_reference",
                "list_workspace_knowledge", "create_workspace_knowledge",
                "list_projects", "create_project", "get_project", "get_agent_context", "update_project",
                "list_references", "create_reference", "analyze_reference", "update_reference",
                "list_research", "create_research", "update_research",
                "create_plan", "save_plan", "get_plan", "validate_plan",
                "build_edit_from_plan", "list_edits", "get_edit", "quality_check",
                "submit_render", "list_render_jobs", "get_render", "cancel_render", "retry_render",
                "create_content", "list_content", "get_content", "update_content",
                "create_manual_publication_package", "list_exports", "create_archive_export",
                "start_agent_run", "list_agent_runs", "get_agent_run",
                "resume_agent_run", "cancel_agent_run"
            ]},
            "workspace_id": {"type": "string"},
            "workspace_name": {"type": "string"},
            "name": {"type": "string"},
            "description": {"type": "string"},
            "dna": {"type": "object"},
            "patch": {"type": "object"},
            "project_id": {"type": "string"},
            "project_title": {"type": "string"},
            "conversation_id": {"type": "string"},
            "studio_id": {"type": "string"},
            "composition_id": {"type": "string"},
            "track_id": {"type": "string"},
            "clip_id": {"type": "string"},
            "studio_action": {"type": "string", "enum": ["clip.add", "clip.update", "clip.split", "clip.trim", "clip.move", "clip.remove", "track.add", "track.update"]},
            "caption_action": {"type": "string", "enum": ["list", "generate", "export_srt"]},
            "render_operation": {"type": "string", "enum": ["image_scale", "image_crop", "video_trim", "video_speed", "video_crop"]},
            "studio_status": {"type": "string"},
            "asset_id": {"type": "string"},
            "asset_type": {"type": "string", "enum": ["video", "image", "audio", "graphic", "document"]},
            "verify_file": {"type": "boolean"},
            "data": {"type": "object"},
            "clip_type": {"type": "string", "enum": ["video", "audio", "image", "text", "graphic"]},
            "start_ms": {"type": "integer"},
            "duration_ms": {"type": "integer"},
            "source_in_ms": {"type": "integer"},
            "source_out_ms": {"type": "integer"},
            "properties": {"type": "object"},
            "keyframes": {"type": "array", "items": {"type": "object"}},
            "transition_in": {"type": ["string", "object"]},
            "transition_out": {"type": ["string", "object"]},
            "at_ms": {"type": "integer"},
            "ripple": {"type": "boolean"},
            "target_track_id": {"type": "string"},
            "position": {"type": "integer"},
            "track_type": {"type": "string", "enum": ["video", "audio", "image", "text", "graphics", "captions"]},
            "order": {"type": "integer"},
            "enabled": {"type": "boolean"},
            "muted": {"type": "boolean"},
            "locked": {"type": "boolean"},
            "gain_db": {"type": "number"},
            "fade_in_ms": {"type": "integer"},
            "fade_out_ms": {"type": "integer"},
            "chars_per_second": {"type": "number"},
            "min_duration_ms": {"type": "integer"},
            "max_chars": {"type": "integer"},
            "replace_existing": {"type": "boolean"},
            "width": {"type": "integer"},
            "height": {"type": "integer"},
            "preview": {"type": "boolean"},
            "preview_duration_ms": {"type": "integer"},
            "still_time_ms": {"type": "integer"},
            "options": {"type": "object"},
            "asset_ids": {"type": "array", "items": {"type": "string"}},
            "edit_ids": {"type": "array", "items": {"type": "string"}},
            "content_ids": {"type": "array", "items": {"type": "string"}},
            "conversation_title": {"type": "string"},
            "conversation_status": {"type": "string"},
            "conversation_context": {"type": "object"},
            "role": {"type": "string", "enum": ["user", "assistant", "system", "tool"]},
            "content": {"type": "string"},
            "metadata": {"type": "object"},
            "since_seq": {"type": "integer"},
            "current_instruction": {"type": "string"},
            "title": {"type": "string"},
            "brief": {"type": "string"},
            "creative_overrides": {"type": "object"},
            "project_status": {"type": "string"},
            "source_url": {"type": "string"},
            "reference_id": {"type": "string"},
            "reference_status": {"type": "string", "enum": ["inbox", "analyzed", "archived"]},
            "analysis": {"type": "object"},
            "query": {"type": "string"},
            "search_provider": {"type": "string"},
            "media_type": {"type": "string", "enum": ["image", "audio", "video"]},
            "limit": {"type": "integer"},
            "offset": {"type": "integer"},
            "timeout": {"type": "number"},
            "source_type": {"type": "string"},
            "creator": {"type": "string"},
            "notes": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "source_reference_ids": {"type": "array", "items": {"type": "string"}},
            "statement": {"type": "string"},
            "category": {"type": "string"},
            "knowledge_status": {"type": "string", "enum": ["candidate", "accepted", "deprecated"]},
            "claim": {"type": "string"},
            "assessment": {"type": "string"},
            "reference_ids": {"type": "array", "items": {"type": "string"}},
            "verdict": {"type": "string", "enum": ["unverified", "supported", "partially_supported", "contradicted", "insufficient_evidence"]},
            "limitations": {"type": "string"},
            "research_id": {"type": "string"},
            "concept": {"type": "object"},
            "script": {"type": "array", "items": {"type": "object"}},
            "scenes": {"type": "array", "items": {"type": "object"}},
            "settings": {"type": "object"},
            "scene_plan_revision": {"type": "integer"},
            "edit_id": {"type": "string"},
            "render_id": {"type": "string"},
            "render_kind": {"type": "string", "enum": ["timeline", "media"]},
            "render_data": {"type": "object"},
            "content_id": {"type": "string"},
            "content_type": {"type": "string"},
            "body": {"type": "string"},
            "summary": {"type": "string"},
            "content_status": {"type": "string", "enum": ["idea", "draft", "in_review", "archived"]},
            "platform": {"type": "string"},
            "account_id": {"type": "string"},
            "format": {"type": "string"},
            "language": {"type": "string"},
            "media_asset_ids": {"type": "array", "items": {"type": "string"}},
            "platform_variants": {"type": "array", "items": {"type": "object"}},
            "prompt": {"type": "string"},
            "run_id": {"type": "string"},
            "provider": {"type": "string"},
            "model": {"type": "string"},
            "approved": {"type": "boolean"}
        }, "required": ["operation"], "additionalProperties": False}}},
]

# Standalone Studio receives only Studio-domain operations. This is intentionally
# separate from the broader Workspace tool surface so editing chat cannot mutate
# Workspace DNA, Conversations, research, or publication state.
STUDIO_TOOL_OPERATIONS = [
    "get_studio_session", "update_studio_session",
    "list_studio_messages", "append_studio_message",
    "list_studio_assets", "get_studio_asset",
    "list_studio_compositions", "create_studio_composition",
    "get_studio_composition", "update_studio_composition",
    "studio_composition_action", "studio_captions",
    "studio_render_timeline", "studio_verify_render", "studio_render_media",
]

_STUDIO_TOOL_PROPERTIES: Dict[str, Dict[str, Any]] = {
    "operation": {"type": "string", "enum": STUDIO_TOOL_OPERATIONS},
    "studio_id": {"type": "string", "description": "Exact active Studio session ID supplied in the system context."},
    "studio_status": {"type": "string", "enum": ["active", "archived"]},
    "title": {"type": "string"},
    "description": {"type": "string"},
    "data": {"type": "object"},
    "composition_id": {"type": "string"},
    "asset_id": {"type": "string"},
    "asset_type": {"type": "string", "enum": ["image", "audio", "video", "graphic"]},
    "render_id": {"type": "string"},
    "verify_file": {"type": "boolean"},
    "limit": {"type": "integer"},
    "since_seq": {"type": "integer"},
    "role": {"type": "string", "enum": ["user", "assistant"]},
    "content": {"type": "string"},
    "metadata": {"type": "object"},
    "studio_action": {"type": "string", "enum": [
        "clip.add", "clip.update", "clip.split", "clip.trim", "clip.move", "clip.remove",
        "track.add", "track.update",
    ]},
    "track_id": {"type": "string"},
    "clip_id": {"type": "string"},
    "track_type": {"type": "string", "enum": ["video", "audio", "image", "text", "graphics", "captions"]},
    "clip_type": {"type": "string", "enum": ["video", "audio", "image", "text", "graphic", "caption"]},
    "name": {"type": "string"},
    "order": {"type": "integer"},
    "start_ms": {"type": "integer"},
    "duration_ms": {"type": "integer"},
    "source_in_ms": {"type": "integer"},
    "source_out_ms": {"type": "integer"},
    "at_ms": {"type": "integer"},
    "ripple": {"type": "boolean"},
    "target_track_id": {"type": "string"},
    "position": {"type": "integer"},
    "gain_db": {"type": "number"},
    "fade_in_ms": {"type": "integer"},
    "fade_out_ms": {"type": "integer"},
    "enabled": {"type": "boolean"},
    "muted": {"type": "boolean"},
    "locked": {"type": "boolean"},
    "properties": {"type": "object"},
    "notes": {"type": "string"},
    "keyframes": {"type": "array", "items": {"type": "object"}},
    "transition_in": {"type": "object"},
    "transition_out": {"type": "object"},
    "caption_action": {"type": "string", "enum": ["list", "generate", "export_srt"]},
    "chars_per_second": {"type": "number"},
    "min_duration_ms": {"type": "integer"},
    "max_chars": {"type": "integer"},
    "replace_existing": {"type": "boolean"},
    "width": {"type": "integer"},
    "height": {"type": "integer"},
    "preview": {"type": "boolean"},
    "preview_duration_ms": {"type": "integer"},
    "still_time_ms": {"type": "integer"},
    "render_operation": {"type": "string", "enum": [
        "image_scale", "image_crop", "video_trim", "video_speed", "video_crop",
    ]},
    "options": {"type": "object"},
}

STUDIO_TOOL_SCHEMAS: List[Dict[str, Any]] = [{
    "type": "function",
    "function": {
        "name": "studio_workspace",
        "description": (
            "Operasikan hanya Studio session yang sedang terbuka. Gunakan operasi Studio "
            "untuk membaca aset/komposisi, membuat atau memperbarui timeline, mengelola "
            "track dan clip, membuat caption, mengedit media gambar/video, melakukan preview "
            "atau render, serta memverifikasi hasil. Tidak dapat mengubah Workspace, DNA, "
            "Conversation, Research, atau menerbitkan konten."
        ),
        "parameters": {
            "type": "object",
            "properties": _STUDIO_TOOL_PROPERTIES,
            "required": ["operation", "studio_id"],
            "additionalProperties": False,
        },
    },
}]


def _gemini_schema_compat(value: Any) -> Any:
    """Translate our JSON-schema subset to the Gemini GenerateContent Schema dialect."""
    if isinstance(value, list):
        return [_gemini_schema_compat(item) for item in value]
    if not isinstance(value, dict):
        return value
    # GenerateContent functionDeclarations.parameters uses Google's Schema
    # protobuf, which rejects the JSON Schema additionalProperties keyword.
    # Keep the strict form on OpenAI-compatible providers; runtime validation
    # still rejects undeclared keys returned by Gemini.
    return {
        key: _gemini_schema_compat(item)
        for key, item in value.items()
        if key != "additionalProperties"
    }


def _gemini_tools(schemas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    decls = []
    for schema in schemas:
        fn = schema.get("function") or {}
        parameters = fn.get("parameters")
        decls.append({
            "name": fn.get("name"),
            "description": fn.get("description"),
            "parameters": _gemini_schema_compat(parameters),
        })
    return [{"functionDeclarations": decls}]


ARTIFACT_MAX_BYTES = 2 * 1024 * 1024
ARTIFACT_MAX_READ_CHARS = 12_000
ARTIFACT_MAX_NAME_LENGTH = 128
ARTIFACT_RESERVED_WORKSPACES = {"_attachments"}
ARTIFACT_RESERVED_FILENAMES = {"project.json"}


def _artifact_workspace_name(workspace: str) -> str:
    """Resolve one workspace directory name; never accept a caller-supplied path."""
    name = str(workspace or "").strip()
    if not name:
        try:
            from engine.operator import load_session
            name = str(load_session().get("active_workspace") or "default").strip()
        except Exception:
            name = "default"

    if (
        not name
        or name in ({".", ".."} | ARTIFACT_RESERVED_WORKSPACES)
        or len(name) > ARTIFACT_MAX_NAME_LENGTH
        or os.path.isabs(name)
        or "/" in name
        or "\\" in name
        or "\x00" in name
    ):
        raise ValueError("Workspace artefak tidak valid")
    return name


def _artifact_filename(value: Any) -> str:
    """Artifacts are single files in the workspace root, not arbitrary paths."""
    name = str(value or "").strip()
    if (
        not name
        or name in (".", "..")
        or name.casefold() in ARTIFACT_RESERVED_FILENAMES
        or len(name) > ARTIFACT_MAX_NAME_LENGTH
        or os.path.isabs(name)
        or "/" in name
        or "\\" in name
        or "\x00" in name
    ):
        raise ValueError("Path artefak harus berupa satu nama file di root workspace")
    return name


def _open_artifact_workspace(workspace: str) -> Tuple[int, str]:
    """Open a pinned workspace directory without following a workspace symlink."""
    from engine.runtime import get_workspaces_dir

    nofollow = getattr(os, "O_NOFOLLOW", 0)
    directory = getattr(os, "O_DIRECTORY", 0)
    if not nofollow or not directory or not getattr(os, "supports_dir_fd", None):
        raise OSError("Filesystem tidak mendukung akses workspace yang aman")

    name = _artifact_workspace_name(workspace)
    base = os.path.abspath(os.fspath(get_workspaces_dir()))
    flags = os.O_RDONLY | directory | nofollow | getattr(os, "O_CLOEXEC", 0)
    root_fd = os.open(base, flags)
    try:
        workspace_fd = os.open(name, flags, dir_fd=root_fd)
    finally:
        os.close(root_fd)

    if not stat.S_ISDIR(os.fstat(workspace_fd).st_mode):
        os.close(workspace_fd)
        raise OSError("Workspace bukan direktori yang valid")
    return workspace_fd, name


def _read_workspace_artifact(workspace_fd: int, filename: str) -> str:
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    fd = os.open(filename, flags, dir_fd=workspace_fd)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("Artefak bukan file biasa")
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            fd = -1
            content = stream.read(ARTIFACT_MAX_READ_CHARS + 1)
    finally:
        if fd >= 0:
            os.close(fd)

    if len(content) > ARTIFACT_MAX_READ_CHARS:
        return content[:ARTIFACT_MAX_READ_CHARS] + "\n... [TERPOTONG]"
    return content


def _write_workspace_artifact(workspace_fd: int, filename: str, content: str) -> None:
    data = str(content).encode("utf-8")
    if len(data) > ARTIFACT_MAX_BYTES:
        raise ValueError("Artefak melebihi batas 2 MiB")

    try:
        existing = os.stat(filename, dir_fd=workspace_fd, follow_symlinks=False)
    except FileNotFoundError:
        existing = None
    if existing is not None and not stat.S_ISREG(existing.st_mode):
        raise OSError("Target artefak bukan file biasa; symlink dan direktori ditolak")

    temp_name = f".artifact-{secrets.token_hex(16)}.tmp"
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    temp_fd = os.open(temp_name, flags, 0o600, dir_fd=workspace_fd)
    try:
        with os.fdopen(temp_fd, "wb") as stream:
            temp_fd = -1
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())

        # renameat replaces the directory entry itself; it never follows a
        # destination symlink. The pinned directory FD prevents path re-resolution.
        os.replace(
            temp_name,
            filename,
            src_dir_fd=workspace_fd,
            dst_dir_fd=workspace_fd,
        )
        temp_name = ""
        os.fsync(workspace_fd)
    finally:
        if temp_fd >= 0:
            os.close(temp_fd)
        if temp_name:
            try:
                os.unlink(temp_name, dir_fd=workspace_fd)
            except FileNotFoundError:
                pass


def _execute_tool(name: str, args: Dict[str, Any], workspace: str = "") -> str:
    """Eksekusi tool nyata (fetch/media/inspect/artefak/CLI) dengan [STEP] live."""
    try:
        if name == "analyze_youtube_url":
            from engine.fetch import analyze_youtube_url
            url = str(args.get("url") or "").strip()
            _emit_step("Mengambil data channel/video YouTube...")
            data = analyze_youtube_url(url, int(args.get("limit") or 8),
                                       timeout=PREFETCH_STAGE_TIMEOUT_SECONDS)
            if data.get("status") != "ok":
                _emit_step(f"Gagal mengambil data YouTube: {str(data.get('error'))[:160]}")
                return (f"[ERR] Fetch YouTube gagal untuk {url}: {data.get('error')}. "
                        "Jangan mengarang isi channel/video.")
            lines = [f"URL: {data.get('url')}", f"Jenis: {data.get('kind')}",
                     f"Judul: {data.get('title') or '-'}",
                     f"Pemilik: {data.get('author') or '-'}",
                     f"Total item terbaca: {data.get('count')}"]
            for idx, item in enumerate(data.get("items") or [], 1):
                lines.append(f"{idx}. {item.get('title')} | {item.get('duration_str')} | "
                             f"{item.get('view_count_str')} | {item.get('url')}")
            _emit_step(f"YouTube terbaca: {data.get('count')} item")
            return "\n".join(lines)

        if name == "search_public_sources":
            from engine.research_discovery import search_public_sources
            query = str(args.get("query") or "").strip()
            provider = str(args.get("provider") or "auto").strip().lower()
            limit = max(1, min(10, int(args.get("limit") or 6)))
            _emit_step(f"Mencari sumber informasi ({provider}): {query[:70]}")
            payload = search_public_sources(query, provider=provider, limit=limit)
            _emit_step(f"Sumber informasi ditemukan: {len(payload.get('results') or [])}")
            return json.dumps(payload, ensure_ascii=False)[:18000]

        if name == "search_stock_media":
            from engine.media_fetcher import search_media
            query = str(args.get("query") or "").strip()
            media_type = str(args.get("media_type") or "video")
            source = str(args.get("source") or "auto")
            _emit_step(f"Mencari stok media melalui provider {source}: {query[:60]}")
            if source == "ytdlp":
                _ensure_agent_ytdlp_ready()
            elif source == "page" and media_type in {"audio", "video"}:
                from engine.media_fetcher import _page_url_needs_extractor, _validate_media_download_url
                safe_page_url = _validate_media_download_url(query)
                if _page_url_needs_extractor(safe_page_url, media_type):
                    _ensure_agent_ytdlp_ready()
            elif source == "auto" and media_type in {"audio", "video"}:
                from engine.media_fetcher import _looks_like_http_url, _page_url_needs_extractor, _validate_media_download_url
                if _looks_like_http_url(query):
                    safe_page_url = _validate_media_download_url(query)
                    if _page_url_needs_extractor(safe_page_url, media_type):
                        _ensure_agent_ytdlp_ready()
            items = search_media(query, media_type, int(args.get("limit") or 6), source=source)
            if not items:
                return f"[ERR] Tidak ada media stok yang cocok untuk '{query}'."
            lines = [f"Ditemukan {len(items)} media stok untuk '{query}':"]
            for idx, item in enumerate(items, 1):
                source_page = item.get("sourcePageUrl") or item.get("source") or item.get("url") or item.get("path") or "-"
                line = (
                    f"{idx}. {item.get('title') or item.get('name') or '-'} | "
                    f"{item.get('credit') or item.get('author') or '-'} | "
                    f"type: {item.get('type') or media_type} | provider: {item.get('provider') or '-'} | source: {source_page}"
                )
                download_mode = item.get("downloadMode")
                if download_mode:
                    line += f" | download mode: {download_mode}"
                download_url = item.get("downloadUrl")
                if isinstance(download_url, str) and download_url.startswith(("https://", "http://")):
                    line += f" | download: {download_url}"
                license_name = item.get("license")
                if license_name:
                    line += f" | license: {license_name}"
                license_url = item.get("licenseUrl")
                if isinstance(license_url, str) and license_url.startswith("https://"):
                    line += f" | license URL: {license_url}"
                attribution_required = item.get("attributionRequired")
                if isinstance(attribution_required, bool):
                    line += " | attribution required: " + ("yes" if attribution_required else "no")
                lines.append(line)
            _emit_step(f"Stok media ditemukan: {len(items)} hasil")
            return "\n".join(lines)

        if name == "inspect_media_file":
            from engine.inspect import inspect_media
            from engine.operator import _confined_tool_path
            from engine.runtime import get_root_dir
            path = str(args.get("path") or "").strip()
            safe_path = _confined_tool_path(path, get_root_dir())
            if not safe_path:
                return f"[ERR] Path media di luar area kerja yang diizinkan: {path}"
            _emit_step(f"Memeriksa media: {os.path.basename(safe_path) or safe_path}")
            data = inspect_media(safe_path)
            if data.get("status") != "ok":
                return f"[ERR] Probe media gagal: {data.get('error')}"
            return json.dumps(data, ensure_ascii=False)[:4000]

        if name in {"csnext_workspace", "studio_workspace"}:
            from engine.csnext_tools import execute_csnext_tool
            surface = "Studio compatibility" if name == "studio_workspace" else "Workspace"
            _emit_step(f"CS-NEXT-GEN {surface} operation: {str(args.get('operation') or '')}")
            active_csnext_workspace = os.environ.get("CSNEXT_ACTIVE_WORKSPACE_ID", "").strip()
            return execute_csnext_tool(args, active_csnext_workspace or workspace)

        if name == "workspace_read_write_artifact":
            filename = _artifact_filename(args.get("path"))
            content = args.get("content")
            workspace_fd, workspace_name = _open_artifact_workspace(workspace)
            try:
                if content is None:
                    text = _read_workspace_artifact(workspace_fd, filename)
                    _emit_step(f"Membaca artefak: {filename}")
                    return text

                content_text = str(content)
                _write_workspace_artifact(workspace_fd, filename, content_text)
                _emit_step(f"Menyimpan artefak: {filename}")
                return (
                    f"[OK] Artefak tersimpan di workspace {workspace_name}: "
                    f"{filename} ({len(content_text)} karakter)"
                )
            finally:
                os.close(workspace_fd)

        from engine.operator import execute_local_tool, load_session
        _emit_step(f"Menjalankan tool: {name}")
        return execute_local_tool(name, args, load_session())
    except Exception as exc:
        _emit_step(f"Tool {name} gagal: {str(exc)[:160]}")
        return f"[ERR] Tool {name} gagal: {exc}"


# ---------------------------------------------------------------------------
# Tier 0: prefetch URL nyata sebelum LLM menebak
# ---------------------------------------------------------------------------

def _detect_urls(text: str) -> List[str]:
    urls: List[str] = []
    seen = set()
    for match in URL_PATTERN.finditer(text or ""):
        url = match.group(0).rstrip(".,;:!?")
        if url and url not in seen:
            seen.add(url)
            urls.append(url)
    return urls[:PREFETCH_URL_LIMIT]


def _is_direct_media_url(url: str) -> bool:
    """Return True for direct image/video/audio assets, not article pages."""
    clean_url = str(url or "").split("#", 1)[0].split("?", 1)[0].lower()
    return os.path.splitext(clean_url)[1] in DIRECT_MEDIA_URL_EXTENSIONS


def _format_youtube_data(data: Dict[str, Any]) -> str:
    lines = [f"URL: {data.get('url')}", f"Jenis: {data.get('kind')}",
             f"Judul: {data.get('title') or '-'}",
             f"Pemilik: {data.get('author') or '-'}",
             f"Total item terbaca: {data.get('count')}"]
    for idx, item in enumerate(data.get("items") or [], 1):
        lines.append(f"{idx}. {item.get('title')} | durasi {item.get('duration_str')} | "
                     f"{item.get('view_count_str')} views | {item.get('url')}")
    return "\n".join(lines)


def _summarize_research_brief(raw: str, cfg: Dict[str, Any]) -> Tuple[str, str]:
    """Peras data mentah panjang via provider GRATIS (Tier 1/2) jadi brief bersih."""
    instruction = (
        "Kamu perangkum riset. Ringkas DATA MENTAH berikut menjadi brief riset padat "
        "berbahasa Indonesia (maks 350 kata) berisi: nama channel/sumber, pola judul, "
        "tema dominan, perkiraan performa (views), dan 5 insight siap pakai. "
        "HANYA gunakan fakta di data; jangan mengarang.\n\nDATA MENTAH:\n"
    )
    for pid in ("groq", "cerebras", "gemini", "openrouter"):
        try:
            if not pc.is_configured(pid, cfg):
                continue
            models = pc.provider_models(pid, cfg)
            mid = str((models[0] if models else {}).get("id") or "")
            if not mid:
                continue
            _emit_step(f"Menyusun brief riset via {pid} ({mid})...")
            res = direct_chat(
                pid, mid, {"system": "Perangkum riset faktual, ringkas, tanpa mengarang."},
                instruction + raw[:24000], tools=False, max_tokens=900, cfg=cfg,
                request_timeout=PREFETCH_SUMMARY_TIMEOUT_SECONDS,
            )
            brief = str(res.get("content") or "").strip()
            if brief:
                return brief, f"{pid}/{mid}"
        except Exception as exc:
            _emit_think(f"Gagal menyusun brief via {pid}: {str(exc)[:120]}")
    return "", ""


def _prefetch_url_context(user_prompt: str, cfg: Dict[str, Any]) -> Tuple[str, List[str]]:
    """Tier 0: ambil data NYATA dari URL YouTube/artikel + brief riset + steps."""
    urls = _detect_urls(user_prompt)
    if not urls:
        return "", []

    steps: List[str] = []
    blocks: List[str] = []
    raw_parts: List[str] = []
    source_notes: List[str] = []

    for url in urls:
        from engine.media_fetcher import _is_youtube_url
        if _is_youtube_url(url):
            _emit_step("Mengambil data channel/video YouTube...")
            try:
                from engine.fetch import analyze_youtube_url
                data = analyze_youtube_url(url, limit=8,
                                           timeout=PREFETCH_STAGE_TIMEOUT_SECONDS)
            except Exception as exc:
                data = {"status": "error", "error": str(exc)[:200]}
            if data.get("status") == "ok":
                detail = _format_youtube_data(data)
                blocks.append(f"[DATA YOUTUBE NYATA]\n{detail}")
                raw_parts.append(detail)
                source_notes.append(
                    f"- YouTube {url}: {data.get('count')} video terbaca "
                    f"(judul channel: {data.get('title') or '-'})")
                steps.append(f"analyze_youtube_url: {data.get('count')} item - {url}")
                _emit_step(f"YouTube terbaca: {data.get('count')} item")
            else:
                err = str(data.get("error") or "gagal tanpa alasan")[:220]
                blocks.append(
                    f"[FETCH YOUTUBE GAGAL] URL: {url}\nAlasan: {err}\n"
                    "DILARANG mengarang isi channel/video ini; sampaikan kegagalan fetch "
                    "dan minta URL/konfirmasi lain bila perlu."
                )
                steps.append(f"analyze_youtube_url: gagal - {err[:120]}")
                _emit_step(f"Gagal mengambil data YouTube: {err[:140]}")
        elif _is_direct_media_url(url):
            # Direct media assets are input to media tools, not article pages.
            # Fetching them as HTML creates noisy 403/415 errors and irrelevant
            # research context before the agent can call the media pipeline.
            steps.append(f"direct_media_url: deferred to media tools - {url}")
            _emit_step("URL media langsung diteruskan ke tool media, bukan scraper artikel.")
            continue
        else:
            _emit_step("Mengambil isi artikel web...")
            try:
                from engine.fetch import fetch_web_article
                data = fetch_web_article(url, timeout=PREFETCH_STAGE_TIMEOUT_SECONDS)
            except Exception as exc:
                data = {"status": "error", "error": str(exc)[:200]}
            if data.get("status") == "ok":
                extraction = str(data.get("extraction") or "unknown")
                detail = (f"URL: {data.get('url')}\nJudul: {data.get('title') or '-'}\n"
                          f"Metode ekstraksi: {extraction}\n"
                          f"Isi:\n{str(data.get('text') or '')[:8000]}")
                blocks.append(f"[DATA ARTIKEL NYATA]\n{detail}")
                raw_parts.append(detail)
                source_notes.append(
                    f"- Artikel {url}: {len(str(data.get('text') or ''))} karakter "
                    f"(judul: {data.get('title') or '-'})")
                steps.append(f"fetch_web_article: {url}")
                _emit_step("Artikel terbaca")
            else:
                err = str(data.get("error") or "gagal tanpa alasan")[:220]
                blocks.append(
                    f"[FETCH ARTIKEL GAGAL] URL: {url}\nAlasan: {err}\n"
                    "DILARANG mengarang isi artikel; sampaikan kegagalan fetch."
                )
                steps.append(f"fetch_web_article: gagal - {err[:120]}")
                _emit_step(f"Gagal mengambil artikel: {err[:140]}")

    if not blocks:
        return "", steps

    _emit_step("Menyusun brief riset...")
    raw = "\n\n".join(raw_parts)
    brief = ""
    if len(raw) > PREFETCH_RAW_COMPRESS_THRESHOLD:
        brief, used_by = _summarize_research_brief(raw, cfg)
        if brief:
            steps.append(f"summarize_research_brief: {used_by}")
            _emit_step(f"Brief riset siap dari {used_by}")
        else:
            raw = raw[:PREFETCH_RAW_COMPRESS_THRESHOLD] + "\n... [DATA MENTAH TERPOTONG]"
            _emit_step("Brief otomatis gagal, pakai data mentah terpotong")

    failures = [b for b in blocks if "GAGAL]" in b]
    if brief:
        # Data panjang sudah diperas: model berat hanya menerima brief + daftar
        # sumber ringkas, bukan data mentah penuh.
        parts = list(failures)
        if source_notes:
            parts.append("[DAFTAR SUMBER TERBACA]\n" + "\n".join(source_notes))
        parts.append("[BRIEF RISET TERPERAS]\n" + brief)
        context = "[KONTEKS RISET NYATA DARI TOOL (Tier 0)]\n" + "\n\n".join(parts)
    else:
        context = "[KONTEKS RISET NYATA DARI TOOL (Tier 0)]\n" + "\n\n".join(blocks)
    context += ("\n\nGunakan data di atas sebagai fakta utama. Jangan menebak angka, "
                "judul, atau isi yang tidak ada di data; bila fetch gagal, katakan gagal.")
    return context, steps


def _model_supports_reasoning_effort(
    provider: str, model: str, cfg: Optional[Dict[str, Any]] = None
) -> bool:
    """Return True only when the selected model's config proves reasoning support."""
    try:
        model_info = pc.get_model(provider, model, cfg or {})
    except Exception:
        return False
    if not isinstance(model_info, dict):
        return False
    capabilities = model_info.get("capabilities")
    return bool(isinstance(capabilities, dict) and capabilities.get("reasoning") is True)


def direct_chat(provider: str, model: str, handoff: Dict[str, Any], user_prompt: str,
                attachments: Optional[List[str]] = None, effort: str = "medium",
                max_tokens: int = 4096, tools: bool = True,
                on_delta: Optional[Callable[[str], None]] = None,
                cfg: Optional[Dict[str, Any]] = None,
                workspace: str = "",
                request_timeout: float = 180.0,
                required_tool_call: bool = False,
                tool_schemas: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Satu panggilan Direct API lengkap dengan loop tool-calling yang dibatasi."""
    cfg = cfg or pc.load_config()
    active_tool_schemas = TOOL_SCHEMAS if tool_schemas is None else tool_schemas
    provider = (provider or "").lower()
    base_messages = list(handoff.get("messages") or [])
    system = str(handoff.get("system") or "")

    if provider == "gemini":
        vision = build_vision_content("gemini", user_prompt, attachments)
        contents = list(handoff.get("contents") or [])
        contents.append({"role": "user", "parts": vision["parts"]})
        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]} if system else None,
            "contents": contents,
            "generationConfig": {"temperature": 0.7, "maxOutputTokens": max_tokens},
        }
        if tools:
            payload["tools"] = _gemini_tools(active_tool_schemas)
            if required_tool_call:
                payload["toolConfig"] = {
                    "functionCallingConfig": {"mode": "ANY"},
                }
    else:
        vision = build_vision_content("openai", user_prompt, attachments)
        messages = [{"role": "system", "content": system}] if system else []
        messages.extend(base_messages)
        messages.append({"role": "user", "content": vision["content"] if vision["images"] else user_prompt})
        payload = {"model": model, "messages": messages, "temperature": 0.7, "max_tokens": max_tokens}
        # Provider publik/lokal best-effort tidak dijamin mendukung function calling;
        # jangan kirim parameter tool yang bisa membuat request ditolak.
        supports_tools = provider not in pc.NO_AUTH_PROVIDERS and provider not in pc.LOCAL_PROVIDERS
        if tools and supports_tools:
            payload["tools"] = active_tool_schemas
            payload["tool_choice"] = "required" if required_tool_call else "auto"

    if effort in ("low", "medium", "high"):
        if provider == "gemini":
            # Model Gemini 3.x/4.x aktif: aktifkan thinking untuk semua model
            # kecuali keluarga flash-lite (utility cepat).
            if "lite" not in model:
                payload.setdefault("generationConfig", {})["thinkingConfig"] = {
                    "thinkingBudget": {"low": 1024, "medium": 4096, "high": 8192}[effort]
                }
        elif _model_supports_reasoning_effort(provider, model, cfg):
            # Reasoning is an optional model capability, not a universal
            # OpenAI-compatible parameter. Do not send unsupported fields.
            payload["reasoning_effort"] = effort

    steps: List[str] = []
    total_tokens = 0
    final_text = ""
    streamed_all: List[str] = []
    tool_execution_started = False
    required_tool_call_pending = bool(required_tool_call)
    tool_argument_repair_attempts = 0
    loop_exhausted = False
    loop_messages = payload.get("messages")
    loop_contents = payload.get("contents")
    use_stream = on_delta is not None

    for iteration in range(MAX_LOOP):
        try:
            if use_stream:
                url, headers = _endpoint(provider, model, cfg, stream=True)
                if provider == "gemini":
                    parsed = _stream_gemini(url, headers, payload, on_delta=on_delta)
                else:
                    payload["stream"] = True
                    parsed = _stream_openai(url, headers, payload, provider, on_delta=on_delta, model=model)
            else:
                url, headers = _endpoint(provider, model, cfg)
                data = _post_json(provider, url, headers, payload,
                                   timeout=request_timeout, model=model)
                if provider == "gemini":
                    parsed = _parse_gemini_response(data)
                else:
                    parsed = _parse_openai_response(data)
        except Exception as exc:
            if tool_execution_started:
                _mark_tool_execution_started(exc)
            raise
        total_tokens += int(parsed.get("tokens") or 0)
        if use_stream and parsed.get("content"):
            streamed_all.append(str(parsed["content"]))
        clean, thought = extract_reasoning(parsed.get("content") or "", parsed.get("reasoning") or "")
        if thought:
            for line in thought.splitlines()[:6]:
                if line.strip():
                    _emit_think(line.strip()[:220])
        if clean:
            final_text = clean
        calls = parsed.get("tool_calls") or []
        if not calls:
            if required_tool_call_pending:
                raise HubError(
                    502,
                    "Provider tidak menjalankan tool yang diwajibkan untuk tugas produksi ini. "
                    "Tidak ada aksi produksi yang diklaim selesai.",
                    provider,
                )
            break
        # Validate the entire assistant tool batch before running any command.
        # A malformed batch receives a bounded correction turn from the same model;
        # no partial side effect is allowed while any call in that batch is invalid.
        for call in calls:
            if call.get("validation_error"):
                continue
            try:
                _validate_tool_call_arguments(
                    call.get("arguments") or {},
                    provider,
                    str(call.get("name") or ""),
                    tool_schemas=active_tool_schemas,
                )
            except HubError as exc:
                call["validation_error"] = str(exc)

        batch_has_invalid_arguments = any(call.get("validation_error") for call in calls)
        if batch_has_invalid_arguments:
            tool_argument_repair_attempts += 1
            if tool_argument_repair_attempts > MAX_TOOL_ARGUMENT_REPAIR_ATTEMPTS:
                details = " | ".join(
                    str(call.get("validation_error") or "Batch tool ditolak")
                    for call in calls if call.get("validation_error")
                )
                raise HubError(
                    502,
                    "Provider berulang kali mengirim argumen tool yang tidak sesuai schema; "
                    "tidak ada command dari batch yang ditolak yang dieksekusi. " + details[:280],
                    provider,
                )
        elif required_tool_call_pending:
            # Switch required→auto only after the first schema-valid tool call is
            # available. Invalid function calls do not satisfy the production gate.
            required_tool_call_pending = False
            if provider == "gemini":
                payload["toolConfig"] = {
                    "functionCallingConfig": {"mode": "AUTO"},
                }
            else:
                payload["tool_choice"] = "auto"

        # Catat tool_call assistant + hasil tool.
        if provider == "gemini":
            model_parts = []
            for call in calls:
                native_part = call.get("native_part")
                if isinstance(native_part, dict) and isinstance(native_part.get("functionCall"), dict):
                    # Preserve provider-native metadata (especially Gemini 3
                    # thoughtSignature) exactly as returned by the model.
                    model_parts.append(dict(native_part))
                else:
                    model_parts.append({
                        "functionCall": {
                            "name": call["name"],
                            "args": call["arguments"],
                        }
                    })
            native_content = parsed.get("native_content")
            if isinstance(native_content, dict) and isinstance(native_content.get("parts"), list):
                # Replay the complete ordered model Content, not just the
                # functionCall parts; this preserves thought signatures and
                # any text/thought parts returned alongside tool calls.
                loop_contents.append(dict(native_content))
            else:
                loop_contents.append({"role": "model", "parts": model_parts})
            response_parts = []
            for call in calls:
                if batch_has_invalid_arguments:
                    detail = str(call.get("validation_error") or (
                        "Tool tidak dijalankan karena call lain dalam batch yang sama tidak valid."
                    ))
                    output = (
                        "[TOOL_REJECTED] " + detail +
                        " Tidak ada command dalam batch ini yang dieksekusi. " +
                        "Kirim ulang seluruh batch dengan argumen sesuai schema; " +
                        "run_studio_cli harus memakai object {\"args\":[string, ...]}."
                    )
                else:
                    tool_execution_started = True
                    try:
                        output = _execute_tool(call["name"], call["arguments"] or {}, workspace=workspace)
                    except Exception as exc:
                        _mark_tool_execution_started(exc)
                        raise
                steps.append(f"{call['name']}: {str(output)[:160]}")
                response_parts.append({
                    "functionResponse": {
                        "name": call["name"],
                        "response": {"result": str(output)[:4000]},
                    }
                })
            # Gemini treats multiple functionCall parts in one model Content
            # as parallel calls. Return every functionResponse together in one
            # user Content, in the same order, after the complete model Content.
            loop_contents.append({"role": "user", "parts": response_parts})
            payload["contents"] = loop_contents
        else:
            assistant_msg: Dict[str, Any] = {"role": "assistant", "content": clean or None,
                                             "tool_calls": [
                                                 {"id": c["id"], "type": "function",
                                                  "function": {"name": c["name"],
                                                               "arguments": json.dumps(c["arguments"])}}
                                                 for c in calls]}
            loop_messages.append(assistant_msg)
            for call in calls:
                if batch_has_invalid_arguments:
                    detail = str(call.get("validation_error") or (
                        "Tool tidak dijalankan karena call lain dalam batch yang sama tidak valid."
                    ))
                    output = (
                        "[TOOL_REJECTED] " + detail +
                        " Tidak ada command dalam batch ini yang dieksekusi. " +
                        "Kirim ulang seluruh batch dengan argumen sesuai schema; " +
                        "run_studio_cli harus memakai object {\"args\":[string, ...]}."
                    )
                else:
                    tool_execution_started = True
                    try:
                        output = _execute_tool(call["name"], call["arguments"] or {}, workspace=workspace)
                    except Exception as exc:
                        _mark_tool_execution_started(exc)
                        raise
                steps.append(f"{call['name']}: {str(output)[:160]}")
                loop_messages.append({"role": "tool", "tool_call_id": call["id"],
                                      "name": call["name"], "content": str(output)[:6000]})
            payload["messages"] = loop_messages
        if iteration == MAX_LOOP - 1:
            loop_exhausted = True
            final_text = final_text or "Batas langkah tool tercapai. Lanjutkan dengan instruksi berikutnya."

    if loop_exhausted:
        boundary = "Batas langkah tool tercapai. Lanjutkan dengan instruksi berikutnya."
        if use_stream:
            streamed_text = "\n".join(
                part.strip() for part in streamed_all if part.strip()
            ).strip()
            final_text = "\n\n".join(
                part for part in (streamed_text, boundary) if part
            )
            if on_delta:
                # Streaming chunks were already delivered. Append an explicit
                # boundary marker so the UI cannot present a truncated tool run
                # as a completed assistant response.
                on_delta("\n\n" + boundary)
        else:
            final_text = "\n\n".join(
                part for part in (final_text.strip(), boundary) if part
            )
            if on_delta and final_text:
                on_delta(final_text)
    elif use_stream and streamed_all:
        final_text = "\n".join(part.strip() for part in streamed_all if part.strip()).strip()
    elif on_delta and final_text:
        on_delta(final_text)
    return {
        "content": final_text,
        "tokens": total_tokens,
        "tool_steps": steps,
        "multimodal": bool(vision.get("images")),
        "model": model,
        "provider": provider,
    }


# ---------------------------------------------------------------------------
# CLI agent adapters
# ---------------------------------------------------------------------------

def _cli_binary(provider: str) -> Optional[str]:
    if provider == "antigravity":
        return os.environ.get("ANTIGRAVITY_BIN") or shutil.which("antigravity")
    if provider == "cline":
        return os.environ.get("CLINE_BIN") or shutil.which("cline")
    return None


CLI_HEARTBEAT_SECONDS = 10


def run_cli_agent(provider: str, model: str, handoff_block: str, prompt: str,
                  effort: str = "medium", timeout: int = 900,
                  on_delta: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Jalankan Antigravity/Cline headless dengan blok handoff dari context_manager.

    Output dibaca STREAMING (bukan capture_output): setiap potongan stdout
    diteruskan ke bridge lewat `on_delta`, dan heartbeat `[THINK]` dikirim setiap
    10 detik selama proses masih hidup. Dengan begitu watchdog bridge tidak
    mematikan agen yang sah hanya karena agen butuh waktu lama tanpa output.
    """
    provider = (provider or "").lower()
    if provider == "antigravity":
        raise HubError(
            403,
            "Antigravity CLI tidak dapat dipanggil dari Content Studio. Gunakan CLI resminya secara langsung.",
            provider,
        )
    if provider not in pc.CLI_PROVIDERS:
        raise HubError(403, f"Integrasi CLI {provider} tidak diaktifkan.", provider)
    binary = _cli_binary(provider)
    if not binary:
        raise HubError(0, f"CLI {provider} tidak ditemukan", provider)
    full_prompt = handoff_block + "\n\n" + prompt if handoff_block else prompt
    if provider == "antigravity":
        args = [binary, "--dangerously-skip-permissions"]
        if model and model not in ("default", "smart-auto"):
            args += ["--model", model]
        if effort in ("low", "medium", "high"):
            args += ["--effort", effort]
        args += ["-p", full_prompt]
    else:
        args = [binary, "--json", "--auto-approve", "true"]
        if model and model not in ("default", "smart-auto"):
            args += ["--model", model]
        args += ["-p", full_prompt]
    _emit_step(f"Menjalankan {provider} headless")
    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=_ROOT_DIR,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
    except FileNotFoundError:
        raise HubError(0, f"Binary {provider} tidak ditemukan", provider)
    except Exception as exc:
        raise HubError(0, f"Gagal menjalankan {provider}: {exc}", provider)

    # Baca kedua pipe secara paralel supaya tidak saling mengunci (deadlock).
    out_chunks: List[str] = []
    err_chunks: List[str] = []

    def _reader(stream: Any, sink: List[str], forward: bool) -> None:
        try:
            for line in iter(stream.readline, ""):
                sink.append(line)
                if forward and on_delta:
                    try:
                        on_delta(line)
                    except Exception:
                        pass
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    import threading
    readers = [
        threading.Thread(target=_reader, args=(proc.stdout, out_chunks, True), daemon=True),
        threading.Thread(target=_reader, args=(proc.stderr, err_chunks, False), daemon=True),
    ]
    for reader in readers:
        reader.start()

    started = time.time()
    last_heartbeat = started
    _emit_think(f"{provider} mulai bekerja (streaming aktif)")
    while proc.poll() is None:
        elapsed = time.time() - started
        if elapsed > max(1, int(timeout)):
            try:
                proc.kill()
            except Exception:
                pass
            raise HubError(0, f"{provider} timeout {int(timeout)} detik", provider)
        if time.time() - last_heartbeat >= CLI_HEARTBEAT_SECONDS:
            last_heartbeat = time.time()
            _emit_think(f"{provider} masih bekerja ({int(elapsed)} detik, proses hidup)")
        time.sleep(0.3)

    for reader in readers:
        reader.join(timeout=5)
    raw = "".join(out_chunks)
    stderr_text = "".join(err_chunks)
    if proc.returncode != 0:
        raise HubError(proc.returncode, (stderr_text or raw)[-400:], provider)
    if provider == "cline":
        lines = [ln for ln in raw.splitlines() if ln.strip()]
        texts = []
        for line in lines:
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    texts.append(str(obj.get("text") or obj.get("content") or ""))
            except Exception:
                continue
        if texts:
            raw = "\n".join(t for t in texts if t)
    clean, thought = extract_reasoning(raw, stderr_text)
    if thought:
        _emit_think(thought[:220])
    return {"content": clean.strip(), "tokens": 0, "tool_steps": [], "provider": provider,
            "model": model, "multimodal": False}


# ---------------------------------------------------------------------------
# Working memory sync & turn orchestration
# ---------------------------------------------------------------------------

_CONTEXT_PERSISTENCE_WARNING = (
    "Memori sesi gagal disimpan. Jawaban tetap tersedia, tetapi riwayat atau "
    "konteks percakapan mungkin tidak lengkap."
)


def _append_context_persistence_warning(warnings: List[str]) -> None:
    if _CONTEXT_PERSISTENCE_WARNING not in warnings:
        warnings.append(_CONTEXT_PERSISTENCE_WARNING)


def _persist_context_safely(warnings: List[str], writer: Callable[[], Any]) -> bool:
    try:
        writer()
        return True
    except cm.ContextPersistenceError:
        _append_context_persistence_warning(warnings)
        return False


def _sync_working_memory(workspace: str, session_id: Optional[str]) -> bool:
    project = workspace or ""
    patch: Dict[str, Any] = {"active_project": project}
    if project:
        try:
            from engine.runtime import get_workspaces_dir
            ws_dir = os.path.join(get_workspaces_dir(), project)
        except Exception:
            ws_dir = os.path.join(_ROOT_DIR, "workspaces", project)
        project_file = os.path.join(ws_dir, "project.json")
        if os.path.exists(project_file):
            try:
                with open(project_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    patch["aspect_ratio"] = data.get("aspect_ratio") or data.get("ratio") or ""
                    patch["format_scale"] = data.get("format_scale") or ("long" if data.get("long_form") else "")
            except Exception:
                pass
        try:
            from engine.reference_dna import load_reference_dna
            dna = load_reference_dna(project)
            patch["format_scale"] = dna.get("format_scale") or patch.get("format_scale") or ""
            patch["aspect_ratio"] = dna.get("aspect_ratio") or patch.get("aspect_ratio") or ""
        except Exception:
            pass
        mem_file = os.path.join(ws_dir, "memory.json")
        decisions: List[str] = []
        if os.path.exists(mem_file):
            try:
                with open(mem_file, "r", encoding="utf-8") as f:
                    mem = json.load(f)
                if isinstance(mem, list):
                    decisions = [str(m.get("note") or "") for m in mem if isinstance(m, dict)
                                 and str(m.get("category") or "") in ("decision", "rejected", "style")]
            except Exception:
                pass
        # Suntikkan Panduan Workspace (3 blok) agar ikut jadi konteks aktif
        guide_file = os.path.join(ws_dir, "guide.json")
        if os.path.exists(guide_file):
            try:
                with open(guide_file, "r", encoding="utf-8") as f:
                    g = json.load(f)
                if isinstance(g, dict):
                    labels = {
                        "niche": "Niche",
                        "audience": "Target audiens",
                        "format": "Format & rasio",
                        "narration": "Gaya narasi",
                        "banned": "Larangan",
                        "referenceNotes": "Catatan referensi",
                        "referenceAssets": "Aset patokan",
                        "agentPresets": "Preset agen & pipeline",
                    }
                    for key, label in labels.items():
                        val = str(g.get(key) or "").strip()
                        if val:
                            decisions.append(f"Panduan {label}: {val}")
            except Exception:
                pass
        if decisions:
            patch["locked_decisions"] = decisions[-16:]
        report = os.path.join(ws_dir, "assets", "resolve_report.json")
        if os.path.exists(report):
            try:
                with open(report, "r", encoding="utf-8") as f:
                    rep = json.load(f)
                steps = [f"aset scene {r.get('index')} valid ({r.get('worker')})"
                         for r in (rep.get("results") or []) if r.get("status") in ("resolved", "cached")]
                if steps:
                    patch["completed_steps"] = steps
            except Exception:
                pass
    try:
        cm.refresh_working_memory(session_id, project, patch)
        return True
    except cm.ContextPersistenceError:
        return False


def _resolve_route(provider: str, model: Optional[str], effort: str,
                    user_prompt: str, attachments: Optional[List[str]],
                    workspace: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    provider = (provider or "auto").lower()
    if provider == "antigravity":
        raise HubError(
            403,
            "Integrasi Antigravity CLI dari aplikasi pihak ketiga dinonaktifkan. "
            "Gunakan aplikasi atau CLI resmi Antigravity secara langsung.",
            provider,
        )

    try:
        usage_summary = ut.summary()
    except Exception:
        # Usage ledger is advisory; its outage must not block an otherwise
        # configured provider. The provider response remains the live check.
        usage_summary = None
    profile = tr.classify_task(
        user_prompt, attachments,
        {"active_project": workspace, "aspect_ratio": cfg.get("active_model")},
    )

    def _free_fallback() -> Dict[str, Any]:
        fallback = tr.select_best_route(profile, pc.catalog(cfg), usage_summary)
        if not fallback.get("provider"):
            raise HubError(
                0,
                str(fallback.get("no_provider_reason") or
                    "Tidak ada provider AI gratis yang siap digunakan."),
                provider,
            )
        _emit_think(
            f"Provider {provider} tidak siap; beralih ke "
            f"{fallback.get('provider')}/{fallback.get('model')} melalui Auto Router."
        )
        return fallback

    if provider == "auto":
        route = tr.select_best_route(profile, pc.catalog(cfg), usage_summary)
        if not route.get("provider"):
            raise HubError(
                0,
                str(route.get("no_provider_reason") or
                    "Belum ada provider AI gratis yang siap digunakan."),
                "auto",
            )
        _emit_think(
            f"Mode Auto mendeteksi tugas {route.get('label')} -> memilih "
            f"{route.get('provider')}/{route.get('model')} (model gratis terverifikasi)."
        )
        return route

    if provider not in pc.PROVIDER_IDS:
        raise HubError(0, f"Provider {provider} tidak didukung.", provider)

    configured = pc.is_configured(provider, cfg)
    if not configured:
        if not cfg.get("auto_fallback", True):
            raise HubError(
                0,
                f"Provider {provider} belum dikonfigurasi. Aktifkan fallback otomatis atau konfigurasi provider tersebut.",
                provider,
            )
        return _free_fallback()

    chosen_model = model or (
        cfg.get("active_model")
        if cfg.get("active_provider") == provider and cfg.get("active_model") != "smart-auto"
        else None
    )
    model_info = pc.get_model(provider, chosen_model, cfg)
    if not model_info:
        if not cfg.get("auto_fallback", True):
            raise HubError(0, f"Model yang dipilih untuk provider {provider} tidak tersedia.", provider)
        return _free_fallback()

    return {
        "provider": provider,
        "model": model_info.get("id"),
        "kind": (pc.PROVIDER_META.get(provider) or {}).get("kind", "direct"),
        "configured": configured,
        "task_type": profile["task_type"],
        "label": profile["label"],
        "profile": profile,
        "fallback_chain": [],
    }


def _openrouter_tool_model_fallbacks(
    current_model: str,
    cfg: Dict[str, Any],
    profile: Dict[str, Any],
    seen: set,
    limit: int = 2,
) -> List[Dict[str, Any]]:
    """Return a small bounded list of other verified free OpenRouter tool models."""
    if not profile.get("requires_tools") or limit <= 0:
        return []
    alternates: List[Dict[str, Any]] = []
    for model in pc.provider_models("openrouter", cfg):
        model_id = str(model.get("id") or "").strip()
        if not model_id or model_id in ("openrouter/free", current_model):
            continue
        if model.get("auto_free", model.get("free")) is not True:
            continue
        capabilities = model.get("capabilities") or {}
        if not capabilities.get("tools"):
            continue
        if profile.get("requires_multimodal") and not capabilities.get("multimodal"):
            continue
        key = ("openrouter", model_id)
        if key in seen:
            continue
        seen.add(key)
        alternates.append({
            "provider": "openrouter",
            "model": model_id,
            "kind": "direct",
        })
        if len(alternates) >= limit:
            break
    return alternates


def _fallback_chain_for(route: Dict[str, Any], cfg: Dict[str, Any],
                        profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not cfg.get("auto_fallback", True):
        return []
    catalog = pc.catalog(cfg)
    chain: List[Dict[str, Any]] = []
    seen = {(str(route.get("provider") or ""), str(route.get("model") or ""))}

    # Try explicit OpenRouter free tool models after a dynamic free-router
    # selection; the router may resolve to an endpoint with weaker tool modes.
    if str(route.get("provider") or "").lower() == "openrouter":
        chain.extend(_openrouter_tool_model_fallbacks(
            str(route.get("model") or ""), cfg, profile, seen,
        ))

    try:
        usage_summary = ut.summary()
    except Exception:
        usage_summary = None
    selected = tr.select_best_route(profile, catalog, usage_summary)
    for item in selected.get("fallback_chain") or []:
        key = (str(item.get("provider") or ""), str(item.get("model") or ""))
        if key in seen:
            continue
        seen.add(key)
        chain.append(item)
        # OpenRouter may also appear later in the provider-level fallback chain
        # (for example, when Gemini is the primary free provider).
        if key[0].lower() == "openrouter":
            chain.extend(_openrouter_tool_model_fallbacks(
                key[1], cfg, profile, seen,
            ))
    return chain

def _probe_candidate(provider: str, cfg: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Cek kesiapan lokal sebelum request:
    - CLI: binary tersedia dan sesi autentikasi aktif.
    - direct: provider aktif dan konfigurasi/key tersedia.
    Respons provider saat request tetap menjadi uji ketersediaan sebenarnya.
    """
    try:
        if provider in pc.CLI_PROVIDERS:
            status = pc.cli_provider_status(provider)
            if status.get("authenticated"):
                return True, ""
            return False, str(status.get("detail") or f"CLI {provider} belum login")
        if not pc.is_configured(provider, cfg):
            return False, f"{provider} belum siap (konfigurasi, kunci, atau status nonaktif)"
        return True, ""
    except Exception as exc:
        return False, f"Gagal memeriksa {provider}: {str(exc)[:120]}"


def _is_required_tool_choice_unsupported(exc: Exception, required_tool_call: bool) -> bool:
    """Allow a pipeline to try another provider only for a specific tool-mode incompatibility."""
    if not required_tool_call or not isinstance(exc, HubError) or exc.status not in (400, 404):
        return False
    message = str(exc).lower()
    mentions_tool_mode = any(
        marker in message
        for marker in (
            "tool_choice", "tool choice", "function calling",
            "function call", "tool calling", "tool",
        )
    )
    describes_unsupported = any(
        marker in message
        for marker in (
            "not supported", "unsupported", "does not support",
            "not support", "unknown parameter", "unrecognized",
            "invalid parameter", "invalid value", "no endpoint",
            "no endpoints",
        )
    )
    return mentions_tool_mode and describes_unsupported


def _is_retryable(exc: Exception) -> bool:
    """Kelayakan lanjut ke kandidat berikutnya.

    401/403 (kredensial ditolak) dan 404/410 (model tidak tersedia) tidak di-retry
    ke provider yang sama, tetapi kandidat tersebut dilewati dan provider lain
    tetap dicoba. Error non-provider (tool sudah jalan) ditangani terpisah.
    """
    if isinstance(exc, HubError):
        return (
            exc.status in (0, 401, 403, 404, 408, 409, 410, 429, 500, 502, 503, 504)
            or exc.status >= 500
        )
    return isinstance(exc, (TimeoutError, ConnectionError, OSError))


def _run_durable_csnext_task(
    user_prompt: str, workspace: str, session_id: Optional[str],
    attachments: List[str], provider: str, model: Optional[str], effort: str, mode: str,
    on_delta: Optional[Callable[[str], None]],
    event_callback: Optional[Callable[[Dict[str, Any]], None]],
    cfg: Dict[str, Any], route: Dict[str, Any], profile: Dict[str, Any],
    started: float, context_persistence_warnings: List[str],
) -> Optional[Dict[str, Any]]:
    """Route CS-next tool tasks through the durable CS-owned Agent Orchestrator.

    Returns None when the chosen route cannot run a tool-calling agent so the
    caller can use the existing direct/CLI path. Ordinary chat never enters here.
    """
    ws_id = os.environ.get("CSNEXT_ACTIVE_WORKSPACE_ID", "").strip()
    if not ws_id or attachments:
        return None
    pid = str(route.get("provider") or "").lower()
    if pid in pc.CLI_PROVIDERS or pid in pc.NO_AUTH_PROVIDERS or pid in pc.LOCAL_PROVIDERS:
        return None
    if pid not in pc.PROVIDER_IDS:
        return None
    conv_id = os.environ.get("CSNEXT_ACTIVE_PROJECT_ID", "").strip() or None
    mid = str(route.get("model") or "")
    _emit_think(
        f"Tugas butuh tool: menjalankan durable Agent Orchestrator ({pid}/{mid or 'auto'})."
    )
    from engine import agent_service
    try:
        run = agent_service.start_agent_run(
            ws_id, user_prompt, conv_id, provider=pid, model=mid,
            fallbacks=_fallback_chain_for(route, cfg, profile),
        )
    except Exception as exc:
        raise HubError(502, "Agent run gagal: " + str(exc)[:240], pid) from exc
    for item in run.get("messages") or []:
        if item.get("role") == "tool":
            _emit_step(f"Tool {item.get('name') or 'csnext_workspace'} selesai")
    status = str(run.get("status") or "")
    if status in ("failed", "denied", "cancelled"):
        detail = str(run.get("error") or status)
        raise HubError(502, "Agent run tidak selesai: " + detail[:240], pid)
    reply = str(((run.get("result") or {}).get("content")) or "").strip()
    if status == "awaiting_approval":
        pending = run.get("pending_approval") or {}
        reply = reply or (
            "Aksi " + str(pending.get("name") or "tool") +
            " menunggu persetujuan pengguna di UI sebelum dijalankan."
        )
    if not reply:
        raise HubError(502, "Agent run selesai tanpa jawaban akhir.", pid)
    if on_delta:
        on_delta(reply)
    used_provider = str(run.get("provider") or pid)
    used_model = str(run.get("model") or mid)
    conversation = str(run.get("project_id") or conv_id or "")
    if conversation:
        try:
            from engine.conversations import append_conversation_message
            append_conversation_message(ws_id, conversation, "user", user_prompt)
            append_conversation_message(ws_id, conversation, "assistant", reply)
        except Exception:
            pass
    _persist_context_safely(
        context_persistence_warnings,
        lambda: cm.record_turn(
            "user", user_prompt, used_model, used_provider, "", session_id,
            workspace, attachments=[],
        ),
    )
    _persist_context_safely(
        context_persistence_warnings,
        lambda: cm.record_turn(
            "assistant", reply, used_model, used_provider,
            f"durable_agent_run:{run.get('run_id')}", session_id, workspace, attachments=[],
        ),
    )
    try:
        ut.record_usage(used_provider, used_model, tokens=0, requests=0)
    except Exception:
        pass
    tool_steps = [
        f"{item.get('name') or 'tool'}: durable agent step"
        for item in (run.get("messages") or []) if item.get("role") == "tool"
    ]
    meta = {
        "mode": "auto" if (provider or "auto").lower() == "auto" else "manual",
        "taskType": profile.get("task_type"),
        "provider": used_provider,
        "model": used_model,
        "multimodal": False,
        "tokens": 0,
        "latencyMs": int((time.time() - started) * 1000),
        "switchedFrom": "",
        "fallback_reason": "",
        "orchestrator": "durable",
        "agent_run_id": run.get("run_id"),
        "agent_status": status,
        "memory_persisted": not context_persistence_warnings,
        "memory_warning": (
            _CONTEXT_PERSISTENCE_WARNING if context_persistence_warnings else ""
        ),
    }
    _emit_meta(meta)
    if event_callback:
        try:
            event_callback({"type": "meta", **meta})
        except Exception:
            pass
    return {
        "status": "ok",
        "reply": reply,
        "provider": used_provider,
        "model": used_model,
        "task_type": profile.get("task_type"),
        "meta": meta,
        "steps": [
            {"tool": s.split(":")[0], "status": "done", "detail": s[:160]}
            for s in tool_steps
        ],
    }


def run_agent_turn(
    user_prompt: str,
    workspace: str = "",
    session_id: Optional[str] = None,
    attachments: Optional[List[str]] = None,
    provider: str = "auto",
    model: Optional[str] = None,
    effort: Optional[str] = None,
    mode: str = "director",
    on_delta: Optional[Callable[[str], None]] = None,
    event_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Eksekusi satu giliran agen lewat hub: route → handoff → fallback → record."""
    cfg = pc.load_config()
    effort = (effort or cfg.get("reasoning_effort") or "medium").lower()
    attachments = [a for a in (attachments or []) if a]
    started = time.time()
    context_persistence_warnings: List[str] = []
    if not _sync_working_memory(workspace, session_id):
        _append_context_persistence_warning(context_persistence_warnings)

    # Tier 0: jika pesan memuat URL YouTube/artikel, ambil data NYATA lebih dulu
    # (timer ketat) lalu susun brief riset sebelum model mana pun menebak.
    prefetch_context, prefetch_steps = _prefetch_url_context(user_prompt, cfg)
    if prefetch_context:
        user_prompt = prefetch_context + "\n\n" + user_prompt

    route = _resolve_route(provider, model, effort, user_prompt, attachments, workspace, cfg)
    if not route.get("configured", True) and not cfg.get("auto_fallback", True):
        raise HubError(0, f"Provider {route.get('provider')} belum dikonfigurasi", route.get("provider", ""))

    profile = route.get("profile") or tr.classify_task(user_prompt, attachments)
    if profile.get("requires_tools"):
        durable = _run_durable_csnext_task(
            user_prompt, workspace, session_id, attachments, provider, model,
            effort, mode, on_delta, event_callback, cfg, route, profile,
            started, context_persistence_warnings,
        )
        if durable is not None:
            return durable
    chain = _fallback_chain_for(route, cfg, profile)
    candidates = [{"provider": route.get("provider"), "model": route.get("model"),
                   "kind": route.get("kind", "direct")}] + chain
    switched_from = ""
    last_error = ""
    failures: List[str] = []
    result: Optional[Dict[str, Any]] = None
    used: Dict[str, Any] = {}

    # Setiap kandidat melacak sendiri apakah sudah ada delta parsial terkirim.
    stream_state = {"partial": False}

    def _tracked_delta(chunk: str) -> None:
        if not on_delta:
            return
        if chunk:
            stream_state["partial"] = True
        on_delta(chunk)

    def _reset_partial_stream() -> None:
        """Kirim reset in-band agar bridge/UI membuang teks kandidat yang gagal."""
        if not on_delta or not stream_state.get("partial"):
            return
        try:
            on_delta(STREAM_RESET_MARKER)
        except Exception:
            pass
        stream_state["partial"] = False
        _emit_step("Teks parsial dibatalkan sebelum fallback")

    for idx, cand in enumerate(candidates):
        pid = str(cand.get("provider") or "")
        mid = str(cand.get("model") or "")
        if not pid:
            continue
        if attachments and pid in pc.CLI_PROVIDERS:
            last_error = f"Provider CLI {pid} tidak menerima lampiran multimodal"
            failures.append(f"{pid}: {last_error}")
            _emit_think(f"Lewati {pid} - lampiran harus diproses oleh provider multimodal")
            continue
        ready, probe_error = _probe_candidate(pid, cfg)
        if not ready:
            failures.append(f"{pid}: {probe_error}")
            last_error = f"{pid}: {probe_error}"
            _emit_think(f"Lewati {pid} - {probe_error}")
            continue
        stream_state["partial"] = False
        reserved = False
        try:
            handoff = cm.build_handoff_payload(
                session_id, pid, mid, workspace, extra_system=_base_system_prompt(mode, user_prompt)
            )
            try:
                reservation = ut.reserve_request(pid, mid)
                if not isinstance(reservation, tuple) or len(reservation) != 2:
                    raise RuntimeError("Hasil reservasi kuota tidak valid")
                reserved, quota = reservation
            except Exception as quota_error:
                reserved = False
                quota = {"status": "unknown", "error": str(quota_error)[:120]}
            if not reserved:
                quota_status = str((quota or {}).get("status") or "unknown").lower() if isinstance(quota, dict) else "unknown"
                if quota_status in ("exhausted", "cooldown", "rate_limited", "disabled"):
                    last_error = f"{pid} kuota tidak tersedia ({quota_status})"
                    failures.append(f"{pid}: {last_error}")
                    next_pid = str((candidates[idx + 1] or {}).get("provider") or "") if idx + 1 < len(candidates) else ""
                    switched_from = switched_from or pid
                    if next_pid:
                        _emit_think(f"Kuota {pid} tidak tersedia, mengalihkan otomatis ke {next_pid}")
                    else:
                        _emit_think(f"Kuota {pid} tidak tersedia; kandidat terakhir dilewati")
                    continue
                _emit_think(f"Status kuota {pid} tidak diketahui; mencoba provider dan memakai respons aktual sebagai penentu.")
            if pid in pc.CLI_PROVIDERS:
                result = run_cli_agent(pid, mid, handoff.get("handoff_block", ""),
                                       user_prompt, effort,
                                       on_delta=_tracked_delta if on_delta else None)
            else:
                result = direct_chat(
                    pid, mid, handoff, user_prompt, attachments, effort,
                    on_delta=_tracked_delta if on_delta else None,
                    cfg=cfg, workspace=workspace,
                    required_tool_call=bool(profile.get("requires_tools")),
                )
            if not str(result.get("content") or "").strip() and not result.get("tool_steps"):
                raise HubError(
                    502,
                    "Provider mengembalikan respons kosong tanpa teks atau eksekusi tool. "
                    "Permintaan tidak boleh dianggap berhasil.",
                    pid,
                )
            used = {"provider": pid, "model": result.get("model") or mid}
            break
        except Exception as exc:
            last_error = str(exc)[:200]
            failures.append(f"{pid}/{mid or 'default'}: {last_error}")
            # Teks parsial kandidat ini TIDAK boleh bercampur dengan fallback.
            _reset_partial_stream()
            if reserved:
                try:
                    ut.record_usage(pid, mid, requests=0, error=True)
                except Exception:
                    pass
            if isinstance(exc, HubError):
                try:
                    if exc.retry_after:
                        ut.mark_retry_after(
                            pid, exc.retry_after,
                            model=mid if exc.status == 429 else "",
                        )
                    elif exc.status == 429:
                        # Groq rate limits are model-scoped; do not cool down
                        # every other available model in the same account.
                        ut.mark_retry_after(pid, 60, model=mid)
                    elif exc.status in (401, 403):
                        # Kredensial ditolak: cooldown 15 menit atau sampai tes manual sukses.
                        ut.mark_retry_after(pid, 900)
                    elif exc.status in (0, 408, 500, 502, 503, 504):
                        ut.mark_retry_after(pid, 30)
                except Exception:
                    pass
            required_tool_call = bool(profile.get("requires_tools"))
            # Avoid replaying production side effects after a tool has started.
            retry_safe = not bool(getattr(exc, "_contentstudio_tool_execution_started", False))
            if retry_safe and idx < len(candidates) - 1 and (
                _is_retryable(exc)
                or _is_required_tool_choice_unsupported(exc, required_tool_call)
            ):
                switched_from = switched_from or pid
                next_pid = str((candidates[idx + 1] or {}).get("provider") or "")
                _emit_think(f"Mengalihkan otomatis ke {next_pid} setelah {last_error[:120]}")
                continue
            raise

    if result is None:
        detail = " | ".join(failures[:4]) if failures else (last_error or "Semua provider gagal")
        raise HubError(
            0,
            "Tidak ada provider AI yang bisa menjawab. " + detail +
            " - buka Pengaturan AI untuk melengkapi API Key atau provider publik/lokal.",
            route.get("provider", ""),
        )

    reply = str(result.get("content") or "").strip()
    tool_steps = list(prefetch_steps) + list(result.get("tool_steps") or [])
    tokens = int(result.get("tokens") or 0)
    used_provider = used.get("provider") or route.get("provider") or ""
    used_model = used.get("model") or route.get("model") or ""
    # Request count was atomically reserved before network I/O. Persist only
    # the returned token usage here so one attempt is never counted twice.
    ut.record_usage(used_provider, used_model, tokens=tokens, requests=0)

    visual_summaries: Dict[str, str] = {}
    if attachments and result.get("multimodal"):
        summary_source = reply[:1200] if reply else "Analisis visual selesai."
        for path in attachments:
            visual_summaries[path] = summary_source
    _persist_context_safely(
        context_persistence_warnings,
        lambda: cm.record_turn(
            "user", user_prompt, used_model, used_provider, "", session_id,
            workspace, attachments=attachments
        ),
    )
    _persist_context_safely(
        context_persistence_warnings,
        lambda: cm.record_turn(
            "assistant", reply, used_model, used_provider,
            " ; ".join(tool_steps)[:600], session_id, workspace,
            attachments=attachments, visual_summaries=visual_summaries
        ),
    )
    for step in tool_steps:
        _persist_context_safely(
            context_persistence_warnings,
            lambda step=step: cm.add_completed_step(step, session_id, workspace),
        )

    meta = {
        "mode": "auto" if (provider or "auto").lower() == "auto" else "manual",
        "taskType": profile.get("task_type"),
        "provider": used_provider,
        "model": used_model,
        "multimodal": bool(result.get("multimodal")),
        "tokens": tokens,
        "latencyMs": int((time.time() - started) * 1000),
        "switchedFrom": switched_from,
        "fallback_reason": (" | ".join(failures[:4])[:400] if switched_from else ""),
        "memory_persisted": not context_persistence_warnings,
        "memory_warning": (
            _CONTEXT_PERSISTENCE_WARNING if context_persistence_warnings else ""
        ),
    }
    _emit_meta(meta)
    if event_callback:
        try:
            event_callback({"type": "meta", **meta})
        except Exception:
            pass

    if not reply:
        # Never disguise an empty model completion as a successful response.
        # Tool side effects may already exist, so report an explicit partial state
        # rather than silently retrying and potentially duplicating production work.
        reply = (
            f"Eksekusi berhenti setelah {len(result.get('tool_steps') or [])} langkah tool "
            "tanpa jawaban akhir dari provider. Status keseluruhan belum terkonfirmasi; "
            "periksa kondisi proyek sebelum mengulang langkah produksi."
        )
    return {
        "status": "ok",
        "reply": reply,
        "provider": used_provider,
        "model": used_model,
        "task_type": profile.get("task_type"),
        "meta": meta,
        "steps": [{"tool": s.split(":")[0], "status": "done", "detail": s[:160]} for s in tool_steps],
    }


def cli_main(argv: Optional[List[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="llm_hub.py", description="ContentStudio Unified Agent Hub V3.7")
    parser.add_argument("prompt", nargs="?", default="")
    parser.add_argument("--workspace", default="")
    parser.add_argument("--session-id", default=None)
    parser.add_argument("--provider", default="auto")
    parser.add_argument("--model", default=None)
    parser.add_argument("--effort", default=None, choices=["low", "medium", "high"])
    parser.add_argument("--attachment", action="append", default=[])
    parser.add_argument("--mode", default="director")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    if not args.prompt:
        print("ContentStudio Agent Hub V3.7 siap.")
        return 0
    res = run_agent_turn(args.prompt, args.workspace, args.session_id, args.attachment,
                         args.provider, args.model, args.effort, args.mode)
    print(res["reply"])
    return 0


if __name__ == "__main__":
    raise SystemExit(cli_main())
