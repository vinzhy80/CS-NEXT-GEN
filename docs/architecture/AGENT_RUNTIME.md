# Agent Runtime — Replacement Direction

**Status:** Previous Python custom-loop and Rust/Rig proposal are retired as target architecture. The current production path is transitional.  
**Decision record:** [ENGINE_REPLACEMENT_DECISION.md](ENGINE_REPLACEMENT_DECISION.md)

## Target runtime

Use **Google ADK for Kotlin 2.x** as the primary Android agent/workflow runtime, subject to an isolated dependency and device proof-of-concept. ADK Kotlin provides graph workflows, deterministic nodes mixed with model-driven agents, toolsets, human input/approval steps, streaming events, MCP tool integration and Android session persistence options.

The agent runtime belongs in the native Kotlin app because CS is Android-first. Heavy domain capabilities remain in the managed ARM64 backend and are exposed through the authenticated loopback bridge as typed, allowlisted operations. Do not move media processing, research crawling or file-heavy work into Android UI coroutines.

## Model/provider boundary

- ADK owns agent execution mechanics, not CS product policy.
- CS owns provider catalogue, model capability checks, free/paid eligibility, explicit selection, budget policy, user consent and usage records.
- Implement a narrow CS model adapter against ADK's model interface. Use official ADK integrations where suitable and an OpenAI-compatible adapter for gateways/providers such as OpenRouter or Groq where supported.
- Paid fallback remains disabled unless the user explicitly opts in. Do not rely on a framework router to enforce CS billing policy.
- Do not install a mandatory local model or LiteLLM proxy. LiteLLM SDK is an optional provider-compatibility candidate only if direct adapters prove too costly to maintain.

## MCP boundary

Use ADK's MCP toolset backed by the official Kotlin MCP SDK. Replace the handwritten Python JSON-RPC client after protocol parity tests. CS still owns server allowlists, explicit consent, per-tool permissions, timeouts, bounded input/output, audit, cancellation and approval. Discovering a tool never grants permission to execute it.

## Current implementation facts — transitional only

The current source still contains:
- engine/llm_hub.py and engine/studio_cli.py for provider requests, streaming and chat dispatch.
- engine/agent_orchestrator.py and engine/agent_runtime.py for a custom durable tool loop.
- engine/mcp_client.py for a handwritten MCP JSON-RPC transport.
- android/app/src/main/assets/studio-bridge.js and the authenticated bridge for Android-to-backend process communication.

These modules are migration inputs and compatibility surfaces, not the approved final runtime. Remove them only after ADK workflow, provider, tool, approval, persistence and recovery parity is demonstrated.

## Required proof before replacing the current path

1. ADK Kotlin 2.x builds against the repository's actual Kotlin/AGP/compileSdk toolchain.
2. A custom model adapter makes a real request to a user-configured provider and streams the response.
3. A graph invokes one read-only backend tool over the authenticated bridge.
4. A mutating tool pauses for a user-originated approval action; model output cannot self-approve.
5. Room-backed run/session state survives app process death and resumes without duplicate side effects.
6. Provider 401, 403, 429/quota, 5xx, timeout, malformed tool call, cancellation and network loss are surfaced distinctly.
7. Peak RAM, cold start, APK size and battery impact are measured on Android ARM64.

No source or compilation-only check is sufficient for integration acceptance.
