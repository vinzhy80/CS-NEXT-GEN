# Source Replacement Evaluation — CS-NEXT-GEN

Date: 2026-12-31 (Asia/Jakarta)  
Repository: `vinzhy80/CS-NEXT-GEN`  
Evaluation baseline: CS-NEXT-GEN `main` at `c7a1d64e371e0565d4786fa34a81f0bf9db82fed` (code parent `da0f81f2bbe1b41a68e93949680624bc232f33a8)).  
Status: **component candidates evaluated; no external source copied or integrated by this evaluation.**

## Decision summary

No single public repository found in this review is a safe, proven drop-in replacement for the whole CS-NEXT-GEN product. The product combines Workspace/Conversation/DNA, research and evidence, multimodal reference learning, content planning, media acquisition, production orchestration, editing, QC, export, and an Android-local runtime. The evaluated projects solve narrower parts of that system.

Adopt a **component replacement strategy**, not a wholesale rewrite:

1. Keep CS as owner of Workspace, Conversation, DNA, source provenance/rights, research/learning policy, agent lifecycle, approval, provider cost policy, persistence, and production state.
2. Advance **Concat's native Android editing engine** to an isolated integration spike. It is the strongest editing candidate found, but not yet accepted for production or device use.
3. Keep **Rig's minimal `rig-core` provider abstraction** as the first Rust agent-runtime spike candidate. Do not bundle the full Rig coding-agent CLI or a second agent orchestrator.
4. Keep OpenRouter and NVIDIA NIM as provider adapters in CS. They already exist in the provider registry/configuration; live quota, billing, model capability and tool-call behavior still require real account verification.
5. Use OpenCode and Crayotter as architectural references only, subject to the limitations below.
6. Do not copy FilmCraft or AutoAgents into the product at this stage.

## Candidate evidence and disposition

### 1. Concat — selected for an isolated editing-engine spike

Source: [jub0t/Concat](https://github.com/jub0t/Concat)  
Evaluated source commit: `09ec953ff2f3f3659065399c3db1dceb04acd150`  
Latest inspected release: [v0.2.15](https://github.com/jub0t/Concat/releases/tag/v0.2.15), published 2026-12-27.

**Evidence**
- The repository includes a dedicated Android-native Kotlin/Compose application and a Rust `concat-mobile` cdylib exposed through UniFFI.
- Successful Android workflow run [#52724326290](https://github.com/jub0t/Concat/actions/runs/52724326290) on the evaluated source commit completed both Android ARM64 and x86_64 builds, plus emulator smoke/export checks on API 30 and API 35. The ARM64 job also passed its 16 KB native-library alignment check.
- The v0.2.15 Android ARM64 release APK is 49,509,478 bytes. This is the standalone reference app size, **not** an estimate of the incremental size of embedding its engine in CS.
- The native bridge is distinct from `FakeEngineBridge`: debug builds can fall back to an in-memory fake; release builds refuse to pretend the fake is a real engine when native bindings are missing. CS must never accept the fake bridge as editing evidence.
- The mobile crate currently pulls a substantial engine surface (`concat-core`, `concat-host` GPU, `concat-export`, `concat-media`, `concat-render`, `concat-speech`, wgpu and UniFFI). The mobile workflow provisions 12 GB swap for peak linking on CI. This is a build-cost warning, not proof of high phone runtime memory.

**License**
- Concat offers AGPL-3.0-or-later, a separate Free Licence and a commercial licence. The Free Licence permits qualifying closed-source product use below US$100,000 annual Revenue, but requires readable “Powered By Concat” credit, preservation of notices, independent product branding, use of the product code only as part of the product (not as an engine/toolkit/API offered to others), and use of the developer's own service endpoints.
- Third-party components keep their own licences. The notices identify separate GPL, LGPL, model and other obligations; the Free Licence does not override them. H.264/HEVC/AAC patent rights are not granted by the code licence.
- Testing and development are allowed under the Free Licence's testing provision. Before shipping an integrated build, confirm the applicable revenue category and satisfy the exact credit, notice, third-party and codec obligations. Do not silently assume eligibility.

**Disposition**
- **SELECTED FOR SPIKE — NOT PRODUCTION-ACCEPTED.**
- Integrate only behind a CS-owned adapter. Keep CS's Workspace/Conversation identity, asset IDs, provenance, rights, edit history and approval state authoritative.
- Do not import Concat's app shell, branding, project/session UX or its fake bridge. Map its engine API to the existing CS editing model.
- First prove a minimal ARM64 engine build, native load, media import, real preview, timeline edit, render, QC and export. Measure APK delta, startup, peak/steady RAM, storage, thermal behavior and cancellation/recovery on the target-class device.
- Exclude optional speech/model features unless a demonstrated CS requirement justifies their binary, model-download and runtime cost.
- If the adapter cannot meet the device budget or licence conditions, stop the integration and retain the current CS-owned editing path while evaluating a smaller Media3/FFmpeg-based implementation.

### 2. FilmCraft Android — not selected as the immediate replacement

Source: [bearcraft-studios/filmcraft-android](https://github.com/bearcraft-studios/filmcraft-android)  
Inspected commit: `c41b58467edd28d098336286528159b24c5203b5`.

- Uses a Rust engine with Kotlin/Jetpack Compose UI and offers a broad editing feature set.
- Repository identifies the app as beta; latest inspected Android release was `v0.0.2-beta`.
- Its README explicitly says builds are tested on Windows 11 and lists a 4 GB free-disk requirement, Rust/cargo-ndk, Android SDK/NDK and JDK dependencies.
- Its MIT OR Apache-2.0 licensing is simpler than Concat's conditional Free Licence, but current public evidence does not establish a repeatable Android CI/device acceptance path comparable to Concat's.
- **Disposition: KEEP AS A BACKUP REFERENCE; do not replace CS editing with it yet.** Reconsider only after Android ARM64 CI, native preview/export and device performance are independently verified.

### 3. Rig — selected only as the minimal Rust provider abstraction candidate

Source: [0xPlaygrounds/rig](https://github.com/0xPlaygrounds/rig), [rig-core 0.47.2 API](https://docs.rs/rig-core/0.47.2/rig_core/).

- `rig-core` 0.47.2 provides provider-neutral model/completion/tool contracts and a broad provider interface.
- Use the smallest `rig-core` feature set needed for one OpenAI-compatible provider, streaming and structured tool calls. Pin the exact crate version and Cargo.lock.
- Do not use the full `rig` CLI/coding agent as the CS runtime. The current CLI is a Bevy-based coding agent and has a different operating profile and purpose.
- CS continues to own durable run state, error taxonomy, cancellation, approvals, cost policy, tool allowlists, idempotency and recovery. Rig is a provider/model adapter, not a second orchestrator.
- **Disposition: SELECTED FOR ISOLATED SPIKE; not integrated or measured yet.** Compare compile footprint, dependency tree, binary size, startup, memory and Android ARM64/PRoot viability before production routing.

### 4. AutoAgents — evaluated, not selected

Source: [liquidos-ai/AutoAgents](https://github.com/liquidos-ai/AutoAgents)  
Inspected commit: `9805c780501300c6b008bde835afe653e57a1953`.

- Apache-2.0; modular multi-agent runtime, provider backends, structured tools, memory, MCP and workflow features.
- Its multi-agent orchestration and wider toolkit would overlap CS-owned orchestration and add complexity before a demonstrated need.
- **Disposition: DO NOT ADD NOW.** Keep as a comparison reference if Rig cannot satisfy the required provider/tool contracts without a larger custom implementation.

### 5. OpenCode — workflow/UX reference, not a provider or content-engine replacement

Source: [anomalyco/opencode](https://github.com/anomalyco/opencode).

- OpenCode is explicitly an open-source **coding agent**, not an inference provider and not a content-production backend.
- It can inform agent interaction, tool/permission boundaries and resumable task UX. Its coding-specific runtime and tool assumptions should not be embedded as the CS mobile runtime.
- **Disposition: REFERENCE ONLY.** OpenRouter and NVIDIA are provider choices; OpenCode is not a substitute for either.

### 6. Crayotter — research reference only; code reuse excluded

Source: [idwts/Crayotter](https://github.com/idwts/Crayotter), [AACL 2026 paper](https://aclanthology.org/2026.aacl-demo.1/).

- Demonstrates a traceable multimodal video-editing workflow with material discovery, editing research, tool execution, artifact logs, bounded asynchronous DAG scheduling and checkpoint/resume.
- The repository is licensed PolyForm Noncommercial and its documented releases target Windows and Apple Silicon Mac. CS's purpose includes monetizable content, so do not reuse its code without separate permission/licensing.
- **Disposition: ARCHITECTURE REFERENCE ONLY.** Reuse the general ideas of evidence-backed plans, traceable intermediate artifacts, checkpoints and localized re-execution, not its source code.

### 7. Debian ARM64 + PRoot — selected runtime replacement path, not yet integrated

Sources:
- [termux/proot](https://github.com/termux/proot) — Android-oriented patches to PRoot.
- [termux/proot-distro](https://github.com/termux/proot-distro) — rootless rootfs/container management reference.
- [Debian debootstrap manual](https://manpages.debian.org/bookworm/debootstrap/debootstrap.8.en.html) — official method to create a minimal Debian system in a target directory.
- [PRoot upstream manual](https://github.com/proot-me/proot/blob/master/doc/proot/manual.rst).

**Technical findings**
- PRoot provides a chroot-like user space using ptrace and does not require device root. PRoot-Distro supports importing local rootfs tarballs/OCI images, but its documented Android installation path is Termux plus the PRoot package. Bundling PRoot-Distro as-is would therefore retain an unwanted Termux dependency.
- Termux's PRoot fork contains Android-specific patches. Its current package recipe pins PRoot `5.1.107.105` and declares `libandroid-shmem` and `libtalloc` dependencies. The standalone app must package a self-contained Android ARM64 PRoot executable plus its loader/dependencies, or build one statically; it must not rely on another Termux app or hard-coded `/data/data/com.termux` paths.
- Debian `debootstrap` is the official base-system builder. CS can build the rootfs on a native ARM64 CI runner, then package it as a verified tar.gz with preserved symlinks, file modes and numeric ownership.
- The target is Debian 13 Trixie ARM64. The rootfs is not an Android APK asset: it will be downloaded during the existing pre-main SetupScreen flow, checksum-verified, extracted transactionally to app-private storage and launched through the bundled PRoot process.
- Preserve `files/home`, Workspace/Conversation data, assets and the authenticated Bridge token across migration. Install the new rootfs to a staging directory, smoke-test it, then atomically switch runtime paths; retain the old Termux prefix temporarily for rollback until the new runtime passes device acceptance.
- PRoot must bind only required Android paths (`/dev`, `/proc`, `/sys`, app-private files and explicitly granted media paths), inject Android DNS safely, run with bounded process ownership and shutdown, and never expose a new unauthenticated listening port.

**Current CS implementation**
- The current `BootstrapInstaller.kt` and `LinuxRuntimeManager.kt` do not use PRoot. They unpack a Termux bootstrap into `files/usr`, relocate Termux symlinks, set `TERMUX_PREFIX`/`LD_PRELOAD`, and directly execute Termux Node/Python/FFmpeg binaries with `ProcessBuilder`.
- SetupScreen already blocks entry to AppShell until `LinuxRuntimeManager.isReady`; the missing piece is replacing the underlying runtime, not inventing another setup gate.
- A native ARM64 Debian Trixie rootfs builder has now been added at `android/scripts/build-debian-rootfs.sh`, with targeted workflow `.github/workflows/debian-rootfs.yml`. The initial CI run is [#52812769214](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52812769214); it was IN PROGRESS at the time of this document update. No rootfs build PASS is claimed yet.
- PRoot Android binary build, secure tar extraction in Kotlin, release-asset hosting/checksum manifest, runtime command adapter, rollback and physical-device acceptance are still NOT IMPLEMENTED.

**Disposition**
- **SELECTED AS THE REQUIRED RUNTIME DIRECTION; BUILD/INTEGRATION NOT ACCEPTED.**
- Do not use Termux's full bootstrap or install the Termux app. Reuse only the Android-compatible PRoot component and its required open-source dependencies, subject to GPL notices/source obligations.
- Do not migrate or delete the existing runtime until the new Debian+PRoot path can pass all bridge, provider, media, recovery and device tests.

## Existing provider status

The current CS provider registry/configuration already contains OpenRouter and NVIDIA NIM entries, alongside Gemini, Groq, Cerebras, Kilo, AI Horde, Ollama and custom endpoints. Presence in the registry is not a live connection.

Required follow-up for each provider/model:
- Verify real authentication and endpoint health.
- Read current pricing and classify free, paid or unknown billing.
- Verify quota/rate-limit state without treating unknown as available.
- Verify the exact model's streaming, tool calling, JSON/schema adherence and modality support.
- Record model ID, evidence timestamp, limits and failure reason.
- Never fall back silently from free to paid; never claim tool execution when the model did not produce a valid authorized call.

OpenCode is not listed as a provider because it is a coding-agent application/runtime, not a model endpoint. Any future CLI/OAuth bridge must be a separate adapter with explicit lifecycle, permissions and resource testing.

## Product-level implementation order

1. Fix the current CS architecture/runtime gaps first: remove conflicting legacy routes and duplicate Project concepts without data loss; complete the approved drawer/Home/Back navigation; replace the Termux bootstrap with the approved app-managed Debian ARM64/PRoot runtime; preserve authenticated loopback bridge and process ownership.
2. Complete the Rust agent worker spike with `rig-core` and the existing CS-owned run contracts. Do not migrate domain modules or introduce parallel agent loops.
3. Complete the Concat native-engine spike behind a CS adapter. Do not switch production Studio until real preview/edit/render/QC/export parity and device resource limits pass.
4. Close Research/Content Learning and content-production vertical slices with real source acquisition, multimodal analysis, rights/provenance, durable artifacts and recovery.
5. Close real-file QC/export and security/device acceptance.
6. Only then reconsider the APK acceptance gate. No APK packaging is authorized by this evaluation.

## Current implementation truth at the evaluation baseline

- CS-NEXT-GEN contains no Rust `.rs` files or Cargo workspace. The agent/provider path is Python; the Android app is Kotlin/Compose.
- The app bootstrap source still identifies itself as a relocated Termux bootstrap. The approved Debian-compatible ARM64/PRoot target is therefore **not accepted**.
- Android source/JVM validation run [#52810203023](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52810203023) passed on commit `080217ad2ebcac171f0e5ef52550cf7ba09b7fbe`; Python validation run [#52810915512](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52810915512) passed on `da0f81f2bbe1b41a68e93949680624bc232f33a8`. These are different commits and do not prove live provider, PRoot, media engine or device acceptance.
- The authoritative product gate remains `BLOCKED`. Do not package an APK until every criterion in `docs/audit/PRODUCT_ACCEPTANCE_GATE.md` is evidenced on one exact candidate commit.

---

## Additional Android runtime source evaluated — Mika

**Selected for adaptation:** [xiaoyc/mika](https://github.com/xiaoyc/mika), reference commit `b524369f11a7f215c864af778e7ebbad8d71a4cd`. Its Android sandbox provides PRoot 5.4.0 with Android-specific patches, a native process launcher, bounded process execution, a transactional rootfs installer, constrained binds, and a per-run authenticated Unix-domain callback bridge. Its latest CI run `50009888110` passed.

This is a component-level adoption, not an app/framework replacement. Do not import Mika's UI, local AI agent, or Alpine rootfs. Keep CS's Debian ARM64 rootfs, Python Content Engine, Workspace/Conversation/DNA model, provider policy, MCP tools, and content pipeline. The new runtime target and its exact acceptance gates are documented in [ANDROID_SANDBOX_ADOPTION.md](../architecture/ANDROID_SANDBOX_ADOPTION.md).

Important qualification: Mika's CI compiles its Android device-test sources but does not execute them; therefore its CI pass is not proof of successful runtime execution on CS's target device. CS must run its own sandbox tests before integration is accepted.

The prior Termux PRoot build is a successful fallback artifact only; it is no longer the selected target. Concat remains a separate editing-engine candidate and must pass its license, dependency, codec/patent, Android ARM64, performance, and adapter audit before any source is copied.


## Rust agent framework re-evaluation — 2026-12-31

The earlier Rig selection is retained, but its role is narrowed to avoid importing a second orchestrator into CS.

### Compared options

| Option | What it provides | Fit for CS |
| --- | --- | --- |
| [Rig](https://github.com/0xPlaygrounds/rig) / `rig-core` | Typed provider/model/tool contracts; the full Rig facade adds an agent loop, streaming, tool execution and integrations. Its provider catalogue includes OpenRouter; OpenAI-compatible configuration is the candidate route for NVIDIA NIM. | **Preferred provider abstraction only.** Use the smallest `rig-core` feature set and keep durable runs, permissions, approvals, budgets, retries, cancellation and recovery owned by CS. Do not import Rig's agent loop unless a measured gap justifies it. |
| [async-openai](https://github.com/64bit/async-openai) | Typed async client for OpenAI-compatible APIs, not a full agent framework. | Small alternative if Rig's dependency/MSRV footprint is too large. It would require CS to own all provider normalization and model capability handling. |
| [agent-runtime](https://github.com/tsharp/agent-runtime) | Rust agent/workflow runtime with tools, event streaming and MCP; the inspected README describes OpenAI and llama.cpp/LM Studio clients. | Not selected: provider coverage shown in the inspected source is too narrow for OpenRouter + NVIDIA NIM + the current CS provider catalogue. Reassess only after a verified adapter and Android ARM64 build. |
| [Anda](https://github.com/ldclabs/anda) | Composable agents, routing, contexts, cancellation, tool bundles and MCP integrations. | Not selected for the first implementation: broad runtime/extension surface risks duplicating CS orchestration and increasing binary/dependency footprint before Android measurements. |
| [AutoAgents](https://github.com/liquidos-ai/AutoAgents) | Multi-provider agent framework; inspected documentation lists OpenRouter and tool/multimodal support. | Still not selected: it overlaps CS-owned agent lifecycle and adds a wider framework surface. Provider support alone is not sufficient reason to replace the CS run model. |

### Decision

- Implement the canonical agent worker in **Rust**, but keep its scope deliberately small: provider transport/normalization, streaming events, typed tool-call envelopes, bounded execution and a narrow authenticated bridge contract.
- Retain CS-owned durable orchestration semantics. A model or framework must never own authorization, approval, billing consent, tool allowlists, filesystem scope or recovery state.
- Start with a minimal `rig-core` provider adapter for OpenRouter and a generic OpenAI-compatible endpoint for NVIDIA NIM. Do not assume NVIDIA is free or that every NIM model supports tools/multimodal input; capability and billing evidence must be probed per model.
- Keep Python content/research/media modules during the transition. Move performance-sensitive orchestration and bounded I/O into Rust only where measured; do not rewrite the entire content engine merely to make the language uniform.
- Pin exact crate versions and Cargo.lock. Before adoption, measure dependency tree, Android ARM64 compile/link, binary size, startup/RSS, streaming correctness, tool-call round trips, cancellation and crash recovery. No framework is accepted on README claims alone.
- The helper's current Rust 1.82 toolchain is pinned for the Debian installer binary; the future agent worker may use a separately pinned toolchain only after its MSRV and Android target compatibility are verified.

### Source inspection evidence and limits

This comparison is a source/documentation review, not a CS integration or runtime benchmark. References: [Rig installation and feature model](https://rig.rs/docs/installation/), [Rig provider/agent overview](https://rig.rs/docs/), [agent-runtime README](https://github.com/tsharp/agent-runtime), [Anda README](https://github.com/ldclabs/anda), and [AutoAgents README](https://github.com/liquidos-ai/AutoAgents). No code from these projects has been copied by this re-evaluation.


## 2026-12-31 follow-up — OpenCode and provider boundaries

Additional official-source review:
- [OpenCode Mobile architecture](https://github.com/opencode-mobile/opencode-mobile/blob/main/docs/architecture.md) describes native Android/iOS clients connected to an OpenCode server through its v1/v2 HTTP APIs and SSE event streams. It is a remote agent client architecture, not a standalone content-production engine. The separate mobile repository is GPL-3.0; its icon/store assets are separately restricted. CS may borrow interaction and adapter patterns, but must not copy the app shell or assets without a deliberate licence review.
- [OpenCode provider documentation](https://opencode.ai/docs/providers/) documents OpenRouter as a native provider package and supports custom OpenAI-compatible endpoints. This reinforces that OpenCode is an agent runtime/client which can consume providers, not a replacement for OpenRouter or NVIDIA NIM.
- CS already has openrouter and nvidia direct-provider entries in engine/provider_registry.json, plus the OpenAI-compatible transport in engine/llm_hub.py. Their presence is source/configuration support only; API-key validity, current model catalogue, tool-call compatibility, multimodal request support, rate limits and real account usage have not been verified live.
- The current CS chat path is the custom engine/operator.py → engine/llm_hub.py Agent Hub, with provider routing, MCP tool validation and CS-owned session/run state. Legacy Antigravity CLI hooks and metadata still exist in studio-bridge.js and provider_config.py; they must be isolated or removed in a later migration, not mistaken for the primary Agent Hub. Debian Node.js smoke tests prove the Bridge runtime can execute in the guest, but do not prove this entire Bridge/Agent Hub path is running under Debian/PRoot.

**Updated disposition:** retain the CS-owned Agent Hub as the content orchestrator; use OpenRouter/NVIDIA as selectable inference providers; treat OpenCode as an optional coding-agent/reference integration only. Do not replace the content engine with OpenCode, and do not add another orchestration layer until a measured gap requires it. Runtime migration remains a separate Debian+PRoot workstream.
