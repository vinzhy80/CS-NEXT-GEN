#!/usr/bin/env python3
"""
ContentStudio Autonomous Director Engine (engine/director.py)
Sprint G: Otak Mandiri Sutradara Konten & Calon Backend APK Android
- Resolusi mengikuti brief dan profil proyek; tidak ada resolusi global yang dipaksakan.
- Subcommands:
    * workspaces : Menampilkan daftar akun & status DNA Skill (.agents/skills/<ws>-director/SKILL.md)
    * plan       : Menyusun plan.json & contract.json otonom berbasis LLM + Guardrails + Self-Healing
    * render     : Eksekusi build.py dengan event streaming terstruktur (--json-events)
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
import argparse
import subprocess
import shutil
from typing import Dict, Any, List, Optional, Tuple, Callable

# Import router untuk pemanggilan AI multi-provider
from engine.router import route_call
from engine.runtime import (
    get_root_dir,
    get_ffmpeg_bin,
    get_ffprobe_bin,
    get_output_base_dir,
    get_workspaces_dir,
    get_skills_dir,
    get_assets_dir,
    get_fonts_dir,
    resolve_path,
    load_runtime_env
)
from engine.reference_dna import (
    load_reference_dna,
    normalize_aspect_ratio,
    resolution_for,
    resolution_matches_aspect,
)

BASE_DIR = get_root_dir()
ENGINE_DIR = os.path.join(BASE_DIR, "engine")
WORKSPACES_DIR = get_workspaces_dir()
SKILLS_DIR = get_skills_dir()
ASSETS_LIB_PATH = os.path.join(get_assets_dir(), "library.json")
FONTS_DIR = get_fonts_dir()
DEFAULT_OUT_BASE = get_output_base_dir()
FALLBACK_OUT_BASE = os.path.join(BASE_DIR, "out")

# ==============================================================================
# EVENT EMITTER HELPER (ANDROID KOTLIN / FOREGROUND SERVICE READY)
# ==============================================================================
def emit_event(stage: str, pct: int, msg: str, json_events: bool = False,
               on_event: Optional[Callable[[Dict[str, Any]], None]] = None) -> None:
    """Mengeluarkan event progres terstruktur (JSON jika diminta, atau callback in-process)."""
    event = {
        "stage": stage,
        "pct": max(0, min(100, int(pct))),
        "msg": msg
    }
    if on_event:
        try:
            on_event(event)
        except Exception:
            pass
    if json_events:
        print(json.dumps(event, ensure_ascii=False), flush=True)
    elif not on_event:
        print(f"[{pct:>3}%] [{stage.upper():<12}] {msg}", flush=True)

# ==============================================================================
# MEDIA INSPECTION & PROBING
# ==============================================================================
def probe_media_file(file_path: str) -> Dict[str, Any]:
    """Membaca spesifikasi teknis media via ffprobe (stdlib murni)."""
    abs_path = os.path.abspath(file_path)
    if not os.path.exists(abs_path):
        raise FileNotFoundError(f"File media tidak ditemukan: {file_path}")

    ext = os.path.splitext(file_path)[1].lower()
    is_image = ext in {".png", ".jpg", ".jpeg", ".webp"}

    cmd = [
        get_ffprobe_bin(), "-v", "error",
        "-show_entries", "format=duration,size:stream=index,codec_name,codec_type,width,height,r_frame_rate,channels,duration",
        "-of", "json",
        abs_path
    ]
    try:
        # Timeout tegas ffprobe agar file rusak/network mount tidak menggantung.
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, check=True, timeout=15)
        data = json.loads(res.stdout)
    except Exception as e:
        return {
            "path": abs_path,
            "filename": os.path.basename(abs_path),
            "is_image": is_image,
            "duration": 0.0,
            "width": 0,
            "height": 0,
            "aspect": "unknown",
            "error": str(e)
        }

    streams = data.get("streams", [])
    fmt = data.get("format", {})
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    dur = float(fmt.get("duration") or 0.0)
    w, h = 0, 0
    if v_stream:
        w = int(v_stream.get("width") or 0)
        h = int(v_stream.get("height") or 0)
        if dur <= 0:
            dur = float(v_stream.get("duration") or 0.0)

    # Identifikasi gambar jika tidak ada audio dan durasi 0 atau format image
    if is_image or (v_stream and not a_stream and dur <= 0.1):
        is_image = True
        dur = 0.0

    aspect = "16:9"
    if w > 0 and h > 0:
        ratio = w / h
        if abs(ratio - 9/16) < 0.1:
            aspect = "9:16"
        elif abs(ratio - 16/9) < 0.1:
            aspect = "16:9"
        elif abs(ratio - 1.0) < 0.1:
            aspect = "1:1"
        elif abs(ratio - 4/5) < 0.1:
            aspect = "4:5"
        else:
            aspect = f"{w}:{h}"

    return {
        "path": abs_path,
        "filename": os.path.basename(abs_path),
        "is_image": is_image,
        "duration": round(dur, 2),
        "width": w,
        "height": h,
        "aspect": aspect,
        "has_audio": a_stream is not None,
        "has_video": v_stream is not None
    }

def load_asset_library() -> List[Dict[str, Any]]:
    """Membaca daftar aset fisik lokal dari assets/library.json (Anti-Halusinasi Path)."""
    if not os.path.exists(ASSETS_LIB_PATH):
        try:
            from engine.assets import scan_assets_library
            res = scan_assets_library()
            return res.get("assets", [])
        except Exception:
            return []
    try:
        with open(ASSETS_LIB_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("assets", [])
    except Exception:
        return []

# ==============================================================================
# SUBCOMMAND 1: WORKSPACES
# ==============================================================================
def get_workspaces_list() -> List[Dict[str, Any]]:
    """Memindai daftar workspace dan status Skill DNA sutradara secara in-process."""
    if not os.path.exists(WORKSPACES_DIR):
        return []

    results = []
    ws_entries = sorted([d for d in os.listdir(WORKSPACES_DIR) if not d.startswith(".") and os.path.isdir(os.path.join(WORKSPACES_DIR, d))])

    for ws in ws_entries:
        ws_path = os.path.join(WORKSPACES_DIR, ws)
        skill_dir = os.path.join(SKILLS_DIR, f"{ws}-director")
        skill_file = os.path.join(skill_dir, "SKILL.md")
        skill_ready = os.path.exists(skill_file)

        niche_title = "-"
        proj_file = os.path.join(ws_path, "project.json")
        if os.path.exists(proj_file):
            try:
                with open(proj_file, "r", encoding="utf-8") as f:
                    p_data = json.load(f)
                    niche_title = p_data.get("name", ws)
            except Exception:
                pass

        results.append({
            "workspace": ws,
            "status": "ready" if skill_ready else "missing",
            "skill_path": os.path.relpath(skill_file, BASE_DIR) if skill_ready else None,
            "niche": niche_title
        })

    return results

def cmd_workspaces(args) -> int:
    """Memindai daftar workspace dan status Skill DNA sutradara (CLI handler)."""
    if not os.path.exists(WORKSPACES_DIR):
        print(f"[!] Direktori workspaces tidak ditemukan di: {WORKSPACES_DIR}", file=sys.stderr)
        return 1

    results = get_workspaces_list()

    if getattr(args, "json", False):
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0

    print("=" * 80)
    print("                     CONTENTSTUDIO WORKSPACE DIRECTORY                        ")
    print("=" * 80)
    print(f"{'No':<4} | {'Workspace':<18} | {'Status DNA':<10} | {'Niche / Deskripsi':<40}")
    print("-" * 80)
    for idx, item in enumerate(results, start=1):
        status_str = "READY" if item["status"] == "ready" else "MISSING"
        print(f"#{idx:<3} | {item['workspace']:<18} | {status_str:<10} | {item['niche']:<40}")
    print("=" * 80)
    return 0

# ==============================================================================
# SUBCOMMAND 2: PLAN (SUTRADARA OTONOM + GUARDRAIL + SELF-HEALING)
# ==============================================================================
def clean_llm_json(raw_text: str) -> str:
    """Membersihkan format output LLM (menghilangkan triple backticks / narasi sampingan)."""
    text = raw_text.strip()
    # Ekstrak substring antara ```json dan ``` jika ada
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if m:
        text = m.group(1).strip()
    else:
        # Coba ambil substring dari kurung kurawal pertama hingga kurung kurawal terakhir
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            text = text[first_brace : last_brace + 1].strip()
    return text

def apply_hard_guardrails(plan: Dict[str, Any], workspace: str, project: str,
                          media_specs: List[Dict[str, Any]], target_duration: float,
                          vo_path: Optional[str] = None, bgm_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Menormalkan kontrak teknis tanpa mengambil alih keputusan kreatif AI/pengguna.
    Yang dijaga di sini hanya integritas file, nilai teknis yang valid, dan struktur renderer.
    """
    out_cfg = plan.setdefault("output", {})
    if not isinstance(out_cfg, dict):
        out_cfg = {}
        plan["output"] = out_cfg

    try:
        dna = load_reference_dna(workspace) or {}
    except Exception:
        dna = {}

    # Pilihan eksplisit pada plan mengalahkan DNA; DNA menjadi preferensi/fallback.
    ratio = normalize_aspect_ratio(
        out_cfg.get("aspect") or dna.get("aspect_ratio"),
        "16:9",
    )
    out_cfg["aspect"] = ratio

    resolution = str(out_cfg.get("resolution") or dna.get("resolution") or "").strip().lower()
    if not resolution_matches_aspect(resolution, ratio):
        resolution_quality = (
            out_cfg.get("resolution_quality")
            or dna.get("resolution_quality")
            or "1080p"
        )
        resolution = resolution_for(ratio, str(resolution_quality))
    out_cfg["resolution"] = resolution

    try:
        fps = float(out_cfg.get("fps", dna.get("fps", 30)) or 30)
        out_cfg["fps"] = int(fps) if fps.is_integer() else fps
        if fps <= 0:
            raise ValueError("fps harus positif")
    except (TypeError, ValueError, AttributeError):
        out_cfg["fps"] = 30

    out_cfg.setdefault("quality", "balanced")
    out_base = get_output_base_dir()
    out_cfg["out_dir"] = os.path.join(out_base, workspace, project)
    out_cfg["filename"] = out_cfg.get("filename") or "output.mp4"

    # Jangan menyisipkan preset warna, framing, motion, font, animasi, atau pacing
    # yang tidak diminta. Renderer memiliki default netral untuk field opsional.
    v_polish = plan.get("visual_polish")
    if not isinstance(v_polish, dict):
        plan["visual_polish"] = {}

    if not media_specs:
        raise ValueError(
            "Belum ada file media nyata untuk dirender. Tambahkan atau hasilkan visual "
            "terlebih dahulu; sutradara tidak akan mengarang path maupun membuat montage palsu."
        )

    segments = plan.get("segments")
    if not isinstance(segments, list) or not segments:
        share = max(0.5, float(target_duration) / max(1, len(media_specs)))
        segments = []
        for media in media_specs:
            seg = {"source": media["path"], "start": 0.0}
            if media.get("is_image"):
                seg["duration"] = round(share, 2)
                seg["end"] = round(share, 2)
                seg["motion"] = "static"
            else:
                clip_duration = float(media.get("duration") or 0.0)
                seg_duration = min(share, clip_duration) if clip_duration > 0 else share
                seg["end"] = round(max(0.5, seg_duration), 2)
            segments.append(seg)

    normalized_segments = []
    segment_share = max(0.5, float(target_duration) / max(1, len(segments)))
    valid_framings = {"crop", "fit_blur", "fit_black", "split", "blur_fill", "blur_bg"}
    valid_motions = {"zoom_in", "zoom_out", "pan_left", "pan_right", "static"}

    for idx, raw_seg in enumerate(segments):
        if not isinstance(raw_seg, dict):
            raise ValueError(f"Segmen #{idx + 1} bukan objek yang valid.")

        src = str(raw_seg.get("source") or "").strip()
        if not src:
            raise ValueError(f"Segmen #{idx + 1} tidak memiliki source media.")

        try:
            source_real = os.path.realpath(src if os.path.isabs(src) else resolve_path(src))
        except Exception:
            source_real = os.path.realpath(src)

        exact_matches = [
            media for media in media_specs
            if os.path.realpath(str(media.get("path") or "")) == source_real
        ]
        if not exact_matches:
            basename_matches = [
                media for media in media_specs
                if os.path.basename(str(media.get("path") or "")) == os.path.basename(src)
            ]
            if len(basename_matches) == 1:
                exact_matches = basename_matches
        if len(exact_matches) != 1:
            raise ValueError(
                f"Source segmen #{idx + 1} tidak cocok secara unik dengan media yang tersedia: {src}. "
                "Pilih file yang benar; sistem tidak akan menggantinya dengan media lain secara acak."
            )

        media = exact_matches[0]
        seg = dict(raw_seg)
        seg["source"] = media["path"]

        framing = str(seg.get("framing") or "").strip().lower()
        if framing and framing not in valid_framings:
            seg.pop("framing", None)

        if media.get("is_image"):
            motion = str(seg.get("motion") or "static").strip().lower()
            seg["motion"] = motion if motion in valid_motions else "static"
            try:
                duration = float(
                    seg.get("duration")
                    or (float(seg.get("end", 0.0)) - float(seg.get("start", 0.0)))
                )
            except (TypeError, ValueError):
                duration = 0.0
            if duration <= 0:
                duration = segment_share
            seg["duration"] = round(duration, 2)
            seg["start"] = 0.0
            seg["end"] = round(duration, 2)
        else:
            try:
                start = max(0.0, float(seg.get("start", 0.0) or 0.0))
                end = float(seg.get("end", 0.0) or 0.0)
            except (TypeError, ValueError):
                start, end = 0.0, 0.0
            clip_duration = float(media.get("duration") or 0.0)
            if end <= start:
                desired = segment_share
                end = start + desired
            if clip_duration > 0:
                if start >= clip_duration:
                    raise ValueError(
                        f"Start segmen #{idx + 1} melewati durasi file {media.get('filename')}"
                    )
                end = min(end, clip_duration)
            if end <= start:
                raise ValueError(f"Rentang waktu segmen #{idx + 1} tidak valid.")
            seg["start"] = round(start, 2)
            seg["end"] = round(end, 2)
            seg.pop("duration", None)

        normalized_segments.append(seg)

    plan["segments"] = normalized_segments

    # Media eksplisit dari pengguna menjadi sumber track; semua pengaturan mixing lain
    # tetap dipertahankan bila sudah ada.
    audio_cfg = plan.get("audio_tracks")
    if not isinstance(audio_cfg, dict):
        audio_cfg = {}
        plan["audio_tracks"] = audio_cfg

    if vo_path and os.path.isfile(vo_path):
        voice_cfg = audio_cfg.get("voiceover")
        if not isinstance(voice_cfg, dict):
            voice_cfg = {}
            audio_cfg["voiceover"] = voice_cfg
        voice_cfg["source"] = os.path.abspath(vo_path)
        voice_cfg.setdefault("volume_db", -1.5)
        voice_cfg.setdefault("start", 0.0)

    if bgm_path and os.path.isfile(bgm_path):
        bgm_cfg = audio_cfg.get("bgm")
        if not isinstance(bgm_cfg, dict):
            bgm_cfg = {}
            audio_cfg["bgm"] = bgm_cfg
        bgm_cfg["source"] = os.path.abspath(bgm_path)
        bgm_cfg.setdefault("volume_db", -16.0)
        bgm_cfg.setdefault("offset", 0.0)
        bgm_cfg.setdefault("loop", True)
        bgm_cfg.setdefault("fade_in", 0.5)
        bgm_cfg.setdefault("fade_out", 1.0)

    if vo_path and os.path.isfile(vo_path) and bgm_path and os.path.isfile(bgm_path):
        audio_cfg.setdefault("auto_ducking", True)
        out_cfg.setdefault("dual_audio", True)

    overlays = plan.get("overlays", [])
    if isinstance(overlays, list):
        plan["overlays"] = [
            ov for ov in overlays
            if isinstance(ov, dict)
            and ov.get("src")
            and os.path.isfile(os.path.abspath(str(ov.get("src"))))
        ]

    texts = plan.get("texts", [])
    if isinstance(texts, list):
        valid_animations = {
            "cinematic_fade", "slide_up", "karaoke_word", "pop_punch",
            "clean_minimal", "header_hook", "chapter_card",
            "word_highlight", "bold_pop", "clean_box",
        }
        for item in texts:
            if not isinstance(item, dict):
                continue
            if not item.get("text") and item.get("content"):
                item["text"] = item.get("content")
            animation = str(item.get("animation") or "").strip().lower()
            if animation and animation not in valid_animations:
                item.pop("animation", None)
            # Font, ukuran, warna, posisi, dan animasi yang valid tetap pilihan kreatif.
    return plan

