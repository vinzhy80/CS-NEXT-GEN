# Mika-based Android sandbox source and licence review

**Status: source bundle designed; distribution clearance NOT GRANTED.** This is a technical inventory, not legal advice or a legal opinion.

## Pinned components

Source lock: `android/runtime-native/tools/sandbox/sources.lock`.

| Component | Version | Declared licence | Locked source SHA-256 |
|---|---:|---|---|
| PRoot | 5.4.0 | GPL-2.0-or-later | `29248aac2a7ce10c3bd5ee5602742ec33b2532310ff9cf73b79f3c133e5a5f68` |
| talloc | 2.4.3 | LGPL-3.0-or-later | `dc46c40b9f46bb34dd97fe41f548b0e8b247b77a918576733c528e83abd854dd` |
| mikarun launcher | CS-adapted pinned source | Apache-2.0 (SPDX source header) | Built from `mikarun.c` in this repository |

Four PRoot Android patches are included:
- `proot-0001-exitkill.patch`
- `proot-0002-seccomp-trap-enosys.patch`
- `proot-0003-arm64-new-path-syscalls.patch`
- `proot-0004-link2symlink-fstat-nonfile.patch`

## Source/build materials

The native build script downloads source archives only over HTTPS and checks each archive against `sources.lock`. The CI output source bundle includes the exact archives, patches, launcher source, build script and a NOTICE file. The resulting binary artifact also contains SHA-256 sidecars.

The upstream build script contains a stale MIT comment for the launcher; the source file's SPDX header identifies Apache-2.0 and is the basis for this inventory. Preserve the original copyright and notices when redistributing.


## Latest CI artifact evidence

- Workflow: [Build Mika Android ARM64 sandbox runtime #52863070388](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52863070388)
- Exact build commit: `2b658a5ea33e9a1c94190909ed41ca531410e4e1`
- Artifact: `cs-mika-sandbox-android-arm64`, ID `18287228323`, ZIP size 1,019,724 bytes, SHA-256 `68892e588709ee64b9d36bf65a2fb35adff1731c5c699323e9fd37f7384bc4b0`.
- Artifact contains `libproot.so`, `libproot_loader.so`, `libmikarun.so`, a manifest, a complete SHA256SUMS file and the exact-source compliance archive.
- AArch64 ELF, 16 KB LOAD alignment, Android platform-only dynamic dependencies, source archive checksum and full artifact checksum verification passed.
- The artifact expires 2027-01-13; it is not a durable production source endpoint.

These technical checks do not close the distribution gate above.

## Distribution gate

Before shipping any of these components:
1. Review the exact PRoot and talloc source archives, patch deltas and licence texts.
2. Confirm the GPL/LGPL corresponding-source, build-script, notice and relinking obligations for the exact APK distribution model.
3. Preserve the Apache-2.0 launcher notice and all upstream copyright statements.
4. Include the corresponding source bundle and durable access instructions with any distributed binary, not only a temporary Actions artifact.
5. Review the complete APK dependency tree and any additional native libraries separately.
6. Record a release-specific compliance approval before publishing.

**Do not treat successful compilation, an uploaded Actions artifact or the presence of a source archive as legal clearance.** The Debian rootfs has its own separate package/source-offer and codec/patent review in [DEBIAN_ROOTFS_LICENSE_REVIEW.md](DEBIAN_ROOTFS_LICENSE_REVIEW.md).
