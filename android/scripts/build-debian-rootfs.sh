#!/usr/bin/env bash
# Build a minimal, app-managed Debian ARM64 userspace for CS-NEXT-GEN.
# This creates the guest rootfs only. The Android PRoot executable/launcher
# and the transactional installer are separate acceptance steps.
set -euo pipefail

DEBIAN_SUITE="${DEBIAN_SUITE:-trixie}"
DEBIAN_MIRROR="${DEBIAN_MIRROR:-https://deb.debian.org/debian}"
YTDLP_VERSION="2026.12.12"
YTDLP_BASE_URL="https://github.com/yt-dlp/yt-dlp/releases/download/${YTDLP_VERSION}"
YTDLP_BINARY_SHA256="64dc23fcd1838b1c085d20b4e60c63add7d8847f93348f58f28dc91ddf9a07cf"
YTDLP_SOURCE_SHA256="8376e3b29d340851a8e17fe1d061dc78c9e9ff137f0e3bc21581105039acec25"
YTDLP_CHECKSUMS_SHA256="5c7f6f4e4a3be743b9e3bbf13f46a281e8441b8d921a4c4a55d639c0849b4949"
OUT_DIR="${1:-build/runtime}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
WORK_DIR="$(mktemp -d)"
ROOTFS="$WORK_DIR/rootfs"
BRIDGE_PID=""
ARCHIVE="$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.tar.gz"

