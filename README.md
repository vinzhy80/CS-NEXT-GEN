# CS-NEXT-GEN

CS-NEXT-GEN is the destination application for the current CS foundation and selected CS-next content-production capabilities.

## Architecture

- Chat is the primary control surface.
- Workspace owns durable identity, DNA, knowledge, accounts, references and media context.
- Project scopes a production task and its artifacts.
- Research, reference analysis, planning, production, editing, quality control and export are application capabilities invoked through Chat.
- The agent runtime is owned by this repository. Model inference is injected through a provider adapter; the orchestrator bundles no model, API key, or external agent framework.
- Consequential actions require explicit user approval. Paid inference is supported but never enabled silently.

## Model strategy

The routing policy is **free-first, paid-capable**.

For startup use, configure `OPENROUTER_API_KEY`; the default model is OpenRouter's
`openrouter/free` router. Optional pinned free models must end in `:free`.
Google Gemini can be used as a free fallback only when `GEMINI_API_KEY` and
`CS_GEMINI_FREE_TIER_CONFIRMED=true` are both configured for an eligible
Google AI Studio Free-tier project.

Paid inference is supported for future growth. It requires all of:
`CS_ALLOW_PAID_MODELS=true`, a positive `CS_PAID_SPEND_LIMIT_USD`, a provider
key, and an explicit paid model ID (`CS_OPENROUTER_PAID_MODEL` or
`CS_GEMINI_PAID_MODEL`). All configured free routes are attempted first.
Configure an equal or lower provider-side API-key/workspace spending cap; the
application-side setting alone cannot enforce a hard monetary ceiling.

See [Free-first hybrid model backend](docs/architecture/FREE_MODELS.md) for the
routing policy, provider configuration, privacy notes and framework decision.

## Current implementation

This repository contains the native agent orchestration core, free-first
hosted-model adapter, runtime factory, durable JSON run store, approval gate,
allowlisted tool execution, cancellation, bounded execution loop, unit tests
and a Python validation workflow.

The Android application shell, provider settings UI, CS-next domain migration
and APK build have not yet been ported into this repository. Do not treat the
current engine as a complete product or verified APK.
