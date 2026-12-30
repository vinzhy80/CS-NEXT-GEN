# CS runtime helper

This is a small Android ARM64 Rust utility for the app-managed Debian rootfs
installation path. It is deliberately separate from the future Rust agent
worker and does not implement provider orchestration.

## Commands

```text
cs-runtime install <rootfs.tar.gz> <expected-sha256> <destination>
cs-runtime rollback <destination>
```

`install` verifies the complete archive SHA-256 before extraction, stages
files in a temporary directory beside the destination, extracts the gzip TAR
with the Rust `tar` crate's best-effort path/symlink protections, validates
minimum Debian rootfs markers, and only then attempts activation. If a prior
destination exists it is moved to a sibling `.<name>.previous` directory and
retained. `rollback` restores that retained directory only when the active
destination is absent; it never overwrites an active destination.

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
