# CS-NEXT-GEN Agent Operating Rules

## Source of truth
- This repository, branch `main`, is the destination implementation and its current source of truth.
- Read the product constitution, architecture decisions, acceptance matrix and current code before changing behavior.
- `vinzhy80/CS` and `vinzhy80/CS-next` are selective source repositories. Never assume either source tree is automatically the destination truth.
- Preserve user data and working behavior. Re-evaluate old components openly; retain only what gives value and does not block evolution.

## Product direction
- Deliver an installable Android APK as the primary product, with a native Kotlin/Jetpack Compose UI and private embedded ARM64 Debian-compatible Linux userspace/runtime.
- Core local workflows must not depend on Vercel, a hosted web runtime, laptop, ADB, USB debugging, or a separately installed Termux app.
- Keep runtime services on loopback only and authenticate every bridge request.
- Chat is the primary control surface. Workspace owns durable DNA, references, knowledge, media, accounts and outputs. Projects scope work. Research, reference analysis, planning, production, editing, QC and export are capabilities orchestrated through Chat. Editor and Gallery remain focused visual areas.
- Support multiple content types, formats, genres, platforms and output families. Do not narrow the product to one example or niche.
- Workspace DNA guides creative output; it must not block research, tools, engineering or legitimate user overrides.
- User retains final approval for publishing and consequential external actions. Manual export/posting packages are baseline; direct platform APIs are optional.

## AI and provider policy
- Use free-first routing for startup cost control, while supporting optional paid models for quality, speed, capacity and reliability.
- Never silently route to a paid model. Paid models remain available for explicit manual selection with visible paid/unknown-billing labels and available price notes. Configure a provider-side spending cap before paid use; any app-side cost estimate is advisory and must never be described as a hard billing limit; do not claim cost tracking exists unless implemented and verified.
- No mandatory local LLM on the phone. Hosted inference and provider adapters are replaceable.
- A framework/gateway is not itself a free inference provider. Verify actual endpoint/model pricing, quotas, privacy and tool support.
- Store API credentials using Android Keystore-backed encryption where available. Otherwise keep them only in app-private internal storage protected by Android app sandboxing, atomic writes, restrictive 0600 permissions and no external/shared-storage copies. Never claim file permissions are Keystore encryption. Never commit, log, export, or put credentials in run history.
- Never claim a provider is configured or working without a real credential and a successful connection check.

## Engineering execution
- Every task must result in an update, fix, or addition. If genuinely blocked, record SKIP with the reason and revisit condition, then continue independent work.
- Make focused checks during implementation. Perform broad final acceptance after implementation; do not use the absence of final testing as a reason to stop unrelated development.
- Do not claim a build, test, provider call, APK artifact, device flow, or feature works unless that exact check ran against the exact commit/runtime and passed.
- Use PASS, FAIL, NOT VERIFIED, and SKIPPED accurately. A source file, test file, compile, server start, or CI workflow submission is not proof of end-to-end product completion.
- Keep code, test, and docs changes aligned. Avoid documentation-only work where a real implementation can be made.
- Prefer small, reversible commits on `main`; do not force-push or replace the repository tree.
- Do not add arbitrary paid services, subscriptions, hosted dependencies, or new agent sidecars without a concrete need and explicit cost assessment.

## Security and reliability
- Enforce Workspace/Project isolation, input validation, bounded payloads/timeouts, atomic persistence, cancellation, retries and recoverable job states.
- Tool execution is allowlisted. Never expose arbitrary shell execution or unrestricted filesystem access to the model.
- Destructive actions, publishing and external account mutations require user approval. Approval must originate from a user-initiated UI action; never trust a model-supplied boolean or tool argument as proof of consent.
- Preserve provenance and rights metadata for sourced assets. Do not bypass DRM, paywalls, authentication, or anti-bot controls.
- Bridge binds only to 127.0.0.1; never 0.0.0.0. Never put bridge tokens in logs.
- Keep APK data in private app storage and provide explicit export/backup paths.
- Render jobs created by short-lived API/Chat subprocesses must be persisted without starting daemon worker threads. The Android bridge owns one persistent, process-locked render worker; preserve `CSNEXT_RENDER_QUEUE_EXTERNAL_WORKER` handoff and cross-process cancellation behavior.

## UI constraints
- Mobile-first, calm, compact, native-feeling, legible and Indonesian-first.
- No orange accent/dominant color unless the owner explicitly selects it.
- Avoid generic AI dashboard layouts, giant cards, excessive rounded containers, decorative emoji, loud gradients, heavy shadows, subscription cards and meaningless statistics.
- Keep one primary action per context, with truthful loading, empty, error, blocked and success states.
