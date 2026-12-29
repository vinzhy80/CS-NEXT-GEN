#!/usr/bin/env python3
"""
ContentStudio Media & Stock Fetcher (engine/fetch.py)
Channel/playlist metadata extraction, reference media downloads, and multi-source stock acquisition
          through the shared media engine (Wikimedia, Archive Movies, Pexels/Pixabay) with FFprobe validation and an atomic manifest.
Usage:
  python3 engine/fetch.py channel <url> --limit 8 --out <list.json> [--sort popular|latest] [--max-dur 180]
  python3 engine/fetch.py media <url> --out <dir> [--audio-only] [--max-height 480] [--name <prefix>]
  python3 engine/fetch.py stock "<query>" --out <dir> [--orientation portrait|landscape] [--limit 3] [--max-height 1080] [--provider auto|wikimedia|pexels|pixabay|ytdlp]
"""

import sys
import os

# Mencegah direktori engine/ membayangi (shadowing) modul library standar Python seperti 'inspect'
_script_dir = os.path.dirname(os.path.abspath(__file__))
if sys.path and sys.path[0] == _script_dir:
    sys.path.pop(0)
_root_dir = os.path.dirname(_script_dir)
if _root_dir not in sys.path:
    sys.path.append(_root_dir)

import re
import json
import shutil
import argparse
import subprocess
import tempfile
import urllib.request
import urllib.parse
import urllib.error
import ipaddress
import socket
import http.client
from html.parser import HTMLParser
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple, Callable

from engine.public_network import resolve_public_http_target

from engine.runtime import (
    get_root_dir,
    get_ffmpeg_bin,
    resolve_path,
    load_runtime_env
)


_resolve_public_http_target = resolve_public_http_target


def _validate_public_http_url(url: str):
    """Reject local/private destinations and malformed/non-HTTP URLs."""
    return _resolve_public_http_target(url)[0]


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, *, pinned_ip: str, **kwargs):
        self._pinned_ip = pinned_ip
        super().__init__(host, **kwargs)

    def connect(self):
        self.sock = socket.create_connection(
            (self._pinned_ip, self.port),
            self.timeout,
            self.source_address,
        )
        if self._tunnel_host:
            self._tunnel()


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, *, pinned_ip: str, **kwargs):
        self._pinned_ip = pinned_ip
        super().__init__(host, **kwargs)

    def connect(self):
        sock = socket.create_connection(
            (self._pinned_ip, self.port),
            self.timeout,
            self.source_address,
        )
        if self._tunnel_host:
            self.sock = sock
            self._tunnel()
            sock = self.sock
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        _parsed, pinned_ip = _resolve_public_http_target(req.full_url)
        return self.do_open(
            lambda host, **kwargs: _PinnedHTTPConnection(host, pinned_ip=pinned_ip, **kwargs),
            req,
        )


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        _parsed, pinned_ip = _resolve_public_http_target(req.full_url)
        return self.do_open(
            lambda host, **kwargs: _PinnedHTTPSConnection(
                host,
                pinned_ip=pinned_ip,
                context=self._context,
                **kwargs,
            ),
            req,
        )