def run_self_healing_validation(plan_path: str, max_retries: int = 2,
                                json_events: bool = False,
                                on_event: Optional[Callable[[Dict[str, Any]], None]] = None) -> Tuple[bool, str]:
    """Menjalankan validasi build.py --validate dengan loop self-healing LLM jika ada kesalahan (in-process)."""
    from engine.build import validate_plan_file
    for attempt in range(max_retries + 1):
        is_ok, val_msg = validate_plan_file(plan_path)

        if is_ok:
            return True, "Preflight validation sukses 100%."

        err_out = val_msg.strip()
        emit_event("heal_retry", 85, f"Validasi gagal (percobaan {attempt + 1}/{max_retries + 1}): {err_out[:120]}...", json_events, on_event=on_event)

        if attempt == max_retries:
            return False, f"Gagal validasi setelah {max_retries} perbaikan otomatis: {err_out}"

        # Jalankan LLM Repair via router.py
        with open(plan_path, "r", encoding="utf-8") as f:
            broken_json_str = f.read()

        repair_prompt = f"""Kamu adalah asisten validator ContentStudio engine/build.py.
Rencana video (plan.json) berikut menghasilkan error validasi:
---
{err_out}
---
Berikut adalah isi plan.json yang bermasalah:
{broken_json_str}

Instruksi Perbaikan:
1. Perbaiki kesalahan teknis spesifik yang disebutkan, jangan mengubah keputusan kreatif yang tidak terkait error.
2. Pertahankan output.aspect dan output.resolution yang sudah dipilih dalam plan selama nilainya valid. Jika tidak valid, pertahankan rasio yang dimaksud plan dan sesuaikan hanya resolusi agar kompatibel; gunakan DNA hanya sebagai fallback ketika field plan tidak tersedia.
3. Seluruh path file harus sesuai dengan file asli yang benar-benar tersedia.
4. Jangan mengganti sumber media dengan file lain yang tidak cocok.
5. Keluarkan HANYA satu JSON objek lengkap yang telah diperbaiki tanpa kata pengantar atau markdown.
"""
        try:
            repaired_raw = route_call(task="json", prompt=repair_prompt)
            repaired_clean = clean_llm_json(repaired_raw)
            repaired_dict = json.loads(repaired_clean)
            with open(plan_path, "w", encoding="utf-8") as f:
                json.dump(repaired_dict, f, indent=2, ensure_ascii=False)
        except Exception as e:
            emit_event("heal_error", 85, f"Error saat perbaikan mandiri via LLM: {e}", json_events)

    return False, "Batas perbaikan terlampaui."

