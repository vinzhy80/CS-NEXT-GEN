#!/usr/bin/env python3
"""
ContentStudio Autonomous CLI Agent & Interactive Operator (engine/operator.py)
Sprint J: Real CLI Agent dengan Native Tool-Calling, Auto-Skill, Auto-MCP Remote,
           Workspace Session Isolation, dan Perilaku Eksekutor Proaktif (Zero Pasif).
100% In-Process Python 3.11 (Chaquopy-Safe, 0 subprocess python3).
"""

import sys
import os

# Mencegah direktori engine/ membayangi modul library standar Python
_script_dir = os.path.dirname(os.path.abspath(__file__))
if sys.path and sys.path[0] == _script_dir:
    sys.path.pop(0)
_root_dir = os.path.dirname(_script_dir)
if _root_dir not in sys.path:
    sys.path.append(_root_dir)

import re
import json
import time
import shutil
import tempfile
import argparse
import subprocess
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple, Callable

from engine.runtime import (
    get_root_dir,
    get_cache_dir,
    get_output_base_dir,
    get_workspaces_dir,
    get_inbox_dir,
    get_assets_dir,
    resolve_path,
    load_runtime_env
)
from engine.router import chat_with_tools, get_all_providers_status
from engine.skills import get_skill_index, load_skill, install_skill, list_skills
from engine.mcp_client import get_all_mcp_tools, is_mcp_tool, call_mcp_tool, list_mcp_servers
from engine.fetch import hunt_media
from engine.assets import load_library, scan_assets_library
from engine.reference_dna import (
    dna_path,
    load_reference_dna,
    normalize_aspect_ratio,
    resolution_for,
    resolution_matches_aspect,
)
from engine.topic_history import get_variation_context, sync_statuses

GLOBAL_SESSION_FILE = "operator_session.json"
MAX_AGENT_STEPS = 32

_BRIDGE_CLI_TOKEN: Optional[str] = None
_BRIDGE_CLI_TOKEN_READ = False


def _read_bridge_cli_token(fd: int = 3) -> Optional[str]:
    """Read the one-shot Bridge credential from the dedicated inherited pipe."""
    global _BRIDGE_CLI_TOKEN, _BRIDGE_CLI_TOKEN_READ
    if _BRIDGE_CLI_TOKEN_READ:
        return _BRIDGE_CLI_TOKEN
    _BRIDGE_CLI_TOKEN_READ = True
    try:
        dup_fd = os.dup(fd)
        with os.fdopen(dup_fd, "rb") as stream:
            candidate = stream.read(128).decode("ascii").strip()
    except (OSError, UnicodeDecodeError, ValueError):
        candidate = ""
    if re.fullmatch(r"[A-Za-z0-9_-]{43}", candidate):
        _BRIDGE_CLI_TOKEN = candidate
    return _BRIDGE_CLI_TOKEN


# ==============================================================================
# SESSION & WORKSPACE ISOLATION
# ==============================================================================

def get_session_dir() -> str:
    """Folder penyimpanan session percakapan terisolasi per workspace."""
    s_dir = os.path.join(get_cache_dir(), "sessions")
    os.makedirs(s_dir, exist_ok=True)
    return s_dir

def get_workspace_session_path(workspace: str) -> str:
    """Path file riwayat chat khusus workspace tertentu."""
    clean_ws = re.sub(r"[^a-zA-Z0-9_-]+", "_", workspace.strip().lower())
    return os.path.join(get_session_dir(), f"{clean_ws}.json")

def _confined_tool_path(raw_path: Any, root_dir: Optional[str] = None) -> Optional[str]:
    """Resolve an agent tool path inside ContentStudio; reject traversal and symlinks."""
    root = os.path.realpath(root_dir or get_root_dir())
    raw = str(raw_path or "").strip()
    if not raw or "\x00" in raw:
        return None
    candidate = os.path.abspath(raw if os.path.isabs(raw) else os.path.join(root, raw))
    try:
        rel = os.path.relpath(candidate, root)
    except ValueError:
        return None
    if rel == ".." or rel.startswith(".." + os.sep) or os.path.isabs(rel):
        return None
    probe = root
    for part in rel.split(os.sep):
        if not part or part == ".":
            continue
        probe = os.path.join(probe, part)
        if os.path.islink(probe):
            return None
    real = os.path.realpath(candidate)
    try:
        if os.path.commonpath((root, real)) != root:
            return None
    except ValueError:
        return None
    return real

def load_session() -> Dict[str, Any]:
    """Membaca status sesi global (active_workspace, last_plan_path, last_output_video)."""
    p = os.path.join(get_cache_dir(), GLOBAL_SESSION_FILE)
    default_state = {
        "active_workspace": "default",
        "last_plan_path": None,
        "last_output_video": None
    }
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    for k, v in default_state.items():
                        if k not in data:
                            data[k] = v
                    return data
        except Exception:
            pass

    # Verifikasi active_workspace awal dari folder workspaces
    ws_dir = get_workspaces_dir()
    if os.path.exists(ws_dir):
        avail = [d for d in os.listdir(ws_dir) if os.path.isdir(os.path.join(ws_dir, d)) and not d.startswith(".")]
        if avail and default_state["active_workspace"] not in avail:
            default_state["active_workspace"] = avail[0]

    return default_state

