#!/usr/bin/env python3
"""
ContentStudio Provider Catalog & Hub Configuration (V3.8)

Mengelola `engine/provider_registry.json` sebagai registry provider tunggal:
- auto (Auto Router)
- antigravity (CLI bawaan)
- gemini (Google Gemini Direct)
- groq (Groq Direct)
- openrouter (OpenRouter Direct)
- custom (Custom OpenAI-Compatible)

Nol hardcode model tebakan: verified_models untuk gemini, groq, openrouter
awalnya kosong ([]) dan hanya terisi setelah live verifikasi koneksi API sukses.
"""

import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if sys.path and sys.path[0] == _SCRIPT_DIR:
    sys.path.pop(0)
_ROOT_DIR = os.path.dirname(_SCRIPT_DIR)
if _ROOT_DIR not in sys.path:
    sys.path.append(_ROOT_DIR)

import json
import shutil
import subprocess
import tempfile
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from engine.runtime import get_root_dir

CONFIG_REL_PATH = os.path.join("config", "providers.json")

# Batas tegas untuk kesehatan provider CLI (Antigravity, dll).
# - Cek cepat PASIF : tanpa spawn, < 50 ms (dipakai jalur chat & katalog)
# - Tes AKTIF        : `--version` + `-p ping`, maks 20 detik (tombol Tes Koneksi)
CLI_STATUS_TIMEOUT_SECONDS = 20
CLI_STATUS_TTL_SECONDS = 120
CLI_STATUS_CACHE_TTL_SECONDS = 24 * 3600
OPENROUTER_PRICING_EVIDENCE_TTL_SECONDS = 24 * 3600

# Model Gemini AKTIF (Desember 2026). Keluarga 1.0/1.5/2.0 dan 3-pro-preview
# sudah pensiun, jadi tidak boleh dipakai sebagai default/fallback.
GEMINI_FAST_MODEL = "gemini-3.5-flash-lite"
GEMINI_FAST_FALLBACK = "gemini-3.1-flash-lite"
GEMINI_VISION_MODEL = "gemini-3.8-flash"
GEMINI_VISION_FALLBACKS = ("gemini-4-hydrogen", "gemini-3.5-flash-lite")
GEMINI_DEEP_MODELS = ("gemini-4-hydrogen",)

# Allowlist ketat: hanya model chat yang secara eksplisit tersedia pada Gemini
# API Free Tier. Model baru/berbayar tidak otomatis dianggap gratis.
GEMINI_FREE_CHAT_MODELS = frozenset({
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3-flash-preview",
})
# Groq documents these models on its Free Plan and explicitly supports tool use.
# Keep this allowlist narrow: unknown Groq models remain manual-only so Auto can
# never silently route to a billable model.
GROQ_FREE_CHAT_MODELS = frozenset({
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
})
GROQ_TOOL_MODELS = GROQ_FREE_CHAT_MODELS

GEMINI_RETIRED_PREFIXES = (
    "gemini-1.0", "gemini-1.5", "gemini-2.0-flash", "gemini-3-pro-preview",
    "text-embedding-004",
)
# Model non-chat (embedding/TTS/vision-image) tidak pernah dipakai untuk chat.
NON_CHAT_MODEL_HINTS = ("embedding", "aqa", "tts", "-image", "-live", "audio")


def is_deprecated_model(model_id: str) -> bool:
    """True bila model sudah shutdown/pensiun atau bukan model chat."""
    mid = str(model_id or "").lower().strip()
    if not mid:
        return True
    if any(mid.startswith(prefix) for prefix in GEMINI_RETIRED_PREFIXES):
        return True
    return any(hint in mid for hint in NON_CHAT_MODEL_HINTS)

# Sesi login interaktif headless (PTY): URL OAuth diambil dari output,
# kode otorisasi dikirim ke stdin proses yang tetap hidup.
CLI_LOGIN_SESSION_TIMEOUT_SECONDS = 180
CLI_LOGIN_URL_WAIT_SECONDS = 30
CLI_LOGIN_ARGS_ENV = "ANTIGRAVITY_LOGIN_ARGS"


def cli_login_state_path() -> str:
    return os.path.join(get_root_dir(), "config", "cli_login_state.json")


def cli_status_cache_path() -> str:
    return os.path.join(get_root_dir(), "config", "cli_status_cache.json")


def cli_login_code_path() -> str:
    return os.path.join(get_root_dir(), "config", "cli_login_code.txt")

CLI_BINARY_ENV = {
    "cline": "CLINE_BIN",
}

# Petunjuk kegagalan autentikasi dari CLI (OAuth/API key belum aktif).
CLI_AUTH_ERROR_HINTS = (
    "unauthorized", "not logged in", "not authenticated", "login required",
    "please log in", "please login", "run login", "sign in", "api key",
    "credentials", "401", "403", "auth",
)

REGISTRY_PATH = os.path.join(_SCRIPT_DIR, "provider_registry.json")

# Registry bawaan dipakai hanya bila provider_registry.json hilang/rusak, agar
# engine tetap beroperasi. Test penjaga memastikan file JSON dan daftar ini sama.
_FALLBACK_REGISTRY: List[Dict[str, Any]] = [
    {"id": "gemini", "label": "Google Gemini", "kind": "direct", "format": "gemini",
     "base_url": "https://generativelanguage.googleapis.com/v1beta",
     "env_keys": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GEMINI_API_KEY"],
     "free_status": "free_tier", "key_required": True, "login_supported": False,
     "enabled_by_default": True, "web_id": "gemini_free"},
    {"id": "groq", "label": "Groq", "kind": "direct", "format": "openai",
     "base_url": "https://api.groq.com/openai/v1", "env_keys": ["GROQ_API_KEY"],
     "free_status": "free_tier", "key_required": True, "login_supported": False,
     "enabled_by_default": True, "web_id": None},
    {"id": "cerebras", "label": "Cerebras (Trial)", "kind": "direct", "format": "openai",
     "base_url": "https://api.cerebras.ai/v1", "env_keys": ["CEREBRAS_API_KEY"],
     "free_status": "trial", "key_required": True, "login_supported": False,
     "enabled_by_default": True, "web_id": None},
    {"id": "openrouter", "label": "OpenRouter", "kind": "direct", "format": "openai",
     "base_url": "https://openrouter.ai/api/v1", "env_keys": ["OPENROUTER_API_KEY"],
     "free_status": "free_tier", "key_required": True, "login_supported": False,
     "enabled_by_default": True, "web_id": None},
    {"id": "nvidia", "label": "NVIDIA NIM (Trial)", "kind": "direct", "format": "openai",
     "base_url": "https://integrate.api.nvidia.com/v1", "env_keys": ["NVIDIA_API_KEY"],
     "free_status": "trial", "key_required": True, "login_supported": False,
     "enabled_by_default": True, "web_id": None},
    {"id": "kilo", "label": "Kilo Gateway (Publik)", "kind": "no-auth", "format": "openai",
     "base_url": "https://ai-gateway.kilo.ai/api/v1", "env_keys": [],
     "free_status": "free_best_effort", "key_required": False, "login_supported": False,
     "enabled_by_default": True, "web_id": "kilo_free",
     "default_models": [{"id": "kilo-auto/free", "multimodal": True, "tools": False, "speed": "fast"}]},
    {"id": "horde", "label": "AI Horde (Publik)", "kind": "no-auth", "format": "openai",
     "base_url": "https://oai.aihorde.net/v1", "env_keys": [],
     "free_status": "free_best_effort", "key_required": False, "login_supported": False,
     "enabled_by_default": True, "web_id": "horde_free",
     "default_models": [
         {"id": "koboldcpp/Llama-3.2-3B-Instruct", "multimodal": False, "tools": False, "speed": "slow"},
         {"id": "koboldcpp/Qwen3-0.6B", "multimodal": False, "tools": False, "speed": "slow"},
         {"id": "koboldcpp/L3-8B-Stheno-v3.4-Q4_K_M", "multimodal": False, "tools": False, "speed": "slow"},
     ]},
    {"id": "ollama", "label": "Ollama (Lokal)", "kind": "local", "format": "openai",
     "base_url": "", "default_base_url": "http://127.0.0.1:11434/v1",
     "env_keys": ["OLLAMA_BASE_URL"],
     "free_status": "free_local", "key_required": False, "login_supported": False,
     "enabled_by_default": False, "web_id": "ollama_local", "default_models": []},
    {"id": "custom", "label": "Custom Endpoint", "kind": "direct", "format": "openai",
     "base_url": "", "env_keys": ["CUSTOM_API_KEY", "CUSTOM_BASE_URL", "CUSTOM_MODEL"],
     "free_status": "manual", "key_required": False, "login_supported": False,
     "enabled_by_default": True, "web_id": None},
]

VALID_KINDS = ("direct", "no-auth", "local", "cli", "router")


def load_provider_registry() -> Dict[str, Any]:
    """Baca engine/provider_registry.json sebagai sumber kebenaran tunggal."""
    with open(REGISTRY_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get("providers"), list):
        raise ValueError("provider_registry.json tidak valid")
    return data


