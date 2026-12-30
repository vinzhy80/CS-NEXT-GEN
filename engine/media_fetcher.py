#!/usr/bin/env python3
"""
ContentStudio Autonomous Media Engine (engine/media_fetcher.py)

Features:
  * `update-ytdlp` – download the latest yt‑dlp zipapp into $HOME/.cache/bin/yt‑dlp,
    make it executable, and ensure FFmpeg/FFprobe shims are available.
  * `search` – multi-source media discovery via public pages, Openverse, Wikimedia, Internet Archive, yt-dlp, Pexels and Pixabay.
  * `download` – download a media URL (direct file or platform video) using yt‑dlp + optional FFmpeg slicing.

All steps print to *stderr* with a `[STEP] …` prefix and flush immediately.
"""

import sys
import os

_script_dir = os.path.dirname(os.path.abspath(__file__))
if sys.path and sys.path[0] == _script_dir:
    sys.path.pop(0)
_root_dir = os.path.dirname(_script_dir)
if _root_dir not in sys.path:
    sys.path.append(_root_dir)

import json
import html
import subprocess
import shutil
import argparse
import urllib.parse
import time
import re
import tempfile
import uuid
from pathlib import Path
from typing import Optional
import stat
from html.parser import HTMLParser

from engine.egress_proxy import PublicEgressProxy
from engine.workspace_paths import validate_workspace_name

AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg", ".opus"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ogv"})
IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic", ".tif", ".tiff"})

# Hidden sign-in/consent frames are not media sources.
_AUTH_ONLY_HOSTS = frozenset({
    "accounts.google.com",
    "accounts.youtube.com",
    "consent.google.com",
    "consent.youtube.com",
})


def _is_auth_endpoint(value: str) -> bool:
    try:
        host = urllib.parse.urlsplit(str(value or "").strip()).hostname or ""
    except ValueError:
        return False
    return host.lower() in _AUTH_ONLY_HOSTS

def _get_ffmpeg_bin() -> str:
    cache_bin = _ensure_cache_bin() / "ffmpeg"
    if cache_bin.exists():
        return str(cache_bin)
    which = shutil.which("ffmpeg")
    if which:
        return which
    for p in ["/data/user/0/com.agy/files/usr/bin/ffmpeg", "/data/data/com.agy/files/usr/bin/ffmpeg", "/system/bin/ffmpeg"]:
        if os.path.exists(p):
            return p
    return "ffmpeg"

def _get_ffprobe_bin() -> str:
    cache_bin = _ensure_cache_bin() / "ffprobe"
    if cache_bin.exists():
        return str(cache_bin)
    which = shutil.which("ffprobe")
    if which:
        return which
    for p in ["/data/user/0/com.agy/files/usr/bin/ffprobe", "/data/data/com.agy/files/usr/bin/ffprobe", "/system/bin/ffprobe"]:
        if os.path.exists(p):
            return p
    return "ffprobe"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _log_step(message: str) -> None:
    sys.stderr.write(f"[STEP] {message}\n")
    sys.stderr.flush()



def _curl_env(proxy_url: str) -> dict:
    env = os.environ.copy()
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env[key] = proxy_url
    env["NO_PROXY"] = ""
    env["no_proxy"] = ""
    return env


def _curl_args(curl_bin: str, proxy_url: str, timeout: float, headers: Optional[dict] = None) -> list:
    duration = max(1.0, float(timeout))
    args = [
        curl_bin, "-q", "--silent", "--show-error", "--fail",
        "--connect-timeout", str(min(15.0, duration)),
        "--max-time", str(duration),
        "--proxy", proxy_url, "--noproxy", "",
        "--proto", "=http,https",
    ]
    for name, value in (headers or {}).items():
        args.extend(["--header", f"{name}: {value}"])
    return args


def _curl_request(url: str, *, headers: Optional[dict] = None,
                  timeout: float = 15, max_bytes: int = 8 * 1024 * 1024) -> bytes:
    """Fetch bounded public HTTP metadata without loading Python TLS/OpenSSL."""
    if not isinstance(max_bytes, int) or max_bytes < 1:
        raise ValueError("Batas ukuran respons HTTP tidak valid")
    from engine.public_network import resolve_public_http_target
    resolve_public_http_target(url)
    curl_bin = shutil.which("curl")
    if not curl_bin:
        raise RuntimeError("curl tidak tersedia pada runtime Termux; instal paket curl")
    with PublicEgressProxy() as proxy:
        args = _curl_args(curl_bin, proxy.proxy_url, timeout, headers)
        args.extend(["--max-filesize", str(max_bytes), "--output", "-", url])
        result = subprocess.run(
            args, capture_output=True, text=False,
            timeout=float(timeout) + 10.0, env=_curl_env(proxy.proxy_url), check=False,
        )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or b"curl request failed").decode("utf-8", errors="replace").strip()[:300]
        raise RuntimeError(f"HTTP request gagal (curl exit {result.returncode}): {detail}")
    body = result.stdout or b""
    if not body:
        raise RuntimeError("Respons HTTP kosong")
    if len(body) > max_bytes:
        raise RuntimeError("Respons HTTP melampaui batas ukuran")
    return body


def _curl_request_follow_https_redirects(
    url: str,
    *,
    headers: Optional[dict] = None,
    timeout: float = 15,
    max_bytes: int = 4 * 1024 * 1024,
    allowed_final_hosts: tuple[str, ...] = ("github.com",),
) -> tuple[bytes, str]:
    """Fetch a bounded HTTPS resource, following HTTPS-only redirects through the pinned proxy."""
    parsed_url = urllib.parse.urlsplit(url)
    if parsed_url.scheme != "https" or not parsed_url.hostname:
        raise ValueError("URL metadata harus menggunakan HTTPS")
    if not isinstance(max_bytes, int) or max_bytes < 1:
        raise ValueError("Batas ukuran respons HTTP tidak valid")
    from engine.public_network import resolve_public_http_target
    resolve_public_http_target(url)
    curl_bin = shutil.which("curl")
    if not curl_bin:
        raise RuntimeError("curl tidak tersedia pada runtime Termux; instal paket curl")
    marker = b"\n__CONTENTSTUDIO_EFFECTIVE_URL__"
    with PublicEgressProxy() as proxy:
        args = _curl_args(curl_bin, proxy.proxy_url, timeout, headers)
        args.extend([
            "--location", "--max-redirs", "5", "--proto-redir", "=https",
            "--max-filesize", str(max_bytes), "--output", "-",
            "--write-out", "\\n__CONTENTSTUDIO_EFFECTIVE_URL__%{url_effective}", url,
        ])
        result = subprocess.run(
            args, capture_output=True, text=False,
            timeout=float(timeout) + 10.0,
            env=_curl_env(proxy.proxy_url), check=False,
        )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or b"metadata request failed").decode(
            "utf-8", errors="replace"
        ).strip()[:300]
        raise RuntimeError(f"HTTP metadata gagal (curl exit {result.returncode}): {detail}")
    output = result.stdout or b""
    marker_index = output.rfind(marker)
    if marker_index < 0:
        raise RuntimeError("curl tidak mengembalikan URL akhir metadata")
    body = output[:marker_index]
    effective = output[marker_index + len(marker):].decode("utf-8", errors="replace").strip()
    final_url = urllib.parse.urlsplit(effective)
    allowed = {host.lower() for host in allowed_final_hosts}
    if (
        final_url.scheme != "https"
        or not final_url.hostname
        or final_url.hostname.lower() not in allowed
        or final_url.username is not None
        or final_url.password is not None
    ):
        raise RuntimeError("Redirect metadata keluar dari host HTTPS resmi yang diizinkan")
    if not body or len(body) > max_bytes:
        raise RuntimeError("Respons metadata kosong atau melampaui batas ukuran")
    return body, effective


def _curl_download(url: str, destination: Path, *, headers: Optional[dict] = None,
                   timeout: float = 60, max_bytes: int = 64 * 1024 * 1024,
                   min_bytes: int = 1) -> int:
    """Download through the public-IP-pinning proxy and atomically publish."""
    if not isinstance(max_bytes, int) or max_bytes < 1:
        raise ValueError("Batas ukuran unduhan tidak valid")
    if not isinstance(min_bytes, int) or min_bytes < 1 or min_bytes > max_bytes:
        raise ValueError("Batas minimum ukuran unduhan tidak valid")
    from engine.public_network import resolve_public_http_target
    resolve_public_http_target(url)
    curl_bin = shutil.which("curl")
    if not curl_bin:
        raise RuntimeError("curl tidak tersedia pada runtime Termux; instal paket curl")
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="." + target.name + ".curl-", suffix=".part", dir=str(target.parent))
    os.close(fd)
    staged = Path(temp_name)
    try:
        with PublicEgressProxy() as proxy:
            args = _curl_args(curl_bin, proxy.proxy_url, timeout, headers)
            args.extend([
                "--location", "--max-redirs", "8", "--proto-redir", "=http,https",
                "--max-filesize", str(max_bytes), "--output", str(staged), url,
            ])
            result = subprocess.run(
                args, capture_output=True, text=False,
                timeout=float(timeout) + 15.0, env=_curl_env(proxy.proxy_url), check=False,
            )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or b"curl download failed").decode("utf-8", errors="replace").strip()[:300]
            raise RuntimeError(f"Unduhan HTTP gagal (curl exit {result.returncode}): {detail}")
        size = staged.stat().st_size if staged.exists() else 0
        if size < min_bytes:
            raise RuntimeError("Ukuran unduhan terlalu kecil")
        if size > max_bytes:
            raise RuntimeError("Unduhan HTTP melampaui batas ukuran")
        with staged.open("rb+") as stream:
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(str(staged), str(target))
        return size
    finally:
        try:
            staged.unlink(missing_ok=True)
        except OSError:
            pass



_YTDLP_COOKIE_MAX_BYTES = 2 * 1024 * 1024
_YTDLP_COOKIE_RELATIVE_PATH = Path(".config") / "contentstudio" / "yt-dlp-cookies.txt"


def _validate_ytdlp_cookie_file_text(content: str) -> int:
    """Validate a bounded Netscape cookie file without exposing cookie values."""
    if not isinstance(content, str) or not content or "\x00" in content:
        raise RuntimeError("File cookies YouTube kosong atau bukan teks Netscape")
    if len(content.encode("utf-8")) > _YTDLP_COOKIE_MAX_BYTES:
        raise RuntimeError("File cookies YouTube melebihi batas 2 MiB")
    lines = content.splitlines()
    header_ok = any(
        line.strip() in {"# Netscape HTTP Cookie File", "# HTTP Cookie File"}
        for line in lines[:8]
    )
    if not header_ok:
        raise RuntimeError("Format cookies harus Netscape HTTP Cookie File")

    count = 0
    has_youtube_cookie = False
    for line in lines:
        if not line or (line.startswith("#") and not line.startswith("#HttpOnly_")):
            continue
        fields = line.split("\t")
        if len(fields) != 7:
            raise RuntimeError("Baris cookies YouTube tidak valid")
        domain = fields[0].removeprefix("#HttpOnly_").lstrip(".").lower()
        if (
            not domain
            or not re.fullmatch(r"[a-z0-9.-]+", domain)
            or fields[1].upper() not in {"TRUE", "FALSE"}
            or not fields[2].startswith("/")
            or fields[3].upper() not in {"TRUE", "FALSE"}
            or not fields[4].isdigit()
            or not fields[5]
        ):
            raise RuntimeError("Atribut cookies YouTube tidak valid")
        count += 1
        if domain == "youtube.com" or domain.endswith(".youtube.com"):
            has_youtube_cookie = True
    if count == 0 or not has_youtube_cookie:
        raise RuntimeError("File cookies tidak berisi cookie domain YouTube")
    return count


def _ytdlp_cookie_args() -> list:
    """Pass an app-private user cookie jar only after path, mode and format checks."""
    home = Path(os.environ.get("HOME") or str(Path.home()))
    try:
        home = home.resolve(strict=True)
    except OSError as exc:
        raise RuntimeError("Home runtime untuk cookies YouTube tidak tersedia") from exc

    config_dir = home / ".config"
    app_config_dir = config_dir / "contentstudio"
    for directory in (config_dir, app_config_dir):
        if directory.is_symlink():
            raise RuntimeError("Direktori cookies YouTube tidak boleh berupa symlink")
        if directory.exists() and not directory.is_dir():
            raise RuntimeError("Direktori cookies YouTube tidak valid")
    cookie_file = app_config_dir / "yt-dlp-cookies.txt"
    try:
        metadata = cookie_file.lstat()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise RuntimeError("File cookies YouTube tidak dapat diperiksa") from exc

    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise RuntimeError("File cookies YouTube harus berupa file reguler privat")
    if metadata.st_size <= 0 or metadata.st_size > _YTDLP_COOKIE_MAX_BYTES:
        raise RuntimeError("Ukuran file cookies YouTube tidak valid")
    if stat.S_IMODE(metadata.st_mode) & 0o077:
        raise RuntimeError("Izin file cookies YouTube harus privat (0600)")
    try:
        resolved = cookie_file.resolve(strict=True)
        if resolved.parent != app_config_dir.resolve(strict=True):
            raise RuntimeError("Path cookies YouTube keluar dari direktori privat aplikasi")
        content = cookie_file.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise RuntimeError("File cookies YouTube tidak dapat dibaca") from exc
    _validate_ytdlp_cookie_file_text(content)
    return ["--cookies", str(resolved)]


def _ensure_cache_bin() -> Path:
    cache_dir = Path(os.getenv("HOME", "~")) / ".cache" / "bin"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir

def _download_file(
    url: str,
    dest: Path,
    timeout: int = 30,
    max_bytes: int = 64 * 1024 * 1024,
    min_bytes: int = 1,
) -> None:
    """Bounded HTTPS download through curl and PublicEgressProxy."""
    _log_step(f"Downloading {url} → {dest}")
    size = _curl_download(
        url, Path(dest),
        headers={"User-Agent": "ContentStudio/3.6 (media acquisition)"},
        timeout=timeout, max_bytes=max_bytes, min_bytes=min_bytes,
    )
    _log_step(f"Saved {Path(dest).name} ({size} bytes)")


# ---------------------------------------------------------------------------
# yt‑dlp setup
# ---------------------------------------------------------------------------

def _ytdlp_version_from_latest_release_page(url: str) -> str:
    """Accept only the canonical yt-dlp release tag reached from GitHub /releases/latest."""
    parsed = urllib.parse.urlsplit(url)
    prefix = "/yt-dlp/yt-dlp/releases/tag/"
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != "github.com"
        or not parsed.path.startswith(prefix)
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError("GitHub yt-dlp latest page did not resolve to an official release tag")
    version = parsed.path[len(prefix):]
    if not re.fullmatch(r"[0-9]{4}[.][0-9]{2}[.][0-9]{2}([.][0-9]+)?", version):
        raise RuntimeError("GitHub yt-dlp latest release tag is invalid")
    return version


