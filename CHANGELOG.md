# Changelog

All notable changes to `snipcut` are documented in this file.

## [0.5.1] - 2026-12-26

### Changed
- **Documentation-Only Release (No Runtime Changes)**: Updated PyPI package description and README metadata to match the latest repository status clarifying that `snipcut` is a personal, solo-maintained open-source project (MIT License) not currently accepting external pull requests or paid commissions, while remaining open to use, fork, and bug reports via GitHub Issues.

## [0.5.0] - 2026-12-19

### Added
- **6 Creator Presets (closes #1)**: Added `Gaming Highlights` (`-26 dB`, `0.28s`, punchy cuts) and `ASMR / Ambient` (`-42 dB`, `0.90s`, gentle fades) presets across Web Studio and CLI (`--preset gaming`, `--preset asmr`).
- **5 Pro Caption Styles (closes #2)**: Added `Karaoke` (bold gold high-contrast style) and `Lower Third` (broadcast corner card) live preview overlays and FFmpeg ASS burn-in styles.
- **Kdenlive (`.mlt`) & OpenTimelineIO (`.otio`) Exporters (closes #3)**: Added stdlib-only `export_mlt()` and `export_otio()` exporters in CLI (`snipcut timeline --format mlt|otio`), Web Studio, and inside the 1-click Creator Pack (`.zip`).
- **Offline `EN / TH` UI Localization & Polish (closes #4)**: Added a 100% offline English/Thai language switcher (`localStorage` persisted) in the utility dock, fixed Light Mode `.file-meta-bar` / `.file-name` contrast, and tightened mobile `375x812` utility dock wrapping.

## [0.4.0] - 2026-12-19

### Added
- **Instant Local Demo Clip & 3-Pillar Landing State**: Added 1-click FFmpeg-synthesized demo clip generation (`POST /api/demo`) with sample speech spans, silence gaps, and captions so users can test the full NLE studio without preparing media files.
- **Web Batch Queue & Project Save/Load**: Added multi-file upload queueing (`GET /api/jobs`, `GET /api/jobs/<id>`) with clip switching and removal chips, plus lightweight `.snipcut.json` project export/restore.
- **NLE Timeline Studio Upgrades**: Added Razor Split at playhead (`C`), Timeline Zoom (`1x` to `6x`) with horizontal scroll viewport, and a live 16-bar Audio VU meter with dB readout beneath the preview player.
- **Interactive Subtitle Studio & Styled Burn-In**: Added `GET/POST /api/jobs/<id>/subtitles`, inline caption editor tab (edit text, seek by timestamp, add cue at playhead), live video caption overlay, and 3 burned-in caption styles (`Classic`, `Viral Pop`, `Cinema Box`).
- **1-Click Creator Pack (`.zip`) Export Bundle**: Added `bundle` export format packaging the rendered `MP4`/`MP3`, `FCPXML`, `EDL`, retimed `.srt`, YouTube Chapters `.txt`, and `manifest.json` in a single archive.
- **OSS Launch & Contributor Infrastructure**: Added automated GitHub Release workflow (`.github/workflows/github-release.yml`), issue/PR templates, project URLs in `pyproject.toml`, studio preview screenshot, and contributor onboarding docs.

## [0.3.0] - 2026-12-16

### Added
- **Eye-Comfy Warm Oatmeal Light & Deep Slate Dark Studio UI**: Complete NLE Web Studio redesign with animated pixel-art background canvas, static top-right SFX/Theme utility dock (`localStorage` persisted), 55ms spring-rebound cartoon button physics, comic click bursts, and 100% offline Web Audio API mechanical switch synthesizer & completion chime.
- **Professional NLE Sound Timeline & 3-Column Segment Inspector**: Proportional waveform clip blocks with PCM amplitude bars, per-segment Peak/RMS dB telemetry, dynamic `THR dB` guide line, Timecode Ruler, Undo/Redo stack (`Ctrl+Z`/`Ctrl+Y`), `Keep All`, `Reset to Auto`, and click-to-toggle speech/silence cards.
- **Studio Voice Polish & Silence Speed-Up Mode**: Added `--voice-polish` (FFmpeg `highpass=f=80,afftdn=nf=-25,acompressor`), `--cut-mode fast_forward` (4x silence speed-up with synchronized subtitle retiming), audio micro-fades (`9ms`) at cut joins, and explicit sample-rate locking to prevent `loudnorm` upsampling.
- **Multi-Track Audio Selection & Optional Auto-Subtitles**: Probe and select/mix multiple audio streams, and generate subtitles via optional `whisper-cli` or FFmpeg 8.0+ native `whisper` filter (`POST /api/jobs/<job_id>/transcribe`, CLI `--auto-subtitle`).
- **YouTube Chapters, JSON Manifest, Export Cancel & Cleanup**: Added `chapters` (`.txt`) and `manifest` (`.json`) exporters, `POST /api/jobs/<job_id>/exports/<export_id>/cancel`, `DELETE /api/jobs/<job_id>`, startup stale folder cleanup, fast `-vn -sn -dn` analysis, frame-accurate FCPXML v1.9 snapping, IPv6 `::1` binding, and all 9 standard aspect ratios (`original`, `16:9`, `9:16`, `4:5`, `1:1`).

## [0.2.0] - 2026-12-16

### Added
- **Creator Workflow Presets (`snipcut.presets`)**: Added 1-click presets (`YouTube Tight`, `Podcast Natural`, `Shorts 9:16`, `Lecture Clean`) via `GET /api/presets` and CLI `--preset`.
- **Manual Segment Overrides**: Added `POST /api/jobs/<job_id>/segments` and clickable timeline chips in the Web Studio.
- **Live FFmpeg Progress Streaming**: Updated `render_cut()` to read `-progress pipe:1` (`out_time_us`) and report real-time progress.
- **Batch CLI Command**: Added `snipcut batch <inputs...> -o <out_dir>`.
- **Open-Source Infrastructure**: Added `.github/workflows/ci.yml`, `SECURITY.md`, and `CONTRIBUTING.md`.

## [0.1.0] - 2026-12-15

### Added
- Initial release of `snipcut` CLI (`doctor`, `serve`, `analyze`, `cut`, `timeline`) and loopback-only Web Studio (`127.0.0.1`).
