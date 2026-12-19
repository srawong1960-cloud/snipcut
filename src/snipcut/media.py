"""Core FFmpeg/FFprobe media probing, waveform extraction, and silence detection."""

from __future__ import annotations

import array
from dataclasses import asdict, dataclass, field
import json
import math
from pathlib import Path
import re
import shutil
import subprocess


_SILENCE_START_RE = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*(-?\d+(?:\.\d+)?)")


@dataclass(frozen=True)
class Segment:
    """A continuous timeline range in seconds with optional dB telemetry."""

    start: float
    end: float
    kind: str  # "keep" or "cut"
    peak_db: float | None = None
    rms_db: float | None = None
    source_kind: str = ""

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> dict:
        return {
            "start": round(self.start, 4),
            "end": round(self.end, 4),
            "duration": round(self.duration, 4),
            "kind": self.kind,
            "peak_db": self.peak_db,
            "rms_db": self.rms_db,
            "source_kind": self.source_kind or self.kind,
        }


@dataclass(frozen=True)
class AudioStreamInfo:
    """Metadata for a single audio stream inside a media container."""

    index: int
    audio_index: int
    codec: str
    channels: int
    sample_rate: int
    language: str = ""
    title: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class MediaInfo:
    """Probed technical metadata for an input media file."""

    filename: str
    duration: float
    size_bytes: int
    has_video: bool
    has_audio: bool
    width: int
    height: int
    fps: float
    video_codec: str
    audio_codec: str
    sample_rate: int
    channels: int = 2
    audio_streams: list[AudioStreamInfo] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class AnalysisResult:
    """Result of silence detection and segment computation."""

    duration: float
    noise_db: float
    min_silence: float
    pad_sec: float
    min_speech: float
    keep_segments: list[Segment]
    cut_segments: list[Segment]
    kept_duration: float
    removed_duration: float
    saved_percent: float

    def to_dict(self) -> dict:
        return {
            "duration": round(self.duration, 4),
            "noise_db": self.noise_db,
            "min_silence": self.min_silence,
            "pad_sec": self.pad_sec,
            "min_speech": self.min_speech,
            "keep_segments": [s.to_dict() for s in self.keep_segments],
            "cut_segments": [s.to_dict() for s in self.cut_segments],
            "segments": [s.to_dict() for s in timeline_segments(self)],
            "kept_duration": round(self.kept_duration, 4),
            "removed_duration": round(self.removed_duration, 4),
            "saved_percent": round(self.saved_percent, 2),
            "keep_count": len(self.keep_segments),
            "cut_count": len(self.cut_segments),
        }


def _parse_fps(rate_str: str | None) -> float:
    if not rate_str or rate_str in {"0/0", "N/A"}:
        return 30.0
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            if den > 0 and num > 0:
                return num / den
        except ValueError:
            return 30.0
    try:
        val = float(rate_str)
        return val if val > 0 else 30.0
    except ValueError:
        return 30.0