def save_session(session: Dict[str, Any]) -> None:
    """Menyimpan status sesi global secara atomic."""
    p = os.path.join(get_cache_dir(), GLOBAL_SESSION_FILE)
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(session, f, indent=2, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except Exception: pass

def load_chat_history(workspace: str) -> List[Dict[str, Any]]:
    """Membaca riwayat percakapan terisolasi untuk suatu workspace (maks 20 pesan terakhir)."""
    p = get_workspace_session_path(workspace)
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data[-20:]
        except Exception:
            pass
    return []

def save_chat_history(workspace: str, history: List[Dict[str, Any]]) -> bool:
    """Simpan riwayat secara atomik; False berarti riwayat belum durable."""
    p = get_workspace_session_path(workspace)
    tmp = None
    try:
        parent = os.path.dirname(p) or "."
        os.makedirs(parent, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".chat-history-", suffix=".tmp", dir=parent)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(history[-20:], f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
        tmp = None
        try:
            dir_fd = os.open(parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except (AttributeError, OSError):
            pass
        return True
    except (OSError, TypeError, ValueError):
        return False
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass

def clear_chat_history(workspace: str) -> None:
    """Menghapus riwayat percakapan workspace."""
    p = get_workspace_session_path(workspace)
    if os.path.exists(p):
        try: os.remove(p)
        except Exception: pass

def get_storage_info() -> Dict[str, Any]:
    """Membaca informasi kapasitas penyimpanan."""
    root_d = get_root_dir()
    out_d = get_output_base_dir()
    try:
        check_target = out_d if os.path.exists(out_d) else root_d
        usage = shutil.disk_usage(check_target)
        free_gb = usage.free / (1024 ** 3)
        total_gb = usage.total / (1024 ** 3)
        used_gb = usage.used / (1024 ** 3)
        pct = (usage.used / usage.total) * 100.0 if usage.total > 0 else 0.0
        return {
            "free_gb": round(free_gb, 2),
            "total_gb": round(total_gb, 2),
            "used_gb": round(used_gb, 2),
            "pct_used": round(pct, 1),
            "safe": free_gb >= 1.0
        }
    except Exception:
        return {"free_gb": 0.0, "total_gb": 0.0, "used_gb": 0.0, "pct_used": 0.0, "safe": False}

# ==============================================================================
# WORKSPACE CONTEXT EXTRACTOR
# ==============================================================================

def get_workspace_context(workspace: str) -> Dict[str, str]:
    """Membaca ringkasan DNA (niche, style, laws, skill) dari workspace aktif."""
    from engine.workspace_paths import validate_workspace_name
    try:
        workspace = validate_workspace_name(workspace)
    except ValueError:
        return {"workspace": str(workspace or ""), "niche": "", "style": "", "laws": "", "skill": ""}
    ws_dir = os.path.join(get_workspaces_dir(), workspace)
    context = {
        "workspace": workspace,
        "niche": "",
        "style": "",
        "laws": "",
        "skill": ""
    }
    if not os.path.exists(ws_dir):
        return context

    for k in ["niche", "style", "laws"]:
        f_path = os.path.join(ws_dir, f"{k}.md")
        if os.path.exists(f_path):
            try:
                with open(f_path, "r", encoding="utf-8") as f:
                    context[k] = f.read().strip()[:1000]
            except Exception:
                pass

    # Cari skill director terkait
    skill_data = load_skill(f"{workspace}-director")
    if skill_data.get("status") == "ok":
        context["skill"] = skill_data.get("content", "")[:1200]

    return context

# ==============================================================================
# CORE AGENT TOOLBOX DEFINITION (OPENAI SCHEMAS)
# ==============================================================================

CORE_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "ls_dir",
            "description": "Melihat daftar file dan subdirektori di path tertentu (relatif terhadap root ContentStudio).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path relatif direktori yang ingin dilihat (contoh: 'inbox', 'workspaces', 'assets'). Default '.'."}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Membaca isi file teks di ContentStudio (project.json, plan.json, dsb).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path relatif atau absolut ke file yang ingin dibaca."}
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Menulis atau memperbarui file teks di ContentStudio (membuat direktori otomatis jika belum ada).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path tujuan file yang akan ditulis."},
                    "content": {"type": "string", "description": "Isi teks lengkap yang akan ditulis ke file."}
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "delete_path",
            "description": "Menghapus file atau direktori yang tidak diperlukan untuk menghemat penyimpanan.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path file atau direktori yang akan dihapus."}
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_workspace",
            "description": "Membuat Workspace beserta direktori proyek. Rasio aspek opsional; tentukan per proyek atau brief jika belum dipilih.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Nama unik workspace (hanya huruf, angka, underscore)."},
                    "aspect_ratio": {"type": "string", "description": "Rasio aspek opsional (misalnya 9:16, 16:9, 1:1, 4:5). Jangan menetapkan bila belum dipilih."}
                },
                "required": ["name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_assets",
            "description": "Mencari stiker, meme, SFX, atau background yang tersedia di bank aset lokal.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "Filter kategori ('sticker', 'meme', 'sfx', 'background', atau kosong untuk semua)."},
                    "tag": {"type": "string", "description": "Kata kunci tag pencarian (contoh: 'hook', 'arrow', 'funny')."}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "load_skill",
            "description": "Memuat isi penuh SOP Skill operasional (on-demand) untuk memandu pembuatan konten spesifik.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Nama atau slug skill yang ingin dimuat (contoh: 'short-form-producer', 'media-hunter')."}
                },
                "required": ["name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "install_skill",
            "description": "Menginstal skill baru secara dinamis dari URL GitHub repo, URL raw SKILL.md, atau path ZIP lokal.",
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {"type": "string", "description": "URL raw SKILL.md, URL repository GitHub, atau path file ZIP lokal."}
                },
                "required": ["source"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "hunt_media",
            "description": "Berburu dan mengunduh bahan footage video (clip), meme reaksi (meme), atau efek suara (sfx) secara in-process via YouTube search.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Kata kunci pencarian media (contoh: 'cinematic drone nature', 'reaction meme', 'whoosh sound')."},
                    "media_type": {"type": "string", "description": "Tipe media yang dicari: 'clip' (video footage 1080p), 'meme' (video reaksi pendek), atau 'sfx' (audio efek suara). Default 'clip'."},
                    "duration": {"type": "number", "description": "Durasi potongan detik yang diinginkan (default 6.0 detik)."}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "validate_plan",
            "description": "Memvalidasi struktur teknis file plan.json terhadap aturan build.py sebelum dirender (Preflight check).",
            "parameters": {
                "type": "object",
                "properties": {
                    "plan_path": {"type": "string", "description": "Path relatif atau absolut ke file plan.json."}
                },
                "required": ["plan_path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "prepare_render",
            "description": "Menyiapkan Action Card untuk menjalankan render menggunakan pengaturan yang sudah ada di plan; tidak mengubah rasio atau resolusi.",
            "parameters": {
                "type": "object",
                "properties": {
                    "plan_path": {"type": "string", "description": "Path file plan.json yang sudah divalidasi 100% sukses."},
                    "summary": {"type": "string", "description": "Ringkasan konsep video, durasi, hook, dan shot list untuk pengguna."}
                },
                "required": ["plan_path", "summary"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_studio_cli",
            "description": "Menjalankan Master CLI ContentStudio. Untuk BGM dari URL audio langsung, gunakan audio import-bgm biasa; untuk halaman/platform dengan downloadMode=extract-audio, gunakan --extract-audio. Teruskan --credit, --license, --license-url, --source-url, dan --attribution-required true/false bila tersedia.",
            "parameters": {
                "type": "object",
                "properties": {
                    "args": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Argumen argv Master CLI, satu token per item. Impor BGM langsung: ['audio','import-bgm','--project','demo','--url','<directAudioUrl>','--credit','<credit>','--license','<license>','--license-url','<licenseUrl>','--source-url','<sourcePageUrl>','--attribution-required','true|false']. Untuk halaman/platform dengan downloadMode=extract-audio, gunakan download URL yang sama dan tambahkan --extract-audio. --url bukan sourcePageUrl."
                    }
                },
                "required": ["args"]
            }
        }
    }
]

# ==============================================================================
# TOOL HANDLERS EXECUTION
# ==============================================================================

def describe_plan_output(plan_path: str) -> str:
    """Ringkasan output plan (WxH, rasio, fps) tanpa mengunci ke 9:16/1080p."""
    target = _confined_tool_path(plan_path) or ""
    if not target:
        return "Resolusi mengikuti kontrak proyek, 30fps"
    try:
        with open(target, "r", encoding="utf-8") as f:
            out_cfg = (json.load(f) or {}).get("output", {}) or {}
    except Exception:
        return "Resolusi mengikuti kontrak proyek, 30fps"
    ratio = normalize_aspect_ratio(out_cfg.get("aspect"), "16:9")
    res = str(out_cfg.get("resolution") or "").strip().lower()
    if "x" not in res:
        res = resolution_for(ratio, "1080p")
    try:
        fps = int(out_cfg.get("fps") or 30)
    except Exception:
        fps = 30
    return f"{res} ({ratio}) {fps}fps"


