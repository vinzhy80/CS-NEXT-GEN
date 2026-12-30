#!/usr/bin/env python3
"""
ContentStudio Smart Task-Based Auto Router (V3.7)

Klasifikasi deterministik tanpa panggilan LLM tambahan. Hasil klasifikasi
memuat batasan keras (hard locks) yang wajib dipatuhi pemilih rute:

- multimodal_visual : HANYA model dengan capabilities.multimodal == true
- pipeline_execution: WAJIB capabilities.tools == true atau CLI agent

Auto Router hanya boleh memilih model yang ditandai gratis secara eksplisit.
Groq/Cerebras/custom tetap tersedia untuk pemilihan manual karena tier billing
akun tidak dapat diverifikasi melalui katalog model API.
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


import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple


VISUAL_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic",
                     ".mp4", ".mov", ".mkv", ".webm", ".avi")

AUTO_ROUTER_EXCLUDED_PROVIDERS = {"horde", "kilo"}

TASK_LABELS = {
    "multimodal_visual": "Visual Multimodal",
    "deep_creative": "Kreatif Mendalam",
    "pipeline_execution": "Eksekusi Produksi",
    "complex_agent": "Agen Kompleks",
    "fast_chat": "Chat Cepat",
}

# Prioritas per profil (provider, model-preference). Model kosong = pilih model
# pertama yang memenuhi kapabilitas.
#
# Aturan biaya:
# - Auto Router hanya memakai model Free Tier yang terverifikasi.
# - Provider BYOK dengan status billing akun yang tidak diketahui tidak dipilih
#   otomatis; pengguna tetap dapat memilihnya secara eksplisit.
# Urutan: direct gratis terkonfigurasi -> no-auth publik (kilo, horde) ->
# local opsional (ollama) -> manual (custom). Provider trial/berbayar tidak
# pernah dipilih otomatis karena modelnya tidak bertanda free.
TASK_PRIORITIES: Dict[str, List[Dict[str, Any]]] = {
    "multimodal_visual": [
        {"provider": "gemini", "models": []},
        {"provider": "openrouter", "models": []},
        {"provider": "groq", "models": []},
        {"provider": "kilo", "models": []},
        {"provider": "horde", "models": []},
        {"provider": "ollama", "models": []},
        {"provider": "custom", "models": []},
    ],
    "deep_creative": [
        {"provider": "gemini", "models": []},
        {"provider": "groq", "models": []},
        {"provider": "cerebras", "models": []},
        {"provider": "openrouter", "models": []},
        {"provider": "kilo", "models": []},
        {"provider": "horde", "models": []},
        {"provider": "ollama", "models": []},
        {"provider": "custom", "models": []},
    ],
    "pipeline_execution": [
        {"provider": "gemini", "models": []},
        {"provider": "groq", "models": []},
        {"provider": "cerebras", "models": []},
        {"provider": "openrouter", "models": []},
        {"provider": "kilo", "models": []},
        {"provider": "horde", "models": []},
        {"provider": "ollama", "models": []},
        {"provider": "custom", "models": []},
    ],
    "complex_agent": [
        {"provider": "gemini", "models": []},
        {"provider": "groq", "models": []},
        {"provider": "cerebras", "models": []},
        {"provider": "openrouter", "models": []},
        {"provider": "kilo", "models": []},
        {"provider": "horde", "models": []},
        {"provider": "ollama", "models": []},
        {"provider": "custom", "models": []},
    ],
    "fast_chat": [
        {"provider": "groq", "models": []},
        {"provider": "cerebras", "models": []},
        {"provider": "gemini", "models": []},
        {"provider": "openrouter", "models": []},
        {"provider": "kilo", "models": []},
        {"provider": "horde", "models": []},
        {"provider": "ollama", "models": []},
        {"provider": "custom", "models": []},
    ],
}

VISUAL_HINTS = (
    "screenshot", "tangkapan layar", "bedah visual", "analisis visual", "apa isi gambar",
    "deskripsikan gambar", "gambar ini", "foto ini", "video ini", "footage", "contact sheet",
    "analisis gambar", "bedah gambar", "bedah foto", "warna di gambar",
)
PIPELINE_HINTS = (
    "buat proyek", "bikin proyek", "buat workspace", "bikin workspace", "buat video", "bikin video", "produksi video",
    "susun plan", "plan.json", "resolve-assets", "render", "generate-media",
    "reference dna", "reference_dna", "save-reference-dna", "split-scenes",
    "voice generate", "set-bgm", "publish", "studio_cli", "run_studio_cli",
    "5 worker", "lima worker", "render final", "unduh footage", "download footage",
    "download media", "impor media", "import media", "assign media",
    "eksekusi produksi", "lanjutkan render", "project create", "media assign",
)
DEEP_HINTS = (
    "riset", "research", "ide viral", "kurasi ide", "naskah mendalam", "struktur bab",
    "long-form", "video panjang", "hook", "angle", "anti-monoton", "brainstorm",
    "konsep kreatif", "analisis kompetitor", "pacing", "storyline", "narasi",
    "caption", "postingan", "konten sosial", "media sosial", "artikel", "carousel",
    "skrip", "script", "copywriting", "judul", "deskripsi", "hashtag", "thumbnail",
    "ide konten", "rencana konten", "konsep konten", "shorts", "reels", "tiktok",
    "campaign", "kalender konten", "storyboard", "storytelling", "video pendek",
    "ide video", "konsep video", "brainstorm video", "buat konten", "bikin konten", "buat postingan", "buat gambar", "bikin gambar",
    "buat caption", "buat naskah", "naskah video", "konten instagram", "konten youtube",
)
COMPLEX_HINTS = (
    "debug", "traceback", "error", "exception", "refactor", "ubah banyak file", "orkestrasi",
    "perbaiki bug", "compile", "build gagal", "perbaiki sistem", "ubah sistem", "implementasi sistem", "arsitektur", "migrasi",
    "audit kode", "pull request", "optimasi", "root cause",
)
FAST_HINTS = (
    "halo", "hai", "hi", "terima kasih", "makasih", "apa kabar", "singkat", "cepat",
    "ringkas", "variasi keyword", "sinonim", "berapa", "ya", "tidak", "oke",
)
# Pertanyaan tentang kemampuan/fitur dijawab langsung tanpa memanggil tool.
QUESTION_STARTS = (
    "apakah", "bisa", "bisakah", "apa ", "bagaimana", "gimana", "kenapa",
    "mengapa", "berapa", "kapan", "dimana", "di mana", "siapa", "can ",
    "could ", "do you", "does ", "is ", "are ", "how ", "what ", "why ",
    "when ", "where ",
)
META_QUESTION_HINTS = (
    "mendukung", "didukung", "support", "tersedia", "bisa produksi",
    "bisa buat", "bisa bikin", "apakah bisa", "apakah kamu bisa", "fitur",
    "kemampuan",
)
# Kata kemampuan yang berdiri sendiri, mis. "buat video panjang bisa?".
CAPABILITY_WORD_RE = re.compile(
    r"\b(bisa|bisakah|mampu|mampukah|dapat|dapatkah|boleh|sanggup|support|mendukung)\b"
)
ACTION_REQUEST_HINTS = (
    "buatkan", "bikinin", "kerjakan", "jalankan", "render sekarang", "susun",
    "tuliskan", "carikan", "cari ", "unduh", "download", "simpan", "transfer",
    "hapus", "mulai ", "eksekusi", "lanjutkan",
)


def _has_visual_attachment(attachments: Optional[List[str]]) -> bool:
    for path in attachments or []:
        if str(path).lower().endswith(VISUAL_EXTENSIONS):
            return True
    return False


def _count_hits(text: str, hints: tuple) -> int:
    hits = 0
    for hint in hints:
        if hint in text:
            hits += 1
    return hits


def classify_task(prompt: str, attachments: Optional[List[str]] = None,
                  project_context: Optional[Dict[str, Any]] = None,
                  requires_tools: Optional[bool] = None) -> Dict[str, Any]:
    """Klasifikasi zero-latency menjadi salah satu dari 5 profil tugas.

    requires_tools=True memaksa profil tugas yang membutuhkan tool calling
    (misalnya durable agent run), tanpa mengubah klasifikasi teks biasa.
    """
    text = (prompt or "").lower()
    attachments = attachments or []
    project_context = project_context or {}
    signals: List[str] = []

    visual_attachment = _has_visual_attachment(attachments)
    visual_hits = _count_hits(text, VISUAL_HINTS)
    pipeline_hits = _count_hits(text, PIPELINE_HINTS)
    deep_hits = _count_hits(text, DEEP_HINTS)
    complex_hits = _count_hits(text, COMPLEX_HINTS)
    fast_hits = _count_hits(text, FAST_HINTS)

    if visual_attachment:
        signals.append("attachment_visual")
    if visual_hits:
        signals.append(f"visual_hints={visual_hits}")
    if pipeline_hits:
        signals.append(f"pipeline_hints={pipeline_hits}")
    if deep_hits:
        signals.append(f"deep_hints={deep_hits}")
    if complex_hits:
        signals.append(f"complex_hints={complex_hits}")
    if fast_hits:
        signals.append(f"fast_hints={fast_hits}")

    stripped = text.strip()
    question_like = stripped.endswith("?") or any(stripped.startswith(word) for word in QUESTION_STARTS)
    action_request = any(hint in text for hint in ACTION_REQUEST_HINTS)
    meta_question = (
        question_like
        and (any(hint in text for hint in META_QUESTION_HINTS)
             or CAPABILITY_WORD_RE.search(text) is not None)
        and not action_request
    )
    if meta_question:
        signals.append("meta_question")

    task_type = "fast_chat"
    if visual_attachment or visual_hits >= 1:
        task_type = "multimodal_visual"
    elif meta_question:
        # Pertanyaan tentang dukungan/kemampuan adalah percakapan biasa,
        # bukan instruksi produksi yang mewajibkan tool calling.
        task_type = "fast_chat"
    elif complex_hits >= 1:
        task_type = "complex_agent"
    elif pipeline_hits >= 1 or (action_request and any(
        hint in text for hint in (
            "video", "gambar", "caption", "postingan", "carousel", "artikel",
            "naskah", "audio", "storyboard", "konten",
        )
    )):
        # Aksi tool yang eksplisit (render, publish, download, CLI, dsb.) menang
        # atas label kreatif yang mungkin juga disebut dalam brief.
        task_type = "pipeline_execution"
    elif deep_hits >= 1:
        task_type = "deep_creative"
    elif len(text) > 420:
        task_type = "deep_creative"
    else:
        # Workspace aktif tidak otomatis berarti setiap pesan harus memanggil tool.
        # Tool execution dipilih dari maksud eksplisit, bukan sekadar konteks proyek.
        task_type = "fast_chat"

    forced_tools = requires_tools is True
    if forced_tools and task_type not in ("pipeline_execution", "complex_agent"):
        task_type = "pipeline_execution"
    requires_multimodal = task_type == "multimodal_visual"
    requires_tools = (
        forced_tools
        or task_type in ("pipeline_execution", "complex_agent")
        or (pipeline_hits >= 1 and not meta_question)
    )
    requires_reasoning = task_type in ("deep_creative", "complex_agent") or deep_hits >= 1
    preferred_speed = {
        "fast_chat": "ultra",
        "multimodal_visual": "fast",
        "pipeline_execution": "fast",
        "deep_creative": "deep",
        "complex_agent": "deep",
    }[task_type]

    return {
        "task_type": task_type,
        "label": TASK_LABELS[task_type],
        "requires_multimodal": requires_multimodal,
        "requires_tools": requires_tools,
        "requires_reasoning": requires_reasoning,
        "preferred_speed": preferred_speed,
        "confidence": "high" if visual_attachment or complex_hits or pipeline_hits else "medium",
        "signals": signals,
    }


def _provider_lookup(catalog: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    providers = catalog.get("providers") or []
    if isinstance(providers, dict):
        return {str(k).lower(): v for k, v in providers.items() if isinstance(v, dict)}
    return {str(p.get("id")).lower(): p for p in providers if isinstance(p, dict)}


def _quota_ok(provider: str, usage_tracker: Any) -> bool:
    """Skip only providers known to be exhausted; unknown quota is not a ban.

    A local usage ledger is advisory. The provider's live response determines
    whether a request can proceed; known exhausted/cooldown states still skip.
    """
    try:
        if usage_tracker is None:
            return True
        if isinstance(usage_tracker, dict):
            row = (usage_tracker.get("providers") or {}).get(provider) or usage_tracker.get(provider)
            status = str((row or {}).get("status") or "").strip().lower()
            return status not in ("exhausted", "cooldown", "rate_limited", "disabled")
        if hasattr(usage_tracker, "quota_status"):
            row = usage_tracker.quota_status(provider)
            status = str((row or {}).get("status") or "").strip().lower()
            return status not in ("exhausted", "cooldown", "rate_limited", "disabled")
        if hasattr(usage_tracker, "is_available"):
            return bool(usage_tracker.is_available(provider))
        return True
    except Exception:
        # Ledger failure is unknown state, not proof that the provider is unusable.
        return True


def _model_matches(
    model: Dict[str, Any], profile: Dict[str, Any], *, is_cli: bool = False
) -> bool:
    caps = model.get("capabilities") or {}
    if profile.get("requires_multimodal") and caps.get("multimodal") is not True:
        return False
    # Production/agent tasks cannot be routed to a non-CLI model unless tool
    # calling is explicitly verified. CLI adapters provide their own tool
    # execution contract and are exempt from provider API function-calling caps.
    if profile.get("requires_tools") and not is_cli and caps.get("tools") is not True:
        return False
    return True


def _route_for(provider: Dict[str, Any], preferred_models: List[str],
               profile: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not provider.get("configured"):
        return None
    is_cli = str(provider.get("kind") or "") == "cli"
    if profile.get("requires_multimodal") and is_cli:
        # CLI tetap boleh, tetapi hanya model multimodal yang dipilih.
        pass
    models = provider.get("models") or []
    ordered: List[Dict[str, Any]] = []
    for mid in preferred_models:
        for m in models:
            if m.get("id") == mid and _model_matches(m, profile, is_cli=is_cli):
                ordered.append(m)
    for m in models:
        if m not in ordered and _model_matches(m, profile, is_cli=is_cli):
            ordered.append(m)
    # Katalog provider BYOK dapat berisi model berbayar. Auto Router tidak
    # boleh memilihnya hanya karena key tersedia; model harus eksplisit free.
    # auto_free=False overrides model-level free metadata when the account/
    # project billing tier cannot be proven (for example Gemini API projects).
    if not is_cli:
        ordered = [
            m for m in ordered
            if m.get("auto_free", m.get("free")) is True
        ]
    if not ordered:
        return None
    # _model_matches has already enforced verified tool support for non-CLI
    # models. Do not downgrade a required capability to a ranking preference.

    # Penalaran dan kecepatan adalah preferensi, bukan hard lock:
    # utamakan model dengan bukti kapabilitas yang cocok, tetapi jangan
    # membuat Auto gagal bila hanya ada alternatif yang layak.
    preferred_speed = str(profile.get("preferred_speed") or "").lower()

    def model_preference(model: Dict[str, Any]) -> Tuple[int, int]:
        caps = model.get("capabilities") or {}
        reasoning_rank = 0
        if profile.get("requires_reasoning"):
            reasoning_rank = 0 if caps.get("reasoning") is True else 1

        speed = str(caps.get("speed") or "").lower()
        if preferred_speed == "deep":
            speed_rank = 0 if speed in ("deep", "reasoning", "slow") else 1
        elif preferred_speed == "ultra":
            speed_rank = 0 if speed == "ultra" else (1 if speed in ("fast", "quick") else 2)
        else:
            speed_rank = 0 if speed in ("fast", "ultra", "quick") else 1
        return reasoning_rank, speed_rank

    ordered.sort(key=model_preference)
    chosen = ordered[0]
    return {
        "provider": provider.get("id"),
        "provider_label": provider.get("label"),
        "kind": provider.get("kind"),
        "model": chosen.get("id"),
        "model_label": chosen.get("label"),
        "capabilities": chosen.get("capabilities") or {},
    }



def _alternate_model_routes(provider: Dict[str, Any], primary: Dict[str, Any],
                            profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Expose same-provider model alternatives when quotas are model-scoped."""
    pid = str(provider.get("id") or "").lower()
    if pid != "groq":
        return []
    is_cli = str(provider.get("kind") or "") == "cli"
    alternates: List[Dict[str, Any]] = []
    for model in provider.get("models") or []:
        model_id = str(model.get("id") or "").strip()
        if not model_id or model_id == str(primary.get("model") or ""):
            continue
        if not _model_matches(model, profile, is_cli=is_cli):
            continue
        if not is_cli and model.get("auto_free", model.get("free")) is not True:
            continue
        capabilities = model.get("capabilities") or {}
        alternates.append({
            "provider": pid,
            "provider_label": provider.get("label"),
            "kind": provider.get("kind"),
            "model": model_id,
            "model_label": model.get("label") or model_id,
            "capabilities": capabilities,
        })
    return alternates