class _PublicRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _resolve_public_http_target(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _safe_urlopen(request, timeout: float):
    """Open only public HTTP(S) targets; disable proxies and pin each resolved IP."""
    request_url = request.full_url if isinstance(request, urllib.request.Request) else str(request)
    parsed = urllib.parse.urlsplit(request_url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL harus berupa HTTP(S) yang valid")
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _PublicRedirectHandler(),
        _PinnedHTTPHandler(),
        _PinnedHTTPSHandler(),
    )
    return opener.open(request, timeout=timeout)


def resolve_url(url: str, timeout: float = 8.0) -> str:
    """Resolve known public short links without following unvalidated redirects."""
    if not url or not isinstance(url, str):
        return url
    url = url.strip()
    parsed = _validate_public_http_url(url)
    host = (parsed.hostname or "").rstrip(".").lower()
    redirect_hosts = (
        "fb.watch", "facebook.com", "vt.tiktok.com", "vm.tiktok.com",
        "bit.ly", "t.co", "youtu.be",
    )
    if not any(host == domain or host.endswith("." + domain) for domain in redirect_hosts):
        return url

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    try:
        req = urllib.request.Request(url, headers=headers, method="HEAD")
        with _safe_urlopen(req, timeout=timeout) as response:
            final_url = response.geturl()
            if final_url and final_url != url:
                _validate_public_http_url(final_url)
                return final_url
    except ValueError:
        raise
    except Exception:
        try:
            req = urllib.request.Request(url, headers={**headers, "Range": "bytes=0-1024"})
            with _safe_urlopen(req, timeout=timeout) as response:
                final_url = response.geturl()
                if final_url and final_url != url:
                    _validate_public_http_url(final_url)
                    return final_url
        except ValueError:
            raise
        except Exception:
            pass
    return url


def load_env() -> Dict[str, str]:
    """Baca environment variables dengan fallback ke file .env di ContentStudio."""
    return load_runtime_env()

def get_env_key(key_name: str) -> str:
    """Ambil key pertama jika multi-key dipisah koma, atau string kosong jika tidak ada."""
    env = load_env()
    val = env.get(key_name, "").strip()
    if not val:
        return ""
    parts = [p.strip() for p in val.split(",") if p.strip()]
    return parts[0] if parts else ""

def check_storage(target_dir: str, required_gb: float = 1.0) -> bool:
    """Pastikan sisa storage perangkat >= required_gb sebelum download."""
    try:
        os.makedirs(target_dir, exist_ok=True)
        usage = shutil.disk_usage(target_dir)
        free_gb = usage.free / (1024 ** 3)
        if free_gb < required_gb:
            print(f"[!] Sisa storage di {target_dir} hanya {free_gb:.2f} GB (wajib >= {required_gb:.1f} GB).", file=sys.stderr)
            return False
        return True
    except Exception as e:
        print(f"[!] Gagal memeriksa storage: {e}", file=sys.stderr)
        return False

def format_duration(seconds: Optional[float]) -> str:
    """Format detik menjadi HH:MM:SS atau MM:SS."""
    if seconds is None or seconds < 0:
        return "--:--"
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"

def format_views(views: Optional[int]) -> str:
    """Format angka view menjadi format singkat (misal 1.2M, 45.3K)."""
    if views is None:
        return "N/A"
    if views >= 1_000_000:
        return f"{views / 1_000_000:.1f}M"
    if views >= 1_000:
        return f"{views / 1_000:.1f}K"
    return str(views)

# ==============================================================================
# 1a. ANALISIS URL YOUTUBE IN-PROCESS (Tier 0 — tanpa unduh, timeout ketat)
# ==============================================================================
def youtube_url_kind(url: str) -> str:
    """Classify supported YouTube URL forms by parsed hostname, not substring."""
    try:
        parsed = urllib.parse.urlsplit(str(url or "").strip())
        host = (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        return "web"
    is_youtube = (
        host == "youtu.be"
        or host == "youtube.com"
        or host.endswith(".youtube.com")
    )
    if not is_youtube:
        return "web"
    path = parsed.path.lower()
    if path == "/playlist" or "list" in urllib.parse.parse_qs(parsed.query):
        return "playlist"
    if path.startswith("/@") or path.startswith(("/channel/", "/c/", "/user/")):
        return "channel"
    return "video"


def analyze_youtube_url(url: str, limit: int = 8, sort_mode: str = "latest",
                        max_duration: float = 0.0, timeout: float = 20.0) -> Dict[str, Any]:
    """
    Extract real YouTube channel/playlist/video metadata without downloading media.
    Uses media_fetcher's verified yt-dlp zipapp, private cookie handling and pinned
    public-egress proxy so the AI tool and media downloader share one acquisition path.
    """
    result: Dict[str, Any] = {
        "status": "error", "kind": youtube_url_kind(url), "url": url,
        "title": "", "author": "", "items": [], "count": 0, "error": "",
    }
    clean_url = (url or "").strip()
    if not clean_url:
        result["error"] = "URL kosong"
        return result

    try:
        parsed = urllib.parse.urlsplit(clean_url)
    except ValueError:
        result["error"] = "URL YouTube tidak valid"
        return result
    if parsed.scheme not in {"http", "https"}:
        result["error"] = "URL bukan http(s) yang valid"
        return result

    # Do not follow arbitrary shorteners here. yt-dlp natively understands
    # youtu.be and canonical YouTube URLs; accepting unrelated hosts would
    # route an untrusted URL into a platform extractor.
    from engine.media_fetcher import _is_youtube_url, extract_youtube_metadata
    if not _is_youtube_url(clean_url):
        result["error"] = "URL bukan domain YouTube yang didukung"
        return result

    result["url"] = clean_url
    result["kind"] = youtube_url_kind(clean_url)
    try:
        raw_data = extract_youtube_metadata(
            clean_url,
            limit=limit,
            timeout=timeout,
        )
    except Exception as exc:
        result["error"] = str(exc)[:240] or "Ekstraksi metadata YouTube gagal"
        return result

    result["title"] = str(raw_data.get("title") or raw_data.get("channel") or "")
    result["author"] = str(
        raw_data.get("uploader") or raw_data.get("channel") or raw_data.get("uploader_id") or ""
    )
    entries = raw_data.get("entries") or []
    if not entries and re.fullmatch(r"[A-Za-z0-9_-]{11}", str(raw_data.get("id") or "")):
        # A single video has an 11-character ID. Playlist/channel IDs must
        # never be misreported as a video entry.
        entries = [raw_data]

    items: List[Dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        video_id = str(entry.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            continue
        duration = entry.get("duration")
        if max_duration and duration is not None:
            try:
                if float(duration) > float(max_duration):
                    continue
            except (TypeError, ValueError):
                pass
        items.append({
            "id": video_id,
            "title": str(entry.get("title") or "Untitled"),
            "duration": duration,
            "duration_str": format_duration(duration),
            "view_count": entry.get("view_count"),
            "view_count_str": format_views(entry.get("view_count")),
            "url": entry.get("url") or entry.get("webpage_url") or
                   (f"https://www.youtube.com/watch?v={video_id}" if video_id else clean_url),
            "timestamp": entry.get("timestamp") or 0,
        })

    if (sort_mode or "latest").lower() == "popular":
        items.sort(key=lambda item: (item.get("view_count") or 0), reverse=True)
    elif any(item.get("timestamp") for item in items):
        items.sort(key=lambda item: (item.get("timestamp") or 0), reverse=True)

    result["items"] = items[:max(1, min(50, int(limit or 8)))]
    result["count"] = len(result["items"])
    if not result["items"]:
        result["error"] = "YouTube tidak mengembalikan video dengan ID valid."
        return result
    result["status"] = "ok"
    return result


class _ArticleHTMLParser(HTMLParser):
    """Extract readable, server-rendered article text without browser dependencies."""

    SKIP_TAGS = {
        "script", "style", "noscript", "svg", "nav", "footer", "aside",
        "form", "button", "template", "iframe",
    }
    VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }
    ARTICLE_TAGS = {"article", "main"}
    BLOCK_TAGS = {
        "address", "article", "blockquote", "br", "dd", "div", "dl", "dt",
        "h1", "h2", "h3", "h4", "h5", "h6", "li", "main", "ol", "p",
        "section", "table", "tr", "ul",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.body_parts = []
        self.article_parts = []
        self.meta = {}
        self.jsonld_scripts = []
        self._title_active = False
        self._jsonld_active = False
        self._jsonld_parts = []
        self._skip_depth = 0
        self._skip_tags = []
        self._article_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = str(tag or "").lower()
        attributes = {str(key or "").lower(): value for key, value in attrs}
        if tag == "meta":
            key = (attributes.get("property") or attributes.get("name") or "").strip().lower()
            value = (attributes.get("content") or "").strip()
            if key and value:
                self.meta[key] = value
        if tag == "title":
            self._title_active = True
        if tag in self.ARTICLE_TAGS:
            self._article_depth += 1
        if tag in self.BLOCK_TAGS:
            self.body_parts.append("\n")
            if self._article_depth > 0:
                self.article_parts.append("\n")
        if tag == "script" and str(attributes.get("type") or "").lower() == "application/ld+json":
            self._jsonld_active = True
            self._jsonld_parts = []
            return
        class_tokens = set(str(attributes.get("class") or "").lower().split())
        id_token = str(attributes.get("id") or "").lower()
        chrome_tokens = {
            "site-header", "site-footer", "navigation", "sidebar",
            "advertisement", "cookie-banner", "consent-banner",
            "share-tools", "social-links",
        }
        hidden = (
            "hidden" in attributes
            or str(attributes.get("aria-hidden") or "").lower() == "true"
            or str(attributes.get("role") or "").lower() in {"navigation", "menu", "dialog"}
            or bool(class_tokens.intersection(chrome_tokens))
            or id_token in chrome_tokens
            or (tag == "header" and self._article_depth == 0)
        )
        should_skip = tag in self.SKIP_TAGS or (hidden and tag not in self.VOID_TAGS)
        if should_skip:
            self._skip_tags.append(tag)
            self._skip_depth += 1

    def handle_endtag(self, tag):
        tag = str(tag or "").lower()
        if tag == "title":
            self._title_active = False
        if tag == "script" and self._jsonld_active:
            self.jsonld_scripts.append("".join(self._jsonld_parts))
            self._jsonld_parts = []
            self._jsonld_active = False
        elif self._skip_tags and self._skip_tags[-1] == tag:
            self._skip_tags.pop()
            self._skip_depth = max(0, self._skip_depth - 1)
        if tag in self.ARTICLE_TAGS and self._article_depth > 0:
            self._article_depth -= 1
        if tag in self.BLOCK_TAGS:
            self.body_parts.append("\n")
            if self._article_depth > 0:
                self.article_parts.append("\n")

    def handle_data(self, data):
        if self._jsonld_active:
            self._jsonld_parts.append(data)
            return
        if self._title_active:
            self.title_parts.append(data)
            return
        if self._skip_depth > 0 or not str(data or "").strip():
            return
        self.body_parts.append(data)
        if self._article_depth > 0:
            self.article_parts.append(data)


def _clean_article_text(parts) -> str:
    text = "".join(parts or [])
    import html as _html
    text = _html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" *([,.;:!?])", r"\1", text)
    return text.strip()


def _jsonld_article_fields(scripts):
    """Read only standard Article/NewsArticle JSON-LD fields; never execute script content."""
    headlines = []
    descriptions = []
    bodies = []

    def visit(value):
        if isinstance(value, list):
            for item in value:
                visit(item)
            return
        if not isinstance(value, dict):
            return
        raw_type = value.get("@type") or []
        types = raw_type if isinstance(raw_type, list) else [raw_type]
        normalized_types = {
            re.split(r"[/#]", str(item).strip().lower())[-1]
            for item in types
            if str(item or "").strip()
        }
        if normalized_types.intersection({"article", "newsarticle", "blogposting", "reportagearticle"}):
            for source, bucket in (
                ("headline", headlines),
                ("description", descriptions),
                ("articleBody", bodies),
            ):
                item = value.get(source)
                if isinstance(item, str) and item.strip():
                    bucket.append(item.strip())
        for key, item in value.items():
            if key not in {"@context", "@type", "headline", "description", "articleBody"}:
                visit(item)

    for raw in scripts or []:
        if not raw or len(raw) > 250_000:
            continue
        try:
            visit(json.loads(raw))
        except (TypeError, ValueError):
            continue
    return headlines, descriptions, bodies


def _looks_like_html(raw: bytes) -> bool:
    """Reject binary responses and text bodies that do not contain HTML markup."""
    prefix = (raw or b"")[:2048]
    if not prefix or b"\\x00" in prefix:
        return False
    return bool(re.search(
        rb"<(?:!doctype\\s+html|html|head|body|article|main|div|p|title|meta|h1)\\b",
        prefix.lstrip().lower(),
    ))


def fetch_web_article(url: str, timeout: float = 20.0, max_chars: int = 12000) -> Dict[str, Any]:
    """Fetch and extract a bounded static article page using article/main and JSON-LD hints."""
    result: Dict[str, Any] = {
        "status": "error", "kind": "web", "url": url,
        "title": "", "text": "", "error": "",
    }
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        result["error"] = "URL bukan http(s) yang valid"
        return result
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
    }
    try:
        req = urllib.request.Request(clean_url, headers=headers)
        with _safe_urlopen(req, timeout=max(5.0, min(20.0, timeout))) as response:
            response_headers = getattr(response, "headers", None)
            content_type = ""
            charset = ""
            if response_headers is not None:
                if hasattr(response_headers, "get_content_type"):
                    content_type = str(response_headers.get_content_type() or "").lower()
                    charset = str(response_headers.get_content_charset() or "")
                elif hasattr(response_headers, "get"):
                    raw_content_type = str(
                        response_headers.get("Content-Type")
                        or response_headers.get("content-type")
                        or ""
                    )
                    content_type = raw_content_type.split(";", 1)[0].strip().lower()
                    charset_match = re.search(
                        r"(?:^|;)\s*charset\s*=\s*[\"']?([^;\"'\s]+)",
                        raw_content_type,
                        re.IGNORECASE,
                    )
                    charset = charset_match.group(1) if charset_match else ""
            if content_type and content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
                result["error"] = f"Content-Type bukan HTML: {content_type}"
                return result
            raw_bytes = response.read(500_001)
            truncated = len(raw_bytes) > 500_000
            if truncated:
                raw_bytes = raw_bytes[:500_000]
            if not _looks_like_html(raw_bytes):
                result["error"] = (
                    f"Content-Type bukan HTML: {content_type}" if content_type
                    else "Halaman tidak memiliki Content-Type dan isinya bukan HTML"
                )
                return result
            final_url = response.geturl()
            try:
                raw = raw_bytes.decode(charset or "utf-8", errors="replace")
            except LookupError:
                raw = raw_bytes.decode("utf-8", errors="replace")
    except Exception as exc:
        result["error"] = f"Gagal mengambil halaman: {exc}"[:200]
        return result

    parser = _ArticleHTMLParser()
    try:
        parser.feed(raw)
        parser.close()
    except Exception as exc:
        result["error"] = f"Gagal mengurai HTML artikel: {exc}"[:200]
        return result

    jsonld_headlines, jsonld_descriptions, jsonld_bodies = _jsonld_article_fields(
        parser.jsonld_scripts
    )
    meta = parser.meta
    title = (
        meta.get("og:title")
        or meta.get("twitter:title")
        or (jsonld_headlines[0] if jsonld_headlines else "")
        or _clean_article_text(parser.title_parts)
    )
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    article_text = _clean_article_text(parser.article_parts)
    fallback_text = _clean_article_text(parser.body_parts)
    jsonld_body = _clean_article_text([jsonld_bodies[0]]) if jsonld_bodies else ""
    description = (
        meta.get("description")
        or meta.get("og:description")
        or (jsonld_descriptions[0] if jsonld_descriptions else "")
    )
    if article_text:
        body, extraction = article_text, "article"
    elif jsonld_body:
        body, extraction = jsonld_body, "jsonld"
    elif len(fallback_text) >= 40:
        body, extraction = fallback_text, "document"
    elif len(description) >= 40:
        body, extraction = _clean_article_text([description]), "description"
    else:
        body, extraction = "", "none"
    try:
        limit = max(500, min(int(max_chars), 50_000))
    except (TypeError, ValueError):
        limit = 12_000

    result.update({
        "status": "ok" if body else "error",
        "url": final_url,
        "title": title[:300],
        "text": body[:limit],
        "extraction": extraction,
        "truncated": truncated,
    })
    if not body:
        result["error"] = (
            "Halaman tidak menyediakan teks artikel statis yang dapat dibaca; "
            "konten mungkin dirender JavaScript, memerlukan login, atau dibatasi anti-bot."
        )
        if truncated:
            result["error"] += " Halaman juga terpotong pada 500 KB saat diambil."
    return result


# ==============================================================================
# 1. CHANNEL SUBCOMMAND (METADATA FLAT-PLAYLIST ZERO-STORAGE)
# ==============================================================================
def cmd_channel(args):
    url = args.url
    out_file = resolve_path(args.out)
    limit = int(args.limit or 8)
    sort_mode = (args.sort or "latest").lower()
    max_dur = float(args.max_dur or 0.0)

    print(f"[*] Mengekstrak metadata channel/playlist: {url}")
    print(f"  - Limit: {limit} item | Sort: {sort_mode} | Max Dur: {max_dur or 'unlimited'}s")

    try:
        from engine.media_fetcher import extract_youtube_metadata
        raw_data = extract_youtube_metadata(url, limit=limit, timeout=20.0)
    except Exception as exc:
        print(f"[!] Gagal mengambil metadata YouTube: {str(exc)[:240]}", file=sys.stderr)
        return 1

    entries = raw_data.get("entries", [])
    if not entries and re.fullmatch(r"[A-Za-z0-9_-]{11}", str(raw_data.get("id") or "")):
        # A single video URL, not a channel or playlist ID.
        entries = [raw_data]

    parsed_items = []
    for entry in entries:
        if not entry:
            continue
        v_id = entry.get("id") or ""
        v_title = entry.get("title") or "Untitled"
        v_dur = entry.get("duration")
        v_views = entry.get("view_count")
        v_url = entry.get("url") or entry.get("webpage_url") or f"https://www.youtube.com/watch?v={v_id}"
        v_ts = entry.get("timestamp") or 0

        # Filter durasi (berguna untuk filter Shorts/Reels)
        if max_dur > 0 and v_dur is not None and v_dur > max_dur:
            continue

        parsed_items.append({
            "id": v_id,
            "title": v_title,
            "duration": v_dur,
            "duration_str": format_duration(v_dur),
            "view_count": v_views,
            "view_count_str": format_views(v_views),
            "url": v_url,
            "timestamp": v_ts
        })

    parsed_items = [
        item for item in parsed_items
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", str(item.get("id") or ""))
    ]
    if not parsed_items:
        print("[!] YouTube tidak mengembalikan video dengan ID valid.", file=sys.stderr)
        return 1

    # Sorting
    if sort_mode == "popular":
        parsed_items.sort(key=lambda x: (x["view_count"] or 0), reverse=True)
    else:
        # Default latest: pertahankan urutan atau sort timestamp jika ada
        if any(x["timestamp"] for x in parsed_items):
            parsed_items.sort(key=lambda x: (x["timestamp"] or 0), reverse=True)

    result_items = parsed_items[:limit]

    # Simpan hasil ke JSON
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(result_items, f, indent=2, ensure_ascii=False)

    print(f"\n[*] Metadata tersimpan di: {out_file}")
    print(f"\n{'#':<4} {'DURASI':<9} {'VIEWS':<9} {'JUDUL':<45} {'URL'}")
    print("-" * 95)
    for idx, item in enumerate(result_items, 1):
        t_trunc = item["title"][:42] + "..." if len(item["title"]) > 45 else item["title"]
        print(f"#{idx:<3} {item['duration_str']:<9} {item['view_count_str']:<9} {t_trunc:<45} {item['url']}")
    print("-" * 95)
    print(f"Total: {len(result_items)} video terdaftar (0 byte video diunduh).\n")
    return 0

def parse_time_spec(t_str: str) -> float:
    """Parse string waktu ke detik (mendukung '70', '01:10', '00:01:10')."""
    parts = t_str.strip().split(":")
    if len(parts) == 1:
        return float(parts[0])
    elif len(parts) == 2:
        return float(parts[0]) * 60 + float(parts[1])
    elif len(parts) == 3:
        return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
    else:
        raise ValueError(f"Format timestamp tidak dikenali: '{t_str}'")

def parse_section_arg(section_str: str) -> Tuple[str, str, float, float]:
    """Parse format section misal '00:01:10-00:01:20' atau '70-80'.
    Mengembalikan (start_raw, end_raw, start_sec, end_sec).
    """
    if not section_str or "-" not in section_str:
        raise ValueError("Format section harus '<start>-<end>' (contoh: '00:01:10-00:01:20' atau '70-80')")
    parts = section_str.strip().split("-", 1)
    s_raw, e_raw = parts[0].strip(), parts[1].strip()
    s_sec = parse_time_spec(s_raw)
    e_sec = parse_time_spec(e_raw)
    if s_sec < 0 or e_sec <= 0:
        raise ValueError("Timestamp start dan end harus bernilai positif")
    if s_sec >= e_sec:
        raise ValueError(f"Waktu mulai ({s_sec}s) harus lebih kecil dari waktu selesai ({e_sec}s)")
    return s_raw, e_raw, s_sec, e_sec

# ==============================================================================
# 2. MEDIA SUBCOMMAND (DOWNLOAD REFERENSI / VIRAL AUDIO)
# ==============================================================================
def download_media(
    url: str,
    out_dir: str,
    audio_only: bool = False,
    max_height: int = 480,
    name_prefix: Optional[str] = None,
    section: str = "",
    on_progress: Optional[Callable[[Dict[str, Any]], None]] = None
) -> Dict[str, Any]:
    """
    Download through the shared media engine (verified yt-dlp, cookie jar,
    pinned egress proxy, YouTube ID check and FFprobe QA), then atomically copy
    the verified library artifact into the caller's output directory.
    """
    import uuid
    from pathlib import Path
    from engine.media_fetcher import (
        _is_youtube_url,
        _validate_media_download_url,
        remove_generated_download_artifact,
    )

    # Let the shared downloader follow short-link redirects inside its pinned
    # egress proxy. Resolving them first with urllib would create a second,
    # unneeded network path outside yt-dlp/curl's process boundary.
    clean_url = str(url or "").strip()
    safe_url = _validate_media_download_url(clean_url)

    target_dir = resolve_path(out_dir)
    os.makedirs(target_dir, exist_ok=True)
    if not check_storage(target_dir, required_gb=1.0):
        raise RuntimeError(f"Storage di {target_dir} tidak cukup (butuh >= 1.0 GB)")

    try:
        bounded_height = max(144, min(int(max_height or 480), 2160))
    except (TypeError, ValueError):
        bounded_height = 480

    safe_prefix = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name_prefix or "")).strip("._-")
    safe_prefix = safe_prefix[:80] or "media"
    section_args = []
    if section:
        start_raw, end_raw, start_seconds, end_seconds = parse_section_arg(section)
        section_args = ["--start", start_raw, "--end", end_raw]

    job_id = uuid.uuid4().hex
    job_dir = os.path.join(target_dir, f".cs-download-{job_id}")
    os.makedirs(job_dir, exist_ok=False)
    final_path = None
    generated_library_path = None
    max_download_bytes = 512 * 1024 * 1024

    root_dir = os.path.realpath(get_root_dir())
    media_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "media_fetcher.py")
    command = [
        sys.executable,
        media_script,
        "download",
        "--url", safe_url,
        "--max-height", str(bounded_height),
        *section_args,
    ]
    if audio_only:
        command.append("--audio-only")

    child_env = os.environ.copy()
    child_env["CONTENTSTUDIO_ROOT"] = root_dir
    try:
        # Progress callbacks stay inside the cleanup guard: a failing observer
        # must not leave a temporary download directory behind.
        if on_progress:
            on_progress({
                "stage": "downloading",
                "pct": 10,
                "msg": "Mengunduh melalui media engine terverifikasi...",
            })
        if section and on_progress:
            on_progress({
                "stage": "processing",
                "pct": 5,
                "msg": f"Menyiapkan potongan {start_raw}–{end_raw}",
            })
        try:
            completed = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=620,
                check=False,
                cwd=root_dir,
                env=child_env,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Unduhan media melewati batas waktu 10 menit") from exc
        except OSError as exc:
            raise RuntimeError(f"Media engine tidak dapat dijalankan: {exc}") from exc

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "media engine gagal").strip()
            raise RuntimeError(f"Gagal mengunduh media: {detail[-500:]}")

        try:
            result = json.loads((completed.stdout or "").strip())
        except (TypeError, ValueError) as exc:
            raise RuntimeError("Media engine mengembalikan respons JSON yang tidak valid") from exc

        if not isinstance(result, dict) or result.get("status") != "ok":
            raise RuntimeError("Media engine tidak mengonfirmasi hasil unduhan yang berhasil")
        qa = result.get("qa")
        if not isinstance(qa, dict) or qa.get("passed") is not True:
            raise RuntimeError("Media engine tidak memberikan bukti FFprobe QA yang lulus")

        raw_file = str(result.get("file") or "").strip()
        if not raw_file:
            raise RuntimeError("Media engine tidak mengembalikan path file hasil unduhan")
        source_file = Path(raw_file)
        if not source_file.is_absolute():
            source_file = Path(root_dir) / source_file

        library_root = Path(root_dir) / "library"
        media_root = library_root / "media"
        try:
            library_stat = library_root.lstat()
            media_stat = media_root.lstat()
            file_stat = source_file.lstat()
        except OSError as exc:
            raise FileNotFoundError("File hasil unduhan tidak tersedia di media library") from exc

        import stat
        if (
            stat.S_ISLNK(library_stat.st_mode)
            or not stat.S_ISDIR(library_stat.st_mode)
            or stat.S_ISLNK(media_stat.st_mode)
            or not stat.S_ISDIR(media_stat.st_mode)
            or stat.S_ISLNK(file_stat.st_mode)
            or not stat.S_ISREG(file_stat.st_mode)
        ):
            raise RuntimeError("Path hasil unduhan bukan file reguler di media library")

        resolved_source = source_file.resolve(strict=True)
        if resolved_source.parent != media_root.resolve(strict=True):
            raise RuntimeError("Path hasil unduhan keluar dari media library")

        size_bytes = resolved_source.stat().st_size
        if size_bytes <= 0:
            raise FileNotFoundError("File hasil unduhan kosong")
        if size_bytes > max_download_bytes:
            raise RuntimeError("File unduhan melampaui batas maksimum 512 MiB")

        generated_library_path = str(resolved_source)
        suffix = resolved_source.suffix.lower()
        allowed_extensions = {
            ".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v",
            ".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg", ".opus",
        }
        if suffix not in allowed_extensions:
            raise RuntimeError("Ekstensi hasil unduhan tidak didukung")

        final_name = f"{safe_prefix}_{job_id[:8]}{suffix}"
        final_path = os.path.join(target_dir, final_name)
        staged_path = os.path.join(job_dir, final_name + ".part")
        shutil.copy2(str(resolved_source), staged_path)
        staged_stat = os.stat(staged_path, follow_symlinks=False)
        if not stat.S_ISREG(staged_stat.st_mode) or staged_stat.st_size != size_bytes:
            raise RuntimeError("Salinan hasil unduhan tidak lengkap")
        os.replace(staged_path, final_path)

        if on_progress:
            on_progress({
                "stage": "completed",
                "pct": 100,
                "msg": f"Unduhan dan FFprobe QA sukses: {final_path}",
            })

        return {
            "status": "ok",
            "file_path": final_path,
            "size_bytes": size_bytes,
            "qa": qa,
            "library_file": str(resolved_source),
            "video_id": result.get("videoId"),
        }
    except Exception:
        if final_path and os.path.isfile(final_path):
            try:
                os.unlink(final_path)
            except OSError:
                pass
        if generated_library_path:
            remove_generated_download_artifact(generated_library_path)
        raise
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)