def check_whisper(ffmpeg_exe: str | None = None) -> dict:
    """Detect optional whisper-cli binary or FFmpeg 8.0+ native whisper filter."""
    cli_path = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
    ffmpeg_whisper = False
    exe = ffmpeg_exe or shutil.which("ffmpeg")
    if exe:
        try:
            proc = subprocess.run(
                [exe, "-hide_banner", "-filters"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                shell=False,
            )
            if proc.returncode == 0:
                for line in (proc.stdout or "").splitlines():
                    if re.search(r"\bwhisper\b", line):
                        ffmpeg_whisper = True
                        break
        except (OSError, subprocess.SubprocessError):
            ffmpeg_whisper = False

    return {
        "available": bool(cli_path or ffmpeg_whisper),
        "cli_path": cli_path,
        "ffmpeg_whisper": ffmpeg_whisper,
    }


def check_ffmpeg() -> dict:
    """Return availability and version banner lines for ffmpeg, ffprobe, and optional whisper."""
    status: dict[str, dict] = {}
    for tool in ("ffmpeg", "ffprobe"):
        exe = shutil.which(tool)
        if not exe:
            status[tool] = {"available": False, "path": None, "version": None}
            continue
        try:
            proc = subprocess.run(
                [exe, "-version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                shell=False,
            )
            first_line = (proc.stdout or proc.stderr or "").splitlines()[0:1]
            status[tool] = {
                "available": proc.returncode == 0,
                "path": exe,
                "version": first_line[0] if first_line else "unknown",
            }
        except (OSError, subprocess.SubprocessError) as exc:
            status[tool] = {"available": False, "path": exe, "version": str(exc)}
    status["whisper"] = check_whisper(status["ffmpeg"]["path"])
    status["ready"] = bool(status["ffmpeg"]["available"] and status["ffprobe"]["available"])
    return status


def _require_tool(name: str) -> str:
    exe = shutil.which(name)
    if not exe:
        raise RuntimeError(f"Required tool '{name}' was not found on PATH.")
    return exe


def probe_media(path: Path) -> MediaInfo:
    """Probe a local video or audio file via ffprobe, capturing all audio streams."""
    media_path = Path(path).resolve()
    if not media_path.is_file():
        raise FileNotFoundError(f"Media file not found: {media_path.name}")

    ffprobe = _require_tool("ffprobe")
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        shell=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {media_path.name}: {proc.stderr.strip()}")

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid ffprobe JSON output: {exc}") from exc

    fmt = payload.get("format") or {}
    streams = payload.get("streams") or []

    video_stream = None
    audio_streams: list[AudioStreamInfo] = []
    max_stream_dur = 0.0
    audio_idx = 0

    for stream in streams:
        try:
            s_dur = float(stream.get("duration") or 0.0)
            if s_dur > max_stream_dur:
                max_stream_dur = s_dur
        except (TypeError, ValueError):
            pass

        codec_type = stream.get("codec_type")
        disposition = stream.get("disposition") or {}
        if codec_type == "video" and disposition.get("attached_pic", 0) != 1 and video_stream is None:
            video_stream = stream
        elif codec_type == "audio":
            tags = stream.get("tags") or {}
            try:
                sr = int(stream.get("sample_rate") or 0)
            except (TypeError, ValueError):
                sr = 0
            try:
                ch = int(stream.get("channels") or 2)
            except (TypeError, ValueError):
                ch = 2
            audio_streams.append(
                AudioStreamInfo(
                    index=int(stream.get("index") or len(audio_streams)),
                    audio_index=audio_idx,
                    codec=str(stream.get("codec_name") or ""),
                    channels=ch,
                    sample_rate=sr,
                    language=str(tags.get("language") or ""),
                    title=str(tags.get("title") or ""),
                )
            )
            audio_idx += 1

    try:
        duration = float(fmt.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0.0:
        duration = max_stream_dur

    width = int(video_stream.get("width") or 0) if video_stream else 0
    height = int(video_stream.get("height") or 0) if video_stream else 0
    fps = _parse_fps(
        (video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate"))
        if video_stream
        else None
    )
    video_codec = str(video_stream.get("codec_name") or "") if video_stream else ""
    primary_audio = audio_streams[0] if audio_streams else None

    return MediaInfo(
        filename=media_path.name,
        duration=max(0.0, duration),
        size_bytes=media_path.stat().st_size,
        has_video=video_stream is not None,
        has_audio=bool(audio_streams),
        width=width,
        height=height,
        fps=round(fps, 4),
        video_codec=video_codec,
        audio_codec=primary_audio.codec if primary_audio else "",
        sample_rate=primary_audio.sample_rate if primary_audio else 0,
        channels=primary_audio.channels if primary_audio else 0,
        audio_streams=audio_streams,
    )


def normalize_audio_track(audio_track: str | int | None, audio_count: int = 1) -> str:
    """Validate audio track selection ('0', '1', ..., or 'mix')."""
    if audio_track is None:
        return "0"
    raw = str(audio_track).strip().lower()
    if raw == "mix":
        return "mix" if audio_count > 1 else "0"
    try:
        idx = int(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid audio_track selector: {audio_track!r}") from exc
    if idx < 0 or (audio_count > 0 and idx >= audio_count):
        raise ValueError(f"Audio track index {idx} out of range (available: {audio_count}).")
    return str(idx)


def _audio_analysis_filter(
    audio_track: str,
    audio_count: int,
    downstream_filters: list[str],
) -> list[str]:
    """Build -filter_complex or -map/-af arguments for fast audio-only analysis."""
    track = normalize_audio_track(audio_track, audio_count)
    chain = ",".join(downstream_filters)
    if track == "mix" and audio_count > 1:
        inputs = "".join(f"[0:a:{i}]" for i in range(audio_count))
        mix_expr = f"{inputs}amix=inputs={audio_count}:duration=longest:normalize=0"
        if chain:
            return ["-filter_complex", f"{mix_expr},{chain}[aout]", "-map", "[aout]"]
        return ["-filter_complex", f"{mix_expr}[aout]", "-map", "[aout]"]

    args = ["-map", f"0:a:{track}"]
    if chain:
        args.extend(["-af", chain])
    return args


def extract_waveform(
    path: Path,
    num_bars: int = 320,
    *,
    audio_track: str = "0",
    audio_count: int = 1,
) -> list[float]:
    """Extract normalized RMS+peak amplitude bars [0.0..1.0] from audio without decoding video."""
    num_bars = max(16, min(2000, int(num_bars)))
    ffmpeg = _require_tool("ffmpeg")
    src = Path(path).resolve()

    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-vn",
        "-sn",
        "-dn",
        "-i",
        str(src),
        *_audio_analysis_filter(audio_track, audio_count, []),
        "-ac",
        "1",
        "-ar",
        "8000",
        "-f",
        "s16le",
        "-",
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        timeout=60,
        shell=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        return [0.0] * num_bars

    raw = proc.stdout
    aligned_len = len(raw) - (len(raw) % 2)
    if aligned_len <= 0:
        return [0.0] * num_bars

    samples = array.array("h")
    samples.frombytes(raw[:aligned_len])
    total = len(samples)
    if total == 0:
        return [0.0] * num_bars

    bars: list[float] = []
    for idx in range(num_bars):
        start_i = (idx * total) // num_bars
        end_i = ((idx + 1) * total) // num_bars
        if end_i <= start_i:
            end_i = min(total, start_i + 1)
        chunk = samples[start_i:end_i]
        max_abs = 0
        sq_sum = 0.0
        step = max(1, len(chunk) // 256)
        count = 0
        for val in chunk[::step]:
            aval = abs(val)
            if aval > max_abs:
                max_abs = aval
            sq_sum += float(val) * float(val)
            count += 1
        rms = math.sqrt(sq_sum / max(1, count)) / 32768.0
        peak = max_abs / 32768.0
        bars.append(min(1.0, 0.65 * rms + 0.35 * peak))

    max_bar = max(bars) if bars else 0.0
    if max_bar > 0.01:
        scale = min(3.5, 0.95 / max_bar)
        bars = [round(min(1.0, b * scale), 4) for b in bars]
    else:
        bars = [round(b, 4) for b in bars]
    return bars


def detect_silence(
    path: Path,
    *,
    noise_db: float = -30.0,
    min_silence: float = 0.45,
    duration: float | None = None,
    audio_track: str = "0",
    audio_count: int = 1,
) -> list[tuple[float, float]]:
    """Detect silence intervals [(start, end), ...] via fast audio-only FFmpeg silencedetect."""
    noise_db = max(-70.0, min(-5.0, float(noise_db)))
    min_silence = max(0.05, min(30.0, float(min_silence)))
    ffmpeg = _require_tool("ffmpeg")
    src = Path(path).resolve()

    filter_spec = f"silencedetect=noise={noise_db:.2f}dB:d={min_silence:.3f}"
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-vn",
        "-sn",
        "-dn",
        "-i",
        str(src),
        *_audio_analysis_filter(audio_track, audio_count, [filter_spec]),
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        shell=False,
    )
    if proc.returncode != 0 and "silencedetect" not in proc.stderr:
        raise RuntimeError(f"Silence detection failed: {proc.stderr[-400:]}")

    silences: list[tuple[float, float]] = []
    open_start: float | None = None
    for line in proc.stderr.splitlines():
        m_start = _SILENCE_START_RE.search(line)
        if m_start:
            val = max(0.0, float(m_start.group(1)))
            open_start = val
            continue
        m_end = _SILENCE_END_RE.search(line)
        if m_end:
            end_val = max(0.0, float(m_end.group(1)))
            start_val = 0.0 if open_start is None else open_start
            if end_val > start_val:
                silences.append((start_val, end_val))
            open_start = None

    if open_start is not None and duration is not None and duration > open_start:
        silences.append((open_start, duration))

    return silences


def _merge_ranges(ranges: list[tuple[float, float]], min_gap: float = 1e-4) -> list[tuple[float, float]]:
    if not ranges:
        return []
    ordered = sorted((s, e) for s, e in ranges if e > s)
    merged: list[tuple[float, float]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_s, prev_e = merged[-1]
        if start <= prev_e + min_gap:
            merged[-1] = (prev_s, max(prev_e, end))
        else:
            merged.append((start, end))
    return merged


def _amp_to_db(amp: float) -> float:
    db = 20.0 * math.log10(max(float(amp), 1e-3))
    return round(max(-60.0, min(0.0, db)), 1)


def compute_keep_segments(
    duration: float,
    silences: list[tuple[float, float]],
    *,
    noise_db: float = -30.0,
    min_silence: float = 0.45,
    pad_sec: float = 0.12,
    min_speech: float = 0.15,
) -> AnalysisResult:
    """Convert raw silence spans into padded speech keep segments and cut spans."""
    duration = max(0.0, float(duration))
    pad_sec = max(0.0, min(2.0, float(pad_sec)))
    min_speech = max(0.05, min(5.0, float(min_speech)))

    if duration <= 0.0:
        return AnalysisResult(
            duration=0.0,
            noise_db=noise_db,
            min_silence=min_silence,
            pad_sec=pad_sec,
            min_speech=min_speech,
            keep_segments=[],
            cut_segments=[],
            kept_duration=0.0,
            removed_duration=0.0,
            saved_percent=0.0,
        )

    clamped_silences = _merge_ranges(
        [(max(0.0, s), min(duration, e)) for s, e in silences]
    )

    raw_speech: list[tuple[float, float]] = []
    cursor = 0.0
    for s_start, s_end in clamped_silences:
        if s_start > cursor:
            raw_speech.append((cursor, s_start))
        cursor = max(cursor, s_end)
    if cursor < duration:
        raw_speech.append((cursor, duration))

    filtered_speech = [(s, e) for s, e in raw_speech if (e - s) >= min_speech]

    if not filtered_speech:
        padded_speech = [(0.0, duration)]
    else:
        padded_speech = _merge_ranges(
            [(max(0.0, s - pad_sec), min(duration, e + pad_sec)) for s, e in filtered_speech],
            min_gap=0.02,
        )

    keep_segments = [Segment(start=s, end=e, kind="keep", source_kind="keep") for s, e in padded_speech]

    cut_segments: list[Segment] = []
    cut_cursor = 0.0
    for seg in keep_segments:
        if seg.start > cut_cursor + 1e-4:
            cut_segments.append(Segment(start=cut_cursor, end=seg.start, kind="cut", source_kind="cut"))
        cut_cursor = seg.end
    if cut_cursor + 1e-4 < duration:
        cut_segments.append(Segment(start=cut_cursor, end=duration, kind="cut", source_kind="cut"))

    kept_duration = sum(seg.duration for seg in keep_segments)
    removed_duration = max(0.0, duration - kept_duration)
    saved_percent = (removed_duration / duration * 100.0) if duration > 0.0 else 0.0

    return AnalysisResult(
        duration=duration,
        noise_db=noise_db,
        min_silence=min_silence,
        pad_sec=pad_sec,
        min_speech=min_speech,
        keep_segments=keep_segments,
        cut_segments=cut_segments,
        kept_duration=kept_duration,
        removed_duration=removed_duration,
        saved_percent=saved_percent,
    )


def enrich_segments_with_telemetry(
    analysis: AnalysisResult,
    waveform: list[float],
) -> AnalysisResult:
    """Attach per-segment peak_db and rms_db telemetry derived from extracted PCM waveform."""
    if not waveform or analysis.duration <= 0.0:
        return analysis

    count = len(waveform)
    dur = analysis.duration

    def _enrich(seg: Segment) -> Segment:
        i0 = max(0, min(count - 1, int((seg.start / dur) * count)))
        i1 = max(i0 + 1, min(count, int(math.ceil((seg.end / dur) * count))))
        slice_bars = waveform[i0:i1]
        if not slice_bars:
            return seg
        peak_val = max(slice_bars)
        rms_val = math.sqrt(sum(v * v for v in slice_bars) / len(slice_bars))
        return Segment(
            start=seg.start,
            end=seg.end,
            kind=seg.kind,
            peak_db=_amp_to_db(peak_val),
            rms_db=_amp_to_db(rms_val),
            source_kind=seg.source_kind or seg.kind,
        )

    return AnalysisResult(
        duration=analysis.duration,
        noise_db=analysis.noise_db,
        min_silence=analysis.min_silence,
        pad_sec=analysis.pad_sec,
        min_speech=analysis.min_speech,
        keep_segments=[_enrich(s) for s in analysis.keep_segments],
        cut_segments=[_enrich(s) for s in analysis.cut_segments],
        kept_duration=analysis.kept_duration,
        removed_duration=analysis.removed_duration,
        saved_percent=analysis.saved_percent,
    )


def timeline_segments(analysis: AnalysisResult) -> list[Segment]:
    """Return keep and cut segments combined and sorted along the timeline."""
    return sorted(
        [*analysis.keep_segments, *analysis.cut_segments],
        key=lambda seg: (seg.start, seg.end),
    )


def merge_keep_segments(segments: list[Segment], min_gap: float = 0.01) -> list[Segment]:
    """Merge adjacent or overlapping keep segments so exports do not create tiny redundant trims."""
    keeps = sorted(
        (seg for seg in segments if seg.kind == "keep" and seg.end > seg.start),
        key=lambda seg: (seg.start, seg.end),
    )
    if not keeps:
        return []
    merged: list[Segment] = [keeps[0]]
    for seg in keeps[1:]:
        prev = merged[-1]
        if seg.start <= prev.end + min_gap:
            merged[-1] = Segment(start=prev.start, end=max(prev.end, seg.end), kind="keep")
        else:
            merged.append(seg)
    return merged


def rebuild_analysis_from_segments(
    base: AnalysisResult,
    raw_segments: list[Segment],
) -> AnalysisResult:
    """Recompute keep/cut totals from manually toggled segments while preserving telemetry."""
    duration = max(0.0, float(base.duration))
    existing_map: dict[tuple[int, int], Segment] = {
        (round(s.start * 1000), round(s.end * 1000)): s
        for s in timeline_segments(base)
    }

    validated: list[Segment] = []
    for seg in raw_segments:
        if seg.kind not in {"keep", "cut"}:
            raise ValueError(f"Unsupported segment kind: {seg.kind!r}")
        start = max(0.0, min(duration, float(seg.start)))
        end = max(0.0, min(duration, float(seg.end)))
        if end <= start:
            continue
        prev = existing_map.get((round(start * 1000), round(end * 1000)))
        validated.append(
            Segment(
                start=start,
                end=end,
                kind=seg.kind,
                peak_db=seg.peak_db if seg.peak_db is not None else (prev.peak_db if prev else None),
                rms_db=seg.rms_db if seg.rms_db is not None else (prev.rms_db if prev else None),
                source_kind=seg.source_kind or (prev.source_kind if prev else seg.kind),
            )
        )

    validated.sort(key=lambda s: (s.start, s.end))
    keep_segments = [s for s in validated if s.kind == "keep"]
    cut_segments = [s for s in validated if s.kind == "cut"]
    if not keep_segments:
        raise ValueError("At least one keep segment is required.")

    kept_duration = sum(seg.duration for seg in keep_segments)
    removed_duration = max(0.0, duration - kept_duration)
    saved_percent = (removed_duration / duration * 100.0) if duration > 0.0 else 0.0

    return AnalysisResult(
        duration=duration,
        noise_db=base.noise_db,
        min_silence=base.min_silence,
        pad_sec=base.pad_sec,
        min_speech=base.min_speech,
        keep_segments=keep_segments,
        cut_segments=cut_segments,
        kept_duration=kept_duration,
        removed_duration=removed_duration,
        saved_percent=saved_percent,
    )


def analyze_media(
    path: Path,
    *,
    noise_db: float = -30.0,
    min_silence: float = 0.45,
    pad_sec: float = 0.12,
    min_speech: float = 0.15,
    num_bars: int = 320,
    audio_track: str = "0",
) -> tuple[MediaInfo, AnalysisResult, list[float]]:
    """Run full probe, fast audio-only silence detection, telemetry, and waveform extraction."""
    info = probe_media(path)
    audio_count = len(info.audio_streams)
    track = normalize_audio_track(audio_track, max(1, audio_count)) if info.has_audio else "0"

    silences = (
        detect_silence(
            path,
            noise_db=noise_db,
            min_silence=min_silence,
            duration=info.duration,
            audio_track=track,
            audio_count=max(1, audio_count),
        )
        if info.has_audio
        else []
    )
    analysis = compute_keep_segments(
        info.duration,
        silences,
        noise_db=noise_db,
        min_silence=min_silence,
        pad_sec=pad_sec,
        min_speech=min_speech,
    )
    waveform = (
        extract_waveform(
            path,
            num_bars=num_bars,
            audio_track=track,
            audio_count=max(1, audio_count),
        )
        if info.has_audio
        else [0.0] * num_bars
    )
    analysis = enrich_segments_with_telemetry(analysis, waveform)
    return info, analysis, waveform
