#!/usr/bin/env python3
"""
ContentStudio Dynamic Skill Engine (engine/skills.py)
Mengelola skill modular berformat Markdown (YAML frontmatter + SOP):
- Progressive Disclosure: get_skill_index() hanya memuat name & description tipis.
- Lazy Load: load_skill(slug) membaca konten penuh saat agen membutuhkan.
- Hot Install: install_skill(source) mendukung instalasi dinamis dari GitHub/URL/ZIP.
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
import shutil
import zipfile
import tempfile
import urllib.request
import urllib.parse
from typing import Dict, Any, List, Optional, Tuple
from engine.runtime import get_root_dir

MAX_SKILL_MARKDOWN_BYTES = 1024 * 1024
MAX_SKILL_ZIP_BYTES = 20 * 1024 * 1024
MAX_SKILL_ZIP_FILES = 200


def _safe_skill_slug(value: Any, fallback: str = "custom-skill") -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", str(value or "").lower()).strip("-")
    slug = slug[:80].strip("-")
    return slug or fallback


def _confined_local_source(path: str) -> Optional[str]:
    root = os.path.realpath(get_root_dir())
    raw = str(path or "").strip()
    if not raw or "\x00" in raw:
        return None
    candidate = os.path.realpath(os.path.abspath(raw))
    try:
        if os.path.commonpath((root, candidate)) != root:
            return None
    except ValueError:
        return None
    return candidate


def _fetch_skill_url(url: str, max_bytes: int) -> bytes:
    parsed = urllib.parse.urlsplit(str(url or ""))
    if (parsed.scheme != "https" or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        raise ValueError("URL skill harus HTTPS tanpa kredensial tertanam")
    from engine.media_fetcher import _curl_request
    return _curl_request(url, timeout=30, max_bytes=max_bytes)


def _safe_extract_zip(zf: zipfile.ZipFile, target_dir: str) -> None:
    infos = zf.infolist()
    if len(infos) > MAX_SKILL_ZIP_FILES:
        raise ValueError("Jumlah file dalam ZIP skill melebihi batas")
    base = os.path.realpath(target_dir)
    total = 0
    plan = []
    for info in infos:
        name = str(info.filename or "").replace("\\", "/")
        if not name or "\x00" in name or name.startswith("/"):
            raise ValueError("Path file ZIP skill tidak valid")
        segments = [part for part in name.split("/") if part not in ("", ".")]
        if not segments or any(part == ".." for part in segments):
            raise ValueError("Path file ZIP skill tidak valid")
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            raise ValueError("ZIP skill tidak boleh berisi symlink")
        total += int(info.file_size or 0)
        if total > MAX_SKILL_ZIP_BYTES:
            raise ValueError("Isi ZIP skill melebihi batas ukuran")
        dest = os.path.realpath(os.path.join(base, *segments))
        try:
            if os.path.commonpath((base, dest)) != base:
                raise ValueError("Path file ZIP skill keluar dari direktori tujuan")
        except ValueError as exc:
            raise ValueError("Path file ZIP skill keluar dari direktori tujuan") from exc
        plan.append((info, dest, info.is_dir()))
    for info, dest, is_dir in plan:
        if is_dir:
            os.makedirs(dest, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with zf.open(info, "r") as src, open(dest, "wb") as dst:
            shutil.copyfileobj(src, dst, 64 * 1024)


def get_skills_dir() -> str:
    """Membaca folder skills di root data persisten (/sdcard/ContentStudio/skills jika writable)."""
    sdcard_dir = "/sdcard/ContentStudio/skills"
    if os.path.exists("/sdcard/ContentStudio") and os.access("/sdcard/ContentStudio", os.W_OK):
        os.makedirs(sdcard_dir, exist_ok=True)
        return sdcard_dir
    local_dir = os.path.join(get_root_dir(), "skills")
    os.makedirs(local_dir, exist_ok=True)
    return local_dir

# ==============================================================================
# DEFAULT EMBEDDED SKILLS
# ==============================================================================
DEFAULT_SKILLS = {
    "short-form-producer": {
        "name": "Short-Form Video Producer",
        "description": "Spesialis video pendek yang menyesuaikan ide, struktur, pacing, visual, audio, dan metadata dengan brief, audiens, platform, serta bahan yang tersedia.",
        "content": """---
name: Short-Form Video Producer
description: Spesialis video pendek yang menyesuaikan ide, struktur, pacing, visual, audio, dan metadata dengan brief, audiens, platform, serta bahan yang tersedia.
---