def _build_registry() -> List[Tuple[str, Dict[str, Any]]]:
    raw = _FALLBACK_REGISTRY
    try:
        raw = load_provider_registry().get("providers") or _FALLBACK_REGISTRY
    except Exception:
        pass
    entries: List[Tuple[str, Dict[str, Any]]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        pid = str(item.get("id") or "").strip().lower()
        if not pid:
            continue
        meta = dict(item)
        meta.pop("id", None)
        meta["label"] = str(meta.get("label") or pid)
        meta["kind"] = str(meta.get("kind") or "direct")
        meta["format"] = str(meta.get("format") or "openai")
        meta["needs_account_id"] = False
        entries.append((pid, meta))
    return entries or [
        (str(item["id"]), {**{k: v for k, v in item.items() if k != "id"}, "needs_account_id": False})
        for item in _FALLBACK_REGISTRY
    ]


_REGISTRY_ENTRIES = _build_registry()
PROVIDER_META: Dict[str, Dict[str, Any]] = {pid: meta for pid, meta in _REGISTRY_ENTRIES}
PROVIDER_IDS: Tuple[str, ...] = tuple(pid for pid, _ in _REGISTRY_ENTRIES)
DIRECT_PROVIDERS = tuple(p for p in PROVIDER_IDS if PROVIDER_META[p].get("kind") == "direct")
NO_AUTH_PROVIDERS = tuple(p for p in PROVIDER_IDS if PROVIDER_META[p].get("kind") == "no-auth")
LOCAL_PROVIDERS = tuple(p for p in PROVIDER_IDS if PROVIDER_META[p].get("kind") == "local")
CLI_PROVIDERS = tuple(p for p in PROVIDER_IDS if PROVIDER_META[p].get("kind") == "cli")


def cli_binary_path(provider: str) -> str:
    """Path binary CLI nyata (env override dulu, lalu PATH sistem)."""
    provider = (provider or "").lower()
    env_key = CLI_BINARY_ENV.get(provider)
    if env_key:
        override = os.environ.get(env_key, "").strip()
        if override and os.path.exists(override):
            return override
    if provider not in CLI_BINARY_ENV:
        return ""
    return shutil.which(provider) or ""


def _cli_run(binary: str, args: List[str], timeout: int) -> Tuple[int, str]:
    """Jalankan CLI dengan timeout tegas; tidak pernah melempar exception ke pemanggil."""
    try:
        proc = subprocess.run(
            [binary] + args,
            capture_output=True,
            text=True,
            timeout=max(1, timeout),
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        return int(proc.returncode), output
    except subprocess.TimeoutExpired:
        return 124, f"CLI tidak merespons dalam {timeout} detik"
    except FileNotFoundError:
        return 127, "Binary CLI tidak ditemukan"
    except Exception as exc:
        return 1, str(exc)


def _load_cli_status_cache() -> Dict[str, Any]:
    path = cli_status_cache_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_cli_status_cache(cache: Dict[str, Any]) -> None:
    try:
        path = cli_status_cache_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _write_private_file(path, json.dumps(cache, indent=2, ensure_ascii=False))
    except Exception:
        pass


def _cli_auth_marker_path() -> str:
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return os.path.join(home, ".antigravity_auth_ok")


def _cli_login_marker_present() -> bool:
    """Cek murah (< 50 ms) penanda login/token CLI di disk tanpa men-spawn CLI."""
    try:
        if os.path.exists(_cli_auth_marker_path()):
            return True
        state = read_cli_login_state()
        return str(state.get("state") or "") == "success"
    except Exception:
        return False


def cli_provider_status(provider: str, force: bool = False) -> Dict[str, Any]:
    """
    Status autentikasi provider CLI dalam dua tingkat:

    - Cek cepat PASIF (< 50 ms, jalur chat & katalog): HANYA memeriksa
      keberadaan binary + penanda login/token di disk. Tidak pernah men-spawn
      `agy`, jadi chat tidak pernah menunggu probe `-p ping`.
    - Tes AKTIF (`force=True`, tombol Tes Koneksi & tepat setelah login):
      menjalankan `--version` + `-p ping` sungguhan (maks 20 detik), lalu
      hasilnya ditulis ke `config/cli_status_cache.json` (TTL 24 jam) agar
      proses Python berikutnya membacanya secara instan.

    Return auth_status: connected | not_logged_in | unavailable.
    """
    provider = (provider or "").lower()
    now = time.time()
    binary = cli_binary_path(provider)

    if provider not in CLI_PROVIDERS:
        return {"provider": provider, "auth_status": "unavailable",
                "authenticated": False, "binary": binary, "detail":
                f"Provider {provider} bukan provider CLI", "checked_at": now}

    cache = _load_cli_status_cache()
    tested = cache.get(provider) if isinstance(cache.get(provider), dict) else {}
    tested_at = float(tested.get("tested_at") or 0)
    fresh_test = bool(tested_at) and (now - tested_at) < CLI_STATUS_CACHE_TTL_SECONDS

    if not force and fresh_test:
        if not binary:
            return {"provider": provider, "auth_status": "unavailable",
                    "authenticated": False, "binary": "",
                    "detail": f"Binary CLI {provider} tidak terpasang",
                    "checked_at": tested_at, "source": "active-cache"}
        result = dict(tested)
        result.update({"binary": binary, "checked_at": tested_at,
                       "source": "active-cache"})
        return result

    if not binary:
        return {"provider": provider, "auth_status": "unavailable",
                "authenticated": False, "binary": "",
                "detail": f"Binary CLI {provider} tidak terpasang",
                "checked_at": now, "source": "passive"}

    if not force:
        if _cli_login_marker_present():
            return {"provider": provider, "auth_status": "connected",
                    "authenticated": True, "binary": binary, "version": "",
                    "detail": "Penanda login ditemukan (cek pasif, tanpa probe)",
                    "checked_at": now, "source": "passive"}
        return {"provider": provider, "auth_status": "not_logged_in",
                "authenticated": False, "binary": binary, "version": "",
                "detail": "Belum ada penanda login. Tekan Login atau Tes Koneksi.",
                "checked_at": now, "source": "passive"}

    # ── Tes AKTIF (hanya tombol Tes Koneksi / setelah login) ────────────────
    code, version_out = _cli_run(binary, ["--version"], 8)
    if code != 0:
        if isinstance(cache.get(provider), dict):
            cache.pop(provider, None)
            _save_cli_status_cache(cache)
        return {"provider": provider, "auth_status": "unavailable",
                "authenticated": False, "binary": binary,
                "detail": (version_out or f"CLI keluar dengan kode {code}")[:180],
                "checked_at": now, "source": "active"}

    probe_code, probe_out = _cli_run(
        binary, ["--dangerously-skip-permissions", "-p", "ping"],
        CLI_STATUS_TIMEOUT_SECONDS)
    lowered = (probe_out or "").lower()
    has_output = bool((probe_out or "").strip())
    auth_error = probe_code != 0 and any(hint in lowered for hint in CLI_AUTH_ERROR_HINTS)

    if auth_error:
        auth_status = "not_logged_in"
        detail = "CLI belum login. Jalankan Login untuk autentikasi."
    elif probe_code == 0 and has_output:
        auth_status = "connected"
        detail = "CLI merespons & terautentikasi"
    elif probe_code == 124:
        auth_status = "unavailable"
        detail = (probe_out or "CLI timeout")[:180]
    else:
        auth_status = "not_logged_in" if probe_code != 0 else "connected"
        detail = (probe_out or f"CLI keluar dengan kode {probe_code}")[:180]

    status = {
        "provider": provider,
        "auth_status": auth_status,
        "authenticated": auth_status == "connected",
        "binary": binary,
        "version": (version_out or "")[:120],
        "detail": detail,
        "checked_at": now,
        "source": "active",
    }
    # Hasil tes aktif yang SUKSES dipakai langsung oleh proses Python berikut.
    # Hasil gagal tidak di-cache agar cek pasif (penanda disk) tetap dipakai.
    if auth_status == "connected":
        cache[provider] = dict(status, tested_at=now)
        _save_cli_status_cache(cache)
    elif isinstance(cache.get(provider), dict):
        cache.pop(provider, None)
        _save_cli_status_cache(cache)
    return status


def provider_status(provider: str, force: bool = False) -> Dict[str, Any]:
    """Status nyata provider (dipakai tombol Tes Koneksi): katalog + uji chat."""
    provider = (provider or "").lower()
    if provider in CLI_PROVIDERS:
        return cli_provider_status(provider, force=force)
    if provider not in PROVIDER_IDS:
        return {"provider": provider, "auth_status": "unavailable",
                "authenticated": False, "detail": "Provider tidak dikenali"}
    cfg = load_config()
    meta = PROVIDER_META.get(provider) or {}
    kind = str(meta.get("kind") or "direct")
    if kind == "direct" and provider != "custom" and not resolve_key(provider, cfg):
        return {"provider": provider, "auth_status": "not_configured",
                "authenticated": False, "detail": "API Key belum diisi"}
    if kind == "local" and not resolve_base_url(provider, cfg):
        return {"provider": provider, "auth_status": "not_configured",
                "authenticated": False, "detail": "Base URL lokal belum diatur"}
    if kind == "no-auth" and not _provider_enabled(provider, cfg):
        return {"provider": provider, "auth_status": "not_configured",
                "authenticated": False, "detail": "Provider publik dinonaktifkan"}
    res = verify_and_fetch_models(provider, probe_inference=True)
    if res.get("ok"):
        # Tes manual yang sukses membersihkan cooldown provider.
        try:
            from engine import usage_tracker
            usage_tracker.clear_retry_after(provider)
        except Exception:
            pass
        return {"provider": provider, "auth_status": "connected", "authenticated": True,
                "detail": f"{res.get('count', 0)} model terverifikasi live + uji chat OK",
                "inference_ok": True, "count": int(res.get("count", 0))}
    return {"provider": provider, "auth_status": "unavailable" if kind in ("no-auth", "local") else "not_configured",
            "authenticated": False, "inference_ok": False,
            "detail": str(res.get("error") or "Verifikasi provider gagal")[:200]}


def cli_login_args(provider: str) -> List[str]:
    """Argumen sesi login interaktif resmi CLI (OAuth), bukan perintah one-shot."""
    override = os.environ.get(CLI_LOGIN_ARGS_ENV, "").strip()
    if override:
        return override.split()
    binary = cli_binary_path(provider)
    if binary:
        _code, help_out = _cli_run(binary, ["--help"], 8)
        lowered = (help_out or "").lower()
        if "acp" in lowered and "--login" in lowered:
            return ["acp", "--login"]
        if "login" in lowered:
            return ["login"]
    # Antigravity membuka alur OAuth pada sesi interaktif `-p` (alur yang terbukti).
    return ["-p", "ping"]


def read_cli_login_state() -> Dict[str, Any]:
    path = cli_login_state_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_json_atomic(path: str, payload: Dict[str, Any]) -> bool:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _write_private_file(path, json.dumps(payload, indent=2, ensure_ascii=False))
        return True
    except Exception:
        return False


def start_cli_login_session(provider: str, wait_seconds: int = CLI_LOGIN_URL_WAIT_SECONDS) -> Dict[str, Any]:
    """
    Buka sesi login interaktif headless (PTY) yang TETAP HIDUP:
    - menangkap URL OAuth Google dari output proses,
    - menyimpan state ke config/cli_login_state.json,
    - meneruskan kode otorisasi (config/cli_login_code.txt) ke stdin proses,
    - timeout tegas 3 menit. Tidak ada lagi `cli-login` one-shot yang gagal.
    """
    provider = (provider or "").lower()
    if provider not in CLI_PROVIDERS:
        return {"ok": False, "provider": provider, "state": "failed",
                "error": f"Provider {provider} bukan provider CLI"}
    binary = cli_binary_path(provider)
    if not binary:
        return {"ok": False, "provider": provider, "state": "failed",
                "error": f"Binary CLI {provider} tidak terpasang"}

    # Pakai cache status singkat agar tombol Login tidak menunggu probe 20 detik.
    existing = cli_provider_status(provider)
    if existing.get("authenticated"):
        return {"ok": True, "provider": provider, "state": "success", "url": "",
                "session_id": "", "authenticated": True,
                "instruction": "CLI sudah terautentikasi.", "status": existing}

    session_id = f"login_{int(time.time() * 1000)}"
    _write_json_atomic(cli_login_state_path(), {
        "provider": provider,
        "session_id": session_id,
        "state": "starting",
        "url": "",
        "error": "",
        "started_at": time.time(),
        "updated_at": time.time(),
    })
    try:
        code_path = cli_login_code_path()
        if os.path.exists(code_path):
            os.remove(code_path)
    except Exception:
        pass

    script = os.path.join(_SCRIPT_DIR, "cli_login_session.py")
    python_bin = sys.executable or shutil.which("python3") or "python3"
    env = {
        **os.environ,
        "PYTHONUNBUFFERED": "1",
        "ANTIGRAVITY_BIN": binary,
    }
    try:
        subprocess.Popen(
            [python_bin, "-u", script, "--provider", provider,
             "--timeout", str(CLI_LOGIN_SESSION_TIMEOUT_SECONDS),
             "--session-id", session_id],
            cwd=get_root_dir(),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as exc:
        return {"ok": False, "provider": provider, "session_id": session_id,
                "state": "failed", "url": "",
                "error": f"Gagal membuka sesi login: {exc}"}

    deadline = time.time() + max(1, int(wait_seconds))
    state: Dict[str, Any] = {}
    while time.time() < deadline:
        state = read_cli_login_state()
        if state.get("session_id") == session_id:
            if state.get("url") or state.get("state") in ("awaiting_code", "success", "failed", "timeout"):
                break
        time.sleep(0.25)

    url = str(state.get("url") or "")
    auth_state = str(state.get("state") or "starting")
    ok = bool(url) or auth_state == "success"
    return {
        "ok": ok,
        "provider": provider,
        "session_id": session_id,
        "state": auth_state,
        "url": url,
        "authenticated": auth_state == "success",
        "instruction": ("Buka link login di browser, tempel kode otorisasi, lalu kirim."
                        if url else "Menunggu URL login dari CLI..."),
        "error": "" if ok else str(state.get("error") or "URL login belum ditemukan dari CLI"),
        "status": cli_provider_status(provider, force=True) if auth_state == "success" else None,
    }


def cli_login_status(provider: str) -> Dict[str, Any]:
    provider = (provider or "").lower()
    state = read_cli_login_state()
    if not state or str(state.get("provider") or provider) != provider:
        return {"ok": False, "provider": provider, "state": "idle", "url": "",
                "authenticated": False, "detail": "Belum ada sesi login aktif"}
    auth_state = str(state.get("state") or "starting")
    return {
        "ok": auth_state == "success",
        "provider": provider,
        "session_id": str(state.get("session_id") or ""),
        "state": auth_state,
        "url": str(state.get("url") or ""),
        "authenticated": auth_state == "success",
        "detail": str(state.get("detail") or state.get("error") or ""),
    }


def submit_cli_login_code(provider: str, code: str, wait_seconds: int = 25) -> Dict[str, Any]:
    provider = (provider or "").lower()
    value = str(code or "").strip()
    if not value:
        return {"ok": False, "provider": provider, "state": "failed",
                "error": "Kode otorisasi kosong"}
    state = read_cli_login_state()
    if not state or str(state.get("provider") or provider) != provider:
        return {"ok": False, "provider": provider, "state": "idle",
                "error": "Tidak ada sesi login aktif. Tekan Login terlebih dahulu."}
    try:
        code_path = cli_login_code_path()
        os.makedirs(os.path.dirname(code_path), exist_ok=True)
        tmp = code_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(value)
        os.replace(tmp, code_path)
    except Exception as exc:
        return {"ok": False, "provider": provider, "state": "failed",
                "error": f"Gagal mengirim kode: {exc}"}

    deadline = time.time() + max(1, int(wait_seconds))
    latest = state
    while time.time() < deadline:
        latest = read_cli_login_state()
        if str(latest.get("state") or "") in ("success", "failed", "timeout"):
            break
        time.sleep(0.5)
    auth_state = str(latest.get("state") or "awaiting_code")
    ok = auth_state == "success"
    return {
        "ok": ok,
        "provider": provider,
        "session_id": str(latest.get("session_id") or ""),
        "state": auth_state,
        "authenticated": ok,
        "detail": "" if ok else str(latest.get("error") or "Menunggu konfirmasi CLI..."),
    }


def login_cli_provider(provider: str, timeout: int = 60) -> Dict[str, Any]:
    """Kompatibilitas: mulai sesi login interaktif (bukan one-shot)."""
    return start_cli_login_session(provider, wait_seconds=min(30, max(5, int(timeout))))


def _caps(multimodal: bool = False, tools: bool = False, reasoning: bool = False,
          speed: str = "fast", coding: bool = False,
          vision: Optional[bool] = None, audio_input: bool = False,
          video_input: bool = False) -> Dict[str, Any]:
    # Keep the legacy multimodal flag while exposing the exact media inputs
    # consumed by the agent MCP media-forwarding gate.
    return {
        "multimodal": bool(multimodal),
        "vision": bool(multimodal) if vision is None else bool(vision),
        "images": bool(multimodal) if vision is None else bool(vision),
        "audio_input": bool(audio_input),
        "video_input": bool(video_input),
        "tools": bool(tools),
        "reasoning": bool(reasoning),
        "speed": speed,
        "coding": bool(coding),
    }

GEMINI_FUNCTION_CALL_MODELS = frozenset({
    # Official function-calling models, intersected with the Free Chat allowlist.
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3-flash-preview",
})
GEMINI_IMAGE_INPUT_MODELS = frozenset({
    # These model cards explicitly list image input.
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
})


def _gemini_capabilities(model_id: str) -> Dict[str, Any]:
    mid = str(model_id or "").strip()
    return _caps(
        multimodal=mid in GEMINI_IMAGE_INPUT_MODELS,
        tools=mid in GEMINI_FUNCTION_CALL_MODELS,
        reasoning=False,
        speed="fast",
    )


def _model(model_id: str, label: str, caps: Dict[str, Any],
           context_window: Optional[int] = None, free: bool = False) -> Dict[str, Any]:
    item: Dict[str, Any] = {
        "id": model_id,
        "label": label,
        "capabilities": caps,
        "free": bool(free),
    }
    if context_window:
        item["context_window"] = context_window
    return item

# Provider BYOK (gemini, groq, cerebras, openrouter, custom) awalnya KOSONG ([]).
PROVIDER_MODELS: Dict[str, List[Dict[str, Any]]] = {p: [] for p in PROVIDER_IDS}

DEFAULT_FALLBACK_ORDER = [p for p in PROVIDER_IDS]


def _default_enabled() -> Dict[str, bool]:
    return {
        p: bool((PROVIDER_META.get(p) or {}).get("enabled_by_default", True))
        for p in PROVIDER_IDS
    }


def _default_local() -> Dict[str, Dict[str, str]]:
    return {p: {"base_url": "", "model_id": ""} for p in LOCAL_PROVIDERS}


def default_config() -> Dict[str, Any]:
    return {
        "version": 2,
        "active_provider": "auto",
        "active_model": "smart-auto",
        "reasoning_effort": "medium",
        "auto_fallback": True,
        "fallback_order": list(DEFAULT_FALLBACK_ORDER),
        "keys": {p: "" for p in PROVIDER_IDS},
        "verified_models": {p: [] for p in PROVIDER_IDS},
        "enabled": _default_enabled(),
        "local": _default_local(),
        "custom": {
            "base_url": "",
            "api_key": "",
            "model_id": "",
            "multimodal": False,
        },
        "updated_at": "",
    }

def get_config_path() -> str:
    return os.path.join(get_root_dir(), CONFIG_REL_PATH)

def _write_private_file(path: str, text: str) -> None:
    """Atomically replace a private state file with 0600 permissions."""
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        prefix="." + os.path.basename(path) + ".",
        suffix=".tmp",
        dir=parent,
    )
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        tmp = ""
        try:
            dir_fd = os.open(parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _merge_defaults(data: Any) -> Dict[str, Any]:
    cfg = default_config()
    if not isinstance(data, dict):
        return cfg
    for key, val in data.items():
        if key == "keys" and isinstance(val, dict):
            for p in PROVIDER_IDS:
                cfg["keys"][p] = str(val.get(p) or "")
        elif key == "verified_models" and isinstance(val, dict):
            for p in PROVIDER_IDS:
                v_list = val.get(p)
                if isinstance(v_list, list):
                    cfg["verified_models"][p] = v_list
        elif key == "custom" and isinstance(val, dict):
            cfg["custom"].update({k: val.get(k, cfg["custom"].get(k)) for k in cfg["custom"]})
        elif key == "enabled" and isinstance(val, dict):
            for p in PROVIDER_IDS:
                if p in val:
                    cfg["enabled"][p] = bool(val.get(p))
        elif key == "local" and isinstance(val, dict):
            for p in LOCAL_PROVIDERS:
                row = val.get(p)
                if isinstance(row, dict):
                    cfg["local"][p] = {
                        "base_url": str(row.get("base_url") or "").strip(),
                        "model_id": str(row.get("model_id") or "").strip(),
                    }
        elif key in cfg:
            cfg[key] = val
    order = [str(p).lower() for p in (cfg.get("fallback_order") or []) if str(p).lower() in PROVIDER_IDS]
    for p in DEFAULT_FALLBACK_ORDER:
        if p not in order:
            order.append(p)
    cfg["fallback_order"] = order
    # Migrasi konfigurasi lama: integrasi Antigravity CLI tidak lagi digunakan
    # dari aplikasi pihak ketiga. Jangan biarkan pilihan lama memutus chat.
    if str(cfg.get("active_provider") or "").lower() == "antigravity":
        cfg["active_provider"] = "auto"
        cfg["active_model"] = "smart-auto"
    return cfg

def load_config() -> Dict[str, Any]:
    path = get_config_path()
    data: Any = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    return _merge_defaults(data)

def save_config(config: Dict[str, Any]) -> bool:
    path = get_config_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        payload = _merge_defaults(config)
        import time
        payload["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _write_private_file(path, json.dumps(payload, indent=2, ensure_ascii=False))
        return True
    except Exception:
        return False

def _env_lookup(names: List[str]) -> str:
    for n in names:
        v = os.environ.get(n)
        if v and v.strip():
            return v.strip()
    try:
        from engine.router import load_env
        env = load_env()
        for n in names:
            v = env.get(n)
            if v and str(v).strip():
                return str(v).strip()
    except Exception:
        pass
    return ""

def resolve_key(provider: str, config: Optional[Dict[str, Any]] = None) -> str:
    provider = (provider or "").lower()
    cfg = config or load_config()
    meta = PROVIDER_META.get(provider) or {}
    kind = meta.get("kind")
    if kind == "cli":
        return "cli"
    if provider == "custom":
        val = str((cfg.get("custom") or {}).get("api_key") or "").strip()
        return val or _env_lookup(meta.get("env_keys") or [])
    # local dan no-auth tidak mewajibkan kunci. Kunci opsional (mis. akun AI
    # Horde untuk prioritas antrean) tetap dihormati bila pengguna mengisinya.
    val = str((cfg.get("keys") or {}).get(provider) or "").strip()
    return val or _env_lookup(meta.get("env_keys") or [])

def _provider_enabled(provider: str, cfg: Dict[str, Any]) -> bool:
    meta = PROVIDER_META.get(provider) or {}
    enabled = cfg.get("enabled") if isinstance(cfg.get("enabled"), dict) else {}
    if provider in enabled:
        return bool(enabled.get(provider))
    return bool(meta.get("enabled_by_default", True))

def resolve_base_url(provider: str, config: Optional[Dict[str, Any]] = None) -> str:
    provider = (provider or "").lower()
    cfg = config or load_config()
    meta = PROVIDER_META.get(provider) or {}
    kind = meta.get("kind")
    if provider == "custom":
        base = str((cfg.get("custom") or {}).get("base_url") or "").strip()
        return base or _env_lookup(["CUSTOM_BASE_URL"])
    if kind == "local":
        row = (cfg.get("local") or {}).get(provider) or {}
        base = str((row if isinstance(row, dict) else {}).get("base_url") or "").strip()
        return base or _env_lookup(meta.get("env_keys") or []) or str(meta.get("default_base_url") or "")
    return str(meta.get("base_url") or "")

def is_configured(provider: str, config: Optional[Dict[str, Any]] = None) -> bool:
    provider = (provider or "").lower()
    cfg = config or load_config()
    meta = PROVIDER_META.get(provider) or {}
    kind = meta.get("kind")
    if kind == "cli":
        # Provider CLI hanya dianggap aktif jika CLI benar-benar terautentikasi.
        return bool(cli_provider_status(provider).get("authenticated"))
    if kind == "no-auth":
        # Layanan publik tanpa kunci: aktif bila diizinkan pengguna dan punya katalog.
        return _provider_enabled(provider, cfg) and bool(provider_models(provider, cfg))
    if kind == "local":
        # Server lokal opsional: default mati, butuh base URL dari pengguna dan katalog.
        if not _provider_enabled(provider, cfg):
            return False
        return bool(resolve_base_url(provider, cfg) and provider_models(provider, cfg))
    if provider == "custom":
        custom = cfg.get("custom") or {}
        return bool(resolve_base_url(provider, cfg) and (custom.get("model_id") or custom.get("model")))
    if meta.get("key_required", True) and not resolve_key(provider, cfg):
        return False
    return bool(provider_models(provider, cfg))

def provider_models(provider: str, config: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    provider = (provider or "").lower()
    cfg = config or load_config()
    meta = PROVIDER_META.get(provider) or {}
    kind = meta.get("kind")
    if provider not in PROVIDER_IDS:
        return []
    if kind in ("no-auth", "local"):
        verified = (cfg.get("verified_models") or {}).get(provider)
        result: List[Dict[str, Any]] = []
        if isinstance(verified, list):
            for item in verified:
                if not isinstance(item, dict):
                    continue
                model_id = str(item.get("id") or "").strip()
                if not model_id:
                    continue
                caps = item.get("capabilities") if isinstance(item.get("capabilities"), dict) else {}
                result.append(dict(
                    item,
                    id=model_id,
                    label=str(item.get("label") or model_id),
                    free=True,
                    auto_free=True,
                    multimodal=bool(caps.get("multimodal")),
                    capabilities=_caps(
                        multimodal=bool(caps.get("multimodal")),
                        tools=bool(caps.get("tools")),
                        reasoning=bool(caps.get("reasoning")),
                        speed=str(caps.get("speed") or "fast"),
                        coding=bool(caps.get("coding")),
                    ),
                ))
        if result:
            return result
        if kind == "no-auth":
            for item in meta.get("default_models") or []:
                if isinstance(item, str):
                    item = {"id": item}
                if not isinstance(item, dict):
                    continue
                model_id = str(item.get("id") or "").strip()
                if not model_id:
                    continue
                caps = _caps(
                    multimodal=bool(item.get("multimodal")),
                    tools=bool(item.get("tools")),
                    reasoning=bool(item.get("reasoning")),
                    speed=str(item.get("speed") or "fast"),
                )
                model = _model(model_id, model_id, caps, None, free=True)
                model["auto_free"] = True
                model["multimodal"] = caps["multimodal"]
                result.append(model)
            return result
        # local: izinkan model manual yang dikonfigurasi pengguna (mis. /models 404).
        row = (cfg.get("local") or {}).get(provider) or {}
        manual = str((row if isinstance(row, dict) else {}).get("model_id") or "").strip()
        if manual and resolve_base_url(provider, cfg):
            model = _model(manual, manual, _caps(), None, free=False)
            model["auto_free"] = False
            model["billing_tier_status"] = "unknown"
            model["billing_note"] = (
                "Optional local/remote endpoint. Auto Router will not select it; "
                "no on-device model is downloaded or installed."
            )
            return [model]
        return []
    if provider == "custom":
        custom = cfg.get("custom") or {}
        mid = str(custom.get("model_id") or custom.get("model") or "").strip()
        if mid and resolve_base_url(provider, cfg):
            verified_items = (cfg.get("verified_models") or {}).get("custom") or []
            evidence = next((item for item in verified_items if isinstance(item, dict) and item.get("id") == mid), {})
            tool_verified = _tool_call_verified(evidence)
            model = _model(mid, mid, _caps(
                bool(custom.get("multimodal")), tool_verified,
                custom.get("reasoning") is True, "fast",
            ), free=False)
            model.update({
                "auto_free": False,
                "billing_tier_status": "unknown",
                "tool_call_candidate": True,
                "tool_call_verified": tool_verified,
                "tool_call_probe_status": evidence.get("tool_call_probe_status", "not_tested"),
                "billing_note": "Custom endpoint: biaya dan kebijakan billing mengikuti penyedia endpoint. Periksa tarif sebelum digunakan.",
            })
            return [model]
        return []
    verified = (cfg.get("verified_models") or {}).get(provider)
    if not isinstance(verified, list):
        verified = []

    if provider == "gemini":
        if not verified:
            return []
        # Keep all verified text-generation model IDs visible for explicit
        # selection. Free Tier eligibility is separate from model availability:
        # only the maintained allowlist is marked model-free, and none of these
        # are auto-routed until the Google project tier is independently proven.
        result = []
        for item in verified:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("id") or "")
            if not model_id:
                continue
            if model_id in GEMINI_FREE_CHAT_MODELS:
                capabilities = _gemini_capabilities(model_id)
                tool_candidate = bool(capabilities.get("tools"))
                tool_verified = _tool_call_verified(item)
                capabilities["tools"] = tool_verified
                result.append(dict(
                    item,
                    tool_call_candidate=tool_candidate,
                    tool_call_verified=tool_verified,
                    free=True,
                    auto_free=False,
                    billing_tier_status="unknown",
                    billing_note=(
                        "Model mendukung Free Tier, tetapi tier billing project belum "
                        "terverifikasi. Auto Router tidak memilih Gemini ini. Periksa "
                        "status project di Google AI Studio sebelum penggunaan manual."
                    ),
                    capabilities=capabilities,
                    multimodal=capabilities["multimodal"],
                ))
            else:
                # Other verified Gemini models remain available for manual
                # paid/eligible-project use. Unknown capabilities are not
                # guessed; tool and vision claims stay disabled until verified.
                result.append(dict(
                    item,
                    free=False,
                    auto_free=False,
                    billing_tier_status="paid_or_unknown",
                    billing_note=(
                        "Model ini bukan bagian dari allowlist Free Tier CS-NEXT-GEN. "
                        "Anggap berbayar sampai harga dan billing project diverifikasi."
                    ),
                    tool_call_candidate=bool(item.get("tool_call_candidate")),
                    tool_call_verified=_tool_call_verified(item),
                    capabilities=_caps(tools=_tool_call_verified(item)),
                    multimodal=False,
                ))
        return result
    if provider == "openrouter":
        # Keep explicitly priced paid models visible for manual selection, while
        # Auto Router can only use verified zero-priced :free variants.
        catalog_models = []
        for item in verified:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("id") or "").strip()
            if not model_id:
                continue
            price_evidence = item.get("pricing_evidence")
            if (
                not isinstance(price_evidence, dict)
                or price_evidence.get("source") != "openrouter_models_api"
                or not _openrouter_price_evidence_is_fresh(price_evidence)
            ):
                continue
            prompt_price = price_evidence.get("prompt")
            completion_price = price_evidence.get("completion")
            zero_price = _price_is_zero(prompt_price) and _price_is_zero(completion_price)
            free_variant = model_id.lower().endswith(":free") and zero_price
            evidence = item.get("capability_evidence")
            evidence = evidence if isinstance(evidence, dict) and evidence.get("source") == "openrouter_models_api" else {}
            modality = str(evidence.get("modality") or "")
            raw_inputs = evidence.get("input_modalities")
            input_modalities = {
                str(value).lower() for value in raw_inputs if isinstance(value, str)
            } if isinstance(raw_inputs, list) else set()
            if not input_modalities:
                input_prefix = modality.split("->", 1)[0]
                input_modalities = {
                    value.strip().lower() for value in input_prefix.split("+") if value.strip()
                }
            vision = "image" in input_modalities
            audio_input = "audio" in input_modalities
            video_input = "video" in input_modalities
            supported = set(evidence.get("supported_parameters") or [])
            capabilities = _caps(
                multimodal=vision or audio_input or video_input,
                vision=vision,
                audio_input=audio_input,
                video_input=video_input,
                tools=(_tool_call_verified(item) and "tools" in supported),
                reasoning="reasoning" in supported,
                speed="fast",
            )
            tool_candidate = "tools" in supported
            tool_verified = _tool_call_verified(item) and tool_candidate
            if free_variant:
                model = dict(item, free=True, auto_free=True, billing_tier_status="free_verified")
            elif not zero_price:
                model = dict(
                    item,
                    free=False,
                    auto_free=False,
                    billing_tier_status="paid",
                    billing_note=(
                        f"Berbayar • input ${prompt_price} USD/token • output ${completion_price} USD/token. "
                        "Periksa tarif dan spend limit terkini di OpenRouter."
                    ),
                )
            else:
                # A $0 catalogue price without the :free variant is not enough
                # to prove free access or bypass OpenRouter account credit rules.
                continue
            capabilities["tools"] = tool_verified
            model["tool_call_candidate"] = tool_candidate
            model["tool_call_verified"] = tool_verified
            model["multimodal"] = capabilities["multimodal"]
            model["capabilities"] = capabilities
            model["pricing_label"] = (
                f"Input {prompt_price} / token • Output {completion_price} / token"
            )
            catalog_models.append(model)
        if not any(m.get("id") == "openrouter/free" for m in catalog_models):
            free_router = _model(
                "openrouter/free", "OpenRouter Free Router",
                _caps(multimodal=False, tools=False, reasoning=False),
                None, free=True
            )
            free_router["billing_note"] = (
                "Dynamic free-model router. Tool calling and multimodal support are not guaranteed; "
                "Auto Router will not use it for tasks that require verified tools or vision."
            )
            catalog_models.append(free_router)
            catalog_models[-1]["auto_free"] = True
            catalog_models[-1]["billing_tier_status"] = "free_router"
        return catalog_models

    if provider == "groq":
        # Groq's maintained Free Plan allowlist is authoritative for model
        # capability and tier. Do not require a successful /models discovery
        # before exposing these known models; runtime quota enforcement and
        # transient-failure fallback still decide whether a request can run.
        if not verified:
            result = []
            for model_id in sorted(GROQ_FREE_CHAT_MODELS):
                capabilities = _caps(
                    multimodal=(model_id == "qwen/qwen3.8-27b"),
                    tools=False,
                    reasoning=True,
                    speed="fast",
                )
                result.append({
                    "id": model_id,
                    "label": model_id,
                    "tool_call_candidate": model_id in GROQ_TOOL_MODELS,
                    "tool_call_verified": False,
                    "tool_call_probe_status": "not_tested",
                    "free": True,
                    "auto_free": True,
                    "billing_tier_status": "free_plan",
                    "billing_note": (
                        "Model ada pada allowlist Free Plan Groq. Kuota akun tetap "
                        "diperiksa saat request; kegagalan kuota akan memicu fallback."
                    ),
                    "capabilities": capabilities,
                    "multimodal": capabilities["multimodal"],
                })
            return result
        result = []
        for item in verified:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("id") or "").strip()
            if not model_id:
                continue
            if model_id in GROQ_FREE_CHAT_MODELS:
                capabilities = _caps(
                    multimodal=(model_id == "qwen/qwen3.8-27b"),
                    tools=(model_id in GROQ_TOOL_MODELS and _tool_call_verified(item)),
                    reasoning=True,
                    speed="fast",
                )
                result.append(dict(
                    item,
                    free=True,
                    auto_free=True,
                    tool_call_candidate=(model_id in GROQ_TOOL_MODELS),
                    tool_call_verified=(model_id in GROQ_TOOL_MODELS and _tool_call_verified(item)),
                    billing_tier_status="free_plan",
                    billing_note=(
                        "Model tercantum pada Free Plan Groq. Tetap patuhi kuota "
                        "akun; jika Groq menolak request, Auto akan mencoba provider "
                        "gratis berikutnya."
                    ),
                    capabilities=capabilities,
                    multimodal=capabilities["multimodal"],
                ))
            else:
                result.append(dict(
                    item,
                    free=False,
                    auto_free=False,
                    billing_tier_status="paid_or_unknown",
                    multimodal=False,
                    tool_call_candidate=bool(item.get("tool_call_candidate")),
                    tool_call_verified=_tool_call_verified(item),
                    capabilities=_caps(tools=_tool_call_verified(item)),
                    billing_note=(
                        f"Model {provider}/{model_id} tidak termasuk allowlist Free Plan. "
                        "Pemilihan otomatis dinonaktifkan untuk mencegah biaya tak terduga."
                    ),
                ))
        return result

    if provider == "nvidia":
        return [
            dict(
                item,
                free=False,
                auto_free=False,
                billing_tier_status="trial",
                tool_call_candidate=bool(item.get("tool_call_candidate")),
                tool_call_verified=_tool_call_verified(item),
                multimodal=False,
                capabilities=_caps(tools=_tool_call_verified(item)),
                billing_note=(
                    "NVIDIA API Catalog hosted trial: kuota dan ketersediaan berbeda per model/akun. "
                    "Untuk prototyping dan evaluasi; jangan anggap gratis tanpa batas atau layak produksi. "
                    "Periksa ketentuan dan batas akun NVIDIA sebelum penggunaan."
                ),
            )
            for item in verified if isinstance(item, dict)
        ]

    # Trial providers remain manual-only until account-specific billing is verified.
    return [
        dict(
            m,
            free=False,
            auto_free=False,
            billing_tier_status="paid_or_unknown",
            tool_call_candidate=bool(m.get("tool_call_candidate")),
            tool_call_verified=_tool_call_verified(m),
            multimodal=False,
            capabilities=_caps(tools=_tool_call_verified(m)),
            billing_note=str(m.get("billing_note") or (
                f"Model {provider} tidak masuk jalur gratis Auto Router. "
                "Periksa tarif dan batas pengeluaran pada akun provider sebelum memilih."
            )),
        )
        for m in verified if isinstance(m, dict)
    ]

def get_model(provider: str, model_id: Optional[str], config: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    models = provider_models(provider, config)
    if not models:
        return None
    if not model_id or model_id == "smart-auto" or model_id == "default":
        return models[0]
    for m in models:
        if m.get("id") == model_id:
            return m
    # Model ID eksplisit yang sudah tidak tersedia tidak boleh diam-diam
    # diganti dengan model pertama; pemanggil dapat menampilkan error/fallback.
    return None

def list_providers(config: Optional[Dict[str, Any]] = None, include_keys: bool = False) -> List[Dict[str, Any]]:
    cfg = config or load_config()
    out: List[Dict[str, Any]] = []
    for pid in PROVIDER_IDS:
        meta = PROVIDER_META[pid]
        kind = str(meta.get("kind") or "direct")
        key = resolve_key(pid, cfg) if pid != "custom" else resolve_key("custom", cfg)
        masked = ""
        if key and key != "cli":
            masked = (key[:3] + "..." + key[-3:]) if len(key) > 8 else "***"
        models = provider_models(pid, cfg)
        configured = is_configured(pid, cfg)
        auth_status = "connected" if configured else "not_configured"
        auth_detail = "API key tersimpan & terverifikasi" if configured else "Belum ada API key valid"
        if kind == "no-auth":
            auth_detail = (
                "Publik tanpa kunci; siap (best-effort, antrean/rate terbatas)"
                if configured else "Provider publik dinonaktifkan"
            )
        elif kind == "local":
            base = resolve_base_url(pid, cfg)
            if configured:
                auth_detail = "Server lokal terverifikasi"
            elif not base:
                auth_detail = "Base URL lokal belum diatur"
            elif not _provider_enabled(pid, cfg):
                auth_detail = "Provider lokal nonaktif"
            else:
                auth_detail = "Server lokal belum terverifikasi"
        elif kind == "cli":
            cli_state = cli_provider_status(pid)
            auth_status = str(cli_state.get("auth_status") or "unavailable")
            auth_detail = str(cli_state.get("detail") or "")
        elif kind == "direct" and meta.get("key_required") and not key:
            auth_detail = "API Key belum diisi"
        entry: Dict[str, Any] = {
            "id": pid,
            "label": meta.get("label"),
            "kind": kind,
            "format": meta.get("format", "openai"),
            "base_url": resolve_base_url(pid, cfg),
            "configured": configured,
            "auth_status": auth_status,
            "auth_detail": auth_detail,
            "enabled": _provider_enabled(pid, cfg),
            "free_status": str(meta.get("free_status") or "manual"),
            "key_required": bool(meta.get("key_required", kind == "direct" and pid != "custom")),
            "login_available": kind == "cli" and bool(meta.get("login_supported")),
            "has_key": bool(key),
            "key_masked": masked,
            "models": models,
        }
        if include_keys:
            entry["key"] = key
        out.append(entry)
    return out

def catalog(config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = config or load_config()
    return {
        "providers": list_providers(cfg),
        "models": {pid: provider_models(pid, cfg) for pid in PROVIDER_IDS},
        "active_provider": cfg.get("active_provider", "auto"),
        "active_model": cfg.get("active_model", "smart-auto"),
        "reasoning_effort": cfg.get("reasoning_effort", "medium"),
        "auto_fallback": bool(cfg.get("auto_fallback", True)),
        "fallback_order": cfg.get("fallback_order", list(DEFAULT_FALLBACK_ORDER)),
    }

def set_active(provider: str, model: str = "smart-auto", effort: str = "medium",
               auto_fallback: Optional[bool] = None) -> bool:
    provider = (provider or "auto").lower()
    if provider not in PROVIDER_IDS and provider != "auto":
        return False
    effort = (effort or "medium").lower()
    if effort not in ("low", "medium", "high"):
        effort = "medium"
    cfg = load_config()
    cfg["active_provider"] = provider
    cfg["active_model"] = "smart-auto" if provider == "auto" else (model or "smart-auto")
    cfg["reasoning_effort"] = effort
    if auto_fallback is not None:
        cfg["auto_fallback"] = bool(auto_fallback)
    return save_config(cfg)

def mask_key(value: str) -> str:
    value = str(value or "")
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "*" * (len(value) - 8) + value[-4:]

def apply_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    cfg = load_config()
    provider = str(payload.get("active_provider") or cfg.get("active_provider") or "auto").lower()
    if provider != "auto" and provider not in PROVIDER_IDS:
        provider = "auto"
    cfg["active_provider"] = provider
    cfg["active_model"] = "smart-auto" if provider == "auto" else str(payload.get("active_model") or cfg.get("active_model") or "smart-auto")
    effort = str(payload.get("reasoning_effort") or cfg.get("reasoning_effort") or "medium").lower()
    cfg["reasoning_effort"] = effort if effort in ("low", "medium", "high") else "medium"
    if "auto_fallback" in payload:
        cfg["auto_fallback"] = bool(payload.get("auto_fallback"))

    incoming_keys = payload.get("keys")
    if isinstance(incoming_keys, dict):
        keys = cfg.get("keys") if isinstance(cfg.get("keys"), dict) else {}
        verified = cfg.get("verified_models") if isinstance(cfg.get("verified_models"), dict) else {}
        for p, val in incoming_keys.items():
            pid = str(p).lower()
            if pid not in PROVIDER_IDS:
                continue
            text = str(val or "").strip()
            if not text:
                keys[pid] = ""
                verified[pid] = []
            elif "*" not in text:
                if text != str(keys.get(pid) or ""):
                    keys[pid] = text
                    verified[pid] = []
        cfg["keys"] = keys
        cfg["verified_models"] = verified

    incoming_enabled = payload.get("enabled")
    if isinstance(incoming_enabled, dict):
        enabled = cfg.get("enabled") if isinstance(cfg.get("enabled"), dict) else _default_enabled()
        for p, val in incoming_enabled.items():
            pid = str(p).lower()
            if pid in PROVIDER_IDS and (PROVIDER_META.get(pid) or {}).get("kind") in ("no-auth", "local"):
                enabled[pid] = bool(val)
        cfg["enabled"] = enabled

    incoming_local = payload.get("local")
    if isinstance(incoming_local, dict):
        local_cfg = cfg.get("local") if isinstance(cfg.get("local"), dict) else _default_local()
        enabled = cfg.get("enabled") if isinstance(cfg.get("enabled"), dict) else _default_enabled()
        for p, val in incoming_local.items():
            pid = str(p).lower()
            if pid not in LOCAL_PROVIDERS or not isinstance(val, dict):
                continue
            row = dict(local_cfg.get(pid) or {"base_url": "", "model_id": ""})
            old_base = str(row.get("base_url") or "").strip()
            if "base_url" in val:
                row["base_url"] = str(val.get("base_url") or "").strip()
            if "model_id" in val:
                row["model_id"] = str(val.get("model_id") or "").strip()
            local_cfg[pid] = row
            if "base_url" in val and str(row.get("base_url") or "").strip() != old_base:
                cfg.setdefault("verified_models", {})[pid] = []
            if "base_url" in val:
                enabled[pid] = bool(str(row.get("base_url") or "").strip())
        cfg["local"] = local_cfg
        cfg["enabled"] = enabled

    custom = payload.get("custom")
    if isinstance(custom, dict):
        base = cfg.get("custom") if isinstance(cfg.get("custom"), dict) else {}
        for field in ("base_url", "model", "model_id", "label"):
            if field in custom:
                base[field] = str(custom.get(field) or "").strip()
        if "model" in custom and "model_id" not in custom:
            base["model_id"] = str(custom.get("model") or "").strip()
        if "api_key" in custom:
            key_text = str(custom.get("api_key") or "").strip()
            if not key_text:
                base["api_key"] = ""
            elif "*" not in key_text:
                base["api_key"] = key_text
        if "multimodal" in custom:
            base["multimodal"] = bool(custom.get("multimodal"))
        cfg["custom"] = base

    cfg["updated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    if not save_config(cfg):
        raise OSError("Konfigurasi provider gagal disimpan; perubahan tidak dikonfirmasi ke UI")
    return sanitized_settings(cfg)

def sanitized_settings(cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = cfg or load_config()
    keys = cfg.get("keys") if isinstance(cfg.get("keys"), dict) else {}
    masked = {}
    configured = {}
    for p in PROVIDER_IDS:
        raw = str(keys.get(p) or "")
        masked[p] = mask_key(raw)
        configured[p] = is_configured(p, cfg)
    custom_cfg = dict(cfg.get("custom") or {})
    if custom_cfg.get("api_key"):
        custom_cfg["api_key"] = mask_key(str(custom_cfg.get("api_key")))
    return {
        "active_provider": cfg.get("active_provider", "auto"),
        "active_model": cfg.get("active_model", "smart-auto"),
        "reasoning_effort": cfg.get("reasoning_effort", "medium"),
        "auto_fallback": bool(cfg.get("auto_fallback", True)),
        "fallback_order": cfg.get("fallback_order", list(DEFAULT_FALLBACK_ORDER)),
        "keys_masked": masked,
        "configured": configured,
        "enabled": {p: _provider_enabled(p, cfg) for p in PROVIDER_IDS},
        "local": {
            p: {
                "base_url": str(((cfg.get("local") or {}).get(p) or {}).get("base_url") or ""),
                "model_id": str(((cfg.get("local") or {}).get(p) or {}).get("model_id") or ""),
            }
            for p in LOCAL_PROVIDERS
        },
        "custom": custom_cfg,
        "updated_at": cfg.get("updated_at") or "",
    }

def _price_is_zero(value: Any) -> bool:
    # bool is an int subclass in Python; False must not masquerade as an
    # explicit numeric price supplied by the provider catalogue.
    if value is None or isinstance(value, bool):
        return False
    try:
        return float(value) == 0.0
    except (TypeError, ValueError, OverflowError):
        return False


def _openrouter_price_evidence_is_fresh(
    evidence: Any, now: Optional[float] = None
) -> bool:
    """Accept cached OpenRouter prices only for 24 hours after verification."""
    if not isinstance(evidence, dict):
        return False
    verified_at = evidence.get("verified_at")
    if isinstance(verified_at, bool) or not isinstance(verified_at, (int, float)):
        return False
    try:
        age = (time.time() if now is None else float(now)) - float(verified_at)
    except (TypeError, ValueError, OverflowError):
        return False
    return 0 <= age <= OPENROUTER_PRICING_EVIDENCE_TTL_SECONDS


def _is_openrouter_free_model(model: Dict[str, Any]) -> bool:
    model_id = str(model.get("id") or "").lower()
    pricing = model.get("pricing") or {}
    return (
        model_id.endswith(":free")
        and _price_is_zero(pricing.get("prompt"))
        and _price_is_zero(pricing.get("completion"))
    )


# ── Live Connection Verification & Model Fetching (V3.8) ────────────────────

def _probe_chat_completion(provider: str, model: str, key: str, base_url: str,
                           timeout: float = 45.0) -> Tuple[bool, str]:
    """Uji inference minimal (chat 1 token) agar status connected bukan sekadar katalog."""
    meta = PROVIDER_META.get(provider) or {}
    fmt = str(meta.get("format") or "openai")
    base = str(base_url or "").strip().rstrip("/")
    if not base:
        return False, "Base URL kosong"
    if fmt == "gemini":
        url = f"{base}/models/{model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": key,
                   "User-Agent": "ContentStudio/3.9"}
        payload: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": "ping"}]}],
            "generationConfig": {"maxOutputTokens": 16},
        }
    else:
        url = f"{base}/chat/completions"
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": "ContentStudio/3.9", "X-Title": "ContentStudio"}
        if key and key != "cli":
            headers["Authorization"] = f"Bearer {key}"
        # AI Horde menolak max_tokens < 16. 64 dipakai agar model reasoning
        # (mis. rute gratis Kilo) tidak menghabiskan token pada reasoning saja.
        payload = {"model": model, "messages": [{"role": "user", "content": "ping"}],
                   "max_tokens": 64}
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            pass
        return False, f"uji chat HTTP {exc.code}: {body or exc.reason}"[:240]
    except Exception as exc:
        return False, f"uji chat gagal: {str(exc)[:160]}"
    text = ""
    if fmt == "gemini":
        candidates = data.get("candidates") or []
        if candidates and isinstance(candidates[0], dict):
            parts = ((candidates[0].get("content") or {}).get("parts") or [])
            text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict))
    else:
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            text = str(message.get("content") or "")
    if not text.strip():
        return False, "uji chat mengembalikan konten kosong"
    return True, ""

TOOL_CALL_PROBE_TTL_SECONDS = 24 * 60 * 60


def _probe_tool_call(provider: str, model: str, key: str, base_url: str,
                     timeout: float = 45.0) -> Tuple[bool, str, str]:
    """Verify tool calling with a harmless no-op function that is never executed."""
    base = str(base_url or "").strip().rstrip("/")
    if not base or not model:
        return False, "not_tested", "Model atau Base URL belum dipilih"
    if provider == "gemini":
        url = f"{base}/models/{model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": key,
                   "User-Agent": "ContentStudio/3.9"}
        payload: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{
                "text": "Call cs_probe with ok=true. Do not answer in plain text."
            }]}],
            "tools": [{"functionDeclarations": [{
                "name": "cs_probe",
                "description": "Harmless capability probe. Never performs an external action.",
                "parameters": {"type": "OBJECT", "properties": {"ok": {"type": "BOOLEAN"}},
                               "required": ["ok"]},
            }]}],
            "toolConfig": {"functionCallingConfig": {
                "mode": "ANY", "allowedFunctionNames": ["cs_probe"],
            }},
            "generationConfig": {"maxOutputTokens": 64, "temperature": 0},
        }
    else:
        url = f"{base}/chat/completions"
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": "ContentStudio/3.9", "X-Title": "ContentStudio"}
        if key and key != "cli":
            headers["Authorization"] = f"Bearer {key}"
        payload = {
            "model": model,
            "messages": [{"role": "user",
                          "content": "Call cs_probe with {\"ok\":true}. Do not answer in plain text."}],
            "tools": [{"type": "function", "function": {
                "name": "cs_probe",
                "description": "Harmless capability probe. Never performs an external action.",
                "parameters": {"type": "object", "properties": {"ok": {"type": "boolean"}},
                               "required": ["ok"], "additionalProperties": False},
            }}],
            "tool_choice": "required", "parallel_tool_calls": False,
            "max_tokens": 64, "temperature": 0,
        }
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", errors="replace")[:180]
        except Exception:
            body = ""
        status = ("rate_limited" if exc.code == 429 else
                  "auth_error" if exc.code in (401, 403) else
                  "unsupported" if exc.code in (400, 404, 405, 422) else "unavailable")
        return False, status, f"uji tool HTTP {exc.code}: {body or exc.reason}"[:240]
    except Exception as exc:
        return False, "unavailable", f"uji tool gagal: {str(exc)[:160]}"

    if provider == "gemini":
        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        for part in parts:
            call = part.get("functionCall") if isinstance(part, dict) else None
            if isinstance(call, dict) and call.get("name") == "cs_probe":
                args = call.get("args")
                if isinstance(args, dict) and args.get("ok") is True:
                    return True, "verified", ""
        return False, "unsupported", "Model tidak mengembalikan function call yang valid"

    choices = data.get("choices") or []
    message = (choices[0].get("message") if choices and isinstance(choices[0], dict) else {}) or {}
    for call in message.get("tool_calls") or []:
        function = call.get("function") if isinstance(call, dict) else None
        if not isinstance(function, dict) or function.get("name") != "cs_probe":
            continue
        raw_args = function.get("arguments")
        try:
            args = raw_args if isinstance(raw_args, dict) else json.loads(str(raw_args or "{}"))
        except (TypeError, ValueError):
            continue
        if isinstance(args, dict) and args.get("ok") is True:
            return True, "verified", ""
    return False, "unsupported", "Model tidak mengembalikan tool call JSON yang valid"


