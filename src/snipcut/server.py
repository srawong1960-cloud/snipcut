"""Loopback-only HTTP Studio server for snipcut (Python stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from typing import Any
from urllib.parse import quote, unquote, urlparse
import uuid
import zipfile

from . import __version__
from .exporters import (
    ExportCancelledError,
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
from .media import (
    AnalysisResult,
    MediaInfo,
    Segment,
    check_ffmpeg,
    compute_keep_segments,
    detect_silence,
    enrich_segments_with_telemetry,
    extract_waveform,
    normalize_audio_track,
    probe_media,
    rebuild_analysis_from_segments,
    timeline_segments,
)
from .presets import list_presets
from .subtitles import (
    VALID_CAPTION_STYLES,
    SubtitleCue,
    cues_from_dicts,
    cues_to_dicts,
    format_srt,
    parse_subtitles,
    retime_subtitles,
    transcribe_media,
)


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
STATIC_DIR = Path(__file__).resolve().parent / "static"

ALLOWED_MEDIA_EXTS = {
    ".mp4",
    ".mkv",
    ".mov",
    ".webm",
    ".m4v",
    ".mp3",
    ".wav",
    ".m4a",
    ".aac",
    ".flac",
    ".ogg",
}
ALLOWED_SUBTITLE_EXTS = {".srt", ".vtt"}
ALLOWED_EXPORT_FORMATS = {
    "mp4",
    "mp3",
    "wav",
    "fcpxml",
    "edl",
    "mlt",
    "otio",
    "srt",
    "chapters",
    "manifest",
    "bundle",
}
EXPORT_EXT_MAP = {
    "chapters": "txt",
    "manifest": "json",
    "bundle": "zip",
}
UUID_HEX_RE = re.compile(r"^[a-f0-9]{32}$")

MAX_MEDIA_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 2 GiB
MAX_SUBTITLE_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MiB


@dataclass
class ExportRecord:
    export_id: str
    status: str = "running"  # running | done | error | cancelled
    format: str = "mp4"
    progress: float = 0.0
    output_path: Path | None = None
    output_filename: str = ""
    output_size: int = 0
    error: str = ""
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def to_dict(self, job_id: str) -> dict[str, Any]:
        return {
            "ok": self.status not in {"error"},
            "export_id": self.export_id,
            "status": self.status,
            "format": self.format,
            "progress": round(self.progress, 3),
            "output_filename": self.output_filename,
            "output_size": self.output_size,
            "download_url": f"/api/download/{job_id}/{self.export_id}"
            if self.status == "done" and self.output_path is not None
            else None,
            "error": self.error,
        }


@dataclass
class JobRecord:
    job_id: str
    job_dir: Path
    media_path: Path
    media: MediaInfo
    analysis: AnalysisResult
    waveform: list[float]
    silences_cache_key: tuple[float, float, str]
    silences_cache: list[tuple[float, float]]
    audio_track: str = "0"
    subtitle_filename: str = ""
    subtitle_cues: list[SubtitleCue] = field(default_factory=list)
    exports: dict[str, ExportRecord] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)


class StudioState:
    """Thread-safe in-memory index of active local studio jobs."""

    def __init__(self, work_dir: Path) -> None:
        self.work_dir = Path(work_dir).resolve()
        self.work_dir.mkdir(parents=True, exist_ok=True)
        _cleanup_stale_jobs(self.work_dir)
        self._jobs: dict[str, JobRecord] = {}
        self._lock = threading.Lock()

    def add_job(self, job: JobRecord) -> None:
        with self._lock:
            self._jobs[job.job_id] = job

    def get_job(self, job_id: str) -> JobRecord | None:
        if not UUID_HEX_RE.match(job_id):
            return None
        with self._lock:
            return self._jobs.get(job_id)

    def remove_job(self, job_id: str) -> JobRecord | None:
        if not UUID_HEX_RE.match(job_id):
            return None
        with self._lock:
            return self._jobs.pop(job_id, None)

    def list_jobs(self) -> list[JobRecord]:
        with self._lock:
            return list(self._jobs.values())


def _cleanup_stale_jobs(work_dir: Path, max_age_sec: int = 86400) -> int:
    """Remove orphaned UUID job folders older than 24h on server startup."""
    removed = 0
    now = time.time()
    try:
        for entry in work_dir.iterdir():
            if not entry.is_dir():
                continue
            if not UUID_HEX_RE.match(entry.name):
                continue
            try:
                age = now - entry.stat().st_mtime
                if age > max_age_sec:
                    shutil.rmtree(entry, ignore_errors=True)
                    removed += 1
            except OSError:
                continue
    except OSError:
        pass
    return removed


def _sanitize_filename(raw_name: str | None, allowed_exts: set[str], fallback: str) -> str:
    decoded = unquote(raw_name or "").replace("\\", "/")
    base = Path(decoded).name.strip()
    if not base or base in {".", ".."}:
        base = fallback

    raw_stem = Path(base).stem
    ext = Path(base).suffix.lower()
    if ext not in allowed_exts:
        raise ValueError(
            f"Unsupported file extension '{ext or '(none)'}'. Allowed: {', '.join(sorted(allowed_exts))}"
        )

    # Allow Unicode word characters (e.g. Thai) while stripping control/shell/path characters.
    safe_stem = "".join(
        ch if (ch.isalnum() or ch in "._- " or ("\u0e00" <= ch <= "\u0e7f")) else "_"
        for ch in raw_stem
    )
    safe_stem = re.sub(r"\s+", "_", safe_stem).strip("._") or Path(fallback).stem
    safe_stem = safe_stem[:120]
    return f"{safe_stem}{ext}"


def _validate_id(value: str) -> str:
    if not UUID_HEX_RE.match(value):
        raise ValueError("Invalid identifier.")
    return value


class StudioHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], state: StudioState) -> None:
        self.studio_state = state
        super().__init__(server_address, StudioRequestHandler)


class StudioHTTPServerV6(StudioHTTPServer):
    address_family = socket.AF_INET6


class StudioRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress verbose per-request stdout noise during normal CLI/test runs.
        return

    @property
    def state(self) -> StudioState:
        return self.server.studio_state  # type: ignore[attr-defined]

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"ok": False, "error": message})

    def _read_json_body(self, max_bytes: int = 1_048_576) -> dict[str, Any]:
        length_raw = self.headers.get("Content-Length")
        if length_raw is None:
            return {}
        length = int(length_raw)
        if length < 0 or length > max_bytes:
            raise ValueError("Invalid or oversized JSON payload.")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError("Expected JSON object body.")
        return data

    def _stream_file_to_disk(self, dest: Path, max_bytes: int) -> int:
        length_raw = self.headers.get("Content-Length")
        if length_raw is None:
            raise ValueError("Content-Length header is required.")
        total = int(length_raw)
        if total <= 0:
            raise ValueError("Uploaded file is empty.")
        if total > max_bytes:
            raise ValueError(f"Uploaded file exceeds limit ({max_bytes} bytes).")

        remaining = total
        chunk_size = 65536
        written = 0
        with dest.open("wb") as handle:
            while remaining > 0:
                chunk = self.rfile.read(min(chunk_size, remaining))
                if not chunk:
                    raise ValueError("Unexpected EOF while reading request body.")
                handle.write(chunk)
                remaining -= len(chunk)
                written += len(chunk)
        return written

    def _serve_static(self, rel_path: str) -> None:
        clean = unquote(rel_path).lstrip("/")
        if clean == "":
            clean = "index.html"
        if ".." in clean.replace("\\", "/").split("/"):
            self._send_error_json(HTTPStatus.FORBIDDEN, "Forbidden path.")
            return

        static_root = STATIC_DIR.resolve()
        target = (static_root / clean).resolve()
        if not target.is_relative_to(static_root) or not target.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, "Static asset not found.")
            return

        ctype, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_media_range(self, file_path: Path) -> None:
        size = file_path.stat().st_size
        ctype, _ = mimetypes.guess_type(str(file_path))
        content_type = ctype or "application/octet-stream"
        range_header = self.headers.get("Range")

        start = 0
        end = size - 1
        status = HTTPStatus.OK

        if range_header and range_header.startswith("bytes="):
            spec = range_header[6:].split(",", 1)[0].strip()
            if "-" in spec:
                s_part, e_part = spec.split("-", 1)
                if s_part == "" and e_part:
                    suffix = int(e_part)
                    start = max(0, size - suffix)
                elif s_part:
                    start = int(s_part)
                    if e_part:
                        end = min(size - 1, int(e_part))
                if start < 0 or start > end or start >= size:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = HTTPStatus.PARTIAL_CONTENT

        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()

        try:
            with file_path.open("rb") as handle:
                handle.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = handle.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        raw_path = parsed.path

        if ".." in unquote(raw_path).replace("\\", "/").split("/"):
            self._send_error_json(HTTPStatus.FORBIDDEN, "Forbidden path.")
            return

        if raw_path == "/api/health":
            ff = check_ffmpeg()
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": bool(ff["ready"]),
                    "version": __version__,
                    "ffmpeg": ff["ffmpeg"],
                    "ffprobe": ff["ffprobe"],
                    "whisper": ff["whisper"],
                },
            )
            return

        if raw_path == "/api/presets":
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "presets": list_presets(),
                },
            )
            return

        if raw_path == "/api/jobs":
            items = []
            for rec in self.state.list_jobs():
                with rec.lock:
                    items.append(
                        {
                            "job_id": rec.job_id,
                            "filename": rec.media.filename,
                            "duration": round(rec.media.duration, 3),
                            "has_video": rec.media.has_video,
                            "saved_pct": round(rec.analysis.saved_percent, 1),
                            "cue_count": len(rec.subtitle_cues),
                            "media_url": f"/api/media/{rec.job_id}",
                        }
                    )
            self._send_json(HTTPStatus.OK, {"ok": True, "jobs": items})
            return

        m_job_get = re.fullmatch(r"/api/jobs/([a-f0-9]{32})", raw_path)
        if m_job_get:
            job = self.state.get_job(m_job_get.group(1))
            if not job:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
                return
            with job.lock:
                payload = {
                    "ok": True,
                    "job_id": job.job_id,
                    "media_url": f"/api/media/{job.job_id}",
                    "media": job.media.to_dict(),
                    "analysis": job.analysis.to_dict(),
                    "waveform": list(job.waveform),
                    "audio_track": job.audio_track,
                    "subtitle_filename": job.subtitle_filename,
                    "cues": cues_to_dicts(job.subtitle_cues),
                }
            self._send_json(HTTPStatus.OK, payload)
            return

        m_subs_get = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/subtitles", raw_path)
        if m_subs_get:
            job = self.state.get_job(m_subs_get.group(1))
            if not job:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
                return
            with job.lock:
                payload = {
                    "ok": True,
                    "filename": job.subtitle_filename,
                    "cue_count": len(job.subtitle_cues),
                    "cues": cues_to_dicts(job.subtitle_cues),
                }
            self._send_json(HTTPStatus.OK, payload)
            return

        if raw_path == "/" or raw_path == "/index.html":
            self._serve_static("index.html")
            return

        if raw_path.startswith("/static/"):
            self._serve_static(raw_path[len("/static/") :])
            return

        m_media = re.fullmatch(r"/api/media/([a-f0-9]{32})", raw_path)
        if m_media:
            job = self.state.get_job(m_media.group(1))
            if not job or not job.media_path.is_file():
                self._send_error_json(HTTPStatus.NOT_FOUND, "Media job not found.")
                return
            self._serve_media_range(job.media_path)
            return

        m_exp = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/exports/([a-f0-9]{32})", raw_path)
        if m_exp:
            job = self.state.get_job(m_exp.group(1))
            if not job:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
                return
            with job.lock:
                rec = job.exports.get(m_exp.group(2))
            if not rec:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Export not found.")
                return
            self._send_json(HTTPStatus.OK, rec.to_dict(job.job_id))
            return

        m_dl = re.fullmatch(r"/api/download/([a-f0-9]{32})/([a-f0-9]{32})", raw_path)
        if m_dl:
            job = self.state.get_job(m_dl.group(1))
            if not job:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
                return
            with job.lock:
                rec = job.exports.get(m_dl.group(2))
            if not rec or rec.status != "done" or not rec.output_path:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Export file not ready.")
                return

            resolved = rec.output_path.resolve()
            if not resolved.is_relative_to(job.job_dir.resolve()) or not resolved.is_file():
                self._send_error_json(HTTPStatus.FORBIDDEN, "Invalid export path.")
                return

            data = resolved.read_bytes()
            ctype, _ = mimetypes.guess_type(str(resolved))
            ascii_fallback = re.sub(r"[^A-Za-z0-9._-]", "_", resolved.name) or f"output{resolved.suffix}"
            utf8_quoted = quote(resolved.name, safe="")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{utf8_quoted}',
            )
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        raw_path = parsed.path

        if ".." in unquote(raw_path).replace("\\", "/").split("/"):
            self._send_error_json(HTTPStatus.FORBIDDEN, "Forbidden path.")
            return

        if raw_path == "/api/upload":
            self._handle_upload()
            return

        if raw_path == "/api/demo":
            self._handle_demo()
            return

        m_sub = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/subtitle", raw_path)
        if m_sub:
            self._handle_subtitle_upload(m_sub.group(1))
            return

        m_subs_edit = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/subtitles", raw_path)
        if m_subs_edit:
            self._handle_subtitles_update(m_subs_edit.group(1))
            return

        m_transcribe = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/transcribe", raw_path)
        if m_transcribe:
            self._handle_transcribe(m_transcribe.group(1))
            return

        m_analyze = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/analyze", raw_path)
        if m_analyze:
            self._handle_analyze(m_analyze.group(1))
            return

        m_segments = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/segments", raw_path)
        if m_segments:
            self._handle_segments_override(m_segments.group(1))
            return

        m_export = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/export", raw_path)
        if m_export:
            self._handle_export(m_export.group(1))
            return

        m_cancel = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/exports/([a-f0-9]{32})/cancel", raw_path)
        if m_cancel:
            self._handle_export_cancel(m_cancel.group(1), m_cancel.group(2))
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        raw_path = parsed.path

        if ".." in unquote(raw_path).replace("\\", "/").split("/"):
            self._send_error_json(HTTPStatus.FORBIDDEN, "Forbidden path.")
            return

        m_job = re.fullmatch(r"/api/jobs/([a-f0-9]{32})", raw_path)
        if m_job:
            self._handle_delete_job(m_job.group(1))
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")

    def _handle_upload(self) -> None:
        try:
            filename = _sanitize_filename(
                self.headers.get("X-Filename"),
                ALLOWED_MEDIA_EXTS,
                "upload.mp4",
            )
            job_id = uuid.uuid4().hex
            job_dir = (self.state.work_dir / job_id).resolve()
            job_dir.mkdir(parents=True, exist_ok=True)
            media_path = (job_dir / filename).resolve()
            if not media_path.is_relative_to(job_dir):
                raise ValueError("Invalid target file path.")

            self._stream_file_to_disk(media_path, MAX_MEDIA_UPLOAD_BYTES)

            info = probe_media(media_path)
            if info.duration <= 0.0:
                raise ValueError("Uploaded media has 0s duration or is unreadable.")

            noise_db = -30.0
            min_silence = 0.45
            pad_sec = 0.12
            min_speech = 0.15
            audio_track = "0"
            audio_count = max(1, len(info.audio_streams))

            silences = (
                detect_silence(
                    media_path,
                    noise_db=noise_db,
                    min_silence=min_silence,
                    duration=info.duration,
                    audio_track=audio_track,
                    audio_count=audio_count,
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
                    media_path,
                    num_bars=320,
                    audio_track=audio_track,
                    audio_count=audio_count,
                )
                if info.has_audio
                else [0.0] * 320
            )
            analysis = enrich_segments_with_telemetry(analysis, waveform)

            job = JobRecord(
                job_id=job_id,
                job_dir=job_dir,
                media_path=media_path,
                media=info,
                analysis=analysis,
                waveform=waveform,
                silences_cache_key=(noise_db, min_silence, audio_track),
                silences_cache=silences,
                audio_track=audio_track,
            )
            self.state.add_job(job)
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "job_id": job_id,
                    "media_url": f"/api/media/{job_id}",
                    "media": info.to_dict(),
                    "analysis": analysis.to_dict(),
                    "waveform": waveform,
                    "subtitle_filename": "",
                    "cues": [],
                },
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _handle_demo(self) -> None:
        """Synthesize a crisp 100% local demo MP4 with speech bursts, silence gaps, and sample cues."""
        try:
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise RuntimeError("Required tool 'ffmpeg' was not found on PATH.")

            job_id = uuid.uuid4().hex
            job_dir = (self.state.work_dir / job_id).resolve()
            job_dir.mkdir(parents=True, exist_ok=True)
            media_path = (job_dir / "snipcut_demo_clip.mp4").resolve()

            # 9.6s clip: 3 active vocal-cadence spans separated by clean silent dead-air gaps.
            a_filter = (
                "aevalsrc="
                "'if(between(t,0.7,2.4),0.32*sin(2*PI*330*t)+0.16*sin(2*PI*660*t),"
                "if(between(t,3.7,5.8),0.34*sin(2*PI*392*t)+0.15*sin(2*PI*784*t),"
                "if(between(t,7.1,9.0),0.33*sin(2*PI*440*t)+0.16*sin(2*PI*880*t),0)))'"
                ":s=48000:d=9.6"
            )
            cmd = [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=1280x720:rate=30:duration=9.6",
                "-f",
                "lavfi",
                "-i",
                a_filter,
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(media_path),
            ]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=45,
                shell=False,
            )
            if proc.returncode != 0 or not media_path.is_file():
                raise RuntimeError(f"Failed to synthesize local demo clip: {proc.stderr[-250:]}")

            info = probe_media(media_path)
            noise_db = -30.0
            min_silence = 0.45
            pad_sec = 0.12
            min_speech = 0.15
            audio_track = "0"
            silences = detect_silence(
                media_path,
                noise_db=noise_db,
                min_silence=min_silence,
                duration=info.duration,
                audio_track=audio_track,
                audio_count=1,
            )
            analysis = compute_keep_segments(
                info.duration,
                silences,
                noise_db=noise_db,
                min_silence=min_silence,
                pad_sec=pad_sec,
                min_speech=min_speech,
            )
            waveform = extract_waveform(media_path, num_bars=320, audio_track=audio_track, audio_count=1)
            analysis = enrich_segments_with_telemetry(analysis, waveform)
            demo_cues = [
                SubtitleCue(start=0.70, end=2.40, text="Welcome to snipcut local studio."),
                SubtitleCue(start=3.70, end=5.80, text="Dead air gets snipped automatically."),
                SubtitleCue(start=7.10, end=9.00, text="Zero subscriptions. 100% private."),
            ]
            job = JobRecord(
                job_id=job_id,
                job_dir=job_dir,
                media_path=media_path,
                media=info,
                analysis=analysis,
                waveform=waveform,
                silences_cache_key=(noise_db, min_silence, audio_track),
                silences_cache=silences,
                audio_track=audio_track,
                subtitle_filename="demo_captions.srt",
                subtitle_cues=demo_cues,
            )
            self.state.add_job(job)
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "job_id": job_id,
                    "media_url": f"/api/media/{job_id}",
                    "media": info.to_dict(),
                    "analysis": analysis.to_dict(),
                    "waveform": waveform,
                    "subtitle_filename": job.subtitle_filename,
                    "cues": cues_to_dicts(demo_cues),
                },
            )
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _handle_subtitle_upload(self, job_id: str) -> None:
        job = self.state.get_job(job_id)
        if not job:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
            return

        try:
            filename = _sanitize_filename(
                self.headers.get("X-Filename"),
                ALLOWED_SUBTITLE_EXTS,
                "captions.srt",
            )
            sub_path = (job.job_dir / f"source_{filename}").resolve()
            if not sub_path.is_relative_to(job.job_dir):
                raise ValueError("Invalid subtitle path.")
            self._stream_file_to_disk(sub_path, MAX_SUBTITLE_UPLOAD_BYTES)
            raw_text = sub_path.read_text(encoding="utf-8", errors="replace")
            cues = parse_subtitles(raw_text)
            if not cues:
                raise ValueError("No valid subtitle cues were found in the uploaded file.")

            with job.lock:
                job.subtitle_filename = filename
                job.subtitle_cues = cues

            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "filename": filename,
                    "cue_count": len(cues),
                    "cues": cues_to_dicts(cues),
                },
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _handle_subtitles_update(self, job_id: str) -> None:
        job = self.state.get_job(job_id)
        if not job:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
            return

        try:
            body = self._read_json_body()
            raw_cues = body.get("cues")
            if not isinstance(raw_cues, list):
                raise ValueError("Request must include a 'cues' list.")
            cues = cues_from_dicts(raw_cues)
            with job.lock:
                if not job.subtitle_filename:
                    job.subtitle_filename = "edited_captions.srt"
                job.subtitle_cues = cues
                fname = job.subtitle_filename

            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "filename": fname,
                    "cue_count": len(cues),
                    "cues": cues_to_dicts(cues),
                },
            )
        except (KeyError, TypeError, ValueError) as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _handle_transcribe(self, job_id: str) -> None:
        job = self.state.get_job(job_id)
        if not job:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
            return

        try:
            body = self._read_json_body()
            language = str(body.get("language") or "auto")
            cues = transcribe_media(
                job.media_path,
                job.job_dir / "transcribe_work",
                language=language,
            )
            with job.lock:
                job.subtitle_filename = "auto_subtitles.srt"
                job.subtitle_cues = cues

            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "filename": "auto_subtitles.srt",
                    "cue_count": len(cues),
                    "cues": cues_to_dicts(cues),
                },
            )
        except RuntimeError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _handle_analyze(self, job_id: str) -> None:
        job = self.state.get_job(job_id)
        if not job:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
            return

        try:
            body = self._read_json_body()
            noise_db = round(max(-70.0, min(-5.0, float(body.get("noise_db", job.analysis.noise_db)))), 2)
            min_silence = round(max(0.05, min(15.0, float(body.get("min_silence", job.analysis.min_silence)))), 3)
            pad_sec = round(max(0.0, min(1.5, float(body.get("pad_sec", job.analysis.pad_sec)))), 3)
            min_speech = round(max(0.05, min(5.0, float(body.get("min_speech", job.analysis.min_speech)))), 3)

            with job.lock:
                audio_count = max(1, len(job.media.audio_streams))
                track = normalize_audio_track(body.get("audio_track", job.audio_track), audio_count)
                cache_key = (noise_db, min_silence, track)
                if job.silences_cache_key == cache_key:
                    silences = job.silences_cache
                else:
                    silences = (
                        detect_silence(
                            job.media_path,
                            noise_db=noise_db,
                            min_silence=min_silence,
                            duration=job.media.duration,
                            audio_track=track,
                            audio_count=audio_count,
                        )
                        if job.media.has_audio
                        else []
                    )
                    job.silences_cache_key = cache_key
                    job.silences_cache = silences

                if track != job.audio_track and job.media.has_audio:
                    job.waveform = extract_waveform(
                        job.media_path,
                        num_bars=len(job.waveform) or 320,
                        audio_track=track,
                        audio_count=audio_count,
                    )
                job.audio_track = track

                analysis = compute_keep_segments(
                    job.media.duration,
                    silences,
                    noise_db=noise_db,
                    min_silence=min_silence,
                    pad_sec=pad_sec,
                    min_speech=min_speech,
                )
                analysis = enrich_segments_with_telemetry(analysis, job.waveform)
                job.analysis = analysis
                waveform = list(job.waveform)

            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "job_id": job.job_id,
                    "audio_track": track,
                    "analysis": analysis.to_dict(),
                    "waveform": waveform,
                },
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _handle_segments_override(self, job_id: str) -> None:
        job = self.state.get_job(job_id)
        if not job:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
            return

        try:
            body = self._read_json_body()
            raw_list = body.get("segments")
            if not isinstance(raw_list, list) or not raw_list:
                raise ValueError("Request must include a non-empty 'segments' list.")

            parsed: list[Segment] = []
            for item in raw_list:
                if not isinstance(item, dict):
                    raise ValueError("Each segment item must be an object.")
                parsed.append(
                    Segment(
                        start=float(item["start"]),
                        end=float(item["end"]),
                        kind=str(item["kind"]),
                        peak_db=float(item["peak_db"]) if item.get("peak_db") is not None else None,
                        rms_db=float(item["rms_db"]) if item.get("rms_db") is not None else None,
                        source_kind=str(item.get("source_kind") or ""),
                    )
                )

            with job.lock:
                updated = rebuild_analysis_from_segments(job.analysis, parsed)
                job.analysis = updated

            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "job_id": job.job_id,
                    "analysis": updated.to_dict(),
                },
            )
        except (KeyError, TypeError, ValueError) as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _handle_export(self, job_id: str) -> None:
        job = self.state.get_job(job_id)
        if not job:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
            return

        try:
            body = self._read_json_body()
            fmt = str(body.get("format", "mp4")).lower()
            if fmt not in ALLOWED_EXPORT_FORMATS:
                raise ValueError(f"Unsupported export format: {fmt}")

            aspect = str(body.get("aspect_ratio", "original"))
            if aspect not in VALID_ASPECTS:
                raise ValueError(f"Unsupported aspect ratio: {aspect}")

            cut_mode = str(body.get("cut_mode", "remove")).lower()
            if cut_mode not in VALID_CUT_MODES:
                raise ValueError(f"Unsupported cut mode: {cut_mode}")

            speed_factor = max(1.0, min(8.0, float(body.get("speed_factor", 4.0))))
            loudnorm = bool(body.get("loudness_norm", False))
            voice_polish = bool(body.get("voice_polish", False))
            burn_subs = bool(body.get("burn_subtitles", False))
            caption_style = str(body.get("caption_style", "classic")).lower()
            if caption_style not in VALID_CAPTION_STYLES:
                caption_style = "classic"

            with job.lock:
                analysis = job.analysis
                media = job.media
                audio_count = max(1, len(media.audio_streams))
                audio_track = normalize_audio_track(
                    body.get("audio_track", job.audio_track), audio_count
                )
                cues = list(job.subtitle_cues)
                if fmt == "srt" and not cues:
                    raise ValueError("Upload or generate subtitles first to export retimed SRT.")
                if fmt in {"mp3", "wav"} and not media.has_audio:
                    raise ValueError("Input file has no audio stream for audio export.")

                export_id = uuid.uuid4().hex
                stem = Path(media.filename).stem
                out_ext = EXPORT_EXT_MAP.get(fmt, fmt)
                suffix = f"_{fmt}" if fmt in EXPORT_EXT_MAP else ""
                out_name = f"{stem}_snipcut{suffix}_{export_id[:6]}.{out_ext}"
                out_path = (job.job_dir / out_name).resolve()
                record = ExportRecord(
                    export_id=export_id,
                    status="running",
                    format=fmt,
                    output_path=out_path,
                    output_filename=out_name,
                )
                job.exports[export_id] = record

            all_segs = timeline_segments(analysis)

            def _on_progress(ratio: float) -> None:
                with job.lock:
                    record.progress = max(record.progress, min(1.0, float(ratio)))

            def _worker() -> None:
                try:
                    retimed = (
                        retime_subtitles(
                            cues,
                            analysis.keep_segments,
                            cut_mode=cut_mode,
                            all_segments=all_segs,
                            speed_factor=speed_factor,
                        )
                        if cues
                        else []
                    )
                    if fmt == "fcpxml":
                        export_fcpxml(job.media_path, out_path, media, analysis.keep_segments)
                        _on_progress(1.0)
                    elif fmt == "edl":
                        export_edl(job.media_path, out_path, media, analysis.keep_segments)
                        _on_progress(1.0)
                    elif fmt == "mlt":
                        export_mlt(job.media_path, out_path, media, analysis.keep_segments)
                        _on_progress(1.0)
                    elif fmt == "otio":
                        export_otio(job.media_path, out_path, media, analysis.keep_segments)
                        _on_progress(1.0)
                    elif fmt == "srt":
                        out_path.write_text(format_srt(retimed), encoding="utf-8")
                        _on_progress(1.0)
                    elif fmt == "chapters":
                        export_chapters(
                            out_path,
                            media,
                            analysis.keep_segments,
                            cut_mode=cut_mode,
                            all_segments=all_segs,
                            speed_factor=speed_factor,
                        )
                        _on_progress(1.0)
                    elif fmt == "manifest":
                        export_manifest(
                            out_path,
                            media,
                            analysis,
                            cut_mode=cut_mode,
                            voice_polish=voice_polish,
                            loudness_norm=loudnorm,
                            aspect_ratio=aspect,
                        )
                        _on_progress(1.0)
                    elif fmt == "bundle":
                        bundle_dir = (job.job_dir / f"bundle_{export_id}").resolve()
                        bundle_dir.mkdir(parents=True, exist_ok=True)
                        media_fmt = "mp4" if media.has_video else "mp3"
                        media_out = bundle_dir / f"{stem}_snipcut.{media_fmt}"
                        render_cut(
                            job.media_path,
                            media_out,
                            media,
                            analysis.keep_segments,
                            output_format=media_fmt,
                            loudness_norm=loudnorm,
                            voice_polish=voice_polish,
                            aspect_ratio=aspect,
                            cut_mode=cut_mode,
                            speed_factor=speed_factor,
                            audio_track=audio_track,
                            all_segments=all_segs,
                            subtitle_cues=retimed if (burn_subs and retimed) else None,
                            caption_style=caption_style,
                            work_dir=bundle_dir / "work",
                            progress_cb=lambda r: _on_progress(r * 0.85),
                            cancel_event=record.cancel_event,
                        )
                        fcpxml_out = bundle_dir / f"{stem}_timeline.fcpxml"
                        edl_out = bundle_dir / f"{stem}_timeline.edl"
                        mlt_out = bundle_dir / f"{stem}_timeline.mlt"
                        otio_out = bundle_dir / f"{stem}_timeline.otio"
                        chapters_out = bundle_dir / f"{stem}_chapters.txt"
                        manifest_out = bundle_dir / f"{stem}_manifest.json"
                        export_fcpxml(job.media_path, fcpxml_out, media, analysis.keep_segments)
                        export_edl(job.media_path, edl_out, media, analysis.keep_segments)
                        export_mlt(job.media_path, mlt_out, media, analysis.keep_segments)
                        export_otio(job.media_path, otio_out, media, analysis.keep_segments)
                        export_chapters(
                            chapters_out,
                            media,
                            analysis.keep_segments,
                            cut_mode=cut_mode,
                            all_segments=all_segs,
                            speed_factor=speed_factor,
                        )
                        export_manifest(
                            manifest_out,
                            media,
                            analysis,
                            cut_mode=cut_mode,
                            voice_polish=voice_polish,
                            loudness_norm=loudnorm,
                            aspect_ratio=aspect,
                        )
                        bundle_files = [
                            media_out,
                            fcpxml_out,
                            edl_out,
                            mlt_out,
                            otio_out,
                            chapters_out,
                            manifest_out,
                        ]
                        if retimed:
                            srt_out = bundle_dir / f"{stem}_retimed.srt"
                            srt_out.write_text(format_srt(retimed), encoding="utf-8")
                            bundle_files.append(srt_out)
                        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                            for fpath in bundle_files:
                                if fpath.is_file():
                                    zf.write(fpath, arcname=fpath.name)
                        _on_progress(1.0)
                    else:
                        sub_dir = job.job_dir / f"work_{export_id}"
                        render_cut(
                            job.media_path,
                            out_path,
                            media,
                            analysis.keep_segments,
                            output_format=fmt,
                            loudness_norm=loudnorm,
                            voice_polish=voice_polish,
                            aspect_ratio=aspect,
                            cut_mode=cut_mode,
                            speed_factor=speed_factor,
                            audio_track=audio_track,
                            all_segments=all_segs,
                            subtitle_cues=retimed if (burn_subs and retimed) else None,
                            caption_style=caption_style,
                            work_dir=sub_dir,
                            progress_cb=_on_progress,
                            cancel_event=record.cancel_event,
                        )
                    size = out_path.stat().st_size if out_path.is_file() else 0
                    with job.lock:
                        record.output_size = size
                        record.progress = 1.0
                        record.status = "done"
                except ExportCancelledError:
                    with job.lock:
                        record.error = "Export cancelled."
                        record.status = "cancelled"
                except Exception as exc:
                    with job.lock:
                        record.error = str(exc)
                        record.status = "error"

            thread = threading.Thread(target=_worker, daemon=True)
            thread.start()

            self._send_json(
                HTTPStatus.ACCEPTED,
                {
                    "ok": True,
                    "export_id": export_id,
                    "status": "running",
                },
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _handle_export_cancel(self, job_id: str, export_id: str) -> None:
        job = self.state.get_job(job_id)
        if not job:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
            return

        with job.lock:
            rec = job.exports.get(export_id)
            if not rec:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Export not found.")
                return
            rec.cancel_event.set()
            if rec.status == "running":
                rec.status = "cancelled"
                rec.error = "Export cancelled."
            payload = rec.to_dict(job.job_id)

        self._send_json(HTTPStatus.OK, payload)

    def _handle_delete_job(self, job_id: str) -> None:
        job = self.state.remove_job(job_id)
        if not job:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Job not found.")
            return

        with job.lock:
            for rec in job.exports.values():
                rec.cancel_event.set()
        shutil.rmtree(job.job_dir, ignore_errors=True)
        self._send_json(HTTPStatus.OK, {"ok": True, "deleted": job_id})


def create_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    work_dir: Path | None = None,
) -> StudioHTTPServer:
    """Create a loopback-only StudioHTTPServer instance (IPv4 or ::1 IPv6)."""
    if host not in LOOPBACK_HOSTS:
        raise ValueError(
            f"Refusing non-loopback host {host!r}. snipcut only binds to loopback interfaces."
        )
    effective_work = (
        Path(work_dir).resolve()
        if work_dir is not None
        else (Path(tempfile.gettempdir()) / "snipcut_jobs").resolve()
    )
    state = StudioState(effective_work)
    if host == "::1":
        return StudioHTTPServerV6((host, int(port)), state)
    return StudioHTTPServer((host, int(port)), state)
