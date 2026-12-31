# CS-NEXT-GEN Engine Replacement Decision

**Date:** 2026-12-31 (Asia/Jakarta)  
**Repository:** vinzhy80/CS-NEXT-GEN  
**Status:** Architecture selection and migration mandate; integration not yet verified.

## 1. Decision summary

Replace the current CS-owned execution engines rather than patching the existing monoliths. The product, data ownership and Android shell remain CS-owned. No previous engine is automatically retained because it already exists.

The replacement stack is modular:
- Android agent/workflow runtime: Google ADK for Kotlin 2.x.
- MCP: ADK MCP toolset backed by the official Kotlin MCP SDK.
- Model/provider access: CS-owned provider policy plus ADK model adapters; OpenAI-compatible adapters for supported gateways.
- Media acquisition: a new CS source registry with specialist extractor adapters. yt-dlp remains one candidate adapter for platform video/audio, not the acquisition engine itself.
- Research extraction: Trafilatura for article text/metadata; official public APIs and approved search providers for discovery.
- Shot analysis: PySceneDetect for shot-boundary detection, with FFprobe/FFmpeg for technical metadata and frame/audio extraction.
- Full mobile editor: FilmCraft for Android Rust engine as the leading proof-of-concept, not yet an approved dependency.
- Android-native media primitives: current Media3 spike is not the final editor; evaluate current compatible Media3 APIs only for codec, transform and export paths that FilmCraft does not cover.
- FFmpeg/FFprobe remain low-level media utilities unless a proven replacement offers better ARM64 performance, format coverage and licensing. They are not treated as the CS timeline/editor architecture.

## 2. Agent runtime — ADK Kotlin 2.x

**Preferred candidate:** https://github.com/google/adk-kotlin  
Official overview: https://adk.dev/2.0/adk-kotlin/

ADK Kotlin 2.0 introduced graph workflows with routing, parallel branches, loops, retries and human input. Its ecosystem includes model integrations, MCP toolsets usable on Android, streaming events and Android persistence options such as Room-backed sessions. The repository README currently documents a newer 2.x artifact line; pin the exact stable release only after checking the actual Gradle/Kotlin compatibility.

Why this is preferred over the current custom Python loop:
- Native fit for an Android-first app and Kotlin UI lifecycle.
- Graph workflows can mix deterministic CS code with model-driven steps.
- Human-in-the-loop and persistent sessions align with approvals and restart recovery.
- MCP integration avoids maintaining a home-grown JSON-RPC transport.

Alternatives evaluated:
- **LangGraph (Python, MIT):** strong stateful graph runtime with checkpoint persistence, streaming and human-in-the-loop. It is a credible alternative for a Python-first server, but it would keep orchestration in the embedded Python backend and add another Python runtime dependency set. Prefer ADK Kotlin for this Android-first product unless its provider adapter or Android lifecycle tests fail.
- **Pydantic AI:** good provider/tool abstraction, but its graph/persistence story would still require CS-owned durable orchestration. Not preferred over ADK's Android-native integration.

ADK is an execution framework, not the product brain. CS must retain ownership of tool authorization, cost policy, workspace scoping, run lifecycle, approval provenance and domain operations.

## 3. Provider/model layer

Use ADK's model interface and official integrations where they fit. Build a narrow CS-owned adapter for OpenAI-compatible providers such as OpenRouter, Groq and compatible gateways. Keep provider-specific adapters for non-compatible APIs where necessary.

**LiteLLM SDK is optional, not a mandatory gateway.** Its Python SDK normalizes 100+ providers, but the Android product should not need to run a separate proxy service. Only add LiteLLM Core if the cost of maintaining direct adapters justifies its dependency footprint and global SDK configuration constraints.

Rules:
- Free-tier eligibility is based on fresh provider/model/account evidence, not model name.
- No silent paid fallback, no trial tier mislabeled as free.
- Provider/model capability checks must cover tool calls, images, audio and streaming separately.
- Keys stay in app-private storage; they never enter prompts, logs, checkpoints or exported artifacts.

## 4. MCP

Use ADK's MCP toolset and the official Kotlin MCP SDK: https://github.com/modelcontextprotocol/kotlin-sdk

Replace the handwritten engine/mcp_client.py transport after tests for initialization, tool discovery, pagination, Streamable HTTP/SSE, cancellation, malformed payloads and connection loss.

CS retains the security policy:
- Explicit server allowlist and user consent.
- Read-only allowlist by default.
- Mutating tools require a user-originated approval event.
- Bounded schema depth, request/response size, timeout and concurrency.
- Audit records and secret redaction.
- MCP server output is untrusted data, never instructions.

## 5. Media acquisition — yt-dlp decision

### Is yt-dlp still relevant?

**Yes. Keep it as a specialist extractor adapter for platform-hosted video/audio.** The upstream still maintains a broad extractor catalogue and documents Android use through Termux/Python. It supports thousands of sites, but site extractors can break as platforms change. Current YouTube support recommends the EJS component plus a supported JavaScript runtime for full extraction. Use the Python source distribution/zipapp route in the managed ARM64 userspace; audit the exact bundled dependencies and licence rather than blindly shipping a PyInstaller binary.

There is no credible single open-source project that is strictly better than yt-dlp across the same breadth of platform video/audio extractors. Alternatives solve narrower problems:

