# Security Policy

## Supported Versions

`snipcut` is actively maintained on the latest `0.2.x` release line.

## Threat Model & Local-First Guarantees

`snipcut` runs exclusively on the user's local machine and is designed never to expose user media or local filesystem access:

- **Loopback-Only Studio Server**: `create_server()` refuses non-loopback bind hosts (`127.0.0.1`, `localhost`, `::1` only). Binding to `0.0.0.0` or external interfaces raises `ValueError`.
- **Zero Telemetry & Zero Cloud Calls**: All silence detection, waveform generation, loudness normalization, subtitle retiming, and NLE exports execute locally using your system `ffmpeg` and `ffprobe`.
- **No Shell Execution**: Every subprocess call uses explicit argument arrays with `shell=False`, verified continuously by automated AST checks in `tests/test_snipcut.py`.
- **Strict Path & Identifier Validation**:
  - Static and export downloads enforce `Path.resolve().is_relative_to(...)` confinement inside their respective root directories.
  - Job and export IDs are strictly matched against 32-character hex UUID patterns (`^[a-f0-9]{32}$`).
  - Uploaded filenames are sanitized to safe basenames filtered by explicit extension allowlists (`.mp4`, `.mkv`, `.mov`, `.webm`, `.m4v`, `.mp3`, `.wav`, `.m4a`, `.aac`, `.flac`, `.ogg`, `.srt`, `.vtt`).

## Reporting a Vulnerability

If you discover a security issue (for example, path traversal, argument injection via filenames, or unintended network exposure), please open a private security advisory on GitHub or contact the maintainer with reproduction steps before disclosing publicly.
