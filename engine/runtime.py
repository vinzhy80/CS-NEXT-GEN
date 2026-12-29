"""Application entry point wiring the free model adapter into the CS agent."""
from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from engine.agent_orchestrator import AgentOrchestrator, JsonRunStore, ToolSpec
from engine.free_model_router import FreeModelRouter


def create_agent(
    data_dir: str | Path,
    tools: list[ToolSpec] | None = None,
    environ: Mapping[str, str] | None = None,
) -> AgentOrchestrator:
    """Create the production agent with free-only inference routing.

    The caller owns data_dir and supplies domain tools; provider credentials
    remain in the process environment and are never copied into the run store.
    """
    return AgentOrchestrator(
        store=JsonRunStore(Path(data_dir) / "agent-runs"),
        model=FreeModelRouter(environ=environ if environ is not None else os.environ),
        tools=tools or [],
    )
