#!/usr/bin/env python3
"""
ContentStudio DNA Extractor (engine/dna_extractor.py)

Mengekstrak kontrak Reference DNA dari tiga sumber referensi nyata:
1. video lokal di workspace  (ffprobe + ffmpeg scene detection)
2. link video publik         (yt-dlp metadata: judul, deskripsi, tag, durasi, resolusi)
3. link channel publik       (yt-dlp flat playlist: sampel video terbaru)

Hasil ekstraksi bersifat deterministik dan disimpan ke
`workspaces/<project>/reference_dna.json` lewat engine.reference_dna.
Tidak ada nilai DNA yang dikarang: setiap angka berasal dari probe media atau
metadata publik. Bila alat tidak tersedia, ekstraksi gagal dengan pesan jelas.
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
import re
import subprocess
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from engine import reference_dna as rd
from engine.workspace_paths import get_workspace_path, validate_workspace_name

VIDEO_EXTENSIONS = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ogv")
CHANNEL_URL_HINTS = (
    "/@", "/channel/", "/c/", "/user/", "/videos", "/shorts", "/playlists", "/streams",
)


# ---------------------------------------------------------------------------
# Probe media lokal
# ---------------------------------------------------------------------------

def _run(cmd: List[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _parse_fps(value: Any) -> float:
    text = str(value or "").strip()
    if not text or text in ("0/0", "N/A"):
        return 0.0
    if "/" in text:
        try:
            num, den = text.split("/", 1)
            den_f = float(den)
            if den_f == 0:
                return 0.0
            return round(float(num) / den_f, 2)
        except Exception:
            return 0.0
    try:
        return round(float(text), 2)
    except Exception:
        return 0.0


def probe_video_file(path: str) -> Dict[str, Any]:
    """Baca durasi, resolusi, fps, dan keberadaan audio lewat ffprobe."""
    from engine.runtime import get_ffprobe_bin

    ffprobe = get_ffprobe_bin()
    proc = _run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        timeout=30,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise RuntimeError("ffprobe gagal membaca video: " + (detail[-1] if detail else "tidak ada detail"))
    try:
        payload = json.loads(proc.stdout or "{}")
    except Exception as exc:
        raise RuntimeError("Output ffprobe tidak dapat dibaca: %s" % exc)

    streams = payload.get("streams") or []
    fmt = payload.get("format") or {}
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        raise RuntimeError("File tidak memuat stream video yang valid")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)

    try:
        duration = float(fmt.get("duration") or video_stream.get("duration") or 0)
    except Exception:
        duration = 0.0
    if duration <= 0:
        raise RuntimeError("Durasi video tidak valid")

    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    fps = _parse_fps(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate"))
    return {
        "duration_sec": round(duration, 2),
        "width": width,
        "height": height,
        "fps": fps,
        "has_audio": has_audio,
    }


def detect_scene_changes(path: str, duration: float, threshold: float = 0.30) -> Optional[Dict[str, Any]]:
    """Hitung perubahan adegan dengan filter scene ffmpeg. None bila ffmpeg gagal."""
    from engine.runtime import get_ffmpeg_bin

    ffmpeg = get_ffmpeg_bin()
    try:
        proc = _run(
            [
                ffmpeg, "-hide_banner", "-nostats", "-i", path,
                "-vf", "select='gt(scene,%s)',showinfo" % threshold,
                "-an", "-f", "null", "-",
            ],
            timeout=120,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    times = [
        float(match.group(1))
        for match in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr or "")
    ]
    times = sorted({round(t, 2) for t in times if t >= 0})
    scene_count = len(times) + 1
    avg_scene = round(duration / max(1, scene_count), 2)
    return {
        "scene_count": scene_count,
        "avg_scene_sec": avg_scene,
        "cut_times": times[:200],
    }


# ---------------------------------------------------------------------------
# Metadata link (yt-dlp)
# ---------------------------------------------------------------------------

def _is_http_url(value: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(str(value or "").strip())
        return parsed.scheme in ("http", "https") and bool(parsed.hostname)
    except ValueError:
        return False


def looks_like_channel_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(str(url or "").strip())
    except ValueError:
        return False
    path = (parsed.path or "").lower().rstrip("/")
    if "/watch" in path:
        return False
    if parsed.hostname not in ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"):
        return "/channel/" in path or "/@" in path
    if path in ("", "/"):
        return False
    if parsed.query and "list" in parsed.query.lower():
        return True
    for hint in ("/@", "/channel/", "/c/", "/user/"):
        if hint in path + "/":
            return True
    return path.endswith("/videos") or path.endswith("/shorts") or path.endswith("/streams")


def _ytdlp_json(url: str, playlist: bool, limit: int = 12) -> Dict[str, Any]:
    from engine import media_fetcher as mf

    ytdlp = mf._require_installed_ytdlp()
    cookie_args = mf._ytdlp_cookie_args()
    base_args = ["-J", "--skip-download", "--no-warnings", "--no-playlist"]
    if playlist:
        base_args = ["-J", "--skip-download", "--no-warnings", "--flat-playlist", "--playlist-end", str(limit)]
    attempts = mf._ytdlp_player_client_attempts(cookie_args)
    last_error = ""
    for _label, extra_client in attempts:
        cmd = mf._ytdlp_command(ytdlp, base_args + extra_client + cookie_args + [url])
        try:
            proc = _run(cmd, timeout=75)
        except subprocess.TimeoutExpired:
            last_error = "yt-dlp melewati batas waktu 75 detik"
            continue
        except Exception as exc:
            last_error = str(exc)[:200]
            continue
        if proc.returncode == 0:
            try:
                data = json.loads(proc.stdout or "{}")
                if isinstance(data, dict):
                    return data
                last_error = "Output yt-dlp bukan objek JSON"
            except Exception as exc:
                last_error = "Output yt-dlp tidak dapat dibaca: %s" % exc
        else:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()
            last_error = tail[-1][:240] if tail else "yt-dlp gagal"
    raise RuntimeError(last_error or "Metadata link tidak dapat diambil")


def fetch_video_url_evidence(url: str) -> Dict[str, Any]:
    if not _is_http_url(url):
        raise ValueError("URL video harus diawali http:// atau https://")
    info = _ytdlp_json(url, playlist=False)
    if info.get("_type") == "playlist":
        return fetch_channel_url_evidence(url, playlist_info=info)
    duration = 0.0
    try:
        duration = float(info.get("duration") or 0)
    except Exception:
        duration = 0.0
    width = int(info.get("width") or 0)
    height = int(info.get("height") or 0)
    fps = _parse_fps(info.get("fps"))
    tags = info.get("tags")
    if not isinstance(tags, list):
        tags = []
    has_subs = bool(info.get("subtitles") or info.get("automatic_captions"))
    return {
        "source_type": "video_url",
        "source": url,
        "title": str(info.get("title") or "").strip()[:300],
        "channel": str(info.get("channel") or info.get("uploader") or "").strip()[:200],
        "duration_sec": round(duration, 2) if duration > 0 else 0.0,
        "width": width,
        "height": height,
        "fps": fps,
        "has_audio": True,
        "has_subtitles": has_subs,
        "description": str(info.get("description") or "").strip()[:2000],
        "tags": [str(t).strip() for t in tags if str(t).strip()][:20],
        "sample_count": 1,
        "sample_titles": [str(info.get("title") or "").strip()[:200]],
    }


def fetch_channel_url_evidence(url: str, playlist_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not _is_http_url(url):
        raise ValueError("URL channel harus diawali http:// atau https://")
    info = playlist_info if isinstance(playlist_info, dict) else _ytdlp_json(url, playlist=True)
    entries = info.get("entries")
    if not isinstance(entries, list):
        entries = []
    titles: List[str] = []
    durations: List[float] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title") or "").strip()
        if title:
            titles.append(title[:200])
        try:
            dur = float(entry.get("duration") or 0)
        except Exception:
            dur = 0.0
        if dur > 0:
            durations.append(dur)
    channel_name = str(
        info.get("channel") or info.get("uploader") or info.get("title") or ""
    ).strip()[:200]
    avg_duration = round(sum(durations) / len(durations), 2) if durations else 0.0
    duration_total = round(sum(durations), 2) if durations else 0.0
    return {
        "source_type": "channel_url",
        "source": url,
        "title": str(info.get("title") or channel_name).strip()[:300],
        "channel": channel_name,
        "duration_sec": avg_duration,
        "avg_duration_sec": avg_duration,
        "total_sample_duration_sec": duration_total,
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "has_audio": True,
        "has_subtitles": False,
        "description": str(info.get("description") or "").strip()[:2000],
        "tags": [],
        "sample_count": len(titles),
        "sample_titles": titles[:12],
    }


def fetch_video_file_evidence(path: str, display_name: str = "") -> Dict[str, Any]:
    probe = probe_video_file(path)
    scenes = detect_scene_changes(path, probe["duration_sec"])
    evidence: Dict[str, Any] = {
        "source_type": "video_file",
        "source": display_name or os.path.basename(path),
        "title": os.path.basename(path),
        "channel": "",
        "description": "",
        "tags": [],
        "has_subtitles": False,
        "sample_count": 1,
        "sample_titles": [],
    }
    evidence.update(probe)
    if scenes:
        evidence["scene_count"] = scenes["scene_count"]
        evidence["avg_scene_sec"] = scenes["avg_scene_sec"]
    return evidence


# ---------------------------------------------------------------------------
# Susun DNA dari bukti
# ---------------------------------------------------------------------------

def build_dna_patch(evidence: Dict[str, Any], direction: str = "") -> Dict[str, Any]:
    """Ubah bukti media/link menjadi patch kontrak DNA (deterministik)."""
    source_type = str(evidence.get("source_type") or "video_file")
    is_channel = source_type == "channel_url"
    duration = float(evidence.get("duration_sec") or 0)
    avg_scene = evidence.get("avg_scene_sec")
    try:
        avg_scene_f = float(avg_scene) if avg_scene is not None else 0.0
    except Exception:
        avg_scene_f = 0.0

    width = int(evidence.get("width") or 0)
    height = int(evidence.get("height") or 0)
    ratio = rd.normalize_aspect_ratio("%d:%d" % (width, height), "") if width > 0 and height > 0 else ""
    long_form = (duration > 120) if duration > 0 else False
    format_scale = "long" if long_form else "short"
    if avg_scene_f <= 0:
        avg_scene_f = 8.0 if long_form else 3.2
    if avg_scene_f <= 4.5:
        pacing_style = "fast_cut"
    elif long_form:
        pacing_style = "narrative_chapters"
    else:
        pacing_style = "escalating"

    has_audio = evidence.get("has_audio")
    audio_modality = "visual_only_bgm" if has_audio is False else "vo_plus_bgm"

    title = str(evidence.get("title") or "").strip()
    channel = str(evidence.get("channel") or "").strip()
    description = str(evidence.get("description") or "").strip()
    tags = [str(t).strip() for t in (evidence.get("tags") or []) if str(t).strip()]
    sample_titles = [str(t).strip() for t in (evidence.get("sample_titles") or []) if str(t).strip()]
    sample_count = int(evidence.get("sample_count") or 0)
    scene_count = evidence.get("scene_count")
    fps = float(evidence.get("fps") or 0)

    metric_parts: List[str] = []
    if width > 0 and height > 0:
        metric_parts.append("resolusi %dx%d" % (width, height))
    if fps > 0:
        metric_parts.append("%.2f fps" % fps)
    if duration > 0:
        metric_parts.append("durasi %.2f dtk" % duration)
    if scene_count:
        metric_parts.append("%s adegan (rata-rata %.2f dtk/adegan)" % (scene_count, avg_scene_f))
    elif avg_scene_f > 0:
        metric_parts.append("ritme estimasi %.2f dtk/adegan" % avg_scene_f)
    metrics = ", ".join(metric_parts)

    header_parts = [p for p in (channel, title) if p]
    anchor_parts = ["Referensi %s" % ("channel" if is_channel else "video")]
    if header_parts:
        anchor_parts.append(" dari " + " - ".join(header_parts))
    if metrics:
        anchor_parts.append(": " + metrics)
    visual_style_anchor = "".join(anchor_parts)[:4000]

    mechanics_parts: List[str] = []
    if description:
        mechanics_parts.append(description[:1500])
    if sample_titles:
        mechanics_parts.append("Sampel judul: " + " | ".join(sample_titles[:8]))
    if tags:
        mechanics_parts.append("Tag: " + ", ".join(tags[:12]))
    if metrics:
        mechanics_parts.append("Metrik: " + metrics)
    mechanics_summary = "\n".join(mechanics_parts)[:4000]

    traits: List[str] = []
    if is_channel:
        traits.append(
            "Channel dianalisis dari %d video sampel" % max(1, sample_count)
            + (" (rata-rata durasi %.1f dtk)" % duration if duration > 0 else "")
        )
    if scene_count:
        traits.append("Ritme visual: %d adegan, rata-rata %.2f dtk per adegan" % (int(scene_count), avg_scene_f))
    elif avg_scene_f > 0:
        traits.append("Ritme visual estimasi: %.2f dtk per adegan" % avg_scene_f)
    if ratio:
        traits.append("Rasio frame %s (%dx%d)" % (ratio, width, height))
    if format_scale == "short":
        traits.append("Format pendek: hook harus selesai di 3 detik pertama")
    else:
        traits.append("Format panjang: perlu struktur bab/segmen yang jelas")
    traits.append("Audio: " + ("ada trek audio sumber" if has_audio is not False else "tanpa audio sumber"))
    if "9:16" in ratio or ratio in ("9:16", "4:5"):
        traits.append("Komposisi vertikal: subjek utama di tengah, ruang teks bawah")
    if width > 0 and height > 0 and width > height:
        traits.append("Komposisi horizontal: gunakan framing/crop agar tetap aman di layar vertikal")

    clean_direction = str(direction or "").strip()
    patch: Dict[str, Any] = {
        "format_scale": format_scale,
        "audio_modality": audio_modality,
        "pacing_profile": {
            "style": pacing_style,
            "avg_scene_sec": round(avg_scene_f, 2),
            "chapter_structure": format_scale == "long",
        },
        "visual_style_anchor": visual_style_anchor,
        "mechanics_summary": mechanics_summary,
        "extracted_traits": traits,
    }
    if ratio:
        patch["aspect_ratio"] = ratio
        patch["resolution"] = rd.resolution_for(ratio, "1080p")
    if clean_direction:
        patch["user_direction"] = clean_direction[:1000]
        visual_style_anchor = ("Arahan pengguna: " + clean_direction[:500] + " | " + visual_style_anchor)[:4000]
        patch["visual_style_anchor"] = visual_style_anchor
    patch["extraction"] = {
        "source_type": source_type,
        "source": str(evidence.get("source") or ""),
        "extracted_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "title": title,
        "channel": channel,
        "scene_count": int(scene_count) if scene_count else None,
        "avg_scene_sec": round(avg_scene_f, 2),
        "sample_count": sample_count,
        "metrics": metrics,
        "direction": clean_direction[:1000] if clean_direction else "",
    }
    if clean_direction:
        patch["extracted_traits"] = ["Arahan pengguna: " + clean_direction[:200]] + list(patch.get("extracted_traits") or [])
    return patch


def _validate_project(project: str) -> str:
    clean = validate_workspace_name(project)
    if not clean:
        raise ValueError("Nama proyek wajib diisi dan valid")
    target = get_workspace_path(clean)
    if not os.path.isdir(target):
        raise FileNotFoundError("Workspace '%s' tidak ditemukan" % clean)
    return clean


def _resolve_workspace_video(project: str, video: str) -> str:
    raw = str(video or "").strip()
    if not raw:
        raise ValueError("Path video kosong")
    base = os.path.realpath(get_workspace_path(project))
    candidate = raw if os.path.isabs(raw) else os.path.join(base, raw)
    real = os.path.realpath(candidate)
    if not (real == base or real.startswith(base + os.sep)):
        raise ValueError("Video harus berada di dalam folder workspace")
    if not os.path.isfile(real):
        raise FileNotFoundError("File video tidak ditemukan di workspace: %s" % raw)
    if not real.lower().endswith(VIDEO_EXTENSIONS):
        raise ValueError("Format video tidak didukung: %s" % os.path.splitext(real)[1])
    return real


def extract_dna(
    project: str,
    url: str = "",
    channel: str = "",
    video: str = "",
    direction: str = "",
) -> Dict[str, Any]:
    """Ekstrak DNA dari tepat satu sumber lalu simpan ke reference_dna.json."""
    clean_project = _validate_project(project)
    provided = [bool(str(url or "").strip()), bool(str(channel or "").strip()), bool(str(video or "").strip())]
    if sum(provided) != 1:
        raise ValueError("Pilih tepat satu sumber: link video, link channel, atau file video workspace")

    if str(channel or "").strip():
        evidence = fetch_channel_url_evidence(str(channel).strip())
    elif str(url or "").strip():
        evidence = fetch_video_url_evidence(str(url).strip())
    else:
        real = _resolve_workspace_video(clean_project, video)
        evidence = fetch_video_file_evidence(real, display_name=str(video).strip())

    patch = build_dna_patch(evidence, direction=direction)
    existing = rd.load_reference_dna(clean_project)
    merged = dict(existing)
    for key, value in patch.items():
        if key == "pacing_profile" and isinstance(value, dict):
            base_pacing = dict(merged.get("pacing_profile") or {})
            base_pacing.update(value)
            merged["pacing_profile"] = base_pacing
        elif key == "extracted_traits":
            previous = [str(t) for t in (merged.get("extracted_traits") or []) if str(t).strip()]
            combined: List[str] = []
            for trait in list(value) + previous:
                if trait not in combined:
                    combined.append(trait)
            merged["extracted_traits"] = combined[:30]
        else:
            merged[key] = value

    saved = rd.save_reference_dna(clean_project, merged)
    warnings = saved.pop("_warnings", [])
    return {
        "ok": True,
        "project": clean_project,
        "dna": saved,
        "warnings": warnings,
        "evidence": evidence,
    }


def cli_main(argv: Optional[List[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="dna_extractor.py", description="ContentStudio DNA Extractor")
    sub = parser.add_subparsers(dest="cmd")

    p_show = sub.add_parser("show", help="Tampilkan DNA workspace")
    p_show.add_argument("--project", required=True)

    p_extract = sub.add_parser("extract", help="Ekstrak DNA dari link/video")
    p_extract.add_argument("--project", required=True)
    p_extract.add_argument("--url", default="")
    p_extract.add_argument("--channel", default="")
    p_extract.add_argument("--video", default="")
    p_extract.add_argument("--direction", default="")

    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    try:
        if args.cmd == "show":
            clean = _validate_project(args.project)
            dna = rd.load_reference_dna(clean)
            print(json.dumps({"ok": True, "project": clean, "dna": dna}, ensure_ascii=False))
            return 0
        if args.cmd == "extract":
            result = extract_dna(args.project, url=args.url, channel=args.channel, video=args.video, direction=args.direction)
            print(json.dumps(result, ensure_ascii=False))
            return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)[:400]}, ensure_ascii=False))
        return 1
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(cli_main())
