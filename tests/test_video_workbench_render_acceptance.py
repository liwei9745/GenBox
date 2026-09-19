"""Full-length synthetic A/V alignment and sampled render-memory evidence."""

from array import array
import json
import platform
import threading
import time

import psutil

from test_video_workbench_render import clip, project, studio
from video_workbench.media.worker import run_media


def test_full_envelope_end_marker_sync_and_render_memory(studio, tmp_path):
    media, renderer = studio
    video_path, audio_path = tmp_path / "marker.mp4", tmp_path / "marker.wav"
    video = run_media([
        media.ffmpeg, "-v", "error", "-nostdin", "-n", "-filter_threads", "1",
        "-f", "lavfi", "-i",
        "color=black:s=1920x1080:r=30:d=6,drawbox=c=white:t=fill:enable='gte(t,5.5)'",
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
        "-pix_fmt", "yuv420p", str(video_path),
    ], cwd=tmp_path, timeout=120, kind="render")
    assert video.returncode == 0
    audio = run_media([
        media.ffmpeg, "-v", "error", "-nostdin", "-n",
        "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000:duration=0.5",
        "-af", "volume=4", "-c:a", "pcm_s16le", str(audio_path),
    ], cwd=tmp_path, timeout=15, kind="render")
    assert audio.returncode == 0
    picture = media.import_content("marker_video", "marker.mp4", video_path.read_bytes())
    sound = media.import_content("marker_audio", "marker.wav", audio_path.read_bytes())
    assets = {asset.asset_id: asset for asset in (picture, sound)}
    before = {key: media._hash_file(asset.storage_path) for key, asset in assets.items()}
    document = project(assets)
    document["tracks"][0]["clips"] = [
        clip(picture, f"clip_marker_{index}", 6_000_000, start=index * 6_000_000)
        for index in range(20)
    ]
    document["tracks"][1]["clips"] = [clip(sound, "clip_marker_audio", start=119_500_000)]

    parent = psutil.Process()
    stop, sampled = threading.Event(), threading.Event()
    samples, observation_errors = [], []

    def monitor():
        while not stop.is_set():
            try:
                parent_rss = parent.memory_info().rss
                children_rss = 0
                for child in parent.children(recursive=True):
                    try:
                        children_rss += child.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                samples.append((parent_rss, children_rss))
                sampled.set()
            except (psutil.AccessDenied, psutil.NoSuchProcess) as error:
                observation_errors.append(type(error).__name__)
            stop.wait(.02)

    monitor_thread = threading.Thread(target=monitor)
    monitor_thread.start()
    try:
        assert sampled.wait(5)
        started = time.monotonic()
        result = renderer.render(document, assets)
        elapsed = time.monotonic() - started
    finally:
        stop.set()
        monitor_thread.join(5)
    assert not monitor_thread.is_alive() and not observation_errors
    assert len(samples) > 1 and max(item[1] for item in samples) > 0
    assert result.frames == 3600 and result.has_audio

    # Decode the last segment's content, not container stream timestamps.
    # The marker at local 5.5 seconds must remain at timeline 119.5 seconds.
    tail_audio, tail_frames = tmp_path / "tail.f32", tmp_path / "tail.gray"
    decoded = run_media([
        media.ffmpeg, "-v", "error", "-nostdin", "-n", "-filter_threads", "1",
        "-ss", "114", "-i", str(result.path),
        "-map", "0:a", "-af", "pan=mono|c0=c0", "-ar", "48000",
        "-f", "f32le", str(tail_audio),
        "-map", "0:v", "-vf", "scale=1:1", "-pix_fmt", "gray",
        "-f", "rawvideo", str(tail_frames),
    ], cwd=tmp_path, timeout=10)
    assert decoded.returncode == 0
    pcm = array("f")
    pcm.frombytes(tail_audio.read_bytes())
    frames = tail_frames.read_bytes()
    audio_at = 114 + next(index for index, value in enumerate(pcm) if abs(value) > .1) / 48000
    video_at = 114 + next(index for index, value in enumerate(frames) if value > 150) / 30
    probe = run_media([
        media.ffprobe, "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(result.path),
    ], cwd=tmp_path, timeout=10)
    assert probe.returncode == 0
    duration = float(json.loads(probe.stdout)["format"]["duration"])
    report = {
        "scope": "120 seconds, 20 picture clips, 1080p/30 source, one independent audio track",
        "render_seconds": elapsed,
        "duration_seconds": duration,
        "audio_marker_seconds": audio_at,
        "video_marker_seconds": video_at,
        "av_difference_ms": abs(audio_at - video_at) * 1000,
        "parent_peak_rss_bytes": max(item[0] for item in samples),
        "descendant_peak_rss_bytes": max(item[1] for item in samples),
        "combined_peak_rss_bytes": max(sum(item) for item in samples),
        "memory_samples": len(samples),
        "memory_method": "20ms requested interval during renderer.render only; summed RSS of "
                         "pytest parent and its live descendants (native tools/launchers); "
                         "sampled peaks, shared pages may be counted twice, not unique memory",
        "os": platform.platform(),
        "python": platform.python_version(),
        "source_sha256": [asset.content_sha256 for asset in (picture, sound)],
    }
    (tmp_path / "render-acceptance.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("WB-2 full-envelope acceptance: " + json.dumps(report))
    assert len(frames) == 180
    assert abs(duration - 120) <= 1 / 30
    assert abs(audio_at - 119.5) <= .05
    assert abs(video_at - 119.5) <= 1 / 30
    assert abs(audio_at - video_at) <= .05
    assert before == {key: media._hash_file(asset.storage_path) for key, asset in assets.items()}
