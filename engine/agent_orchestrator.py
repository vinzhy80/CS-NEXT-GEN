"""CS-NEXT-GEN-owned, provider-agnostic agent orchestration.

The orchestrator owns run lifecycle and tool policy; it does not ship a model,
API key, external agent binary, or paid fallback. The application injects its
existing provider router as the model callable. Tools are registered by the
application and are never selected by arbitrary import or shell execution.
"""
from __future__ import annotations

import json
import fcntl
import os
import re
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Mapping

MAX_STEPS = 24
MAX_TOOL_RESULT_CHARS = 7_500_000
MAX_PROMPT_CHARS = 48_000
_ID = re.compile(r"^[a-f0-9-]{36}$")
_TERMINAL = frozenset({"completed", "failed", "cancelled", "denied"})


class AgentError(Exception):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    handler: Callable[[dict[str, Any]], Any]
    description: str = ""
    requires_approval: bool = False
    input_validator: Callable[[dict[str, Any]], dict[str, Any]] | None = None


@dataclass
class AgentRun:
    run_id: str
    workspace_id: str
    project_id: str | None
    status: str
    prompt: str
    created_at: float
    updated_at: float
    step: int = 0
    messages: list[dict[str, Any]] = field(default_factory=list)
    pending_approval: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    provider: str = ""
    model: str = ""


