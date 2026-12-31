> **SUPERSEDED (2026-12-31):** This Rust/Rig adoption proposal is no longer the target architecture. Do not implement Rig, Tokio or rmcp from this document. Follow [ENGINE_REPLACEMENT_DECISION.md](ENGINE_REPLACEMENT_DECISION.md) and [AGENT_RUNTIME.md](AGENT_RUNTIME.md).

# Rust Agent Runtime Adoption

Date: 2026-12-31 (Asia/Jakarta)
Status: **Architecture decision approved; implementation not started.**
Scope: CS-NEXT-GEN only.

## Decision

Adopt a Rust-first core runtime for agent execution and provider integration, using **`rig-core = 0.47.2` (pinned, pre-1.0)** as the provider/model abstraction candidate; do not bundle the full `rig` CLI or its Bevy coding-agent harness, Tokio for async execution, and the official Rust MCP SDK (`rmcp`) only where a Rust MCP client/server is actually needed.

This is a selective migration, not a rewrite of CS. Keep Kotlin/Jetpack Compose for Android UI. Keep existing Python domain modules and the CS-owned Workspace/Conversation/DNA/Research/Content Learning/asset/render APIs during migration. Preserve CS-owned approval, cost policy, tool allowlists, run lifecycle, persistence, cancellation, and recovery semantics. `rig-core` must not become a second competing orchestrator.

## Why this selection

- `rig-core` supplies provider-neutral model/completion/tool contracts, streaming, structured output and provider integrations. CS's existing `AgentOrchestrator` owns lifecycle and tool policy; do not add a second agent loop. Rig's cassette-backed provider tests can give repeatable offline coverage of recorded HTTP interactions.
- `rig-core` 0.47.2 is published and actively documented, but remains pre-1.0 and may introduce breaking changes. Pin the exact crate version and Cargo.lock; upgrades require explicit compatibility tests.
- `rmcp` is the official Rust SDK for MCP. It is an optional protocol adapter, not a reason to port all current MCP tools immediately.
- Tokio is a mature async runtime suitable for concurrent network I/O and cancellation.
- Avoid adding a mandatory PostgreSQL/Redis service to the Android-local runtime. Use a local durable store (existing store during the first migration stage; SQLite/event records may be evaluated for the Rust worker) and keep the worker embedded/managed by CS.

## Important performance correction

Rust is a strong choice for predictable memory use, native ARM64 execution, low-overhead concurrency and safe systems code. It is not categorically the fastest language for every workload. For remote LLM calls, provider latency, rate limits, quotas and model behavior usually dominate runtime. A Rust rewrite will not repair an unavailable provider, exhausted credits, unsupported tool calling, invalid model output or poor model reasoning. The design must classify and recover from those failures rather than promise that language choice eliminates them.

## Target boundary

Android Kotlin UI -> existing authenticated CS bridge -> managed Rust worker (newline-delimited JSON over stdio; no new unauthenticated listening port) -> `rig-core` provider adapter + CS-owned run state machine -> allowlisted CS domain operations through a narrow adapter to existing Python modules and/or approved MCP tools.

The worker must be built and tested for the actual Android ARM64 Debian/PRoot target. Do not introduce JNI solely to call Rust if the managed worker boundary is simpler and safer. Do not claim Android compatibility based only on a desktop build.

## Ownership rules

1. CS remains the source of truth for provider catalogue, credentials, explicit free/paid selection, model capability verification, user consent, Workspace/Conversation scope and tool authorization.
2. No silent paid fallback. `rig-core` must not bypass CS provider policy or pick a provider/model that CS has not verified for the task.
3. Provider secrets are injected only for the duration of a request and must never enter run records, logs, traces, crash reports or tool outputs.
4. CS owns approval gates for destructive, publishing or consequential actions. A model response is never evidence of user consent.
5. Every tool has a fixed schema, scope validation, bounded input/output, timeout, cancellation behavior and idempotency policy where side effects exist.
6. Keep Research and Content Learning as backend capabilities, not new top-level UI destinations.
7. Keep the existing Python MCP server and domain modules until equivalent Rust adapters pass contract tests. Do not run two independent agent loops for one run.

## Reliability requirements

