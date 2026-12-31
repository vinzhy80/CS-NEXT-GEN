# CS-NEXT-GEN Product Constitution

**Status:** Authoritative product direction.  
**Repository:** `vinzhy80/CS-NEXT-GEN`  
**Execution branch:** `main`

## 1. Mission
CS-NEXT-GEN is a general-purpose content creation and production platform. It researches, learns from references, develops original concepts, prepares assets, coordinates production, edits, validates and exports many content types and formats. It is not limited to a documentary niche, a single platform or one production style.

## 2. Product structure

### Workspace — content production
A Workspace is a durable content-production environment with its own:
- DNA: identity, audience, voice, direction, visual language, editorial principles, goals and content standards.
- Dedicated Conversation: the working space where the user and AI collaborate on content.
- References, research, evidence, reusable knowledge, media/assets, generated outputs and connected account context.

The Workspace Conversation supports research, reference discovery and analysis, Content Learning, idea/concept development, scripting, scene planning, asset preparation, production orchestration, review and approval. Research remains available throughout the workflow. DNA guides output but does not prohibit experimentation, research, technical operations or explicit user overrides.

### Conversation — durable work context
Conversation is the user-facing unit of work within a Workspace. It retains relevant instructions, decisions, context, artifacts and progress. Do not create a separate user-facing Project layer that duplicates or conflicts with Workspace/Conversation. Existing Project data/code is legacy implementation material: migrate or adapt it behind the scenes where useful, preserve user data and provenance, and remove redundant product concepts from the user experience.

### Studio — integrated creative and editing environment
Studio is part of the Workspace content-production experience, not an independent top-level product, duplicate Workspace or separate production pipeline. The user's Conversation is the AI collaboration surface for the active Workspace and remains connected to its DNA, references, research, assets, production state and outputs. Do not create a second standalone Studio Chat or move the working conversation outside its Workspace context. If chat is visible inside Studio, it must reuse the standard ChatScreen/ChatController and the same Conversation message history; do not call a separate Studio chat turn/history path from the active UI.

Editing capabilities (image, video, audio, graphics, timeline, compositing, effects, rendering and export) must be available as contextual work surfaces within that same Workspace/Conversation flow. They are independently invocable when the requested deliverable needs them; do not impose a fixed sequence or require a separate Studio session as a transfer step. Preserve asset provenance and Workspace/Conversation identity throughout editing.

## 3. Responsibilities: backend and frontend
- Backend performs actual discovery, research, scraping, media acquisition/preparation, image processing, editing operations, compositing, rendering, persistence and job orchestration.
- Frontend provides direction, orchestration, configuration, controls, timeline/layers, preview, progress, review, approval and output management.
- Chat is a natural-language instruction/control surface. It is not itself the research engine, editor or production backend.
- Do not hide professional editing controls behind chat-only interactions. Expose appropriate visual editing controls and previews.
- Long-running work must be durable, observable, cancellable and recoverable after process/app restart.

## 4. Capability scope

### Research, scraping and learning
- Broad source discovery across websites, niche communities, forums, public social content, archives, independent publishers and differing viewpoints.
- Collection methods may include search, crawling, scraping, browser automation, APIs and multimodal analysis, within applicable law, privacy, site terms, rate limits and access controls.
- Do not bypass authentication, paywalls, CAPTCHA, DRM or technical restrictions. Public accessibility does not automatically grant reuse rights.
- Preserve source URL, timestamp, collection method, provenance, confidence and known rights/licensing information.
- Distinguish verified facts, source claims, opinions, inferences, rumors and unknowns; cross-check important claims and relevant opposing evidence.
- Content Learning deconstructs how content is constructed, not merely what it says. Analyze material selection and treatment; narrative/hook/retention/pacing; narration, music, ambience and SFX; framing, transitions, color, typography, subtitles; overlays, masks, compositing, tracking, motion, timing, visual hierarchy, platform conventions and audience intent.
- Extract transferable techniques and explain their rationale. Create original work; do not copy a source's protected expression, identity or exact creative output.

### Concept and production
- Understand brief, content type, duration, audience, platform, desired effect and constraints.
- Develop differentiated, non-cliché concepts informed by research and Workspace DNA.
- Produce scripts, scene plans, asset lists and production instructions.
- Support sourced, uploaded, original, generated, stock, archival and mixed media, with provenance and rights tracking.
- Support reusable prompt libraries, reference knowledge and feedback from account/content performance.

