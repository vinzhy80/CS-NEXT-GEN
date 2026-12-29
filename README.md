# CS-NEXT-GEN

CS-NEXT-GEN is the destination application for the current CS foundation and selected CS-next content-production capabilities.

## Architecture

- Chat is the primary control surface.
- Workspace owns durable identity, DNA, knowledge, accounts, references and media context.
- Project scopes a production task and its artifacts.
- Research, reference analysis, planning, production, editing, quality control and export are application capabilities invoked through Chat.
- The agent runtime is owned by this repository. Model inference is injected through a provider adapter; the orchestrator bundles no model, API key, paid service, or external agent framework.
- Consequential actions require explicit user approval. Provider routing must not silently fall back to paid models.

## Free model backend

The primary backend is **OpenRouter Free Models Router** (`openrouter/free`). It automatically selects a currently available free model and filters for request capabilities such as tool calling and image understanding. Set `OPENROUTER_API_KEY`; no model name needs to be maintained. Optional pinned models must end in `:free`.

An optional Google Gemini fallback is available with `GEMINI_API_KEY` plus the explicit `CS_GEMINI_FREE_TIER_CONFIRMED=true` setting. This flag must only be enabled for a verified Google AI Studio Free-tier project. Gemini model IDs are allowlisted. No Groq paid endpoint or paid fallback is enabled.

The integration uses a small OpenAI-compatible HTTP adapter rather than bundling a local model or a separate gateway server. LiteLLM is documented as a future expansion option, not a runtime dependency. See [Free model backend and framework decision](docs/architecture/FREE_MODELS.md).

Create the application agent with `engine.runtime.create_agent(data_dir, tools)`. The application still needs to supply its Workspace/Project domain tool handlers and a secure settings/credential-injection surface. Free tiers require provider accounts and keys; they are quota-limited, not unlimited.

## Current implementation

This repository contains the native agent orchestration core, free-only hosted-model adapter, runtime factory, durable JSON run store, approval gate, allowlisted tool execution, cancellation, bounded execution loop, unit tests and a Python validation workflow.

The Android application shell, provider settings UI, CS-next domain migration and APK build have not yet been ported into this repository. Do not treat the current engine as a complete product or verified APK.