def select_best_route(task_profile: Dict[str, Any], catalog: Dict[str, Any],
                      usage_tracker: Any = None) -> Dict[str, Any]:
    """Pilih kandidat; validasi kuota dan kemampuan dilakukan saat runtime."""
    task_type = task_profile.get("task_type") or "fast_chat"
    providers = _provider_lookup(catalog)
    priorities = TASK_PRIORITIES.get(task_type, TASK_PRIORITIES["fast_chat"])

    candidates: List[Dict[str, Any]] = []
    seen = set()
    for pref in priorities:
        pid = str(pref.get("provider") or "").lower()
        if pid in AUTO_ROUTER_EXCLUDED_PROVIDERS:
            continue
        provider = providers.get(pid) or {}
        route = _route_for(provider, pref.get("models") or [], task_profile)
        if route and route["provider"] not in seen and _quota_ok(pid, usage_tracker):
            candidates.append(route)
            candidates.extend(_alternate_model_routes(provider, route, task_profile))
            seen.add(pid)

    # Cadangan universal: provider terkonfigurasi yang memenuhi kapabilitas.
    fallback_order = catalog.get("fallback_order") or list(providers.keys())
    for pid in fallback_order:
        pid = str(pid).lower()
        if pid in seen or pid in AUTO_ROUTER_EXCLUDED_PROVIDERS:
            continue
        provider = providers.get(pid) or {}
        route = _route_for(provider, [], task_profile)
        if route and _quota_ok(pid, usage_tracker):
            candidates.append(route)
            candidates.extend(_alternate_model_routes(provider, route, task_profile))
            seen.add(pid)

    if candidates and task_profile.get("requires_reasoning"):
        # Preferensi reasoning berlaku lintas-provider, bukan hanya antar-model
        # dalam satu katalog. Stable sort menjaga urutan provider sebagai tie-breaker.
        candidates.sort(
            key=lambda route: 0
            if (route.get("capabilities") or {}).get("reasoning") is True
            else 1
        )

    if not candidates:
        # Fallback terakhir juga wajib melewati pemeriksaan kuota.
        for pid, provider in providers.items():
            if str(pid).lower() in AUTO_ROUTER_EXCLUDED_PROVIDERS:
                continue
            route = _route_for(provider, [], task_profile)
            if route and _quota_ok(pid, usage_tracker):
                candidates.append(route)
                break

    if not candidates:
        return {
            "provider": "",
            "provider_label": "",
            "kind": "",
            "model": "",
            "model_label": "",
            "capabilities": {},
            "fallback_chain": [],
            "task_type": task_type,
            "label": task_profile.get("label") or TASK_LABELS.get(task_type),
            "profile": task_profile,
            "no_provider_reason": (
                ("Auto Router tidak menemukan provider gratis yang terkonfigurasi dengan kuota tersedia "
                 "dan kemampuan tool calling yang terverifikasi. Buka Pengaturan AI untuk menghubungkan "
                 "provider/API key yang memiliki free tier dan dukungan tools, atau pilih model manual. "
                 "Model berbayar tidak akan dipilih otomatis." if task_profile.get("requires_tools") else
                 "Auto Router tidak menemukan provider gratis yang terkonfigurasi dengan kuota tersedia. "
                 "Hubungkan provider/API key di Pengaturan AI atau pilih model manual. "
                 "Model berbayar tidak akan dipilih otomatis.")
            ),
        }

    best = candidates[0]
    return {
        "provider": best["provider"],
        "provider_label": best.get("provider_label"),
        "kind": best.get("kind"),
        "model": best["model"],
        "model_label": best.get("model_label"),
        "capabilities": best.get("capabilities") or {},
        "fallback_chain": candidates[1:],
        "task_type": task_type,
        "label": task_profile.get("label") or TASK_LABELS.get(task_type),
        "profile": task_profile,
    }


def cli_main(argv: Optional[List[str]] = None) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(prog="task_router.py", description="ContentStudio Task Router V3.7")
    parser.add_argument("prompt", nargs="?", default="")
    parser.add_argument("--attachment", action="append", default=[])
    parser.add_argument("--select", action="store_true", help="Pilih rute berdasarkan katalog aktif")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    profile = classify_task(args.prompt, args.attachment)
    if args.select:
        try:
            from engine.provider_config import catalog
            from engine.usage_tracker import summary
            route = select_best_route(profile, catalog(), summary())
            route.pop("profile", None)
            profile["route"] = route
        except Exception as exc:
            profile["route_error"] = str(exc)
    print(json.dumps(profile, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(cli_main())
