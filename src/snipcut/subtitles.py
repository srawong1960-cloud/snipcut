"""Subtitle parsing (.srt / .vtt), fast-forward-aware retiming, formatting, and optional local transcription."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess

from .media import Segment


CAPTION_STYLES: dict[str, str] = {
    "classic": (
        "FontSize=20,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,Outline=2,Shadow=1,MarginV=28"
    ),
    "pop": (
        "FontSize=24,Bold=1,PrimaryColour=&H0038C5FF,"
        "OutlineColour=&H0018181B,Outline=3,Shadow=1,MarginV=34"
    ),
    "box": (
        "FontSize=19,PrimaryColour=&H00FFFFFF,"
        "BorderStyle=3,BackColour=&H9618181B,OutlineColour=&H9618181B,"
        "Outline=6,Shadow=0,MarginV=28"
    ),
    "karaoke": (
        "FontSize=25,Bold=1,PrimaryColour=&H0000D7FF,"
        "OutlineColour=&H00121216,Outline=3,Shadow=2,MarginV=36"
    ),
    "lower_third": (
        "FontSize=18,Bold=1,PrimaryColour=&H00F8FAFC,"
        "BorderStyle=3,BackColour=&HC8121722,OutlineColour=&HC8121722,"
        "Outline=8,Shadow=0,Alignment=1,MarginL=28,MarginV=24"
    ),
}
VALID_CAPTION_STYLES = set(CAPTION_STYLES.keys())


def cues_to_dicts(cues: list[SubtitleCue]) -> list[dict[str, object]]:
    """Serialize SubtitleCue objects for JSON APIs."""
    return [
        {
            "start": round(float(c.start), 3),
            "end": round(float(c.end), 3),
            "text": c.text,
        }
        for c in cues
    ]


def cues_from_dicts(items: list[dict[str, object]]) -> list[SubtitleCue]:
    """Validate and sort SubtitleCue objects from JSON payloads."""
    parsed: list[SubtitleCue] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each subtitle cue must be an object.")
        start = max(0.0, round(float(item["start"]), 3))
        end = round(float(item["end"]), 3)
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        if end <= start:
            end = round(start + 0.2, 3)
        parsed.append(SubtitleCue(start=start, end=end, text=text[:400]))
    parsed.sort(key=lambda c: (c.start, c.end))
    return parsed


_TIME_PART_RE = re.compile(
    r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
)
_TIMING_LINE_RE = re.compile(
    r"^\s*((?:\d+:)?\d{1,2}:\d{2}[.,]\d{1,3})\s*-->\s*((?:\d+:)?\d{1,2}:\d{2}[.,]\d{1,3})"
)


@dataclass(frozen=True)
class SubtitleCue:
    """A single timed subtitle cue."""

    start: float
    end: float
    text: str


def _parse_timestamp(token: str) -> float:
    match = _TIME_PART_RE.match(token.strip())
    if not match:
        raise ValueError(f"Invalid subtitle timestamp: {token!r}")
    hours_s, mins_s, secs_s, ms_s = match.groups()
    hours = int(hours_s) if hours_s is not None else 0
    mins = int(mins_s)
    secs = int(secs_s)
    ms = int(ms_s.ljust(3, "0")[:3])
    return hours * 3600.0 + mins * 60.0 + secs + ms / 1000.0


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds into SRT timestamp HH:MM:SS,mmm."""
    total_ms = max(0, int(round(seconds * 1000.0)))
    hours, rem = divmod(total_ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def parse_subtitles(raw_text: str) -> list[SubtitleCue]:
    """Parse .srt or .vtt text into ordered SubtitleCue items."""
    text = raw_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", text.strip())
    cues: list[SubtitleCue] = []

    for block in blocks:
        lines = [line for line in block.split("\n") if line.strip() != ""]
        if not lines:
            continue
        first = lines[0].strip()
        if first.startswith("WEBVTT") or first.startswith("NOTE") or first.startswith("STYLE"):
            continue

        timing_idx = -1
        timing_match = None
        for idx, line in enumerate(lines[:2]):
            m = _TIMING_LINE_RE.match(line)
            if m:
                timing_idx = idx
                timing_match = m
                break
        if timing_match is None:
            continue

        start = _parse_timestamp(timing_match.group(1))
        end = _parse_timestamp(timing_match.group(2))
        if end <= start:
            continue

        body_lines = lines[timing_idx + 1 :]
        body = "\n".join(line.strip() for line in body_lines).strip()
        # Strip inline VTT/HTML tags such as <c.color> or <i> for clean SRT output.
        body = re.sub(r"<[^>]+>", "", body)
        if body:
            cues.append(SubtitleCue(start=start, end=end, text=body))

    return cues


def retime_subtitles(
    cues: list[SubtitleCue],
    keep_segments: list[Segment],
    *,
    cut_mode: str = "remove",
    all_segments: list[Segment] | None = None,
    speed_factor: float = 4.0,
) -> list[SubtitleCue]:
    """Map subtitle cues onto the output timeline for both 'remove' and 'fast_forward' modes."""
    if not cues:
        return []

    retimed: list[SubtitleCue] = []
    timeline_offset = 0.0

    if cut_mode == "fast_forward" and all_segments:
        ordered = sorted((s for s in all_segments if s.end > s.start), key=lambda s: (s.start, s.end))
        speed = max(1.0, float(speed_factor))
        for seg in ordered:
            seg_dur = seg.duration
            if seg_dur <= 0.0:
                continue
            rate = 1.0 if seg.kind == "keep" else speed
            out_seg_dur = seg_dur / rate
            for cue in cues:
                overlap_start = max(cue.start, seg.start)
                overlap_end = min(cue.end, seg.end)
                if overlap_end - overlap_start < 0.03:
                    continue
                new_start = timeline_offset + (overlap_start - seg.start) / rate
                new_end = timeline_offset + (overlap_end - seg.start) / rate
                if new_end - new_start < 0.02:
                    continue
                if retimed and retimed[-1].text == cue.text and abs(retimed[-1].end - new_start) < 0.06:
                    prev = retimed[-1]
                    retimed[-1] = SubtitleCue(start=prev.start, end=new_end, text=prev.text)
                else:
                    retimed.append(SubtitleCue(start=new_start, end=new_end, text=cue.text))
            timeline_offset += out_seg_dur
        return retimed

    if not keep_segments:
        return []

    for seg in keep_segments:
        seg_dur = seg.duration
        if seg_dur <= 0.0:
            continue
        for cue in cues:
            overlap_start = max(cue.start, seg.start)
            overlap_end = min(cue.end, seg.end)
            if overlap_end - overlap_start < 0.03:
                continue
            new_start = timeline_offset + (overlap_start - seg.start)
            new_end = timeline_offset + (overlap_end - seg.start)
            if retimed and retimed[-1].text == cue.text and abs(retimed[-1].end - new_start) < 0.05:
                prev = retimed[-1]
                retimed[-1] = SubtitleCue(start=prev.start, end=new_end, text=prev.text)
            else:
                retimed.append(SubtitleCue(start=new_start, end=new_end, text=cue.text))
        timeline_offset += seg_dur

    return retimed


def format_srt(cues: list[SubtitleCue]) -> str:
    """Serialize SubtitleCue entries to UTF-8 SRT format."""
    parts: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        parts.append(
            f"{idx}\n"
            f"{format_srt_timestamp(cue.start)} --> {format_srt_timestamp(cue.end)}\n"
            f"{cue.text}"
        )
    return "\n\n".join(parts) + ("\n" if parts else "")


def _find_whisper_model(explicit_model: Path | None = None) -> Path | None:
    if explicit_model is not None:
        resolved = Path(explicit_model).resolve()
        return resolved if resolved.is_file() else None
    candidates = [
        Path.home() / ".cache" / "whisper" / "ggml-base.bin",
        Path.home() / ".cache" / "whisper" / "ggml-small.bin",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    return None


def transcribe_media(
    input_path: Path,
    work_dir: Path,
    *,
    language: str | None = None,
    model_path: Path | None = None,
) -> list[SubtitleCue]:
    """Generate local subtitles via whisper-cli or FFmpeg 8.0+ native whisper filter."""
    src = Path(input_path).resolve()
    work = Path(work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    if not src.is_file():
        raise FileNotFoundError(f"Media file not found: {src.name}")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Required tool 'ffmpeg' was not found on PATH.")

    whisper_cli = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
    lang_code = re.sub(r"[^A-Za-z0-9_-]", "", language or "auto") or "auto"

    # Prefer whisper-cli when installed alongside a local GGML model file.
    resolved_model = _find_whisper_model(model_path)
    if whisper_cli and resolved_model is not None:
        wav_path = (work / "transcribe_16k.wav").resolve()
        prep = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-vn",
                "-sn",
                "-dn",
                "-i",
                str(src),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(wav_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            shell=False,
        )
        if prep.returncode != 0:
            raise RuntimeError(f"Failed preparing 16 kHz audio for transcription: {prep.stderr[-300:]}")

        out_base = (work / "whisper_out").resolve()
        proc = subprocess.run(
            [
                whisper_cli,
                "-m",
                str(resolved_model),
                "-f",
                str(wav_path),
                "-l",
                lang_code,
                "-osrt",
                "-of",
                str(out_base),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
            shell=False,
        )
        srt_file = Path(f"{out_base}.srt")
        if proc.returncode != 0 or not srt_file.is_file():
            raise RuntimeError(f"whisper-cli failed: {proc.stderr[-300:]}")
        cues = parse_subtitles(srt_file.read_text(encoding="utf-8", errors="replace"))
        if not cues:
            raise RuntimeError("Transcription completed but no speech cues were detected.")
        return cues

    # Try FFmpeg 8.0+ native whisper audio filter if available.
    flt_proc = subprocess.run(
        [ffmpeg, "-hide_banner", "-filters"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        shell=False,
    )
    has_ff_whisper = any(re.search(r"\bwhisper\b", line) for line in (flt_proc.stdout or "").splitlines())
    if has_ff_whisper:
        out_srt_name = "ff_whisper.srt"
        whisper_opts = [f"destination={out_srt_name}", "format=srt", f"language={lang_code}"]
        if resolved_model is not None:
            whisper_opts.append(f"model={resolved_model.as_posix()}")
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-vn",
                "-sn",
                "-dn",
                "-i",
                str(src),
                "-af",
                "whisper=" + ":".join(whisper_opts),
                "-f",
                "null",
                "-",
            ],
            cwd=str(work),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
            shell=False,
        )
        out_srt = (work / out_srt_name).resolve()
        if proc.returncode == 0 and out_srt.is_file():
            cues = parse_subtitles(out_srt.read_text(encoding="utf-8", errors="replace"))
            if cues:
                return cues

    raise RuntimeError(
        "Auto-subtitle requires whisper-cli with a local GGML model or FFmpeg 8.0+ with the native whisper filter. "
        "You can always attach an existing .srt or .vtt file directly."
    )