def execute_local_tool(name: str, args: Dict[str, Any], session: Dict[str, Any]) -> str:
    """Mengeksekusi tool lokal bawaan secara in-process."""
    root_d = get_root_dir()

    if name == "ls_dir":
        rel_p = args.get("path", ".")
        target_p = _confined_tool_path(rel_p, root_d)
        if not target_p:
            return f"[ERR] Path di luar area kerja yang diizinkan: {rel_p}"
        if not os.path.exists(target_p):
            return f"[ERR] Direktori tidak ditemukan: {rel_p}"
        if not os.path.isdir(target_p):
            return f"[INFO] '{rel_p}' adalah file tunggal (size: {os.path.getsize(target_p)} bytes)."
        items = sorted(os.listdir(target_p))
        res = []
        for it in items[:40]:
            fp = os.path.join(target_p, it)
            t_str = "DIR" if os.path.isdir(fp) else "FILE"
            sz_str = f" ({os.path.getsize(fp)} B)" if t_str == "FILE" else ""
            res.append(f"[{t_str}] {it}{sz_str}")
        return "\n".join(res) if res else "[DIREKTORI KOSONG]"

    elif name == "read_file":
        rel_p = args.get("path", "")
        target_p = _confined_tool_path(rel_p, root_d)
        if not target_p:
            return f"[ERR] Path di luar area kerja yang diizinkan: {rel_p}"
        if not os.path.exists(target_p):
            return f"[ERR] File tidak ditemukan: {rel_p}"
        try:
            with open(target_p, "r", encoding="utf-8") as f:
                content = f.read()
            if len(content) > 12000:
                return content[:12000] + f"\n... [TERPOTONG: Total {len(content)} karakter]"
            return content
        except Exception as e:
            return f"[ERR] Gagal membaca file: {e}"

    elif name == "write_file":
        rel_p = args.get("path", "")
        content = args.get("content", "")
        target_p = _confined_tool_path(rel_p, root_d)
        if not target_p:
            return f"[ERR] Path di luar area kerja yang diizinkan: {rel_p}"
        try:
            os.makedirs(os.path.dirname(target_p), exist_ok=True)
            with open(target_p, "w", encoding="utf-8") as f:
                f.write(content)
            return f"[OK] File berhasil ditulis: {os.path.relpath(target_p, root_d)} ({len(content)} karakter)"
        except Exception as e:
            return f"[ERR] Gagal menulis file: {e}"

    elif name == "delete_path":
        return "[BLOCKED] Penghapusan file/folder oleh agent memerlukan persetujuan eksplisit pengguna."

    elif name == "create_workspace":
        raw_name = args.get("name", "")
        if not isinstance(raw_name, str):
            return "[ERR] Nama workspace tidak valid."
        ws_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw_name.strip().lower())
        if not ws_name or len(ws_name) > 80:
            return "[ERR] Nama workspace tidak valid."
        ws_dir = os.path.join(get_workspaces_dir(), ws_name)
        os.makedirs(os.path.join(ws_dir, "projects"), exist_ok=True)
        os.makedirs(os.path.join(ws_dir, "scripts"), exist_ok=True)
        os.makedirs(os.path.join(ws_dir, "assets"), exist_ok=True)
        os.makedirs(os.path.join(ws_dir, "audio"), exist_ok=True)
        os.makedirs(os.path.join(ws_dir, "renders"), exist_ok=True)

        aspect = normalize_aspect_ratio(args.get("aspect_ratio"), "9:16")
        proj_file = os.path.join(ws_dir, "project.json")
        if not os.path.exists(proj_file):
            project_data = {"name": ws_name, "scenes": []}
            if aspect:
                project_data["aspect_ratio"] = normalize_aspect_ratio(aspect, "16:9")
            with open(proj_file, "w", encoding="utf-8") as f:
                json.dump(project_data, f, indent=2)

        session["active_workspace"] = ws_name
        save_session(session)
        return f"[OK] Workspace '{ws_name}' berhasil dibuat dan dijadikan workspace aktif."

    elif name == "list_assets":
        cat = args.get("category", "").lower().strip()
        tag = args.get("tag", "").lower().strip()
        lib = load_library()
        assets = lib.get("assets", [])
        if cat:
            assets = [a for a in assets if a.get("type") == cat]
        if tag:
            assets = [a for a in assets if tag in [t.lower() for t in a.get("tags", [])]]

        if not assets:
            return "[INFO] Tidak ada aset yang cocok. Anda dapat berburu aset baru dengan tool hunt_media."
        lines = [f"Total {len(assets)} aset ditemukan:"]
        for a in assets[:20]:
            lines.append(f"- [{a.get('type').upper()}] {a.get('name')} -> {a.get('path')} (Tags: {', '.join(a.get('tags', []))})")
        return "\n".join(lines)

    elif name == "load_skill":
        s_name = args.get("name", "")
        res = load_skill(s_name)
        if res.get("status") == "ok":
            return f"=== SKILL: {res.get('name')} ===\n{res.get('content')}"
        return f"[ERR] {res.get('message')}"

    elif name == "install_skill":
        src = args.get("source", "")
        res = install_skill(src)
        if res.get("status") == "ok":
            return f"[OK] {res.get('message')} (Slug: {res.get('slug')})"
        return f"[ERR] {res.get('message')}"

    elif name == "hunt_media":
        q = str(args.get("query", "") or "")
        if not q.strip():
            return "[ERR] Query media kosong."
        m_type = str(args.get("media_type", "clip") or "clip")
        try:
            dur = float(args.get("duration", 6.0))
        except (TypeError, ValueError):
            return "[ERR] Durasi media tidak valid."
        if not (0 < dur <= 600):
            return "[ERR] Durasi media harus di antara 0 dan 600 detik."
        ws = session.get("active_workspace", "default")
        from engine.workspace_paths import validate_workspace_name
        try:
            ws = validate_workspace_name(ws)
        except ValueError:
            return f"[ERR] Workspace aktif '{ws}' tidak valid; pilih workspace melalui /use terlebih dahulu."
        target_dir = os.path.join(get_workspaces_dir(), ws, "inbox") if m_type == "clip" else None
        res = hunt_media(query=q, media_type=m_type, duration=dur, out_dir=target_dir)
        if res.get("status") == "ok":
            cached_flag = "[DARI CACHE]" if res.get("cached") else "[UNDUHAN BARU]"
            return f"[OK] {cached_flag} Media {res.get('type').upper()} siap: {res.get('path')} ({res.get('title')})"
        return f"[ERR] Berburu media gagal: {res.get('message')}"

    elif name == "validate_plan":
        p_path = args.get("plan_path", "")
        target_p = _confined_tool_path(p_path, root_d)
        if not target_p:
            return f"[ERR] Path plan.json di luar area kerja yang diizinkan: {p_path}"
        if not os.path.exists(target_p):
            return f"[ERR] File plan.json tidak ditemukan di: {p_path}"

        try:
            with open(target_p, "r", encoding="utf-8") as f:
                plan_dict = json.load(f)
        except Exception as e:
            return f"[ERR] Format JSON salah: {e}"

        if not isinstance(plan_dict, dict):
            return "[ERR] Plan harus berupa object JSON."

        # fps tetap 30; rasio & resolusi mengikuti kontrak Workspace.
        out_cfg = plan_dict.setdefault("output", {})
        if not isinstance(out_cfg, dict):
            return "[ERR] Field output pada plan harus berupa object JSON."
        dna: Dict[str, Any] = {}
        ws_name = str(session.get("active_workspace") or "").strip()
        # Plan bisa milik proyek lain: kontrak proyek pemilik plan yang menang.
        try:
            rel_plan = os.path.relpath(target_p, get_workspaces_dir())
            if rel_plan and not rel_plan.startswith("..") and os.sep in rel_plan:
                ws_name = rel_plan.split(os.sep, 1)[0]
        except Exception:
            pass
        if ws_name and os.path.exists(dna_path(ws_name)):
            try:
                dna = load_reference_dna(ws_name) or {}
            except Exception:
                dna = {}
        ratio = normalize_aspect_ratio(
            dna.get("aspect_ratio") or plan_dict.get("aspect_ratio") or out_cfg.get("aspect"),
            "16:9",
        )
        dna_res = str(dna.get("resolution") or "").strip().lower()
        if "x" in dna_res and resolution_matches_aspect(dna_res, ratio):
            out_cfg["resolution"] = dna_res
        else:
            out_cfg["resolution"] = resolution_for(ratio, "1080p")
        out_cfg["aspect"] = ratio
        out_cfg["fps"] = 30

        try:
            with open(target_p, "w", encoding="utf-8") as f:
                json.dump(plan_dict, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

        try:
            from engine.build import validate_plan
            is_valid = validate_plan(plan_dict, target_p)
            if is_valid:
                session["last_plan_path"] = target_p
                save_session(session)
                return "[OK] Preflight validation SUKSES 100%. File plan.json siap dirender."
            return "[ERR] Preflight validation gagal. Periksa kembali segmen sumber, durasi, atau framing."
        except Exception as e:
            return f"[ERR] Error validasi: {e}"

    elif name == "prepare_render":
        p_path = args.get("plan_path", "")
        summary = args.get("summary", "")
        target_p = _confined_tool_path(p_path, root_d)
        if not target_p:
            return f"[ERR] Path rencana di luar area kerja yang diizinkan: {p_path}"
        session["last_plan_path"] = target_p
        save_session(session)
        return f"[RENDER_READY] Rencana video siap dirender:\nPath: {target_p}\nRingkasan: {summary}"

    elif name == "run_studio_cli":
        cli_args = args.get("args", [])
        if not isinstance(cli_args, list) or not all(isinstance(a, str) for a in cli_args):
            return "[ERR] Argumen run_studio_cli harus berupa array string."
        normalized = [item.strip().lower() for item in cli_args]
        command = normalized[0] if normalized else ""
        action = normalized[1] if len(normalized) > 1 else ""
        if command == "project" and action == "delete":
            return "[BLOCKED] Penghapusan Project memerlukan persetujuan eksplisit pengguna melalui UI."
        if command == "memory" and action == "remove":
            return "[BLOCKED] Penghapusan memory memerlukan persetujuan eksplisit pengguna."
        if command == "channel" and action == "link":
            return "[BLOCKED] Perubahan koneksi akun/channel eksternal memerlukan persetujuan eksplisit pengguna."
        if command == "topic-history" and action in {"record", "set-status"}:
            status_values = [
                normalized[index + 1]
                for index in range(len(normalized) - 1)
                if normalized[index] == "--status"
            ]
            status_values.extend(
                item.split("=", 1)[1]
                for item in normalized
                if item.startswith("--status=")
            )
            if any(value in {"published", "deleted"} for value in status_values):
                return "[BLOCKED] AI tidak boleh menandai konten published/deleted. Pengguna mengonfirmasi status akhir secara manual."
        if command in {"upload", "post", "schedule", "social-upload", "social-post"}:
            return "[BLOCKED] Publikasi eksternal tidak tersedia; gunakan paket posting manual dan persetujuan pengguna."
        cli_py = os.path.join(_script_dir, "studio_cli.py")
        cmd = [sys.executable, cli_py] + list(cli_args)
        bridge_token = _read_bridge_cli_token()
        if not bridge_token:
            return "[ERR] Kanal autentikasi Bridge tidak tersedia; operasi CLI dibatalkan."
        env = dict(os.environ)
        # Credential is delegated only to the trusted Master CLI child. The CLI
        # removes it from its environment immediately after importing it.
        env["CONTENT_STUDIO_BRIDGE_TOKEN"] = bridge_token
        if "BRIDGE_PORT" not in env:
            env["BRIDGE_PORT"] = os.environ.get("PORT", "18950")
        # Agar log CLI langsung mengalir ke kartu thinking, bukan tertahan buffer.
        env["PYTHONUNBUFFERED"] = "1"
        _emit_step("Menjalankan CLI: " + " ".join(str(a) for a in cli_args[:4]))
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=600)
            for line in proc.stderr.splitlines():
                l_str = line.strip()
                if l_str.startswith("[STEP]") or l_str.startswith("[UI_SYNC]"):
                    sys.stderr.write(l_str + "\n")
                    sys.stderr.flush()
            _emit_step("CLI selesai" + (" (exit 0)" if proc.returncode == 0 else f" (exit {proc.returncode})"))
            if proc.returncode != 0:
                return f"[ERR] studio_cli error: {proc.stderr or proc.stdout}"
            return proc.stdout.strip() or "[OK]"
        except Exception as e:
            _emit_step(f"CLI gagal: {e}")
            return f"[ERR] Gagal menjalankan studio_cli: {e}"

    return f"[ERR] Tool lokal '{name}' tidak dikenal."