# SHORT-FORM VIDEO PRODUCER

Gunakan skill ini ketika pengguna memang meminta video pendek. Jangan menerapkannya pada artikel, gambar, carousel, atau posting teks yang berdiri sendiri.

## Arah kreatif
- Tentukan audiens, tujuan, janji konten, sudut pandang, platform, dan durasi sebelum memilih struktur.
- Pilih hook yang sesuai: pertanyaan, demonstrasi, momen visual, konflik, fakta terverifikasi, emosi, atau manfaat. Hook tidak harus sensasional dan tidak boleh menjanjikan hal yang tidak dibayar oleh isi.
- Pilih struktur berdasarkan materi: cerita, tutorial, demonstrasi, perbandingan, ulasan, komentar, hiburan, atau format lain yang diminta.
- Hindari pembuka generik, pengulangan ide, transisi dekoratif, dan CTA yang tidak alami.

## Penyusunan video
- Atur pacing dan panjang shot berdasarkan informasi, aksi, emosi, musik, dan kebutuhan pemahaman. Tidak ada durasi shot atau jumlah scene yang berlaku untuk semua video.
- Setiap scene harus punya fungsi jelas dan visual yang mendukung narasi; jangan mengulang gambar hanya untuk memenuhi durasi.
- Tentukan rasio, resolusi, framing, safe zone, layout, warna, font, dan gerak berdasarkan brief serta platform. Jangan memaksakan 9:16, blur_fill, warna, font, atau preset tertentu.
- Gunakan footage, gambar, grafis, screen recording, atau visual hasil generasi sesuai kebutuhan scene. Pastikan sumber file benar-benar tersedia.
- Tambahkan subtitle, on-screen text, motion, musik, SFX, voiceover, atau CTA hanya ketika memberi nilai pada hasil. Pertahankan suara asli bila itu bagian penting dari konten.

## Publikasi dan pemeriksaan
- Sesuaikan judul, caption, deskripsi, hashtag, dan CTA dengan platform serta audiens. Jangan mengarang batas karakter, tren, atau performa platform.
- Periksa kesinambungan cerita, keterbacaan teks, sinkronisasi audio, durasi, rasio, penggunaan aset, dan kecocokan hasil dengan brief.
- Sajikan hasil yang bisa diedit. Render dan publikasi adalah tindakan terpisah; publikasi eksternal tetap menunggu persetujuan pengguna.
"""
    },
    "media-hunter": {
        "name": "Media Hunter",
        "description": "Spesialis pencarian footage, gambar, audio, meme, dan aset pendukung berdasarkan kebutuhan konten serta kecocokan sumber.",
        "content": """---
name: Media Hunter
description: Spesialis pencarian footage, gambar, audio, meme, dan aset pendukung berdasarkan kebutuhan konten serta kecocokan sumber.
---

# MEDIA HUNTER