cleanup() {
  if [[ -n "$BRIDGE_PID" ]]; then
    sudo kill "$BRIDGE_PID" 2>/dev/null || true
    for attempt in $(seq 1 20); do
      if ! sudo kill -0 "$BRIDGE_PID" 2>/dev/null; then break; fi
      sleep 0.1
    done
    BRIDGE_PID=""
  fi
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

mkdir -p "$OUT_DIR" "$OUT_DIR/source" "$ROOTFS"
YTDLP_BINARY="$WORK_DIR/yt-dlp"
YTDLP_SOURCE="$WORK_DIR/yt-dlp.tar.gz"
YTDLP_CHECKSUMS="$WORK_DIR/yt-dlp-SHA2-256SUMS"
curl --fail --location --retry 3 --silent --show-error "$YTDLP_BASE_URL/yt-dlp" -o "$YTDLP_BINARY"
curl --fail --location --retry 3 --silent --show-error "$YTDLP_BASE_URL/yt-dlp.tar.gz" -o "$YTDLP_SOURCE"
curl --fail --location --retry 3 --silent --show-error "$YTDLP_BASE_URL/SHA2-256SUMS" -o "$YTDLP_CHECKSUMS"
printf '%s  %s\n' "$YTDLP_BINARY_SHA256" "$YTDLP_BINARY" | sha256sum --check --status
printf '%s  %s\n' "$YTDLP_SOURCE_SHA256" "$YTDLP_SOURCE" | sha256sum --check --status
printf '%s  %s\n' "$YTDLP_CHECKSUMS_SHA256" "$YTDLP_CHECKSUMS" | sha256sum --check --status
awk -v expected="$YTDLP_BINARY_SHA256" '$1 == expected && $2 == "yt-dlp" { binary = 1 } END { exit !binary }' "$YTDLP_CHECKSUMS"
awk -v expected="$YTDLP_SOURCE_SHA256" '$1 == expected && $2 == "yt-dlp.tar.gz" { source = 1 } END { exit !source }' "$YTDLP_CHECKSUMS"
cp "$YTDLP_SOURCE" "$OUT_DIR/source/yt-dlp-$YTDLP_VERSION.tar.gz"
cp "$YTDLP_CHECKSUMS" "$OUT_DIR/source/yt-dlp-$YTDLP_VERSION-SHA2-256SUMS"
printf 'yt-dlp\t%s\t%s\n' "$YTDLP_VERSION" "$YTDLP_BINARY_SHA256" > "$OUT_DIR/debian-$DEBIAN_SUITE-arm64.external-components.txt"
sudo debootstrap \
  --arch=arm64 \
  --variant=minbase \
  --include=apt,apt-utils,bash,ca-certificates,coreutils,curl,ffmpeg,file,findutils,git,gzip,grep,nodejs,procps,python3,python3-pip,python3-venv,sed,tar,unzip,xz-utils \
  "$DEBIAN_SUITE" "$ROOTFS" "$DEBIAN_MIRROR"

# Configure only the guest's baseline. Android-specific mounts, DNS and
# app-private paths are injected by the future PRoot launcher at runtime.
sudo install -d -m 1777 "$ROOTFS/tmp"
sudo install -d "$ROOTFS/workspace" "$ROOTFS/opt/cs" "$ROOTFS/root/.cache" "$ROOTFS/usr/share/doc/yt-dlp"
sudo install -m 0755 "$YTDLP_BINARY" "$ROOTFS/usr/local/bin/yt-dlp"
mapfile -t ytdlp_license_paths < <(tar -tzf "$YTDLP_SOURCE" | grep -E '(^|/)(LICENSE|THIRD_PARTY_LICENSES.txt|COPYING|NOTICE)$' || true)
for license_path in "${ytdlp_license_paths[@]}"; do
  license_name="$(basename "$license_path")"
  tar -xOzf "$YTDLP_SOURCE" "$license_path" > "$ROOTFS/usr/share/doc/yt-dlp/$license_name"
done
if [[ ! -s "$ROOTFS/usr/share/doc/yt-dlp/LICENSE" ]]; then
  echo "Pinned yt-dlp source archive did not contain its LICENSE notice." >&2
  exit 12
fi
sudo chmod 0644 "$ROOTFS/usr/share/doc/yt-dlp/"*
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
  test "$(yt-dlp --version)" = "2026.12.12"
'

# Exercise the actual authenticated Node Bridge inside the Debian guest, not
# just Node's built-in modules. Assets are temporary smoke-test inputs and are
# removed before the rootfs archive is produced.
BRIDGE_ASSETS="$REPO_ROOT/android/app/src/main/assets"
BRIDGE_TOKEN="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
for asset in bionic-compat.js bridge-auth.js media-path.js render-job-store.js studio-bridge.js; do
  sudo install -m 0644 "$BRIDGE_ASSETS/$asset" "$ROOTFS/root/$asset"
done
sudo install -m 0755 "$BRIDGE_ASSETS/pty-bridge.py" "$ROOTFS/root/pty-bridge.py"
sudo install -d "$ROOTFS/root/.cs-next/incoming"
BRIDGE_PID="$(sudo sh -c '
  chroot "$1" /usr/bin/env -u NODE_OPTIONS -u NODE_PATH \
    HOME=/root PREFIX=/usr PORT=18950 \
    CONTENT_STUDIO_BRIDGE_TOKEN="$3" \
    CSNEXT_IMPORT_DIR=/root/.cs-next/incoming PYTHONUNBUFFERED=1 \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    TMPDIR=/tmp LANG=C.UTF-8 \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_DIR=/etc/ssl/certs \
    /usr/bin/node /root/studio-bridge.js > "$2" 2>&1 &
  echo $!
' sh "$ROOTFS" "$WORK_DIR/bridge.log" "$BRIDGE_TOKEN")"
bridge_status=""
for attempt in $(seq 1 40); do
  bridge_status="$(curl --silent --output "$WORK_DIR/bridge-health.json" --write-out '%{http_code}' \
    --max-time 2 -H "Authorization: Bearer $BRIDGE_TOKEN" \
    http://127.0.0.1:18950/health 2>/dev/null || true)"
  if [[ "$bridge_status" == "200" ]]; then break; fi
  sleep 0.25
done
if [[ "$bridge_status" != "200" ]] || ! grep -q '"status":"ok"' "$WORK_DIR/bridge-health.json"; then
  cat "$WORK_DIR/bridge.log" >&2 || true
  echo "Authenticated Debian Bridge health check failed (HTTP $bridge_status)." >&2
  exit 11
fi
unauthorized_status="$(curl --silent --output "$WORK_DIR/bridge-unauthorized.json" --write-out '%{http_code}' \
  --max-time 2 http://127.0.0.1:18950/health 2>/dev/null || true)"
if [[ "$unauthorized_status" != "401" ]]; then
  cat "$WORK_DIR/bridge.log" >&2 || true
  echo "Debian Bridge accepted an unauthenticated health request (HTTP $unauthorized_status)." >&2
  exit 12
fi
sudo kill "$BRIDGE_PID" 2>/dev/null || true
for attempt in $(seq 1 20); do
  if ! sudo kill -0 "$BRIDGE_PID" 2>/dev/null; then break; fi
  sleep 0.1
done
BRIDGE_PID=""
sudo rm -f "$ROOTFS/root/"{bionic-compat.js,bridge-auth.js,media-path.js,render-job-store.js,studio-bridge.js,pty-bridge.py}
sudo rm -rf "$ROOTFS/root/.contentstudio" "$ROOTFS/root/.cs-next" "$ROOTFS/root/ContentStudio"
echo "Authenticated Debian Bridge smoke test PASS"

# Exercise the Python Agent Hub with the exact engine source that is bundled
# into the Android APK. It is removed before packaging; runtime code is copied
# from studio-core.zip into the persistent app-private home directory.
sudo install -d "$ROOTFS/root/ContentStudio"
sudo cp -a "$REPO_ROOT/engine" "$ROOTFS/root/ContentStudio/"
sudo chroot "$ROOTFS" /usr/bin/python3 -m compileall -q /root/ContentStudio/engine
sudo chroot "$ROOTFS" /usr/bin/python3 /root/ContentStudio/engine/operator.py --help \
  > "$WORK_DIR/agent-hub-help.txt"
grep -qi "usage:" "$WORK_DIR/agent-hub-help.txt"
sudo rm -rf "$ROOTFS/root/ContentStudio"
echo "Python Agent Hub import/CLI smoke test PASS"

sudo chroot "$ROOTFS" apt-get clean
sudo rm -rf "$ROOTFS/var/lib/apt/lists/"* "$ROOTFS/var/cache/apt/"*
sudo rm -rf "$ROOTFS/var/log/"* "$ROOTFS/var/cache/fontconfig/"*
sudo rm -f "$ROOTFS/var/cache/ldconfig/aux-cache"
# Never ship the build runner's systemd-resolved stub (usually 127.0.0.53).
# Android PRoot binds a fresh app-private resolv.conf from the active network.
printf '# DNS is supplied by the Android PRoot launcher at runtime.\n' |
  sudo tee "$ROOTFS/etc/resolv.conf" >/dev/null
# Keep Debian package copyright/licence notices in the distributable rootfs.
# Remove bulky manuals and non-licence documentation only; never delete the
# per-package /usr/share/doc/<package>/copyright files.
sudo find "$ROOTFS" -type d \( -name man -o -name doc-base \) -prune -exec rm -rf {} +
if [[ -d "$ROOTFS/usr/share/doc" ]]; then
  sudo find "$ROOTFS/usr/share/doc" -type f ! -name copyright ! -name LICENSE ! -name COPYING ! -name NOTICE ! -name THIRD_PARTY_LICENSES.txt -delete
  sudo find "$ROOTFS/usr/share/doc" -mindepth 1 -type d -empty -delete
  if ! sudo find "$ROOTFS/usr/share/doc" -type f -name copyright -print -quit | grep -q .; then
    echo "Debian package copyright notices are missing; refusing to package the rootfs." >&2
    exit 10
  fi
fi
sudo find "$ROOTFS" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete

sudo chroot "$ROOTFS" dpkg-query -W -f='${binary:Package}\t${Version}\n' |
  sort > "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.packages.txt"
sudo chroot "$ROOTFS" dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${source:Version}\n' |
  awk -F '\t' '{
    source = $3
    version = $4
    if (source == "") source = $1
    if (version == "") version = $2
    sub(/:.*/, "", source)
    print source "\t" version
  }' | sort -u > "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.sources.txt"