class JsonRunStore:
    """Atomic JSON persistence; one file per run, no credential persistence."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _path(self, run_id: str) -> Path:
        if not _ID.fullmatch(run_id):
            raise AgentError("Invalid run id")
        return self.root / (run_id + ".json")

    @contextmanager
    def run_lock(self, run_id: str):
        """Cross-thread and cross-process exclusive lock for one durable run."""
        lock_path = self.root / (self._path(run_id).stem + ".lock")
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(lock_path, flags, 0o600)
        except OSError as exc:
            raise AgentError("Unable to acquire durable run lock") from exc
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def save(self, run: AgentRun) -> None:
        path = self._path(run.run_id)
        payload = json.dumps(asdict(run), ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            fd, temp = tempfile.mkstemp(prefix=".run-", dir=str(self.root))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp, path)
            finally:
                if os.path.exists(temp):
                    os.unlink(temp)

    def get(self, run_id: str) -> AgentRun:
        with self._lock:
            try:
                data = json.loads(self._path(run_id).read_text(encoding="utf-8"))
            except FileNotFoundError as exc:
                raise AgentError("Run not found") from exc
        return AgentRun(**data)

    def list(self, workspace_id: str, limit: int = 50) -> list[AgentRun]:
        if not isinstance(limit, int) or not 1 <= limit <= 200:
            raise AgentError("Invalid list limit")
        runs = []
        with self._lock:
            paths = list(self.root.glob("*.json"))
        for path in paths:
            try:
                item = self.get(path.stem)
            except (AgentError, ValueError, TypeError):
                continue
            if item.workspace_id == workspace_id:
                runs.append(item)
        return sorted(runs, key=lambda item: item.created_at, reverse=True)[:limit]


def _serialized_run(method):
    """Serialize a run transition across threads and independent worker processes."""
    @wraps(method)
    def wrapped(self, run_or_id, *args, **kwargs):
        run_id = run_or_id.run_id if isinstance(run_or_id, AgentRun) else run_or_id
        if not isinstance(run_id, str) or not _ID.fullmatch(run_id):
            raise AgentError("Invalid run id")
        with self.store.run_lock(run_id):
            return method(self, run_or_id, *args, **kwargs)
    return wrapped


class AgentOrchestrator:
    """Bounded tool-calling loop with durable state and explicit approvals.

    model(messages, tools) must return a mapping:
      {"type":"final","content":"..."}
      {"type":"tool_call","name":"...","arguments":{...}}
    Provider selection, free-tier eligibility and network transport stay in
    the injected model adapter; this class never silently changes providers.
    """

    def __init__(
        self,
        store: JsonRunStore,
        model: Callable[[list[dict[str, Any]], list[dict[str, str]]], Mapping[str, Any]],
        tools: list[ToolSpec] | None = None,
        max_steps: int = MAX_STEPS,
    ):
        if not callable(model):
            raise AgentError("A model adapter is required")
        if not 1 <= max_steps <= MAX_STEPS:
            raise AgentError("Invalid step limit")
        self.store, self.model, self.max_steps = store, model, max_steps
        self.tools: dict[str, ToolSpec] = {}
        for tool in tools or []:
            if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", tool.name):
                raise AgentError("Invalid tool name")
            if tool.name in self.tools:
                raise AgentError("Duplicate tool name")
            self.tools[tool.name] = tool

    def start(self, workspace_id: str, prompt: str, project_id: str | None = None) -> AgentRun:
        if not isinstance(workspace_id, str) or not workspace_id.strip() or len(workspace_id) > 160:
            raise AgentError("Workspace is required")
        if project_id is not None and (not isinstance(project_id, str) or not project_id.strip() or len(project_id) > 160):
            raise AgentError("Invalid project")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT_CHARS:
            raise AgentError("Prompt is empty or too long")
        now = time.time()
        run = AgentRun(str(uuid.uuid4()), workspace_id, project_id, "running", prompt.strip(),
                       now, now, messages=[{"role": "user", "content": prompt.strip()}])
        self.store.save(run)
        return self._advance(run)

    @_serialized_run
    def resume(self, run_id: str) -> AgentRun:
        run = self.store.get(run_id)
        if run.status in _TERMINAL:
            return run
        if run.status == "awaiting_approval":
            return run
        return self._advance(run)

    @_serialized_run
    def approve(self, run_id: str, approved: bool) -> AgentRun:
        run = self.store.get(run_id)
        if run.status != "awaiting_approval" or not run.pending_approval:
            raise AgentError("No approval is pending")
        pending = run.pending_approval
        run.pending_approval = None
        if not approved:
            run.status = "denied"
            run.messages.append({"role": "tool", "name": pending["name"], "content": "Action denied by user"})
            run.updated_at = time.time()
            self.store.save(run)
            return run
        try:
            result = self._execute(pending["name"], pending["arguments"])
            run.messages.append({"role": "tool", "name": pending["name"], "content": self._encode_result(result)})
            run.status = "running"
        except Exception as exc:
            run.status = "failed"
            run.error = str(exc)[:1000]
        run.updated_at = time.time()
        self.store.save(run)
        return self._advance(run) if run.status == "running" else run

    @_serialized_run
    def cancel(self, run_id: str) -> AgentRun:
        run = self.store.get(run_id)
        if run.status not in _TERMINAL:
            run.status = "cancelled"
            run.pending_approval = None
            run.updated_at = time.time()
            self.store.save(run)
        return run

    def _advance(self, run: AgentRun) -> AgentRun:
        while run.status == "running" and run.step < self.max_steps:
            run.step += 1
            try:
                response = self.model(run.messages, [
                    {"name": item.name, "description": item.description}
                    for item in self.tools.values()
                ])
                if not isinstance(response, Mapping):
                    raise AgentError("Model returned an invalid response")
                kind = response.get("type")
                if kind == "final":
                    content = response.get("content")
                    if not isinstance(content, str):
                        raise AgentError("Final response must be text")
                    run.result = {"content": content[:MAX_TOOL_RESULT_CHARS]}
                    run.status = "completed"
                    break
                if kind != "tool_call":
                    raise AgentError("Unsupported model response type")
                name, args = response.get("name"), response.get("arguments", {})
                if not isinstance(name, str) or name not in self.tools or not isinstance(args, dict):
                    raise AgentError("Tool is not allowlisted or arguments are invalid")
                spec = self.tools[name]
                clean_args = spec.input_validator(args) if spec.input_validator else args
                if not isinstance(clean_args, dict):
                    raise AgentError("Tool validator returned invalid arguments")
                if spec.requires_approval:
                    run.pending_approval = {"name": name, "arguments": clean_args}
                    run.status = "awaiting_approval"
                    break
                value = self._execute(name, clean_args)
                run.messages.append({"role": "tool", "name": name, "content": self._encode_result(value)})
            except Exception as exc:
                run.status = "failed"
                run.error = str(exc)[:1000]
                break
            run.updated_at = time.time()
            self.store.save(run)
        if run.status == "running":
            run.status = "failed"
            run.error = "Maximum agent step count reached"
        run.updated_at = time.time()
        self.store.save(run)
        return run

    def _execute(self, name: str, args: dict[str, Any]) -> Any:
        spec = self.tools.get(name)
        if spec is None:
            raise AgentError("Tool is not allowlisted")
        return spec.handler(args)

    @staticmethod
    def _encode_result(value: Any) -> str:
        encoded = json.dumps(value, ensure_ascii=False, default=str)
        return encoded[:MAX_TOOL_RESULT_CHARS]
