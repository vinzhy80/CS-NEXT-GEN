"""Bounded local Job worker for CS-NEXT-GEN.

The worker claims one queued Job at a time through the lease mechanism, keeps
the lease alive with heartbeats, runs an allowlisted local executor, and records
the outcome. It can submit render work and run QC, but never selects providers,
changes billing tiers, or invokes an external agent gateway. Run as a supervisor child process:

  python3 -m engine.worker --workspace-id UUID --project-id UUID --once
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from typing import Any, Callable

from engine.jobs import (
    _lease_is_live, claim_job, finish_claimed_job, heartbeat_job, list_jobs,
    recover_expired_job,
)
from engine.workspaces import WorkspaceError


class JobExecutionError(Exception):
    """An executor failed with an explicit retry policy."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


Executor = Callable[[dict[str, Any]], dict[str, Any] | None]


def _safe_error(exc: BaseException) -> str:
    text = str(exc).strip() or type(exc).__name__
    return text[:1000]


def recover_expired_jobs(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    """Recover expired worker leases in this Project; live leases are untouched."""
    recovered: list[dict[str, Any]] = []
    for job in list_jobs(workspace_id, project_id, status="running"):
        if not job.get("worker_id") or not job.get("lease_expires_at"):
            continue
        if _lease_is_live(job):
            continue
        try:
            recovered.append(recover_expired_job(workspace_id, project_id, job["id"]))
        except WorkspaceError:
            # Another worker may have recovered or finished it concurrently.
            continue
    return recovered


def _oldest_queued(workspace_id: str, project_id: str, job_type: str | None) -> dict[str, Any] | None:
    queued = list_jobs(workspace_id, project_id, status="queued", job_type=job_type)
    if not queued:
        return None
    return sorted(queued, key=lambda item: (item.get("created_at", ""), item.get("id", "")))[0]


def run_claimed_job(
    workspace_id: str, project_id: str, job: dict[str, Any], *,
    executor: Executor, worker_id: str, lease_seconds: int = 120,
    heartbeat_interval: float | None = None,
) -> dict[str, Any]:
    """Claim, execute, and finish one queued Job."""
    claim = claim_job(workspace_id, project_id, job["id"], worker_id, lease_seconds=lease_seconds)
    lease_token = claim.pop("lease_token")
    public_job = dict(claim)
    interval = heartbeat_interval if heartbeat_interval is not None else max(5.0, min(lease_seconds / 3.0, 60.0))
    stop = threading.Event()

    def keep_lease_alive() -> None:
        while not stop.wait(interval):
            try:
                heartbeat_job(
                    workspace_id, project_id, public_job["id"], worker_id, lease_token,
                    lease_seconds=lease_seconds,
                )
            except WorkspaceError:
                return

    heartbeat_thread = threading.Thread(target=keep_lease_alive, daemon=True)
    heartbeat_thread.start()
    try:
        try:
            result = executor(public_job)
        except JobExecutionError as exc:
            return finish_claimed_job(
                workspace_id, project_id, public_job["id"], worker_id, lease_token,
                error=_safe_error(exc), retryable=exc.retryable,
            )
        except Exception as exc:
            return finish_claimed_job(
                workspace_id, project_id, public_job["id"], worker_id, lease_token,
                error=f"Executor gagal: {_safe_error(exc)}", retryable=False,
            )
        if result is not None and not isinstance(result, dict):
            return finish_claimed_job(
                workspace_id, project_id, public_job["id"], worker_id, lease_token,
                error="Executor harus mengembalikan objek JSON atau None", retryable=False,
            )
        return finish_claimed_job(
            workspace_id, project_id, public_job["id"], worker_id, lease_token,
            result=result, error=None,
        )
    finally:
        stop.set()
        heartbeat_thread.join(timeout=1.0)


def run_once(
    workspace_id: str, project_id: str, *,
    executor: Executor, worker_id: str = "csnext-worker",
    lease_seconds: int = 120, job_type: str | None = None,
    heartbeat_interval: float | None = None,
) -> dict[str, Any]:
    """Recover expired leases, then process at most one queued Job."""
    recovered = recover_expired_jobs(workspace_id, project_id)
    job = _oldest_queued(workspace_id, project_id, job_type)
    if job is None:
        return {"processed": None, "recovered": recovered}
    processed = run_claimed_job(
        workspace_id, project_id, job, executor=executor, worker_id=worker_id,
        lease_seconds=lease_seconds, heartbeat_interval=heartbeat_interval,
    )
    return {"processed": processed, "recovered": recovered}


def run_loop(
    workspace_id: str, project_id: str, *,
    executor: Executor, worker_id: str = "csnext-worker",
    lease_seconds: int = 120, job_type: str | None = None,
    poll_interval: float = 2.0, max_jobs: int | None = None,
    stop_event: threading.Event | None = None,
    heartbeat_interval: float | None = None,
) -> int:
    """Process queued Jobs one at a time until stopped. Returns processed count."""
    if isinstance(poll_interval, bool) or not isinstance(poll_interval, (int, float)) or not 0.1 <= poll_interval <= 300:
        raise ValueError("poll_interval harus antara 0.1 dan 300 detik")
    if max_jobs is not None and (isinstance(max_jobs, bool) or not isinstance(max_jobs, int) or max_jobs < 1):
        raise ValueError("max_jobs harus bilangan bulat positif")
    processed_count = 0
    while True:
        if stop_event is not None and stop_event.is_set():
            return processed_count
        outcome = run_once(
            workspace_id, project_id, executor=executor, worker_id=worker_id,
            lease_seconds=lease_seconds, job_type=job_type,
            heartbeat_interval=heartbeat_interval,
        )
        if outcome["processed"] is not None:
            processed_count += 1
            if max_jobs is not None and processed_count >= max_jobs:
                return processed_count
            continue
        if stop_event is not None:
            if stop_event.wait(poll_interval):
                return processed_count
        else:
            time.sleep(poll_interval)


def make_csnext_executor(workspace_id: str, project_id: str) -> Executor:
    """Build a local, allowlisted executor for CS-NEXT-GEN domain Jobs."""
    def execute(job: dict[str, Any]) -> dict[str, Any]:
        job_type = str(job.get("type") or "")
        payload = job.get("input") if isinstance(job.get("input"), dict) else {}

        if job_type == "project.qc":
            from engine.quality_control import build_project_qc_report
            return build_project_qc_report(
                workspace_id,
                project_id,
                edit_project_id=payload.get("edit_project_id"),
                render_id=payload.get("render_id"),
            )

        if job_type == "content.validate":
            from engine.content_validation import validate_content_payload
            artifact_type = payload.get("artifact_type")
            content = payload.get("content")
            if not isinstance(artifact_type, str) or not isinstance(content, dict):
                raise JobExecutionError(
                    "content.validate memerlukan artifact_type dan objek content",
                    retryable=False,
                )
            return validate_content_payload(artifact_type, content)

        if job_type == "render.submit":
            from engine.render_queue import submit_render_job
            kind = payload.get("kind", "video")
            data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
            return submit_render_job(workspace_id, project_id, kind, data)

        if job_type == "render.get":
            from engine.render_queue import get_render_job
            job_id = payload.get("render_job_id")
            if not isinstance(job_id, str) or not job_id.strip():
                raise JobExecutionError("render.get memerlukan render_job_id", retryable=False)
            return get_render_job(workspace_id, project_id, job_id)

        if job_type == "render.cancel":
            from engine.render_queue import cancel_render_job
            job_id = payload.get("render_job_id")
            if not isinstance(job_id, str) or not job_id.strip():
                raise JobExecutionError("render.cancel memerlukan render_job_id", retryable=False)
            return cancel_render_job(workspace_id, project_id, job_id)

        if job_type == "render.retry":
            from engine.render_queue import retry_render_job
            job_id = payload.get("render_job_id")
            if not isinstance(job_id, str) or not job_id.strip():
                raise JobExecutionError("render.retry memerlukan render_job_id", retryable=False)
            return retry_render_job(workspace_id, project_id, job_id)

        raise JobExecutionError(
            f"Jenis Job tidak diizinkan oleh worker CS-NEXT-GEN: {job_type or '(kosong)'}",
            retryable=False,
        )

    return execute


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CS-NEXT-GEN local bounded Job worker")
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--worker-id", default="csnext-worker")
    parser.add_argument("--lease-seconds", type=int, default=120)
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument("--job-type", default=None)
    parser.add_argument("--once", action="store_true")
    options = parser.parse_args(argv)

    if options.lease_seconds < 15 or options.lease_seconds > 3600:
        print("lease-seconds harus 15–3600", file=sys.stderr)
        return 2
    if options.poll_interval < 0.25 or options.poll_interval > 60:
        print("poll-interval harus 0.25–60", file=sys.stderr)
        return 2

    try:
        executor = make_csnext_executor(options.workspace_id, options.project_id)
        if options.once:
            outcome = run_once(
                options.workspace_id, options.project_id, executor=executor,
                worker_id=options.worker_id, lease_seconds=options.lease_seconds,
                job_type=options.job_type,
            )
            print(json.dumps(outcome, ensure_ascii=False))
            return 0
        run_loop(
            options.workspace_id, options.project_id, executor=executor,
            worker_id=options.worker_id, lease_seconds=options.lease_seconds,
            job_type=options.job_type, poll_interval=options.poll_interval,
        )
        return 0
    except (JobExecutionError, ValueError, WorkspaceError) as exc:
        print(f"Worker gagal: {_safe_error(exc)}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
