# CS runtime helper

This is a small Android ARM64 Rust utility for the app-managed Debian rootfs
installation path. It is deliberately separate from the future Rust agent
worker and does not implement provider orchestration.

## Commands

```text
cs-runtime install <rootfs.tar.gz> <expected-sha256> <destination>
cs-runtime validate <destination>
cs-runtime rollback <destination>
cs-runtime finalize <destination>
```

`install` verifies the complete archive SHA-256 before extraction, stages
files in a temporary directory beside the destination, extracts the gzip TAR
with the Rust `tar` crate's best-effort path/symlink protections, validates
minimum Debian rootfs markers, and only then attempts activation. If a prior
destination exists it is moved to a sibling `.<name>.previous` directory and
retained. `rollback` restores the retained directory in either recovery
state: if activation stopped before the new rootfs was renamed into place
(destination absent), it restores the backup directly; if a new rootfs is
active, it moves that failed runtime aside before restoring the backup. It
never overwrites a non-directory or symlink destination.

## Safety and current limitations

- Run only against an app-private parent directory owned by CS.
- The tar crate documents best-effort protection against archive path
  traversal and symlink escapes. It does not protect against concurrent
  mutation of the staging tree; app-private isolation is part of the threat
  model. Do not extract into shared/external storage.
- Archive checksum must come from a separately trusted, signed or pinned
  release manifest. A checksum supplied by the same untrusted download is
  not an authenticity guarantee.
- A process/device crash between renaming the previous directory and
  activating the new one can leave the destination absent and the previous
  directory retained. The explicit rollback command handles that recovery
  state; this is not yet a fully crash-atomic directory exchange.
- This helper does not download artifacts, invoke PRoot, create Android bind
  mounts, start the authenticated Bridge, migrate app data or change the
  active runtime. The existing Termux runtime remains active until those
  integrations and device acceptance are complete.
- Do not delete the retained previous runtime until the new Debian guest,
  Bridge, media access, provider calls and restart recovery pass on the target
  device.

The CI workflow runs host tests, checks the Android ARM64 Rust target, and
builds/packages the Android executable. A CI build is not a physical-device
execution test.

## Current Debian rootfs build input

The current CI-built Debian Trixie ARM64 rootfs archive is 249,048,741 bytes,
with an uncompressed footprint of 701,818,772 bytes. Its SHA-256 is
`ceb01d17b748681fddb96adfcc1964d0c750a375a69becc31978089ad080525f`.
It was produced by workflow
[52816085575](https://github.com/vinzhy80/CS-NEXT-GEN/actions/runs/52816085575)
on source commit `db696a11d4f51e41b73d1ae2cfdca0419b2de7c7`. The Actions
artifact is temporary and is not a production download endpoint. **This
specific artifact predates the copyright-notice preservation fix and must not
be redistributed.** The rootfs builder now preserves per-package
`/usr/share/doc/*/copyright` files and fails if none are present; rebuild and
review the new package inventory before considering redistribution. Before
the app can download a rootfs, publish a durable release asset and complete the
Debian package redistribution/licence review; the installer must continue to
require a checksum pinned in the signed APK/release metadata.
