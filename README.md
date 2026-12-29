# CS-NEXT-GEN

CS-NEXT-GEN is the destination application for the current CS foundation and selected CS-next content-production capabilities.

## Architecture

- Chat is the primary control surface.
- Workspace owns durable identity, DNA, knowledge, accounts, references and media context.
- Project scopes a production task and its artifacts.
- Research, reference analysis, planning, production, editing, quality control and export are application capabilities invoked through Chat.
- The agent runtime is owned by this repository. Model inference is injected through a provider adapter; the orchestrator bundles no model, API key, paid service, or external agent framework.
- Consequential actions require explicit user approval. Provider routing must not silently fall back to paid models.

## Current implementation

The repository contains the native agent orchestration core, durable JSON run store, approval gate, allowlisted tool execution, cancellation, bounded execution loop, unit tests and a Python validation workflow.

The Android application shell, provider-router integration, CS-next domain migration and APK build have not yet been ported into this repository. Do not treat the orchestration core as a complete product or verified APK.
