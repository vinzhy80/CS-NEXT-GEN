# CS-NEXT-GEN

CS-NEXT-GEN is the destination application for the current CS foundation and selected CS-next content-production capabilities.

## Architecture

- Chat is the primary control surface.
- Workspace owns durable identity, DNA, knowledge, accounts, references and media context.
- Project scopes a production task and its artifacts.
- Research, reference analysis, planning, production, editing, quality control and export are application capabilities invoked through Chat.
- The agent runtime is owned by this repository. Model inference is injected through a provider adapter; the orchestrator bundles no model, API key, paid service, or external agent framework.
- Consequential actions require explicit user approval. Provider routing must not silently fall back to paid models.

## Free model runtime

`engine/free_model_router.py` provides hosted, free-tier inference without running an LLM on the Android device:

1. Groq — defaults to `openai/gpt-oss-120b`; free-plan quotas apply.
2. Google Gemini API — defaults to `gemini-3.8-flash`; project/account eligibility and free-tier quotas are controlled by Google.
3. OpenRouter — enabled only when `CS_OPENROUTER_MODEL` ends in `:free`.

Set one or more credentials in the process environment: `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`. Optional model overrides are validated against the free allowlists. No key is stored in agent run files. Transient failures may fall through only to another configured free route; there is no paid fallback.

Create the application agent with `engine.runtime.create_agent(data_dir, tools)`. The application still needs to supply its domain tool handlers and a secure settings/credential-injection surface. Free tiers require provider accounts and API keys; free does not mean anonymous or unlimited.

See [Free model integration](docs/architecture/FREE_MODELS.md) and [Agent runtime](docs/architecture/AGENT_RUNTIME.md).

## Current implementation

This repository contains the native agent orchestration core, free-only hosted-model adapter, runtime factory, durable JSON run store, approval gate, allowlisted tool execution, cancellation, bounded execution loop, unit tests and a Python validation workflow.

The Android application shell, provider settings UI, CS-next domain migration and APK build have not yet been ported into this repository. Do not treat the current engine as a complete product or verified APK.
