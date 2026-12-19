"""Media rendering and NLE/manifest exporters (MP4/MP3/WAV, FCPXML, EDL, Chapters, Manifest)."""

from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable
import xml.etree.ElementTree as ET

from .media import AnalysisResult, MediaInfo, Segment, merge_keep_segments, normalize_audio_track, timeline_segments
from .subtitles import CAPTION_STYLES, VALID_CAPTION_STYLES, SubtitleCue, format_srt


class ExportCancelledError(RuntimeError):
    """Raised when a running export subprocess is cancelled by the user."""


ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
}
VALID_ASPECTS = {
    "original",
    "16:9-blur",
    "16:9-crop",
    "9:16-blur",
    "9:16-crop",
    "4:5-blur",
    "4:5-crop",
    "1:1-blur",
    "1:1-crop",
}
VALID_RENDER_FORMATS = {"mp4", "mp3", "wav"}
VALID_CUT_MODES = {"remove", "fast_forward"}


def _require_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("Required tool 'ffmpeg' was not found on PATH.")
    return exe


def _build_aspect_filter(aspect_ratio: str, input_label: str, output_label: str) -> list[str]:
    if aspect_ratio == "original":
        return [
            f"[{input_label}]scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1[{output_label}]"
        ]
    if "-" not in aspect_ratio:
        raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")
    ratio_key, mode = aspect_ratio.rsplit("-", 1)
    if ratio_key not in ASPECT_DIMENSIONS or mode not in {"crop", "blur"}:
        raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")
    w, h = ASPECT_DIMENSIONS[ratio_key]
    if mode == "crop":
        return [
            f"[{input_label}]scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},setsar=1[{output_label}]"
        ]
    return [
        f"[{input_label}]split=2[fgsrc_{input_label}][bgsrc_{input_label}]",
        f"[bgsrc_{input_label}]scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},boxblur=20:5[bg_{input_label}]",
        f"[fgsrc_{input_label}]scale={w}:{h}:force_original_aspect_ratio=decrease[fg_{input_label}]",
        f"[bg_{input_label}][fg_{input_label}]overlay=(W-w)/2:(H-h)/2,"
        f"scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1[{output_label}]",
    ]


def _atempo_chain(speed: float) -> list[str]:
    """Build chained atempo filters within FFmpeg's [0.5, 2.0] per-stage bounds."""
    rem = max(0.5, float(speed))
    stages: list[str] = []
    while rem > 2.0:
        stages.append("atempo=2.0")
        rem /= 2.0
    while rem < 0.5:
        stages.append("atempo=0.5")
        rem /= 0.5
    if abs(rem - 1.0) > 1e-3:
        stages.append(f"atempo={rem:.4f}")
    return stages


def _resolve_render_timeline(
    keep_segments: list[Segment],
    *,
    cut_mode: str,
    all_segments: list[Segment] | None,
) -> list[Segment]:
    if cut_mode not in VALID_CUT_MODES:
        raise ValueError(f"Unsupported cut mode: {cut_mode}")
    if cut_mode == "remove":
        return merge_keep_segments(keep_segments)
    if all_segments:
        ordered = sorted((s for s in all_segments if s.end > s.start), key=lambda s: (s.start, s.end))
        if ordered:
            return ordered
    return merge_keep_segments(keep_segments)