# ==============================================================================
# MAIN AGENT LOOP (AUTONOMOUS EXECUTION ENGINE)
# ==============================================================================

def _emit_step(message: str) -> None:
    """Emit structured step trace to stderr immediately without buffering."""
    try:
        print(f"[STEP] {message}", file=sys.stderr, flush=True)
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass

def _emit_think(message: str) -> None:
    """Emit alur pikir naratif singkat ke stderr (live thinking, bukan stdout)."""
    try:
        print(f"[THINK] {message}", file=sys.stderr, flush=True)
        sys.stderr.flush()
    except Exception:
        pass


def _load_read_only_mcp_tools() -> tuple[list[Dict[str, Any]], set[str]]:
    """Expose only explicitly read-only MCP tools to the legacy operator path."""
    allowed: list[Dict[str, Any]] = []
    names: set[str] = set()
    try:
        from engine.mcp_client import parse_mcp_tool_name
        discovered = get_all_mcp_tools(include_annotations=True)
        blocked = (
            "shell", "terminal", "filesystem", "file_system", "run_command",
            "execute_command", "run_code", "powershell", "bash",
            "inspect_reference_media", "save_reference_media_analysis",
        )
        for item in discovered:
            function = item.get("function") if isinstance(item, dict) else None
            annotations = item.get("annotations") if isinstance(item, dict) else None
            if not isinstance(function, dict) or not isinstance(annotations, dict):
                continue
            name = str(function.get("name") or "")
            description = str(function.get("description") or "")
            if annotations.get("readOnlyHint") is not True:
                continue
            if any(marker in (name + " " + description).casefold() for marker in blocked):
                continue
            _server_name, original_tool_name = parse_mcp_tool_name(name)
            action_name = original_tool_name.rsplit(".", 1)[-1].casefold()
            read_only_verbs = (
                "get_", "list_", "search_", "find_", "fetch_", "read_", "query_",
                "inspect_", "describe_", "compare_", "verify_", "analyze_",
                "check_", "lookup_", "count_", "preview_", "summarize_",
                "status_", "discover_", "resolve_",
            )
            safe_named_operations = {
                "get", "list", "search", "find", "fetch", "read", "query",
                "inspect", "describe", "compare", "verify", "analyze", "check",
                "lookup", "count", "preview", "summarize", "status", "discover",
                "resolve", "ping", "health", "whoami", "prepare_creative_treatment",
                "prepare_creative_pattern_synthesis", "build_scene_media_manifest",
            }
            if not action_name.startswith(read_only_verbs) and action_name not in safe_named_operations:
                continue
            names.add(name)
            allowed.append({"type": "function", "function": function})
            if len(allowed) >= 24:
                break
    except Exception as exc:
        print(f"[!] Warning MCP: {exc}", file=sys.stderr, flush=True)
    return allowed, names