def _tool_call_verified(model: Dict[str, Any]) -> bool:
    if model.get("tool_call_verified") is not True:
        return False
    try:
        verified_at = float(model.get("tool_call_probe_at") or 0)
    except (TypeError, ValueError):
        return False
    return verified_at > 0 and (time.time() - verified_at) <= TOOL_CALL_PROBE_TTL_SECONDS


def _tool_probe_candidate(provider: str, models: List[Dict[str, Any]],
                          requested_model: str = "") -> Optional[Dict[str, Any]]:
    """Select an explicitly chosen model or a documented free candidate only."""
    requested = str(requested_model or "").strip()
    if requested and requested not in {"auto", "smart-auto", "default"}:
        return next((item for item in models if str(item.get("id") or "") == requested), None)
    if provider == "groq":
        return next((item for model_id in sorted(GROQ_TOOL_MODELS.intersection(GROQ_FREE_CHAT_MODELS))
                     for item in models if str(item.get("id") or "") == model_id), None)
    if provider == "openrouter":
        return next((
            item for item in models
            if bool(item.get("tool_call_candidate"))
            and str(item.get("id") or "").lower().endswith(":free")
            and isinstance(item.get("pricing_evidence"), dict)
            and _price_is_zero(item["pricing_evidence"].get("prompt"))
            and _price_is_zero(item["pricing_evidence"].get("completion"))
            and _openrouter_price_evidence_is_fresh(item["pricing_evidence"])
        ), None)
    if provider == "gemini":
        return next((item for item in models
                     if str(item.get("id") or "") in GEMINI_FREE_CHAT_MODELS), None)
    return None