def render_cut(
    input_path: Path,
    output_path: Path,
    media: MediaInfo,
    keep_segments: list[Segment],
    *,
    output_format: str = "mp4",
    loudness_norm: bool = False,
    voice_polish: bool = False,
    aspect_ratio: str = "original",
    cut_mode: str = "remove",
    speed_factor: float = 4.0,
    audio_track: str = "0",
    all_segments: list[Segment] | None = None,
    subtitle_cues: list[SubtitleCue] | None = None,
    caption_style: str = "classic",
    work_dir: Path | None = None,
    progress_cb: Callable[[float], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    """Render kept (or fast-forwarded) segments into MP4, MP3, or WAV via FFmpeg."""
    output_format = output_format.lower()
    if output_format not in VALID_RENDER_FORMATS:
        raise ValueError(f"Unsupported output format: {output_format}")
    if aspect_ratio not in VALID_ASPECTS:
        raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")

    timeline = _resolve_render_timeline(
        keep_segments, cut_mode=cut_mode, all_segments=all_segments
    )
    if not timeline:
        raise ValueError("Cannot render empty segment list.")

    src = Path(input_path).resolve()
    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _require_ffmpeg()

    want_video = output_format == "mp4" and media.has_video
    if output_format in {"mp3", "wav"} and not media.has_audio:
        raise ValueError("Cannot export audio format from an input without an audio stream.")
    if output_format == "mp4" and not media.has_video and not media.has_audio:
        raise ValueError("Input file has neither video nor audio streams.")

    include_audio = media.has_audio
    audio_count = len(media.audio_streams) if media.audio_streams else (1 if include_audio else 0)
    resolved_track = normalize_audio_track(audio_track, max(1, audio_count)) if include_audio else "0"
    target_sr = media.sample_rate if media.sample_rate > 0 else 48000
    speed = max(1.0, float(speed_factor))

    temp_ctx = None
    if work_dir is None:
        temp_ctx = tempfile.TemporaryDirectory(prefix="snipcut_render_")
        effective_work = Path(temp_ctx.name).resolve()
    else:
        effective_work = Path(work_dir).resolve()
        effective_work.mkdir(parents=True, exist_ok=True)

    try:
        filter_lines: list[str] = []
        n = len(timeline)

        if include_audio and resolved_track == "mix" and audio_count > 1:
            mix_inputs = "".join(f"[0:a:{i}]" for i in range(audio_count))
            split_outputs = "".join(f"[asrc{i}]" for i in range(n))
            filter_lines.append(
                f"{mix_inputs}amix=inputs={audio_count}:duration=longest:normalize=0,asplit={n}{split_outputs}"
            )
            audio_inputs = [f"[asrc{i}]" for i in range(n)]
        else:
            audio_inputs = [f"[0:a:{resolved_track}]"] * n

        def _audio_seg_filters(seg: Segment) -> str:
            parts = [f"atrim=start={seg.start:.4f}:end={seg.end:.4f}", "asetpts=PTS-STARTPTS"]
            dur = seg.duration
            if dur > 0.04:
                fade = min(0.009, dur * 0.2)
                fade_out_start = max(0.0, dur - fade)
                parts.append(f"afade=t=in:st=0:d={fade:.4f}")
                parts.append(f"afade=t=out:st={fade_out_start:.4f}:d={fade:.4f}")
            if cut_mode == "fast_forward" and seg.kind != "keep" and speed > 1.01:
                parts.extend(_atempo_chain(speed))
            return ",".join(parts)

        if want_video:
            for idx, seg in enumerate(timeline):
                v_chain = f"[0:v]trim=start={seg.start:.4f}:end={seg.end:.4f},setpts=PTS-STARTPTS"
                if cut_mode == "fast_forward" and seg.kind != "keep" and speed > 1.01:
                    v_chain += f",setpts=PTS/{speed:.4f}"
                filter_lines.append(f"{v_chain}[v{idx}]")
                if include_audio:
                    filter_lines.append(f"{audio_inputs[idx]}{_audio_seg_filters(seg)}[a{idx}]")

            if include_audio:
                pair_inputs = "".join(f"[v{i}][a{i}]" for i in range(n))
                filter_lines.append(f"{pair_inputs}concat=n={n}:v=1:a=1[vcat][acat]")
            else:
                v_inputs = "".join(f"[v{i}]" for i in range(n))
                filter_lines.append(f"{v_inputs}concat=n={n}:v=1:a=0[vcat]")

            filter_lines.extend(_build_aspect_filter(aspect_ratio, "vcat", "vframed"))
            v_final = "vframed"

            if subtitle_cues:
                srt_file = (effective_work / "retimed_burn.srt").resolve()
                srt_file.write_text(format_srt(subtitle_cues), encoding="utf-8")
                style_key = caption_style if caption_style in VALID_CAPTION_STYLES else "classic"
                style = CAPTION_STYLES[style_key]
                filter_lines.append(
                    f"[{v_final}]subtitles=filename='retimed_burn.srt':charenc=UTF-8:force_style='{style}'[vsub]"
                )
                v_final = "vsub"

            filter_lines.append(f"[{v_final}]format=yuv420p[vout]")
        else:
            for idx, seg in enumerate(timeline):
                filter_lines.append(f"{audio_inputs[idx]}{_audio_seg_filters(seg)}[a{idx}]")
            a_inputs = "".join(f"[a{i}]" for i in range(n))
            filter_lines.append(f"{a_inputs}concat=n={n}:v=0:a=1[acat]")

        if include_audio:
            audio_stages: list[str] = []
            if voice_polish:
                audio_stages.append(
                    "highpass=f=80,afftdn=nf=-25,acompressor=threshold=-18dB:ratio=3:attack=5:release=50"
                )
            if loudness_norm:
                audio_stages.append("loudnorm=I=-14:TP=-1.5:LRA=11")
            audio_stages.append(f"aresample={target_sr}")
            filter_lines.append(f"[acat]{','.join(audio_stages)}[aout]")

        filter_text = ";\n".join(filter_lines)
        filter_script = (effective_work / "filter_complex.txt").resolve()
        filter_script.write_text(filter_text, encoding="utf-8")

        # Inline -filter_complex works across all FFmpeg versions (4..9+); for huge graphs use -/filter_complex.
        fc_flag = "-filter_complex" if len(filter_text) < 20000 else "-/filter_complex"
        fc_arg = filter_text if len(filter_text) < 20000 else str(filter_script)

        cmd: list[str] = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-progress",
            "pipe:1",
            "-nostats",
            "-i",
            str(src),
            fc_flag,
            fc_arg,
        ]

        if want_video:
            cmd.extend(["-map", "[vout]", "-c:v", "libx264", "-preset", "fast", "-crf", "20"])
            if include_audio:
                cmd.extend(["-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-ar", str(target_sr)])
            cmd.extend(["-movflags", "+faststart", str(dst)])
        elif output_format == "mp4":
            cmd.extend(
                [
                    "-map",
                    "[aout]",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-ar",
                    str(target_sr),
                    "-movflags",
                    "+faststart",
                    str(dst),
                ]
            )
        elif output_format == "mp3":
            cmd.extend(["-map", "[aout]", "-c:a", "libmp3lame", "-q:a", "2", "-ar", str(target_sr), str(dst)])
        else:
            cmd.extend(["-map", "[aout]", "-c:a", "pcm_s16le", "-ar", str(target_sr), str(dst)])

        effective_output_sec = max(
            0.001,
            sum(
                seg.duration / (1.0 if (cut_mode == "remove" or seg.kind == "keep") else speed)
                for seg in timeline
            ),
        )
        last_reported = -1.0
        if progress_cb is not None:
            progress_cb(0.0)

        stderr_chunks: list[str] = []
        done_flag = threading.Event()

        with subprocess.Popen(
            cmd,
            cwd=str(effective_work),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
        ) as proc:
            def _drain_stderr() -> None:
                if proc.stderr is None:
                    return
                stderr_chunks.append(proc.stderr.read())

            def _watch_cancel() -> None:
                if cancel_event is None:
                    return
                while not done_flag.is_set() and proc.poll() is None:
                    if cancel_event.is_set():
                        try:
                            proc.terminate()
                            time.sleep(0.4)
                            if proc.poll() is None:
                                proc.kill()
                        except OSError:
                            pass
                        break
                    done_flag.wait(0.1)

            err_thread = threading.Thread(target=_drain_stderr, daemon=True)
            err_thread.start()
            cancel_thread = (
                threading.Thread(target=_watch_cancel, daemon=True)
                if cancel_event is not None
                else None
            )
            if cancel_thread is not None:
                cancel_thread.start()

            if proc.stdout is not None:
                for line in proc.stdout:
                    if cancel_event is not None and cancel_event.is_set():
                        break
                    stripped = line.strip()
                    if stripped.startswith("out_time_us=") or stripped.startswith("out_time_ms="):
                        val_str = stripped.split("=", 1)[1]
                        try:
                            out_us = max(0, int(val_str))
                        except ValueError:
                            continue
                        ratio = min(0.99, max(0.0, (out_us / 1_000_000.0) / effective_output_sec))
                        if progress_cb is not None and ratio - last_reported >= 0.01:
                            last_reported = ratio
                            progress_cb(ratio)
                    elif stripped == "progress=end" and progress_cb is not None and last_reported < 0.99:
                        last_reported = 0.99
                        progress_cb(0.99)

            done_flag.set()
            returncode = proc.wait(timeout=900)
            err_thread.join(timeout=5)
            if cancel_thread is not None:
                cancel_thread.join(timeout=2)
            stderr_text = "".join(stderr_chunks)

        if cancel_event is not None and cancel_event.is_set():
            if dst.is_file():
                try:
                    dst.unlink()
                except OSError:
                    pass
            raise ExportCancelledError("Export cancelled by user.")

        if returncode != 0:
            raise RuntimeError(f"FFmpeg render failed: {stderr_text[-600:]}")
        if not dst.is_file() or dst.stat().st_size == 0:
            raise RuntimeError("FFmpeg finished without producing a non-empty output file.")
        if progress_cb is not None:
            progress_cb(1.0)
        return dst
    finally:
        if temp_ctx is not None:
            temp_ctx.cleanup()


def _fps_fraction(fps: float) -> tuple[int, int]:
    """Return a standard NLE rational timebase (num, den) where frame_dur = den/num."""
    common = [
        (24000, 1001),
        (24, 1),
        (25, 1),
        (30000, 1001),
        (30, 1),
        (50, 1),
        (60000, 1001),
        (60, 1),
    ]
    best = min(common, key=lambda pair: abs((pair[0] / pair[1]) - fps))
    if abs((best[0] / best[1]) - fps) < 0.08:
        return best
    frac = Fraction(max(1.0, fps)).limit_denominator(1001)
    return frac.numerator, frac.denominator


def _fcpxml_frames_str(frames: int, fps_num: int, fps_den: int) -> str:
    frames = max(0, int(frames))
    if frames == 0:
        return "0s"
    gcd = Fraction(frames * fps_den, fps_num)
    return f"{gcd.numerator}/{gcd.denominator}s"


def _seconds_to_frames(seconds: float, fps_num: int, fps_den: int) -> int:
    return max(0, int(round(max(0.0, seconds) * fps_num / fps_den)))


def export_fcpxml(
    media_path: Path,
    output_path: Path,
    media: MediaInfo,
    keep_segments: list[Segment],
) -> Path:
    """Export frame-accurate kept segments as FCPXML v1.9 for DaVinci Resolve, FCP, or CapCut."""
    keep_segments = merge_keep_segments(keep_segments)
    if not keep_segments:
        raise ValueError("Cannot export empty keep_segments.")

    src = Path(media_path).resolve()
    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)

    fps_num, fps_den = _fps_fraction(media.fps or 30.0)
    width = media.width if media.width > 0 else 1920
    height = media.height if media.height > 0 else 1080
    total_src_frames = _seconds_to_frames(media.duration, fps_num, fps_den)

    root = ET.Element("fcpxml", version="1.9")
    resources = ET.SubElement(root, "resources")

    ET.SubElement(
        resources,
        "format",
        id="r1",
        name=f"FFVideoFormat{height}p{round(fps_num / fps_den)}",
        frameDuration=f"{fps_den}/{fps_num}s",
        width=str(width),
        height=str(height),
    )
    asset = ET.SubElement(
        resources,
        "asset",
        id="r2",
        name=media.filename,
        start="0s",
        duration=_fcpxml_frames_str(total_src_frames, fps_num, fps_den),
        hasVideo="1" if media.has_video else "0",
        hasAudio="1" if media.has_audio else "0",
        format="r1",
    )
    ET.SubElement(asset, "media-rep", kind="original-media", src=src.as_uri())

    library = ET.SubElement(root, "library")
    event = ET.SubElement(library, "event", name="snipcut")
    project = ET.SubElement(event, "project", name=f"{Path(media.filename).stem}_cut")
    sequence = ET.SubElement(
        project,
        "sequence",
        format="r1",
        duration="0s",
        tcStart="0s",
        tcFormat="NDF",
    )
    spine = ET.SubElement(sequence, "spine")

    offset_frames = 0
    stem = Path(media.filename).stem
    for idx, seg in enumerate(keep_segments, start=1):
        start_frames = _seconds_to_frames(seg.start, fps_num, fps_den)
        end_frames = _seconds_to_frames(seg.end, fps_num, fps_den)
        dur_frames = max(1, end_frames - start_frames)
        ET.SubElement(
            spine,
            "asset-clip",
            name=f"{stem}_{idx:03d}",
            ref="r2",
            offset=_fcpxml_frames_str(offset_frames, fps_num, fps_den),
            start=_fcpxml_frames_str(start_frames, fps_num, fps_den),
            duration=_fcpxml_frames_str(dur_frames, fps_num, fps_den),
            tcFormat="NDF",
        )
        offset_frames += dur_frames

    sequence.set("duration", _fcpxml_frames_str(offset_frames, fps_num, fps_den))

    ET.indent(root, space="  ")
    xml_body = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + ET.tostring(
        root, encoding="unicode"
    )
    dst.write_text(xml_body + "\n", encoding="utf-8")
    return dst