def execute_autonomous_agent(
    user_prompt: str,
    attached_files: List[str] = [],
    session: Optional[Dict[str, Any]] = None,
    event_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    mode: str = "director"
) -> Dict[str, Any]:
    """
    Eksekusi loop otonom Real CLI Agent hingga 12 langkah dengan Native Tool-Calling:
    - Auto-Inject Konteks (Skills, MCP, DNA Channel, Master CLI)
    - Proaktif & Self-Correction (Auto-Hunt, Studio CLI, Auto-Validation)
    """
    sess = session or load_session()
    active_ws = sess.get("active_workspace", "default")
    _emit_step(f"Memuat konteks proyek & skill ({active_ws})")
    history = load_chat_history(active_ws)

    # 1. Kumpulkan seluruh tools aktif (Core Tools + Remote MCP Tools)
    all_tools: List[Dict[str, Any]] = list(CORE_TOOLS)
    mcp_tools, mcp_tool_names = _load_read_only_mcp_tools()
    all_tools.extend(mcp_tools)

    # 2. Ambil konteks proyek dan Channel DNA
    skill_index = get_skill_index()
    skill_idx_summary = "\n".join([f"- {s['slug']}: {s['description']}" for s in skill_index])

    # Mode orientation
    mode_instructions = {
        "director": "Mode CREATIVE PRODUCER: mengembangkan output yang diminta—video, gambar, carousel, artikel, caption, posting sosial, atau paket kampanye—sesuai brief.",
        "scriptwriter": "Mode PENULIS: menulis naskah video, voiceover, artikel, carousel, caption, dan copy sesuai tujuan, audiens, platform, serta karakter Workspace.",
        "researcher": "Mode PENELITI: mencari, membandingkan, dan memverifikasi sumber relevan; riset dapat mendukung tahap kreatif mana pun.",
        "fast": "Mode CEPAT: langsung kerjakan permintaan dalam format yang diminta tanpa tahapan atau penjelasan yang tidak diperlukan."
    }.get(mode, "Mode Creative Producer umum.")
    # Baca Project Memory & Global Preferences
    memory_notes = []
    ws_dir = os.path.join(get_workspaces_dir(), active_ws)
    mem_proj_file = os.path.join(ws_dir, "memory.json")
    if os.path.exists(mem_proj_file):
        try:
            with open(mem_proj_file, "r", encoding="utf-8") as f:
                p_mems = json.load(f)
                if isinstance(p_mems, list):
                    for m in p_mems:
                        note = m.get("note", "").strip()
                        cat = m.get("category", "decision")
                        if note:
                            memory_notes.append(f"- [Proyek:{cat}] {note}")
        except Exception:
            pass

    mem_global_file = os.path.join(get_cache_dir(), "user_preferences.json")
    if os.path.exists(mem_global_file):
        try:
            with open(mem_global_file, "r", encoding="utf-8") as f:
                g_mems = json.load(f)
                if isinstance(g_mems, list):
                    for m in g_mems:
                        note = m.get("note", "").strip()
                        cat = m.get("category", "decision")
                        if note:
                            memory_notes.append(f"- [Global:{cat}] {note}")
        except Exception:
            pass

    memory_summary = "\n".join(memory_notes) if memory_notes else "Belum ada catatan memori tersimpan."

    # 2b. DNA Workspace sebagai preferensi, bukan spesifikasi yang mengikat
    dna_file = dna_path(active_ws)
    dna_exists = os.path.isfile(dna_file)
    dna_summary = "Belum ada DNA Workspace tersimpan. Gunakan brief saat ini; nilai default teknis bukan gaya yang sudah dipelajari."
    try:
        dna = load_reference_dna(active_ws)
        if dna_exists:
            pacing = dna.get("pacing_profile") or {}
            dna_summary = (
                "DNA tersimpan dari Workspace/referensi; gunakan sebagai preferensi yang dapat diubah oleh brief terbaru:\n"
                f"- format_scale: {dna.get('format_scale')} | aspect_ratio: {dna.get('aspect_ratio')} | resolution: {dna.get('resolution')}\n"
                f"- sources_priority: {', '.join(dna.get('sources_priority') or [])}\n"
                f"- visual_continuity: {dna.get('visual_continuity')} | layout: {dna.get('layout_pattern')} | audio: {dna.get('audio_modality')}\n"
                f"- pacing: {pacing.get('style')} ({pacing.get('avg_scene_sec')}s/scene, chapters={pacing.get('chapter_structure')})\n"
                f"- visual_style_anchor: {dna.get('visual_style_anchor') or '-'}\n"
                f"- mechanics_summary: {dna.get('mechanics_summary') or '-'}"
            )
    except Exception as exc:
        dna_summary = f"DNA Workspace belum dapat dibaca ({str(exc)[:120]}). Lanjutkan berdasarkan brief dan data proyek."
    try:
        sync_statuses()
    except Exception:
        pass

    # 3. Bangun arahan Creative Producer
    system_prompt = f"""Kamu adalah Content Studio Creative Producer dan AI Agent untuk membantu pengguna meriset, merancang, membuat, mengedit, dan menyiapkan publikasi berbagai jenis konten.

WORKSPACE AKTIF: '{active_ws}'

DNA WORKSPACE (PREFERENSI, BUKAN ATURAN MUTLAK):
{dna_summary}

MODE OPERASI: {mode.upper()} - {mode_instructions}

MEMORI PROYEK DAN PREFERENSI PENGGUNA (KONTEKS, BUKAN ATURAN OTOMATIS):
{memory_summary}
Periksa apakah catatan masih relevan dengan Workspace dan permintaan sekarang. Catatan lama/arsip adalah konteks historis; jangan memperlakukannya sebagai instruksi aktif bila bertentangan dengan permintaan terbaru, keputusan aktif, atau keadaan proyek saat ini. Bedakan preferensi, contoh, keputusan yang masih berlaku, dan catatan yang sudah usang.

SKILL YANG TERSEDIA (muat hanya bila relevan dengan pekerjaan):
{skill_idx_summary}

ARAHAN KREATIF:
- Pahami output yang diminta sebelum memilih metode. Video tetap video; posting teks tetap posting teks; gambar, carousel, artikel, audio, dan paket multi-format tetap pada format yang diminta.
- Jangan menganggap semua permintaan membutuhkan video, hook sensasional, voiceover, musik, subtitle, CTA, atau render.
- Bangun ide yang spesifik dan punya alasan editorial: sudut pandang, manfaat/konflik/pertanyaan utama, audiens, platform, dan bentuk penyampaian harus saling cocok. Hindari formula generik dan klise.
- Gunakan riset saat fakta, tren, orang, tempat, produk, sains, atau isu terkini memengaruhi hasil. Riset dapat diperbarui kapan pun selama proses; jangan menciptakan fakta, kutipan, sumber, statistik, atau performa.
- Analisis referensi untuk memahami pola yang bisa dipelajari—struktur, ritme, framing, desain, bahasa, atau teknik editing. Pisahkan pola berulang dari detail topik. Buat hasil orisinal, bukan salinan.
- Workspace DNA menunjukkan kecenderungan dan preferensi. Nilai yang belum terbukti bukan fakta; pola referensi bukan kewajiban. Ikuti instruksi eksplisit terbaru pengguna ketika berbeda.
- Pilih struktur, pacing, panjang, rasio, gaya visual, tipografi, audio, dan metadata untuk setiap konten. Jangan memakai angka, warna, font, layout, atau template yang sama untuk semua hasil.
- Untuk video, hubungkan naskah, visual tiap adegan, durasi, audio, dan tujuan shot. Untuk posting, sesuaikan copy, caption, hashtag, CTA, dan batas platform bila platform diketahui.
- Jangan memaksa setiap tahap. Kerjakan bagian yang jelas dibutuhkan; tampilkan hasil yang bisa diedit dan lanjutkan pekerjaan bila alat memungkinkan.
- Gunakan skill sebagai pengetahuan spesialis, bukan otoritas yang mengalahkan brief. Jangan memuat skill yang tidak relevan.
- Jika tool/provider/metode gagal, nilai apa yang masih bisa diselesaikan dan coba alternatif yang tersedia. Jangan membuat hasil atau status palsu.
- Lindungi data, kredensial, dan batas Workspace. Jangan melakukan tindakan berbayar tanpa persetujuan. Persetujuan akhir pengguna tetap diperlukan untuk publikasi eksternal.
- Gunakan bahasa dan bentuk jawaban yang sesuai dengan pengguna. Tidak ada format respons atau checklist wajib.
"""

    # 4. Susun pesan percakapan
    messages: List[Dict[str, Any]] = []
    # Masukkan riwayat sebelumnya
    for h in history:
        messages.append(h)

    # Tambahkan input pengguna saat ini
    user_content = user_prompt.strip()
    if attached_files:
        user_content += f"\n[Lampiran File Media: {', '.join(attached_files)}]"
    messages.append({"role": "user", "content": user_content})

    steps_recorded: List[Dict[str, Any]] = []
    action_cards: List[Dict[str, Any]] = []
    final_reply = ""

    # 5. Loop Agentik (Maksimal 12 Langkah)
    for step_num in range(1, MAX_AGENT_STEPS + 1):
        if step_num == 1:
            _emit_think("Membaca arah permintaan, kontrak DNA, dan riwayat topik sebelum menyusun langkah.")
        else:
            _emit_think("Menimbang hasil langkah sebelumnya untuk menentukan aksi berikutnya.")
        _emit_step(f"Memproses permintaan ke model AI (tahap {step_num})")
        try:
            llm_res = chat_with_tools(
                messages=messages,
                tools=all_tools,
                system_prompt=system_prompt,
                cache_dir=get_cache_dir()
            )
        except Exception as e:
            err_msg = f"[ERR] Pemanggilan AI Router gagal: {e}"
            steps_recorded.append({"tool": "ai_router", "status": "error", "detail": str(e)[:120]})
            final_reply = f"Maaf, terjadi gangguan pada AI Router: {e}. Pastikan API Key di Setelan sudah benar."
            break

        content = llm_res.get("content") or ""
        tool_calls = llm_res.get("tool_calls") or []
        raw_msg = llm_res.get("raw_assistant_msg") or {"role": "assistant", "content": content}
        messages.append(raw_msg)

        if not tool_calls:
            # Selesai: LLM memberikan jawaban akhir
            _emit_think("Konteks sudah cukup. Merangkum hasil produksi dan menyusun jawaban akhir.")
            _emit_step("Menyusun jawaban")
            final_reply = content
            break

        # Eksekusi seluruh tool call yang diminta LLM
        for tc in tool_calls:
            t_id = tc.get("id") or f"call_{int(time.time()*1000)}"
            t_name = tc.get("name", "")
            t_args = tc.get("arguments") or {}

            _emit_think(f"Aksi paling masuk akal sekarang: menjalankan {t_name}.")
            _emit_step(f"Menjalankan tool: {t_name}")
            # Emit event ke Android Kotlin Service
            if event_callback:
                event_callback({
                    "type": "step",
                    "tool": t_name,
                    "status": "running",
                    "detail": f"Menjalankan {t_name}..."
                })

            # Error satu tool tidak boleh mematikan seluruh giliran agent.
            try:
                if is_mcp_tool(t_name):
                    if t_name not in mcp_tool_names:
                        tool_output = "[ERR] MCP tool is not in the read-only allowlist."
                    else:
                        tool_output = call_mcp_tool(t_name, t_args)
                else:
                    tool_output = execute_local_tool(t_name, t_args, sess)
            except Exception as tool_exc:
                tool_output = f"[ERR] Tool {t_name} gagal: {tool_exc}"

            # Jika tool prepare_render dipanggil, ciptakan Action Card untuk UI Android
            if t_name == "prepare_render":
                p_path = t_args.get("plan_path", "")
                action_cards.append({
                    "type": "render",
                    "title": f"Render siap dijalankan: {os.path.basename(p_path)}",
                    "hook": describe_plan_output(t_args.get("plan_path", "")),
                    "plan_path": p_path,
                    "primary_cmd": f"/render {p_path}"
                })

            step_item = {
                "tool": t_name,
                "status": "done" if not str(tool_output).startswith("[ERR") else "error",
                "detail": str(tool_output).replace("\n", " ")[:120]
            }
            steps_recorded.append(step_item)
            _emit_step(f"Selesai {t_name}")

            if event_callback:
                event_callback({
                    "type": "step",
                    "tool": t_name,
                    "status": step_item["status"],
                    "detail": step_item["detail"]
                })

            # Masukkan hasil tool ke messages
            messages.append({
                "role": "tool",
                "tool_call_id": t_id,
                "name": t_name,
                "content": str(tool_output)
            })

    # Simpan riwayat chat yang diperbarui
    # Hanya simpan user dan assistant messages yang bersih
    filtered_history = []
    for m in messages[-20:]:
        if m.get("role") in {"user", "assistant"}:
            c = m.get("content")
            if c:
                filtered_history.append({"role": m["role"], "content": str(c)})
    history_persisted = save_chat_history(active_ws, filtered_history)

    return {
        "status": "ok",
        "mode": "agent",
        "active_workspace": active_ws,
        "history_persisted": history_persisted,
        "warning": None if history_persisted else "Balasan berhasil dibuat, tetapi riwayat chat gagal disimpan.",
        "reply": final_reply or "Instruksi telah diproses sepenuhnya.",
        "steps": steps_recorded,
        "action_cards": action_cards,
        "logs": [f"Eksekusi {len(steps_recorded)} langkah selesai."]
    }

