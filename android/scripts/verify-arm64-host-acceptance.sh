#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ARTIFACT_DIR="$ROOT_DIR/artifacts/android-arm64-host"
BOOTSTRAP="$ROOT_DIR/android/app/src/main/assets/bootstrap-aarch64.zip"
mkdir -p "$ARTIFACT_DIR"

HOST_ARCH="$(uname -m)"
if [[ "$HOST_ARCH" != "aarch64" && "$HOST_ARCH" != "arm64" ]]; then
  echo "ERROR: This lane requires a native ARM64 Linux host; detected $HOST_ARCH." >&2
  exit 1
fi

printf 'host_arch=%s\n' "$HOST_ARCH" | tee "$ARTIFACT_DIR/host-summary.txt"
bash "$ROOT_DIR/android/scripts/download-bootstrap.sh" aarch64
test -s "$BOOTSTRAP"

python3 - "$BOOTSTRAP" "$ARTIFACT_DIR/bootstrap-elf-summary.txt" <<'PY'
import pathlib
import sys
import zipfile

archive = pathlib.Path(sys.argv[1])
summary = pathlib.Path(sys.argv[2])
elf_count = 0
bad = []
samples = []

with zipfile.ZipFile(archive) as bundle:
    for item in bundle.infolist():
        if item.is_dir():
            continue
        with bundle.open(item) as stream:
            header = stream.read(20)
        if len(header) < 20 or header[:4] != b"\x7fELF":
            continue
        elf_count += 1
        byte_order = "little" if header[5] == 1 else "big"
        machine = int.from_bytes(header[18:20], byte_order)
        if machine != 183:  # EM_AARCH64
            bad.append((item.filename, machine))
        elif len(samples) < 8:
            samples.append(item.filename)

if elf_count == 0:
    raise SystemExit("Pinned aarch64 bootstrap contains no ELF payloads.")
if bad:
    raise SystemExit("Bootstrap contains non-AArch64 ELF payloads: " + repr(bad[:20]))

summary.write_text(
    f"elf_files={elf_count}\nelf_machine=EM_AARCH64(183)\n"
    + "sample_files=" + ",".join(samples) + "\n",
    encoding="utf-8",
)
print(summary.read_text(encoding="utf-8"), end="")
PY
