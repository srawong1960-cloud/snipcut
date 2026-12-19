# snipcut

[![PyPI](https://img.shields.io/pypi/v/snipcut.svg)](https://pypi.org/project/snipcut/)
[![Live Demo](https://img.shields.io/badge/Website-Live%20Demo-DFB045.svg)](https://srawong1960-cloud.github.io/snipcut/)
[![CI](https://github.com/srawong1960-cloud/snipcut/actions/workflows/ci.yml/badge.svg)](https://github.com/srawong1960-cloud/snipcut/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-58B395.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-5B9EC9.svg)](pyproject.toml)

100% local-first Video and Audio Smart Cutter, Loudness Normalizer, Subtitle Retimer/Burn-In, and NLE Timeline Studio powered by FFmpeg and zero Python runtime dependencies.

![snipcut v0.5 Local Studio](docs/assets/studio-preview.png)

Drop a talking-head video, podcast, or screen recording into the tactile cartoon Web Studio (or run the CLI) to automatically detect and cut dead air, preview the tightened edit with auto-skip, flip individual keep/cut clips manually, normalize audio to -14 LUFS, reframe to 9:16 or 1:1, burn in subtitles, or export non-destructive FCPXML/EDL timelines for DaVinci Resolve, Premiere Pro, Final Cut Pro, and CapCut.

## Why snipcut?

| Capability | snipcut (MIT, Local-First) | Typical Paid Subscription Apps |
| --- | --- | --- |
| Pricing & Watermarks | Free, MIT-licensed, zero watermarks | Monthly/annual subscription or watermarked exports |
| Privacy & Uploads | 100% local (`127.0.0.1` loopback), zero cloud calls | Cloud upload or account telemetry required |
| Silence Removal & 4x Speed-Up | Built-in with magnetic snap, Razor split (`C`), zoom | Often gated behind paid tiers |
| Styled Captions & Retiming | Live editor, 5 burn-in styles, optional local Whisper | Per-minute caption credits |
| Audio Polish & Loudness | Pure FFmpeg Voice Polish + `-14 LUFS` lock | Separate add-on or subscription |
| NLE Interoperability | `FCPXML`, `EDL`, Kdenlive `.mlt`, OpenTimelineIO `.otio` | Often limited to MP4 or higher plans |
| Python Dependencies | Zero (`dependencies = []`, stdlib only) | Heavy installers or proprietary binaries |

## Features

- **Creator Presets (1-Click)**: 6 built-in profiles (`YouTube Tight`, `Podcast Natural`, `Shorts 9:16`, `Lecture Clean`, `Gaming Highlights`, `ASMR / Ambient`) available in both the Web Studio and CLI (`--preset`).
- **Smart Silence Removal + Manual Override**: Detects dead air with FFmpeg `silencedetect`, displays keep/cut spans on a tactile waveform timeline, and lets you click any individual clip chip to rescue or snip it before rendering.
- **Auto-Skip Silence Preview & Keyboard Shortcuts**: Audition your tightened cut live before exporting (`Space` play/pause, `Left`/`Right` seek +/-2s, `S` toggle auto-skip).
- **Real-Time Render Progress**: Streams live FFmpeg `-progress` completion (`0% - 100%`) while rendering `MP4`, `MP3`, or `WAV`.
- **Non-Destructive NLE Timeline Exports (`.fcpxml`, `.edl`)**: Import jump cuts straight into DaVinci Resolve, Premiere Pro, Final Cut Pro, or CapCut without re-encoding.
- **Batch CLI Mode**: Process an entire folder of recordings in one command with cumulative time-saved reporting.
- **Broadcast & Audio Polish**:
  - **Studio Voice Polish (`--voice-polish`)**: Pure FFmpeg `highpass=f=80`, `afftdn=nf=-25`, and `acompressor` speech cleanup.
  - **Loudness Lock (`--loudnorm`)**: `-14 LUFS` EBU R128 normalization locked to source sample rate (`44.1/48 kHz`) with `9ms` cut micro-fades to eliminate clicks.
  - **Silence Pacing Mode (`--cut-mode`)**: Choose `remove` or `fast_forward` (4x silence speed-up with retimed subtitles).
  - **All Standard Aspect Ratios (`--aspect`)**: `Original`, `16:9`, `9:16`, `4:5`, and `1:1` reframing (Blur Fit & Center Crop).
  - **Subtitles & Multi-Track**: Attach `.srt`/`.vtt` or use optional local `whisper-cli` / FFmpeg `whisper` filter (`--auto-subtitle`), plus per-track or mixed multi-track audio selection (`--audio-track`).
- **Creator Outputs (`MP4`, `MP3`, `WAV`, `FCPXML`, `EDL`, `SRT`, `Chapters`, `Manifest`)**: Export jump cuts straight to DaVinci Resolve / Premiere Pro or copy-ready YouTube Chapters (`00:00 ...`) and JSON manifests.
- **Interactive NLE Timeline**: Magnetic Playhead Aim-Assist (`M` / `Shift`), **Razor Split at Playhead (`C`)**, **Timeline Zoom (`1x`–`6x`)**, **Live 16-bar Audio VU Meter**, Undo/Redo (`Ctrl+Z`/`Ctrl+Y`), and individual clip Keep/Cut toggles.
- **Interactive Subtitle Studio & Styled Burn-In**: Edit caption text inline, click timestamps to seek, add cues at playhead, preview captions live on the video player in **5 Pro Styles** (`Classic`, `Viral Pop`, `Cinema Box`, `Karaoke`, `Lower Third`), and burn them cleanly into MP4 exports.
- **Instant Local Demo, Web Batch Queue & Project Save/Load**: Launch a 1-click FFmpeg-synthesized local demo clip with sample captions, queue multiple clips in the Web Studio, save/restore `.snipcut.json` projects, switch UI language offline (`EN / TH`), or export a 1-click **Creator Pack (`.zip`)** containing MP4 + FCPXML + EDL + Kdenlive MLT + OpenTimelineIO + Retimed SRT + YouTube Chapters + Manifest.
- **Zero Python Dependencies & 100% Offline Eye-Comfy UI**: Pure Python 3.10+ standard library + your system `ffmpeg`/`ffprobe`, Warm Oatmeal Light / Slate Dark theme, Web Audio API mechanical switch SFX, and zero cloud calls or watermarks.

## Presets

| Preset ID | Label | Noise (dB) | Min Silence | Padding | -14 LUFS | Aspect |
| --- | --- | --- | --- | --- | --- | --- |
| `youtube` | YouTube Tight | -30.0 dB | 0.38 s | 0.10 s | Yes | `original` |
| `podcast` | Podcast Natural | -34.0 dB | 0.65 s | 0.18 s | Yes | `original` |
| `shorts` | Shorts 9:16 | -28.0 dB | 0.30 s | 0.08 s | Yes | `9:16-blur` |
| `lecture` | Lecture Clean | -32.0 dB | 0.55 s | 0.14 s | No | `original` |
| `gaming` | Gaming Highlights | -26.0 dB | 0.28 s | 0.06 s | Yes | `original` |
| `asmr` | ASMR / Ambient | -42.0 dB | 0.90 s | 0.25 s | No | `original` |

## Requirements

- Python 3.10 or newer
- `ffmpeg` and `ffprobe` available on `PATH`

## Quick Start

Install from PyPI:

```bash
pip install snipcut
```

Development / from source:

```bash
pip install -e . --no-deps
```

Verify FFmpeg availability:

```bash
snipcut doctor
```

Launch the Local Web Studio (binds strictly to `127.0.0.1`):

```bash
snipcut serve
```

## CLI Usage

Analyze silence with a preset and print cut statistics:

```bash
snipcut analyze talk.mp4 --preset youtube
```

Render a tightened MP4 with the `shorts` preset (or explicit flags) and burned-in subtitles:

```bash
snipcut cut talk.mp4 -o talk_shorts.mp4 --preset shorts --subtitles captions.srt
```

Batch-process a folder of raw clips:

```bash
snipcut batch ./raw_clips -o ./cleaned --preset podcast --format mp4
```

Export a DaVinci Resolve / Final Cut Pro XML, Premiere EDL, Kdenlive MLT, or OpenTimelineIO timeline:

```bash
snipcut timeline talk.mp4 -o talk_cuts.fcpxml --format fcpxml
snipcut timeline talk.mp4 -o talk_cuts.edl --format edl
snipcut timeline talk.mp4 -o talk_cuts.mlt --format mlt
snipcut timeline talk.mp4 -o talk_cuts.otio --format otio
```

## Web Studio Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Space` | Play / Pause media preview |
| `C` | Razor Split clip at the yellow playhead |
| `M` | Toggle Magnetic Playhead Snap (hold `Shift` to bypass while dragging) |
| `ArrowLeft` / `ArrowRight` | Seek backward / forward 2 seconds |
| `S` | Toggle Live Jump-Cut / 4x Preview |
| `Ctrl+Z` / `Ctrl+Y` | Undo / Redo manual segment keep/cut edits |

## Architecture Overview

```text
src/snipcut/
  presets.py     Named creator presets (YouTube, Podcast, Shorts, Lecture)
  media.py       FFprobe metadata, PCM waveform, silencedetect, segment merge/rebuild
  subtitles.py   SRT/VTT parser, kept-segment retimer, SRT formatter
  exporters.py   FFmpeg render (with -progress stream), FCPXML v1.9, CMX 3600 EDL
  server.py      Loopback-only HTTP server, Range streaming, async export worker
  cli.py         doctor, serve, analyze, cut, timeline, batch commands
  static/        100% offline thick-outline cartoon Web Studio (HTML/CSS/JS)
```

## Contributing / Good First Contributions

Contributions of all sizes are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) and our issue templates to get started. Great first pull requests include:

- **Creator Presets**: Add workflow profiles in `src/snipcut/presets.py` (gaming highlights, coding tutorials, interviews, ASMR, Reels).
- **Caption Styles**: Propose new ASS/CSS caption themes in `src/snipcut/subtitles.py` (`CAPTION_STYLES`) and `src/snipcut/static/styles.css`.
- **NLE Exporters**: Add timeline exports such as Kdenlive (`.mlt`), Shotcut, or OpenTimelineIO (`.otio`).
- **Localization & Accessibility**: Translate Studio UI labels or improve keyboard/screen-reader workflows.

## Local-First Privacy and Security

See [SECURITY.md](SECURITY.md) for the full threat model. In brief:

- **Loopback Only**: The HTTP studio server enforces loopback binding (`127.0.0.1` / `localhost` / `::1`) and refuses non-loopback hosts.
- **Zero Telemetry or Cloud Uploads**: All media probing, waveform extraction, silence detection, and rendering run locally via FFmpeg.
- **Command & Path Hardening**: Subprocess calls always pass explicit argument arrays with `shell=False`. Upload filenames are sanitized to basenames against an extension allowlist, job IDs are validated as 32-char hex UUIDs, and static/download paths are confinement-checked inside their root directories.
