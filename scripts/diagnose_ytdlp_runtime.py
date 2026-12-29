#!/usr/bin/env python3
"""Network-free Android probes for the Python/yt-dlp Scudo investigation.

Run each mode in a fresh Python process and record its exit code/output.
Exit 134 is a native crash, not an expected provider/network failure.
No cookies, credentials, or user workspace files are read or modified.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

# Executing this file by path sets sys.path[0] to the scripts directory,
# not the project root. The probes import the adjacent engine package, so
# make that dependency explicit and independent of the caller's cwd.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _ok(mode: str, detail: str = "") -> None:
    print(f"PROBE_OK={mode}" + (f" {detail}" if detail else ""), flush=True)


def _runtime_facts() -> None:
    import platform
    import sysconfig

    preload = os.environ.get("LD_PRELOAD", "")
    facts = {
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "machine": platform.machine(),
        "android_api": (
            os.getandroidapilevel()
            if hasattr(os, "getandroidapilevel")
            else None
        ),
        "posix_spawn_available": hasattr(os, "posix_spawn"),
        "subprocess_posix_spawn_flag": getattr(
            subprocess, "_USE_POSIX_SPAWN", None
        ),
        "subprocess_vfork_flag_present": hasattr(subprocess, "_USE_VFORK"),
        "build_has_vfork": sysconfig.get_config_var("HAVE_VFORK"),
        "termux_exec_preloaded": any(
            Path(part).name == "libtermux-exec.so"
            for part in preload.split(":")
            if part
        ),
    }
    print("RUNTIME_FACTS=" + json.dumps(facts, sort_keys=True), flush=True)
    _ok("runtime-facts")


def _import_only() -> None:
    from engine import media_fetcher  # noqa: F401
    from engine.egress_proxy import PublicEgressProxy  # noqa: F401

    _ok("import-only")


def _child_python_failure(disable_posix_spawn: bool = False) -> None:
    previous = getattr(subprocess, "_USE_POSIX_SPAWN", None)
    if disable_posix_spawn and previous is not None:
        subprocess._USE_POSIX_SPAWN = False
    try:
        child = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; print('PROBE_CHILD_EXIT_1', file=sys.stderr); sys.exit(1)",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    finally:
        if disable_posix_spawn and previous is not None:
            subprocess._USE_POSIX_SPAWN = previous

    if child.returncode != 1 or "PROBE_CHILD_EXIT_1" not in (child.stderr or ""):
        raise RuntimeError(
            "Python child returned an unexpected result: "
            f"exit={child.returncode}; stderr={(child.stderr or '')[-300:]}"
        )
    mode = (
        "child-python-failure-posixspawn-off"
        if disable_posix_spawn
        else "child-python-failure"
    )
    _ok(mode)


def _child_python_failure_forced_fork() -> None:
    # A preexec_fn prevents CPython's vfork child path. This probe has no
    # background Python threads, so the callback is a no-op and never touches
    # application state. It is diagnostic only; do not copy to production.
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys; print('PROBE_CHILD_EXIT_1', file=sys.stderr); sys.exit(1)",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        preexec_fn=lambda: None,
    )
    try:
        stdout, stderr = process.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
        raise RuntimeError(
            "Forced-fork child timed out: "
            f"stdout={(stdout or '')[-200:]}; stderr={(stderr or '')[-200:]}"
        )

    if process.returncode != 1 or "PROBE_CHILD_EXIT_1" not in (stderr or ""):
        raise RuntimeError(
            "Forced-fork Python child returned an unexpected result: "
            f"exit={process.returncode}; stderr={(stderr or '')[-300:]}"
        )
    _ok("child-python-failure-forced-fork")


def _proxy_idle() -> None:
    from engine.egress_proxy import PublicEgressProxy

    with PublicEgressProxy():
        pass
    _ok("proxy-idle")


def _proxy_rejected_request() -> None:
    from engine.egress_proxy import PublicEgressProxy

    with PublicEgressProxy() as proxy:
        host, port = proxy._server.server_address[:2]
        with socket.create_connection((host, port), timeout=3) as client:
            client.settimeout(3)
            client.sendall(
                b"GET https://example.invalid/ HTTP/1.1\r\n"
                b"Host: example.invalid\r\n\r\n"
            )
            response = client.recv(1024)
    if not response.startswith(b"HTTP/1.1 403"):
        raise RuntimeError(
            "Loopback proxy did not reject the HTTPS absolute-form request "
            f"as expected: {response[:160]!r}"
        )
    _ok("proxy-rejected-request")


def _proxy_child_failure(disable_posix_spawn: bool = False) -> None:
    from engine.egress_proxy import PublicEgressProxy
    from engine.media_fetcher import _ytdlp_proxy_environment

    previous = getattr(subprocess, "_USE_POSIX_SPAWN", None)
    if disable_posix_spawn and previous is not None:
        subprocess._USE_POSIX_SPAWN = False
    try:
        with PublicEgressProxy() as proxy:
            child = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import sys; print('PROBE_CHILD_EXIT_1', file=sys.stderr); sys.exit(1)",
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
                env=_ytdlp_proxy_environment(proxy.proxy_url),
            )
    finally:
        if disable_posix_spawn and previous is not None:
            subprocess._USE_POSIX_SPAWN = previous

    if child.returncode != 1 or "PROBE_CHILD_EXIT_1" not in (child.stderr or ""):
        raise RuntimeError(
            "Python child behind idle egress proxy returned an unexpected result: "
            f"exit={child.returncode}; stderr={(child.stderr or '')[-300:]}"
        )
    mode = (
        "proxy-child-python-failure-posixspawn-off"
        if disable_posix_spawn
        else "proxy-child-python-failure"
    )
    _ok(mode)


def _proxy_child_failure_fork_exec() -> None:
    from engine.egress_proxy import PublicEgressProxy
    from engine.media_fetcher import _ytdlp_proxy_environment

    child_code = (
        "import sys; "
        "print('PROBE_CHILD_EXIT_1', file=sys.stderr); "
        "sys.exit(1)"
    )
    with PublicEgressProxy() as proxy:
        child_env = _ytdlp_proxy_environment(proxy.proxy_url)
        child_argv = [sys.executable, "-c", child_code]
        child_pid = os.fork()
        if child_pid == 0:
            # After fork, immediately exec or _exit. Do not run normal Python
            # cleanup in this child; the parent remains an independent process.
            try:
                os.execve(sys.executable, child_argv, child_env)
            except BaseException:
                os._exit(127)
        waited_pid, wait_status = os.waitpid(child_pid, 0)
        child_exit = os.waitstatus_to_exitcode(wait_status)
        if waited_pid != child_pid or child_exit != 1:
            raise RuntimeError(
                "Fork/exec child returned an unexpected result: "
                f"pid={waited_pid}; exit={child_exit}"
            )
    _ok("proxy-child-python-failure-fork-exec")


def _mock_search(success: bool) -> None:
    import contextlib
    import io
    from unittest.mock import patch

    from engine import media_fetcher

    calls = []

    def fake_run(args, **_kwargs):
        calls.append(list(args))
        if success:
            payload = {
                "id": "abcdefghijk",
                "title": "Runtime probe",
                "thumbnail": "https://i.ytimg.com/vi/abcdefghijk/default.jpg",
                "duration": 1,
                "uploader": "Probe",
            }
            return subprocess.CompletedProcess(
                args, 0, stdout=json.dumps(payload) + "\n", stderr=""
            )
        return subprocess.CompletedProcess(
            args,
            1,
            stdout="",
            stderr="ERROR: [youtube] Sign in to confirm you're not a bot",
        )

    stdout = io.StringIO()
    stderr = io.StringIO()
    search_args = [
        "--query",
        "runtime probe",
        "--source",
        "ytdlp",
        "--type",
        "video",
        "--limit",
        "1",
    ]

    with (
        patch.object(
            media_fetcher,
            "_require_installed_ytdlp",
            return_value=Path("/tmp/contentstudio-ytdlp-runtime-probe"),
        ),
        patch.object(media_fetcher, "_ytdlp_cookie_args", return_value=[]),
        patch.object(media_fetcher, "_load_stock_keys", return_value=(None, None)),
        patch.object(media_fetcher.subprocess, "run", side_effect=fake_run),
        patch.object(media_fetcher, "_log_step"),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        if success:
            media_fetcher.search(search_args)
            results = json.loads(stdout.getvalue())
            if len(results) != 1 or results[0].get("id") != "abcdefghijk":
                raise RuntimeError("CLI search did not return the expected mocked ID")
            if len(calls) != 1:
                raise RuntimeError(f"Expected one mocked yt-dlp call, got {len(calls)}")
            detail = f"results={len(results)} calls={len(calls)}"
        else:
            try:
                media_fetcher.search(search_args)
            except SystemExit as exc:
                if exc.code != 1:
                    raise RuntimeError(f"CLI search returned unexpected exit code: {exc.code}")
            else:
                raise RuntimeError("Mock YouTube challenge did not terminate CLI search")
            diagnostic = stderr.getvalue()
            if "Pencarian media gagal" not in diagnostic or "not a bot" not in diagnostic:
                raise RuntimeError(
                    "CLI search did not surface the expected YouTube challenge diagnostic"
                )
            if len(calls) != 3:
                raise RuntimeError(
                    f"Expected default/mweb/ios_producer attempts, got {len(calls)}"
                )
            detail = f"attempts={len(calls)} exit=1"

    # Emit the success marker only after stdout/stderr redirection has ended;
    # otherwise Kotlin's runtime runner sees an empty successful process.
    _ok("search-mock-success" if success else "search-mock-challenge", detail)

def _search_child_process(success: bool) -> None:
    """Exercise real child-Python launch, proxy lifetime, and yt-dlp client fallback.

    The executable is a temporary Python script with no network access. It emits
    either one valid search row or the same bot-challenge diagnostic returned by
    YouTube. Unlike _mock_search, this probe does not replace subprocess.run.
    """
    import contextlib
    import io
    import tempfile
    from unittest.mock import patch

    from engine import media_fetcher

    with tempfile.TemporaryDirectory(prefix="contentstudio-ytdlp-child-probe-") as temp:
        root = Path(temp)
        executable = root / "yt-dlp"
        call_log = root / "child-calls.jsonl"
        child_source = (
            f"#!{sys.executable}\n"
            "import json, os, pathlib, sys\n"
            "log = pathlib.Path(os.environ['CONTENTSTUDIO_YTDLP_PROBE_CALL_LOG'])\n"
            "with log.open('a', encoding='utf-8') as stream:\n"
            "    stream.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        )
        if success:
            child_source += (
                "print(json.dumps({"
                "'id':'abcdefghijk',"
                "'title':'Runtime child probe',"
                "'thumbnail':'https://i.ytimg.com/vi/abcdefghijk/default.jpg',"
                "'duration':1,"
                "'uploader':'Probe'"
                "}))\n"
            )
        else:
            child_source += (
                "print(\"ERROR: [youtube] Sign in to confirm you're not a bot\", file=sys.stderr)\n"
                "sys.exit(1)\n"
            )
        executable.write_text(child_source, encoding="utf-8")
        executable.chmod(0o755)

        search_error = None
        search_results = []
        with patch.dict(
            os.environ,
            {"CONTENTSTUDIO_YTDLP_PROBE_CALL_LOG": str(call_log)},
        ), patch.object(
            media_fetcher, "_ensure_cache_bin", return_value=root
        ), patch.object(
            media_fetcher, "_ytdlp_cookie_args", return_value=[]
        ), patch.object(
            media_fetcher, "_load_stock_keys", return_value=(None, None)
        ), patch.object(
            media_fetcher, "_log_step"
        ):
            try:
                search_results = media_fetcher._search_ytdlp("runtime child probe", 1)
            except RuntimeError as exc:
                search_error = str(exc)

        records = [
            json.loads(line)
            for line in call_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ] if call_log.is_file() else []

        if success:
            if search_error is not None or len(records) != 1:
                raise RuntimeError(
                    f"Real child search did not complete once: error={search_error!r}; calls={len(records)}"
                )
            if len(search_results) != 1 or search_results[0].get("id") != "abcdefghijk":
                raise RuntimeError("Real child search did not preserve the expected video ID")
            _ok("search-child-success", "child_processes=1 proxy_lifecycle=1")
            return

        if search_error is None:
            raise RuntimeError("Real child challenge was incorrectly accepted as a successful search")
        diagnostic = search_error.lower()
        if "pencarian youtube gagal" not in diagnostic or "not a bot" not in diagnostic:
            raise RuntimeError(
                "Real child challenge did not propagate the yt-dlp search error: "
                + search_error[-400:]
            )
        expected_clients = (None, "youtube:player_client=mweb", "youtube:player_client=ios_producer")
        if len(records) != len(expected_clients):
            raise RuntimeError(
                f"Expected three real child client attempts, got {len(records)}"
            )
        for index, (record, expected) in enumerate(zip(records, expected_clients)):
            actual = None
            if "--extractor-args" in record:
                actual = record[record.index("--extractor-args") + 1]
            if actual != expected:
                raise RuntimeError(
                    f"Unexpected client fallback at attempt {index + 1}: {actual!r}"
                )
        safe_detail = search_error.replace("\n", " ")[-320:]
        _ok(
            "search-child-challenge",
            "child_processes=3 proxy_lifecycle=3 final_exit=1 diagnostic=" + safe_detail,
        )

MODES = {
    "runtime-facts": _runtime_facts,
    "import-only": _import_only,
    "child-python-failure": lambda: _child_python_failure(False),
    "child-python-failure-posixspawn-off": lambda: _child_python_failure(True),
    "child-python-failure-forced-fork": _child_python_failure_forced_fork,
    "proxy-idle": _proxy_idle,
    "proxy-rejected-request": _proxy_rejected_request,
    "proxy-child-python-failure": lambda: _proxy_child_failure(False),
    "proxy-child-python-failure-posixspawn-off": lambda: _proxy_child_failure(True),
    "proxy-child-python-failure-fork-exec": _proxy_child_failure_fork_exec,
    "search-mock-success": lambda: _mock_search(True),
    "search-mock-challenge": lambda: _mock_search(False),
    "search-child-success": lambda: _search_child_process(True),
    "search-child-challenge": lambda: _search_child_process(False),
}


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in MODES:
        print("Available modes: " + ", ".join(sorted(MODES)), file=sys.stderr)
        return 2
    MODES[sys.argv[1]]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