test -s "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.sources.txt"
echo "Binary package count: $(wc -l < "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.packages.txt")"
echo "Source package count: $(wc -l < "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.sources.txt")"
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
  "runtime": "app-managed PRoot; no Termux application dependency",
  "external_components_file": "debian-${DEBIAN_SUITE}-arm64.external-components.txt",
  "external_components": {
    "yt-dlp": {
      "version": "${YTDLP_VERSION}",
      "sha256": "${YTDLP_BINARY_SHA256}",
      "source_archive": "source/yt-dlp-${YTDLP_VERSION}.tar.gz",
      "source_sha256": "${YTDLP_SOURCE_SHA256}"
    }
  }
}
EOF

echo "Debian rootfs build PASS"
echo "Suite: $DEBIAN_SUITE / architecture: arm64"
echo "Archive: $ARCHIVE ($bytes bytes)"
echo "Uncompressed rootfs: $rootfs_bytes bytes"
echo "SHA-256: $sha256"
 || true)
for license_path in "${ytdlp_license_paths[@]}"; do
  license_name="$(basename "$license_path")"
  tar -xOzf "$YTDLP_SOURCE" "$license_path" > "$ROOTFS/usr/share/doc/yt-dlp/$license_name"
done
if [[ ! -s "$ROOTFS/usr/share/doc/yt-dlp/LICENSE" ]]; then
  echo "Pinned yt-dlp source archive did not contain its LICENSE notice." >&2
  exit 12
