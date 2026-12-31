# Debian Trixie ARM64 rootfs — redistribution inventory

**Status: BUILD VERIFIED; REDISTRIBUTION NOT CLEARED.**

**Important scope limitation (2026-12-31):** this package-level inventory applies only to the earlier corrected rootfs artifact from workflow `52827448589` (pre-Node). It does **not** clear the later Node-enabled rootfs from workflow `52833706559` (archive SHA-256 `f94971a71feb4d9e3def7823005a26eebb24f228d06817029602969bb22f770a`). Node.js and its added dependencies change the package/notice set; that exact newer artifact requires a fresh package and copyright inventory and source-offer review before any release. The later artifact is also **NOT CLEARED FOR REDISTRIBUTION**.

This is a technical inventory of the corrected rootfs artifact. It is not a legal opinion or permission to distribute the bundle.

## Exact build evidence

- Workflow: [Build Debian ARM64 runtime rootfs #52833706559](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52827448589)
- Workflow commit: `f7f68f91c978805f472967178057d3ee4d81ff4f`
- Builder change: `7321c246fb70cdf44020fd3c3528b49ad9680c4f`
- Artifact: `cs-debian-trixie-arm64-rootfs`, ID `18275116425`
- Artifact ZIP size: 280,748,503 bytes; expires 2027-01-13.
- Rootfs archive size: 283,435,999 bytes.
- Uncompressed rootfs footprint: 804,753,935 bytes.
- Rootfs archive SHA-256: `f94971a71feb4d9e3def7823005a26eebb24f228d06817029602969bb22f770a`
- Suite / architecture: Debian Trixie / ARM64.
- Smoke tests: native ARM64 chroot succeeded; Python 3.13, pip, Git, Node.js, FFmpeg/ffprobe checks passed; the actual Node Bridge started inside Debian, returned an authenticated `/health` response, and rejected an unauthenticated request with HTTP 401. The rootfs `/etc/resolv.conf` is now a neutral placeholder; Android PRoot supplies active-network DNS at runtime.
- Artifact includes the rootfs archive, SHA-256 sidecar, JSON manifest, package/version inventory and copyright-file path inventory.

## Package and notice inventory

- Installed binary packages: **346**.
- Retained regular per-package copyright notice files: **338**.
- Distinct `License:` field expressions found across those notices: **484**. These are field expressions, not 461 independently classified SPDX licences; many are file-specific alternatives, exceptions or custom text.
- Common expressions include GPL and LGPL variants, BSD variants, Expat/MIT, Apache-2.0, ISC, OpenLDAP, zlib, public domain, Unicode, FTL and other project-specific terms.
- The rootfs includes Node.js `20.19.2+dfsg-1+deb13u3`, FFmpeg `7.1.5-0+deb13u1`, Git `2.47.3-0+deb13u1`, Python `3.13.5` and their dependencies. The build smoke test verified Node's built-in `http`, `crypto` and `child_process` modules required by the existing Bridge. Codec/patent obligations are separate from source-code copyright licences.

Nine binary packages do not have their own `/usr/share/doc/<binary-package>/copyright` file in this rootfs. Their Debian source-package notices are present under the corresponding source-package documentation:

| Binary package(s) | Debian source package | Retained notice |
| --- | --- | --- |
| `libatomic1`, `libgcc-s1`, `libgfortran5`, `libgomp1`, `libstdc++6` | `gcc-14` | `gcc-14-base/copyright` |
| `libncursesw6` | `ncurses` | `ncurses-base/copyright` |
| `libpython3.13-stdlib`, `python3.13-venv` | `python3.13` | `python3.13/copyright` |
| `python3-venv` | `python3-defaults` | `python3/copyright` |

The build script now removes bulky manpages and non-licence documentation but retains `/usr/share/doc/*/copyright`; it fails closed if no copyright files are found. The workflow also uploads `debian-trixie-arm64.copyright-files.txt` so the notice inventory can be reviewed without unpacking the rootfs.


## Latest yt-dlp-enabled rootfs build (v2)

- Workflow: [Build Debian ARM64 runtime rootfs #52865027616](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52863470264)
- Exact commit: `a798fc17dfb4bfe64406c23e4d4d3182a9973814`
- Artifact: `cs-debian-trixie-arm64-rootfs`, ID `18286729717`, ZIP size 285,477,621 bytes, artifact SHA-256 `6e317cd166851fbe91db60b505c1fe7c3c12c341a533af2e5943097875cc1740`, expires 2027-01-13.
- Rootfs archive: 288,181,710 bytes; uncompressed tree: 824,992,420 bytes; archive SHA-256 `86356e3ebbdcd2da77268acfaa35a11497ff68323573f90eff4fa6fc71e791d3`.
- Installed media acquisition package: `yt-dlp 2025.04.30-1`; its version command passed during native ARM64 smoke validation.
- Native ARM64 smoke checks: Python, pip, Git, Node built-ins, authenticated Node Bridge and Python Agent Hub CLI passed.
- Exact v2 package inventory: **356 binary packages** and **348 retained copyright files** (including one nested example notice). Across those files, the raw `License:` fields contain **491 distinct non-empty expressions**; this is not an SPDX-normalized count and includes per-file alternatives, exceptions, examples and custom terms.
- Nine binary packages lack a package-named copyright directory; source notices are retained for `gcc-14` (`gcc-14-base/copyright`), `ncurses` (`ncurses-base/copyright`), `python3.13` (`python3.13/copyright`) and `python3-defaults` (`python3/copyright`). The affected binaries are `libatomic1`, `libgcc-s1`, `libgfortran5`, `libgomp1`, `libstdc++6`, `libncursesw6`, `libpython3.13-stdlib`, `python3.13-venv` and `python3-venv`.
- yt-dlp is GPL-2+ (with public-domain material also identified in its notice). Its Debian runtime dependencies add notices including LGPL-2.1+, GPL-2, MPL-2.0, Apache, BSD, Expat, CC-BY-SA and public-domain terms (for example chardet, mutagen, certifi, requests, idna and websockets). These require package/source-level review; the rootfs artifact does not itself contain the corresponding Debian source archives.
- Review the exact `debian-trixie-arm64.packages.txt` and `debian-trixie-arm64.copyright-files.txt` attached to artifact `18286843914`; do not reuse the v1 package review.

Redistribution remains NOT CLEARED. The temporary Actions artifact is not a production endpoint.

## v2 package-level notice inventory (artifact 18286843914)

The v2 artifact was downloaded and its package/copyright inventory was inspected directly:

- Binary packages: **356**.
- Distinct source package/version entries: **251**, recorded in `debian-trixie-arm64.sources.txt`.
- Retained regular copyright notice files: **348**.
- Distinct literal `License:` field expressions across the notices: **509**. These are expressions, not 509 independent SPDX licences; Debian notices contain alternatives, exceptions and custom identifiers.
- Nine binary packages have no same-named documentation notice directory. Their source-package notices are retained as follows:

| Binary package(s) | Source package | Retained notice |
| --- | --- | --- |
| `libatomic1`, `libgcc-s1`, `libgfortran5`, `libgomp1`, `libstdc++6` | `gcc-14` | `gcc-14-base/copyright` |
| `libncursesw6` | `ncurses` | `ncurses-base/copyright` |
| `libpython3.13-stdlib`, `python3.13-venv` | `python3.13` | `python3.13/copyright` |
| `python3-venv` | `python3-defaults` | `python3/copyright` |

- `yt-dlp 2025.04.30-1` is included. Its upstream files are declared public domain; Debian packaging files are marked GPL-2+. The full `yt-dlp/copyright` notice is retained in the archive.
- FFmpeg is `7:7.1.5-0+deb13u1`; the rootfs also contains `libx264-164` and `libx265-215`. Codec and patent obligations remain a separate review from the copyright licence fields.
- Exact package/version inventory and copyright-file path inventory are included in artifact `18286843914`.

## Distribution gate — still open

1. Review the exact v2 356-package inventory and all 348 retained copyright notices, including embedded code and licence exceptions.
2. Confirm all corresponding source archives and source-offer obligations for GPL/LGPL components are satisfied in the actual distribution model.
3. Review FFmpeg build configuration, codec/library licences and applicable H.264/HEVC/AAC patent rights separately.
4. Preserve required notices, licence texts and source-compliance materials in the app/release distribution.
5. Publish only through a durable, versioned release endpoint with a signed or APK-pinned manifest. The current GitHub Actions artifact is temporary and expires; it is not a production download URL. The v2 artifact is not cleared for redistribution.

**Do not embed, publish or distribute this rootfs until the package-level review is completed.** The earlier artifact from workflow `52816085575` predates the copyright-preservation fix and is not for redistribution. The Node-enabled artifact from workflow `52830318259` is superseded by this DNS-clean build.


## Current candidate rootfs v3 — build verified, redistribution still blocked

- Workflow: [Build Debian ARM64 runtime rootfs #52866756104](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52866756104)
- Exact build commit: `6364de711d9e888fe4b5cb9a4d7a007b7ea7e479`
- Artifact: `cs-debian-trixie-arm64-rootfs`, ID `18289870000`, ZIP size 289,730,712 bytes, artifact SHA-256 `08dc0ab4c4a721da6891c373c021e6e95a47c28c60618ab75c9063d5b581027f`; temporary artifact expires 2027-01-14.
- Rootfs archive: 286,378,474 bytes; expanded tree: 807,836,514 bytes; archive SHA-256 `b56d9329e26e55d03c0f771a0d82d78f634d5e45fb895d37a79d5a2bfa27a6c6`.
- CI reported 346 installed Debian binary packages and 241 unique Debian source-package/version entries. The artifact contains the exact package inventory, source-package inventory, copyright-file path inventory, manifest, checksum sidecar and pinned yt-dlp source material.
- yt-dlp is now upstream release `2026.12.12`, not the older Debian package version from v2. Its binary, source archive and upstream checksum file are pinned by SHA-256; its source archive is attached to the artifact.
- Native ARM64 Python/pip, Git, Node runtime, FFmpeg/ffprobe, yt-dlp, authenticated Node Bridge (including unauthenticated rejection) and Python Agent Hub CLI smoke checks passed.
- The prior build failure was a stale duplicated script tail after the manifest heredoc. It was removed; the exact cleaned script now completed and uploaded the artifact.

This is a **new candidate**, not a replacement for the currently pinned installer constants. The Android installer still points to the unpublished v2 URL/hash/size. Do not silently repoint first-run installation to v3 until the v3 package/source/notice and codec review is completed and a durable release is approved. The v3 artifact does not include the full Debian source archives for all 241 source packages; a complete source-offer/relinking strategy remains open. The package and copyright inventories have not yet been independently extracted and reviewed for this exact artifact. **REDISTRIBUTION NOT CLEARED.**
