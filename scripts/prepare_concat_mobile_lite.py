#!/usr/bin/env python3
"""Apply the pinned CS lightweight profile to a checked-out Concat source tree."""

from pathlib import Path
import shutil
import sys


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit(f"expected upstream anchor not found in {path}: {old!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: prepare_concat_mobile_lite.py <Concat checkout>")
    upstream = Path(sys.argv[1]).resolve()
    repo = Path(__file__).resolve().parents[1]
    speech = upstream / "src/crates/concat-speech"
    manifest = speech / "Cargo.toml"
    library = speech / "src/lib.rs"
    stub_source = repo / "native/concat-lite/transcribe_stub.rs"

    if not (upstream / ".git").exists():
        raise SystemExit("Concat checkout is not a Git repository")
    if not stub_source.is_file():
        raise SystemExit(f"CS transcription stub missing: {stub_source}")

    replace_once(
        manifest,
        'whisper-rs = { version = "0.16", features = ["raw-api"] }',
        'whisper-rs = { version = "0.16", features = ["raw-api"], optional = true }',
    )
    replace_once(
        manifest,
        "[features]\n",
        '[features]\n# CS mobile keeps local transcription out of the native editor payload.\ntranscribe = ["dep:whisper-rs"]\n',
    )
    replace_once(
        library,
        "pub mod transcribe;\n",
        '#[cfg(feature = "transcribe")]\npub mod transcribe;\n'
        '#[cfg(not(feature = "transcribe"))]\n'
        '#[path = "transcribe_stub.rs"]\n'
        'pub mod transcribe;\n',
    )

    destination = speech / "src/transcribe_stub.rs"
    shutil.copyfile(stub_source, destination)

    checks = {
        "optional whisper dependency": 'optional = true' in manifest.read_text(encoding="utf-8"),
        "transcribe feature gate": 'transcribe = ["dep:whisper-rs"]' in manifest.read_text(encoding="utf-8"),
        "stub module selected": 'path = "transcribe_stub.rs"' in library.read_text(encoding="utf-8"),
        "stub file copied": destination.is_file(),
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise SystemExit("lightweight profile verification failed: " + ", ".join(failed))
    print("CS lightweight Concat profile applied: local Whisper transcription disabled; API-compatible backend fallback stub installed.")


if __name__ == "__main__":
    main()