fi
sudo chmod 0644 "$ROOTFS/usr/share/doc/yt-dlp/"*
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
  yt-dlp --version
'

# Exercise the actual authenticated Node Bridge inside the Debian guest, not
# just Node's built-in modules. Assets are temporary smoke-test inputs and are
# removed before the rootfs archive is produced.
BRIDGE_ASSETS="$REPO_ROOT/android/app/src/main/assets"
BRIDGE_TOKEN="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
for asset in bionic-compat.js bridge-auth.js media-path.js render-job-store.js studio-bridge.js; do
  sudo install -m 0644 "$BRIDGE_ASSETS/$asset" "$ROOTFS/root/$asset"
done
sudo install -m 0755 "$BRIDGE_ASSETS/pty-bridge.py" "$ROOTFS/root/pty-bridge.py"
sudo install -d "$ROOTFS/root/.cs-next/incoming"
BRIDGE_PID="$(sudo sh -c '
  chroot "$1" /usr/bin/env -u NODE_OPTIONS -u NODE_PATH \
    HOME=/root PREFIX=/usr PORT=18950 \
    CONTENT_STUDIO_BRIDGE_TOKEN="$3" \
    CSNEXT_IMPORT_DIR=/root/.cs-next/incoming PYTHONUNBUFFERED=1 \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    TMPDIR=/tmp LANG=C.UTF-8 \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_DIR=/etc/ssl/certs \
    /usr/bin/node /root/studio-bridge.js > "$2" 2>&1 &
  echo $!
' sh "$ROOTFS" "$WORK_DIR/bridge.log" "$BRIDGE_TOKEN")"
bridge_status=""
for attempt in $(seq 1 40); do
  bridge_status="$(curl --silent --output "$WORK_DIR/bridge-health.json" --write-out '%{http_code}' \
    --max-time 2 -H "Authorization: Bearer $BRIDGE_TOKEN" \
    http://127.0.0.1:18950/health 2>/dev/null || true)"
  if [[ "$bridge_status" == "200" ]]; then break; fi
  sleep 0.25
done
if [[ "$bridge_status" != "200" ]] || ! grep -q '"status":"ok"' "$WORK_DIR/bridge-health.json"; then
  cat "$WORK_DIR/bridge.log" >&2 || true
  echo "Authenticated Debian Bridge health check failed (HTTP $bridge_status)." >&2
  exit 11
fi
unauthorized_status="$(curl --silent --output "$WORK_DIR/bridge-unauthorized.json" --write-out '%{http_code}' \
  --max-time 2 http://127.0.0.1:18950/health 2>/dev/null || true)"
