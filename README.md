# CS-NEXT-GEN

CS-NEXT-GEN is the Android-first, local-first content production application. This repository is the destination implementation; useful code from the current CS and CS-next source repositories is selectively migrated here.

## Product model

- **Home (Beranda)** is the primary launch surface and remains a real home page. Its composer opens a durable Workspace Conversation; it does not create an unrelated standalone chat.
- **Workspace** owns durable DNA, references, research context, knowledge, social account metadata, media library, outputs and its Conversations.
- **Workspace** owns its DNA and a dedicated durable **Conversation** for research, plan, production, review and approval; legacy Project records migrate to Conversations without data loss.
- **Studio** is the integrated creative/editing environment within Workspace. Its editing controls and previews operate on the active Workspace Conversation and preserve its context and provenance; no separate Studio Chat or mandatory transfer workflow.
- Research, reference analysis, concept/script/scene planning, media acquisition, production, editing, quality control and export are backend capabilities orchestrated through Chat.
- Editor and Gallery remain focused visual surfaces. Final publishing remains user-approved; this repository does not silently post to third-party accounts.

The product supports many content types, genres, platforms and formats. No example or one content vertical is a product limit.

## Android and embedded runtime

The primary deliverable is a native Kotlin/Jetpack Compose APK with an app-private ARM64 Linux userspace. The current implementation is built from the pinned Termux bootstrap and Termux packages; it is not a Debian root filesystem. The embedded Node bridge, Python engine and persistent render worker run in app-controlled storage and bind to loopback only. The app does not require Vercel, a laptop, ADB, root, or a separately installed Termux app. A true Debian rootfs remains a separate requirement if Debian itself is mandatory.

The Android shell, authenticated bridge, app-managed ARM64 Linux runtime, Workspace/Conversation screens and domain services are under `android/` and `engine/`. The current Termux-derived bootstrap and existing execution/media engines are transitional implementation only; the approved runtime and engine replacements are tracked in docs/architecture/ENGINE_REPLACEMENT_DECISION.md. Studio remains bound to the active Workspace Conversation and its existing assets and history.

## AI and provider policy

The policy is **free-first, paid-capable**:

- Auto Router prioritizes providers/models explicitly verified as free and with suitable task capabilities.
- Paid models remain available for explicit manual selection. The picker labels paid or unverified billing tiers and shows available price notes; the app does not silently switch from a free model to a paid one.
- The provider registry supports direct API, public/no-auth, optional local endpoint, and custom OpenAI-compatible providers. A provider framework is not an inference service.
- NVIDIA NIM hosted API Catalog is available as an optional manual trial provider (`https://integrate.api.nvidia.com/v1`); model/account quotas vary, it is not an unlimited free tier, and Auto Router does not treat trial models as free.
- Provider API keys are stored in the private application runtime config with restrictive file permissions. Never commit, log, export or include keys in run records.
- Configure provider-side spend limits before using paid models. Application-side usage tracking is advisory and is not a guaranteed hard billing cap.
- No mandatory local LLM is downloaded or run on the phone.

See [provider routing and billing policy](docs/architecture/FREE_MODELS.md).

## Engine replacement direction

The current custom orchestration, MCP transport, media-fetcher monolith, Concat integration and Media3 spike are not accepted as the final engine stack. The target direction is ADK Kotlin 2.x for Android agent workflows, its MCP toolset backed by the official Kotlin MCP SDK, CS-owned provider adapters, modular media-source adapters, and a FilmCraft Android editor proof-of-concept. yt-dlp remains a candidate extractor adapter for supported video/audio platforms; it is not the media acquisition architecture. See [Engine Replacement Decision](docs/architecture/ENGINE_REPLACEMENT_DECISION.md).

## APK packaging gate

**APK packaging is BLOCKED until the product acceptance gate passes.** The
existing `android/scripts/build-apk-local.sh` still packages the legacy
Termux bootstrap and is not an approved candidate-build path. Do not use it
to produce a candidate APK.

The approved runtime direction is an app-managed Debian Trixie ARM64 rootfs
under a bundled Android ARM64 PRoot executable. The rootfs build has passed
its isolated CI check; the PRoot binary pipeline and app integration are
still in progress. APK build/signing must wait for runtime, Bridge, recovery,
media, provider and target-device acceptance on one exact commit.

## Engine modules

The repository combines:
- Current CS provider hub, model registry, usage tracking, task router, local bridge CLI, media search/acquisition, asset workers and production runtime.
- CS-next Workspace/Conversation persistence, Conversation-bound editing-session metadata, DNA, reference library, source evidence, research ledger, planning, content, reusable assets, edit timelines, durable agent runs, render queue, QC, knowledge, account metadata and export packages.
- A CS-owned bounded agent orchestrator core with approval gates and durable run records. Android Chat remains hosted by `llm_hub.py`/`studio_cli.py`; CS-next tool tasks are dispatched into the durable `AgentOrchestrator` through `agent_service.py`, while ordinary chat and unsupported provider/attachment routes retain the direct hub path.

Domain capabilities are registered as explicit allowlisted tools; there is no model-controlled arbitrary shell or unrestricted filesystem access.

## Verification status

Source integration and build automation are present, but do not infer a successful APK or device workflow from source files alone. Use the exact-commit evidence in the [canonical completion tracker](docs/CS_NEXT_GEN_COMPLETION_PLAN.md); the [implementation status summary](docs/audit/IMPLEMENTATION_STATUS.md) points back to it. APK readiness is controlled separately by the [product acceptance gate](docs/audit/PRODUCT_ACCEPTANCE_GATE.md).

## Approved interaction model

- Primary navigation is a **collapsible left-side drawer**: Beranda, Workspace, contextual Studio, Galeri and Pengaturan. Do not retain bottom navigation as a competing primary navigation.
- Beranda is the product home with a readable integrated assistant conversation, active Workspace context, useful recent work/continuation and relevant content previews. Chat is not a separate top-level destination.
- A Workspace owns its durable Conversation, DNA, references, research context and production artifacts. Conversation must never become an isolated chat that loses Workspace context.
- Research and Content Learning are backend capabilities. Their findings and evidence appear in the relevant Conversation/Workspace context, not as a separate Research page.
- Studio is a contextual editor opened from the active Workspace Conversation. Its Conversation view reuses the shared ChatScreen/thread; visual editing controls, media and previews remain bound to that Conversation, with no separate Studio chat history or independent production context.
- Child screens expose a visible toolbar Back control. Android system Back dismisses transient UI first, then navigates the in-app route stack; it exits only from the true root.
- The target is a new CS-NEXT-GEN mobile creative workspace, not a restoration of the old CS UI or an earlier CS-NEXT-GEN UI. Old implementations are used only to identify lost capabilities and regressions.
- Production is flexible and intent-driven; narration, subtitles, scripts, music, presenters and scenes are optional when the requested deliverable does not require them.