def create_plan_pipeline(req_dict: Dict[str, Any],
                         on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
                         json_events: bool = False) -> Dict[str, Any]:
    """Menyusun plan.json & contract.json secara in-process berbasis LLM + Guardrails + Self-Healing."""
    workspace = req_dict.get("workspace", "")
    project = req_dict.get("project", "")
    topic = req_dict.get("topic", "")
    media_paths = req_dict.get("media") or []
    vo_path = req_dict.get("vo")
    bgm_path = req_dict.get("bgm")
    target_duration = float(req_dict.get("duration", 45.0) or 45.0)

    # 1. INIT & BACA KONSTITUSI WORKSPACE
    emit_event("init", 5, f"Menginisialisasi workspace '{workspace}' untuk proyek '{project}'...", json_events, on_event=on_event)
    ws_dir = os.path.join(WORKSPACES_DIR, workspace)
    if not os.path.exists(ws_dir):
        msg = f"Workspace '{workspace}' tidak ditemukan di {ws_dir}"
        emit_event("failed", 0, msg, json_events, on_event=on_event)
        return {"status": "error", "message": msg}

    project_dir = os.path.join(ws_dir, "projects", project)
    os.makedirs(project_dir, exist_ok=True)

    # Baca DNA Workspace dan panduan kreatif; keduanya dapat di-override brief pengguna.
    skill_file = os.path.join(SKILLS_DIR, f"{workspace}-director", "SKILL.md")
    skill_dna_content = ""
    if os.path.exists(skill_file):
        with open(skill_file, "r", encoding="utf-8") as f:
            skill_dna_content = f.read()

    style_content = ""
    proj_file = os.path.join(ws_dir, "project.json")
    if os.path.exists(proj_file):
        try:
            with open(proj_file, "r", encoding="utf-8") as f:
                style_content = f.read()
        except Exception:
            pass

    # Gunakan kontrak yang sama untuk prompt LLM dan hard guardrail.
    try:
        production_dna = load_reference_dna(workspace) or {}
    except Exception:
        production_dna = {}
    requested_aspect = req_dict.get("aspect_ratio") or req_dict.get("ratio")
    dna_aspect = normalize_aspect_ratio(
        requested_aspect or production_dna.get("aspect_ratio"),
        "16:9",
    )
    requested_resolution = str(req_dict.get("resolution") or "").strip().lower()
    dna_resolution = (
        requested_resolution
        if resolution_matches_aspect(requested_resolution, dna_aspect)
        else str(production_dna.get("resolution") or resolution_for(dna_aspect, "1080p"))
    )

    # 2. INSPEKSI MEDIA
    emit_event("inspect", 15, f"Menginspeksi {len(media_paths)} file media sumber...", json_events, on_event=on_event)
    media_specs = []
    for p in media_paths:
        try:
            spec = probe_media_file(p)
            media_specs.append(spec)
        except Exception as e:
            emit_event("warn", 15, f"Gagal inspeksi media {p}: {e}", json_events, on_event=on_event)

    vo_transcript = ""
    if vo_path and os.path.exists(vo_path):
        emit_event("transcribe", 25, "Memproses transkripsi Voiceover via inspect.py (in-process)...", json_events, on_event=on_event)
        try:
            from engine.inspect import transcribe_audio
            tr_data = transcribe_audio(media_path=vo_path, out_dir=project_dir)
            vo_transcript = tr_data.get("text", "")
        except Exception as e:
            emit_event("warn", 25, f"Transkripsi audio dilewati: {e}", json_events, on_event=on_event)

    # 3. BACA KATALOG ASET LOKAL (ANTI HALUSINASI)
    emit_event("assets", 35, "Memuat katalog aset fisik dari assets/library.json...", json_events, on_event=on_event)
    available_assets = load_asset_library()
    asset_context = []
    for a in available_assets:
        asset_context.append({
            "id": a.get("id"),
            "name": a.get("name"),
            "type": a.get("type"),
            "path": a.get("path"),
            "tags": a.get("tags", []),
            "meta": a.get("meta", {})
        })

    # 4. SUSUN ARAHAN KREATIF YANG ADAPTIF UNTUK ROUTER LLM
    content_type = str(req_dict.get("content_type") or req_dict.get("format") or "video").strip()
    target_platform = str(req_dict.get("platform") or req_dict.get("target_platform") or "belum ditentukan").strip()
    audience = str(req_dict.get("audience") or "ikuti brief dan karakter Workspace").strip()
    creative_brief = str(req_dict.get("creative_direction") or req_dict.get("brief") or "").strip()
    research_context = str(req_dict.get("research_context") or req_dict.get("research") or "").strip()
    reference_context = str(req_dict.get("reference_analysis") or req_dict.get("references") or "").strip()

    prompt_builder = f"""Kamu adalah Creative Director dan Editor Produksi Content Studio.
Buat rencana produksi yang paling sesuai dengan brief, jenis konten, bahan nyata yang tersedia, serta hasil yang ingin dicapai. Jangan mengubah permintaan menjadi format lain tanpa alasan.

BRIEF
- Workspace: {workspace}
- Proyek: {project}
- Jenis output: {content_type}
- Ide/topik: {topic}
- Tujuan/kebutuhan kreatif: {creative_brief or "dikembangkan dari ide dan konteks proyek"}
- Platform tujuan: {target_platform}
- Audiens: {audience}
- Durasi target video: {target_duration} detik
- Rasio pilihan proyek: {dna_aspect}
- Resolusi pilihan proyek: {dna_resolution}

KONTEKS WORKSPACE DAN DNA KREATIF (PREFERENSI, BUKAN KUNCI)
{skill_dna_content[:3500] or "Belum ada skill DNA workspace tersimpan."}
{style_content[:1800] or "Belum ada metadata gaya tambahan pada project.json."}

RISET / FAKTA / REFERENSI
{research_context or "Belum ada ringkasan riset terlampir. Jangan mengarang fakta; tandai klaim yang perlu diverifikasi."}
{reference_context or "Belum ada analisis referensi terlampir."}

MEDIA LOKAL YANG BENAR-BENAR TERSEDIA
{json.dumps(media_specs, indent=2, ensure_ascii=False)}

ASET LOKAL TAMBAHAN
{json.dumps(asset_context, indent=2, ensure_ascii=False)}

AUDIO YANG DIPILIH
- Voiceover: {vo_path or "tidak dipilih"}
{f"- Transkrip VO: {vo_transcript}" if vo_transcript else ""}
- Musik/BGM: {bgm_path or "tidak dipilih"}

ARAH KREATIF
- Tentukan hook, struktur, pacing, shot length, framing, transisi, tipografi, warna, audio, dan CTA berdasarkan jenis konten, tujuan, audiens, platform, materi, dan referensi.
- Jangan memakai pola seragam. Tidak ada durasi shot, warna, font, animasi, framing, layout, CTA, atau preset visual yang wajib untuk semua konten.
- Variasikan ritme sesuai fungsi adegan. Gunakan jeda, perubahan tempo, atau transisi hanya ketika membantu narasi dan pengalaman menonton.
- DNA Workspace adalah preferensi kreatif yang dapat ditafsirkan dan disesuaikan. Instruksi terbaru pengguna mengalahkan preferensi DNA yang bertentangan.
- Bila memakai referensi, ambil teknik yang dapat dipelajari seperti struktur, ritme, framing, atau cara menyampaikan informasi; kembangkan topik, naskah, visual, dan ekspresi orisinal.
- Gunakan hanya path media yang benar-benar tersedia di daftar. Jangan menebak, mengganti, atau mengarang file sumber.
- Buat teks layar hanya bila memperjelas cerita atau membantu aksesibilitas. Pilih tipografi dan safe-zone sesuai komposisi serta platform; jangan memaksakan gaya tertentu.
- Pilih audio yang sesuai. Jaga kejelasan dialog/VO; jangan menambahkan track yang tidak tersedia atau tidak dibutuhkan.
- Rencana harus dapat diedit. Bila ada detail kreatif yang tidak diketahui, pilih opsi paling masuk akal dan jangan menyajikan asumsi sebagai fakta.

KONTRAK JSON UNTUK engine/build.py
Keluarkan satu objek JSON lengkap dengan:
- "output": resolution "{dna_resolution}", aspect "{dna_aspect}", fps sesuai kebutuhan proyek (30 bila tidak ada preferensi), quality "balanced", out_dir "{DEFAULT_OUT_BASE}/{workspace}/{project}", filename "output.mp4".
- "segments": daftar urut segmen memakai source path PERSIS dari daftar media lokal. Set start/end untuk video; set duration untuk gambar. Tentukan jumlah dan durasi berdasarkan cerita dan durasi target, bukan pembagian waktu seragam. Gunakan motion hanya bila membantu gambar statis. Framing/transisi bersifat opsional.
- "texts": overlay teks/subtitle yang memang diperlukan. Isi text, start/end, dan properti visual yang relevan. Jangan menetapkan font/warna/animasi generik secara otomatis.
- "audio_tracks": gunakan voiceover/BGM yang tersedia bila relevan. Pertahankan prioritas dialog atau suara asli bila itu bagian penting dari konten.
- "overlays" dan "visual_polish": isi hanya jika ada tujuan visual yang jelas; jika tidak diperlukan, boleh kosong atau dihilangkan.

FORMAT KELUARAN
Keluarkan hanya satu JSON object valid tanpa markdown atau penjelasan.
"""

    # 5. PEMANGGILAN ROUTER LLM (GROQ / GEMINI / OPENROUTER)
    emit_event("llm_call", 65, "Menghubungi AI Router untuk perumusan komposisi shot & subtitle...", json_events, on_event=on_event)
    try:
        raw_response = route_call(task="json", prompt=prompt_builder)
    except Exception as e:
        msg = f"AI gagal menyusun rencana produksi: {e}"
        emit_event("failed", 65, msg, json_events, on_event=on_event)
        return {"status": "error", "message": msg}

    # 6. PARSING & VALIDASI STRUKTUR
    emit_event("guardrail", 75, "Memeriksa struktur teknis tanpa mengubah pilihan kreatif...", json_events, on_event=on_event)
    cleaned_json = clean_llm_json(raw_response)
    try:
        raw_plan_dict = json.loads(cleaned_json)
    except Exception as e:
        msg = f"Respons AI bukan JSON plan yang valid: {e}"
        emit_event("failed", 75, msg, json_events, on_event=on_event)
        return {"status": "error", "message": msg}
    if not isinstance(raw_plan_dict, dict) or not raw_plan_dict:
        msg = "AI tidak mengembalikan rencana produksi yang dapat digunakan."
        emit_event("failed", 75, msg, json_events, on_event=on_event)
        return {"status": "error", "message": msg}

    try:
        guarded_plan = apply_hard_guardrails(
            plan=raw_plan_dict,
            workspace=workspace,
            project=project,
            media_specs=media_specs,
            target_duration=target_duration,
            vo_path=vo_path,
            bgm_path=bgm_path
        )
    except (TypeError, ValueError, OSError) as e:
        msg = f"Kontrak media/produksi tidak valid: {e}"
        emit_event("failed", 75, msg, json_events, on_event=on_event)
        return {"status": "error", "message": msg}

    plan_file_path = os.path.join(project_dir, "plan.json")
    with open(plan_file_path, "w", encoding="utf-8") as f:
        json.dump(guarded_plan, f, indent=2, ensure_ascii=False)

    # 7. SELF-HEALING VALIDATION LOOP
    emit_event("validation", 85, "Memvalidasi plan.json terhadap engine/build.py (Self-Healing Loop)...", json_events, on_event=on_event)
    is_valid, val_msg = run_self_healing_validation(plan_file_path, max_retries=2, json_events=json_events, on_event=on_event)
    if not is_valid:
        msg = f"Validasi gagal: {val_msg}"
        emit_event("failed", 85, msg, json_events, on_event=on_event)
        return {"status": "error", "message": msg}

    # 8. BUAT RINGKASAN KONTRAK (CONTRACT.JSON)
    emit_event("contract", 95, "Menyimpan ringkasan kontrak proyek (contract.json)...", json_events, on_event=on_event)
    with open(plan_file_path, "r", encoding="utf-8") as f:
        final_plan = json.load(f)

    contract = {
        "project": project,
        "workspace": workspace,
        "topic": topic,
        "target_resolution": final_plan.get("output", {}).get("resolution", "1080p"),
        "aspect": final_plan.get("output", {}).get("aspect", dna_aspect),
        "total_segments": len(final_plan.get("segments", [])),
        "target_duration": target_duration,
        "segments_summary": [
            {
                "index": i + 1,
                "source": os.path.basename(s.get("source", "")),
                "duration": s.get("duration") or round(float(s.get("end", 0)) - float(s.get("start", 0)), 2),
                "framing": s.get("framing"),
                "motion": s.get("motion", "none")
            }
            for i, s in enumerate(final_plan.get("segments", []))
        ],
        "texts_count": len(final_plan.get("texts", [])),
        "status": "ready_for_render"
    }
    contract_file_path = os.path.join(project_dir, "contract.json")
    with open(contract_file_path, "w", encoding="utf-8") as f:
        json.dump(contract, f, indent=2, ensure_ascii=False)

    emit_event("finalize", 100, f"Rencana selesai! Siap dirender di: {plan_file_path}", json_events, on_event=on_event)
    return {
        "status": "ok",
        "plan_path": plan_file_path,
        "contract_path": contract_file_path,
        "plan": final_plan,
        "contract": contract
    }