### Editing and finishing
- Image Editing: crop, resize, rotate, perspective, background/object isolation, layers, masks, blend/opacity, composition, enhancement, typography, callouts, inpainting/outpainting where available, non-destructive revisions and transparent export.
- Video Editing: multi-track timeline, trim/split/order, overlays, compositing, masks, PIP, split-screen, transitions, keyframes, effects, speed control/ramping, color correction/grading, subtitles, titles and motion graphics.
- Audio: multitrack editing, sync, voice-over, music, SFX, ambience, mixing, levels and timing.
- Graphics: text, shapes, visual callouts, overlays and motion.
- QC must inspect actual media outputs and streams: validity, duration, dimensions, frame rate, codec, audio, captions, sync, integrity and correct source association.
- Export must expose appropriate format, resolution, frame rate, bitrate and codec choices where supported.

## 5. End-to-end workflow
A typical production may involve brief → research → reference learning → concept/script → scene and asset planning → production → review/QC → export. This is a flexible collaboration model, not a rigid sequence. Research and Workspace DNA remain available throughout. Studio editing is invoked from the active Workspace/Conversation context; it must not start a parallel standalone workflow or require a transfer boundary.

## 6. Platform and runtime
- Primary deliverable: installable Android APK with native-feeling Kotlin/Jetpack Compose UI.
- Target a private embedded ARM64 Debian-compatible Linux userspace/runtime managed by the app.
- Core local workflows must not require Vercel, Replit, a laptop, ADB, USB debugging, root or a separately installed Termux app.
- No mandatory on-device LLM. Hosted inference is preferred to avoid phone CPU/RAM/battery burden.
- Design for a practical memory budget around 4 GB available RAM and constrained mobile storage/thermal conditions.
- Runtime services bind to loopback only and require authenticated local requests.
- If implementation uses a non-Debian bootstrap/rootfs, record it as an unresolved acceptance gap rather than calling it Debian.

## 7. AI provider and cost policy
- Free-first for startup cost control, but not free-only. Support optional paid providers when the owner explicitly enables/selects them.
- Support verified hosted free tiers, BYOK, CLI/OAuth and legitimate no-key routes where available.
- No silent paid fallback. Clearly label paid and unknown-billing routes; use provider-side spending controls for paid usage.
- A framework or gateway is not an inference provider and does not make inference free.
- Provider settings, capability claims, quotas and connection states must reflect real verified behavior.
- Do not require a local LLM on the phone.

## 8. UX principles
- Mobile-first, calm, compact, professional, legible, Indonesian-first and native-feeling.
- No orange accent/dominant color unless explicitly selected by the owner.
- Avoid generic AI dashboards, giant cards, oversized rounded containers, decorative emoji, loud gradients, heavy shadows, subscription panels and meaningless statistics.
- Provide one clear primary action per context and truthful loading, empty, error, blocked and success states.
- Workspace and Studio must be immediately distinguishable by purpose, while remaining coherent parts of one product.

## 9. Delivery and acceptance principles
- Deliver integrated end-to-end capability, not disconnected screens or backend modules.
- Prioritize complete vertical slices and dependency-aware implementation.
- A successful APK build is not proof of runtime, editing, research or device acceptance.
- Report PASS, FAIL, NOT VERIFIED and SKIPPED only with evidence for the exact commit, runtime and device.
- Preserve existing user data during schema and architecture migration.

## 8.1 Approved interaction model and visual direction (2026-12-30 clarification)

These rules refine the UX principles above and take precedence over older navigation descriptions or implementation-era assumptions:

