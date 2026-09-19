"""Private render evidence using generated/public-domain synthetic fixtures."""

from copy import deepcopy
from dataclasses import replace
from array import array
from pathlib import Path
import threading
import time

import pytest

from video_workbench.media import MediaIngestError, MediaIngestManager
from video_workbench.media.worker import execution_scope, run_media
from video_workbench.projects import schema
from video_workbench.render.compiler import boundary, compile_snapshot
from video_workbench.render.executor import OriginalRenderer
from video_workbench.runtime import StoreRuntime


FIXTURES = Path(__file__).parent / "fixtures" / "video_workbench"


@pytest.fixture
def studio(tmp_path):
    media = MediaIngestManager(tmp_path / "store")
    runtime = StoreRuntime(media)
    runtime.acquire()
    yield media, OriginalRenderer(media, runtime)
    assert not runtime._leases
    runtime.close()


def source(media, name):
    return media.import_content("synthetic", name, (FIXTURES / name).read_bytes())


def project(assets, *, portrait=False):
    now = schema.now()
    return {
        "schema_version": 2, "project_id": "prj_" + "a" * 32,
        "revision": 1, "title": "Synthetic render", "created_at": now, "updated_at": now,
        "output_profile": {
            "profile_id": "portrait_1080p_30" if portrait else "landscape_1080p_30",
            "canvas": {"width": 1080, "height": 1920} if portrait else {"width": 1920, "height": 1080},
            "fps": {"num": 30, "den": 1}, "fit_mode": "contain",
        },
        "asset_refs": [
            {"asset_id": a.asset_id, "kind": a.kind, "digest": "sha256:" + a.content_sha256}
            for a in assets.values()
        ],
        "tracks": [
            {"track_id": "trk_picture", "kind": "picture", "clips": []},
            {"track_id": "trk_audio", "kind": "audio", "clips": []},
        ],
        "candidate_refs": [],
    }


def clip(asset, identity, duration=500_000, start=0, source_in=0, gain=1000, muted=False):
    return {
        "clip_id": identity, "asset_id": asset.asset_id,
        "source_in_us": source_in, "source_out_us": source_in + duration,
        "duration_us": duration, "timeline_start_us": start,
        "playback_rate": {"num": 1, "den": 1},
        "audio": {"muted": muted, "gain_milli": gain} if asset.metadata.audio_streams else None,
    }


def test_cumulative_frame_and_sample_conservation(studio):
    media, _renderer = studio
    asset = source(media, "av-aac.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    lengths = [1, 16_666, 16_667, 1, 33_333, 60_007, 180_000, 193_325]
    start = 0
    for index, length in enumerate(lengths):
        draft["tracks"][0]["clips"].append(clip(asset, f"clip_{index}", length, start, start))
        start += length
    spec = compile_snapshot(draft, assets)
    assert sum(p.frames for p in spec.pictures) == boundary(sum(lengths), 30)
    assert sum(a.samples for a in spec.audio) == boundary(sum(lengths), 48_000)
    assert spec.frames == 15
    assert spec.samples == 24_000
    frozen = spec.pictures
    draft["tracks"][0]["clips"][0]["source_out_us"] = 999
    assert frozen[0].source_out_us == 1


def test_black_tail_gain_and_muted_track_compilation(studio):
    media, _renderer = studio
    still = source(media, "still.png")
    audio = source(media, "audio-pcm.wav")
    assets = {a.asset_id: a for a in (still, audio)}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(still, "clip_image")]
    draft["tracks"][1]["clips"] = [clip(audio, "clip_audio", start=750_000, gain=2000)]
    spec = compile_snapshot(draft, assets)
    assert spec.warnings == ("audio_gain_above_unity", "black_tail")
    assert spec.duration_us == 1_250_000
    assert spec.pictures[-1].kind == "black"
    assert spec.audio[0].first_sample == 36_000
    draft["tracks"][1]["clips"][0]["audio"]["muted"] = True
    muted = compile_snapshot(draft, assets)
    assert muted.has_audio and muted.audio == ()
    assert muted.warnings == ("black_tail",)