- Classify failures: authentication/permission, quota/billing, rate limit, transient network, provider 5xx, timeout, malformed response/tool call, unsupported capability, tool failure, user cancellation and internal bug.
- Retry only explicitly transient failures, with bounded exponential backoff and jitter, per-provider concurrency limits and a total run deadline. Do not retry invalid credentials, exhausted quota, user denial, unsupported capabilities or non-idempotent side effects.
- Provider fallback is allowed only to another model explicitly verified for the same task and allowed by current user cost policy. Never silently cross from free to paid.
- Persist run state before/after every consequential transition. Recover unfinished runs after worker restart without duplicating completed tool side effects. Use operation IDs/idempotency keys for mutations.
- Keep per-run serialization, bounded tool turns, bounded payloads, explicit approval states, cancellation and readable actionable error messages.
- Record provider/model, capability decision, latency, retry count, terminal reason and usage metadata, but never credentials or sensitive prompt contents beyond the existing user-approved persistence policy.
- Distinguish transport/API integration tests from live model-quality tests. Passing cassette replay does not prove quota availability, live tool-call quality or semantic correctness.

## Minimal dependency policy

Start with `rig-core` only, enabling the smallest feature set needed for provider requests and streaming. Do not pull in the full `rig` CLI/coding-agent harness, Bevy, vector stores or unrelated provider/model components. Add `rmcp` only when the Rust worker needs to speak MCP directly. Do not add vector databases, local model runtimes, workflow servers, heavyweight actor frameworks or multiple overlapping agent frameworks without a demonstrated requirement.

Pin `rig-core = 0.47.2` and all transitive dependencies in Cargo.lock for the first spike. Do not auto-upgrade pre-1.0 dependencies.

## Migration stages and gates

### Stage 0 — baseline and contracts
- Capture current Python provider request/response, tool-call, approval, cancellation, run persistence and error contracts.
- Add golden fixtures for success, malformed tool call, 401/403, 429/quota, 5xx, timeout, stream interruption, cancellation and tool side-effect recovery.
- Record current Android bridge process ownership and startup/shutdown lifecycle.

### Stage 1 — isolated Rust spike
- Add a small ARM64-targeted Rust worker using Tokio and pinned `rig-core`.
- Implement one provider adapter path (OpenAI-compatible/OpenRouter) plus one non-OpenAI provider only if needed to prove `rig-core`'s provider abstraction.
- Exchange bounded JSONL messages with the existing Python service; do not alter Android UI or replace Python domain tools.
- Prove clean shutdown, cancellation, timeout, redacted diagnostics, and no credential persistence.
- Build and run on the actual Android ARM64 Debian/PRoot environment; measure resident memory, startup time and binary size.

### Stage 2 — parity and failure-injection
- Replay recorded provider interactions and compare outputs/contracts with the existing Python path.
- Inject auth, quota, rate-limit, network, malformed-output, tool-timeout, cancellation and restart faults.
- Verify no duplicate tool side effects after recovery.
- Verify free/paid routing policy and modality/tool capability gates.

### Stage 3 — limited production routing
- Route only the durable agent run path through Rust behind a reversible feature flag.
- Keep ordinary direct chat and existing Python provider hub as fallback during the controlled migration; no silent provider/cost fallback.
- Run regression and Android bridge acceptance on every change. Roll back automatically to the previous code path on contract failure, not to a different paid provider.

### Stage 4 — evaluate further Rust migration
- Port MCP client/server or domain modules only where measured reliability, memory, startup or maintainability improves.
- Retain Python modules that are stable and materially reduce migration risk.
- Remove duplicate implementations only after contract parity and data compatibility are demonstrated.

## Acceptance criteria

- Rust worker compiles for the exact target ABI and starts under the app-managed Android ARM64 runtime without root, a separately installed Termux app or external desktop.
- Memory, startup and binary-size measurements fit the target device budget; no unsupported claims of "lightweight" without measurements.
- Provider cassette suite and CS contract tests pass.
- Fault-injection suite passes, including recovery without duplicate side effects.
- No credential leakage; no unapproved paid fallback; scoped tools and approvals remain enforced.
- Android-to-worker-to-provider-to-CS-tool flow passes end-to-end on device.
- Existing Python and Rust code paths produce equivalent persisted run states and user-visible errors before cutover.
- APK packaging remains blocked until the broader product acceptance gate is satisfied.

## Current repository facts

Current state (2026-12-31): `android/runtime-helper` now contains a small Rust rootfs verification/installation utility (`cs-runtime`). It is not the Rust agent worker and does not implement `rig-core`, Tokio provider routing or MCP. The agent path remains Python (`engine/agent_orchestrator.py`, `engine/agent_service.py`, `engine/llm_hub.py`), Android uses Kotlin, and the MCP server is Python. The Rust agent-runtime adoption remains an architecture decision, not an implemented production agent runtime.