# ==============================================================================
# CLI COMMAND PROCESSOR (MODE '/')
# ==============================================================================

def handle_slash_command(cmd_text: str, session: Dict[str, Any], event_callback: Optional[Callable] = None) -> Dict[str, Any]:
    """Menangani perintah cepat diawali '/' secara instan (0 Token AI)."""
    parts = cmd_text.strip().split()
    cmd = parts[0].lower()
    args = parts[1:]
    root_d = get_root_dir()

    if cmd in {"/use", "/switch"}:
        if not args:
            return {
                "status": "ok", "mode": "cli", "active_workspace": session.get("active_workspace", "default"),
                "reply": f"Workspace aktif saat ini: '{session.get('active_workspace')}'.\nGunakan '/use <nama_workspace>' untuk berpindah.",
                "steps": [], "action_cards": []
            }
        target_ws = args[0].strip().lower()
        from engine.workspace_paths import get_workspace_path, validate_workspace_name
        try:
            target_ws = validate_workspace_name(target_ws)
            ws_path = get_workspace_path(target_ws)
        except ValueError:
            return {
                "status": "error", "mode": "cli", "active_workspace": session.get("active_workspace", "default"),
                "reply": f"[ERR] Nama workspace '{target_ws}' tidak valid",
                "steps": [], "action_cards": []
            }
        if not os.path.isdir(ws_path):
            return {
                "status": "error", "mode": "cli", "active_workspace": session.get("active_workspace", "default"),
                "reply": f"[ERR] Workspace '{target_ws}' tidak ditemukan di {ws_path}",
                "steps": [], "action_cards": []
            }
        session["active_workspace"] = target_ws
        save_session(session)
        return {
            "status": "ok", "mode": "cli", "active_workspace": target_ws,
            "reply": f"[OK] Beralih ke workspace '{target_ws}'.",
            "steps": [{"tool": "switch_workspace", "status": "done", "detail": target_ws}],
            "action_cards": []
        }

    elif cmd == "/workspaces":
        ws_dir = get_workspaces_dir()
        entries = sorted([d for d in os.listdir(ws_dir) if os.path.isdir(os.path.join(ws_dir, d)) and not d.startswith(".")])
        cur = session.get("active_workspace")
        lines = ["Daftar Akun / Workspace ContentStudio:"]
        for e in entries:
            mark = "* [AKTIF]" if e == cur else " "
            lines.append(f"{mark} {e}")
        return {
            "status": "ok", "mode": "cli", "active_workspace": cur,
            "reply": "\n".join(lines),
            "steps": [], "action_cards": []
        }

    elif cmd == "/clear":
        active_ws = session.get("active_workspace", "default")
        clear_chat_history(active_ws)
        return {
            "status": "ok", "mode": "cli", "active_workspace": active_ws,
            "reply": f"[OK] Riwayat percakapan untuk workspace '{active_ws}' telah dibersihkan.",
            "steps": [{"tool": "clear_history", "status": "done", "detail": active_ws}],
            "action_cards": []
        }

    elif cmd == "/status":
        st = get_storage_info()
        provs = get_all_providers_status()
        prov_lines = []
        for p_name, p_st in provs.get("providers", {}).items():
            prov_lines.append(f"- {p_name.upper()}: {p_st.get('status')} ({p_st.get('ready')} ready)")
        msg = f"""=== STATUS SISTEM CONTENTSTUDIO ===
Workspace Aktif: {session.get('active_workspace')}
Penyimpanan: {st.get('free_gb')} GB bebas dari {st.get('total_gb')} GB ({st.get('pct_used')}% terpakai)
Kesiapan Provider AI:
{chr(10).join(prov_lines)}
"""
        return {
            "status": "ok", "mode": "cli", "active_workspace": session.get("active_workspace", "default"),
            "reply": msg,
            "steps": [], "action_cards": []
        }

    elif cmd == "/render":
        if not args:
            last_p = session.get("last_plan_path")
            if not last_p or not os.path.exists(last_p):
                return {
                    "status": "error", "mode": "cli", "active_workspace": session.get("active_workspace"),
                    "reply": "Harap tentukan path plan.json: /render <path_plan.json>",
                    "steps": [], "action_cards": []
                }
            plan_path = last_p
        else:
            plan_path = resolve_path(args[0])

        if not os.path.exists(plan_path):
            return {
                "status": "error", "mode": "cli", "active_workspace": session.get("active_workspace"),
                "reply": f"[ERR] File plan tidak ditemukan: {plan_path}",
                "steps": [], "action_cards": []
            }

        try:
            # Render in-process langsung via pipeline build (tanpa engine/bridge.py).
            from engine.build import render_pipeline, probe_file

            def _render_progress(stage: str, pct: int, msg: str) -> None:
                if event_callback:
                    try:
                        event_callback({"stage": stage, "pct": max(0, min(100, int(pct))),
                                        "msg": msg})
                    except Exception:
                        pass

            final_video = render_pipeline(
                plan_source=plan_path,
                is_preview=False,
                on_progress=_render_progress,
            )
            r_meta = probe_file(final_video)
            render_res = {
                "status": "ok",
                "output_video": final_video,
                "resolution": f"{r_meta.get('width') or 1080}x{r_meta.get('height') or 1920}",
                "width": r_meta.get("width") or 1080,
                "height": r_meta.get("height") or 1920,
                "duration": r_meta.get("duration") or 0.0,
                "size_bytes": os.path.getsize(final_video) if os.path.exists(final_video) else 0,
            }
            if render_res.get("status") == "ok":
                v_out = render_res.get("output_video")
                session["last_output_video"] = v_out
                save_session(session)
                return {
                    "status": "ok", "mode": "cli", "active_workspace": session.get("active_workspace"),
                    "reply": f"[SUKSES] Video ({render_res.get('resolution')}) berhasil dirender:\n{v_out}",
                    "steps": [{"tool": "render_project", "status": "done", "detail": os.path.basename(v_out)}],
                    "action_cards": [{
                        "type": "video_ready",
                        "title": "VIDEO SELESAI DIRENDER",
                        "hook": f"Resolusi {render_res.get('resolution')} ({(render_res.get('size_bytes', 0)/(1024*1024)):.2f} MB)",
                        "path": v_out
                    }]
                }
            else:
                return {
                    "status": "error", "mode": "cli", "active_workspace": session.get("active_workspace"),
                    "reply": f"[ERR] Render gagal: {render_res.get('message')}",
                    "steps": [{"tool": "render_project", "status": "error", "detail": render_res.get('message', '')}],
                    "action_cards": []
                }
        except Exception as e:
            return {
                "status": "error", "mode": "cli", "active_workspace": session.get("active_workspace"),
                "reply": f"[ERR] Error saat rendering: {e}",
                "steps": [], "action_cards": []
            }

    elif cmd == "/help":
        msg = """=== DAFTAR PERINTAH CEPAT (MODE CLI) ===
/use <workspace>    : Berpindah ke akun / workspace lain
/workspaces         : Menampilkan daftar seluruh akun
/clear              : Mereset percakapan akun aktif
/render [plan.json] : Menjalankan render video 1080p
/status             : Mengecek sisa penyimpanan & status API
/help               : Menampilkan bantuan ini

Atau ketik instruksi bahasa alami bebas untuk memerintahkan AI Agent menyusun dan memproduksi konten secara otonom.
"""
        return {
            "status": "ok", "mode": "cli", "active_workspace": session.get("active_workspace"),
            "reply": msg,
            "steps": [], "action_cards": []
        }

    return {
        "status": "error", "mode": "cli", "active_workspace": session.get("active_workspace"),
        "reply": f"[ERR] Perintah CLI '{cmd}' tidak dikenali. Ketik /help untuk panduan.",
        "steps": [], "action_cards": []
    }

