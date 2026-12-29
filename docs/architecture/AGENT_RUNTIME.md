# Agent Runtime

## Production Android Chat path

The Android Chat currently runs through the CS-owned local runtime:
- `android/app/src/main/assets/studio-bridge.js` — authenticated loopback bridge and Python process boundary.
- `engine/studio_cli.py` — application CLI and tool entrypoint.
- `engine/llm_hub.py` — provider request/stream handling, strict tool-call validation and tool dispatch.
- `engine/provider_config.py` and `engine/provider_registry.json` — provider and model catalogue, credentials, capabilities and connection checks.
- `engine/task_router.py` — task-aware Auto Router.
- `engine/csnext_tools.py` — allowlisted access to CS-next Workspace, Project, research, plan, edit, QC, content and export modules.

The Cybara framework, Cybara gateway and Cybara binaries are not runtime dependencies. Useful product capabilities are implemented as CS-owned domain modules and tool handlers.

## Provider policy

- Auto Router selects only explicitly verified free models with suitable capabilities.
- Paid models are available for explicit manual selection and are labelled as paid in the model picker.
- No automatic paid selection or silent paid fallback is permitted.
- A future paid-auto fallback requires an explicit setting, visible cost disclosure, provider-side spend limit and usage accounting.
- API keys are stored in the app-private runtime configuration with restrictive file permissions; this is sandbox protection, not Android Keystore encryption.
- Provider credentials are never written to agent run records or exported content.

## Standalone orchestration core

`engine/agent_orchestrator.py` provides a provider-agnostic bounded run lifecycle with durable state, Workspace/Project scope, allowlisted tools, approval gates, cancellation and recovery. `engine/agent_runtime.py` wires that core to the hybrid model adapter.

This standalone orchestrator is present as an application-owned orchestration core, but the current Android Chat request path still uses `llm_hub.py` and `studio_cli.py`. Do not claim that the standalone `AgentOrchestrator` has replaced the Chat execution loop until that integration is implemented and verified.

## CS-next domain tool boundary

`csnext_workspace` exposes a fixed operation allowlist. It cannot execute shell commands, arbitrary paths, arbitrary Python, network requests or third-party publication. Each operation validates Workspace and Project identifiers through the domain modules. Content approval requires an explicit confirmation flag. External publication is not exposed by this tool.

CS-next data is persisted under `CSNEXT_DATA_DIR` in the private embedded runtime, separate from legacy CS Workspace folders to avoid mixing the two schemas.

## Migration and lifecycle

- Do not port Cybara binaries, gateway services, clients, registration scripts or Cybara-specific configuration.
- Port useful domain operations as CS-NEXT-GEN modules and explicit tool handlers.
- Keep run state durable and bounded. Provider credentials must not enter run JSON.
- Destructive actions, publishing and other consequential external actions require explicit user approval.
- Report PASS, FAIL, NOT VERIFIED and SKIPPED only with evidence from the exact commit and runtime.


## Render worker lifecycle

The Android Node bridge starts one persistent `engine/render_queue_worker.py` process. Short-lived Python API and Chat subprocesses set `CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER=1`, persist render jobs without starting daemon threads, and leave scheduling to the persistent worker. The worker scans Workspace/Project render queues, recovers abandoned leases, and executes queued timeline/media jobs. Cancellation is propagated through the durable `cancel_requested` flag so the worker can observe requests made by a different process.