def _smpte_tc(seconds: float, nominal_fps: int) -> str:
    total_frames = max(0, int(round(seconds * nominal_fps)))
    frames = total_frames % nominal_fps
    total_secs = total_frames // nominal_fps
    secs = total_secs % 60
    total_mins = total_secs // 60
    mins = total_mins % 60
    hours = total_mins // 60
    return f"{hours:02d}:{mins:02d}:{secs:02d}:{frames:02d}"


def export_edl(
    media_path: Path,
    output_path: Path,
    media: MediaInfo,
    keep_segments: list[Segment],
) -> Path:
    """Export kept segments as CMX 3600 EDL for Premiere Pro or DaVinci Resolve."""
    keep_segments = merge_keep_segments(keep_segments)
    if not keep_segments:
        raise ValueError("Cannot export empty keep_segments.")

    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    nominal_fps = max(1, int(round(media.fps or 30.0)))
    channels = "AA/V" if (media.has_video and media.has_audio) else ("V" if media.has_video else "AA")

    lines = [
        f"TITLE: {Path(media.filename).stem}_snipcut",
        "FCM: NON-DROP FRAME",
        "",
    ]

    rec_cursor = 0.0
    for idx, seg in enumerate(keep_segments, start=1):
        seg_dur = seg.duration
        if seg_dur <= 0.0:
            continue
        src_in = _smpte_tc(seg.start, nominal_fps)
        src_out = _smpte_tc(seg.end, nominal_fps)
        rec_in = _smpte_tc(rec_cursor, nominal_fps)
        rec_out = _smpte_tc(rec_cursor + seg_dur, nominal_fps)
        lines.append(
            f"{idx:03d}  AX       {channels:<5} C        {src_in} {src_out} {rec_in} {rec_out}"
        )
        lines.append(f"* FROM CLIP NAME: {media.filename}")
        rec_cursor += seg_dur

    dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dst