def cmd_plan(args) -> int:
    """Menyusun plan.json secara otonom dari input media dan instruksi ide konten (CLI wrapper)."""
    res = create_plan_pipeline(
        req_dict=vars(args),
        on_event=None,
        json_events=getattr(args, "json_events", False)
    )
    if res.get("status") == "ok":
        project_dir = os.path.dirname(res["plan_path"])
        print(f"\n[✓] SUKSES: plan.json dan contract.json tersimpan di {project_dir}")
        return 0
    else:
        print(f"[!] Error: {res.get('message')}", file=sys.stderr)
        return 1

# ==============================================================================
# SUBCOMMAND 3: RENDER (ORCHESTRATOR EKSEKUSI IN-PROCESS)
# ==============================================================================
def cmd_render(args, on_event: Optional[Callable[[Dict[str, Any]], None]] = None) -> int:
    """Mengeksekusi render pipeline secara in-process dan mengalirkan event progres."""
    json_events = getattr(args, "json_events", False)
    plan_path = os.path.abspath(args.plan)

    if not os.path.exists(plan_path):
        print(f"[!] File plan tidak ditemukan: {plan_path}", file=sys.stderr)
        return 1

    emit_event("start_render", 5, f"Memulai build pipeline untuk {os.path.basename(plan_path)}...", json_events, on_event=on_event)

    def _progress_adapter(stage: str, pct: int, msg: str):
        emit_event(stage, pct, msg, json_events=json_events, on_event=on_event)

    try:
        from engine.build import render_pipeline
        final_video = render_pipeline(
            plan_source=plan_path,
            is_preview=getattr(args, "preview", False),
            on_progress=_progress_adapter
        )
        emit_event("done", 100, f"Proses render selesai dengan sempurna 100%. Output: {final_video}", json_events, on_event=on_event)
        if final_video and not json_events:
            print(f"\n[OUTPUT_VIDEO] {final_video}")
        return 0
    except Exception as e:
        emit_event("failed", 0, f"Rendering gagal: {e}", json_events, on_event=on_event)
        return 1