- **Beranda is the primary launch surface and the product's home**, not a Chat tab renamed as Home. Primary navigation is the collapsible left-side drawer defined in section 8.2; do not use bottom navigation. There is no separate top-level Chat destination.
- Beranda contains the integrated assistant conversation surface: readable conversation history, composer, active context, attachments, model controls and a useful content/work preview. The assistant is available immediately without making chat a standalone competing product area.
- A Workspace is the user's durable content-production context. Its Conversation is embedded in and belongs to that Workspace; it is not a separate chat-first application, a second Workspace, or a duplicate Project. Workspace content, references, DNA, generated artifacts and decisions must remain connected to its Conversation.
- Workspace and Conversation are complementary: Workspace provides the persistent production environment and resources; Conversation is the ongoing collaboration thread within it. Do not make either redundant or isolate the Conversation from the Workspace's actual work.
- The Studio drawer entry is a contextual entry point, not an independent workspace: it must bind to the active Workspace Conversation. If no active Conversation exists, direct the user to Workspace selection. Studio controls, media, compositions, previews and renders stay in that Conversation; never expose a standalone session picker, transfer flow or separate editing Chat.
- Research, reference analysis, Content Learning, planning and orchestration are backend capabilities invoked contextually through the assistant and workflow. **Research is not a standalone user-facing destination or manual research page.** Surface useful findings, sources, evidence and controls in the relevant Workspace/Conversation context.
- The UI target is a fresh CS-NEXT-GEN design built on the CS v2 Android-native implementation foundation. Reuse proven CS v2 native components and selected visual elements (especially its palette/design tokens, readable Chat interactions, composer and media components) after auditing their behavior. Redesign the layout and screen hierarchy; do not restore CS v2 screens wholesale. The current CS-NEXT-GEN Home/Studio presentation is not an accepted visual reference. Earlier CS-NEXT-GEN screens are regression evidence only.
- Design for a dynamic mobile-first creative workspace: clear hierarchy, contextual controls, meaningful content/asset previews, visible assistant progress where appropriate, smooth navigation and compact one-thumb interactions. Avoid both an empty/minimal shell and a rigid wizard/dashboard. Do not turn every backend capability into a page or every user action into a form.
- Preserve the existing approved visual constraints: Indonesian-first labels, no orange accent, no ChatGPT logo/branding, no generic ChatGPT-clone layout, no oversized card-heavy dashboard, no decorative emoji, no meaningless statistics or heavy shadows. The interface should be visually expressive and useful without becoming cluttered.
- Content creation is intent-driven and flexible. Never force script, narration, subtitles, presenter, music, scenes or a fixed production sequence when the requested output does not need them. Explicit user instructions override defaults; Workspace Core DNA changes require user approval.

## 8.2 Navigation and Concat adoption decision (2026-12-31)

These decisions clarify the single-drawer navigation rule in section 8.1 and explicitly prohibit reintroducing bottom navigation:

- **Primary navigation moves to a collapsible left-side navigation drawer.** It is closed by default on narrow phones, opens from the left edge/menu control, supports a compact state where practical, and must not permanently consume the editing canvas on small screens. Do not retain the old bottom navigation as a second competing primary navigation.
- The navigation hierarchy remains concise: Beranda, Workspace, Studio (contextual to the active Workspace/Conversation), Galeri, and Pengaturan. Conversation is opened from Beranda or its owning Workspace and is not a separate top-level destination. Research and Content Learning remain backend capabilities.
- **Back navigation is explicit and hierarchical.** Child screens expose a visible toolbar Back control. Android system Back first dismisses transient UI (drawer, sheet, dialog, keyboard as appropriate), then returns to the previous in-app route/state, and only exits from the true root after the app's deliberate exit behavior. Opening a child screen must not unexpectedly reset the active Workspace/Conversation.
- **Beranda requires a substantive redesign.** It is the clear starting point for content work: concise workspace/context identity, meaningful recent work and continuation state, a prominent but integrated AI instruction composer, and relevant content/asset previews. Remove redundant stacked cards, decorative status blocks, generic activity-dashboard patterns and duplicated navigation controls. Keep the assistant readable and immediately usable without making Chat/Conversation a competing home destination.
- **Studio navigation is contextual.** Opening Studio must bind to the active Workspace Conversation; its editor surface may use a dedicated full-screen route with its own contextual toolbar and Back control. The navigation drawer must not obscure the timeline/preview while editing; provide a deliberate way to close it and return to the editor.
- Use Concat as a **selective candidate for the editing engine and editor capabilities**, not as a wholesale application/UI replacement. Keep CS Workspace, Conversation, DNA, Research/Content Learning, asset provenance and agent orchestration as CS-owned systems. Adapt Concat's engine/API/MCP behind a CS-owned integration boundary; do not copy its app shell or branding.
- Concat integration is conditional on a source/dependency license audit, third-party notices and patent/codec review, Android ARM64 native-engine validation, resource/performance testing on the target class of device, and an adapter/security review. Never accept FakeEngineBridge as evidence of actual editing, preview or export. The selected licensing route must be documented before redistributing a derivative or modified engine. Concat's Free Licence has product-use, attribution, revenue and no-standalone-toolkit conditions; AGPL distribution/network-use obligations and third-party component licences must be evaluated separately.
- No APK packaging or product-readiness claim follows from this adoption decision. The existing product acceptance gate remains authoritative and blocked until its exact evidence requirements pass.