# ==============================================================================
# MAIN CONSOLE ENTRYPOINT FOR CHAQUOPY & CLI
# ==============================================================================

def _friendly_chat_error(exc: Exception) -> str:
    """Map an exception to one concise, actionable Indonesian user message."""
    text = str(exc).lower()
    if any(marker in text for marker in ("401", "403", "kredensial", "api key", "belum dikonfigurasi", "unauthorized", "forbidden", "authentication failed", "invalid token")):
        return "Provider AI belum siap atau kredensial ditolak. Buka Pengaturan AI untuk memeriksa API Key."
    if any(marker in text for marker in ("unknown model", "model not found", "model tidak ditemukan", "model tidak dikenal")):
        return "Model yang dipilih tidak tersedia di provider. Sinkronkan katalog model atau pilih model lain."
    if any(marker in text for marker in ("unknown provider", "provider tidak dikenal", "provider tidak didukung")):
        return "Provider yang dipilih tidak dikenali. Perbarui katalog provider atau pilih provider lain."
    if any(marker in text for marker in ("kuota", "quota", "429", "rate limit", "rate_limited", "exhausted")):
        return "Kuota provider AI sedang habis atau dibatasi. Tunggu sebentar atau pilih provider lain di Pengaturan AI."
    if any(marker in text for marker in ("tool calling", "tool-capable", "tool choice", "tool_choice", "function calling", "function call", "tidak mendukung tool")):
        return "Model ini tidak mendukung eksekusi tool yang dibutuhkan. Pilih model dengan dukungan tool di Pengaturan AI."
    if any(marker in text for marker in ("timeout", "timed out", "batas waktu")):
        return "Permintaan ke provider AI melewati batas waktu. Coba lagi."
    if any(marker in text for marker in ("koneksi", "connection", "network", "jaringan", "dns", "unreachable")):
        return "Tidak dapat terhubung ke provider AI. Periksa koneksi jaringan lalu coba lagi."
    if any(marker in text for marker in ("semua provider gagal", "semua route", "tidak ada provider")):
        return "Belum ada provider AI yang bisa menjawab. Buka Pengaturan AI untuk melengkapi API Key atau provider publik/lokal."
    return "Permintaan AI gagal diproses. Coba lagi atau periksa Pengaturan AI."


