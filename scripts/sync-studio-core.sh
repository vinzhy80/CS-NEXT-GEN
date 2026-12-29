#!/bin/sh
set -eu
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ASSETS_DIR="$PROJECT_ROOT/android/app/src/main/assets"
DEST_CORE="$ASSETS_DIR/studio-core"
mkdir -p "$ASSETS_DIR" "$DEST_CORE"
rm -rf "$DEST_CORE"
mkdir -p "$DEST_CORE/engine" "$DEST_CORE/scripts"
cp -f "$PROJECT_ROOT/AGENTS.md" "$DEST_CORE/AGENTS.md"
cp -R "$PROJECT_ROOT/engine/." "$DEST_CORE/engine/"
if [ -f "$PROJECT_ROOT/scripts/diagnose_ytdlp_runtime.py" ]; then
  cp -f "$PROJECT_ROOT/scripts/diagnose_ytdlp_runtime.py" "$DEST_CORE/scripts/"
fi
find "$DEST_CORE" -type d -name "__pycache__" -prune -exec rm -rf {} +
find "$DEST_CORE" -type f \( -name "*.pyc" -o -name "*.tmp" -o -name "*.log" \) -delete
python3 - "$DEST_CORE" "$ASSETS_DIR/studio-core.zip" <<'PY'
import os, sys, zipfile
base, output = sys.argv[1:]
excluded = (".git", "__pycache__", ".pytest_cache")
count = 0
with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
    for root, dirs, files in os.walk(base):
        dirs[:] = [name for name in dirs if name not in excluded]
        for name in files:
            if name.endswith((".pyc", ".tmp", ".log")) or name.startswith("."):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, base).replace("\\", "/")
            archive.write(full, rel)
            count += 1
if count < 10:
    raise SystemExit(f"Refusing to package incomplete engine: only {count} files")
print(f"studio-core.zip ready: {count} files")
PY
rm -rf "$DEST_CORE"
