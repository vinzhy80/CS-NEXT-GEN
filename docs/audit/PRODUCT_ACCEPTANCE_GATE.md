# CS-NEXT-GEN Product Acceptance Gate

status: BLOCKED

This gate is authoritative for APK packaging. A successful source compile or APK packaging job is not product acceptance.

The gate may change to `status: ACCEPTED` only after every required criterion below has exact-commit evidence recorded in this file and in the completion plan. Do not change it merely to obtain an APK.

## Required before final APK packaging

- [ ] Fresh mobile UI is implemented against PRODUCT_CONSTITUTION.md; Home, Workspace/Conversation, contextual Studio and Gallery are coherent, usable and not legacy restorations.
- [ ] Workspace/Conversation data isolation, persistence, attachment handling, import/migration, deletion safeguards and restart recovery pass integrated tests.
- [ ] Agent orchestration is connected to the actual Android Conversation path; provider routing, tool execution, cancellation, retry and failure handling pass end-to-end tests.
- [ ] Multimodal reference analysis forwards and evaluates image/video/audio evidence in the active Android agent path; no transcript-only or text-placeholder acceptance.
- [ ] Research and Content Learning remain backend capabilities and produce traceable evidence/transferable creative techniques in the relevant Conversation.
- [ ] Media acquisition/import, provenance/rights, asset lifecycle and content-production orchestration pass end-to-end tests.
- [ ] Studio provides the approved professional editing capabilities required by the product, with real backend parity; composition preview is not misrepresented as a live editor canvas.
- [ ] Actual render, QC and export validate produced files, survive failure/restart and preserve provenance.
- [ ] Runtime matches the approved embedded Debian-compatible ARM64 userspace/PRoot requirement, or the product owner explicitly changes that requirement.
- [ ] Python, JavaScript, Kotlin/JVM and packaging checks pass on the exact candidate commit.
- [ ] Security review confirms loopback-only authenticated bridge, private credential storage, safe tool allowlists, bounded payloads and approval boundaries.

## Post-build device acceptance (required before declaring delivery complete)

- [ ] Install the exact candidate APK on the target Android device and verify first launch, runtime setup, Conversation/Workspace continuity, Studio media flow, render/QC/export and recovery. Fix and retest every failure; do not transfer debugging work to the owner.

## Evidence record

No criterion is accepted based on documentation, source-file presence, mocked tests, CI compilation, or APK upload alone. For each checked item record:
- exact commit SHA;
- exact command/workflow/device and test case;
- PASS result and relevant run/artifact identifiers;
- remaining limitations, if any.

Current state: BLOCKED.

- Latest provider/agent code checkpoint: `b2ef03049251e99bf95dc955aee28c13e6d563e6`; Python validation run [52806680093](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52806680093) passed (688 tests, 1 skipped). This verifies source-level and mocked integration behavior only.
- The prior APK workflow run #295 on commit `d5acdbe8fdc6e57d1efaeb8e0615979506ba270e` proves packaging only. It does not satisfy product or device acceptance.
- Documentation-only status reconciliation commits after the tested code checkpoint do not change the code test result and are not a new APK candidate.
- Do not dispatch another APK build until every required criterion above has exact-commit evidence and the gate is explicitly accepted.