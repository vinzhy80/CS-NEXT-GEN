# Agent Runtime

## Current implementation facts
The production Android Chat currently uses the CS-owned local runtime:
- `android/app/src/main/assets/studio-bridge.js` — authenticated loopback bridge and Python process boundary.
- `engine/studio_cli.py` — application CLI and tool entrypoint.
- `engine/llm_hub.py` — provider request/stream handling, strict tool-call validation and tool dispatch.
- `engine/provider_config.py` and `engine/provider_registry.json` — provider/model catalogue, credentials, capabilities and connection checks.
- `engine/task_router.py` — task-aware Auto Router.
- `engine/csnext_tools.py` — allowlisted access to current CS-next domain operations.

The Cybara framework, gateway and binaries are not runtime dependencies. Useful product capabilities must be implemented as CS-owned domain modules and explicit tool handlers.

## Required product interaction model
The product architecture is defined in `docs/architecture/PRODUCT_CONSTITUTION.md`:
- Each Workspace owns a dedicated content-production Conversation and its DNA/context.
- Studio is a contextual editor opened from the active Workspace Conversation. It must reuse that Conversation's asset/composition storage and must not expose an independent editing Chat.
- There is no second user-facing Project layer. Existing Project-scoped persistence, identifiers and APIs are transitional implementation details that must be migrated, adapted or hidden behind the Workspace/Conversation model without losing user data.
- Opening Studio binds editor state to the selected Workspace/Conversation; do not copy assets into a second workspace or expose a transfer workflow.
- Studio editing capabilities are independently invocable; do not impose a fixed image/video/audio processing sequence.

## Integration status — do not overstate
The Android Chat request path is hosted by `llm_hub.py` and `studio_cli.py`. For CS-next Workspace tool tasks without unsupported attachment/provider conditions, `llm_hub.py` invokes `agent_service.start_agent_run`, which runs the durable `AgentOrchestrator` with a scoped allowlisted `csnext_workspace` tool and optional public-media discovery. Ordinary chat remains on the direct streaming hub path; unsupported provider/attachment cases retain the legacy bounded fallback. Regression coverage is in `tests/test_p0_chat_routing.py` and agent-service tests.

This is a partial integration, not a claim that every Android request uses the orchestrator. Likewise, the existence of CS-next research, planning, editing, render or QC modules does not prove that all are exposed through complete end-to-end Android workflows.

## Provider policy
- Auto Router may select only explicitly verified free models with capabilities suitable for the task.
- Paid models are available only through explicit user selection/opt-in and must be visibly labelled.
- No automatic paid selection or silent paid fallback.
- Any future paid-auto fallback requires a separate explicit setting, visible cost disclosure, provider-side spending controls and reliable usage accounting.
- App-private file permissions are not equivalent to Android Keystore encryption. Describe credential protection accurately.
- Never claim a provider is configured or working without a real successful connection check.
- Provider credentials must never be written to agent run records, logs or exported content.

## Tool and security boundary
- Expose fixed allowlisted domain operations only. Do not expose arbitrary shell commands, arbitrary filesystem paths, arbitrary Python execution or unrestricted network requests to the model.
- Validate Workspace and Conversation ownership/scope on every operation. During migration, legacy Project identifiers may exist internally, but must not reappear as a duplicate user-facing product concept.
- Destructive actions, publishing and consequential external account mutations require approval originating from a user-initiated UI action. A model-provided flag is not proof of consent.
- External publication remains separate from manual export unless an explicitly approved publishing integration is implemented.

## Persistence, jobs and migration
- Persist conversations, research/evidence, references, assets, edits, render jobs, outputs and provenance in app-private storage with recoverable state.
- Long-running jobs need progress, bounded retries, cancellation, restart recovery and clear error states.
- Migrate legacy Project-scoped records into Conversation/workspace-aligned ownership safely. Preserve identifiers as internal migration references if needed; never silently discard user data.
- Keep CS-next data separated from legacy CS schemas until an explicit validated migration exists.
- Preserve the render-worker ownership contract: the Android Node bridge starts one persistent `engine/render_queue_worker.py`; short-lived API/Chat subprocesses set `CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER=1`, persist jobs without starting daemon worker threads, and propagate cancellation through durable state.
- Do not introduce concurrent render workers or break process locking and cross-process cancellation.

## Runtime target
The product target is a private embedded ARM64 Debian-compatible Linux userspace managed by the APK. If the current bootstrap is a pinned Termux bootstrap rather than an actual Debian root filesystem, that is an acceptance gap. Do not describe it as Debian until verified. Core operation must not depend on a separately installed Termux app, root, ADB or a hosted Vercel/Replit runtime.

## Verification language
Use PASS, FAIL, NOT VERIFIED and SKIPPED accurately. A source file, test file, successful compile, server start, workflow submission or artifact upload alone is not proof of end-to-end product completion. Every claim must identify the exact commit/runtime/device and the check actually performed.

## Rust runtime direction (2026-12-31)

The approved migration direction is documented in `docs/architecture/RUST_AGENT_RUNTIME_ADOPTION.md`.

- Rust is the preferred implementation language for a future native agent/provider runtime, subject to ARM64 PRoot validation and measured resource budgets.
- `rig-core = 0.47.2` is the pinned initial provider/model abstraction candidate for an isolated spike, not yet a production dependency. Use the minimal crate/features only; do not bundle the full Rig CLI/Bevy coding-agent harness. It is pre-1.0; dependency upgrades require explicit compatibility verification.
- Tokio is the async runtime. The official `rmcp` SDK is optional and should be added only when the Rust worker needs direct MCP protocol support.
- CS keeps ownership of provider/cost policy, approvals, tool authorization, durable run lifecycle, Workspace/Conversation state and domain operations. Rig must not create a competing orchestration layer.
- Kotlin remains the Android UI. Existing Python domain modules, provider catalogue and MCP server remain in place during migration and are replaced only after contract parity.
- No Rust code has been integrated at this checkpoint. Do not describe CS as Rust-based yet.

---

## Android runtime boundary (2026-12-31)

The selected Android sandbox implementation is recorded in [ANDROID_SANDBOX_ADOPTION.md](ANDROID_SANDBOX_ADOPTION.md). Use Mika's PRoot 5.4.0/Android patches and process launcher as the runtime reference, while retaining CS's Debian ARM64 rootfs and content-domain backend. The existing Node HTTP bridge remains the active path until the JSONL stdio bridge has feature parity; do not remove Node early.

The agent runtime remains a staged migration: one CS-owned orchestrator and provider policy, Rust/Tokio/Rig as an isolated spike, Python Content Engine as the domain system. The main chat currently still follows the legacy Node → Python operator/LLM Hub path; the newer AgentService is not yet the canonical Chat path. Consolidation and durable Conversation context remain required.
