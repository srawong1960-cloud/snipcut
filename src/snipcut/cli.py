"""Command-line interface for snipcut."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
import webbrowser

from . import __version__
from .exporters import (
    VALID_ASPECTS,
    VALID_CUT_MODES,
    export_chapters,
    export_edl,
    export_fcpxml,
    export_manifest,
    export_mlt,
    export_otio,
    render_cut,
)
from .media import analyze_media, check_ffmpeg, timeline_segments
from .presets import PRESETS, get_preset
from .server import ALLOWED_MEDIA_EXTS, create_server
from .subtitles import parse_subtitles, retime_subtitles, transcribe_media


_DEFAULT_NOISE_DB = -30.0
_DEFAULT_MIN_SILENCE = 0.45
_DEFAULT_PAD_SEC = 0.12
_DEFAULT_MIN_SPEECH = 0.15


def _format_duration(seconds: float) -> str:
    mins, secs = divmod(max(0.0, seconds), 60.0)
    hours, mins = divmod(int(mins), 60)
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:05.2f}"
    return f"{mins:02d}:{secs:05.2f}"


def _resolve_params(args: argparse.Namespace) -> dict:
    preset = get_preset(args.preset) if getattr(args, "preset", None) else None
    noise_db = (
        args.noise
        if getattr(args, "noise", None) is not None
        else (preset.noise_db if preset else _DEFAULT_NOISE_DB)
    )
    min_silence = (
        args.min_silence
        if getattr(args, "min_silence", None) is not None
        else (preset.min_silence if preset else _DEFAULT_MIN_SILENCE)
    )
    pad_sec = (
        args.pad
        if getattr(args, "pad", None) is not None
        else (preset.pad_sec if preset else _DEFAULT_PAD_SEC)
    )
    min_speech = (
        args.min_speech
        if getattr(args, "min_speech", None) is not None
        else (preset.min_speech if preset else _DEFAULT_MIN_SPEECH)
    )
    loudnorm_arg = getattr(args, "loudnorm", None)
    loudnorm = (
        bool(loudnorm_arg)
        if loudnorm_arg is not None
        else (preset.loudness_norm if preset else False)
    )
    voice_polish_arg = getattr(args, "voice_polish", None)
    voice_polish = (
        bool(voice_polish_arg)
        if voice_polish_arg is not None
        else (preset.voice_polish if preset else False)
    )
    cut_mode_arg = getattr(args, "cut_mode", None)
    cut_mode = (
        cut_mode_arg
        if cut_mode_arg is not None
        else (preset.cut_mode if preset else "remove")
    )
    aspect_arg = getattr(args, "aspect", None)
    aspect = (
        aspect_arg
        if aspect_arg is not None
        else (preset.aspect_ratio if preset else "original")
    )
    audio_track = getattr(args, "audio_track", "0") or "0"
    return {
        "noise_db": noise_db,
        "min_silence": min_silence,
        "pad_sec": pad_sec,
        "min_speech": min_speech,
        "loudnorm": loudnorm,
        "voice_polish": voice_polish,
        "cut_mode": cut_mode,
        "aspect": aspect,
        "audio_track": str(audio_track),
    }


def _cmd_doctor(_: argparse.Namespace) -> int:
    ff = check_ffmpeg()
    print(f"snipcut {__version__}")
    print(f"python:  {sys.version.split()[0]}")
    for tool in ("ffmpeg", "ffprobe"):
        info = ff[tool]
        mark = "OK" if info["available"] else "MISSING"
        detail = info["version"] or "not found on PATH"
        print(f"{tool:8s} [{mark}] {detail}")
    whisper = ff.get("whisper") or {}
    w_mark = "OK" if whisper.get("available") else "OPTIONAL"
    w_detail = (
        whisper.get("cli_path")
        or ("ffmpeg native whisper filter" if whisper.get("ffmpeg_whisper") else "not detected (optional for auto-subtitle)")
    )
    print(f"{'whisper':8s} [{w_mark}] {w_detail}")
    return 0 if ff["ready"] else 1


def _cmd_serve(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve() if args.work_dir else None
    server = create_server(host="127.0.0.1", port=args.port, work_dir=work_dir)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"snipcut studio running at {url}")
    print("Press Ctrl+C to stop.")
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down snipcut studio.")
    finally:
        server.server_close()
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    params = _resolve_params(args)
    info, analysis, _ = analyze_media(
        input_path,
        noise_db=params["noise_db"],
        min_silence=params["min_silence"],
        pad_sec=params["pad_sec"],
        min_speech=params["min_speech"],
        audio_track=params["audio_track"],
    )
    if args.json:
        print(
            json.dumps(
                {"media": info.to_dict(), "analysis": analysis.to_dict()},
                indent=2,
            )
        )
        return 0

    print(f"File:     {info.filename}")
    print(f"Original: {_format_duration(analysis.duration)}")
    print(f"Kept:     {_format_duration(analysis.kept_duration)} ({len(analysis.keep_segments)} clips)")
    print(
        f"Removed:  {_format_duration(analysis.removed_duration)} "
        f"({analysis.saved_percent:.1f}% saved, {len(analysis.cut_segments)} silence spans)"
    )
    return 0


def _cmd_cut(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    output_path = Path(args.output)
    ext = output_path.suffix.lower().lstrip(".")
    out_fmt = ext if ext in {"mp4", "mp3", "wav"} else "mp4"
    params = _resolve_params(args)

    info, analysis, _ = analyze_media(
        input_path,
        noise_db=params["noise_db"],
        min_silence=params["min_silence"],
        pad_sec=params["pad_sec"],
        min_speech=params["min_speech"],
        audio_track=params["audio_track"],
    )

    all_segs = timeline_segments(analysis)
    retimed_cues = None
    if args.subtitles:
        sub_path = Path(args.subtitles)
        raw = sub_path.read_text(encoding="utf-8", errors="replace")
        cues = parse_subtitles(raw)
        retimed_cues = retime_subtitles(
            cues,
            analysis.keep_segments,
            cut_mode=params["cut_mode"],
            all_segments=all_segs,
        )
    elif getattr(args, "auto_subtitle", False):
        with tempfile.TemporaryDirectory(prefix="snipcut_sub_") as tmp_dir:
            cues = transcribe_media(input_path, Path(tmp_dir))
            retimed_cues = retime_subtitles(
                cues,
                analysis.keep_segments,
                cut_mode=params["cut_mode"],
                all_segments=all_segs,
            )

    rendered = render_cut(
        input_path,
        output_path,
        info,
        analysis.keep_segments,
        output_format=out_fmt,
        loudness_norm=params["loudnorm"],
        voice_polish=params["voice_polish"],
        aspect_ratio=params["aspect"],
        cut_mode=params["cut_mode"],
        audio_track=params["audio_track"],
        all_segments=all_segs,
        subtitle_cues=retimed_cues,
    )
    print(
        f"Exported {rendered.name} "
        f"({_format_duration(analysis.duration)} -> {_format_duration(analysis.kept_duration)}, "
        f"mode={params['cut_mode']}, saved {analysis.saved_percent:.1f}%)"
    )
    return 0


def _cmd_timeline(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    output_path = Path(args.output)
    fmt = args.format
    if not fmt:
        ext = output_path.suffix.lower().lstrip(".")
        ext_map = {
            "fcpxml": "fcpxml",
            "edl": "edl",
            "mlt": "mlt",
            "otio": "otio",
            "txt": "chapters",
            "json": "manifest",
        }
        fmt = ext_map.get(ext, "fcpxml")
    params = _resolve_params(args)

    info, analysis, _ = analyze_media(
        input_path,
        noise_db=params["noise_db"],
        min_silence=params["min_silence"],
        pad_sec=params["pad_sec"],
        min_speech=params["min_speech"],
        audio_track=params["audio_track"],
    )
    all_segs = timeline_segments(analysis)
    if fmt == "fcpxml":
        out = export_fcpxml(input_path, output_path, info, analysis.keep_segments)
    elif fmt == "edl":
        out = export_edl(input_path, output_path, info, analysis.keep_segments)
    elif fmt == "mlt":
        out = export_mlt(input_path, output_path, info, analysis.keep_segments)
    elif fmt == "otio":
        out = export_otio(input_path, output_path, info, analysis.keep_segments)
    elif fmt == "chapters":
        out = export_chapters(
            output_path,
            info,
            analysis.keep_segments,
            cut_mode=params["cut_mode"],
            all_segments=all_segs,
        )
    else:
        out = export_manifest(
            output_path,
            info,
            analysis,
            cut_mode=params["cut_mode"],
            voice_polish=params["voice_polish"],
            loudness_norm=params["loudnorm"],
            aspect_ratio=params["aspect"],
        )

    print(
        f"Exported {out.name} ({fmt.upper()}, {len(analysis.keep_segments)} clips, "
        f"saved {analysis.saved_percent:.1f}%)"
    )
    return 0


def _collect_batch_inputs(raw_inputs: list[str]) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for item in raw_inputs:
        candidate = Path(item)
        if candidate.is_dir():
            for child in sorted(candidate.iterdir()):
                if child.is_file() and child.suffix.lower() in ALLOWED_MEDIA_EXTS:
                    resolved = child.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        files.append(resolved)
        elif candidate.is_file():
            if candidate.suffix.lower() in ALLOWED_MEDIA_EXTS:
                resolved = candidate.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    files.append(resolved)
    return files


def _cmd_batch(args: argparse.Namespace) -> int:
    files = _collect_batch_inputs(args.inputs)
    if not files:
        print("No supported media files found in batch inputs.", file=sys.stderr)
        return 1

    out_dir = Path(args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    params = _resolve_params(args)
    fmt = args.format.lower()

    total_orig = 0.0
    total_kept = 0.0
    processed = 0

    for idx, src in enumerate(files, start=1):
        info, analysis, _ = analyze_media(
            src,
            noise_db=params["noise_db"],
            min_silence=params["min_silence"],
            pad_sec=params["pad_sec"],
            min_speech=params["min_speech"],
            audio_track=params["audio_track"],
        )
        all_segs = timeline_segments(analysis)
        out_ext = "txt" if fmt == "chapters" else ("json" if fmt == "manifest" else fmt)
        out_path = out_dir / f"{src.stem}_snipcut.{out_ext}"
        if fmt == "fcpxml":
            export_fcpxml(src, out_path, info, analysis.keep_segments)
        elif fmt == "edl":
            export_edl(src, out_path, info, analysis.keep_segments)
        elif fmt == "mlt":
            export_mlt(src, out_path, info, analysis.keep_segments)
        elif fmt == "otio":
            export_otio(src, out_path, info, analysis.keep_segments)
        elif fmt == "chapters":
            export_chapters(
                out_path,
                info,
                analysis.keep_segments,
                cut_mode=params["cut_mode"],
                all_segments=all_segs,
            )
        elif fmt == "manifest":
            export_manifest(
                out_path,
                info,
                analysis,
                cut_mode=params["cut_mode"],
                voice_polish=params["voice_polish"],
                loudness_norm=params["loudnorm"],
                aspect_ratio=params["aspect"],
            )
        else:
            render_cut(
                src,
                out_path,
                info,
                analysis.keep_segments,
                output_format=fmt,
                loudness_norm=params["loudnorm"],
                voice_polish=params["voice_polish"],
                aspect_ratio=params["aspect"],
                cut_mode=params["cut_mode"],
                audio_track=params["audio_track"],
                all_segments=all_segs,
            )

        total_orig += analysis.duration
        total_kept += analysis.kept_duration
        processed += 1
        print(
            f"[{idx}/{len(files)}] {src.name} -> {out_path.name} "
            f"({_format_duration(analysis.duration)} -> {_format_duration(analysis.kept_duration)}, "
            f"saved {analysis.saved_percent:.1f}%)"
        )

    total_saved = max(0.0, total_orig - total_kept)
    saved_pct = (total_saved / total_orig * 100.0) if total_orig > 0.0 else 0.0
    print(
        f"Batch complete: {processed} files | "
        f"{_format_duration(total_orig)} -> {_format_duration(total_kept)} | "
        f"Total saved: {_format_duration(total_saved)} ({saved_pct:.1f}%)"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="snipcut",
        description="100% local-first Video & Audio Smart Cutter and NLE Timeline Studio.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Check Python, ffmpeg, ffprobe, and optional whisper.")
    p_doc.set_defaults(func=_cmd_doctor)

    p_srv = sub.add_parser("serve", help="Start the local-only Web Studio UI.")
    p_srv.add_argument("--port", type=int, default=8787, help="Loopback port (default: 8787).")
    p_srv.add_argument("--no-open", action="store_true", help="Do not launch browser automatically.")
    p_srv.add_argument("--work-dir", help="Optional directory for temporary job files.")
    p_srv.set_defaults(func=_cmd_serve)

    preset_choices = sorted(PRESETS.keys())

    def _add_silence_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--preset", choices=preset_choices, default=None, help="Creator preset profile.")
        p.add_argument("--noise", type=float, default=None, help="Silence threshold in dB (default: -30).")
        p.add_argument("--min-silence", type=float, default=None, help="Minimum silence span in seconds (default: 0.45).")
        p.add_argument("--pad", type=float, default=None, help="Padding kept around speech in seconds (default: 0.12).")
        p.add_argument("--min-speech", type=float, default=None, help="Minimum speech clip duration in seconds (default: 0.15).")
        p.add_argument("--audio-track", default="0", help="Audio track index (0, 1, ...) or 'mix' (default: 0).")

    p_ana = sub.add_parser("analyze", help="Detect silence and report cut savings.")
    p_ana.add_argument("input", help="Input media file path.")
    _add_silence_args(p_ana)
    p_ana.add_argument("--json", action="store_true", help="Output JSON.")
    p_ana.set_defaults(func=_cmd_analyze)

    p_cut = sub.add_parser("cut", help="Render a tightened MP4, MP3, or WAV file.")
    p_cut.add_argument("input", help="Input media file path.")
    p_cut.add_argument("-o", "--output", required=True, help="Output file path (.mp4, .mp3, .wav).")
    _add_silence_args(p_cut)
    p_cut.add_argument("--loudnorm", action="store_true", default=None, help="Normalize audio to -14 LUFS.")
    p_cut.add_argument("--voice-polish", action="store_true", default=None, help="Apply studio speech cleanup (highpass + afftdn + acompressor).")
    p_cut.add_argument(
        "--cut-mode",
        choices=sorted(VALID_CUT_MODES),
        default=None,
        help="Silence handling mode: remove or fast_forward (4x).",
    )
    p_cut.add_argument(
        "--aspect",
        choices=sorted(VALID_ASPECTS),
        default=None,
        help="Target aspect ratio for video outputs.",
    )
    p_cut.add_argument("--subtitles", help="Optional .srt or .vtt file to retime and burn in.")
    p_cut.add_argument("--auto-subtitle", action="store_true", help="Generate subtitles via local whisper-cli or FFmpeg whisper filter.")
    p_cut.set_defaults(func=_cmd_cut)

    p_tl = sub.add_parser("timeline", help="Export cut timeline as FCPXML, EDL, MLT, OTIO, Chapters, or Manifest.")
    p_tl.add_argument("input", help="Input media file path.")
    p_tl.add_argument("-o", "--output", required=True, help="Output timeline path (.fcpxml, .edl, .mlt, .otio, .txt, .json).")
    p_tl.add_argument("--format", choices=["fcpxml", "edl", "mlt", "otio", "chapters", "manifest"], help="Override output timeline format.")
    _add_silence_args(p_tl)
    p_tl.add_argument(
        "--cut-mode",
        choices=sorted(VALID_CUT_MODES),
        default=None,
        help="Silence handling mode: remove or fast_forward (4x).",
    )
    p_tl.set_defaults(func=_cmd_timeline)

    p_bat = sub.add_parser("batch", help="Process a folder or list of media files in one pass.")
    p_bat.add_argument("inputs", nargs="+", help="Input file(s) or directory path(s).")
    p_bat.add_argument("-o", "--output", required=True, help="Output directory path.")
    p_bat.add_argument(
        "--format",
        choices=["mp4", "mp3", "wav", "fcpxml", "edl", "mlt", "otio", "chapters", "manifest"],
        default="mp4",
        help="Output format for all processed clips (default: mp4).",
    )
    _add_silence_args(p_bat)
    p_bat.add_argument("--loudnorm", action="store_true", default=None, help="Normalize audio to -14 LUFS.")
    p_bat.add_argument("--voice-polish", action="store_true", default=None, help="Apply studio speech cleanup.")
    p_bat.add_argument(
        "--cut-mode",
        choices=sorted(VALID_CUT_MODES),
        default=None,
        help="Silence handling mode: remove or fast_forward (4x).",
    )
    p_bat.add_argument(
        "--aspect",
        choices=sorted(VALID_ASPECTS),
        default=None,
        help="Target aspect ratio for video outputs.",
    )
    p_bat.set_defaults(func=_cmd_batch)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