@pytest.mark.parametrize("damage", ["missing", "digest", "duration", "stream", "audio", "empty", "profile"])
def test_compiler_rejects_unrenderable_snapshot(studio, damage):
    media, _renderer = studio
    asset = source(media, "av-aac.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_valid")]
    if damage == "missing":
        assets.clear()
    elif damage == "digest":
        assets[asset.asset_id] = replace(asset, content_sha256="0" * 64)
    elif damage == "duration":
        draft["tracks"][0]["clips"][0].update(source_out_us=120_000_000, duration_us=120_000_000)
    elif damage == "stream":
        assets[asset.asset_id] = replace(asset, metadata=replace(asset.metadata, audio_streams=2))
    elif damage == "audio":
        draft["tracks"][0]["clips"][0]["audio"] = None
    elif damage == "empty":
        draft["tracks"][0]["clips"].clear()
    else:
        draft["output_profile"]["canvas"]["width"] = 2048
    with pytest.raises(MediaIngestError):
        compile_snapshot(draft, assets)


@pytest.mark.parametrize("fixture,portrait", [
    ("cfr-h264.mp4", False), ("av-aac.mp4", False),
    ("still.png", True), ("vfr-h264.mp4", False),
])
def test_render_real_original_to_fixed_profile(studio, fixture, portrait):
    media, renderer = studio
    asset = source(media, fixture)
    assets = {asset.asset_id: asset}
    draft = project(assets, portrait=portrait)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_render")]
    before = asset.storage_path.read_bytes()
    result = renderer.render(draft, assets)
    assert result.path.is_file()
    assert result.frames == 15
    assert result.has_audio == bool(asset.metadata.audio_streams)
    assert result.byte_length == result.path.stat().st_size > 0
    assert asset.storage_path.read_bytes() == before
    assert list(result.path.parent.iterdir()) == [result.path]


def test_render_subframe_end_selection_and_zero_frame_segment(studio):
    media, renderer = studio
    asset = source(media, "cfr-h264.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [
        clip(asset, "clip_last", 1, source_in=asset.metadata.duration_us - 1),
        clip(asset, "clip_no_frame", 1, start=1),
    ]
    result = renderer.render(draft, assets)
    assert result.frames == 1


@pytest.mark.parametrize("muted", [False, True])
def test_real_independent_audio_black_tail_and_mute(studio, muted):
    media, renderer = studio
    still = source(media, "still.png")
    audio = source(media, "audio-pcm.wav")
    assets = {a.asset_id: a for a in (still, audio)}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(still, "clip_still")]
    draft["tracks"][1]["clips"] = [
        clip(audio, "clip_sound", start=600_000, gain=2000, muted=muted),
    ]
    result = renderer.render(draft, assets)
    assert result.has_audio and result.frames == 33
    decoded = run_media([
        media.ffmpeg, "-v", "error", "-i", str(result.path), "-map", "0:a",
        "-af", "astats=metadata=1:reset=0,ametadata=print:key=lavfi.astats.Overall.Peak_level:file=-",
        "-f", "null", "-",
    ], cwd=result.path.parent, timeout=10)
    assert decoded.returncode == 0
    assert "lavfi.astats.Overall.Peak_level=" in decoded.stdout
    if muted:
        assert set(line.split("=", 1)[1] for line in decoded.stdout.splitlines() if "=" in line) == {"-inf"}


def test_renderer_rejects_forged_source_and_does_not_launch(studio, monkeypatch, tmp_path):
    media, renderer = studio
    asset = source(media, "cfr-h264.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_safe")]
    unrelated = tmp_path / "private.mp4"
    unrelated.write_bytes(b"untouched")
    assets[asset.asset_id] = replace(asset, storage_path=unrelated)
    monkeypatch.setattr(renderer, "_run", lambda *a, **kw: pytest.fail("worker launched"))
    with pytest.raises(MediaIngestError):
        renderer.render(draft, assets)
    assert unrelated.read_bytes() == b"untouched"


