#!/usr/bin/env bash
set -euo pipefail

TERMUX_PACKAGES_DIR="${1:?Usage: package-proot-runtime.sh TERMUX_PACKAGES_DIR OUTPUT_DIR}"
OUTPUT_DIR="${2:?Usage: package-proot-runtime.sh TERMUX_PACKAGES_DIR OUTPUT_DIR}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TERMUX_PACKAGES_DIR="$(cd "$TERMUX_PACKAGES_DIR" && pwd)"
mkdir -p "$OUTPUT_DIR"
OUTPUT_DIR="$(cd "$OUTPUT_DIR" && pwd)"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

SOURCE_COMMIT="$(git -C "$TERMUX_PACKAGES_DIR" rev-parse HEAD)"
EXPECTED_TERMUX_PACKAGES_COMMIT="a5f0d8f4f72ce2941cb6888acafc8cf74f954542"
if [[ "$SOURCE_COMMIT" != "$EXPECTED_TERMUX_PACKAGES_COMMIT" ]]; then
  echo "Unexpected Termux package-builder revision: $SOURCE_COMMIT" >&2
  exit 2
fi

STAGE="$WORK_DIR/stage"
mkdir -p "$STAGE" "$OUTPUT_DIR/bin" "$OUTPUT_DIR/lib" "$OUTPUT_DIR/source"

declare -A PACKAGE_COUNTS=([proot]=0 [libtalloc]=0 [libandroid-shmem]=0)
while IFS= read -r -d '' deb; do
  package="$(dpkg-deb -f "$deb" Package)"
  case "$package" in
    proot|libtalloc|libandroid-shmem)
      PACKAGE_COUNTS["$package"]=$((PACKAGE_COUNTS["$package"] + 1))
      dpkg-deb -x "$deb" "$STAGE"
      ;;
  esac
done < <(find "$TERMUX_PACKAGES_DIR" -type f -name '*.deb' -print0)

for package in proot libtalloc libandroid-shmem; do
  if [[ "${PACKAGE_COUNTS[$package]}" -ne 1 ]]; then
    echo "Expected exactly one $package .deb; found ${PACKAGE_COUNTS[$package]}" >&2
    exit 3
  fi
done

PROOT_BIN="$(find "$STAGE" -type f -path '*/bin/proot' -print -quit)"
if [[ -z "$PROOT_BIN" ]]; then
  echo "The proot package did not contain bin/proot" >&2
  exit 4
fi
install -m 0755 "$PROOT_BIN" "$OUTPUT_DIR/bin/proot"

while IFS= read -r -d '' library; do
  cp -a "$library" "$OUTPUT_DIR/lib/"
done < <(find "$STAGE" \( -type f -o -type l \) \( -name 'libtalloc.so*' -o -name 'libandroid-shmem.so*' \) -print0)

compgen -G "$OUTPUT_DIR/lib/libtalloc.so*" >/dev/null || {
  echo "libtalloc runtime library is missing" >&2; exit 5;
}
compgen -G "$OUTPUT_DIR/lib/libandroid-shmem.so*" >/dev/null || {
  echo "libandroid-shmem runtime library is missing" >&2; exit 6;
}

command -v patchelf >/dev/null || {
  echo "patchelf is required to remove the Termux-only RUNPATH" >&2; exit 10;
}
patchelf --set-rpath '$ORIGIN/../lib' "$OUTPUT_DIR/bin/proot"
RUNPATH="$(patchelf --print-rpath "$OUTPUT_DIR/bin/proot")"
if [[ "$RUNPATH" != '$ORIGIN/../lib' ]]; then
  echo "Unexpected PRoot RUNPATH: $RUNPATH" >&2; exit 11;
fi

readelf -h "$OUTPUT_DIR/bin/proot" | grep -q 'AArch64'
readelf -l "$OUTPUT_DIR/bin/proot" | grep -q '/system/bin/linker64'
readelf -d "$OUTPUT_DIR/bin/proot" | grep -Fq 'Library runpath: [$ORIGIN/../lib]'
if readelf -d "$OUTPUT_DIR/bin/proot" | grep -Fq '/data/data/com.termux/files/usr/lib'; then
  echo "PRoot still contains a Termux-only library RUNPATH" >&2; exit 12;
fi

while IFS= read -r dependency; do
  case "$dependency" in
    libc.so|libdl.so|libm.so|liblog.so|libandroid.so|libz.so|libc++_shared.so|libgcc.so)
      ;;
    *)
      if [[ ! -e "$OUTPUT_DIR/lib/$dependency" ]]; then
        echo "Unbundled non-system dependency: $dependency" >&2
        exit 7
      fi
      ;;
  esac