if [[ "$unauthorized_status" != "401" ]]; then
  cat "$WORK_DIR/bridge.log" >&2 || true
  echo "Debian Bridge accepted an unauthenticated health request (HTTP $unauthorized_status)." >&2
  exit 12
fi
sudo kill "$BRIDGE_PID" 2>/dev/null || true
for attempt in $(seq 1 20); do
  if ! sudo kill -0 "$BRIDGE_PID" 2>/dev/null; then break; fi
  sleep 0.1
done
BRIDGE_PID=""
sudo rm -f "$ROOTFS/root/"{bionic-compat.js,bridge-auth.js,media-path.js,render-job-store.js,studio-bridge.js,pty-bridge.py}
sudo rm -rf "$ROOTFS/root/.contentstudio" "$ROOTFS/root/.cs-next" "$ROOTFS/root/ContentStudio"
echo "Authenticated Debian Bridge smoke test PASS"

# Exercise the Python Agent Hub with the exact engine source that is bundled
# into the Android APK. It is removed before packaging; runtime code is copied
# from studio-core.zip into the persistent app-private home directory.
sudo install -d "$ROOTFS/root/ContentStudio"
sudo cp -a "$REPO_ROOT/engine" "$ROOTFS/root/ContentStudio/"
sudo chroot "$ROOTFS" /usr/bin/python3 -m compileall -q /root/ContentStudio/engine
sudo chroot "$ROOTFS" /usr/bin/python3 /root/ContentStudio/engine/operator.py --help \
  > "$WORK_DIR/agent-hub-help.txt"
grep -qi "usage:" "$WORK_DIR/agent-hub-help.txt"
sudo rm -rf "$ROOTFS/root/ContentStudio"
echo "Python Agent Hub import/CLI smoke test PASS"

sudo chroot "$ROOTFS" apt-get clean
sudo rm -rf "$ROOTFS/var/lib/apt/lists/"* "$ROOTFS/var/cache/apt/"*
sudo rm -rf "$ROOTFS/var/log/"* "$ROOTFS/var/cache/fontconfig/"*
sudo rm -f "$ROOTFS/var/cache/ldconfig/aux-cache"
# Never ship the build runner's systemd-resolved stub (usually 127.0.0.53).
# Android PRoot binds a fresh app-private resolv.conf from the active network.
printf '# DNS is supplied by the Android PRoot launcher at runtime.\n' |
  sudo tee "$ROOTFS/etc/resolv.conf" >/dev/null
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
sudo chroot "$ROOTFS" dpkg-query -W -f='${binary:Package}\t${Version}\t${source:Package}\t${source:Version}\n' |
  awk -F '\t' '{
    source = $3
    version = $4
    if (source == "") source = $1
    if (version == "") version = $2
    sub(/:.*/, "", source)
    print source "\t" version
  }' | sort -u > "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.sources.txt"
test -s "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.sources.txt"
echo "Binary package count: $(wc -l < "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.packages.txt")"
echo "Source package count: $(wc -l < "$OUT_DIR/debian-${DEBIAN_SUITE}-arm64.sources.txt")"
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
  "runtime": "app-managed PRoot; no Termux application dependency",
  "external_components_file": "debian-${DEBIAN_SUITE}-arm64.external-components.txt",
  "external_components": {
    "yt-dlp": {
      "version": "${YTDLP_VERSION}",
      "sha256": "${YTDLP_BINARY_SHA256}",
      "source_archive": "source/yt-dlp-${YTDLP_VERSION}.tar.gz",
      "source_sha256": "${YTDLP_SOURCE_SHA256}"
    }
  }
}
EOF

echo "Debian rootfs build PASS"
echo "Suite: $DEBIAN_SUITE / architecture: arm64"
echo "Archive: $ARCHIVE ($bytes bytes)"
echo "Uncompressed rootfs: $rootfs_bytes bytes"
echo "SHA-256: $sha256"