def test_cancellation_and_native_failure_clean_owned_staging(studio, monkeypatch):
    media, renderer = studio
    asset = source(media, "cfr-h264.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_cancel")]
    before = set(media.staging_root.iterdir())
    event = threading.Event()
    event.set()
    with execution_scope("job_cancel_render", threading.Event()):
        def cancelled(*args, **kwargs):
            with execution_scope("job_nested_cancel", event):
                pytest.fail("cancel scope did not reject")
        monkeypatch.setattr(renderer, "_run", cancelled)
        with pytest.raises(MediaIngestError) as caught:
            renderer.render(draft, assets)
    assert caught.value.code == "job_cancelled"
    assert set(media.staging_root.iterdir()) == before
    assert not renderer.runtime._leases


def test_schema_one_export_preserves_document(studio):
    media, renderer = studio
    asset = source(media, "av-aac.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["schema_version"] = 1
    item = clip(asset, "clip_legacy")
    item.pop("audio")
    draft["tracks"][0]["clips"] = [item]
    original = deepcopy(draft)
    result = renderer.render(draft, assets)
    assert result.has_audio
    assert draft == original


def sync_source(media, directory, *, delayed=False):
    path = directory / "synthetic_sync.mp4"
    audio_at = "0.15,0.17" if delayed else "0.4,0.42"
    command = [
        media.ffmpeg, "-v", "error", "-nostdin", "-n", "-filter_threads", "1",
        "-f", "lavfi", "-i",
        "color=black:s=160x90:r=30:d=1,drawbox=c=white:t=fill:enable='gte(t,0.4)'",
    ]
    if delayed:
        command += ["-itsoffset", "0.25"]
    command += [
        "-f", "lavfi", "-i",
        f"aevalsrc=if(between(t\\,{audio_at.replace(',', chr(92) + ',')})\\,"
        "0.8*sin(2*PI*1000*t)\\,0):s=48000:d=0.75",
        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-threads", "1",
        "-pix_fmt", "yuv420p", "-c:a", "aac",
    ]
    if delayed:
        command += ["-output_ts_offset", "5"]
    result = run_media(command + [str(path)], cwd=directory, timeout=10)
    assert result.returncode == 0, result.stderr
    return media.import_content("sync_source", "sync.mp4", path.read_bytes())


def signal_onsets(media, result, directory, name):
    audio_path = directory / (name + ".f32")
    frames_path = directory / (name + ".gray")
    decoded = run_media([
        media.ffmpeg, "-v", "error", "-nostdin", "-n", "-filter_threads", "1",
        "-i", str(result.path), "-map", "0:a", "-af", "pan=mono|c0=c0", "-ar", "48000",
        "-f", "f32le", str(audio_path), "-map", "0:v", "-vf", "scale=1:1",
        "-pix_fmt", "gray", "-f", "rawvideo", str(frames_path),
    ], cwd=directory, timeout=10)
    assert decoded.returncode == 0
    audio = array("f")
    audio.frombytes(audio_path.read_bytes())
    frames = frames_path.read_bytes()
    audio_onset = next(i for i, value in enumerate(audio) if abs(value) > 0.1) / 48_000
    video_onset = next(i for i, value in enumerate(frames) if value > 150) / 30
    return audio_onset, video_onset, max(abs(v) for v in audio)


@pytest.mark.parametrize("delayed", [False, True])
@pytest.mark.parametrize("split_us", [233_333, 100_001, 16_667, 33_334])
def test_trim_and_split_preserve_real_pulse_sync(studio, tmp_path, delayed, split_us):
    media, renderer = studio
    asset = sync_source(media, tmp_path, delayed=delayed)
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_sync", 800_000, source_in=100_000)]
    whole = renderer.render(draft, assets)
    whole_audio, whole_video, _peak = signal_onsets(media, whole, tmp_path, "whole")
    assert abs(whole_video - 0.3) <= 1 / 30
    assert abs(whole_audio - 0.3) < 0.05
    assert abs(whole_audio - whole_video) < 0.05
    draft["tracks"][0]["clips"] = [
        clip(asset, "clip_first", split_us, source_in=100_000),
        clip(asset, "clip_second", 800_000 - split_us, start=split_us, source_in=100_000 + split_us),
    ]
    split = renderer.render(draft, assets)
    split_audio, split_video, _peak = signal_onsets(media, split, tmp_path, "split")
    assert split.frames == whole.frames == 24
    assert abs(split_audio - whole_audio) < 0.002
    assert abs(split_video - whole_video) <= 1 / 30
    assert abs(split_audio - split_video) < 0.05


def test_twenty_clips_have_no_accumulated_rounding(studio):
    media, renderer = studio
    asset = source(media, "cfr-h264.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    duration = 43_333
    draft["tracks"][0]["clips"] = [
        clip(asset, f"clip_max_{index}", duration, start=index * duration)
        for index in range(20)
    ]
    result = renderer.render(draft, assets)
    assert result.frames == boundary(20 * duration, 30) == 26


def test_shared_proxy_reservation_and_export_slot(studio):
    from video_workbench.media.proxy import ProxyRenderer
    media, renderer = studio
    asset = source(media, "cfr-h264.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_slot")]
    with ProxyRenderer(media).reservation():
        with pytest.raises(MediaIngestError) as caught:
            renderer.render(draft, assets)
    assert caught.value.code == "conflict"


def test_source_change_during_render_is_not_returned(studio, monkeypatch):
    media, renderer = studio
    asset = source(media, "cfr-h264.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_changed")]
    original = renderer._validate
    before = set(media.staging_root.iterdir())
    def changed(*args):
        original(*args)
        with asset.storage_path.open("ab") as handle:
            handle.write(b"synthetic_corruption")
    monkeypatch.setattr(renderer, "_validate", changed)
    with pytest.raises(MediaIngestError):
        renderer.render(draft, assets)
    assert set(media.staging_root.iterdir()) == before


