#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ANDROID_DIR="$ROOT/android"
SDK_ROOT="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
BUILD_TOOLS="$SDK_ROOT/build-tools/34.0.0"
OUTPUT_DIR="${APK_OUTPUT_DIR:-$ROOT/dist}"
APK_NAME="ContentStudio-arm64-debug.apk"

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

GATE_FILE="$ROOT/docs/audit/PRODUCT_ACCEPTANCE_GATE.md"
[ -f "$GATE_FILE" ] || fail "Gerbang penerimaan produk tidak ditemukan: $GATE_FILE"
grep -Fxq 'status: ACCEPTED' "$GATE_FILE" || fail "Build APK ditahan: PRODUCT_ACCEPTANCE_GATE.md masih BLOCKED. Selesaikan dan buktikan seluruh kriteria produk sebelum packaging final."

for tool in java python3 curl sha256sum; do
  command -v "$tool" >/dev/null 2>&1 || fail "Perintah '$tool' belum terpasang."
done

JAVA_MAJOR="$(java -version 2>&1 | sed -n '1s/.*version "\([0-9]*\).*/\1/p')"
[ "$JAVA_MAJOR" = "17" ] || [ "$JAVA_MAJOR" = "21" ] || fail "Gunakan JDK 17 atau 21. Versi aktif: ${JAVA_MAJOR:-tidak diketahui}."

[ -n "$SDK_ROOT" ] || fail "Set ANDROID_HOME atau ANDROID_SDK_ROOT ke Android SDK lokal."
[ -x "$SDK_ROOT/cmdline-tools/latest/bin/sdkmanager" ] || fail "sdkmanager tidak ditemukan di $SDK_ROOT."
[ -d "$SDK_ROOT/platforms/android-34" ] || fail "Android SDK Platform 34 belum terpasang."
[ -d "$BUILD_TOOLS" ] || fail "Android Build Tools 34.0.0 belum terpasang."
[ -x "$BUILD_TOOLS/aapt" ] || fail "aapt tidak ditemukan di $BUILD_TOOLS."
[ -x "$BUILD_TOOLS/apksigner" ] || fail "apksigner tidak ditemukan di $BUILD_TOOLS."

export ANDROID_HOME="$SDK_ROOT"
export ANDROID_SDK_ROOT="$SDK_ROOT"

printf '\n[1/4] Memeriksa lisensi Android SDK...\n'
yes | "$SDK_ROOT/cmdline-tools/latest/bin/sdkmanager" --licenses >/dev/null 2>&1 || true

printf '\n[2/4] Mengunduh bootstrap Linux ARM64 dengan SHA-256 terpatok...\n'
bash "$ANDROID_DIR/scripts/download-bootstrap.sh" aarch64

printf '\n[3/4] Menyiapkan engine dan membangun APK ARM64...\n'
cd "$ANDROID_DIR"
chmod +x ./gradlew
./gradlew --no-daemon --stacktrace --console=plain :app:testDebugUnitTest :app:assembleDebug

APK_SOURCE="$ANDROID_DIR/app/build/outputs/apk/debug/app-debug.apk"
[ -s "$APK_SOURCE" ] || fail "Gradle selesai tanpa menghasilkan APK."

printf '\n[4/4] Memvalidasi paket, signature, dan runtime assets...\n'
BADGING="$("$BUILD_TOOLS/aapt" dump badging "$APK_SOURCE")"
if ! grep -Fq "package: name='com.contentstudio.app'" <<< "$BADGING"; then
  fail "Application ID APK bukan com.contentstudio.app."
fi
"$BUILD_TOOLS/apksigner" verify "$APK_SOURCE" >/dev/null || fail "Signature APK tidak valid."

python3 - "$APK_SOURCE" <<'PY'
import io
import sys
import zipfile

apk_path = sys.argv[1]
required_assets = (
    "assets/bootstrap-aarch64.zip",
    "assets/studio-core.zip",
    "assets/studio-bridge.js",
    "assets/pty-bridge.py",
    "assets/bionic-compat.js",
)
required_native = (
    "lib/arm64-v8a/libmikarun.so",
    "lib/arm64-v8a/libproot.so",
    "lib/arm64-v8a/libproot_loader.so",
)

def read_valid_zip(data: bytes, label: str) -> list[str]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            damaged = archive.testzip()
            if damaged is not None:
                raise SystemExit(f"{label} rusak pada entry: {damaged}")
            return archive.namelist()
    except zipfile.BadZipFile as exc:
        raise SystemExit(f"{label} bukan ZIP valid: {exc}") from exc

with zipfile.ZipFile(apk_path) as apk:
    damaged = apk.testzip()
    if damaged is not None:
        raise SystemExit(f"APK rusak pada entry: {damaged}")

    names = set(apk.namelist())
    missing = [item for item in required_assets if item not in names]
    if missing:
        raise SystemExit("APK kehilangan runtime assets: " + ", ".join(missing))

    missing_native = [item for item in required_native if item not in names]
    if missing_native:
        raise SystemExit("APK kehilangan native Mika sandbox components: " + ", ".join(missing_native))

    bootstrap_entries = read_valid_zip(
        apk.read("assets/bootstrap-aarch64.zip"), "Termux ARM64 bootstrap"
    )
    if not bootstrap_entries or not any(
        name.endswith("SYMLINKS.txt") for name in bootstrap_entries
    ):
        raise SystemExit("Termux bootstrap kosong atau kehilangan SYMLINKS.txt")

    core_entries = read_valid_zip(
        apk.read("assets/studio-core.zip"), "Content Studio core"
    )
    if "AGENTS.md" not in core_entries or not any(
        name.startswith("engine/") for name in core_entries
    ):
        raise SystemExit("Content Studio core tidak berisi AGENTS.md dan engine/")

print("APK ZIP, Termux bootstrap, studio-core, dan seluruh runtime assets valid.")
PY

mkdir -p "$OUTPUT_DIR"
install -m 644 "$APK_SOURCE" "$OUTPUT_DIR/$APK_NAME"
(
  cd "$OUTPUT_DIR"
  sha256sum "$APK_NAME" > "$APK_NAME.sha256"
)

printf '\nAPK siap: %s\n' "$OUTPUT_DIR/$APK_NAME"
printf 'SHA256: %s\n' "$(sha256sum "$OUTPUT_DIR/$APK_NAME" | awk '{print $1}')"
