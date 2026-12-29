# CS-NEXT-GEN Product Constitution

**Status:** Active product direction for this repository.  
**Destination:** `vinzhy80/CS-NEXT-GEN`, branch `main`.

## Product mission
CS-NEXT-GEN is a general-purpose content-production platform for researching, planning, creating, editing, organizing, checking and exporting many kinds of content. It must not be tied to one documentary niche, format or publishing platform.

## Primary product and runtime
- Primary deliverable: installable Android APK.
- UI: native-feeling Kotlin/Jetpack Compose.
- Runtime: private embedded Debian-compatible ARM64 Linux userspace in app-controlled storage.
- Runtime services bind to loopback only and require authenticated local requests.
- No required Vercel/cloud runtime, laptop, ADB, USB debugging, root access or separately installed Termux app.
- No mandatory on-device LLM. Internet is needed for hosted AI, online research and remote media sources.
- Target practical operation around 4 GB available RAM; avoid heavyweight always-on local inference.

## Workspace and Project
A Workspace is a durable content environment. It owns:
- DNA: identity, audience, voice, direction, visual language, editorial principles and content standards.
- Projects, references, research, knowledge, media library, generated assets, outputs and connected publishing accounts.
- Multiple connected accounts without an arbitrary account-count limit.

A Project scopes one content task and its artifacts. Workspace DNA guides creative output but does not disable tools, research, engineering or user overrides.

## Interaction model
- Chat is the primary control surface and default work entry.
- Workspace is the durable home for DNA, references, knowledge, media and account context.
- Projects scope tasks and their artifacts.
- Research, reference analysis, concept development, scene planning, production, editing, QC and export are backend capabilities invoked through Chat.
- Editor is the focused visual surface for timeline/media work.
- Gallery is the focused visual surface for assets and finished outputs.
- Avoid a generic dashboard or a navigation model that turns every backend capability into a separate top-level destination.

## End-to-end content workflow
1. Brief and idea: understand goal, content type, duration, audience, platform and output; suggest stronger or less clichéd angles.
2. Research: gather sources, verify factual claims and retain provenance throughout production.
3. Reference analysis: extract reusable techniques such as narrative structure, hooks, pacing, framing, typography, editing rhythm and audio treatment; create original work rather than copying protected expression.
4. Concept and script: develop an original concept and narrative informed by evidence and Workspace DNA.
5. Scene and asset planning: identify what to generate, source, upload or reuse; retain provenance and rights metadata.
6. Production and editing: support acquisition/generation and non-destructive editing, including trim, ordering, transitions, effects, captions and speed changes where appropriate.
7. QC: inspect actual output files, streams, duration, dimensions, captions, audio and project association; do not infer success from a worker returning.
8. Persistence: save projects, references, assets, intermediates and outputs in the correct Workspace and make them recoverable after restart.
9. Review and export: user previews and revises. Manual export/posting packages are baseline; final publication remains user-approved. Direct platform APIs are optional.

The first complete vertical slice matters more than many disconnected screens. The software must support different content families; examples are not product restrictions.

## AI and provider policy
- Free-first is the startup default to reduce operating costs.
- Paid models and providers are supported for better quality, speed, capacity and reliability as the product grows.
- No paid fallback or paid model use without explicit opt-in, clear cost disclosure and provider-side spend controls.
- Provider adapters must be replaceable. A framework or gateway is not itself an inference provider.
- Provider settings must be real; never fake connectivity or quotas.
- No mandatory local LLM on the phone.

## User experience
- Mobile-first, calm, compact, legible, native-feeling and Indonesian-first.
- No orange accent or dominant color unless explicitly chosen by the owner.
- Avoid excessive rounded containers, loud gradients, heavy shadows, meaningless icon colors, subscription panels and decorative statistics.
- Keep clear navigation and one obvious primary action per context.
- Distinguish loading, empty, error, blocked and success states.

## Delivery and evidence
- Build continuously through small complete vertical slices; no global phase freeze.
- Focused checks during implementation; broader acceptance at the end of the implementation cycle.
- An APK build does not prove runtime or user-flow acceptance.
- Report PASS, FAIL, NOT VERIFIED and SKIPPED only with evidence for the exact commit, runtime and device.
- A blocked runner/provider/device check does not stop independent implementation.
- Never present mock, placeholder, source file or unexecuted test as completed capability.