done < <(readelf -d "$OUTPUT_DIR/bin/proot" | sed -n 's/.*Shared library: \[\([^]]*\)\].*/\1/p')

if strings "$OUTPUT_DIR/bin/proot" | grep -Fq '/data/data/com.termux/files/usr/libexec/proot'; then
  echo "The PRoot binary still contains the Termux-only unbundled-loader path" >&2
  exit 8
fi

download_verified() {
  local url="$1" destination="$2" expected_sha="$3"
  curl --fail --location --retry 3 --silent --show-error "$url" -o "$destination"
  echo "$expected_sha  $destination" | sha256sum --check --status || {
    echo "Checksum mismatch: $url" >&2; exit 9;
  }
}

download_verified \
  "https://github.com/termux/proot/archive/v5.1.107.106.zip" \
  "$OUTPUT_DIR/source/proot-v5.1.107.106.zip" \
  "e2c0731f03a8b8812217dd51a08e3cb88586ce96d461d1fd2789050509403cda"
download_verified \
  "https://www.samba.org/ftp/talloc/talloc-2.6.0.tar.gz" \
  "$OUTPUT_DIR/source/talloc-2.6.0.tar.gz" \
  "26e4cfaaf37ef924b453079fcc08ef5deb612caf6579b11fe29ebedd6f60d93d"
download_verified \
  "https://github.com/termux/libandroid-shmem/archive/refs/tags/v0.7.tar.gz" \
  "$OUTPUT_DIR/source/libandroid-shmem-v0.7.tar.gz" \
  "1e5ff8459bc0a8c229dd8a94b27d119987e09ef3414331c2b5ebfff20b98e867"

mkdir -p "$WORK_DIR/compliance/termux-packages"
cp "$TERMUX_PACKAGES_DIR/build-package.sh" "$WORK_DIR/compliance/termux-packages/"
cp "$TERMUX_PACKAGES_DIR/repo.json" "$WORK_DIR/compliance/termux-packages/"
cp -a "$TERMUX_PACKAGES_DIR/scripts" "$WORK_DIR/compliance/termux-packages/"
for package in proot libtalloc libandroid-shmem; do
  mkdir -p "$WORK_DIR/compliance/termux-packages/packages/$package"
  cp "$TERMUX_PACKAGES_DIR/packages/$package/build.sh" \
    "$WORK_DIR/compliance/termux-packages/packages/$package/"
done
cp "$SCRIPT_DIR/package-proot-runtime.sh" "$WORK_DIR/compliance/"

cat > "$WORK_DIR/compliance/SOURCE_COMPLIANCE.md" <<'EOF'
# Android ARM64 PRoot runtime source and licence bundle

This bundle accompanies the corresponding PRoot executable and shared
libraries. It includes the exact upstream source archives (checksum-pinned),
the Termux package recipes and the package-builder scripts used for the build.

Components:
- PRoot 5.1.107.106 — Termux PRoot fork; package metadata: GPL-2.0.
- talloc 2.6.0 — GPL-3.0.
- libandroid-shmem 0.7 — BSD 3-Clause.

The PRoot loader is embedded in the executable; the build does not depend on
Termux's app-private prefix or its separately installed loader path.
Third-party notices and licence texts remain in the included source archives.
This bundle is provided for source availability and reproducibility. It is
not a substitute for a separate distribution/licensing review before the
binary is shipped inside a production APK.
EOF

tar -czf "$OUTPUT_DIR/proot-android-source-compliance.tar.gz" \
  -C "$WORK_DIR/compliance" .
cat > "$OUTPUT_DIR/manifest.json" <<EOF
{
  "target": "android-arm64",
  "runtime": "PRoot",
  "proot_version": "5.1.107.106",
  "libtalloc_version": "2.6.0",
  "libandroid_shmem_version": "0.7",
  "termux_packages_commit": "$SOURCE_COMMIT",
  "loader": "embedded",
  "system_linker": "/system/bin/linker64",
  "runpath": "\$ORIGIN/../lib",
  "patchelf_version": "$(patchelf --version)",
  "termux_app_dependency": false,
  "runtime_libraries": [
    "libtalloc.so",
    "libandroid-shmem.so"
  ],
  "device_execution_verified": false,
  "production_accepted": false
}
EOF

sha256sum "$OUTPUT_DIR/bin/proot" "$OUTPUT_DIR/lib/"* \
  "$OUTPUT_DIR/source/"* "$OUTPUT_DIR/proot-android-source-compliance.tar.gz" \
  "$OUTPUT_DIR/manifest.json" > "$OUTPUT_DIR/SHA256SUMS"

echo "Android ARM64 PRoot package extraction and ELF checks PASS"
echo "Device execution and production acceptance remain separate gates."