# ==============================================================================
# MAIN CLI ENTRYPOINT
# ==============================================================================
def main():
    parser = argparse.ArgumentParser(
        description="ContentStudio Autonomous Director Engine (Sprint G)",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    subparsers = parser.add_subparsers(dest="subcommand", help="Subcommand")

    # 1. workspaces
    p_ws = subparsers.add_parser("workspaces", help="Daftar workspace dan status Skill DNA")
    p_ws.add_argument("--json", action="store_true", help="Keluarkan output JSON murni")

    # 2. plan
    p_plan = subparsers.add_parser("plan", help="Susun rencana video 1080p secara mandiri berbasis AI")
    p_plan.add_argument("--workspace", required=True, help="Nama workspace target (misal: my_channel)")
    p_plan.add_argument("--project", required=True, help="Nama proyek baru")
    p_plan.add_argument("--topic", required=True, help="Judul atau ide konten video")
    p_plan.add_argument("--media", nargs="+", required=True, help="Daftar file media sumber (video/gambar)")
    p_plan.add_argument("--vo", default=None, help="File audio voiceover (opsional)")
    p_plan.add_argument("--bgm", default=None, help="File audio BGM (opsional)")
    p_plan.add_argument("--duration", type=float, default=45.0, help="Target total durasi video (default: 45s)")
    p_plan.add_argument("--json-events", action="store_true", help="Keluarkan streaming JSON event ke stdout")

    # 3. render
    p_rnd = subparsers.add_parser("render", help="Eksekusi build.py dengan event streaming")
    p_rnd.add_argument("plan", help="Path ke file plan.json")
    p_rnd.add_argument("--preview", action="store_true", help="Render mode cepat 360p")
    p_rnd.add_argument("--json-events", action="store_true", help="Keluarkan streaming JSON event ke stdout")

    args = parser.parse_args()
    if not args.subcommand:
        parser.print_help()
        sys.exit(1)

    if args.subcommand == "workspaces":
        sys.exit(cmd_workspaces(args))
    elif args.subcommand == "plan":
        sys.exit(cmd_plan(args))
    elif args.subcommand == "render":
        sys.exit(cmd_render(args))

if __name__ == "__main__":
    main()