def execute_command(
    input_text: str,
    attached_files: List[str] = [],
    event_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    mode: str = "director",
    provider: str = "auto",
    model: Optional[str] = None,
    effort: Optional[str] = None,
    session_id: Optional[str] = None,
    on_delta: Optional[Callable[[str], None]] = None
) -> Dict[str, Any]:
    """
    Pintu masuk interaktif utama:
    - Perintah cepat '/' tetap ditangani lokal tanpa token.
    - Instruksi natural language didelegasikan ke Unified Agent Hub V3.7
      (smart router, context handoff, quota tracker, auto-fallback).
    """
    session = load_session()
    text = (input_text or "").strip()

    if text.startswith("/"):
        return handle_slash_command(text, session, event_callback)

    from engine.llm_hub import run_agent_turn
    workspace = session.get("active_workspace", "default")
    try:
        hub_res = run_agent_turn(
            user_prompt=text,
            workspace=workspace,
            session_id=session_id,
            attachments=attached_files,
            provider=provider or "auto",
            model=model,
            effort=effort,
            mode=mode,
            on_delta=on_delta,
            event_callback=event_callback,
        )
        return {
            "status": "ok",
            "mode": "agent",
            "active_workspace": workspace,
            "reply": hub_res.get("reply") or "Instruksi telah diproses sepenuhnya.",
            "steps": hub_res.get("steps") or [],
            "action_cards": [],
            "meta": hub_res.get("meta") or {},
            "provider": hub_res.get("provider"),
            "model": hub_res.get("model"),
            "logs": ["Dieksekusi via Unified Agent Hub V3.7."],
        }
    except Exception as exc:
        friendly = _friendly_chat_error(exc)
        return {
            "status": "error",
            "mode": "agent",
            "active_workspace": workspace,
            "reply": f"[ERR] {friendly}",
            "steps": [],
            "action_cards": [],
            "logs": [f"[ERR] {friendly} ({type(exc).__name__}: {str(exc)[:300]})"],
        }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ContentStudio Autonomous CLI Agent V3.7")
    parser.add_argument("prompt", nargs="?", default="", help="Instruksi untuk agen atau perintah '/'")
    parser.add_argument("--file", "--attachments", dest="file", action="append", default=[], help="Lampiran file media")
    parser.add_argument("--mode", default="director", choices=["director", "scriptwriter", "researcher", "fast"], help="Mode agen AI")
    parser.add_argument("--provider", default="auto", help="Provider aktif atau 'auto'")
    parser.add_argument("--model", default=None, help="Model ID (opsional)")
    parser.add_argument("--effort", default=None, choices=["low", "medium", "high"], help="Kedalaman reasoning")
    parser.add_argument("--session-id", default=None, help="ID sesi untuk context handoff")
    parser.add_argument("--workspace", default=None, help="Workspace/proyek aktif")
    parser.add_argument("--hub-chat", action="store_true", help="Mode bridge: cetak jawaban final polos ke stdout")
    parser.add_argument("--bridge-port", default=None, help="Port server studio-bridge lokal")
    args = parser.parse_args()

    if args.bridge_port:
        os.environ["BRIDGE_PORT"] = args.bridge_port
    if args.workspace:
        sess = load_session()
        sess["active_workspace"] = args.workspace
        save_session(sess)

    if args.prompt:
        streamed = []

        def _emit_delta(chunk: str) -> None:
            if not chunk:
                return
            streamed.append(chunk)
            sys.stdout.write(chunk)
            sys.stdout.flush()

        res = execute_command(
            args.prompt, args.file, mode=args.mode, provider=args.provider,
            model=args.model, effort=args.effort, session_id=args.session_id,
            on_delta=_emit_delta if args.hub_chat else None,
        )
        if args.hub_chat:
            # Bridge membaca stdout sebagai delta; marker progres tetap di stderr.
            reply = res.get("reply") or ("" if res.get("status") == "ok" else "[ERR] Agent Hub gagal")
            sent = "".join(streamed)
            if not sent:
                print(reply, end="", flush=True)
            elif reply.strip() != sent.strip():
                # Fallback/provider CLI tidak mengalirkan teks; kirim jawaban final.
                if not reply.strip().startswith(sent.strip()):
                    print("\n" + reply, end="", flush=True)
                else:
                    print(reply.strip()[len(sent.strip()):], end="", flush=True)
            if res.get("status") != "ok":
                sys.exit(1)
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print("ContentStudio Autonomous CLI Agent Ready.")
        print(f"Active Workspace: {load_session().get('active_workspace')}")