def _get_ytdlp_release_asset_from_page() -> tuple[str, str, Optional[int]]:
    """Fallback to GitHub's official immutable release page and SHA2-256SUMS asset."""
    latest_url = "https://github.com/yt-dlp/yt-dlp/releases/latest"
    _page, final_url = _curl_request_follow_https_redirects(
        latest_url, timeout=20, max_bytes=4 * 1024 * 1024,
        allowed_final_hosts=("github.com",),
    )
    version = _ytdlp_version_from_latest_release_page(final_url)
    checksums_url = (
        f"https://github.com/yt-dlp/yt-dlp/releases/download/{version}/SHA2-256SUMS"
    )
    checksums, _ = _curl_request_follow_https_redirects(
        checksums_url, timeout=20, max_bytes=64 * 1024,
        allowed_final_hosts=("github.com", "release-assets.githubusercontent.com"),
    )
    digest = ""
    for line in checksums.decode("utf-8", errors="strict").splitlines():
        match = re.fullmatch(r"[ ]*([0-9a-fA-F]{64})[ ]+[*]?yt-dlp[ ]*", line)
        if match:
            digest = match.group(1).lower()
            break
    if not digest:
        raise RuntimeError("Official yt-dlp SHA2-256SUMS does not contain the yt-dlp asset digest")
    asset_url = f"https://github.com/yt-dlp/yt-dlp/releases/download/{version}/yt-dlp"
    _log_step("GitHub API unavailable; resolved yt-dlp version and SHA-256 via official release assets")
    return asset_url, digest, None


def _get_ytdlp_release_asset() -> tuple[str, str, Optional[int]]:
    """Resolve the official release asset and SHA-256; use release assets on API 403/429."""
    api_url = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
    try:
        raw = _curl_request(
            api_url,
            headers={"Accept": "application/vnd.github+json",
                     "User-Agent": "ContentStudio/3.6 (yt-dlp update metadata)"},
            timeout=20, max_bytes=4 * 1024 * 1024,
        )
    except RuntimeError as exc:
        if not re.search(r"(^|[^0-9])(403|429)([^0-9]|$)", str(exc)):
            raise
        _log_step("GitHub API rate limited; using the official GitHub release-page fallback")
        return _get_ytdlp_release_asset_from_page()
    except ValueError as exc:
        # The API host can be blocked/resolved to a special-use address on
        # Android carrier/DNS64 networks even while github.com itself remains
        # reachable. Do not relax the public-egress guard: fall back only for
        # this fixed first-party API endpoint, and let the official release
        # page + checksum endpoint pass through the same strict URL/DNS checks.
        message = str(exc).strip().lower()
        api_dns_rejected = (
            message.startswith("url menuju alamat ip non-publik")
            or message == "host url tidak dapat di-resolve: api.github.com"
        )
        if not api_dns_rejected:
            raise
        _log_step(
            "GitHub API DNS destination rejected by public-egress policy; "
            "using the official GitHub release-page fallback"
        )
        return _get_ytdlp_release_asset_from_page()
    try:
        release = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("GitHub yt-dlp release metadata is not valid JSON") from exc
    if not isinstance(release, dict) or not isinstance(release.get("assets"), list):
        raise RuntimeError("GitHub yt-dlp release metadata is invalid")
    asset = next((item for item in release["assets"]
                  if isinstance(item, dict) and item.get("name") == "yt-dlp"), None)
    if not asset:
        raise RuntimeError("Official yt-dlp release asset is missing")
    url = str(asset.get("browser_download_url") or "")
    digest = str(asset.get("digest") or "")
    try:
        size = int(asset.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    if not url.startswith("https://github.com/yt-dlp/yt-dlp/releases/download/"):
        raise RuntimeError("Official yt-dlp asset URL is invalid")
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise RuntimeError("GitHub release does not provide a valid SHA-256 digest")
    if size < 100 * 1024 or size > 64 * 1024 * 1024:
        raise RuntimeError("Official yt-dlp release asset size is outside the allowed range")
    return url, digest.split(":", 1)[1].lower(), size

def _ytdlp_release_version_from_url(url: str) -> str:
    """Read the release tag from the official, hash-pinned GitHub asset URL."""
    parsed = urllib.parse.urlsplit(url)
    prefix = "/yt-dlp/yt-dlp/releases/download/"
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        raise RuntimeError("Official yt-dlp release URL is invalid")
    if not parsed.path.startswith(prefix):
        raise RuntimeError("Official yt-dlp release path is invalid")
    parts = parsed.path[len(prefix):].split("/")
    if len(parts) != 2 or parts[1] != "yt-dlp":
        raise RuntimeError("Official yt-dlp release asset path is invalid")
    version = parts[0]
    if not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}(?:\.\d+)?", version):
        raise RuntimeError("Official yt-dlp release version is invalid")
    return version