# ==============================================================================
# IN-PROCESS AUTO-HUNTER (CLI AGENT TOOL)
# ==============================================================================

def hunt_media(
    query: str,
    media_type: str = "clip",
    duration: float = 6.0,
    out_dir: Optional[str] = None,
    tag: Optional[str] = None
) -> Dict[str, Any]:
    """
    Search YouTube through media_fetcher's verified zipapp/proxy/cookie path,
    then download the selected video through the same ID-checked FFprobe pipeline.
    """
    media_type = str(media_type or "clip").lower().strip()
    if media_type not in {"clip", "meme", "sfx"}:
        media_type = "clip"
    clean_query = str(query or "").strip()
    if not clean_query:
        return {"status": "error", "message": "Query pencarian media kosong."}

    # Reuse the local asset bank for memes and sound effects before going online.
    if media_type in {"meme", "sfx"}:
        try:
            from engine.assets import load_library
            library = load_library()
            query_tokens = [
                word for word in re.split(r"[^a-zA-Z0-9]+", clean_query.lower())
                if len(word) > 2
            ]
            for asset in library.get("assets", []):
                if asset.get("type") != media_type:
                    continue
                asset_name = str(asset.get("name") or "").lower()
                asset_tags = [str(value).lower() for value in asset.get("tags", [])]
                if any(token in asset_name or token in asset_tags for token in query_tokens):
                    asset_path = os.path.join(get_root_dir(), asset.get("path", ""))
                    if os.path.isfile(asset_path):
                        return {
                            "status": "ok",
                            "cached": True,
                            "path": asset_path,
                            "type": media_type,
                            "title": asset.get("name", clean_query),
                            "message": f"Ditemukan di cache bank aset: {os.path.basename(asset_path)}",
                        }
        except Exception:
            pass

    if not out_dir:
        if media_type == "meme":
            out_dir = os.path.join(get_root_dir(), "assets", "memes")
        elif media_type == "sfx":
            out_dir = os.path.join(get_root_dir(), "assets", "sfx")
        else:
            out_dir = os.path.join(get_root_dir(), "inbox")

    search_query = clean_query
    if media_type == "meme":
        search_query += " meme clip"
    elif media_type == "sfx":
        search_query += " sound effect"

    try:
        from engine.media_fetcher import search_media
        entries = search_media(search_query, media_type="video", limit=5, source="ytdlp")
    except Exception as exc:
        return {"status": "error", "message": f"Pencarian YouTube gagal: {str(exc)[:240]}"}

    eligible = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        try:
            item_duration = float(item.get("durationSec") or 0.0)
        except (TypeError, ValueError):
            continue
        if item_duration <= 0:
            continue
        if media_type == "clip" and 15.0 <= item_duration <= 1200.0:
            eligible.append((item, item_duration))
        elif media_type == "meme" and 0.5 <= item_duration <= 15.0:
            eligible.append((item, item_duration))
        elif media_type == "sfx" and 0.5 <= item_duration <= 6.0:
            eligible.append((item, item_duration))

    if eligible:
        target_entry, total_duration = eligible[0]
    else:
        available = []
        for item in entries:
            try:
                item_duration = float(item.get("durationSec") or 0.0)
            except (TypeError, ValueError):
                continue
            if item_duration > 0:
                available.append((item, item_duration))
        if not available:
            return {
                "status": "error",
                "message": f"Tidak ada video non-live berdurasi valid untuk '{clean_query}'.",
            }
        target_entry, total_duration = min(available, key=lambda pair: pair[1])

    video_url = str(target_entry.get("downloadUrl") or target_entry.get("source") or "").strip()
    if not video_url:
        return {"status": "error", "message": "Hasil YouTube tidak memiliki URL unduhan."}
    title = str(target_entry.get("title") or clean_query)

    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", title.lower())[:30].strip("_")
    if not slug:
        slug = f"hunt_{media_type}"

    section = ""
    if media_type == "clip":
        try:
            requested_duration = max(1.0, min(float(duration or 6.0), 120.0))
        except (TypeError, ValueError):
            requested_duration = 6.0
        start_seconds = max(0.0, total_duration * 0.35)
        end_seconds = min(start_seconds + requested_duration, total_duration)
        if end_seconds > start_seconds:
            section = f"{start_seconds:.1f}-{end_seconds:.1f}"

    download_result = download_media(
        url=video_url,
        out_dir=out_dir,
        audio_only=(media_type == "sfx"),
        max_height=480 if media_type == "sfx" else 1080,
        name_prefix=slug,
        section=section,
    )
    downloaded_file = str(download_result.get("file_path") or "")
    if not downloaded_file or not os.path.isfile(downloaded_file):
        return {"status": "error", "message": "Unduhan media tidak menghasilkan file yang dapat digunakan."}

    if media_type in {"meme", "sfx"}:
        try:
            from engine.assets import scan_assets_library
            scan_assets_library()
        except Exception:
            pass

    return {
        "status": "ok",
        "cached": False,
        "type": media_type,
        "title": title,
        "path": downloaded_file,
        "duration": float(duration or 6.0) if media_type == "clip" else total_duration,
        "section": section,
        "video_id": target_entry.get("id"),
        "qa": download_result.get("qa"),
    }