def test_mix_gain_is_not_normalized_and_peak_is_bounded(studio, tmp_path):
    media, renderer = studio
    video = sync_source(media, tmp_path)
    wav = tmp_path / "synthetic_mix.wav"
    converted = run_media([
        media.ffmpeg, "-v", "error", "-nostdin", "-n",
        "-i", str(video.storage_path), "-vn", "-c:a", "pcm_s16le", str(wav),
    ], cwd=tmp_path, timeout=10)
    assert converted.returncode == 0
    audio = media.import_content("mix_audio", "mix.wav", wav.read_bytes())
    assets = {a.asset_id: a for a in (video, audio)}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(video, "clip_gain", gain=250)]
    low = renderer.render(draft, assets)
    low_onset, _, low_peak = signal_onsets(media, low, tmp_path, "low_gain")
    draft["tracks"][0]["clips"][0]["audio"]["gain_milli"] = 500
    middle = renderer.render(draft, assets)
    mid_onset, _, mid_peak = signal_onsets(media, middle, tmp_path, "mid_gain")
    assert 1.8 < mid_peak / low_peak < 2.2
    draft["tracks"][0]["clips"][0]["audio"]["gain_milli"] = 2000
    draft["tracks"][1]["clips"] = [clip(audio, "clip_extra", gain=2000)]
    mixed = renderer.render(draft, assets)
    mix_onset, _, mix_peak = signal_onsets(media, mixed, tmp_path, "mixed_gain")
    assert 0.9 < mix_peak <= 1
    assert abs(mid_onset - low_onset) < 0.01
    assert abs(mix_onset - mid_onset) < 0.01


def test_full_two_minute_twenty_clip_envelope(studio, tmp_path, record_property):
    media, renderer = studio
    path = tmp_path / "synthetic_1080p.mp4"
    generated = run_media([
        media.ffmpeg, "-v", "error", "-nostdin", "-n",
        "-f", "lavfi", "-i", "color=c=0x306080:s=1920x1080:r=30:d=6",
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
        "-pix_fmt", "yuv420p", str(path),
    ], cwd=tmp_path, timeout=120, kind="render")
    assert generated.returncode == 0
    asset = media.import_content("max_picture", "max.mp4", path.read_bytes())
    audio = source(media, "audio-pcm.wav")
    assets = {a.asset_id: a for a in (asset, audio)}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [
        clip(asset, f"clip_envelope_{index}", 6_000_000, start=index * 6_000_000)
        for index in range(20)
    ]
    draft["tracks"][1]["clips"] = [clip(audio, "clip_independent", start=119_500_000)]
    started = time.monotonic()
    result = renderer.render(draft, assets)
    elapsed = time.monotonic() - started
    record_property("render_seconds", round(elapsed, 3))
    assert result.frames == 3600 and result.has_audio
    assert elapsed < 120
    assert media._hash_file(asset.storage_path) == (asset.byte_length, asset.content_sha256)