def _format_chapter_ts(seconds: float) -> str:
    total_secs = max(0, int(seconds))
    hours, rem = divmod(total_secs, 3600)
    mins, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def export_chapters(
    output_path: Path,
    media: MediaInfo,
    keep_segments: list[Segment],
    *,
    cut_mode: str = "remove",
    all_segments: list[Segment] | None = None,
    speed_factor: float = 4.0,
) -> Path:
    """Export retimed timeline segment timestamps as copy-ready YouTube Chapters."""
    keep_segments = merge_keep_segments(keep_segments)
    if not keep_segments:
        raise ValueError("Cannot export empty keep_segments.")

    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    speed = max(1.0, float(speed_factor))
    lines: list[str] = []

    if cut_mode == "fast_forward" and all_segments:
        ordered = sorted((s for s in all_segments if s.end > s.start), key=lambda s: (s.start, s.end))
        offset = 0.0
        keep_num = 1
        for seg in ordered:
            if seg.kind == "keep":
                ts = _format_chapter_ts(offset)
                lines.append(f"{ts} Part {keep_num} (src {seg.start:.1f}s - {seg.end:.1f}s)")
                keep_num += 1
                offset += seg.duration
            else:
                offset += seg.duration / speed
    else:
        offset = 0.0
        for idx, seg in enumerate(keep_segments, start=1):
            ts = _format_chapter_ts(offset)
            lines.append(f"{ts} Part {idx} (src {seg.start:.1f}s - {seg.end:.1f}s)")
            offset += seg.duration

    if not lines:
        lines.append(f"00:00 {Path(media.filename).stem}")

    dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dst


