# CS-NEXT-GEN implementation status

**Repository:** `vinzhy80/CS-NEXT-GEN`  
**Branch:** `main`  
**Status:** integration in progress; no release or device-acceptance claim.

## Added to the destination

- Native Android Gradle application module and Kotlin/Compose application entry.
- Chat-first launch route and Chat navigation tab.
- Workspace, Gallery, settings, project board, media, voiceover and production UI components ported from the current CS application.
- Private ARM64 Linux runtime manager, foreground lifecycle, authenticated local API client, bootstrap installer and bridge assets.
- Reproducible engine packaging script, pinned Termux bootstrap downloader, local ARM64 APK build script and GitHub Actions APK artifact workflow.
- Persistent CS-next render worker is started by the Android Node bridge; short-lived API/Chat subprocesses persist queue records and do not launch daemon render threads. The worker scans durable queues and observes cross-process cancellation flags.
- Current CS provider registry, provider settings, model catalogue, task router, LLM hub, CLI, media acquisition, asset workers and usage tracker.
- CS-next Workspace/Project, reference, research/evidence, planning, content, asset library, edit timeline, render queue, QC, knowledge, account metadata and export domain modules.
- Namespace collision between the legacy `engine/assets/` worker package and CS-next project asset registry resolved by moving the CS-next registry to `engine/asset_records.py`.
- `csnext_workspace` is registered as an allowlisted tool in the Chat LLM hub. It exposes Workspace/Project/DNA, source discovery and capture, research ledger, planning, render queue, QC, content and manual export operations; it also exposes bounded evidence-backed Project context. No arbitrary shell or third-party publishing.
- Android Workspace list now surfaces CS-next Workspace records; details show and edit Workspace DNA, list Projects, allow Project creation, and pass the selected Workspace/Project IDs into Chat.
- Android JVM unit tests and instrumented device-acceptance tests from the source app are present. The ARM64 build script runs JVM unit tests before assembling the APK.
- Paid Gemini/OpenRouter models are exposed for manual selection when verified model/pricing catalogue data is available. Auto Router remains restricted to explicitly verified free models.
- Root `AGENTS.md` and product constitution now describe the destination architecture and operating rules.

## Important data boundaries

- CS-next Workspace records persist under `CONTENTSTUDIO_ROOT/csnext-data/workspaces` inside app-private storage.
- Legacy CS Workspace records remain in the legacy runtime data area. The two schemas are not merged or silently converted.
- Provider keys remain in the private runtime provider config with atomic writes and restrictive `0600` permissions. This is not Android Keystore encryption.
- Paid model selection is manual. Provider-side spending limits must be configured by the owner; the app-side usage ledger is advisory.

## Not yet verified

- Android Gradle build and APK ZIP/bootstrap/core validation for the current destination commit. The latest Actions job was created but failed before runner assignment (runner_id=0, no steps/logs); this is not a test result.
- Installation, runtime bootstrap, bridge health, and app launch on a physical ARM64 Android device.
- Chat end-to-end calls to the new `csnext_workspace` tool against a live configured provider.
- Real provider connectivity and paid billing behavior.
- Media acquisition, FFmpeg render, timeline preview, QC, export and restart recovery on device.
- Workspace list and details now surface CS-next UUID Workspaces and Projects alongside legacy Workspace records. References, research ledger, planning, timeline editing, QC and export are available through the Chat domain tool; dedicated visual surfaces for those CS-next records remain incomplete.
- Existing visual editing screens are the ported CS production screens; CS-next timeline/render domain logic is imported but has not yet been fully wired into the visible editor UI.
- The standalone `AgentOrchestrator` is present but is not yet the Android Chat's execution loop; current Chat uses `llm_hub.py` and `studio_cli.py`. The imported CS-next worker has been converted to a CS-owned allowlisted job executor; Cybara gateway/adapter code is not included.

## Acceptance rule

A source file, workflow submission, or generated artifact is not end-to-end acceptance. Mark a capability PASS only after the exact build/test/device flow succeeds. Use the current GitHub Actions run for Python and Android build status, and record device evidence separately.