@pytest.mark.parametrize("source_in,duration", [(0, 100_000), (900_000, 100_000)])
def test_selection_without_audio_packets_still_exports_silence(studio, tmp_path, source_in, duration):
    media, renderer = studio
    asset = sync_source(media, tmp_path, delayed=True)
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_silent_range", duration, source_in=source_in)]
    result = renderer.render(draft, assets)
    assert result.has_audio and result.frames == 3
    decoded = run_media([
        media.ffmpeg, "-v", "error", "-i", str(result.path), "-map", "0:a",
        "-af", "astats=metadata=1:reset=0,ametadata=print:key=lavfi.astats.Overall.Peak_level:file=-",
        "-f", "null", "-",
    ], cwd=result.path.parent, timeout=10)
    assert decoded.returncode == 0
    peaks = [float(line.split("=", 1)[1]) for line in decoded.stdout.splitlines() if "=" in line]
    assert peaks and max(peaks) < -60


def test_active_native_export_cancellation_releases_process_and_staging(studio, monkeypatch):
    import psutil
    from video_workbench.media import worker
    from video_workbench.media.proxy import ProxyRenderer

    media, renderer = studio
    asset = source(media, "cfr-h264.mp4")
    assets = {asset.asset_id: asset}
    draft = project(assets)
    draft["tracks"][0]["clips"] = [clip(asset, "clip_native_cancel", 2_000_000)]
    before = set(media.staging_root.iterdir())
    real_run, popen = renderer._run, worker.subprocess.Popen
    launchers, errors = [], []
    event = threading.Event()

    def paced(command, *args, **kwargs):
        if "-vf" in command:
            command = list(command)
            command.insert(command.index("-i"), "-re")
        return real_run(command, *args, **kwargs)

    def observe(command, **kwargs):
        process = popen(command, **kwargs)
        launchers.append(process)
        return process

    def execute():
        try:
            with execution_scope("job_native_render_cancel", event):
                renderer.render(draft, assets)
        except Exception as error:
            errors.append(error)

    monkeypatch.setattr(renderer, "_run", paced)
    monkeypatch.setattr(worker.subprocess, "Popen", observe)
    thread = threading.Thread(target=execute)
    thread.start()
    child = None
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and thread.is_alive():
            if launchers and launchers[0].poll() is None:
                candidates = psutil.Process(launchers[0].pid).children()
                native = [p for p in candidates if p.name().lower().startswith("ffmpeg")]
                if native and any(p.stat().st_size for p in media.staging_root.glob("stage_*/picture_*.mp4")):
                    child = native[0]
                    break
            time.sleep(0.01)
        assert child is not None
        assert renderer.runtime.leased(asset.storage_path)
        started = time.monotonic()
        event.set()
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert time.monotonic() - started < 5
        assert launchers[0].poll() is not None
        stop_deadline = time.monotonic() + 5
        native_stopped = False
        while time.monotonic() < stop_deadline:
            try:
                native_stopped = not child.is_running() or child.status() == psutil.STATUS_ZOMBIE
            except psutil.NoSuchProcess:
                native_stopped = True
            if native_stopped:
                break
            time.sleep(0.01)
        assert native_stopped
        assert len(errors) == 1 and isinstance(errors[0], MediaIngestError)
        assert errors[0].code == "job_cancelled"
        assert set(media.staging_root.iterdir()) == before
        assert not renderer.runtime._leases
        assert media._hash_file(asset.storage_path) == (asset.byte_length, asset.content_sha256)
        with ProxyRenderer(media).reservation():
            pass
    finally:
        event.set()
        thread.join(timeout=6)
        assert not thread.is_alive()
