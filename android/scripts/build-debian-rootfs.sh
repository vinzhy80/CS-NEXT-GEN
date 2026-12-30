#!/usr/bin/env bash
# Build a minimal, app-managed Debian ARM64 userspace for CS-NEXT-GEN.
# This creates the guest rootfs only. The Android PRoot executable/launcher
# and the transactional installer are separate acceptance steps.
set -euo pipefail

DEBIAN_SUITE="${DEBIAN_SUITE:-trixie}"
DEBIAN_MIRROR="${DEBIAN_MIRROR:-https://deb.debian.org/debian}"
OUT_DIR="${1:-build/runtime}"
WORK_DIR="$(mktemp -d)"
ROOTFS="$WORK_DIR/rootfs"
ARCHIVE="$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.tar.gz"

cleanup() {
  sudo umount -lf "$ROOTFS/dev/pts" 2>/dev/null || true
  sudo umount -lf "$ROOTFS/dev" 2>/dev/null || true
  sudo umount -lf "$ROOTFS/proc" 2>/dev/null || true
  sudo rm -rf "$WORK_DIR"
}
trap cleanup EXIT

case "$DEBIAN_SUITE" in
  trixie) ;;
  *)
    echo "Unsupported Debian suite: $DEBIAN_SUITE (only trixie is pinned for this spike)." >&2
    exit 2
    ;;
esac

host_arch="$(dpkg --print-architecture)"
if [[ "$host_arch" != "arm64" ]]; then
  echo "This rootfs builder requires a native ARM64 runner; got $host_arch." >&2
  exit 2
fi

mkdir -p "$OUT_DIR" "$ROOTFS"
sudo debootstrap \
  --arch=arm64 \
  --variant=minbase \
  --include=apt,apt-utils,bash,ca-certificates,coreutils,curl,ffmpeg,file,findutils,git,gzip,grep,nodejs,procps,python3,python3-pip,python3-venv,sed,tar,unzip,xz-utils \
  "$DEBIAN_SUITE" "$ROOTFS" "$DEBIAN_MIRROR"

# Configure only the guest's baseline. Android-specific mounts, DNS and
# app-private paths are injected by the future PRoot launcher at runtime.
sudo install -d -m 1777 "$ROOTFS/tmp"
sudo install -d "$ROOTFS/workspace" "$ROOTFS/opt/cs" "$ROOTFS/root/.cache"
printf 'cs-runtime\n' | sudo tee "$ROOTFS/etc/hostname" >/dev/null
printf '127.0.0.1 localhost\n127.0.1.1 cs-runtime\n::1 localhost ip6-localhost\n' |
  sudo tee "$ROOTFS/etc/hosts" >/dev/null
printf 'LANG=C.UTF-8\n' | sudo tee "$ROOTFS/etc/environment" >/dev/null
sudo truncate -s 0 "$ROOTFS/etc/machine-id"

# A native ARM64 chroot smoke test verifies actual guest executables, not
# merely package presence. Do not publish a partial or unhealthy rootfs.
sudo chroot "$ROOTFS" /bin/bash -euc '
  test "$(dpkg --print-architecture)" = "arm64"
  python3 -c "import json, ssl, sqlite3, ctypes; print(\"python-ok\")"
  python3 -m pip --version
  git --version
  node --version
  env -u NODE_OPTIONS -u NODE_PATH node -e "const http = require(\"node:http\"); const crypto = require(\"node:crypto\"); const childProcess = require(\"node:child_process\"); if (typeof http.createServer !== \"function\" || typeof crypto.createHash !== \"function\" || typeof childProcess.spawn !== \"function\") process.exit(1); console.log(\"node-bridge-runtime-ok\")"
  ffmpeg -hide_banner -version >/dev/null
  ffprobe -hide_banner -version >/dev/null
'

sudo chroot "$ROOTFS" apt-get clean
sudo rm -rf "$ROOTFS/var/lib/apt/lists/"* "$ROOTFS/var/cache/apt/"*
sudo rm -rf "$ROOTFS/var/log/apt/"* "$ROOTFS/var/log/dpkg.log"
# Keep Debian package copyright/licence notices in the distributable rootfs.
# Remove bulky manuals and non-licence documentation only; never delete the
# per-package /usr/share/doc/<package>/copyright files.
sudo find "$ROOTFS" -type d \( -name man -o -name doc-base \) -prune -exec rm -rf {} +
if [[ -d "$ROOTFS/usr/share/doc" ]]; then
  sudo find "$ROOTFS/usr/share/doc" -type f ! -name copyright -delete
  sudo find "$ROOTFS/usr/share/doc" -mindepth 1 -type d -empty -delete
  if ! sudo find "$ROOTFS/usr/share/doc" -type f -name copyright -print -quit | grep -q .; then
    echo "Debian package copyright notices are missing; refusing to package the rootfs." >&2
    exit 10
  fi
fi
sudo find "$ROOTFS" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete

sudo chroot "$ROOTFS" dpkg-query -W -f='${binary:Package}\t${Version}\n' |
  sort > "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.packages.txt"
sudo find "$ROOTFS/usr/share/doc" -type f -name copyright -printf '%P\n' |
  sort > "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.copyright-files.txt"

# Preserve symlinks, hardlinks, file modes and numeric ownership. Normalize
# timestamps and gzip metadata for a stable, verifiable artifact.
sudo tar --numeric-owner --sort=name --mtime='@0' --owner=0 --group=0 \
  -cf - -C "$ROOTFS" . | gzip -n -9 > "$ARCHIVE"

sha256="$(sha256sum "$ARCHIVE" | awk '{print $1}')"
bytes="$(wc -c < "$ARCHIVE" | tr -d ' ')"
rootfs_bytes="$(sudo du -sb "$ROOTFS" | awk '{print $1}')"
printf '%s  %s\n' "$sha256" "$(basename "$ARCHIVE")" > "$ARCHIVE.sha256"
cat > "$ARCHIVE.manifest.json" <<EOF
{
  "distribution": "Debian",
  "suite": "$DEBIAN_SUITE",
  "architecture": "arm64",
  "archive": "$(basename "$ARCHIVE")",
  "sha256": "$sha256",
  "archive_bytes": $bytes,
  "uncompressed_rootfs_bytes": $rootfs_bytes,
  "builder": "debootstrap",
  "runtime": "app-managed PRoot; no Termux application dependency"
}
EOF

echo "Debian rootfs build PASS"
echo "Suite: $DEBIAN_SUITE / architecture: arm64"
echo "Archive: $ARCHIVE ($bytes bytes)"
echo "Uncompressed rootfs: $rootfs_bytes bytes"
echo "SHA-256: $sha256"
