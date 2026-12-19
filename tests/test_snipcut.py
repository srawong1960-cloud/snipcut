"""Comprehensive automated tests for snipcut using synthetic FFmpeg media."""

from __future__ import annotations

import ast
import http.client
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from snipcut.cli import main as cli_main  # noqa: E402
from snipcut.exporters import (  # noqa: E402
    VALID_ASPECTS,
    _build_aspect_filter,
    export_chapters,
    export_edl,
    export_fcpxml,
    export_manifest,
    render_cut,
)
from snipcut.media import (  # noqa: E402
    Segment,
    analyze_media,
    check_ffmpeg,
    compute_keep_segments,
    merge_keep_segments,
    probe_media,
    timeline_segments,
)
from snipcut.presets import get_preset, list_presets  # noqa: E402
from snipcut.server import create_server  # noqa: E402
from snipcut.subtitles import SubtitleCue, format_srt, parse_subtitles, retime_subtitles  # noqa: E402


def _make_synthetic_clip(dest: Path) -> Path:
    """Create a 7s 320x180 MP4 with speech-like tone bursts at 0.5-2.2s and 4.2-6.0s."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg must be installed to run integration tests.")
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x180:rate=30:duration=7",
        "-f",
        "lavfi",
        "-i",
        r"aevalsrc=0.4*sin(2*PI*440*t)*(between(t\,0.5\,2.2)+between(t\,4.2\,6.0)):d=7:s=44100",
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
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, shell=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed generating fixture clip: {proc.stderr}")
    return dest


class TestSegmentAndSubtitleLogic(unittest.TestCase):
    def test_compute_keep_segments_padding_and_merge(self) -> None:
        res = compute_keep_segments(
            10.0,
            [(0.0, 1.0), (3.0, 5.0), (8.5, 10.0)],
            pad_sec=0.1,
            min_speech=0.2,
        )
        self.assertEqual(len(res.keep_segments), 2)
        self.assertAlmostEqual(res.keep_segments[0].start, 0.9, places=3)
        self.assertAlmostEqual(res.keep_segments[0].end, 3.1, places=3)
        self.assertAlmostEqual(res.keep_segments[1].start, 4.9, places=3)
        self.assertAlmostEqual(res.keep_segments[1].end, 8.6, places=3)
        self.assertGreater(res.saved_percent, 40.0)

    def test_subtitle_parse_vtt_and_retime(self) -> None:
        raw_vtt = (
            "WEBVTT\n\n"
            "00:00.500 --> 00:02.200 align:center\n"
            "First <b>phrase</b>\n\n"
            "00:02.500 --> 00:03.500\n"
            "During silence\n\n"
            "00:04.200 --> 00:06.000\n"
            "Second Thai สวัสดี\n"
        )
        cues = parse_subtitles(raw_vtt)
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[0].text, "First phrase")

        keeps = [
            Segment(start=0.4, end=2.3, kind="keep"),
            Segment(start=4.1, end=6.1, kind="keep"),
        ]
        retimed = retime_subtitles(cues, keeps)
        self.assertEqual(len(retimed), 2)
        # First cue starts at 0.5 inside [0.4, 2.3] -> 0.1s on tightened timeline
        self.assertAlmostEqual(retimed[0].start, 0.1, places=3)
        self.assertAlmostEqual(retimed[0].end, 1.8, places=3)
        # Second keep starts at 1.9s offset; cue starts at 4.2 -> 1.9 + 0.1 = 2.0s
        self.assertAlmostEqual(retimed[1].start, 2.0, places=3)
        self.assertAlmostEqual(retimed[1].end, 3.8, places=3)
        srt_text = format_srt(retimed)
        self.assertIn("Second Thai สวัสดี", srt_text)

    def test_presets_and_merge_keep_segments(self) -> None:
        presets = list_presets()
        self.assertGreaterEqual(len(presets), 4)
        yt = get_preset("youtube")
        self.assertEqual(yt.label, "YouTube Tight")
        with self.assertRaises(ValueError):
            get_preset("nonexistent_preset")

        merged = merge_keep_segments(
            [
                Segment(start=0.5, end=2.0, kind="keep"),
                Segment(start=2.005, end=4.0, kind="keep"),
                Segment(start=4.1, end=5.0, kind="cut"),
                Segment(start=5.0, end=6.0, kind="keep"),
            ]
        )
        self.assertEqual(len(merged), 2)
        self.assertAlmostEqual(merged[0].start, 0.5, places=3)
        self.assertAlmostEqual(merged[0].end, 4.0, places=3)


class TestFFmpegPipelineAndExporters(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="snipcut_test_")
        cls.work = Path(cls._tmp.name)
        cls.clip = _make_synthetic_clip(cls.work / "sample_talk.mp4")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_doctor_ready(self) -> None:
        ff = check_ffmpeg()
        self.assertTrue(ff["ready"])
        self.assertTrue(ff["ffmpeg"]["available"])
        self.assertTrue(ff["ffprobe"]["available"])

    def test_analyze_and_render_cut_loudnorm_aspect_and_subtitles(self) -> None:
        info, analysis, waveform = analyze_media(
            self.clip, noise_db=-32.0, min_silence=0.4, pad_sec=0.1
        )
        self.assertTrue(info.has_video)
        self.assertTrue(info.has_audio)
        self.assertAlmostEqual(info.duration, 7.0, delta=0.25)
        self.assertEqual(len(waveform), 320)
        self.assertGreaterEqual(len(analysis.keep_segments), 2)
        self.assertGreater(analysis.saved_percent, 35.0)

        out_mp4 = self.work / "cut_vertical.mp4"
        cues = [
            SubtitleCue(start=0.5, end=2.0, text="Hello world"),
            SubtitleCue(start=4.3, end=5.9, text="ทดสอบซับไทย"),
        ]
        retimed = retime_subtitles(cues, analysis.keep_segments)
        render_cut(
            self.clip,
            out_mp4,
            info,
            analysis.keep_segments,
            output_format="mp4",
            loudness_norm=True,
            aspect_ratio="9:16-blur",
            subtitle_cues=retimed,
            work_dir=self.work / "render_subwork",
        )
        out_info = probe_media(out_mp4)
        self.assertTrue(out_info.has_video)
        self.assertTrue(out_info.has_audio)
        self.assertEqual(out_info.width, 1080)
        self.assertEqual(out_info.height, 1920)
        self.assertLess(out_info.duration, 4.8)

    def test_render_audio_mp3(self) -> None:
        info, analysis, _ = analyze_media(self.clip)
        out_mp3 = self.work / "cut_audio.mp3"
        render_cut(
            self.clip,
            out_mp3,
            info,
            analysis.keep_segments,
            output_format="mp3",
            loudness_norm=False,
        )
        out_info = probe_media(out_mp3)
        self.assertFalse(out_info.has_video)
        self.assertTrue(out_info.has_audio)
        self.assertLess(out_info.duration, 4.8)

    def test_render_cut_reports_progress_and_batch_cli(self) -> None:
        info, analysis, _ = analyze_media(self.clip)
        progress_events: list[float] = []
        out_mp4 = self.work / "cut_progress.mp4"
        render_cut(
            self.clip,
            out_mp4,
            info,
            analysis.keep_segments,
            output_format="mp4",
            progress_cb=progress_events.append,
        )
        self.assertGreaterEqual(len(progress_events), 2)
        self.assertEqual(progress_events[0], 0.0)
        self.assertEqual(progress_events[-1], 1.0)
        self.assertTrue(all(b >= a for a, b in zip(progress_events, progress_events[1:])))

        batch_in = self.work / "batch_in"
        batch_out = self.work / "batch_out"
        batch_in.mkdir(exist_ok=True)
        shutil.copy2(self.clip, batch_in / "clip_a.mp4")
        shutil.copy2(self.clip, batch_in / "clip_b.mp4")

        rc = cli_main(
            ["batch", str(batch_in), "-o", str(batch_out), "--preset", "youtube", "--format", "mp4"]
        )
        self.assertEqual(rc, 0)
        out_a = batch_out / "clip_a_snipcut.mp4"
        out_b = batch_out / "clip_b_snipcut.mp4"
        self.assertTrue(out_a.is_file())
        self.assertTrue(out_b.is_file())
        self.assertLess(probe_media(out_a).duration, 5.0)
        self.assertLess(probe_media(out_b).duration, 5.0)

    def test_aspect_ratio_filters_and_16_9_render(self) -> None:
        for aspect in sorted(VALID_ASPECTS):
            lines = _build_aspect_filter(aspect, "vcat", "vframed")
            self.assertTrue(lines)
            self.assertIn("[vframed]", lines[-1])

        info, analysis, _ = analyze_media(self.clip)
        out_16_9 = self.work / "cut_16_9.mp4"
        render_cut(
            self.clip,
            out_16_9,
            info,
            analysis.keep_segments,
            output_format="mp4",
            aspect_ratio="16:9-blur",
        )
        out_info = probe_media(out_16_9)
        self.assertEqual(out_info.width, 1920)
        self.assertEqual(out_info.height, 1080)

    def test_fcpxml_and_edl_exports(self) -> None:
        info, analysis, _ = analyze_media(self.clip)
        fcpxml_path = self.work / "timeline.fcpxml"
        edl_path = self.work / "timeline.edl"

        export_fcpxml(self.clip, fcpxml_path, info, analysis.keep_segments)
        export_edl(self.clip, edl_path, info, analysis.keep_segments)

        tree = ET.parse(fcpxml_path)
        root = tree.getroot()
        self.assertEqual(root.tag, "fcpxml")
        clips = root.findall(".//asset-clip")
        self.assertEqual(len(clips), len(analysis.keep_segments))

        edl_text = edl_path.read_text(encoding="utf-8")
        self.assertIn("FCM: NON-DROP FRAME", edl_text)
        self.assertIn("001  AX", edl_text)


class TestStudioServerAndSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="snipcut_srv_")
        cls.work = Path(cls._tmp.name)
        cls.clip = _make_synthetic_clip(cls.work / "server_clip.mp4")
        cls.server = create_server(host="127.0.0.1", port=0, work_dir=cls.work / "jobs")
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls._tmp.cleanup()

    def _req(self, method: str, path: str, body: bytes | None = None, headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, dict(resp.getheaders()), data
        finally:
            conn.close()

    def test_loopback_enforcement(self) -> None:
        with self.assertRaises(ValueError):
            create_server(host="0.0.0.0", port=0, work_dir=self.work / "bad")

    def test_no_shell_true_in_package(self) -> None:
        for py_file in SRC_ROOT.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.keyword) and node.arg == "shell":
                    if isinstance(node.value, ast.Constant) and node.value.value is True:
                        self.fail(f"Forbidden shell=True found in {py_file}")

    def test_path_traversal_blocked(self) -> None:
        for bad_path in ("/static/../../pyproject.toml", "/static/%2e%2e/server.py"):
            status, _, _ = self._req("GET", bad_path)
            self.assertIn(status, (403, 404))

    def test_upload_analyze_range_and_export_flow(self) -> None:
        # 1. Health & Presets
        status, _, raw = self._req("GET", "/api/health")
        self.assertEqual(status, 200)
        health = json.loads(raw)
        self.assertTrue(health["ok"])

        status, _, presets_raw = self._req("GET", "/api/presets")
        self.assertEqual(status, 200)
        presets_data = json.loads(presets_raw)
        self.assertGreaterEqual(len(presets_data["presets"]), 4)

        # 2. Upload media
        clip_bytes = self.clip.read_bytes()
        status, _, raw = self._req(
            "POST",
            "/api/upload",
            body=clip_bytes,
            headers={"X-Filename": "demo clip.mp4", "Content-Type": "application/octet-stream"},
        )
        self.assertEqual(status, 200)
        up = json.loads(raw)
        job_id = up["job_id"]
        self.assertEqual(len(job_id), 32)
        self.assertGreater(up["analysis"]["saved_percent"], 30.0)
        self.assertIn("segments", up["analysis"])

        # 3. Range playback request
        status, headers, chunk = self._req(
            "GET", f"/api/media/{job_id}", headers={"Range": "bytes=0-511"}
        )
        self.assertEqual(status, 206)
        self.assertEqual(len(chunk), 512)
        self.assertIn("bytes 0-511/", headers.get("Content-Range", ""))

        # 4. Re-analyze with adjusted padding
        status, _, raw = self._req(
            "POST",
            f"/api/jobs/{job_id}/analyze",
            body=json.dumps({"noise_db": -30, "min_silence": 0.4, "pad_sec": 0.05}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        reana = json.loads(raw)
        self.assertAlmostEqual(reana["analysis"]["pad_sec"], 0.05, places=2)

        # 4b. Manual segment override (flip first cut segment to keep; rejecting all-cut)
        segments = reana["analysis"]["segments"]
        toggled = []
        flipped_one = False
        for seg in segments:
            item = dict(seg)
            if not flipped_one and item["kind"] == "cut":
                item["kind"] = "keep"
                flipped_one = True
            toggled.append(item)
        self.assertTrue(flipped_one)

        status, _, seg_raw = self._req(
            "POST",
            f"/api/jobs/{job_id}/segments",
            body=json.dumps({"segments": toggled}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        seg_data = json.loads(seg_raw)
        self.assertGreater(seg_data["analysis"]["kept_duration"], reana["analysis"]["kept_duration"])

        all_cut = [{"start": s["start"], "end": s["end"], "kind": "cut"} for s in segments]
        bad_status, _, _ = self._req(
            "POST",
            f"/api/jobs/{job_id}/segments",
            body=json.dumps({"segments": all_cut}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(bad_status, 400)

        # 5. Export FCPXML & Download
        status, _, raw = self._req(
            "POST",
            f"/api/jobs/{job_id}/export",
            body=json.dumps({"format": "fcpxml"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 202)
        export_id = json.loads(raw)["export_id"]

        dl_url = None
        for _ in range(30):
            _, _, poll_raw = self._req("GET", f"/api/jobs/{job_id}/exports/{export_id}")
            poll = json.loads(poll_raw)
            if poll["status"] == "done":
                self.assertEqual(poll["progress"], 1.0)
                dl_url = poll["download_url"]
                break
            time.sleep(0.1)
        self.assertIsNotNone(dl_url)

        status, _, dl_bytes = self._req("GET", dl_url)
        self.assertEqual(status, 200)
        self.assertIn(b"<fcpxml", dl_bytes)

        # 6. Export Chapters & Manifest
        for extra_fmt, marker in (("chapters", b"Part 1"), ("manifest", b"snipcut.manifest.v1")):
            st, _, exp_raw = self._req(
                "POST",
                f"/api/jobs/{job_id}/export",
                body=json.dumps({"format": extra_fmt}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(st, 202)
            ex_id = json.loads(exp_raw)["export_id"]
            dl = None
            for _ in range(30):
                _, _, p_raw = self._req("GET", f"/api/jobs/{job_id}/exports/{ex_id}")
                pl = json.loads(p_raw)
                if pl["status"] == "done":
                    dl = pl["download_url"]
                    break
                time.sleep(0.05)
            self.assertIsNotNone(dl)
            d_st, _, d_bytes = self._req("GET", dl)
            self.assertEqual(d_st, 200)
            self.assertIn(marker, d_bytes)

        # 7. Export Cancel endpoint & DELETE /api/jobs/<job_id>
        st, _, exp_raw = self._req(
            "POST",
            f"/api/jobs/{job_id}/export",
            body=json.dumps({"format": "mp4", "aspect_ratio": "9:16-blur"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st, 202)
        cancel_eid = json.loads(exp_raw)["export_id"]
        c_st, _, c_raw = self._req("POST", f"/api/jobs/{job_id}/exports/{cancel_eid}/cancel")
        self.assertEqual(c_st, 200)
        self.assertEqual(json.loads(c_raw)["status"], "cancelled")

        del_st, _, del_raw = self._req("DELETE", f"/api/jobs/{job_id}")
        self.assertEqual(del_st, 200)
        self.assertEqual(json.loads(del_raw)["deleted"], job_id)
        gone_st, _, _ = self._req("GET", f"/api/media/{job_id}")
        self.assertEqual(gone_st, 404)


class TestV3FeaturesAndHygiene(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="snipcut_v3_")
        cls.work = Path(cls._tmp.name)
        cls.clip = _make_synthetic_clip(cls.work / "v3_clip.mp4")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_telemetry_voice_polish_loudnorm_sr_lock_and_fast_forward(self) -> None:
        info, analysis, _ = analyze_media(self.clip, noise_db=-32.0, min_silence=0.4, pad_sec=0.1)
        all_segs = timeline_segments(analysis)
        self.assertGreaterEqual(len(all_segs), 3)
        for seg in all_segs:
            self.assertIsNotNone(seg.peak_db)
            self.assertIsNotNone(seg.rms_db)

        # Voice Polish + Loudnorm must lock sample rate (never upsample to 192 kHz)
        out_polished = self.work / "polished_16_9.mp4"
        render_cut(
            self.clip,
            out_polished,
            info,
            analysis.keep_segments,
            output_format="mp4",
            loudness_norm=True,
            voice_polish=True,
            aspect_ratio="original",
        )
        p_info = probe_media(out_polished)
        self.assertEqual(p_info.sample_rate, 44100)
        self.assertLess(p_info.duration, 4.8)

        # Fast-forward 4x mode preserves compressed silence spans & retimes subtitles accurately
        out_ff = self.work / "fast_forward.mp4"
        render_cut(
            self.clip,
            out_ff,
            info,
            analysis.keep_segments,
            output_format="mp4",
            cut_mode="fast_forward",
            speed_factor=4.0,
            all_segments=all_segs,
        )
        ff_info = probe_media(out_ff)
        self.assertGreater(ff_info.duration, p_info.duration)
        self.assertLess(ff_info.duration, info.duration - 1.5)

        cues = [
            SubtitleCue(start=0.5, end=2.0, text="Keep cue"),
            SubtitleCue(start=4.3, end=5.8, text="Second keep cue"),
        ]
        ff_cues = retime_subtitles(
            cues,
            analysis.keep_segments,
            cut_mode="fast_forward",
            all_segments=all_segs,
            speed_factor=4.0,
        )
        self.assertEqual(len(ff_cues), 2)
        self.assertLess(ff_cues[1].start, 4.3)

        ch_path = export_chapters(
            self.work / "chapters.txt",
            info,
            analysis.keep_segments,
            cut_mode="fast_forward",
            all_segments=all_segs,
        )
        self.assertIn("00:00", ch_path.read_text(encoding="utf-8"))

        mf_path = export_manifest(
            self.work / "manifest.json",
            info,
            analysis,
            cut_mode="fast_forward",
            voice_polish=True,
            loudness_norm=True,
        )
        mf = json.loads(mf_path.read_text(encoding="utf-8"))
        self.assertEqual(mf["schema"], "snipcut.manifest.v1")

    def test_ipv6_loopback_and_thai_filename_upload(self) -> None:
        try:
            srv = create_server(host="::1", port=0, work_dir=self.work / "v6_jobs")
        except OSError:
            self.skipTest("IPv6 loopback ::1 is not enabled on this host.")
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("::1", port, timeout=15)
            from urllib.parse import quote

            thai_name = quote("คลิปทดสอบ_เสียง.mp4")
            conn.request(
                "POST",
                "/api/upload",
                body=self.clip.read_bytes(),
                headers={"X-Filename": thai_name, "Content-Type": "application/octet-stream"},
            )
            resp = conn.getresponse()
            body = json.loads(resp.read())
            conn.close()
            self.assertEqual(resp.status, 200)
            self.assertIn("คลิปทดสอบ", body["media"]["filename"])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_v040_demo_subtitle_editor_queue_and_bundle_export(self) -> None:
        import io
        import zipfile

        srv = create_server(host="127.0.0.1", port=0, work_dir=self.work / "v040_jobs")
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            conn.request("POST", "/api/demo")
            resp = conn.getresponse()
            demo = json.loads(resp.read())
            self.assertEqual(resp.status, 200)
            self.assertTrue(demo["ok"])
            self.assertGreaterEqual(len(demo["cues"]), 3)
            job_id = demo["job_id"]

            conn.request("GET", "/api/jobs")
            resp = conn.getresponse()
            jobs_list = json.loads(resp.read())
            self.assertEqual(resp.status, 200)
            self.assertTrue(any(j["job_id"] == job_id for j in jobs_list["jobs"]))

            conn.request(
                "POST",
                f"/api/jobs/{job_id}/subtitles",
                body=json.dumps({
                    "cues": [
                        {"start": 0.7, "end": 2.3, "text": "Edited local caption one"},
                        {"start": 3.8, "end": 5.6, "text": "Edited local caption two"},
                    ]
                }),
                headers={"Content-Type": "application/json"},
            )
            resp = conn.getresponse()
            sub_res = json.loads(resp.read())
            self.assertEqual(resp.status, 200)
            self.assertEqual(sub_res["cue_count"], 2)
            self.assertEqual(sub_res["cues"][0]["text"], "Edited local caption one")

            conn.request(
                "POST",
                f"/api/jobs/{job_id}/export",
                body=json.dumps({
                    "format": "bundle",
                    "aspect_ratio": "original",
                    "cut_mode": "remove",
                    "burn_subtitles": True,
                    "caption_style": "pop",
                }),
                headers={"Content-Type": "application/json"},
            )
            resp = conn.getresponse()
            exp_start = json.loads(resp.read())
            self.assertEqual(resp.status, 202)
            export_id = exp_start["export_id"]

            status_data = {}
            for _ in range(120):
                conn.request("GET", f"/api/jobs/{job_id}/exports/{export_id}")
                r = conn.getresponse()
                status_data = json.loads(r.read())
                if status_data.get("status") in {"done", "error", "cancelled"}:
                    break
                time.sleep(0.2)

            self.assertEqual(status_data.get("status"), "done", msg=status_data)
            conn.request("GET", status_data["download_url"])
            dl = conn.getresponse()
            raw_zip = dl.read()
            self.assertEqual(dl.status, 200)
            with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
                names = zf.namelist()
            self.assertTrue(any(n.endswith(".mp4") for n in names), names)
            self.assertTrue(any(n.endswith(".fcpxml") for n in names), names)
            self.assertTrue(any(n.endswith(".edl") for n in names), names)
            self.assertTrue(any(n.endswith(".mlt") for n in names), names)
            self.assertTrue(any(n.endswith(".otio") for n in names), names)
            self.assertTrue(any(n.endswith("_chapters.txt") for n in names), names)
            self.assertTrue(any(n.endswith("_manifest.json") for n in names), names)
            self.assertTrue(any(n.endswith("_retimed.srt") for n in names), names)
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_v050_presets_caption_styles_mlt_and_otio_exporters(self) -> None:
        from xml.etree import ElementTree as ET
        from snipcut.exporters import export_mlt, export_otio
        from snipcut.presets import get_preset, list_presets
        from snipcut.subtitles import CAPTION_STYLES

        preset_ids = {p["id"] for p in list_presets()}
        self.assertIn("gaming", preset_ids)
        self.assertIn("asmr", preset_ids)
        self.assertEqual(get_preset("gaming").noise_db, -26.0)
        self.assertEqual(get_preset("asmr").noise_db, -42.0)

        self.assertIn("karaoke", CAPTION_STYLES)
        self.assertIn("lower_third", CAPTION_STYLES)

        info, analysis, _ = analyze_media(self.clip, noise_db=-30.0, min_silence=0.45, pad_sec=0.12)
        mlt_path = export_mlt(self.clip, self.work / "out.mlt", info, analysis.keep_segments)
        mlt_root = ET.fromstring(mlt_path.read_text(encoding="utf-8"))
        self.assertEqual(mlt_root.tag, "mlt")
        entries = mlt_root.findall(".//playlist/entry")
        self.assertEqual(len(entries), len(analysis.keep_segments))

        otio_path = export_otio(self.clip, self.work / "out.otio", info, analysis.keep_segments)
        otio_data = json.loads(otio_path.read_text(encoding="utf-8"))
        self.assertEqual(otio_data["OTIO_SCHEMA"], "Timeline.1")
        clips = otio_data["tracks"]["children"][0]["children"]
        self.assertEqual(len(clips), len(analysis.keep_segments))
        self.assertEqual(clips[0]["OTIO_SCHEMA"], "Clip.2")

    def test_static_ui_theme_tokens_and_hygiene(self) -> None:
        static_dir = SRC_ROOT / "snipcut" / "static"
        css = (static_dir / "styles.css").read_text(encoding="utf-8")
        html = (static_dir / "index.html").read_text(encoding="utf-8")
        js = (static_dir / "app.js").read_text(encoding="utf-8")

        for token in ("#DFD8C8", "#ECE6D8", "#161920", "#212631", 'html[data-theme="dark"]'):
            self.assertIn(token, css)
        for id_attr in ('id="pixel-bg-canvas"', 'id="btn-sfx-toggle"', 'id="btn-theme-toggle"'):
            self.assertIn(id_attr, html)

        combined = css + "\n" + html + "\n" + js
        self.assertNotIn("\u2014", combined)
        self.assertNotIn("https://", combined)
        self.assertNotIn("http://fonts", combined)


if __name__ == "__main__":
    unittest.main()
