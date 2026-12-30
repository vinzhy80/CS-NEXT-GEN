from __future__ import annotations

import os
from pathlib import Path

from engine import media_fetcher


def test_require_installed_ytdlp_prefers_verified_user_cache(tmp_path, monkeypatch):
    cached = tmp_path / "cache" / "yt-dlp"
    cached.parent.mkdir()
    cached.write_text("#!/usr/bin/env python3\n")
    cached.chmod(0o700)
    system = tmp_path / "usr" / "bin" / "yt-dlp"
    system.parent.mkdir(parents=True)
    system.write_text("#!/usr/bin/env python3\n")
    system.chmod(0o700)

    monkeypatch.setattr(media_fetcher, "_ensure_cache_bin", lambda: cached.parent)
    monkeypatch.setattr(media_fetcher.shutil, "which", lambda _: str(system))

    assert media_fetcher._require_installed_ytdlp() == cached


def test_require_installed_ytdlp_falls_back_to_runtime_package(tmp_path, monkeypatch):
    system = tmp_path / "usr" / "bin" / "yt-dlp"
    system.parent.mkdir(parents=True)
    system.write_text("#!/usr/bin/python3\n")
    system.chmod(0o755)

    monkeypatch.setattr(media_fetcher, "_ensure_cache_bin", lambda: tmp_path / "empty-cache")
    monkeypatch.setattr(media_fetcher.shutil, "which", lambda _: str(system))

    assert media_fetcher._require_installed_ytdlp() == system.resolve()


def test_require_installed_ytdlp_rejects_missing_or_non_executable(tmp_path, monkeypatch):
    system = tmp_path / "usr" / "bin" / "yt-dlp"
    system.parent.mkdir(parents=True)
    system.write_text("#!/usr/bin/python3\n")
    system.chmod(0o600)

    monkeypatch.setattr(media_fetcher, "_ensure_cache_bin", lambda: tmp_path / "empty-cache")
    monkeypatch.setattr(media_fetcher.shutil, "which", lambda _: str(system))

    try:
        media_fetcher._require_installed_ytdlp()
    except RuntimeError as exc:
        assert "yt-dlp belum tersedia" in str(exc)
    else:
        raise AssertionError("non-executable yt-dlp must be rejected")


def test_ytdlp_command_uses_active_python_interpreter(tmp_path, monkeypatch):
    executable = tmp_path / "yt-dlp"
    monkeypatch.setattr(media_fetcher.sys, "executable", "/usr/bin/python3")

    assert media_fetcher._ytdlp_command(executable, ["--version"]) == [
        "/usr/bin/python3", str(executable), "--version"
    ]
