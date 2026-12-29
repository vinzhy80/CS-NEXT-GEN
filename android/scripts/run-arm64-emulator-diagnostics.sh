#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ARTIFACT_DIR="${ARTIFACT_DIR:-$ROOT_DIR/artifacts/android-arm64-emulator}"
ADB_BIN="${ADB:-adb}"
mkdir -p "$ARTIFACT_DIR"

capture_logcat() {
  local exit_code=$?
  trap - EXIT
  set +e
  "$ADB_BIN" logcat -d -v threadtime > "$ARTIFACT_DIR/android-arm64-emulator-logcat.txt" 2>&1
  printf 'exit_code=%s\n' "$exit_code" > "$ARTIFACT_DIR/runner-exit.txt"
  exit "$exit_code"
}
trap capture_logcat EXIT

command -v "$ADB_BIN" >/dev/null 2>&1 || {
  echo "ERROR: adb tidak ditemukan." >&2
  exit 2
}
"$ADB_BIN" wait-for-device
DEVICE_ABI="$("$ADB_BIN" shell getprop ro.product.cpu.abi | tr -d '\r')"
DEVICE_ABI_LIST="$("$ADB_BIN" shell getprop ro.product.cpu.abilist | tr -d '\r')"
DEVICE_SDK="$("$ADB_BIN" shell getprop ro.build.version.sdk | tr -d '\r')"
DEVICE_QEMU="$("$ADB_BIN" shell getprop ro.kernel.qemu | tr -d '\r')"
printf 'abi=%s\nabi_list=%s\napi_level=%s\nemulator_property=%s\n' \
  "$DEVICE_ABI" "$DEVICE_ABI_LIST" "$DEVICE_SDK" "$DEVICE_QEMU" \
  > "$ARTIFACT_DIR/device-summary.txt"

[[ "$DEVICE_ABI" == "arm64-v8a" ]] || {
  echo "ERROR: Android guest ABI is not arm64-v8a (got $DEVICE_ABI)." >&2
  exit 2
}
[[ "$DEVICE_SDK" =~ ^[0-9]+$ ]] || {
  echo "ERROR: Android API level is invalid (got $DEVICE_SDK)." >&2
  exit 2
}
(( DEVICE_SDK >= 29 )) || {
  echo "ERROR: MediaStore acceptance requires API 29+ (got $DEVICE_SDK)." >&2
  exit 2
}

"$ADB_BIN" logcat -c
cd "$ROOT_DIR/android"
COOKIE_ARGUMENTS=()
if [[ -n "${YOUTUBE_COOKIES_BASE64:-}" ]]; then
  if (( ${#YOUTUBE_COOKIES_BASE64} > 65536 )); then
    echo "ERROR: YOUTUBE_COOKIES_BASE64 exceeds the supported transport limit." >&2
    exit 2
  fi
  COOKIE_ARGUMENTS+=("-Pandroid.testInstrumentationRunnerArguments.YOUTUBE_COOKIES_BASE64=$YOUTUBE_COOKIES_BASE64")
  echo "Optional app-private YouTube cookie input supplied to instrumentation (value withheld)."
fi

./gradlew --no-daemon --stacktrace \
  -Pandroid.testInstrumentationRunnerArguments.EXPECTED_TERMUX_ARCH=aarch64 \
  -Pandroid.testInstrumentationRunnerArguments.class=com.contentstudio.app.runtime.DeviceAcceptanceTest \
  :app:connectedDebugAndroidTest

./gradlew --no-daemon --stacktrace \
  -Pandroid.testInstrumentationRunnerArguments.EXPECTED_TERMUX_ARCH=aarch64 \
  -Pandroid.testInstrumentationRunnerArguments.class=com.contentstudio.app.runtime.MediaAcquisitionAcceptanceTest \
  "${COOKIE_ARGUMENTS[@]}" \
  :app:connectedDebugAndroidTest