def _sha256_file(path: Path) -> str:
    """Use Termux coreutils instead of loading OpenSSL libcrypto into Android Python."""
    result = subprocess.run(
        ["sha256sum", str(path)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "sha256sum failed").strip()[:240]
        raise RuntimeError(f"Unable to verify yt-dlp SHA-256: {detail}")
    digest = (result.stdout or "").strip().split(maxsplit=1)[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise RuntimeError("sha256sum returned an invalid SHA-256 digest")
    return digest


def update_ytdlp() -> None:
    cache_bin = _ensure_cache_bin()
    ytdlp_path = cache_bin / "yt-dlp"
    url, expected_digest, expected_size = _get_ytdlp_release_asset()
    version = _ytdlp_release_version_from_url(url)
    fd, temp_name = tempfile.mkstemp(prefix=".yt-dlp-", suffix=".tmp", dir=str(cache_bin))
    os.close(fd)
    staged = Path(temp_name)
    try:
        download_limit = expected_size if expected_size is not None else 32 * 1024 * 1024
        _download_file(url, staged, timeout=60, max_bytes=download_limit)
        actual_size = staged.stat().st_size
        if expected_size is not None and actual_size != expected_size:
            raise RuntimeError("yt-dlp artifact size does not match official release metadata")
        if actual_size < 100 * 1024 or actual_size > download_limit:
            raise RuntimeError("yt-dlp artifact size is outside the allowed range")
        if _sha256_file(staged) != expected_digest:
            raise RuntimeError("yt-dlp SHA-256 checksum does not match official release metadata")
        with staged.open("rb") as stream:
            header = stream.read(128)
        if not header.startswith(b"#!") or b"python" not in header.lower():
            raise RuntimeError("Downloaded yt-dlp artifact is not a Python executable script")
        staged.chmod(0o755)
        # Never start the downloaded Python zipapp from this multi-threaded
        # updater process. On Android/Termux that nested interpreter startup
        # can corrupt the parent allocator (Scudo SIGABRT). The official
        # release size, SHA-256 digest and Python shebang authenticate the
        # staged file. Bridge executes --version after this process exits.
        os.replace(str(staged), str(ytdlp_path))
        ytdlp_path.chmod(0o755)
        _log_step(f"yt-dlp {version} atomically installed")
    finally:
        try:
            if staged.exists():
                staged.unlink()
        except OSError:
            pass

    # FFmpeg shim – look for libffmpeg.so / ffmpeg in PATH
    ffmpeg_shim_dir = cache_bin
    ffmpeg_shim = ffmpeg_shim_dir / "ffmpeg"
    ffprobe_shim = ffmpeg_shim_dir / "ffprobe"
    # If real ffmpeg exists in PATH we are fine; otherwise try shared libs.
    def _create_shim(name: str, lib_name: str):
        if shutil.which(name):
            _log_step(f"System {name} found in PATH – no shim needed")
            return
        lib_path = shutil.which(lib_name)  # may be None
        if lib_path:
            _log_step(f"Creating shim for {name} -> {lib_path}")
            script = f"#!/usr/bin/env bash\nexec \"{lib_path}\" \"$@\""
            shim_path = ffmpeg_shim_dir / name
            shim_path.write_text(script)
            shim_path.chmod(0o755)
        else:
            _log_step(f"Warning: {name} not found and no shared lib {lib_name} – yt‑dlp may fail")
    _create_shim("ffmpeg", "ffmpeg")
    _create_shim("ffprobe", "ffprobe")
    _log_step("FFmpeg/FFprobe shim preparation complete")

# ---------------------------------------------------------------------------
# Search implementations
# ---------------------------------------------------------------------------

def _commons_metadata_text(metadata, key) -> str:
    """Read one plain-text value from a Commons extmetadata block."""
    item = metadata.get(key) if isinstance(metadata, dict) else None
    value = item.get("value") if isinstance(item, dict) else item
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", "", value))).strip()


def _commons_rights(info: dict) -> dict:
    """Return author, credit, license and attribution fields for one Commons file."""
    metadata = info.get("extmetadata") or {}
    artist = _commons_metadata_text(metadata, "Artist")
    credit_text = _commons_metadata_text(metadata, "Credit")
    uploader = str(info.get("user") or "")
    return {
        "author": artist or uploader,
        "credit": artist or credit_text or uploader or "Wikimedia Commons",
        "license": _commons_metadata_text(metadata, "LicenseShortName"),
        "licenseUrl": _commons_metadata_text(metadata, "LicenseUrl"),
        "attributionRequired": _commons_metadata_text(metadata, "AttributionRequired").lower()
        in {"true", "yes", "1"},
    }


def _search_wikimedia(query: str, limit: int):
    params = {
        "action": "query", "format": "json", "formatversion": 2,
        "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}",
        "gsrlimit": max(1, min(20, int(limit))),
        "gsrnamespace": 6, "prop": "imageinfo",
        "iiprop": "url|size|mime|mediatype|user|extmetadata",
        "iiextmetadatalanguage": "en",
        "iiextmetadatafilter": "Artist|Credit|LicenseShortName|LicenseUrl|AttributionRequired",
        "iiurlwidth": 400,
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    _log_step(f"Wikimedia search: {query}")
    raw = _curl_request(
        url, headers={"User-Agent": "ContentStudio/3.6 (Wikimedia Commons media search)"},
        timeout=15, max_bytes=4 * 1024 * 1024,
    )
    data = json.loads(raw.decode("utf-8"))
    pages = data.get("query", {}).get("pages", [])
    if isinstance(pages, dict):
        pages = list(pages.values())
    results = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        imageinfo = page.get("imageinfo") or []
        if not imageinfo or not isinstance(imageinfo[0], dict):
            continue
        img = imageinfo[0]
        media_url = str(img.get("url") or "")
        mime = str(img.get("mime") or "").lower()
        media_type = str(img.get("mediatype") or "").upper()
        parsed = urllib.parse.urlsplit(media_url)
        extension = Path(parsed.path).suffix.lower()
        if (
            parsed.scheme != "https"
            or parsed.hostname != "upload.wikimedia.org"
            or media_type != "BITMAP"
            or not mime.startswith("image/")
            or extension not in IMAGE_EXTENSIONS
        ):
            continue
        title = str(page.get("title") or "")
        source_page = "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
        rights = _commons_rights(img)
        results.append({
            "id": str(page.get("pageid")),
            "provider": "wikimedia",
            "type": "photo",
            "title": title,
            "thumbnailUrl": str(img.get("thumburl") or ""),
            "downloadUrl": media_url,
            "width": int(img.get("width") or 0),
            "height": int(img.get("height") or 0),
            "durationSec": 0,
            "format": extension.lstrip("."),
            "source": source_page,
            "sourcePageUrl": source_page,
            **rights,
        })
        if len(results) >= max(1, min(20, int(limit))):
            break
    return results


def _search_wikimedia_videos(query: str, limit: int):
    """Search keyless, freely licensed Wikimedia Commons video files."""
    params = {
        "action": "query",
        "format": "json",
        "formatversion": 2,
        "generator": "search",
        "gsrsearch": f"filetype:video {query}",
        "gsrlimit": max(1, min(20, int(limit))),
        "gsrnamespace": 6,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|mediatype|user|extmetadata",
        "iiextmetadatalanguage": "en",
        "iiextmetadatafilter": "Artist|Credit|LicenseShortName|LicenseUrl|AttributionRequired",
        "iiurlwidth": 400,
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    _log_step(f"Wikimedia Commons video search: {query}")
    raw = _curl_request(
        url,
        headers={"User-Agent": "ContentStudio/3.6 (Wikimedia Commons video search)"},
        timeout=20,
        max_bytes=4 * 1024 * 1024,
    )
    data = json.loads(raw.decode("utf-8"))
    pages = data.get("query", {}).get("pages", [])
    if isinstance(pages, dict):
        pages = list(pages.values())
    results = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        imageinfo = page.get("imageinfo") or []
        if not imageinfo or not isinstance(imageinfo[0], dict):
            continue
        info = imageinfo[0]
        media_url = str(info.get("url") or "")
        thumbnail = str(info.get("thumburl") or "")
        mime = str(info.get("mime") or "").lower()
        media_type = str(info.get("mediatype") or "").upper()
        parsed = urllib.parse.urlsplit(media_url)
        extension = Path(parsed.path).suffix.lower()
        if (
            parsed.scheme != "https"
            or parsed.hostname != "upload.wikimedia.org"
            or media_type != "VIDEO"
            or not mime.startswith("video/")
            or extension not in {".webm", ".ogv", ".ogg", ".mp4", ".mkv"}
        ):
            continue
        title = str(page.get("title") or "")
        source_page = "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
        results.append({
            "id": str(page.get("pageid") or title),
            "provider": "wikimedia",
            "type": "video",
            "title": title.removeprefix("File:"),
            "thumbnailUrl": thumbnail,
            "downloadUrl": media_url,
            "width": int(info.get("width") or 0),
            "height": int(info.get("height") or 0),
            "durationSec": _commons_duration(info),
            "source": source_page,
            "sourcePageUrl": source_page,
            **_commons_rights(info),
        })
    return results[:limit]


def _seconds_value(value: object) -> float:
    """Parse seconds from a number, a float string, or an ``H:MM:SS`` string."""
    text = str(value or "").strip()
    if not text:
        return 0.0
    token = text.split()[0]
    try:
        return round(max(0.0, float(token)), 2)
    except ValueError:
        pass
    parts = token.split(":")
    if not 1 <= len(parts) <= 3:
        return 0.0
    total = 0.0
    for part in parts:
        try:
            total = total * 60 + float(part)
        except ValueError:
            return 0.0
    return round(max(0.0, total), 2)


def _commons_duration(info: dict) -> float:
    """Read the Commons imageinfo duration in seconds; 0 when absent."""
    try:
        return round(max(0.0, float(info.get("duration") or 0)), 2)
    except (TypeError, ValueError):
        return 0.0


def _search_wikimedia_audio(query: str, limit: int):
    """Search direct audio files on Wikimedia Commons and retain attribution data."""
    params = {
        "action": "query",
        "format": "json",
        "formatversion": 2,
        "generator": "search",
        "gsrsearch": f"filetype:audio {query}",
        "gsrlimit": max(1, min(20, int(limit))),
        "gsrnamespace": 6,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|mediatype|user|extmetadata",
        "iiextmetadatalanguage": "en",
        "iiextmetadatafilter": "Artist|Credit|LicenseShortName|LicenseUrl|AttributionRequired",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    _log_step(f"Wikimedia Commons audio search: {query}")
    raw = _curl_request(
        url,
        headers={"User-Agent": "ContentStudio/3.6 (Wikimedia Commons audio search)"},
        timeout=20,
        max_bytes=4 * 1024 * 1024,
    )
    data = json.loads(raw.decode("utf-8"))
    pages = data.get("query", {}).get("pages", [])
    if isinstance(pages, dict):
        pages = list(pages.values())

    results = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        imageinfo = page.get("imageinfo") or []
        if not imageinfo or not isinstance(imageinfo[0], dict):
            continue
        info = imageinfo[0]
        media_url = str(info.get("url") or "")
        mime = str(info.get("mime") or "").lower()
        media_type = str(info.get("mediatype") or "").upper()
        parsed = urllib.parse.urlsplit(media_url)
        extension = Path(parsed.path).suffix.lower()
        if (
            parsed.scheme != "https"
            or parsed.hostname != "upload.wikimedia.org"
            or media_type != "AUDIO"
            or not mime.startswith("audio/")
            or extension not in AUDIO_EXTENSIONS
        ):
            continue

        title = str(page.get("title") or "")
        source_page = "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
        rights = _commons_rights(info)
        results.append({
            "id": str(page.get("pageid") or title),
            "provider": "wikimedia",
            "type": "audio",
            "title": title.removeprefix("File:"),
            "thumbnailUrl": "",
            "downloadUrl": media_url,
            "width": 0,
            "height": 0,
            "durationSec": _commons_duration(info),
            "license": rights["license"] or "Periksa lisensi pada halaman sumber",
            "source": source_page,
            "sourcePageUrl": source_page,
            **{k: v for k, v in rights.items() if k != "license"},
        })
    return results[:limit]








class _PublicMediaPageParser(HTMLParser):
    """Collect media references from static public-page markup and JSON-LD."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.metadata = {}
        self.candidates = []
        self.jsonld_blocks = []
        self._in_title = False
        self._in_jsonld = False
        self._media_context = []
        self._jsonld_buffer = []
        self._title_parts = []

    def _candidate(self, value, media_type, mime="", source_tag=""):
        value = str(value or "").strip()
        if not value or value.startswith(("data:", "blob:", "javascript:")):
            return
        if _is_auth_endpoint(value):
            return
        self.candidates.append({
            "url": value,
            "type": media_type,
            "mime": str(mime or "").strip().lower(),
            "tag": source_tag,
        })

    def _embedded_candidate(self, value, declared_mime, source_tag="embed"):
        """Classify iframe/embed/object sources by extension, then MIME."""
        value = str(value or "").strip()
        if not value:
            return
        try:
            extension = Path(urllib.parse.urlsplit(value).path).suffix.lower()
        except ValueError:
            extension = ""
        mime = str(declared_mime or "").strip().lower()
        media_type = ""
        if extension in AUDIO_EXTENSIONS:
            media_type = "audio"
        elif extension in VIDEO_EXTENSIONS:
            media_type = "video"
        elif extension in IMAGE_EXTENSIONS:
            media_type = "photo"
        elif mime.startswith("audio/"):
            media_type = "audio"
        elif mime.startswith("video/"):
            media_type = "video"
        elif mime.startswith("image/"):
            media_type = "photo"
        if media_type:
            self._candidate(value, media_type, mime or f"{media_type}/*", source_tag)
            return
        # An unknown player remains eligible for the correct downstream extractor.
        self._candidate(value, "video", "video/*", source_tag)
        self._candidate(value, "audio", "audio/*", source_tag)

    def handle_starttag(self, tag, attrs):
        values = {str(k).lower(): v for k, v in attrs if k}
        tag = str(tag or "").lower()
        if tag in {"audio", "video"}:
            self._media_context.append(tag)
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = str(values.get("property") or values.get("name") or values.get("itemprop") or "").strip().lower()
            content = values.get("content")
            if key and content:
                self.metadata.setdefault(key, str(content).strip())
                if key in {"og:image", "og:image:url", "twitter:image", "twitter:image:src", "image"}:
                    self._candidate(content, "photo", values.get("type") or "image/*", "meta")
                elif key in {"og:video", "og:video:url", "og:video:secure_url", "twitter:player:stream"}:
                    self._candidate(content, "video", values.get("type") or "video/*", "meta")
                elif key in {"og:audio", "og:audio:secure_url"}:
                    self._candidate(content, "audio", values.get("type") or "audio/*", "meta")
        elif tag == "link":
            rel = str(values.get("rel") or "").lower().split()
            if "image_src" in rel and values.get("href"):
                self._candidate(values["href"], "photo", values.get("type") or "image/*", "link")
        elif tag == "video":
            if values.get("src"):
                self._candidate(values["src"], "video", values.get("type") or "video/*", "video")
            if values.get("poster"):
                self._candidate(values["poster"], "photo", "image/*", "poster")
        elif tag == "audio":
            if values.get("src"):
                self._candidate(values["src"], "audio", values.get("type") or "audio/*", "audio")
        elif tag == "source":
            mime = str(values.get("type") or "").lower()
            media_type = "audio" if mime.startswith("audio/") else "video" if mime.startswith("video/") else (
                self._media_context[-1] if self._media_context else ""
            )
            if media_type and values.get("src"):
                inferred_mime = mime or ("audio/*" if media_type == "audio" else "video/*")
                self._candidate(values["src"], media_type, inferred_mime, "source")
        elif tag in {"iframe", "embed", "object"}:
            embedded_url = values.get("src") or values.get("data")
            if embedded_url:
                self._embedded_candidate(embedded_url, values.get("type") or "", "embed")
        elif tag == "img":
            if values.get("src"):
                self._candidate(values["src"], "photo", values.get("type") or "image/*", "img")
            srcset = str(values.get("srcset") or "")
            if srcset:
                entries = []
                for part in srcset.split(","):
                    bits = part.strip().split()
                    if bits:
                        score = 0.0
                        if len(bits) > 1:
                            descriptor = bits[1].lower()
                            try:
                                score = float(descriptor[:-1]) * (10000 if descriptor.endswith("w") else 1)
                            except ValueError:
                                score = 0.0
                        entries.append((score, bits[0]))
                if entries:
                    entries.sort(key=lambda entry: entry[0], reverse=True)
                    self._candidate(entries[0][1], "photo", "image/*", "srcset")
        elif tag == "script":
            if str(values.get("type") or "").split(";", 1)[0].strip().lower() == "application/ld+json":
                self._in_jsonld = True
                self._jsonld_buffer = []

    def handle_endtag(self, tag):
        tag = str(tag or "").lower()
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_jsonld:
            block = "".join(self._jsonld_buffer).strip()
            if block:
                self.jsonld_blocks.append(block)
            self._jsonld_buffer = []
            self._in_jsonld = False
        elif tag in {"audio", "video"}:
            for index in range(len(self._media_context) - 1, -1, -1):
                if self._media_context[index] == tag:
                    del self._media_context[index]
                    break

    def handle_data(self, data):
        if self._in_title:
            self._title_parts.append(data)
        if self._in_jsonld:
            if sum(len(part) for part in self._jsonld_buffer) < 2 * 1024 * 1024:
                self._jsonld_buffer.append(data)

    @property
    def title(self):
        return " ".join(" ".join(self._title_parts).split())


def _walk_jsonld_media(value, found):
    if isinstance(value, list):
        for item in value:
            _walk_jsonld_media(item, found)
        return
    if not isinstance(value, dict):
        return
    raw_types = value.get("@type") or value.get("type") or []
    if isinstance(raw_types, str):
        raw_types = [raw_types]
    type_text = " ".join(str(item).lower() for item in raw_types)
    content_url = value.get("contentUrl") or value.get("embedUrl")
    if content_url:
        encoding_format = str(value.get("encodingFormat") or "").lower()
        if "audio" in type_text or any(token in type_text for token in ("musicrecording", "musicalbum", "musicplaylist")) or encoding_format.startswith("audio/"):
            found.append({"url": content_url, "type": "audio", "mime": encoding_format or "audio/*", "tag": "jsonld"})
        elif "video" in type_text or encoding_format.startswith("video/"):
            found.append({"url": content_url, "type": "video", "mime": str(value.get("encodingFormat") or "video/*"), "tag": "jsonld"})
    images = value.get("image")
    if isinstance(images, (str, dict, list)):
        queue = images if isinstance(images, list) else [images]
        for image_value in queue:
            if isinstance(image_value, str):
                found.append({"url": image_value, "type": "photo", "mime": "image/*", "tag": "jsonld"})
            elif isinstance(image_value, dict):
                image_url = image_value.get("url") or image_value.get("contentUrl")
                if image_url:
                    found.append({"url": image_url, "type": "photo", "mime": "image/*", "tag": "jsonld"})
    for key in ("associatedMedia", "subjectOf", "mainEntity", "hasPart", "@graph"):
        if key in value:
            _walk_jsonld_media(value[key], found)


def _page_media_result(
    url: str,
    media_type: str,
    page_url: str,
    title: str,
    thumbnail: str = "",
    metadata: Optional[dict] = None,
    candidate: Optional[dict] = None,
):
    candidate = candidate or {}
    path_ext = Path(urllib.parse.urlsplit(url).path).suffix.lower()
    mime = str(candidate.get("mime") or "").lower()
    direct_extensions = {
        "photo": {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic", ".tif", ".tiff"},
        "video": {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ogv"},
        "audio": set(AUDIO_EXTENSIONS),
    }
    direct = path_ext in direct_extensions.get(media_type, set())
    if media_type == "photo" and not direct:
        return None
    metadata = metadata or {}
    credit = str(
        metadata.get("author")
        or metadata.get("article:author")
        or metadata.get("og:site_name")
        or ""
    ).strip()
    license_value = str(metadata.get("license") or "").strip()
    license_url = ""
    if license_value.lower().startswith(("https://", "http://")):
        license_url = license_value
        license_value = ""
    stable_id = uuid.uuid5(uuid.NAMESPACE_URL, url).hex
    result = {
        "id": stable_id,
        "provider": "webpage",
        "type": media_type,
        "title": title or Path(urllib.parse.urlsplit(url).path).name or page_url,
        "thumbnailUrl": thumbnail if media_type == "video" else (url if media_type == "photo" else ""),
        "downloadUrl": url,
        "width": 0,
        "height": 0,
        "durationSec": 0,
        "author": credit,
        "credit": credit,
        "source": page_url,
        "sourcePageUrl": page_url,
        "format": path_ext.lstrip("."),
    }
    if license_value:
        result["license"] = license_value
    if license_url:
        result["licenseUrl"] = license_url
    if not direct and media_type == "audio":
        result["downloadMode"] = "extract-audio"
        result["audioOnly"] = True
    elif not direct and media_type == "video":
        result["downloadMode"] = "extract-video"
    return result


def _looks_like_http_url(value: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(str(value or "").strip())
        return parsed.scheme in {"http", "https"} and bool(parsed.hostname)
    except ValueError:
        return False




def _page_url_needs_extractor(url: str, media_type: str) -> bool:
    """Return whether a page URL needs yt-dlp instead of direct-file handling."""
    if media_type not in {"audio", "video"}:
        return False
    try:
        parsed = urllib.parse.urlsplit(str(url or "").strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return False
        extension = Path(parsed.path).suffix.lower()
    except ValueError:
        return False
    direct_extensions = (
        AUDIO_EXTENSIONS
        if media_type == "audio"
        else {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ogv"}
    )
    return extension not in direct_extensions


def _extract_ytdlp_page_media(page_url: str, media_type: str, limit: int):
    """Extract public video/audio metadata from a yt-dlp-supported page.

    This never downloads media. The result points back to the original public
    page and declares the appropriate extraction mode for the shared downloader.
    """
    if media_type not in {"audio", "video"}:
        return []
    safe_url = _validate_media_download_url(str(page_url or "").strip())
    ytdlp = _require_installed_ytdlp()
    cookie_args = _ytdlp_cookie_args()
    is_youtube = _is_youtube_url(safe_url)
    attempts = _ytdlp_player_client_attempts(cookie_args) if is_youtube else [("default", [])]
    expected_video_id = _youtube_video_id_from_url(safe_url) if is_youtube else ""
    bounded_limit = max(1, min(12, int(limit or 6)))
    errors = []

    for index, (client_name, client_args) in enumerate(attempts):
        try:
            with PublicEgressProxy() as proxy:
                command_args = [
                    "--ignore-config",
                    *cookie_args,
                    *client_args,
                    "--socket-timeout", "20",
                    "--retries", "1",
                    "--extractor-retries", "1",
                    "--no-playlist",
                    "--dump-single-json",
                    "--skip-download",
                    "--no-warnings",
                    safe_url,
                ]
                command = _ytdlp_command(
                    ytdlp,
                    ["--proxy", proxy.proxy_url, *command_args],
                )
                _log_step(f"yt-dlp public page extraction using {client_name} client")
                process = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                    env=_ytdlp_proxy_environment(proxy.proxy_url),
                )
        except subprocess.TimeoutExpired as exc:
            errors.append(f"{client_name}: extractor timeout")
            if is_youtube and index + 1 < len(attempts):
                continue
            raise RuntimeError("Ekstraksi halaman media melewati batas waktu 120 detik") from exc
        except OSError as exc:
            raise RuntimeError(f"yt-dlp tidak dapat dijalankan: {str(exc)[:180]}") from exc

        diagnostic = "\n".join(
            part for part in (
                str(process.stderr or "").strip(),
                str(process.stdout or "").strip()[:300],
            ) if part
        ) or "yt-dlp tidak mengembalikan metadata"

        payload = None
        if process.stdout:
            try:
                payload = json.loads(process.stdout.strip())
            except (TypeError, ValueError):
                payload = None

        entries = payload.get("entries") if isinstance(payload, dict) else None
        if isinstance(entries, list):
            candidates = [entry for entry in entries if isinstance(entry, dict)]
        elif isinstance(payload, dict):
            candidates = [payload]
        else:
            candidates = []

        results = []
        for entry in candidates:
            if entry.get("is_live") or entry.get("live_status") in {"is_live", "is_upcoming"}:
                continue
            video_id = str(entry.get("id") or "").strip()
            if expected_video_id and video_id != expected_video_id:
                # A direct YouTube video URL must never silently resolve to a
                # different result returned by a search/playlist extractor.
                continue

            formats = entry.get("formats") if isinstance(entry.get("formats"), list) else []
            audio_formats = [
                fmt for fmt in formats
                if isinstance(fmt, dict) and str(fmt.get("acodec") or "none") != "none"
            ]
            video_formats = [
                fmt for fmt in formats
                if isinstance(fmt, dict) and str(fmt.get("vcodec") or "none") != "none"
            ]
            if media_type == "audio":
                audio_codec = str(entry.get("acodec") or "none")
                if audio_codec == "none" and not audio_formats:
                    continue
            else:
                video_codec = str(entry.get("vcodec") or "none")
                if video_codec == "none" and not video_formats:
                    continue

            title = str(entry.get("title") or entry.get("fulltitle") or "").strip()
            if not title:
                continue
            source_page = str(
                entry.get("webpage_url")
                or entry.get("original_url")
                or safe_url
            ).strip()
            thumbnail = ""
            raw_thumbnail = str(entry.get("thumbnail") or "").strip()
            if raw_thumbnail:
                try:
                    thumbnail = _validate_media_download_url(raw_thumbnail)
                except (ValueError, RuntimeError):
                    thumbnail = ""
            try:
                duration = max(0.0, float(entry.get("duration") or 0.0))
            except (TypeError, ValueError, OverflowError):
                duration = 0.0
            try:
                width = max(0, int(entry.get("width") or 0))
                height = max(0, int(entry.get("height") or 0))
            except (TypeError, ValueError, OverflowError):
                width, height = 0, 0

            stable_identity = str(entry.get("id") or uuid.uuid5(uuid.NAMESPACE_URL, safe_url).hex)
            result = {
                "id": stable_identity,
                "provider": "yt-dlp-page",
                "type": media_type,
                "title": title,
                "thumbnailUrl": thumbnail,
                "downloadUrl": safe_url,
                "width": width,
                "height": height,
                "durationSec": duration,
                "author": str(entry.get("uploader") or entry.get("creator") or entry.get("artist") or ""),
                "credit": str(entry.get("uploader") or entry.get("creator") or entry.get("artist") or ""),
                "source": source_page,
                "sourcePageUrl": source_page,
                "downloadMode": "extract-audio" if media_type == "audio" else "extract-video",
            }
            if media_type == "audio":
                result["audioOnly"] = True
            results.append(result)
            if len(results) >= bounded_limit:
                break

        if results:
            return results[:bounded_limit]

        errors.append(f"{client_name}: {diagnostic[:220]}")
        if is_youtube and index + 1 < len(attempts) and _is_retryable_ytdlp_client_error(diagnostic):
            _log_step(f"YouTube page extraction failed using {client_name}; trying {attempts[index + 1][0]}")
            continue
        break

    detail = " | ".join(errors[-2:]) if errors else "no valid media metadata"
    raise RuntimeError(f"yt-dlp tidak dapat mengekstrak media dari halaman publik: {detail[:420]}")


def _serves_html_document(url: str) -> bool:
    """Return True when a media-extension URL actually serves an HTML page.

    Wiki file pages and article links are named like media files, so the file
    extension alone must not turn an HTML document into a direct asset.
    """
    try:
        content_type = _remote_content_type(url)
    except Exception:
        return False
    return content_type.startswith(("text/html", "application/xhtml"))


def _remote_content_type(url: str, timeout: float = 12) -> str:
    """Read the response Content-Type with a HEAD request through the pinned proxy."""
    from engine.public_network import resolve_public_http_target
    resolve_public_http_target(url)
    curl_bin = shutil.which("curl")
    if not curl_bin:
        raise RuntimeError("curl tidak tersedia pada runtime Termux; instal paket curl")
    with PublicEgressProxy() as proxy:
        args = _curl_args(curl_bin, proxy.proxy_url, timeout)
        args.extend([
            "--head", "--location", "--max-redirs", "3", "--proto-redir", "=https", url,
        ])
        result = subprocess.run(
            args, capture_output=True, text=False,
            timeout=float(timeout) + 10.0, env=_curl_env(proxy.proxy_url), check=False,
        )
    if result.returncode != 0:
        raise RuntimeError(f"HEAD request gagal (curl exit {result.returncode})")
    for line in (result.stdout or b"").decode("utf-8", errors="replace").splitlines():
        if line.lower().startswith("content-type:"):
            return line.split(":", 1)[1].strip().lower()
    raise RuntimeError("Respons HEAD tanpa Content-Type")


def _search_media_page(page_url: str, media_type: str, limit: int):
    """Extract public, directly-addressed media from a web page without bypassing access controls."""
    safe_page_url = _validate_media_download_url(str(page_url or "").strip())
    parsed_page = urllib.parse.urlsplit(safe_page_url)
    page_ext = Path(parsed_page.path).suffix.lower()
    page_direct_types = {
        **{extension: "audio" for extension in AUDIO_EXTENSIONS},
        **{".mp4": "video", ".mov": "video", ".mkv": "video", ".webm": "video",
           ".avi": "video", ".m4v": "video", ".ogv": "video"},
        **{".jpg": "photo", ".jpeg": "photo", ".png": "photo", ".webp": "photo",
           ".gif": "photo", ".bmp": "photo", ".heic": "photo", ".tif": "photo", ".tiff": "photo"},
    }
    if page_ext in page_direct_types and not _serves_html_document(safe_page_url):
        direct_type = page_direct_types[page_ext]
        if direct_type == media_type:
            item = _page_media_result(
                safe_page_url, direct_type, safe_page_url,
                Path(parsed_page.path).name, candidate={"mime": ""},
            )
            return [item] if item else []
        if media_type == "audio" and direct_type == "video":
            return _extract_ytdlp_page_media(safe_page_url, "audio", limit)
        return []

    _log_step(f"Extracting public media references from page: {parsed_page.hostname}")
    try:
        raw = _curl_request(
            safe_page_url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; ContentStudioMedia/3.6)"},
            timeout=25,
            max_bytes=4 * 1024 * 1024,
        )
    except Exception as page_error:
        if media_type in {"audio", "video"}:
            try:
                extracted = _extract_ytdlp_page_media(safe_page_url, media_type, limit)
                if extracted:
                    return extracted
            except Exception as extractor_error:
                raise RuntimeError(
                    f"Halaman publik tidak dapat dibaca sebagai HTML ({str(page_error)[:160]}); "
                    f"extractor juga gagal: {str(extractor_error)[:240]}"
                ) from extractor_error
        raise
    document = raw.decode("utf-8", errors="replace")
    parser = _PublicMediaPageParser()
    try:
        parser.feed(document)
        parser.close()
    except Exception as exc:
        raise RuntimeError(f"Halaman media tidak dapat diparse: {str(exc)[:180]}") from exc

    candidates = list(parser.candidates)
    for block in parser.jsonld_blocks[:30]:
        try:
            _walk_jsonld_media(json.loads(block), candidates)
        except (TypeError, ValueError):
            continue

    title = (
        parser.metadata.get("og:title")
        or parser.metadata.get("twitter:title")
        or parser.title
        or ""
    )
    if not title:
        # Pages without a <title> can still name the asset in JSON-LD metadata.
        for candidate in candidates:
            candidate_title = str(candidate.get("title") or "").strip()
            if candidate_title:
                title = candidate_title
                break
    thumbnail_candidate = ""
    for candidate in candidates:
        if candidate.get("type") != "photo":
            continue
        raw_thumbnail = urllib.parse.urljoin(safe_page_url, str(candidate.get("url") or ""))
        try:
            thumbnail_candidate = _validate_media_download_url(raw_thumbnail)
            break
        except (ValueError, RuntimeError):
            continue
    results = []
    seen = set()
    for candidate in candidates[:40]:
        if not isinstance(candidate, dict) or candidate.get("type") != media_type:
            continue
        raw_url = str(candidate.get("url") or "").strip()
        if not raw_url:
            continue
        resolved_url = urllib.parse.urljoin(safe_page_url, raw_url)
        try:
            safe_asset_url = _validate_media_download_url(resolved_url)
        except (ValueError, RuntimeError):
            continue
        if safe_asset_url in seen:
            continue
        seen.add(safe_asset_url)
        result = _page_media_result(
            safe_asset_url,
            media_type,
            safe_page_url,
            title,
            thumbnail_candidate,
            parser.metadata,
            candidate,
        )
        if not result:
            continue
        results.append(result)
        if len(results) >= max(1, min(12, int(limit or 6))):
            break

    if not results and media_type in {"audio", "video"}:
        try:
            extracted = _extract_ytdlp_page_media(safe_page_url, media_type, limit)
            if extracted:
                return extracted
        except Exception as exc:
            raise RuntimeError(
                f"Metadata HTML halaman tidak menemukan media {media_type}; "
                f"extractor halaman juga gagal: {str(exc)[:320]}"
            ) from exc
    if not results:
        raise RuntimeError(
            f"Halaman tidak menyediakan URL media {media_type} yang dapat diambil melalui metadata publik."
        )
    return results





def _search_openverse(query: str, media_type: str, limit: int):
    """Search Openverse's anonymous API for images or audio; no API key is required."""
    clean_query = " ".join(str(query or "").split())
    if not clean_query or len(clean_query) > 200:
        if not clean_query:
            return []
        raise ValueError("Kueri Openverse maksimal 200 karakter")
    if media_type not in {"photo", "audio"}:
        raise ValueError("Openverse adapter hanya mendukung foto dan audio")
    bounded_limit = max(1, min(12, int(limit or 6)))
    endpoint = "images" if media_type == "photo" else "audio"
    params = urllib.parse.urlencode({
        "q": clean_query,
        "page": "1",
        "page_size": str(bounded_limit),
    })
    url = f"https://api.openverse.org/v1/{endpoint}/?{params}"
    _log_step(f"Openverse {media_type} search: {clean_query}")
    raw = _curl_request(
        url,
        headers={"User-Agent": "ContentStudio/3.6 (Openverse public media search)"},
        timeout=25,
        max_bytes=5 * 1024 * 1024,
    )
    payload = json.loads(raw.decode("utf-8"))
    rows = payload.get("results", []) if isinstance(payload, dict) else []
    if not isinstance(rows, list):
        raise RuntimeError("Openverse mengembalikan struktur hasil yang tidak valid")

    results = []
    seen = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        raw_url = str(item.get("url") or "").strip()
        if not raw_url.startswith(("https://", "http://")):
            continue
        try:
            download_url = _validate_media_download_url(raw_url)
        except (ValueError, RuntimeError):
            continue
        if download_url in seen:
            continue
        seen.add(download_url)
        path_ext = Path(urllib.parse.urlsplit(download_url).path).suffix.lower()
        filetype = str(item.get("filetype") or "").lower().lstrip(".")
        if media_type == "audio":
            extension = path_ext or (("." + filetype) if "." not in filetype else filetype)
            if path_ext not in AUDIO_EXTENSIONS and ("." + filetype) not in AUDIO_EXTENSIONS:
                # Some sources omit file extensions from URLs; preserve those only
                # when Openverse explicitly identifies an audio filetype.
                if not filetype or filetype in {"unknown", "none"}:
                    continue
        creator = str(item.get("creator") or "").strip()
        credit = str(item.get("attribution") or creator).strip()
        source_page = str(item.get("foreign_landing_url") or item.get("detail_url") or "").strip()
        license_name = str(item.get("license") or "").strip()
        license_url = str(item.get("license_url") or "").strip()
        thumbnail = str(item.get("thumbnail") or "").strip()
        try:
            # Openverse audio duration is reported in milliseconds.
            duration = round(max(0.0, float(item.get("duration") or 0.0)) / 1000, 2)
        except (TypeError, ValueError, OverflowError):
            duration = 0.0
        try:
            width = max(0, int(item.get("width") or 0))
            height = max(0, int(item.get("height") or 0))
        except (TypeError, ValueError, OverflowError):
            width, height = 0, 0
        try:
            size_bytes = max(0, int(item.get("filesize") or 0))
        except (TypeError, ValueError, OverflowError):
            size_bytes = 0

        result = {
            "id": str(item.get("id") or uuid.uuid5(uuid.NAMESPACE_URL, download_url).hex),
            "provider": "openverse",
            "type": media_type,
            "title": str(item.get("title") or Path(urllib.parse.urlsplit(download_url).path).name or clean_query),
            "thumbnailUrl": thumbnail,
            "downloadUrl": download_url,
            "width": width,
            "height": height,
            "durationSec": duration,
            "author": creator,
            "credit": credit,
            "source": source_page,
            "sourcePageUrl": source_page,
            "license": license_name,
            "licenseUrl": license_url,
            "attribution": str(item.get("attribution") or ""),
            "sizeBytes": size_bytes,
            "format": filetype or path_ext.lstrip("."),
        }
        if media_type == "audio" and path_ext not in AUDIO_EXTENSIONS:
            result["downloadMode"] = "extract-audio"
            result["audioOnly"] = True
        results.append(result)
        if len(results) >= bounded_limit:
            break
    return results



def _search_archive_audio(query: str, limit: int):
    """Search public Internet Archive audio metadata and return direct audio renditions."""
    clean_query = " ".join(str(query or "").split())
    if not clean_query:
        return []
    bounded_limit = max(1, min(12, int(limit or 6)))
    params = [
        ("q", f"({clean_query}) AND mediatype:audio"),
        ("fl[]", "identifier"),
        ("fl[]", "title"),
        ("fl[]", "creator"),
        ("rows", str(min(36, bounded_limit * 4))),
        ("page", "1"),
        ("output", "json"),
    ]
    search_url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
    _log_step(f"Internet Archive audio search: {clean_query}")
    raw = _curl_request(
        search_url,
        headers={"User-Agent": "ContentStudio/3.6 (Internet Archive audio search)"},
        timeout=25,
        max_bytes=4 * 1024 * 1024,
    )
    payload = json.loads(raw.decode("utf-8"))
    response = payload.get("response") if isinstance(payload, dict) else None
    docs = response.get("docs", []) if isinstance(response, dict) else []
    if not isinstance(docs, list):
        raise RuntimeError("Internet Archive mengembalikan hasil pencarian audio yang tidak valid")

    format_rank = {
        ".mp3": 0, ".m4a": 1, ".ogg": 2, ".opus": 3,
        ".flac": 4, ".wav": 5, ".aac": 6,
    }
    results = []
    errors = []
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        identifier = str(doc.get("identifier") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,160}", identifier):
            continue

        metadata_url = "https://archive.org/metadata/" + urllib.parse.quote(identifier, safe="")
        try:
            metadata_raw = _curl_request(
                metadata_url,
                headers={"User-Agent": "ContentStudio/3.6 (Internet Archive audio metadata)"},
                timeout=20,
                max_bytes=8 * 1024 * 1024,
            )
            item = json.loads(metadata_raw.decode("utf-8"))
        except Exception as exc:
            errors.append(f"{identifier}: {str(exc)[:160]}")
            continue

        if not isinstance(item, dict):
            errors.append(f"{identifier}: metadata tidak valid")
            continue
        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        file_entries = item.get("files") if isinstance(item.get("files"), list) else []
        candidates = []
        for entry in file_entries:
            if not isinstance(entry, dict):
                continue
            filename = str(entry.get("name") or "")
            parts = filename.replace("\\", "/").split("/")
            extension = Path(filename).suffix.lower()
            if (
                extension not in AUDIO_EXTENSIONS
                or not filename
                or filename.startswith("__")
                or any(part in {"", ".", ".."} for part in parts)
                or any(ord(char) < 32 or ord(char) == 127 for char in filename)
            ):
                continue
            candidates.append(entry)
        if not candidates:
            continue

        def candidate_size(entry):
            try:
                return int(entry.get("size") or 0)
            except (TypeError, ValueError, OverflowError):
                return 0

        candidates.sort(key=lambda entry: (
            format_rank.get(Path(str(entry.get("name") or "")).suffix.lower(), 99),
            0 if str(entry.get("source") or "").lower() == "original" else 1,
            candidate_size(entry) if candidate_size(entry) > 0 else 2**63,
        ))
        chosen = candidates[0]
        filename = str(chosen.get("name") or "")
        direct_url = (
            "https://archive.org/download/"
            + urllib.parse.quote(identifier, safe="")
            + "/"
            + urllib.parse.quote(filename, safe="/")
        )
        source_page = "https://archive.org/details/" + urllib.parse.quote(identifier, safe="")

        creator = metadata.get("creator") or doc.get("creator") or ""
        if isinstance(creator, list):
            creator = ", ".join(str(value).strip() for value in creator if str(value).strip())
        creator = str(creator or "").strip()
        rights = metadata.get("rights") or metadata.get("license") or ""
        license_url = metadata.get("licenseurl") or metadata.get("license_url") or ""
        # Item metadata often omits the length; the chosen file carries it.
        duration = (
            _seconds_value(metadata.get("length") or metadata.get("runtime"))
            or _seconds_value(chosen.get("length"))
        )

        results.append({
            "id": identifier,
            "provider": "archive.org",
            "type": "audio",
            "title": str(metadata.get("title") or doc.get("title") or filename),
            "thumbnailUrl": "",
            "downloadUrl": direct_url,
            "width": 0,
            "height": 0,
            "durationSec": duration,
            "author": creator,
            "credit": creator or "Internet Archive",
            "license": str(rights or "Periksa ketentuan pada halaman sumber"),
            "licenseUrl": str(license_url or ""),
            "attributionRequired": None,
            "sizeBytes": candidate_size(chosen),
            "format": Path(filename).suffix.lower().lstrip("."),
            "source": source_page,
            "sourcePageUrl": source_page,
        })
        if len(results) >= bounded_limit:
            break

    if not results and errors:
        raise RuntimeError("Metadata audio Internet Archive gagal: " + "; ".join(errors[:3]))
    return results[:bounded_limit]






def _search_archive_videos(query: str, limit: int):
    """Search Internet Archive Movies and return validated direct video renditions."""
    clean_query = " ".join(str(query or "").split())
    if not clean_query:
        return []
    bounded_limit = max(1, min(12, int(limit or 6)))
    params = [
        ("q", f"({clean_query}) AND mediatype:movies"),
        ("fl[]", "identifier"),
        ("fl[]", "title"),
        ("fl[]", "creator"),
        ("rows", str(min(36, bounded_limit * 4))),
        ("page", "1"),
        ("output", "json"),
    ]
    search_url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
    _log_step(f"Internet Archive Movies search: {clean_query}")
    raw = _curl_request(
        search_url,
        headers={"User-Agent": "ContentStudio/3.6 (Internet Archive Movies search)"},
        timeout=25,
        max_bytes=4 * 1024 * 1024,
    )
    payload = json.loads(raw.decode("utf-8"))
    response = payload.get("response") if isinstance(payload, dict) else None
    docs = response.get("docs", []) if isinstance(response, dict) else []
    if not isinstance(docs, list):
        raise RuntimeError("Internet Archive mengembalikan hasil pencarian video yang tidak valid")

    format_rank = {
        ".mp4": 0, ".webm": 1, ".m4v": 2, ".mkv": 3,
        ".ogv": 4, ".mov": 5, ".avi": 6,
    }
    results = []
    errors = []
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        identifier = str(doc.get("identifier") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,160}", identifier):
            continue
        metadata_url = "https://archive.org/metadata/" + urllib.parse.quote(identifier, safe="")
        try:
            metadata_raw = _curl_request(
                metadata_url,
                headers={"User-Agent": "ContentStudio/3.6 (Internet Archive video metadata)"},
                timeout=20,
                max_bytes=8 * 1024 * 1024,
            )
            item = json.loads(metadata_raw.decode("utf-8"))
        except Exception as exc:
            errors.append(f"{identifier}: {str(exc)[:160]}")
            continue
        if not isinstance(item, dict):
            errors.append(f"{identifier}: metadata tidak valid")
            continue

        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        file_entries = item.get("files") if isinstance(item.get("files"), list) else []
        candidates = []
        for entry in file_entries:
            if not isinstance(entry, dict):
                continue
            filename = str(entry.get("name") or "")
            parts = filename.replace("\\", "/").split("/")
            extension = Path(filename).suffix.lower()
            if (
                extension not in format_rank
                or not filename
                or filename.startswith("__")
                or any(part in {"", ".", ".."} for part in parts)
                or any(ord(char) < 32 or ord(char) == 127 for char in filename)
            ):
                continue
            candidates.append(entry)
        if not candidates:
            continue

        def candidate_size(entry):
            try:
                return int(entry.get("size") or 0)
            except (TypeError, ValueError, OverflowError):
                return 0

        candidates.sort(key=lambda entry: (
            format_rank.get(Path(str(entry.get("name") or "")).suffix.lower(), 99),
            0 if str(entry.get("source") or "").lower() == "original" else 1,
            candidate_size(entry) if candidate_size(entry) > 0 else 2**63,
        ))
        chosen = candidates[0]
        filename = str(chosen.get("name") or "")
        direct_url = (
            "https://archive.org/download/"
            + urllib.parse.quote(identifier, safe="")
            + "/"
            + urllib.parse.quote(filename, safe="/")
        )
        source_page = "https://archive.org/details/" + urllib.parse.quote(identifier, safe="")

        creator = metadata.get("creator") or doc.get("creator") or ""
        if isinstance(creator, list):
            creator = ", ".join(str(value).strip() for value in creator if str(value).strip())
        creator = str(creator or "").strip()
        rights = metadata.get("rights") or metadata.get("license") or ""
        license_url = metadata.get("licenseurl") or metadata.get("license_url") or ""
        duration = 0.0
        try:
            duration = max(0.0, float(str(metadata.get("runtime") or metadata.get("length") or 0).split()[0]))
        except (TypeError, ValueError, OverflowError):
            pass
        try:
            width = max(0, int(metadata.get("width") or 0))
            height = max(0, int(metadata.get("height") or 0))
        except (TypeError, ValueError, OverflowError):
            width, height = 0, 0

        results.append({
            "id": identifier,
            "provider": "archive.org",
            "type": "video",
            "title": str(metadata.get("title") or doc.get("title") or filename),
            "thumbnailUrl": "",
            "downloadUrl": direct_url,
            "width": width,
            "height": height,
            "durationSec": duration,
            "author": creator,
            "credit": creator or "Internet Archive",
            "license": str(rights or "Periksa ketentuan pada halaman sumber"),
            "licenseUrl": str(license_url or ""),
            "attributionRequired": None,
            "sizeBytes": candidate_size(chosen),
            "format": Path(filename).suffix.lower().lstrip("."),
            "source": source_page,
            "sourcePageUrl": source_page,
        })
        if len(results) >= bounded_limit:
            break

    if not results and errors:
        raise RuntimeError("Metadata video Internet Archive gagal: " + "; ".join(errors[:3]))
    return results[:bounded_limit]



def _search_ytdlp_audio(query: str, limit: int):
    """Find YouTube candidates for audio-only extraction via the shared downloader."""
    videos = _search_ytdlp(query, limit)
    results = []
    for item in videos:
        if not isinstance(item, dict):
            continue
        source_url = str(item.get("downloadUrl") or item.get("source") or "").strip()
        if not _is_youtube_url(source_url) or not _youtube_video_id_from_url(source_url):
            continue
        result = dict(item)
        result.update({
            "provider": "youtube",
            "type": "audio",
            "downloadUrl": source_url,
            "source": source_url,
            "sourcePageUrl": str(item.get("sourcePageUrl") or source_url),
            "downloadMode": "extract-audio",
            "audioOnly": True,
        })
        results.append(result)
        if len(results) >= max(1, min(12, int(limit or 6))):
            break
    return results


def _search_pexels(query: str, limit: int, key: str):
    url = f"https://api.pexels.com/v1/search?query={urllib.parse.quote(query)}&per_page={limit}"
    _log_step("Pexels search")
    raw = _curl_request(
        url, headers={"Authorization": key, "User-Agent": "ContentStudio/3.6 (Pexels stock search)"},
        timeout=15, max_bytes=4 * 1024 * 1024,
    )
    data = json.loads(raw.decode("utf-8"))
    results = []
    for photo in data.get("photos", []):
        results.append({
            "id": str(photo.get("id")), "provider": "pexels", "type": "photo",
            "title": photo.get("url", ""), "thumbnailUrl": photo.get("src", {}).get("medium", ""),
            "downloadUrl": photo.get("src", {}).get("original", ""), "width": photo.get("width", 0),
            "height": photo.get("height", 0), "durationSec": 0, "author": photo.get("photographer", ""),
            "credit": photo.get("photographer", "Pexels"),
            "source": photo.get("url", ""),
            "sourcePageUrl": photo.get("url", ""),
        })
    return results[:limit]


def _search_pexels_videos(query: str, limit: int, key: str, orientation: str = "all"):
    """Search the official Pexels video API and select a bounded MP4 rendition."""
    params = {"query": query, "per_page": max(1, min(80, int(limit)))}
    if orientation in {"portrait", "landscape", "square"}:
        params["orientation"] = orientation
    url = "https://api.pexels.com/v1/videos/search?" + urllib.parse.urlencode(params)
    _log_step("Pexels video search")
    raw = _curl_request(
        url,
        headers={"Authorization": key, "User-Agent": "ContentStudio/3.6 (Pexels video search)"},
        timeout=20,
        max_bytes=4 * 1024 * 1024,
    )
    data = json.loads(raw.decode("utf-8"))
    results = []
    for video in data.get("videos") or []:
        if not isinstance(video, dict):
            continue
        files = [
            item for item in (video.get("video_files") or [])
            if isinstance(item, dict)
            and str(item.get("file_type") or "").lower() == "video/mp4"
            and str(item.get("link") or "").startswith("https://")
            and int(item.get("width") or 0) > 0
            and int(item.get("height") or 0) > 0
        ]
        if not files:
            continue
        hd = [
            item for item in files
            if int(item.get("width") or 0) * int(item.get("height") or 0) <= 1920 * 1080
        ]
        selected = max(
            hd or files,
            key=lambda item: int(item.get("width") or 0) * int(item.get("height") or 0),
        )
        results.append({
            "id": str(video.get("id") or ""),
            "provider": "pexels",
            "type": "video",
            "title": str(video.get("url") or f"Pexels video {video.get('id') or ''}"),
            "thumbnailUrl": str(video.get("image") or ""),
            "downloadUrl": str(selected.get("link") or ""),
            "width": int(selected.get("width") or 0),
            "height": int(selected.get("height") or 0),
            "durationSec": int(video.get("duration") or 0),
            "author": str((video.get("user") or {}).get("name") or ""),
            "credit": str((video.get("user") or {}).get("name") or "Pexels"),
            "source": str(video.get("url") or ""),
            "sourcePageUrl": str(video.get("url") or ""),
        })
    return results[:limit]


def _search_pixabay(query: str, limit: int, key: str):
    params = {"key": key, "q": query, "per_page": limit, "image_type": "photo"}
    url = "https://pixabay.com/api/?" + urllib.parse.urlencode(params)
    _log_step("Pixabay search")
    raw = _curl_request(
        url, headers={"User-Agent": "ContentStudio/3.6 (Pixabay stock search)"},
        timeout=15, max_bytes=4 * 1024 * 1024,
    )
    data = json.loads(raw.decode("utf-8"))
    results = []
    for hit in data.get("hits", []):
        results.append({
            "id": str(hit.get("id")), "provider": "pixabay", "type": "photo",
            "title": hit.get("tags", ""), "thumbnailUrl": hit.get("previewURL", ""),
            "downloadUrl": hit.get("largeImageURL", ""), "width": hit.get("imageWidth", 0),
            "height": hit.get("imageHeight", 0), "durationSec": 0, "author": hit.get("user", ""),
            "credit": hit.get("user", "Pixabay"),
            "source": hit.get("pageURL", ""),
            "sourcePageUrl": hit.get("pageURL", ""),
        })
    return results[:limit]

def _search_pixabay_videos(query: str, limit: int, key: str):
    """Search Pixabay's public video endpoint and prefer its medium MP4 rendition."""
    params = {
        "key": key,
        "q": query,
        "per_page": max(3, min(200, int(limit))),
        "safesearch": "true",
    }
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode(params)
    _log_step("Pixabay video search")
    raw = _curl_request(
        url,
        headers={"User-Agent": "ContentStudio/3.6 (Pixabay video search)"},
        timeout=20,
        max_bytes=4 * 1024 * 1024,
    )
    data = json.loads(raw.decode("utf-8"))
    results = []
    for hit in data.get("hits") or []:
        if not isinstance(hit, dict):
            continue
        renditions = hit.get("videos") or {}
        selected = None
        for quality in ("medium", "small", "large", "tiny"):
            candidate = renditions.get(quality) or {}
            link = str(candidate.get("url") or "")
            if (
                link.startswith("https://")
                and int(candidate.get("width") or 0) > 0
                and int(candidate.get("height") or 0) > 0
            ):
                selected = candidate
                break
        if not selected:
            continue
        results.append({
            "id": str(hit.get("id") or ""),
            "provider": "pixabay",
            "type": "video",
            "title": str(hit.get("tags") or ""),
            "thumbnailUrl": str(selected.get("thumbnail") or ""),
            "downloadUrl": str(selected.get("url") or ""),
            "width": int(selected.get("width") or 0),
            "height": int(selected.get("height") or 0),
            "durationSec": int(hit.get("duration") or 0),
            "author": str(hit.get("user") or ""),
            "credit": str(hit.get("user") or "Pixabay"),
            "source": str(hit.get("pageURL") or ""),
            "sourcePageUrl": str(hit.get("pageURL") or ""),
        })
    return results[:limit]



def _require_installed_ytdlp() -> Path:
    """Use the verified per-user update first, then the pinned runtime package."""
    cached = _ensure_cache_bin() / "yt-dlp"
    if cached.is_file() and os.access(cached, os.X_OK):
        return cached

    # Debian runtime ships yt-dlp as a package so first-run acquisition does
    # not depend on a separate network update. Termux can also provide it in
    # PATH; the authenticated Bridge keeps its verified cache copy preferred.
    system_path = shutil.which("yt-dlp")
    if system_path:
        system = Path(system_path)
        if system.is_file() and os.access(system, os.X_OK):
            return system.resolve()

    raise RuntimeError(
        "yt-dlp belum tersedia pada runtime; pasang paket yt-dlp atau jalankan pembaruan melalui Bridge."
    )

def _ytdlp_command(ytdlp: Path, arguments: list) -> list:
    """Run the verified Python zipapp with this interpreter, bypassing shebang dispatch.

    Both the verified release zipapp and Debian/Termux package scripts are
    Python entry points. Launching them through the active interpreter avoids
    shebang interception and keeps the same code path across runtime backends.
    """
    interpreter = sys.executable
    if not interpreter or not os.path.isabs(interpreter):
        raise RuntimeError("Python interpreter path is unavailable for yt-dlp")
    return [interpreter, str(ytdlp), *arguments]


# Keep yt-dlp's maintained client set as the first choice. YouTube changes
# client availability frequently; only try alternate public clients after a
# client-specific challenge/format failure. Authenticated cookies select
# yt-dlp's own authenticated default clients and must never be overridden.
_YTDLP_PUBLIC_PLAYER_CLIENT_FALLBACKS = ("mweb", "ios_producer")


def _ytdlp_player_client_attempts(cookie_args: list) -> list:
    attempts = [("default", [])]
    if cookie_args:
        return attempts
    for client in _YTDLP_PUBLIC_PLAYER_CLIENT_FALLBACKS:
        attempts.append((
            client,
            ["--extractor-args", f"youtube:player_client={client}"],
        ))
    return attempts


def _is_retryable_ytdlp_client_error(detail: str) -> bool:
    lowered = str(detail or "").lower()
    challenge = (
        "sign in to confirm" in lowered
        and (
            "not a bot" in lowered
            or "confirm you're human" in lowered
            or "confirm you are human" in lowered
            or "confirm you're a human" in lowered
            or "confirm you are a human" in lowered
        )
    )
    format_error = any(phrase in lowered for phrase in (
        "no video formats found",
        "requested format is not available",
        "requested format not available",
        "this video is not available",
        "http error 403",
        "http error 410",
    ))
    unavailable = (
        "video unavailable" in lowered
        or "this content isn't available" in lowered
        or "this content isn’t available" in lowered
    )
    return challenge or format_error or unavailable


def _is_youtube_url(url: str) -> bool:
    try:
        host = (urllib.parse.urlsplit(str(url or "")).hostname or "").lower().rstrip(".")
    except ValueError:
        return False
    return host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com")


def _youtube_video_id_from_url(url: str) -> str:
    """Extract one canonical 11-character video ID from supported YouTube URL forms."""
    try:
        parsed = urllib.parse.urlsplit(str(url or ""))
        host = (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/", 1)[0]
    elif host == "youtube.com" or host.endswith(".youtube.com"):
        if parsed.path.rstrip("/") == "/watch":
            candidate = (urllib.parse.parse_qs(parsed.query).get("v") or [""])[0]
        else:
            match = re.match(r"^/(?:shorts|embed|live|v)/([^/]+)", parsed.path)
            candidate = match.group(1) if match else ""
    else:
        candidate = ""
    candidate = str(candidate or "").strip()
    return candidate if re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate) else ""


def _ytdlp_proxy_environment(proxy_url: str) -> dict:
    env = os.environ.copy()
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env[key] = proxy_url
    env["NO_PROXY"] = ""
    env["no_proxy"] = ""
    return env


def _search_ytdlp(query: str, limit: int):
    """Search YouTube with current yt-dlp defaults and bounded public-client fallbacks."""
    ytdlp = _require_installed_ytdlp()
    cookie_args = _ytdlp_cookie_args()
    attempts = _ytdlp_player_client_attempts(cookie_args)
    errors = []

    for index, (client_name, client_args) in enumerate(attempts):
        try:
            with PublicEgressProxy() as proxy:
                safe_args = [
                    "--ignore-config",
                    "--ignore-errors",
                    *cookie_args,
                    *client_args,
                    "--socket-timeout", "20",
                    "--retries", "1",
                    "--extractor-retries", "1",
                    f"ytsearch{limit}:{query}",
                    "--dump-json",
                    "--skip-download",
                    "--no-warnings",
                ]
                cmd = _ytdlp_command(ytdlp, ["--proxy", proxy.proxy_url, *safe_args])
                _log_step(f"yt-dlp search using {client_name} client")
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                    env=_ytdlp_proxy_environment(proxy.proxy_url),
                )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Pencarian yt-dlp melewati batas waktu 120 detik") from exc

        stderr = (proc.stderr or "").strip()
        stdout = (proc.stdout or "").strip()
        diagnostic = "\n".join(part for part in (stderr, stdout) if part) or "unknown error"
        results = []
        # --ignore-errors usually lets yt-dlp continue after an unavailable
        # search result. Keep a second safety net: a playlist can still exit
        # non-zero after emitting valid JSON lines for other videos. Those
        # verified entries must not be discarded because one candidate failed.
        for line in (proc.stdout or "").splitlines():
            try:
                entry = json.loads(line)
                if not isinstance(entry, dict) or not entry.get("id"):
                    continue
                video_id = str(entry.get("id") or "")
                if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
                    continue
                results.append({
                    "id": video_id,
                    "provider": "yt-dlp",
                    "type": "video",
                    "title": entry.get("title", ""),
                    "thumbnailUrl": entry.get("thumbnail", ""),
                    "downloadUrl": f"https://www.youtube.com/watch?v={video_id}",
                    "width": 0,
                    "height": 0,
                    "durationSec": entry.get("duration", 0),
                    "author": entry.get("uploader", ""),
                    "credit": entry.get("uploader", "YouTube"),
                    "source": f"https://www.youtube.com/watch?v={video_id}",
                    "sourcePageUrl": f"https://www.youtube.com/watch?v={video_id}",
                })
            except (TypeError, ValueError):
                continue
        if results:
            if proc.returncode != 0:
                _log_step(
                    f"yt-dlp {client_name} returned {len(results)} usable YouTube result(s) "
                    "alongside unavailable candidates; retaining the verified results"
                )
            return results[:limit]
        if proc.returncode == 0 and not diagnostic:
            return []

        errors.append((client_name, diagnostic[:240]))
        has_fallback = index + 1 < len(attempts)
        if has_fallback and _is_retryable_ytdlp_client_error(diagnostic):
            _log_step(f"YouTube client {client_name} ditolak; mencoba fallback {attempts[index + 1][0]}")
            continue
        break

    attempted = ", ".join(name for name, _ in attempts[:len(errors)])
    detail = errors[-1][1] if errors else "unknown error"
    raise RuntimeError(
        f"Pencarian YouTube gagal setelah client {attempted or 'default'}: {detail[:240]}"
    )

def extract_youtube_metadata(url: str, limit: int = 8, timeout: float = 20.0) -> dict:
    """Extract YouTube metadata through the same private-cookie and pinned-egress path as media search.

    This intentionally launches the verified zipapp through this interpreter instead of
    importing yt_dlp in the Android parent process (which can load Python TLS/libcrypto).
    """
    clean_url = str(url or "").strip()
    try:
        parsed = urllib.parse.urlsplit(clean_url)
    except ValueError as exc:
        raise ValueError("URL YouTube tidak valid") from exc
    if parsed.scheme not in {"http", "https"} or not _is_youtube_url(clean_url):
        raise ValueError("URL harus berupa HTTP(S) YouTube yang valid")
    # Apply the same credential, control-character, port and public-address
    # validation as the download path before passing the URL to yt-dlp.
    clean_url = _validate_media_download_url(clean_url)

    bounded_limit = max(1, min(50, int(limit or 8)))
    fetch_count = max(bounded_limit * 3, 20)
    bounded_timeout = max(5.0, min(20.0, float(timeout or 20.0)))
    ytdlp = _require_installed_ytdlp()
    cookie_args = _ytdlp_cookie_args()
    attempts = _ytdlp_player_client_attempts(cookie_args)
    errors = []

    for index, (client_name, client_args) in enumerate(attempts):
        try:
            with PublicEgressProxy() as proxy:
                safe_args = [
                    "--ignore-config",
                    "--ignore-errors",
                    *cookie_args,
                    *client_args,
                    "--flat-playlist",
                    "--dump-single-json",
                    "--playlist-end", str(fetch_count),
                    "--no-warnings",
                    "--socket-timeout", str(int(max(5.0, bounded_timeout / 2))),
                    "--retries", "1",
                    "--extractor-retries", "1",
                    clean_url,
                ]
                command = _ytdlp_command(ytdlp, ["--proxy", proxy.proxy_url, *safe_args])
                _log_step(f"yt-dlp metadata extraction using {client_name} client")
                process = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=bounded_timeout,
                    check=False,
                    env=_ytdlp_proxy_environment(proxy.proxy_url),
                )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Ekstraksi metadata YouTube melewati batas waktu {int(bounded_timeout)} detik"
            ) from exc
        except OSError as exc:
            raise RuntimeError(f"Gagal menjalankan yt-dlp metadata extractor: {exc}") from exc

        stdout = (process.stdout or "").strip()
        stderr = (process.stderr or "").strip()
        diagnostic = "\n".join(part for part in (stderr, stdout) if part) or (
            f"yt-dlp keluar dengan kode {process.returncode}"
        )
        raw_data = None
        if stdout:
            try:
                candidate = json.loads(stdout)
                if isinstance(candidate, dict):
                    raw_data = candidate
            except (TypeError, ValueError):
                raw_data = None

        if raw_data is not None:
            entries = raw_data.get("entries") or []
            # Keep valid partial playlist metadata when yt-dlp reports one
            # unavailable candidate with a non-zero exit code.
            if process.returncode == 0 or entries or raw_data.get("id"):
                return raw_data

        errors.append((client_name, diagnostic[:240]))
        has_fallback = index + 1 < len(attempts)
        if has_fallback and _is_retryable_ytdlp_client_error(diagnostic):
            _log_step(
                f"YouTube metadata client {client_name} ditolak; "
                f"mencoba fallback {attempts[index + 1][0]}"
            )
            continue
        break

    attempted = ", ".join(name for name, _ in errors) or "default"
    detail = errors[-1][1] if errors else "unknown error"
    raise RuntimeError(
        f"Ekstraksi metadata YouTube gagal setelah client {attempted}: {detail[:240]}"
    )


def _format_media_search_failure(errors) -> str:
    """Return safe, actionable diagnostics when every attempted source failed."""
    messages = []
    for source, error in (errors or [])[:3]:
        detail = str(error or "").strip()
        lowered = detail.lower()
        if source == "ytdlp" and "sign in to confirm" in lowered and (
            "not a bot" in lowered
            or "confirm you're human" in lowered
            or "confirm you are human" in lowered
        ):
            messages.append(
                "[youtube] Sign in to confirm you're not a bot. "
                "YouTube membatasi akses anonim; periksa atau impor ulang cookies.txt "
                "format Netscape melalui Pengaturan > Akses YouTube."
            )
        else:
            messages.append(f"{source}: {detail[:220] or type(error).__name__}")
    return "Pencarian media gagal: " + " | ".join(messages)


def search(args):
    parser = argparse.ArgumentParser(prog="media_fetcher.py search")
    parser.add_argument("--query", required=True)
    parser.add_argument("--source", default="auto", choices=["auto", "page", "ytdlp", "wikimedia", "archive", "openverse", "pexels", "pixabay"])
    parser.add_argument("--type", default="photo", choices=["video", "photo", "audio"])
    parser.add_argument("--orientation", default="all", choices=["portrait", "landscape", "all"])
    parser.add_argument("--limit", type=int, default=8)
    opts = parser.parse_args(args)

    pexels_key, pixabay_key = _load_stock_keys()
    
    results = []
    errors = []
    sources = []
    if opts.source == "page" or (opts.source == "auto" and _looks_like_http_url(opts.query)):
        try:
            results = _search_media_page(opts.query, opts.type, opts.limit)
        except Exception as exc:
            print(f"[ERROR] {str(exc)[:400]}", file=sys.stderr, flush=True)
            raise SystemExit(1)
        json.dump(results[:opts.limit], sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        sys.stdout.flush()
        return
    if opts.type == "audio":
        if opts.source == "auto":
            sources = ["wikimedia", "archive", "openverse", "ytdlp"]
        elif opts.source in {"wikimedia", "archive", "openverse", "ytdlp"}:
            sources = [opts.source]
        else:
            print(
                f"[ERROR] Sumber '{opts.source}' belum mendukung pencarian audio; gunakan auto, wikimedia, archive, openverse, atau ytdlp.",
                file=sys.stderr,
                flush=True,
            )
            raise SystemExit(1)
    elif opts.source == "auto":
        sources = (
            ["wikimedia", "openverse", "pexels", "pixabay"]
            if opts.type == "photo"
            else ["ytdlp", "wikimedia", "archive", "pexels", "pixabay"]
        )
    else:
        sources = [opts.source]
    if opts.source == "archive" and opts.type not in {"audio", "video"}:
        print("[ERROR] Internet Archive hanya mendukung pencarian video dan audio.", file=sys.stderr, flush=True)
        raise SystemExit(1)
    if opts.source == "openverse" and opts.type not in {"photo", "audio"}:
        print("[ERROR] Openverse hanya mendukung pencarian foto dan audio.", file=sys.stderr, flush=True)
        raise SystemExit(1)

    for src in sources:
        try:
            if src == "wikimedia":
                if opts.type == "photo":
                    results.extend(_search_wikimedia(opts.query, opts.limit))
                elif opts.type == "video":
                    results.extend(_search_wikimedia_videos(opts.query, opts.limit))
                elif opts.type == "audio":
                    results.extend(_search_wikimedia_audio(opts.query, opts.limit))
            elif src == "archive" and opts.type == "audio":
                results.extend(_search_archive_audio(opts.query, opts.limit))
            elif src == "archive" and opts.type == "video":
                results.extend(_search_archive_videos(opts.query, opts.limit))
            elif src == "openverse" and opts.type in {"photo", "audio"}:
                results.extend(_search_openverse(opts.query, opts.type, opts.limit))
            elif src == "pexels" and pexels_key:
                if opts.type == "photo":
                    results.extend(_search_pexels(opts.query, opts.limit, pexels_key))
                elif opts.type == "video":
                    results.extend(_search_pexels_videos(opts.query, opts.limit, pexels_key, opts.orientation))
            elif src == "pixabay" and pixabay_key:
                if opts.type == "photo":
                    results.extend(_search_pixabay(opts.query, opts.limit, pixabay_key))
                elif opts.type == "video":
                    results.extend(_search_pixabay_videos(opts.query, opts.limit, pixabay_key))
            elif src == "pexels" and opts.source == "pexels" and opts.type in {"photo", "video"}:
                raise RuntimeError("API key Pexels belum dikonfigurasi di Pengaturan Media.")
            elif src == "pixabay" and opts.source == "pixabay" and opts.type in {"photo", "video"}:
                raise RuntimeError("API key Pixabay belum dikonfigurasi di Pengaturan Media.")
            elif src == "ytdlp" and opts.type == "video":
                results.extend(_search_ytdlp(opts.query, opts.limit))
            elif src == "ytdlp" and opts.type == "audio":
                results.extend(_search_ytdlp_audio(opts.query, opts.limit))
        except Exception as e:
            errors.append((src, e))
            _log_step(f"Error during {src} search: {e}")

    # An empty result after a provider failure is not a successful search.
    # Keep the JSON array contract for successful/no-result searches.
    results = results[: opts.limit]
    if not results and errors:
        print(_format_media_search_failure(errors), file=sys.stderr, flush=True)
        raise SystemExit(1)
    json.dump(results, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.flush()

def _stock_media_keys_path() -> Path:
    """Resolve the shared Bridge/Python stock-media key file.

    The explicit Bridge path wins. Standalone engine use prefers the
    ContentStudio canonical path, then reads the legacy ~/.cache file only
    when no canonical file exists, preserving existing user installations.
    """
    home = Path(os.getenv("HOME", "~")).expanduser()
    explicit = str(os.getenv("CONTENTSTUDIO_MEDIA_KEYS_FILE") or "").strip()
    if explicit:
        preferred = Path(explicit).expanduser()
        if preferred.is_file():
            return preferred
        legacy = home / ".cache" / "media_keys.json"
        return legacy if legacy.is_file() else preferred

    root = str(os.getenv("CONTENTSTUDIO_ROOT") or "").strip()
    content_root = Path(root).expanduser() if root else home / "ContentStudio"
    canonical = content_root / ".cache" / "media_keys.json"
    legacy = home / ".cache" / "media_keys.json"
    if canonical.is_file() or not legacy.is_file():
        return canonical
    return legacy


def _load_stock_keys() -> tuple:
    """Load Pexels/Pixabay keys without exposing them in logs or output."""
    key_path = _stock_media_keys_path()
    try:
        with key_path.open("r", encoding="utf-8") as stream:
            keys = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None, None

    if not isinstance(keys, dict):
        return None, None
    pexels = keys.get("pexelsKey")
    pixabay = keys.get("pixabayKey")
    return (
        pexels.strip() if isinstance(pexels, str) and pexels.strip() else None,
        pixabay.strip() if isinstance(pixabay, str) and pixabay.strip() else None,
    )


def search_media(query: str, media_type: str = "video", limit: int = 6,
                 orientation: str = "all", source: str = "auto") -> list:
    """Cari media stok in-process (tanpa argparse) untuk loop tool agen."""
    q = (query or "").strip()
    if not q:
        return []
    media_type = media_type if media_type in ("video", "photo", "audio") else "video"
    if source == "page" or (source == "auto" and _looks_like_http_url(q)):
        return _search_media_page(q, media_type, limit)
    limit = max(1, min(12, int(limit or 6)))
    pexels_key, pixabay_key = _load_stock_keys()

    if media_type == "audio":
        if source == "auto":
            sources = ["wikimedia", "archive", "openverse", "ytdlp"]
        elif source in {"wikimedia", "archive", "openverse", "ytdlp"}:
            sources = [source]
        else:
            raise RuntimeError(
                f"Sumber '{source}' belum mendukung pencarian audio; pilih auto, wikimedia, archive, atau ytdlp."
            )
    elif source == "auto":
        sources = (
            ["wikimedia", "openverse", "pexels", "pixabay"]
            if media_type == "photo"
            else ["ytdlp", "wikimedia", "archive", "pexels", "pixabay"]
        )
    else:
        sources = [source]
    if source == "archive" and media_type not in {"audio", "video"}:
        raise RuntimeError("Internet Archive hanya mendukung pencarian video dan audio")
    if source == "openverse" and media_type not in {"photo", "audio"}:
        raise RuntimeError("Openverse hanya mendukung pencarian foto dan audio")

    results = []
    errors = []
    for src in sources:
        try:
            if src == "wikimedia":
                if media_type == "photo":
                    results.extend(_search_wikimedia(q, limit))
                elif media_type == "video":
                    results.extend(_search_wikimedia_videos(q, limit))
                elif media_type == "audio":
                    results.extend(_search_wikimedia_audio(q, limit))
            elif src == "archive" and media_type == "audio":
                results.extend(_search_archive_audio(q, limit))
            elif src == "archive" and media_type == "video":
                results.extend(_search_archive_videos(q, limit))
            elif src == "openverse" and media_type in {"photo", "audio"}:
                results.extend(_search_openverse(q, media_type, limit))
            elif src == "pexels" and pexels_key:
                if media_type == "photo":
                    results.extend(_search_pexels(q, limit, pexels_key))
                elif media_type == "video":
                    results.extend(_search_pexels_videos(q, limit, pexels_key, orientation))
            elif src == "pixabay" and pixabay_key:
                if media_type == "photo":
                    results.extend(_search_pixabay(q, limit, pixabay_key))
                elif media_type == "video":
                    results.extend(_search_pixabay_videos(q, limit, pixabay_key))
            elif src == "pexels" and source == "pexels" and media_type in {"photo", "video"}:
                raise RuntimeError("API key Pexels belum dikonfigurasi di Pengaturan Media.")
            elif src == "pixabay" and source == "pixabay" and media_type in {"photo", "video"}:
                raise RuntimeError("API key Pixabay belum dikonfigurasi di Pengaturan Media.")
            elif src == "ytdlp" and media_type == "video":
                results.extend(_search_ytdlp(q, limit))
            elif src == "ytdlp" and media_type == "audio":
                results.extend(_search_ytdlp_audio(q, limit))
        except Exception as exc:
            errors.append((src, exc))
            _log_step(f"Pencarian {src} gagal: {exc}")
    results = results[:limit]
    if not results and errors:
        raise RuntimeError(_format_media_search_failure(errors))
    return results



# ---------------------------------------------------------------------------
# Media Auto-QA ("Mata" Agent)
# ---------------------------------------------------------------------------

def run_qa(file_path: str, expected_ratio: str = None) -> dict:
    """Fail-closed structural media validation using one authoritative ffprobe result."""
    _log_step("Memeriksa kualitas media (QA)...")
    p = Path(file_path)
    base = {"ok": False, "passed": False, "width": 0, "height": 0, "durationSec": 0,
            "orientation": "unknown", "codec": "", "hasAudio": False, "issues": [], "qaFrames": []}
    if not p.is_file():
        base["issues"] = [f"File tidak ditemukan: {file_path}"]
        return base
    try:
        if p.stat().st_size <= 0:
            base["issues"] = ["File media kosong"]
            return base
    except OSError as exc:
        base["issues"] = [f"File media tidak dapat diakses: {exc}"]
        return base

    image_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
    is_image, is_audio = p.suffix.lower() in image_exts, p.suffix.lower() in AUDIO_EXTENSIONS
    issues = []
    ffprobe, ffmpeg = _get_ffprobe_bin(), _get_ffmpeg_bin()
    try:
        probe = subprocess.run([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
        if probe.returncode != 0:
            detail = (probe.stderr or "").strip()[:240]
            raise RuntimeError(f"ffprobe exit {probe.returncode}" + (f": {detail}" if detail else ""))
        payload = json.loads(probe.stdout or "")
        if not isinstance(payload, dict) or not isinstance(payload.get("streams"), list):
            raise ValueError("Struktur JSON ffprobe tidak valid atau daftar stream hilang")
        fmt = payload.get("format") or {}
        if not isinstance(fmt, dict):
            raise ValueError("Metadata format ffprobe tidak valid")
    except Exception as exc:
        base["issues"] = [f"Probe media gagal atau tidak dapat dipastikan: {str(exc)[:240]}"]
        return base

    base["ok"] = True
    streams = payload["streams"]
    videos = [x for x in streams if isinstance(x, dict) and x.get("codec_type") == "video"]
    audios = [x for x in streams if isinstance(x, dict) and x.get("codec_type") == "audio"]
    base["hasAudio"] = bool(audios)
    primary = (audios[0] if is_audio and audios else (videos[0] if videos else {}))
    try:
        base["width"] = int(primary.get("width") or 0) if not is_audio else 0
        base["height"] = int(primary.get("height") or 0) if not is_audio else 0
    except (TypeError, ValueError):
        issues.append("Dimensi stream tidak valid")
    base["codec"] = str(primary.get("codec_name") or "")
    raw_duration = fmt.get("duration")
    if raw_duration in (None, ""):
        raw_duration = primary.get("duration")
    try:
        duration = float(raw_duration) if raw_duration not in (None, "") else 0.0
        if not (duration >= 0 and duration < float("inf")):
            raise ValueError("durasi bukan angka finite")
        base["durationSec"] = round(duration, 2)
    except (TypeError, ValueError, OverflowError):
        issues.append("Metadata durasi tidak valid")

    width, height = base["width"], base["height"]
    if is_audio:
        if not audios:
            issues.append("Audio stream wajib tidak ditemukan")
        if base["durationSec"] <= 0:
            issues.append("Durasi audio tidak valid")
    elif is_image:
        if not videos or width <= 0 or height <= 0:
            issues.append("Image tidak memiliki stream/dimensi yang dapat dibaca")
    else:
        if not videos:
            issues.append("Video stream wajib tidak ditemukan")
        if width <= 0 or height <= 0:
            issues.append("Dimensi video tidak valid")
        if base["durationSec"] <= 0:
            issues.append("Durasi video tidak valid")
    if width > 0 and height > 0 and min(width, height) < 480:
        issues.append(f"Resolusi terlalu rendah: {width}x{height} (minimal 480p)")
    if not is_image and base["durationSec"] > 0 and base["durationSec"] < 1.0:
        issues.append(f"Durasi terlalu pendek: {base['durationSec']:.1f} detik (kurang dari 1 detik)")
    if height > width > 0:
        base["orientation"] = "vertical"
    elif width > height > 0:
        base["orientation"] = "horizontal"
    elif width == height and width > 0:
        base["orientation"] = "square"
    if expected_ratio == "9:16" and base["orientation"] == "horizontal":
        issues.append("Orientasi horizontal bertolak belakang dengan expected ratio 9:16")
    elif expected_ratio == "16:9" and base["orientation"] == "vertical":
        issues.append("Orientasi vertical bertolak belakang dengan expected ratio 16:9")

    frames = []
    if not is_audio and not is_image and width > 0 and height > 0 and base["durationSec"] >= 1:
        try:
            qa_dir = Path(os.getenv("HOME", "~")) / ".cache" / "qa_frames"
            qa_dir.mkdir(parents=True, exist_ok=True)
            stem = re.sub(r"[^a-zA-Z0-9_-]", "_", p.stem)
            for idx, point in enumerate((0.10, 0.50, 0.85), start=1):
                dest = qa_dir / f"{stem}_{os.getpid()}_kf{idx}.png"
                frame = subprocess.run([ffmpeg, "-y", "-ss", f"{base['durationSec'] * point:.2f}", "-i", str(p),
                                        "-vframes", "1", "-vf", "scale='min(480,iw)':-1", str(dest)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                if frame.returncode == 0 and dest.is_file() and dest.stat().st_size > 0:
                    frames.append(str(dest))
        except Exception as exc:
            _log_step(f"Ekstraksi keyframe QA dilewati: {exc}")
    base["qaFrames"], base["issues"] = frames, issues
    base["passed"] = not issues
    return base

def qa(args):
    parser = argparse.ArgumentParser(prog="media_fetcher.py qa")
    parser.add_argument("--file", required=True)
    parser.add_argument("--expected-ratio", default=None, choices=["9:16", "16:9"])
    opts = parser.parse_args(args)
    res = run_qa(opts.file, opts.expected_ratio)
    json.dump(res, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    sys.stdout.flush()
    sys.exit(0 if res.get("passed") is True else 1)

# ---------------------------------------------------------------------------
# Download implementation
# ---------------------------------------------------------------------------

def _validate_media_download_url(raw_url: str) -> str:
    """Validate the caller-supplied URL before invoking yt-dlp.

    This uses the same public-address policy as Python-owned network fetches.
    yt-dlp may still issue independent extractor, redirect, manifest, and
    segment requests; those need a separate process egress boundary.
    """
    if not isinstance(raw_url, str):
        raise ValueError("URL unduhan harus berupa teks HTTP(S)")
    url = raw_url.strip()
    if (not url or url != raw_url or len(url) > 4096
            or any(ord(char) < 32 or ord(char) == 127 for char in url)):
        raise ValueError("URL unduhan kosong, terlalu panjang, atau mengandung karakter kontrol")
    from engine.public_network import resolve_public_http_target
    parsed, _pinned_ip = resolve_public_http_target(url)
    default_port = 443 if parsed.scheme == "https" else 80
    port = parsed.port if parsed.port is not None else default_port
    if port != default_port:
        raise ValueError("Unduhan yt-dlp hanya mendukung port HTTP 80 dan HTTPS 443")
    return url

def _ytdlp_download_format(max_height: int = 2160, audio_only: bool = False) -> str:
    """Select bounded HTTPS media formats; audio-only requests never fetch video streams."""
    safe_protocols = "^(https?|http_dash_segments|m3u8_native)$"
    if audio_only:
        return 'bestaudio[protocol~="' + safe_protocols + '"]'
    bounded_height = max(144, min(int(max_height or 2160), 2160))
    return (
        'bestvideo[height<=' + str(bounded_height) + '][protocol~="' + safe_protocols + '"]+'
        'bestaudio[protocol~="' + safe_protocols + '"]/'
        'best[height<=' + str(bounded_height) + '][protocol~="' + safe_protocols + '"]'
    )


def _resolve_download_project_dir(project_name: str) -> Optional[Path]:
    try:
        name = validate_workspace_name(project_name)
    except ValueError as exc:
        raise ValueError("Nama project tidak valid") from exc

    workspaces_path = Path("workspaces")
    if not workspaces_path.exists():
        return None
    if workspaces_path.is_symlink() or not workspaces_path.is_dir():
        raise ValueError("Root workspace harus berupa direktori lokal, bukan symlink")
    workspaces_root = workspaces_path.resolve(strict=True)
    candidate = workspaces_root / name
    try:
        metadata = candidate.lstat()
    except FileNotFoundError:
        return None
    if candidate.is_symlink() or not candidate.is_dir():
        raise ValueError("Workspace project harus berupa direktori lokal, bukan symlink")
    resolved = candidate.resolve(strict=True)
    if resolved.parent != workspaces_root:
        raise ValueError("Workspace project berada di luar direktori workspace")
    return candidate


def _ensure_project_media_dir(workspace: Path, folder: str) -> Path:
    if folder not in {"assets", "audio"}:
        raise ValueError("Folder media project tidak valid")
    target = workspace / folder
    target.mkdir(exist_ok=True)
    metadata = target.lstat()
    if target.is_symlink() or not target.is_dir() or target.resolve(strict=True).parent != workspace.resolve(strict=True):
        raise ValueError("Folder media project harus berupa direktori lokal")
    return target


def remove_generated_download_artifact(path_value) -> bool:
    """Remove only a newly-created UUID artifact inside the library/media directory."""
    if not isinstance(path_value, (str, os.PathLike)) or not str(path_value).strip():
        return False
    candidate = Path(path_value)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    library_root, media_root = Path("library"), Path("library/media")
    try:
        library_stat, media_stat, file_stat = library_root.lstat(), media_root.lstat(), candidate.lstat()
        if (stat.S_ISLNK(library_stat.st_mode) or not stat.S_ISDIR(library_stat.st_mode)
                or stat.S_ISLNK(media_stat.st_mode) or not stat.S_ISDIR(media_stat.st_mode)
                or stat.S_ISLNK(file_stat.st_mode) or not stat.S_ISREG(file_stat.st_mode)):
            return False
        if candidate.parent.resolve(strict=True) != media_root.resolve(strict=True):
            return False
        extension = candidate.suffix.lower()
        allowed = set(AUDIO_EXTENSIONS) | {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".gif"}
        if extension not in allowed or not re.fullmatch(r"download-[0-9a-f]{32}" + re.escape(extension), candidate.name):
            return False
        candidate.unlink()
        return True
    except OSError:
        return False


def _remove_new_project_download_copy(workspace: Path, folder: str, candidate: Path) -> bool:
    """Remove one generated project copy without following symlinks."""
    if folder not in {"assets", "audio"}:
        return False
    try:
        root_stat, dir_stat, file_stat = workspace.lstat(), (workspace / folder).lstat(), candidate.lstat()
        target_dir = workspace / folder
        if (stat.S_ISLNK(root_stat.st_mode) or not stat.S_ISDIR(root_stat.st_mode)
                or stat.S_ISLNK(dir_stat.st_mode) or not stat.S_ISDIR(dir_stat.st_mode)
                or stat.S_ISLNK(file_stat.st_mode) or not stat.S_ISREG(file_stat.st_mode)):
            return False
        if target_dir.resolve(strict=True).parent != workspace.resolve(strict=True):
            return False
        if candidate.parent.resolve(strict=True) != target_dir.resolve(strict=True):
            return False
        if not candidate.name.startswith("download-"):
            return False
        candidate.unlink()
        return True
    except OSError:
        return False


def download(args):
    parser = argparse.ArgumentParser(prog="media_fetcher.py download")
    parser.add_argument("--url", required=True)
    parser.add_argument("--filename")
    parser.add_argument("--project")
    parser.add_argument("--audio-only", action="store_true")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--max-height", type=int, default=2160)
    opts = parser.parse_args(args)

    safe_url = _validate_media_download_url(opts.url)
    is_youtube = _is_youtube_url(safe_url)
    expected_video_id = _youtube_video_id_from_url(safe_url) if is_youtube else ""
    if is_youtube and not expected_video_id:
        raise ValueError("URL YouTube tidak memiliki video ID valid; unduhan dibatalkan.")
    if opts.project and _resolve_download_project_dir(opts.project) is None:
        raise ValueError(
            f"Workspace project '{opts.project}' tidak ditemukan; unduhan dibatalkan."
        )

    cache_bin = _ensure_cache_bin()
    allowed_exts = {
        ".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mp3", ".wav",
        ".aac", ".m4a", ".flac", ".ogg", ".opus", ".jpg", ".jpeg",
        ".png", ".webp", ".heic", ".bmp", ".gif",
    } | set(AUDIO_EXTENSIONS)
    source_extension = Path(urllib.parse.urlsplit(safe_url).path).suffix.lower()
    direct_audio_file = source_extension in AUDIO_EXTENSIONS
    direct_http_download = (
        not is_youtube
        and source_extension in allowed_exts
        and (not opts.audio_only or direct_audio_file)
        and not opts.start
        and not opts.end
    )
    ytdlp = None if direct_http_download else _require_installed_ytdlp()

    lib_media_dir = Path("library/media")
    lib_media_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(opts.filename).name if opts.filename else "%(title)s.%(ext)s"
    if safe_name in ("", ".", ".."):
        raise ValueError("Nama file unduhan tidak valid")
    if direct_http_download:
        source_name = urllib.parse.unquote(Path(urllib.parse.urlsplit(safe_url).path).name)
        requested_name = Path(opts.filename).name if opts.filename else source_name
        if not requested_name or requested_name in (".", ".."):
            requested_name = "download" + source_extension
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", requested_name).strip("._")
        if not safe_name:
            safe_name = "download" + source_extension
        if not Path(safe_name).suffix:
            safe_name += source_extension
        if Path(safe_name).suffix.lower() not in allowed_exts:
            raise ValueError("Nama file media langsung harus menggunakan ekstensi media yang didukung")

    max_height = max(144, min(int(opts.max_height or 2160), 2160))
    safe_format = _ytdlp_download_format(max_height=max_height, audio_only=opts.audio_only)
    cookie_args = _ytdlp_cookie_args() if ytdlp is not None else []
    attempts = (
        [("direct-http", [])]
        if direct_http_download
        else (
            _ytdlp_player_client_attempts(cookie_args)
            if is_youtube
            else [("default", [])]
        )
    )
    errors = []
    final_file = None
    qa_res = None

    # Separate staging directories prevent partial artifacts from one failed
    # player client from being accepted as output from another attempt.
    with tempfile.TemporaryDirectory(prefix=".download-", dir=str(lib_media_dir)) as staging:
        for index, (client_name, client_args) in enumerate(attempts):
            attempt_dir = Path(staging) / f"client-{index}"
            attempt_dir.mkdir(parents=True, exist_ok=True)
            out_template = str(attempt_dir / safe_name)

            try:
                if client_name == "direct-http":
                    direct_target = attempt_dir / safe_name
                    _log_step("Downloading direct media file through the pinned HTTP transport")
                    _curl_download(
                        safe_url,
                        direct_target,
                        headers={"User-Agent": "ContentStudio/3.6 (media acquisition)"},
                        timeout=600,
                        max_bytes=1024 * 1024 * 1024,
                        min_bytes=1,
                    )
                else:
                    with PublicEgressProxy() as proxy:
                        cmd = _ytdlp_command(
                            ytdlp,
                            [
                                "--ignore-config",
                                *cookie_args,
                                *client_args,
                                "--hls-prefer-native",
                                "--format", safe_format,
                                "--proxy", proxy.proxy_url,
                            ],
                        )
                        if expected_video_id:
                            # Capture yt-dlp's resolved extractor ID, not just the
                            # caller-provided URL. --no-simulate keeps the real file download.
                            cmd.extend([
                                "--print",
                                "before_dl:CONTENTSTUDIO_VIDEO_ID=%(id)s",
                                "--no-simulate",
                            ])
                        cmd.extend([
                            safe_url,
                            "--no-playlist",
                            "-o", out_template,
                        ])
                        if opts.audio_only:
                            cmd.extend(["-x", "--audio-format", "mp3"])
                        if opts.start and opts.end:
                            cmd.extend(["--download-sections", f"*{opts.start}-{opts.end}"])
                        cmd.append(f"--ffmpeg-location={cache_bin}")
                        _log_step(f"yt-dlp download using {client_name} client")
                        completed = subprocess.run(
                            cmd,
                            check=True,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            text=True,
                            timeout=600,
                            env=_ytdlp_proxy_environment(proxy.proxy_url),
                        )
                        if expected_video_id:
                            extracted_ids = re.findall(
                                r"(?m)^CONTENTSTUDIO_VIDEO_ID=([A-Za-z0-9_-]{11})\s*$",
                                completed.stdout or "",
                            )
                            if extracted_ids != [expected_video_id]:
                                raise RuntimeError(
                                    "Unduhan YouTube ditolak: video ID hasil ekstraksi "
                                    "tidak cocok dengan ID pada URL sumber."
                                )
            except subprocess.CalledProcessError as exc:
                detail = (exc.stderr or exc.stdout or str(exc)).strip()[:300]
                errors.append((client_name, detail))
                has_fallback = index + 1 < len(attempts)
                if has_fallback and _is_retryable_ytdlp_client_error(detail):
                    _log_step(
                        f"YouTube download client {client_name} ditolak; "
                        f"mencoba fallback {attempts[index + 1][0]}"
                    )
                    continue
                raise RuntimeError("Unduhan yt-dlp gagal: " + detail) from exc
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("Unduhan yt-dlp melewati batas waktu 600 detik") from exc

            artifacts = []
            for candidate in attempt_dir.rglob("*"):
                if not candidate.is_file() or candidate.suffix.lower() not in allowed_exts:
                    continue
                try:
                    if candidate.stat().st_size > 0:
                        artifacts.append(candidate)
                except OSError:
                    continue

            if len(artifacts) != 1:
                detail = "Unduhan tidak menghasilkan tepat satu file media baru yang valid"
                errors.append((client_name, detail))
                if index + 1 < len(attempts):
                    _log_step(
                        f"YouTube client {client_name} tidak menghasilkan satu file; "
                        f"mencoba fallback {attempts[index + 1][0]}"
                    )
                    continue
                raise RuntimeError(detail)

            candidate = artifacts[0]
            qa_res = run_qa(str(candidate))
            if isinstance(qa_res, dict) and qa_res.get("passed") is True:
                final_file = lib_media_dir / (
                    "download-" + uuid.uuid4().hex + candidate.suffix.lower()
                )
                os.replace(str(candidate), str(final_file))
                break

            issues = qa_res.get("issues", []) if isinstance(qa_res, dict) else []
            detail = "Media hasil unduhan gagal QA: " + "; ".join(map(str, issues))[:300]
            errors.append((client_name, detail))
            if index + 1 < len(attempts):
                _log_step(
                    f"Media dari client {client_name} gagal QA; "
                    f"mencoba fallback {attempts[index + 1][0]}"
                )
                continue
            raise RuntimeError(detail)

    if final_file is None:
        summary = "; ".join(f"{name}: {detail}" for name, detail in errors[-3:])
        raise RuntimeError("Unduhan YouTube gagal pada semua client: " + (summary or "unknown error"))

    project_saved_path = None
    project_copy_context = None
    try:
        if opts.project:
            ws_dir = _resolve_download_project_dir(opts.project)
            if ws_dir is None:
                raise RuntimeError(
                    f"Workspace project '{opts.project}' tidak tersedia lagi; media tidak dapat disalin ke project."
                )
            media_folder = "audio" if opts.audio_only or final_file.suffix.lower() in AUDIO_EXTENSIONS else "assets"
            target_dir = _ensure_project_media_dir(ws_dir, media_folder)
            dest = target_dir / final_file.name
            tmp_dest = dest.with_name(dest.name + "." + uuid.uuid4().hex + ".part")
            try:
                shutil.copy2(final_file, tmp_dest)
                if not tmp_dest.is_file() or tmp_dest.stat().st_size != final_file.stat().st_size:
                    raise RuntimeError("Salinan media project tidak lengkap")
                os.replace(str(tmp_dest), str(dest))
                project_saved_path = str(dest)
                project_copy_context = (ws_dir, media_folder, dest)
            finally:
                try:
                    if tmp_dest.exists():
                        tmp_dest.unlink()
                except OSError:
                    pass
            _log_step(f"Media disalin ke project '{opts.project}'")

        res_out = {
            "status": "ok", "file": str(final_file), "projectFile": project_saved_path,
            "project": opts.project, "videoId": expected_video_id or None, "qa": qa_res,
        }
        json.dump(res_out, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        sys.stdout.flush()
    except Exception:
        if project_copy_context is not None:
            project_root, media_folder, project_copy = project_copy_context
            _remove_new_project_download_copy(project_root, media_folder, project_copy)
        remove_generated_download_artifact(final_file)
        raise

# ---------------------------------------------------------------------------
# Hybrid Router wrapper (kompatibel dengan engine/assets/router.py)
# ---------------------------------------------------------------------------

def resolve_via_router(project: str, force: bool = False, scene: int = None) -> dict:
    """Delegasikan resolusi aset seluruh scene ke router hybrid 5 worker."""
    from engine.assets.router import resolve_assets
    return resolve_assets(project, force=force, only=scene)

def resolve_assets_cmd(args):
    parser = argparse.ArgumentParser(prog="media_fetcher.py resolve-assets")
    parser.add_argument("--project", required=True)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--scene", type=int, default=None)
    opts = parser.parse_args(args)
    _log_step(f"Resolving assets via hybrid router for '{opts.project}'")
    res = resolve_via_router(opts.project, force=opts.force, scene=opts.scene)
    json.dump(res, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    sys.stdout.flush()
    sys.exit(0 if res.get("status") == "ok" else 1)

# ---------------------------------------------------------------------------
# CLI dispatcher
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        sys.stderr.write("Usage: media_fetcher.py <command> [options]\n")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "update-ytdlp":
        update_ytdlp()
    elif cmd == "search":
        search(sys.argv[2:])
    elif cmd == "download":
        download(sys.argv[2:])
    elif cmd == "qa":
        qa(sys.argv[2:])
    elif cmd == "resolve-assets":
        resolve_assets_cmd(sys.argv[2:])
    else:
        sys.stderr.write(f"Unknown command: {cmd}\n")
        sys.exit(2)

if __name__ == "__main__":
    main()