def export_manifest(
    output_path: Path,
    media: MediaInfo,
    analysis: AnalysisResult,
    *,
    cut_mode: str = "remove",
    voice_polish: bool = False,
    loudness_norm: bool = False,
    aspect_ratio: str = "original",
) -> Path:
    """Export structured JSON project manifest with media info, telemetry, and cut segments."""
    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "snipcut.manifest.v1",
        "media": media.to_dict(),
        "options": {
            "cut_mode": cut_mode,
            "voice_polish": bool(voice_polish),
            "loudness_norm": bool(loudness_norm),
            "aspect_ratio": aspect_ratio,
        },
        "analysis": analysis.to_dict(),
        "segments": [seg.to_dict() for seg in timeline_segments(analysis)],
    }
    dst.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return dst


def _format_mlt_clock(seconds: float) -> str:
    """Format seconds into MLT clock time HH:MM:SS.mmm."""
    total_ms = max(0, int(round(seconds * 1000.0)))
    hours, rem = divmod(total_ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{mins:02d}:{secs:02d}.{ms:03d}"


def export_mlt(
    input_path: Path,
    output_path: Path,
    media: MediaInfo,
    keep_segments: list[Segment],
) -> Path:
    """Export kept segments as MLT XML (.mlt) for Kdenlive and Shotcut."""
    keep_segments = merge_keep_segments(keep_segments)
    if not keep_segments:
        raise ValueError("Cannot export empty keep_segments.")

    src = Path(input_path).resolve()
    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    fps = float(media.fps or 30.0)
    fps_num, fps_den = _fps_fraction(fps)
    width = max(1, int(media.width or 1920))
    height = max(1, int(media.height or 1080))
    total_dur = max(0.0, float(media.duration or sum(s.duration for s in keep_segments)))

    mlt = ET.Element("mlt", {"LC_NUMERIC": "C", "version": "7.0.0", "title": f"{Path(media.filename).stem}_snipcut"})
    ET.SubElement(
        mlt,
        "profile",
        {
            "frame_rate_num": str(fps_num),
            "frame_rate_den": str(fps_den),
            "width": str(width),
            "height": str(height),
            "progressive": "1",
            "sample_aspect_num": "1",
            "sample_aspect_den": "1",
            "display_aspect_num": str(width),
            "display_aspect_den": str(height),
        },
    )
    producer = ET.SubElement(
        mlt,
        "producer",
        {
            "id": "producer0",
            "in": _format_mlt_clock(0.0),
            "out": _format_mlt_clock(total_dur),
        },
    )
    res_prop = ET.SubElement(producer, "property", {"name": "resource"})
    res_prop.text = str(src)
    len_prop = ET.SubElement(producer, "property", {"name": "length"})
    len_prop.text = _format_mlt_clock(total_dur)

    playlist = ET.SubElement(mlt, "playlist", {"id": "playlist0"})
    for seg in keep_segments:
        if seg.duration <= 0.0:
            continue
        ET.SubElement(
            playlist,
            "entry",
            {
                "producer": "producer0",
                "in": _format_mlt_clock(seg.start),
                "out": _format_mlt_clock(seg.end),
            },
        )

    tractor = ET.SubElement(mlt, "tractor", {"id": "tractor0"})
    ET.SubElement(tractor, "track", {"producer": "playlist0"})

    ET.indent(mlt, space="  ")
    tree = ET.ElementTree(mlt)
    tree.write(dst, encoding="utf-8", xml_declaration=True)
    return dst


def export_otio(
    input_path: Path,
    output_path: Path,
    media: MediaInfo,
    keep_segments: list[Segment],
) -> Path:
    """Export kept segments as OpenTimelineIO (.otio) JSON timeline."""
    keep_segments = merge_keep_segments(keep_segments)
    if not keep_segments:
        raise ValueError("Cannot export empty keep_segments.")

    src = Path(input_path).resolve()
    dst = Path(output_path).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    rate = float(media.fps or 30.0)
    total_dur = max(0.0, float(media.duration or sum(s.duration for s in keep_segments)))
    track_kind = "Video" if media.has_video else "Audio"

    def _rt(seconds: float) -> dict:
        return {
            "OTIO_SCHEMA": "RationalTime.1",
            "rate": round(rate, 4),
            "value": int(round(max(0.0, seconds) * rate)),
        }

    children = []
    for idx, seg in enumerate(keep_segments, start=1):
        if seg.duration <= 0.0:
            continue
        children.append(
            {
                "OTIO_SCHEMA": "Clip.2",
                "name": f"{Path(media.filename).stem}_clip_{idx:03d}",
                "media_reference": {
                    "OTIO_SCHEMA": "ExternalReference.1",
                    "target_url": src.as_uri(),
                    "available_range": {
                        "OTIO_SCHEMA": "TimeRange.1",
                        "start_time": _rt(0.0),
                        "duration": _rt(total_dur),
                    },
                },
                "source_range": {
                    "OTIO_SCHEMA": "TimeRange.1",
                    "start_time": _rt(seg.start),
                    "duration": _rt(seg.duration),
                },
            }
        )

    payload = {
        "OTIO_SCHEMA": "Timeline.1",
        "name": f"{Path(media.filename).stem}_snipcut",
        "global_start_time": _rt(0.0),
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "name": "tracks",
            "children": [
                {
                    "OTIO_SCHEMA": "Track.1",
                    "name": f"{track_kind} 1",
                    "kind": track_kind,
                    "children": children,
                }
            ],
        },
    }
    dst.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return dst