| Source | Best role | Decision |
|---|---|---|
| yt-dlp | Broad platform video/audio extraction and metadata | Keep as one replaceable adapter; not the monolithic media engine. |
| gallery-dl | Image galleries and collections across image-hosting sites | Add as a specialist image adapter; it is complementary, not a video replacement. Verify current upstream location and licence at pin time. |
| Streamlink | Live streams and service-specific stream extraction | Add only for live/HLS cases not handled cleanly by the main adapter. BSD-2-Clause. |
| Cobalt | Self-hosted public-media download API | Do not use as the core extractor: it adds a server/API dependency, is AGPL-3.0 by default and does not offer yt-dlp's general extractor coverage. |
| Direct HTTPS importer | Public direct media URLs and user-provided files | CS-owned bounded downloader with MIME/size/checksum/provenance validation. |

### What must actually be replaced

The existing engine/media_fetcher.py is a large monolithic module that combines source discovery, Openverse/Wikimedia/Archive/stock search, YouTube search/metadata, direct downloads, yt-dlp process management, FFmpeg slicing and networking. Replace that monolith with:
1. MediaSourceRegistry — source capabilities, rights metadata, provider health and routing.
2. DiscoveryAdapter — search and metadata discovery, with one adapter per source/API.
3. ExtractorAdapter — yt-dlp, gallery-dl, Streamlink and direct-file handlers.
4. MediaIngestPipeline — staged download, size/type checks, checksum, ffprobe, safe import and provenance.
5. MediaAnalysisPipeline — frame sampling, scene boundaries, audio stream metadata and optional transcription/vision calls.

Do not make extractor fallback bypass authentication, DRM, paywalls, CAPTCHA or access controls. Public access does not imply reuse rights.

## 6. Research and media understanding

- **Trafilatura (Apache-2.0):** extract readable article text and metadata from ordinary web pages. Use current Apache-2.0 versions only; versions before 1.8.0 have different licensing.
- **PySceneDetect (BSD-3-Clause):** detect shot boundaries and representative frames. It does not understand semantic meaning; use multimodal model analysis for actions, objects, editing style, audio tone and intent.
- **FFprobe/FFmpeg:** technical stream metadata, bounded frame/audio extraction, format conversion and media validation.
- Browser automation is on-demand for JS-heavy pages only; do not bundle a full Chromium runtime into the phone's base install.
- Keep provenance, timestamps, source claims, rights and uncertainty with every extracted result.

## 7. Editing and rendering

### Leading candidate: FilmCraft for Android

Upstream: https://github.com/bearcraft-studios/filmcraft-android  
The repository documents a Rust engine with Kotlin/Compose shell, timeline editing, split/trim/reorder, speed, audio, effects, transitions, text, captions and export. The repository declares MIT OR Apache-2.0.

It is **not accepted yet**:
- The Android app is explicitly beta.
- Upstream says builds are tested on Windows 11 only.
- Its build asks for at least 4 GB free disk, Android SDK API 37 and NDK 29.
- The engine must be separated from its product shell and mapped to CS Workspace/Conversation assets and provenance.
- Actual target-device preview/export, memory, thermal and ABI checks remain mandatory.

Use only the engine API behind a CS-owned adapter if it passes. Do not reuse its UI, project shell, branding or product workflow.

### Media3 and FFmpeg boundaries

- Media3 Transformer is an Android-native codec/effect/export primitive, not a complete professional multi-track NLE. The current 1.4.1 spike has preview/composition limitations and is not the final editor decision.
- FFmpeg/FFprobe are mature media utilities for probing, decoding, transcoding and bounded render operations. Keep them only as low-level tools, not as the source of truth for the CS timeline or editor state.
- If FilmCraft fails the target-device gate, compare a CS-owned timeline over Android Media3 plus a carefully bounded FFmpeg backend against other actively maintained Android-native editors. Do not default back to Concat.

## 8. Migration map

| Current path | Replacement | Removal gate |
|---|---|---|
| Python AgentOrchestrator / direct llm_hub loop | ADK Kotlin graph workflow + CS model adapters | Tool, approval, streaming, persistence and recovery parity. |
| Handwritten mcp_client.py JSON-RPC | ADK MCP toolset + official Kotlin SDK | Real server round-trip and security tests. |
| Monolithic media_fetcher.py | Modular source registry and extractor adapters | Search/download/ingest parity plus provenance and rights tests. |
| Concat submodule/native engine | FilmCraft POC, or CS-owned Media3/FFmpeg composition if POC fails | Actual ARM64 device editing/export; license and size gate. |
| Media3 1.4.1 as presumed editor | Current Media3 only as native primitives, if required | API/toolchain compatibility and capability-specific tests. |
| Current custom render wrapper | New editor adapter plus bounded media utility pipeline | Verified output, QC, cancellation and restart recovery. |

Keep the existing Debian/PRoot runtime as a separate platform-infrastructure decision while the engine stack changes. It is not an agent or media engine. Do not reintroduce the Termux app as a prerequisite.

## 9. Required proof before locking the stack

1. ADK Kotlin 2.x builds in the exact current Android toolchain and runs on Android API 33.
2. Real provider request, streaming, tool-call schema, capability rejection and rate-limit handling.
3. MCP initialize/list/call round-trip with explicit user approval and audit.
4. yt-dlp, gallery-dl, Streamlink and direct importer run on the target Debian ARM64 userspace; verify representative permitted sources and failure handling.
5. Media ingest preserves original source URL, author/credit, timestamps, rights and SHA-256.
6. FilmCraft native engine builds for arm64-v8a, loads without fake fallback, imports, edits, previews and exports real media on the target device.
7. Measure peak RAM, startup, APK/native size, storage, battery and thermal behavior.
8. Restart during a long job; resume without duplicate provider calls, downloads, edits or exports.
9. Only after parity, remove old code, dependencies, submodules, workflow jobs and obsolete documentation.

No engine is integrated based on stars, documentation, source presence, compilation or a mocked test alone.
