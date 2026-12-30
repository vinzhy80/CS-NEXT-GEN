# Provider routing and billing policy

## Decision

CS-NEXT-GEN is **free-first and paid-capable**, not free-only.

The production Android Chat uses the CS-owned provider hub:
- `engine/provider_registry.json` — provider metadata and model capability policy.
- `engine/provider_config.py` — credentials, model catalogue, provider status and local settings.
- `engine/task_router.py` — task classification and Auto Router candidate selection.
- `engine/llm_hub.py` — provider request/stream handling, tool-call validation and fallback execution.
- `engine/usage_tracker.py` — observed usage/quota signals.

The separate `engine/free_model_router.py` remains an adapter for the standalone `AgentOrchestrator`; it is not the Android Chat's primary provider hub.

## Routing behavior

1. **Auto Router is free-first.** It selects models with explicit free metadata and the capabilities required for the task. A free-looking model ID or an API key alone is not proof of free billing.
2. Gemini model-level Free Tier support does not prove the Google AI Studio project is on the Free Tier. Such models remain manually selectable with a billing warning but are not automatically selected until project eligibility can be verified.
3. OpenRouter free variants are included only when the official model catalogue supplies fresh zero input and output price evidence. The `openrouter/free` router remains a free-only dynamic route.
4. **Paid models are supported for explicit manual selection.** Verified paid OpenRouter models, Gemini models outside the maintained Free Tier allowlist, and Groq/Cerebras/custom models can be selected where their provider catalogue and capabilities allow. The picker displays OpenRouter input/output price per token when the catalogue supplies it; unknown billing is labelled as manual/unknown rather than free.
5. Auto Router does not silently choose a paid model. If no suitable free route exists, it reports that no free route is available instead of incurring a charge.
6. The provider picker labels models as **Gratis** or **Berbayar**. The Auto route remains free-only; selecting a paid model is an explicit user action.
7. No third-party publication or account mutation is performed by the provider router.

## Cost controls

- Configure a spending limit on the provider API key or account before selecting paid models.
- The local usage ledger and quota headers are advisory. They cannot guarantee a hard monetary ceiling when providers change pricing, round usage, or bill asynchronously.
- Never describe a paid provider as free because it has a trial, promotional quota, or free model tier.
- If a provider's billing tier or price evidence is unknown, keep it out of automatic free routing and expose the uncertainty in the UI.
- No paid fallback is enabled silently. A future paid-auto fallback must have a separate explicit setting, a positive budget, provider-side spend cap, visible confirmation and usage accounting before it can be enabled.

## Provider categories

The registry supports:
- Direct API providers (for example Gemini, Groq, Cerebras, OpenRouter and custom endpoints).
- Public/no-auth best-effort inference services, subject to queue and rate limits.
- Optional local OpenAI-compatible endpoints. These are manual-only, excluded from Auto Router, not required, and must not trigger an on-device LLM download.
- CLI/OAuth-style providers only where the relevant binary and authentication flow are genuinely installed and verified.

The provider registry is the source of truth. Do not hardcode a provider list in UI code or assume every provider requires an API key.

## Data and privacy

- API keys are saved in the app-private runtime configuration using atomic writes and restrictive file permissions (`0600`). This is app-sandbox protection, not Android Keystore encryption; do not claim otherwise.
- Keys are not stored in agent run JSON, exported content, or public logs.
- Review each provider's prompt-retention and training policy before sending confidential Workspace data.
- Provider connection status must come from a real probe, not a locally inferred success state.

## Agent runtime and provider boundaries

- **OpenCode is an agent/coding runtime, not a model provider.** Its useful patterns for CS are MCP server connections, reusable skills, scoped permissions, durable sessions, specialized agents, and recoverable tool workflows.
- CS-NEXT-GEN keeps its own content-oriented agent runtime and execution policy. Do not launch OpenCode as a second nested orchestrator inside the Android app: that would duplicate session state, tool permissions, cancellation, persistence, and error recovery. An optional OpenCode adapter is a separate future integration and must have an explicit use case and lifecycle contract.
- **OpenRouter is a model gateway.** Its model catalogue and endpoint metadata can drive dynamic model discovery, pricing labels, supported input modalities, and tool-capability filtering. A model is not eligible for a tool-required or media-required task unless the relevant capability is present in fresh provider evidence or passes a semantic probe.
- **NVIDIA NIM is an inference endpoint/catalogue.** The account-visible /v1/models list is discovered dynamically. Model IDs alone do not prove billing tier, tool calling, image input, or audio input. NVIDIA models remain manual trial/paid/unknown selections and excluded from free Auto Router until account billing and each capability are independently verified.
- A successful /models request proves catalogue access only. A successful chat probe proves basic text inference only. Neither is evidence of MCP/tool execution or multimodal understanding.

## Framework choice

LiteLLM is a possible future gateway if central routing, additional providers, budgets and observability justify a separate service. LiteLLM is not a model host and does not make inference free. The current direct provider hub avoids an additional proxy/service in the embedded Android runtime while keeping provider routing behind a replaceable interface.


## Spend-limit truth

The app does not currently enforce a hard USD spend ceiling. Token/request usage records and catalogue price notes are not a billing meter. OpenRouter price notes are informational and can change; configure the provider's own key/workspace budget as the authoritative limit. Never represent the application as able to prevent provider-side charges once a paid request is sent.