# ==============================================================================
# MEDIA AND STOCK CLI HANDLERS
# ==============================================================================
def cmd_media(args):
    """Download one reference video/audio through the shared, validated engine."""
    try:
        result = download_media(
            url=args.url,
            out_dir=args.out,
            audio_only=bool(args.audio_only),
            max_height=int(args.max_height or 480),
            name_prefix=args.name,
            section=getattr(args, "section", "") or "",
        )
        downloaded_file = str(result.get("file_path") or "")
        if not downloaded_file or not os.path.isfile(downloaded_file):
            raise RuntimeError("Media engine tidak menghasilkan file yang dapat digunakan.")
        size_mb = int(result.get("size_bytes") or os.path.getsize(downloaded_file)) / (1024 * 1024)
        print(f"\n  ✓ Unduhan dan FFprobe QA berhasil: {downloaded_file} ({size_mb:.2f} MB)")
        print(f"FILE_PATH={downloaded_file}")
        return 0
    except Exception as exc:
        print(f"[!] Gagal mengunduh media: {str(exc)[:400]}", file=sys.stderr)
        return 1


def cmd_stock(args):
    """Search multiple stock providers, download verified files, and write a manifest."""
    try:
        query = str(args.query or "").strip()
        if not query:
            print("[!] Kueri stok kosong.", file=sys.stderr)
            return 1

        out_dir = resolve_path(args.out)
        os.makedirs(out_dir, exist_ok=True)
        if not check_storage(out_dir, required_gb=1.0):
            print(f"[!] Storage di {out_dir} tidak cukup (butuh >= 1 GB).", file=sys.stderr)
            return 1

        orientation = str(args.orientation or "portrait").lower()
        if orientation not in {"portrait", "landscape"}:
            raise ValueError("Orientasi stok harus portrait atau landscape.")
        limit = max(1, min(int(args.limit or 3), 12))
        max_height = max(144, min(int(args.max_height or 1080), 2160))
        provider = str(args.provider or "auto").lower()
        supported = {"auto", "wikimedia", "archive", "pexels", "pixabay", "ytdlp"}
        if provider not in supported:
            raise ValueError(f"Provider stok tidak didukung: {provider}")

        from engine.media_fetcher import search_media

        # Keep the legacy 'auto' stock behavior focused on stock-media sources.
        # YouTube remains available as an explicit provider, not an implicit
        # stock-footage substitution.
        providers = ["wikimedia", "archive", "pexels", "pixabay"] if provider == "auto" else [provider]
        candidates = []
        search_errors = []
        seen = set()
        for source in providers:
            try:
                found = search_media(
                    query,
                    media_type="video",
                    limit=limit,
                    orientation=orientation,
                    source=source,
                )
            except Exception as exc:
                search_errors.append({"provider": source, "message": str(exc)[:300]})
                continue

            for item in found:
                if not isinstance(item, dict) or item.get("type") != "video":
                    continue
                direct_url = str(item.get("downloadUrl") or "").strip()
                if not direct_url:
                    continue
                try:
                    width = int(item.get("width") or 0)
                    height = int(item.get("height") or 0)
                except (TypeError, ValueError, OverflowError):
                    width, height = 0, 0
                if width > 0 and height > 0:
                    if orientation == "portrait" and width > height:
                        continue
                    if orientation == "landscape" and height > width:
                        continue
                    if height > max_height:
                        continue
                identity = (
                    f"{item.get('provider') or source}:{item.get('id')}"
                    if item.get("id") else direct_url
                )
                if identity in seen:
                    continue
                seen.add(identity)
                candidates.append((source, item, width, height))
                if len(candidates) >= limit:
                    break
            if len(candidates) >= limit:
                break

        videos = []
        download_errors = []
        real_out_dir = os.path.realpath(out_dir)
        if not candidates:
            search_errors.append({
                "provider": provider,
                "message": "Tidak ada kandidat video yang cocok dengan orientasi dan batas resolusi.",
            })

        for index, (source, item, width, height) in enumerate(candidates, 1):
            title = str(item.get("title") or query)
            prefix = f"stock_{index:02d}"
            try:
                downloaded = download_media(
                    url=str(item.get("downloadUrl") or ""),
                    out_dir=out_dir,
                    audio_only=False,
                    max_height=max_height,
                    name_prefix=prefix,
                )
                file_path = os.path.realpath(str(downloaded.get("file_path") or ""))
                if (
                    not file_path
                    or not os.path.isfile(file_path)
                    or os.path.commonpath((real_out_dir, file_path)) != real_out_dir
                ):
                    raise RuntimeError("Unduhan tidak menghasilkan file reguler di direktori stok.")
                qa = downloaded.get("qa")
                if not isinstance(qa, dict) or qa.get("passed") is not True:
                    raise RuntimeError("Hasil stok tidak memiliki bukti FFprobe QA yang lulus.")
                videos.append({
                    "id": str(item.get("id") or ""),
                    "provider": str(item.get("provider") or source),
                    "title": title,
                    "file": os.path.basename(file_path),
                    "path": file_path,
                    "source_url": str(item.get("sourcePageUrl") or item.get("source") or ""),
                    "credit": str(item.get("credit") or item.get("author") or ""),
                    "duration": float(item.get("durationSec") or qa.get("durationSec") or 0),
                    "width": width or int(qa.get("width") or 0),
                    "height": height or int(qa.get("height") or 0),
                    "size_bytes": int(downloaded.get("size_bytes") or os.path.getsize(file_path)),
                    "license": str(item.get("license") or ""),
                    "license_url": str(item.get("licenseUrl") or ""),
                    "attribution_required": item.get("attributionRequired"),
                    "qa": qa,
                })
                print(f"  ✓ [{index}/{len(candidates)}] {title[:90]} → {os.path.basename(file_path)}")
            except Exception as exc:
                download_errors.append({
                    "provider": str(item.get("provider") or source),
                    "title": title[:160],
                    "message": str(exc)[:300],
                })
                print(f"  [!] Gagal mengunduh {title[:80]}: {str(exc)[:180]}", file=sys.stderr)

        manifest = {
            "query": query,
            "provider": provider,
            "providers_searched": providers,
            "orientation": orientation,
            "max_height": max_height,
            "requested_count": limit,
            "count": len(videos),
            "status": "ok" if videos and not (search_errors or download_errors) else (
                "partial" if videos else "error"
            ),
            "videos": videos,
            "search_errors": search_errors,
            "download_errors": download_errors,
        }
        manifest_file = os.path.join(out_dir, "stock_manifest.json")
        manifest_fd, manifest_tmp = tempfile.mkstemp(
            prefix=".stock_manifest-", suffix=".tmp", dir=out_dir
        )
        try:
            with os.fdopen(manifest_fd, "w", encoding="utf-8") as stream:
                json.dump(manifest, stream, indent=2, ensure_ascii=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(manifest_tmp, manifest_file)
        finally:
            try:
                if os.path.exists(manifest_tmp):
                    os.unlink(manifest_tmp)
            except OSError:
                pass

        print(f"\n[*] Manifest stok tersimpan: {manifest_file}")
        print(f"[*] Berhasil mengunduh {len(videos)} dari maksimal {limit} video.")
        if not videos:
            return 1
        return 0
    except Exception as exc:
        print(f"[!] Proses stok gagal: {str(exc)[:400]}", file=sys.stderr)
        return 1


# ==============================================================================
# MAIN ROUTER
# ==============================================================================
def main():
    parser = argparse.ArgumentParser(description="ContentStudio Media & Stock Fetcher (engine/fetch.py)")
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # channel
    p_chan = subparsers.add_parser("channel", help="Ekstraksi metadata channel/playlist tanpa download")
    p_chan.add_argument("url", help="URL channel, playlist, atau kueri pencarian YouTube")
    p_chan.add_argument("--limit", type=int, default=8, help="Maksimal video yang didaftarkan (default 8)")
    p_chan.add_argument("--out", required=True, help="Path output file list.json")
    p_chan.add_argument("--sort", choices=["latest", "popular"], default="latest", help="Pengurutan (default latest)")
    p_chan.add_argument("--max-dur", type=float, default=0.0, help="Filter durasi maksimal video dalam detik")
    p_chan.set_defaults(func=cmd_channel)

    # media
    p_med = subparsers.add_parser("media", help="Download 1 video referensi atau audio viral")
    p_med.add_argument("url", help="URL video/audio")
    p_med.add_argument("--out", required=True, help="Direktori penyimpanan hasil unduhan")
    p_med.add_argument("--audio-only", action="store_true", help="Hanya unduh audio (mp3)")
    p_med.add_argument("--max-height", type=int, default=480, help="Maksimal tinggi video pixel (default 480p)")
    p_med.add_argument("--name", default="", help="Nama prefix file hasil unduhan")
    p_med.add_argument("--section", default="", help="Potong rentang detik tertentu saja (contoh: '00:01:10-00:01:20' atau '70-80')")
    p_med.set_defaults(func=cmd_media)

    # stock
    p_stk = subparsers.add_parser("stock", help="Cari dan unduh video stok melalui media engine bersama")
    p_stk.add_argument("query", help="Kueri pencarian stok (misal: 'forest rain', 'cinematic coffee')")
    p_stk.add_argument("--out", required=True, help="Direktori penyimpanan video stok")
    p_stk.add_argument("--orientation", choices=["portrait", "landscape"], default="portrait", help="Orientasi (default portrait)")
    p_stk.add_argument("--limit", type=int, default=3, help="Jumlah video yang diunduh (default 3)")
    p_stk.add_argument("--max-height", type=int, default=1080, help="Maksimal tinggi video pixel (default 1080p)")
    p_stk.add_argument("--provider", choices=["auto", "wikimedia", "archive", "pexels", "pixabay", "ytdlp"], default="auto", help="Penyedia pencarian (default auto; termasuk Wikimedia, Archive Movies, Pexels/Pixabay)")
    p_stk.set_defaults(func=cmd_stock)

    args = parser.parse_args()
    return args.func(args)

if __name__ == "__main__":
    sys.exit(main() or 0)