def _set_tool_probe_result(model: Dict[str, Any], verified: bool, status: str,
                           error: str = "") -> None:
    model["tool_call_verified"] = bool(verified)
    model["tool_call_probe_status"] = str(status or "not_tested")
    model["tool_call_probe_error"] = str(error or "")[:240]
    model["tool_call_probe_at"] = time.time()
    capabilities = dict(model.get("capabilities") or {})
    capabilities["tools"] = bool(verified)
    model["capabilities"] = capabilities


def verify_and_fetch_models(provider: str, api_key: str = "",
                            base_url: Optional[str] = None,
                            model_id: Optional[str] = None,
                            probe_inference: Optional[bool] = None) -> Dict[str, Any]:
    """
    Live test ke endpoint resmi provider.
    - kind no-auth/local: tanpa syarat API key; uji chat selalu dijalankan kecuali
      probe_inference=False.
    - kind direct: uji chat hanya bila probe_inference=True (tombol Tes Koneksi).
    Jika sukses: {ok: True, count, models, inference_ok} + simpan verified_models.
    Jika gagal: {ok: False, error} dan mengosongkan verified_models.
    """
    provider = (provider or "").lower().strip()
    if provider not in PROVIDER_IDS:
        return {"ok": False, "error": f"Provider {provider} tidak dikenali"}

    cfg = load_config()
    meta = PROVIDER_META.get(provider) or {}
    kind = str(meta.get("kind") or "direct")
    key = api_key.strip() if api_key else resolve_key(provider, cfg)
    effective_probe = (kind in ("no-auth", "local")) if probe_inference is None else bool(probe_inference)

    if provider in CLI_PROVIDERS:
        status = cli_provider_status(provider, force=True)
        if not status.get("authenticated"):
            return {
                "ok": False,
                "auth_status": status.get("auth_status"),
                "error": status.get("detail") or f"CLI {provider} belum siap",
            }
        models = [dict(m) for m in PROVIDER_MODELS[provider]]
        return {"ok": True, "count": len(models), "models": models,
                "auth_status": "connected"}

    if kind == "direct" and provider != "custom" and not key:
        cfg.setdefault("verified_models", {})[provider] = []
        if not save_config(cfg):
            return {
                "ok": False,
                "error": "API Key kosong; katalog model lama gagal dihapus dari penyimpanan",
            }
        return {"ok": False, "error": "API Key kosong"}

    try:
        models: List[Dict[str, Any]] = []

        if provider == "gemini":
            url = "https://generativelanguage.googleapis.com/v1beta/models"
            req = urllib.request.Request(url, headers={
                "User-Agent": "ContentStudio/3.8",
                "x-goog-api-key": key,
            })
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_models = data.get("models") or []
            for m in raw_models:
                methods = m.get("supportedGenerationMethods") or []
                if "generateContent" in methods:
                    mid = str(m.get("name") or "").replace("models/", "")
                    display = str(m.get("displayName") or mid)
                    # Keep verified chat models visible for manual selection.
                    # Only the maintained allowlist is marked Free Tier eligible;
                    # API model-list visibility does not prove the project's billing tier.
                    if is_deprecated_model(mid):
                        continue
                    free_tier_model = mid in GEMINI_FREE_CHAT_MODELS
                    caps = _gemini_capabilities(mid) if free_tier_model else _caps()
                    model = _model(
                        mid, display, caps,
                        m.get("inputTokenLimit") or 1000000,
                        free=free_tier_model,
                    )
                    model["tool_call_candidate"] = bool((caps or {}).get("tools"))
                    _set_tool_probe_result(model, False, "not_tested")
                    model["auto_free"] = False
                    model["billing_tier_status"] = (
                        "free_model_project_tier_unverified"
                        if free_tier_model else "paid_or_unknown"
                    )
                    if not free_tier_model:
                        model["billing_note"] = (
                            "Model di luar allowlist Gemini Free Tier. Anggap berbayar "
                            "sampai billing dan harga project diverifikasi."
                        )
                    models.append(model)

        elif provider == "groq":
            url = "https://api.groq.com/openai/v1/models"
            req = urllib.request.Request(
                url,
                headers={
                    "Authorization": f"Bearer {key}",
                    "User-Agent": "ContentStudio/3.8"
                }
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_models = data.get("data") or []
            discard = ("whisper", "tts", "guard", "safeguard", "audio", "distil")
            for m in raw_models:
                mid = str(m.get("id") or "")
                if not mid or any(d in mid.lower() for d in discard):
                    continue
                caps = _caps(multimodal=False, tools=False, reasoning=False, speed="ultra")
                models.append(_model(mid, mid, caps, m.get("context_window") or 131072))

        elif provider == "cerebras":
            url = "https://api.cerebras.ai/v1/models"
            req = urllib.request.Request(
                url,
                headers={
                    "Authorization": f"Bearer {key}",
                    "User-Agent": "ContentStudio/3.8"
                }
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_models = data.get("data") or []
            discard = ("whisper", "tts", "embedding", "rerank")
            for m in raw_models:
                mid = str(m.get("id") or "")
                if not mid or any(d in mid.lower() for d in discard):
                    continue
                caps = _caps(multimodal=False, tools=True, reasoning=False, speed="ultra")
                models.append(_model(mid, mid, caps, m.get("context_window") or 131072))

        elif provider == "openrouter":
            # 1. Cek autentikasi key
            auth_url = "https://openrouter.ai/api/v1/auth/key"
            auth_req = urllib.request.Request(
                auth_url,
                headers={
                    "Authorization": f"Bearer {key}",
                    "User-Agent": "ContentStudio/3.8"
                }
            )
            with urllib.request.urlopen(auth_req, timeout=15) as resp:
                if resp.status != 200:
                    raise Exception(f"Autentikasi OpenRouter gagal (HTTP {resp.status})")

            # 2. Ambil katalog lengkap. Varian :free dengan harga nol
            # masuk Auto Router; model berharga positif tetap tersedia untuk
            # pemilihan manual dan tidak pernah dianggap gratis.
            models_url = "https://openrouter.ai/api/v1/models"
            m_req = urllib.request.Request(models_url, headers={"User-Agent": "ContentStudio/3.8"})
            with urllib.request.urlopen(m_req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            catalog_verified_at = int(time.time())
            raw_models = data.get("data") or []
            for m in raw_models:
                if not isinstance(m, dict):
                    continue
                mid = str(m.get("id") or "").strip()
                pricing = m.get("pricing") or {}
                try:
                    prompt_price = float(pricing.get("prompt"))
                    completion_price = float(pricing.get("completion"))
                except (TypeError, ValueError):
                    continue
                if prompt_price < 0 or completion_price < 0:
                    continue
                free_variant = _is_openrouter_free_model(m)
                paid_priced = prompt_price > 0 or completion_price > 0
                if not free_variant and not paid_priced:
                    # A zero-price non-:free model is not sufficient proof of
                    # free account access or absence of provider credits.
                    continue
                name = str(m.get("name") or mid)
                architecture = m.get("architecture") or {}
                modality = str(architecture.get("modality") or "")
                raw_inputs = architecture.get("input_modalities")
                input_modalities = sorted({
                    str(value).lower() for value in raw_inputs if isinstance(value, str)
                }) if isinstance(raw_inputs, list) else []
                if not input_modalities:
                    input_prefix = modality.split("->", 1)[0]
                    input_modalities = sorted({
                        value.strip().lower() for value in input_prefix.split("+") if value.strip()
                    })
                vision = "image" in input_modalities
                audio_input = "audio" in input_modalities
                video_input = "video" in input_modalities
                supported_parameters = sorted({
                    str(value) for value in (m.get("supported_parameters") or [])
                    if isinstance(value, str)
                })
                caps = _caps(
                    multimodal=vision or audio_input or video_input,
                    vision=vision,
                    audio_input=audio_input,
                    video_input=video_input,
                    tools="tools" in set(supported_parameters),
                    reasoning="reasoning" in supported_parameters,
                    speed="fast",
                )
                model = _model(
                    mid, name, caps, m.get("context_length") or 128000,
                    free=free_variant,
                )
                model["auto_free"] = free_variant
                model["multimodal"] = vision or audio_input or video_input
                model["capability_evidence"] = {
                    "source": "openrouter_models_api",
                    "modality": modality,
                    "input_modalities": input_modalities,
                    "supported_parameters": supported_parameters,
                }
                model["pricing_evidence"] = {
                    "source": "openrouter_models_api",
                    "prompt": str(pricing.get("prompt")),
                    "completion": str(pricing.get("completion")),
                    "verified_at": catalog_verified_at,
                }
                model["billing_tier_status"] = "free_verified" if free_variant else "paid"
                if not free_variant:
                    model["billing_note"] = (
                        "Model berbayar. Pilih secara eksplisit dan periksa tarif terkini "
                        "serta spend limit di OpenRouter."
                    )
                models.append(model)
            if not any(m.get("id") == "openrouter/free" for m in models):
                free_router = _model(
                    "openrouter/free", "OpenRouter Free Router",
                    _caps(multimodal=True, tools=True, reasoning=False),
                    None, free=True
                )
                free_router["auto_free"] = True
                free_router["billing_tier_status"] = "free_router"
                models.append(free_router)

        elif provider == "nvidia":
            # NVIDIA NIM exposes an OpenAI-compatible model catalogue. Discover
            # account-visible model IDs, but do not infer price or capabilities.
            models_url = "https://integrate.api.nvidia.com/v1/models"
            req = urllib.request.Request(
                models_url,
                headers={
                    "Authorization": f"Bearer {key}",
                    "Accept": "application/json",
                    "User-Agent": "ContentStudio/3.9",
                },
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            raw_models = data.get("data") or data.get("models") or []
            discard = ("embedding", "rerank", "guard", "safety", "tts", "whisper")
            for item in raw_models:
                if not isinstance(item, dict):
                    continue
                mid = str(item.get("id") or item.get("name") or "").strip()
                if not mid or any(token in mid.lower() for token in discard):
                    continue
                label = str(item.get("name") or mid)
                context_window = item.get("context_length") or item.get("max_model_len")
                model = _model(mid, label, _caps(), context_window, free=False)
                model["auto_free"] = False
                model["billing_tier_status"] = "trial"
                model["billing_note"] = (
                    "NVIDIA NIM hosted API: status trial/berkuota bergantung akun dan model. "
                    "Tidak otomatis gratis dan tidak masuk Auto Router. Kapabilitas tool, "
                    "vision, serta audio belum dianggap tersedia sebelum diuji."
                )
                models.append(model)

        elif provider == "custom":
            b_url = (base_url or resolve_base_url("custom", cfg)).strip().rstrip("/")
            m_id = (model_id or (cfg.get("custom") or {}).get("model_id") or "").strip()
            if not b_url:
                raise Exception("Base URL custom kosong")
            if not m_id:
                raise Exception("Model ID custom kosong")
            # Tes koneksi HTTP ringan
            test_url = f"{b_url}/models"
            headers = {"User-Agent": "ContentStudio/3.8"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            req = urllib.request.Request(test_url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    pass
            except urllib.error.HTTPError as he:
                # Bila 404 (beberapa provider tidak sediakan /models), coba options/head
                if he.code not in (200, 404, 405):
                    raise Exception(f"HTTP Error {he.code}: {he.reason}")
            caps = _caps(multimodal=bool((cfg.get("custom") or {}).get("multimodal")), tools=False, reasoning=False, speed="fast")
            models.append(_model(m_id, m_id, caps, 128000))

        elif kind == "no-auth":
            base = resolve_base_url(provider, cfg).rstrip("/")
            if not base:
                raise Exception("Base URL provider publik kosong")
            headers = {"User-Agent": "ContentStudio/3.9", "Accept": "application/json",
                       "X-Title": "ContentStudio"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            req = urllib.request.Request(f"{base}/models", headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            raw_models = data.get("data") or data.get("models") or []
            discard = ("whisper", "tts", "embedding", "rerank", "stable-diffusion", "flux", "lyria")
            ranked: List[Tuple[Tuple[int, float, int], Dict[str, Any]]] = []
            for m in raw_models:
                if not isinstance(m, dict):
                    continue
                mid = str(m.get("id") or "").strip()
                if not mid or any(d in mid.lower() for d in discard):
                    continue
                arch = m.get("architecture") or {}
                outputs = arch.get("output_modalities")
                if isinstance(outputs, list) and outputs and "text" not in outputs:
                    continue
                if provider == "kilo":
                    pricing = m.get("pricing") or {}
                    if not (m.get("isFree") is True and _price_is_zero(pricing.get("prompt"))
                            and _price_is_zero(pricing.get("completion"))):
                        continue
                modality = str(arch.get("modality") or "")
                caps = _caps(
                    multimodal="image" in modality,
                    tools=False,
                    reasoning=False,
                    speed="slow" if provider == "horde" else "fast",
                )
                model = _model(mid, str(m.get("name") or mid), caps,
                               m.get("context_length") or None, free=True)
                model["auto_free"] = True
                model["multimodal"] = caps["multimodal"]
                horde = m.get("x_horde") if isinstance(m.get("x_horde"), dict) else {}
                queued = float(horde.get("queued") or 0.0) if isinstance(horde.get("queued"), (int, float)) else 0.0
                workers = int(horde.get("workers") or 0) if isinstance(horde.get("workers"), (int, float)) else 0
                rank = (0 if caps["multimodal"] else 1, queued, -workers)
                ranked.append((rank, model))
            if provider == "horde":
                ranked.sort(key=lambda pair: pair[0])
            models = [pair[1] for pair in ranked[:60]]

        elif kind == "local":
            base = (base_url or resolve_base_url(provider, cfg) or "").strip().rstrip("/")
            m_id = (model_id or (((cfg.get("local") or {}).get(provider) or {}).get("model_id") or "")).strip()
            if not base:
                raise Exception("Base URL lokal belum diatur")
            headers = {"User-Agent": "ContentStudio/3.9", "Accept": "application/json"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            try:
                req = urllib.request.Request(f"{base}/models", headers=headers)
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                raw_models = data.get("data") or data.get("models") or []
                for m in raw_models:
                    if not isinstance(m, dict):
                        continue
                    mid = str(m.get("id") or m.get("name") or m.get("model") or "").strip()
                    if not mid or "embed" in mid.lower():
                        continue
                    model = _model(mid, mid, _caps(), None, free=True)
                    model["auto_free"] = True
                    models.append(model)
            except urllib.error.HTTPError as he:
                # Beberapa server lokal tidak menyediakan /models; model manual tetap boleh.
                if he.code not in (404, 405):
                    raise Exception(f"HTTP Error {he.code}: {he.reason}")
            if not models and m_id:
                model = _model(m_id, m_id, _caps(), None, free=True)
                model["auto_free"] = True
                models.append(model)

        if not models:
            raise Exception("Tidak ada model aktif yang ditemukan untuk akun ini")

        # Urutan katalog no-auth/local dipertahankan (model pertama = pilihan
        # utama router); hanya provider direct yang diurutkan per label.
        if kind not in ("no-auth", "local"):
            models.sort(key=lambda x: x.get("label", ""))

        # Simpan katalog; pertahankan hanya hasil probe sebelumnya yang masih segar.
        previous = cfg.get("verified_models", {}).get(provider) or []
        previous_by_id = {
            str(item.get("id") or ""): item for item in previous
            if isinstance(item, dict) and item.get("id")
        }
        for item in models:
            if not isinstance(item, dict):
                continue
            prior = previous_by_id.get(str(item.get("id") or ""))
            if prior and _tool_call_verified(prior):
                item["tool_call_verified"] = True
                item["tool_call_probe_status"] = prior.get("tool_call_probe_status", "verified")
                item["tool_call_probe_at"] = prior.get("tool_call_probe_at")
                item["tool_call_probe_error"] = ""
            else:
                item["tool_call_verified"] = False
                item["tool_call_probe_status"] = "not_tested"
                item["tool_call_probe_error"] = ""
                item.pop("tool_call_probe_at", None)
            item.setdefault("tool_call_candidate", False)
            caps = dict(item.get("capabilities") or {})
            caps["tools"] = _tool_call_verified(item)
            item["capabilities"] = caps
        cfg.setdefault("verified_models", {})[provider] = models
        if api_key:
            if provider == "custom":
                cfg.setdefault("custom", {})["api_key"] = api_key
                if base_url:
                    cfg["custom"]["base_url"] = base_url
                if model_id:
                    cfg["custom"]["model_id"] = model_id
            else:
                cfg.setdefault("keys", {})[provider] = api_key
        if provider == "custom" and (base_url or model_id):
            custom_cfg = cfg.setdefault("custom", {})
            if base_url:
                custom_cfg["base_url"] = base_url
            if model_id:
                custom_cfg["model_id"] = model_id
        if kind == "local":
            local_row = cfg.setdefault("local", {}).setdefault(provider, {"base_url": "", "model_id": ""})
            if base_url:
                local_row["base_url"] = base_url.strip().rstrip("/")
            if model_id:
                local_row["model_id"] = model_id.strip()
            if str(local_row.get("base_url") or "").strip():
                cfg.setdefault("enabled", {})[provider] = True
        if not save_config(cfg):
            return {
                "ok": False,
                "error": "Provider berhasil diuji, tetapi konfigurasi/kredensial gagal disimpan. Perubahan belum berlaku.",
            }

        probe_error = ""
        tool_call_verified = False
        tool_call_probe_status = "not_tested"
        tool_call_probe_error = ""
        tool_call_probe_model = ""
        if effective_probe:
            default_ids = []
            for item in meta.get("default_models") or []:
                mid = item.get("id") if isinstance(item, dict) else item
                if mid:
                    default_ids.append(str(mid))
            requested_id = str(model_id or "").strip()
            probe_model = next(
                (m for m in models if requested_id and str(m.get("id") or "") == requested_id),
                None,
            ) or next(
                (m for m in models if str(m.get("id") or "") in default_ids),
                None,
            ) or next(
                (m for m in models if not (m.get("capabilities") or {}).get("multimodal")),
                models[0],
            )
            probe_base = resolve_base_url(provider, cfg)
            if provider == "custom" and base_url:
                probe_base = base_url.strip().rstrip("/")
            if kind == "local" and base_url:
                probe_base = base_url.strip().rstrip("/")
            ok_probe, probe_error = _probe_chat_completion(
                provider, str(probe_model.get("id") or ""), key, probe_base)
            tool_probe_model = _tool_probe_candidate(provider, models, requested_id)
            tool_call_verified = False
            tool_call_probe_status = "not_tested"
            tool_call_probe_error = ""
            tool_call_probe_model = ""
            if ok_probe and tool_probe_model is not None:
                tool_call_probe_model = str(tool_probe_model.get("id") or "")
                tool_call_verified, tool_call_probe_status, tool_call_probe_error = _probe_tool_call(
                    provider, tool_call_probe_model, key, probe_base)
                _set_tool_probe_result(tool_probe_model, tool_call_verified,
                                       tool_call_probe_status, tool_call_probe_error)
            elif ok_probe:
                tool_call_probe_status = "no_candidate"
                tool_call_probe_error = (
                    "Koneksi berhasil. Pilih model secara manual untuk menguji tool calling; "
                    "model trial/berbayar tidak diuji otomatis."
                )
            cfg.setdefault("verified_models", {})[provider] = models
            if not save_config(cfg):
                return {"ok": False, "error": "Hasil verifikasi provider gagal disimpan."}
        if probe_error:
            return {
                "ok": False,
                "count": len(models),
                "models": models,
                "inference_ok": False,
                "tool_call_verified": False,
                "tool_call_probe_status": "not_tested",
                "tool_call_probe_error": "",
                "tool_call_probe_model": "",
                "error": f"Katalog {len(models)} model OK, tetapi {probe_error}",
            }

        return {
            "ok": True, "count": len(models), "models": models,
            "inference_ok": True if effective_probe else None,
            "tool_call_verified": bool(tool_call_verified),
            "tool_call_probe_status": tool_call_probe_status,
            "tool_call_probe_error": tool_call_probe_error,
            "tool_call_probe_model": tool_call_probe_model,
        }

    except Exception as e:
        # Bersihkan verified_models jika gagal; laporkan jika invalidasi juga tidak durable.
        cfg.setdefault("verified_models", {})[provider] = []
        persisted = save_config(cfg)
        err_msg = str(e)
        if not persisted:
            err_msg = f"{err_msg}; katalog model lama gagal diinvalidasi dari penyimpanan"
        if "HTTP Error 401" in err_msg or "401" in err_msg:
            err_msg = "API Key tidak valid atau kedaluwarsa"
        elif "HTTP Error 403" in err_msg:
            err_msg = "Akses ditolak (kuota habis atau izin dibatasi)"
        elif "timed out" in err_msg.lower():
            err_msg = "Koneksi time out saat memverifikasi API"
        return {"ok": False, "error": err_msg}

def _read_stdin_json_object() -> Dict[str, Any]:
    """Read a secret-bearing JSON request from stdin, never from process argv."""
    raw = sys.stdin.read()
    if not raw.strip():
        raise ValueError("Payload stdin kosong")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("Payload stdin harus berupa object JSON")
    return payload


def cli_main(argv: Optional[List[str]] = None) -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(prog="provider_config.py", description="ContentStudio Provider Catalog V3.8")
    sub = parser.add_subparsers(dest="cmd")
    p_models = sub.add_parser("models", help="Tampilkan katalog provider & model (JSON)")
    p_models.add_argument("--full", action="store_true", help="Sertakan semua metadata")
    p_set = sub.add_parser("set", help="Simpan provider/model aktif")
    p_set.add_argument("--provider", required=True)
    p_set.add_argument("--model", default="smart-auto")
    p_set.add_argument("--effort", default="medium", choices=["low", "medium", "high"])
    p_set.add_argument("--no-fallback", action="store_true")
    p_show = sub.add_parser("show", help="Tampilkan config (key dimasking)")
    p_settings = sub.add_parser("settings", help="Tampilkan settings hub (key dimasking)")
    p_save = sub.add_parser("save-settings", help="Simpan settings hub dari JSON")
    p_save.add_argument("--json", default=None, help="Legacy JSON input; prefer --stdin-json for secrets")
    p_save.add_argument("--stdin-json", action="store_true", help="Read JSON payload from stdin")
    p_test = sub.add_parser("test-provider", help="Verifikasi koneksi & fetch model live")
    p_test.add_argument("--provider", required=True)
    p_test.add_argument("--key", default="", help="Legacy key input; prefer --stdin-json")
    p_test.add_argument("--base-url", default=None)
    p_test.add_argument("--model-id", default=None)
    p_test.add_argument("--stdin-json", action="store_true", help="Read API key and provider options from stdin JSON")
    p_test.add_argument("--probe", action="store_true", help="Jalankan uji chat minimal setelah katalog OK")
    p_cli_status = sub.add_parser("cli-status", help="Status autentikasi nyata CLI (JSON)")
    p_cli_status.add_argument("--provider", required=True)
    p_cli_status.add_argument("--force", action="store_true")
    p_cli_login = sub.add_parser("cli-login", help="Mulai sesi login CLI interaktif (headless) dan tampilkan URL")
    p_cli_login.add_argument("--provider", required=True)
    p_cli_login.add_argument("--wait", type=int, default=CLI_LOGIN_URL_WAIT_SECONDS)
    p_cli_login_status = sub.add_parser("cli-login-status", help="Status sesi login CLI (JSON)")
    p_cli_login_status.add_argument("--provider", required=True)
    p_cli_login_code = sub.add_parser("cli-login-code", help="Kirim kode otorisasi ke sesi login CLI")
    p_cli_login_code.add_argument("--provider", required=True)
    p_cli_login_code.add_argument("--code", default=None, help="Legacy code input; prefer --stdin-json")
    p_cli_login_code.add_argument("--stdin-json", action="store_true", help="Read authorization code from stdin JSON")
    p_cli_login_code.add_argument("--wait", type=int, default=25)

    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    if args.cmd == "set":
        ok = set_active(args.provider, args.model, args.effort, not args.no_fallback)
        print(json.dumps({"status": "ok" if ok else "error"}, ensure_ascii=False))
        return 0 if ok else 1
    if args.cmd == "show":
        print(json.dumps(load_config(), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "settings":
        print(json.dumps(sanitized_settings(), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "save-settings":
        try:
            payload = _read_stdin_json_object() if args.stdin_json else json.loads(args.json or "")
        except Exception:
            print(json.dumps({"status": "error", "error": "JSON tidak valid"}))
            return 1
        print(json.dumps({"status": "ok", **apply_settings(payload)}, ensure_ascii=False))
        return 0
    if args.cmd == "test-provider":
        try:
            request = _read_stdin_json_object() if args.stdin_json else {}
        except Exception:
            print(json.dumps({"ok": False, "error": "Payload verifikasi provider tidak valid"}))
            return 1
        requested_provider = str(request.get("provider") or args.provider).strip().lower()
        if requested_provider != args.provider.strip().lower():
            print(json.dumps({"ok": False, "error": "Provider payload tidak cocok"}))
            return 1
        key = str(request.get("api_key") or request.get("key") or args.key or "").strip()
        base_url = str(request.get("base_url") or args.base_url or "").strip() or None
        model_id = str(request.get("model_id") or request.get("model") or args.model_id or "").strip() or None
        if args.probe:
            res = verify_and_fetch_models(args.provider, key, base_url, model_id, probe_inference=True)
        else:
            res = verify_and_fetch_models(args.provider, key, base_url, model_id)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    if args.cmd == "cli-status":
        res = provider_status(args.provider, force=args.force)
        print(json.dumps({"status": "ok", **res}, ensure_ascii=False))
        return 0
    if args.cmd == "cli-login":
        res = start_cli_login_session(args.provider, wait_seconds=args.wait)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    if args.cmd == "cli-login-status":
        res = cli_login_status(args.provider)
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if args.cmd == "cli-login-code":
        try:
            request = _read_stdin_json_object() if args.stdin_json else {}
        except Exception:
            print(json.dumps({"ok": False, "error": "Payload kode otorisasi tidak valid"}))
            return 1
        code = str(request.get("code") or args.code or "").strip()
        if not code:
            print(json.dumps({"ok": False, "error": "Kode otorisasi kosong"}))
            return 1
        res = submit_cli_login_code(args.provider, code, wait_seconds=args.wait)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    data = catalog()
    if not getattr(args, "full", False):
        for p in data["providers"]:
            p.pop("models", None)
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    raise SystemExit(cli_main())