- Pahami fungsi aset dalam konten sebelum mencari: footage utama, B-roll, ilustrasi, foto, meme, musik, SFX, ambience, atau referensi.
- Buat query spesifik berdasarkan subjek, aksi, suasana, framing, orientasi, konteks, dan kebutuhan scene. Hindari query generik jika konteks yang lebih spesifik tersedia.
- Pilih tipe media dan sumber sesuai tugas. Jangan mengubah kebutuhan gambar menjadi video atau sebaliknya hanya karena satu adapter tersedia.
- Durasi, resolusi, rasio, dan format mengikuti kebutuhan proyek serta kemampuan sumber; angka pada contoh bukan batas universal.
- Gunakan aset lokal yang cocok bila tersedia; cari sumber eksternal ketika dibutuhkan. Bandingkan relevansi, kualitas, kemudahan pakai, serta lisensi.
- Catat URL sumber, pembuat, lisensi, atribusi, dan batas penggunaan bila tersedia. Jangan menyimpulkan aset bebas pakai hanya karena dapat diunduh.
- Verifikasi file yang diperoleh dan pastikan media benar-benar sesuai dengan scene atau output.
"""
    }
}


def ensure_default_skills() -> None:
    """Pastikan skill bawaan tersedia dan migrasikan template lama yang diketahui kaku."""
    s_dir = get_skills_dir()
    for slug, data in DEFAULT_SKILLS.items():
        skill_folder = os.path.join(s_dir, slug)
        skill_file = os.path.join(skill_folder, "SKILL.md")
        os.makedirs(skill_folder, exist_ok=True)
        if not os.path.exists(skill_file):
            with open(skill_file, "w", encoding="utf-8") as f:
                f.write(data["content"].strip() + "\n")
            continue

        # Upgrade hanya template bawaan lama yang signature-nya dikenali.
        # Skill buatan pengguna yang berbeda tidak disentuh.
        if slug == "short-form-producer":
            try:
                with open(skill_file, "r", encoding="utf-8") as f:
                    installed = f.read()
                legacy_markers = (
                    "Teks Header 3 baris ALL CAPS",
                    "Pergantian shot setiap 2.5 - 4.5 detik",
                )
                if all(marker in installed for marker in legacy_markers):
                    with open(skill_file, "w", encoding="utf-8") as f:
                        f.write(data["content"].strip() + "\n")
            except OSError:
                pass

    # Sinkronisasi skill dari source bundle tanpa menimpa skill custom.
    legacy_dir = os.path.join(get_root_dir(), ".agents", "skills")
    if os.path.exists(legacy_dir):
        for item in os.listdir(legacy_dir):
            src_folder = os.path.join(legacy_dir, item)
            src_file = os.path.join(src_folder, "SKILL.md")
            dest_folder = os.path.join(s_dir, item)
            dest_file = os.path.join(dest_folder, "SKILL.md")
            if not (os.path.isdir(src_folder) and os.path.exists(src_file)):
                continue
            if not os.path.exists(dest_file):
                try:
                    shutil.copytree(src_folder, dest_folder)
                except Exception:
                    pass
                continue
            if item == "dna-extractor":
                try:
                    with open(dest_file, "r", encoding="utf-8") as f:
                        installed = f.read()
                    legacy_markers = (
                        "Kaidah Konsistensi Mayoritas (>= 60%)",
                        "Mengunci DNA gaya",
                    )
                    if any(marker in installed for marker in legacy_markers):
                        shutil.copytree(src_folder, dest_folder, dirs_exist_ok=True)
                except OSError:
                    pass


def parse_frontmatter(content: str) -> Tuple[Dict[str, str], str]:
    """Mengekstrak YAML frontmatter (name & description) dari file SKILL.md."""
    meta = {}
    body = content
    pattern = r"^---\s*\n([\s\S]*?)\n---\s*\n([\s\S]*)$"
    match = re.match(pattern, content.strip())
    if match:
        yaml_text = match.group(1)
        body = match.group(2).strip()
        for line in yaml_text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip("'\"")
    return meta, body

# ==============================================================================
# SKILL PUBLIC API
# ==============================================================================

def get_skill_index() -> List[Dict[str, str]]:
    """
    Progressive Disclosure: Mengembalikan daftar tipis {slug, name, description}
    untuk disuntikkan ke system prompt agar hemat token.
    """
    ensure_default_skills()
    s_dir = get_skills_dir()
    index_list = []

    for entry in sorted(os.listdir(s_dir)):
        folder_path = os.path.join(s_dir, entry)
        skill_file = os.path.join(folder_path, "SKILL.md")
        if os.path.isdir(folder_path) and os.path.exists(skill_file):
            try:
                with open(skill_file, "r", encoding="utf-8") as f:
                    content = f.read()
                meta, _ = parse_frontmatter(content)
                name = meta.get("name") or entry.replace("-", " ").title()
                desc = meta.get("description") or "Skill operasional ContentStudio."
                index_list.append({
                    "slug": entry,
                    "name": name,
                    "description": desc
                })
            except Exception:
                continue

    return index_list

def list_skills() -> List[Dict[str, Any]]:
    """Mengembalikan daftar lengkap seluruh skill yang terpasang."""
    ensure_default_skills()
    s_dir = get_skills_dir()
    skills = []

    for entry in sorted(os.listdir(s_dir)):
        folder_path = os.path.join(s_dir, entry)
        skill_file = os.path.join(folder_path, "SKILL.md")
        if os.path.isdir(folder_path) and os.path.exists(skill_file):
            try:
                with open(skill_file, "r", encoding="utf-8") as f:
                    content = f.read()
                meta, _ = parse_frontmatter(content)
                skills.append({
                    "slug": entry,
                    "name": meta.get("name") or entry.replace("-", " ").title(),
                    "description": meta.get("description") or "",
                    "path": os.path.relpath(skill_file, get_root_dir()),
                    "is_default": entry in DEFAULT_SKILLS
                })
            except Exception:
                continue

    return skills

def load_skill(name_or_slug: str) -> Dict[str, Any]:
    """Membaca isi penuh SKILL.md saat agen membutuhkannya secara on-demand."""
    ensure_default_skills()
    s_dir = get_skills_dir()
    slug = name_or_slug.strip().lower().replace(" ", "-")

    # Cek kecocokan langsung dengan slug
    skill_folder = os.path.join(s_dir, slug)
    skill_file = os.path.join(skill_folder, "SKILL.md")

    if not os.path.exists(skill_file):
        # Cari kecocokan parsial atau berdasarkan nama di frontmatter
        found_slug = None
        for entry in os.listdir(s_dir):
            f_path = os.path.join(s_dir, entry, "SKILL.md")
            if os.path.exists(f_path):
                if entry == slug or slug in entry:
                    found_slug = entry
                    skill_file = f_path
                    break
        if not found_slug:
            return {
                "status": "error",
                "message": f"Skill '{name_or_slug}' tidak ditemukan di {s_dir}."
            }
        slug = found_slug

    try:
        with open(skill_file, "r", encoding="utf-8") as f:
            content = f.read()
        meta, body = parse_frontmatter(content)
        return {
            "status": "ok",
            "slug": slug,
            "name": meta.get("name") or slug.replace("-", " ").title(),
            "description": meta.get("description") or "",
            "content": content
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Gagal membaca skill '{slug}': {e}"
        }

def install_skill(source: str) -> Dict[str, Any]:
    """
    Menginstal skill baru secara dinamis:
    - URL raw Markdown SKILL.md
    - URL GitHub repository
    - File lokal .zip atau direktori lokal
    """
    s_dir = get_skills_dir()
    source_clean = source.strip()

    # 1. URL Web / GitHub
    if source_clean.startswith("http://") or source_clean.startswith("https://"):
        try:
            # Jika URL langsung mengarah ke file SKILL.md / .md
            if source_clean.endswith(".md") or "/raw/" in source_clean or "raw.githubusercontent.com" in source_clean:
                text_content = _fetch_skill_url(source_clean, MAX_SKILL_MARKDOWN_BYTES).decode("utf-8")

                meta, _ = parse_frontmatter(text_content)
                name = meta.get("name")
                if name:
                    slug = _safe_skill_slug(name)
                else:
                    parsed_url = urllib.parse.urlparse(source_clean)
                    fallback_name = os.path.splitext(os.path.basename(parsed_url.path))[0] or f"skill-{os.urandom(4).hex()}"
                    slug = _safe_skill_slug(fallback_name)

                dest_folder = os.path.join(s_dir, slug)
                os.makedirs(dest_folder, exist_ok=True)
                dest_file = os.path.join(dest_folder, "SKILL.md")
                with open(dest_file, "w", encoding="utf-8") as f:
                    f.write(text_content)

                return {
                    "status": "ok",
                    "slug": slug,
                    "name": meta.get("name", slug),
                    "message": f"Skill '{slug}' berhasil diinstal dari URL."
                }

            # Jika URL GitHub Repo umum (misal https://github.com/user/repo)
            if "github.com" in source_clean and not source_clean.endswith(".zip"):
                parts = source_clean.rstrip("/").split("/")
                if len(parts) >= 5:
                    user, repo = parts[-2], parts[-1]
                    raw_try_url = f"https://raw.githubusercontent.com/{user}/{repo}/main/SKILL.md"
                    try:
                        return install_skill(raw_try_url)
                    except Exception:
                        raw_try_url2 = f"https://raw.githubusercontent.com/{user}/{repo}/master/SKILL.md"
                        return install_skill(raw_try_url2)

            # Jika file ZIP via HTTP
            payload = _fetch_skill_url(source_clean, MAX_SKILL_ZIP_BYTES)
            fd, tmp_zip_path = tempfile.mkstemp(prefix=".skill-", suffix=".zip")
            try:
                with os.fdopen(fd, "wb") as tmp_zip:
                    tmp_zip.write(payload)
                return _install_from_zip(tmp_zip_path, s_dir)
            finally:
                try:
                    os.remove(tmp_zip_path)
                except OSError:
                    pass
        except Exception as e:
            return {"status": "error", "message": f"Gagal mengunduh skill dari {source_clean}: {e}"}

    # 2. File Lokal ZIP
    if source_clean.endswith(".zip"):
        local_zip = _confined_local_source(source_clean)
        if not local_zip or not os.path.isfile(local_zip):
            return {"status": "error", "message": "File ZIP skill harus berada di dalam folder ContentStudio"}
        return _install_from_zip(local_zip, s_dir)

    # 3. Direktori Lokal yang berisi SKILL.md
    local_dir = _confined_local_source(source_clean)
    if local_dir and os.path.isdir(local_dir):
        skill_f = os.path.join(local_dir, "SKILL.md")
        if not os.path.exists(skill_f):
            return {"status": "error", "message": "Direktori sumber tidak memiliki file SKILL.md"}
        slug = _safe_skill_slug(os.path.basename(local_dir))
        dest_folder = os.path.join(s_dir, slug)
        if os.path.realpath(dest_folder) == local_dir:
            return {"status": "error", "message": "Folder sumber sudah berada di lokasi tujuan skill"}
        shutil.copytree(local_dir, dest_folder, dirs_exist_ok=True)
        return {
            "status": "ok",
            "slug": slug,
            "message": f"Skill '{slug}' berhasil diinstal dari folder lokal."
        }

    if os.path.exists(source_clean):
        return {"status": "error", "message": "Sumber skill lokal harus berada di dalam folder ContentStudio"}
    return {"status": "error", "message": f"Sumber skill tidak dikenali atau tidak valid: {source_clean}"}

def _install_from_zip(zip_path: str, target_base_dir: str) -> Dict[str, Any]:
    """Helper mengekstrak file ZIP yang berisi SKILL.md."""
    try:
        with tempfile.TemporaryDirectory() as extract_tmp:
            with zipfile.ZipFile(zip_path, "r") as zf:
                _safe_extract_zip(zf, extract_tmp)

            # Cari SKILL.md di folder hasil ekstrak
            skill_md_path = None
            for root, _, files in os.walk(extract_tmp):
                for f in files:
                    if f.lower() == "skill.md":
                        skill_md_path = os.path.join(root, f)
                        break
                if skill_md_path:
                    break

            if not skill_md_path:
                return {"status": "error", "message": "File ZIP tidak mengandung file SKILL.md"}

            source_skill_dir = os.path.dirname(skill_md_path)
            with open(skill_md_path, "r", encoding="utf-8") as f:
                meta, _ = parse_frontmatter(f.read())

            name = meta.get("name")
            if name:
                slug = _safe_skill_slug(name)
            else:
                fallback_name = os.path.basename(source_skill_dir)
                if fallback_name.lower() == "tmp" or fallback_name.startswith("tmp"):
                    fallback_name = "custom-skill"
                slug = _safe_skill_slug(fallback_name)

            dest_folder = os.path.join(target_base_dir, slug)
            os.makedirs(dest_folder, exist_ok=True)

            # Salin seluruh file dari direktori skill
            for item in os.listdir(source_skill_dir):
                s_item = os.path.join(source_skill_dir, item)
                d_item = os.path.join(dest_folder, item)
                if os.path.isdir(s_item):
                    shutil.copytree(s_item, d_item, dirs_exist_ok=True)
                else:
                    shutil.copy2(s_item, d_item)

            return {
                "status": "ok",
                "slug": slug,
                "name": meta.get("name", slug),
                "message": f"Skill '{slug}' berhasil diekstrak dan diinstal."
            }
    except Exception as e:
        return {"status": "error", "message": f"Gagal mengekstrak ZIP skill: {e}"}


def delete_skill(name_or_slug: str) -> Dict[str, Any]:
    """Menghapus skill terpasang berdasarkan slug atau nama."""
    s_dir = get_skills_dir()
    slug = _safe_skill_slug(name_or_slug, fallback="")
    if not slug:
        return {"status": "error", "message": f"Nama skill '{name_or_slug}' tidak valid."}
    target_dir = os.path.join(s_dir, slug)

    if not os.path.isdir(target_dir) or os.path.islink(target_dir):
        found = None
        for entry in os.listdir(s_dir):
            entry_lower = entry.lower()
            if entry_lower == slug or (_safe_skill_slug(entry, fallback="") == slug):
                candidate = os.path.join(s_dir, entry)
                if os.path.isdir(candidate) and not os.path.islink(candidate):
                    found = entry
                    target_dir = candidate
                    break
        if not found:
            return {"status": "error", "message": f"Skill '{name_or_slug}' tidak ditemukan."}
        slug = found

    try:
        shutil.rmtree(target_dir)
        return {
            "status": "ok",
            "slug": slug,
            "message": f"Skill '{slug}' berhasil dihapus."
        }
    except Exception as e:
        return {"status": "error", "message": f"Gagal menghapus skill '{slug}': {e}"}


if __name__ == "__main__":
    ensure_default_skills()
    print("Daftar Skill Index (Progressive Disclosure):")
    print(json.dumps(get_skill_index(), indent=2))
