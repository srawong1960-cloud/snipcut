# Project Notes & Engineering Standards

`snipcut` is currently a personal, solo-maintained project and is not accepting external pull requests or paid commissions. The source code is MIT-licensed, so you are welcome to fork and customize it for your own workflow.

`snipcut` stays fast, auditable, and effortless to install by following a few core engineering principles.

## Core Principles

1. **Zero Python Runtime Dependencies**: Keep `pyproject.toml` `dependencies = []`. Everything in `src/snipcut/` uses Python 3.10+ standard library plus external `ffmpeg` / `ffprobe`.
2. **100% Offline Frontend**: Do not introduce external CDN scripts, external web fonts, analytics, or build steps in `src/snipcut/static/`. Plain semantic HTML, CSS, and vanilla JS keep the studio instant and offline-safe.
3. **Strict Security Hygiene**: Never use `shell=True` in subprocess calls, always validate UUIDs and confine file paths, and keep the HTTP server strictly loopback-only.
4. **Test with Real Synthetic Media**: Tests in `tests/test_snipcut.py` generate short synthetic clips using FFmpeg's `lavfi` sources so contributors can verify the full pipeline offline in seconds.

## Development Setup

```bash
git clone https://github.com/<owner>/snipcut.git
cd snipcut
pip install -e . --no-build-isolation --no-deps
snipcut doctor
python -m unittest discover -s tests -v
```

## Running the Local Studio During UI Work

```bash
snipcut serve --port 8787
```

Static assets are served with `Cache-Control: no-cache`, so refreshing the browser loads your HTML/CSS/JS edits immediately without restarting the server.

## Pull Request Checklist

- All existing and new `unittest` cases pass locally (`python -m unittest discover -s tests -v`).
- No `shell=True` calls in `src/snipcut/`.
- Zero new third-party runtime dependencies.
- Mobile (`375px`) and desktop layouts verified with zero horizontal overflow when touching UI files.
