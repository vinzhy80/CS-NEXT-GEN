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


## Latest Node-enabled rootfs build

- Workflow: [Build Debian ARM64 runtime rootfs #52833706559](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52833706559)
- Exact commit: `f7f68f91c978805f472967178057d3ee4d81ff4f`
- Artifact: `cs-debian-trixie-arm64-rootfs`, ID `18275116425`, ZIP size 280,748,503 bytes, artifact SHA-256 `775b4b34f9f86ff0aea94d61935e5f709c49e907a523d0764cb9c78cde179870`, expires 2027-01-13.
- Rootfs archive: 283,435,999 bytes; uncompressed tree: 804,753,935 bytes; archive SHA-256 `f94971a71feb4d9e3def7823005a26eebb24f228d06817029602969bb22f770a`.
- Native ARM64 smoke checks: Python, pip, Git, Node built-ins, authenticated Node Bridge and Python Agent Hub CLI passed.
- This is a newer package set than the earlier inventory above. Review the exact `debian-trixie-arm64.packages.txt` and `debian-trixie-arm64.copyright-files.txt` attached to artifact `18275116425`; do not assume the earlier package count applies.

Redistribution remains NOT CLEARED. The temporary Actions artifact is not a production endpoint.

## Distribution gate — still open

1. Review the exact 333-package inventory and all retained copyright notices, including embedded code and licence exceptions.
2. Confirm all corresponding source archives and source-offer obligations for GPL/LGPL components are satisfied in the actual distribution model.
3. Review FFmpeg build configuration, codec/library licences and applicable H.264/HEVC/AAC patent rights separately.
4. Preserve required notices, licence texts and source-compliance materials in the app/release distribution.
5. Publish only through a durable, versioned release endpoint with a signed or APK-pinned manifest. The current GitHub Actions artifact is temporary and expires; it is not a production download URL.

**Do not embed, publish or distribute this rootfs until the package-level review is completed.** The earlier artifact from workflow `52816085575` predates the copyright-preservation fix and is not for redistribution. The Node-enabled artifact from workflow `52830318259` is superseded by this DNS-clean build.
