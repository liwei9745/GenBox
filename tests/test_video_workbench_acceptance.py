"""W1-5 local shell, presented proxy frames and native cancellation evidence."""

import hashlib
import io
import json
import math
import platform
import shutil
import time

from PIL import Image
from playwright.sync_api import expect
import psutil
import pytest

from test_video_workbench_browser import FIXTURES, KEY, api, import_files, wb
from video_workbench.assets import WORKSPACE_OWNER
from video_workbench.media import worker


PROFILE = {
    "profile_id": "landscape_1080p_30",
    "canvas": {"width": 1920, "height": 1080},
    "fps": {"num": 30, "den": 1},
    "fit_mode": "contain",
}


def percentile95(values):
    return sorted(values)[math.ceil(len(values) * .95) - 1]


def test_warm_proxy_presented_frame_seek_measurements(wb, tmp_path):
    page, service, url, errors = wb
    source = FIXTURES / "cfr-vp9.webm"
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    entry = next(item for item in manifest["fixtures"] if item["path"] == source.name)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert digest == entry["sha256"].lower()
    import_files(page, source.name)
    page.locator(".wb-asset").click()
    expect(page.locator("#wbPreview img")).to_be_visible(timeout=15000)
    page.locator("#wbProxy").click()
    video = page.locator("#wbPreview video")
    expect(video).to_be_visible(timeout=25000)
    page.wait_for_function("document.querySelector('#wbPreview video')?.readyState >= 2")
    identity = api(page, url, "/assets")["items"][0]["asset_id"]
    derived = service.proxy(WORKSPACE_OWNER, identity)
    assert derived.path.is_file()
    # Frame callbacks prove presentation; seeked/currentTime alone do not.
    measurements = video.evaluate("""async video => {
        if (typeof video.requestVideoFrameCallback !== 'function')
            throw new Error('Presented-frame timing unavailable');
        video.pause();
        video.muted = true;
        const targets = Array.from({length: 30}, (_, i) =>
            (i % 2 === 0 ? 0.2 : 1.0) + (i % 5) * 0.12);
        const samples = [];
        const seek = target => new Promise((resolve, reject) => {
            const start = performance.now();
            let handle;
            const timer = setTimeout(() => {
                video.cancelVideoFrameCallback(handle);
                reject(new Error('Target frame was not presented within 5 seconds'));
            }, 5000);
            const presented = (now, metadata) => {
                if (Math.abs(metadata.mediaTime - target) <= 1 / 24 + 0.002) {
                    clearTimeout(timer);
                    resolve({target, presented: metadata.mediaTime,
                        elapsed_ms: performance.now() - start});
                } else handle = video.requestVideoFrameCallback(presented);
            };
            handle = video.requestVideoFrameCallback(presented);
            video.currentTime = target;
        });
        await seek(1.75);
        for (const target of targets) samples.push(await seek(target));
        return {duration: video.duration, samples};
    }""")
    values = [sample["elapsed_ms"] for sample in measurements["samples"]]
    report = {
        "scope": "30 warm presented-frame seeks in a real WB1 preview proxy; no timeline",
        "source_sha256": digest,
        "proxy_sha256": hashlib.sha256(derived.path.read_bytes()).hexdigest(),
        "runtime": {
            "os": platform.platform(), "python": platform.python_version(),
            "browser": page.context.browser.version, "viewport": page.viewport_size,
            "cache": "loaded blob proxy; one excluded warm seek",
        },
        **measurements, "p95_ms": percentile95(values),
    }
    (tmp_path / "w1-5-proxy-seek.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8",
    )
    print("W1-5 proxy seek: " + json.dumps(report))
    assert len(values) == 30
    assert report["p95_ms"] <= 500, report
    assert not errors


@pytest.mark.parametrize("sample", range(3))
def test_native_proxy_cancel_timing(wb, tmp_path, monkeypatch, sample):
    page, service, url, errors = wb
    import_files(page, "cfr-h264.mp4")
    identity = api(page, url, "/assets")["items"][0]["asset_id"]
    original = service.asset(WORKSPACE_OWNER, identity).storage_path
    original_digest = hashlib.sha256(original.read_bytes()).hexdigest()
    launchers = []
    popen = worker.subprocess.Popen
    proxy_run = service.proxies._run

    def observe_launch(command, *args, **kwargs):
        process = popen(command, *args, **kwargs)
        if str(worker._BOOTSTRAP) in command and "render" in command:
            launchers.append(process)
        return process

    def paced_render(command, cwd, *, render=False):
        if render:
            command = list(command)
            # Pace real decoding so even a fast host cancels active native work.
            command.insert(command.index("-i"), "-re")
        return proxy_run(command, cwd, render=render)

    monkeypatch.setattr(worker.subprocess, "Popen", observe_launch)
    monkeypatch.setattr(service.proxies, "_run", paced_render)
    started = page.request.post(
        url + "/api/video-workbench/assets/" + identity + "/proxy",
        headers={"X-Admin-Key": KEY, "Origin": url,
                 "X-Request-ID": f"cancel-timing-{sample}"},
    )
    assert started.status == 202
    job_id = started.json()["job"]["job_id"]
    cancel_url = url + "/api/video-workbench/jobs/" + job_id + "/cancel"
    child = None
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if launchers:
                assert launchers[0].poll() is None
                children = psutil.Process(launchers[0].pid).children()
                natives = [process for process in children
                           if process.name().lower().startswith("ffmpeg")]
                partials = list(service.media.staging_root.rglob(".proxy-*.mp4"))
                if natives and any(path.stat().st_size > 0 for path in partials):
                    child = natives[0]
                    break
            time.sleep(.01)
        assert child is not None, "No active native encoder with output observed"
        assert child.is_running()
        assert service.runtime.leased(original)
        start = time.perf_counter()
        response = page.request.post(
            cancel_url, headers={"X-Admin-Key": KEY, "Origin": url},
        )
        ack_ms = (time.perf_counter() - start) * 1000
        assert response.ok
        assert response.json()["job"]["state"] in {"cancel_requested", "cancelled"}
        stopped_ms = None
        terminal = None
        active = True
        while time.perf_counter() - start < 5:
            try:
                native_stopped = not child.is_running() or child.status() == psutil.STATUS_ZOMBIE
            except psutil.NoSuchProcess:
                native_stopped = True
            if stopped_ms is None and native_stopped and launchers[0].poll() is not None:
                stopped_ms = (time.perf_counter() - start) * 1000
            terminal = service.job(WORKSPACE_OWNER, job_id)
            with service.runtime.lock:
                active = job_id in service._active
            # The projection can precede cleanup completion by one read.
            if stopped_ms is not None and not active and terminal["job"]["state"] == "cancelled":
                break
            time.sleep(.01)
        settled_ms = (time.perf_counter() - start) * 1000
        report = {
            "scope": "loopback HTTP cancel of real paced FFmpeg proxy with owned process observation",
            "sample": sample, "source_sha256": original_digest,
            "ack_ms": ack_ms, "native_stop_ms": stopped_ms, "settled_ms": settled_ms,
            "state": terminal["job"]["state"], "python": platform.python_version(),
            "os": platform.platform(),
        }
        (tmp_path / "w1-5-cancel-timing.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8",
        )
        print("W1-5 cancellation: " + json.dumps(report))
        assert ack_ms <= 1000, report
        assert stopped_ms is not None and stopped_ms <= 5000, report
        assert not active and terminal["job"]["state"] == "cancelled", report
        assert not service.runtime.leased(original)
        assert not list(service.media.staging_root.rglob(".proxy-*.mp4"))
        assert hashlib.sha256(original.read_bytes()).hexdigest() == original_digest
        with service.proxies.reservation():
            pass
        assert worker._RENDER_SLOT.acquire(blocking=False)
        worker._RENDER_SLOT.release()
        assert not errors
    finally:
        service.cancel(WORKSPACE_OWNER, job_id)
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            with service.runtime.lock:
                active = job_id in service._active
            if not active:
                break
            time.sleep(.02)
        assert not active, "Owned job still active during measurement teardown"


def test_warm_project_shell_and_lazy_library_measurements(wb, tmp_path):
    page, service, url, errors = wb
    files = []
    digests = []
    for index in range(20):
        image = Image.new("RGB", (1920, 1080), (index * 11, 80, 160))
        payload = io.BytesIO()
        image.save(payload, format="PNG", optimize=False, compress_level=6)
        content = payload.getvalue()
        files.append((f"synthetic-{index:02}.png", content))
        digests.append(hashlib.sha256(content).hexdigest())
        (service.gallery / f"performance-{index:02}.png").write_bytes(content)
    for batch in range(2):
        result = service.import_files(
            WORKSPACE_OWNER, f"acceptance-pictures-{batch}",
            files[batch * 10:(batch + 1) * 10],
        )
        assert result["job"]["state"] == "succeeded"
    audio = (FIXTURES / "audio-pcm.wav").read_bytes()
    result = service.import_files(
        WORKSPACE_OWNER, "acceptance-audio", [("audio.wav", audio)],
    )
    assert result["job"]["state"] == "succeeded"
    digests.append(hashlib.sha256(audio).hexdigest())
    assets = api(page, url, "/assets?limit=50")["items"]
    assert len(assets) == 21
    document = api(page, url, "/projects", "post", {
        "title": "Synthetic 21-reference shell", "output_profile": PROFILE,
    })
    document["asset_refs"] = [
        {"asset_id": asset["asset_id"], "kind": asset["kind"],
         "digest": asset["content_sha256"]} for asset in assets
    ]
    saved = api(page, url, "/projects/" + document["project_id"], "put", {
        "expected_revision": document["revision"], "document": document,
    })
    assert all(track["clips"] == [] for track in saved["tracks"])
    samples = []
    # First open warms browser, filesystem and bounded metadata validation caches.
    for iteration in range(11):
        page.locator("#wbNew").click()
        page.locator("#wbOpen").click()
        page.locator("#wbOpenID").fill(saved["project_id"])
        start = time.perf_counter()
        page.locator(".wb-dialog").get_by_role("button", name="打开工程", exact=True).click()
        expect(page.locator("#wbRefCount")).to_have_text("21")
        expect(page.locator("#wbProjectTitle")).to_be_enabled()
        expect(page.locator("#wbSaveState")).to_have_text("已保存")
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        elapsed = (time.perf_counter() - start) * 1000
        if iteration:
            samples.append(round(elapsed, 2))
    assert max(samples) < 2000, samples

    previews = []
    page.on("request", lambda request: previews.append(request.url)
            if request.url.endswith("/library/preview") else None)
    for index in range(20, 40):
        shutil.copyfile(FIXTURES / "still.png", service.gallery / f"performance-{index:02}.png")
    list_samples = []
    for iteration in range(6):
        start = time.perf_counter()
        page.locator("#wbLibrary").click()
        expect(page.locator(".wb-library-item")).to_have_count(20)
        elapsed = (time.perf_counter() - start) * 1000
        if iteration:
            list_samples.append(round(elapsed, 2))
        assert previews == []
        page.keyboard.press("Escape")
        expect(page.locator("#wbLibrary")).to_be_focused()
    page.locator("#wbLibrary").click()
    expect(page.locator(".wb-library-item")).to_have_count(20)
    page.locator(".wb-library-item").first.click()
    expect(page.locator("#wbLibraryRegister")).to_be_enabled()
    assert len(previews) == 1
    page.keyboard.press("Escape")
    report = {
        "scope": "WB1 project shell only; no timeline clips, seek or export",
        "runtime": {
            "os": platform.system(), "release": platform.release(),
            "python": platform.python_version(),
            "browser": page.context.browser.version,
            "viewport": page.viewport_size,
            "cache": "warm after one unmeasured iteration; no provider discovery",
        },
        "fixtures": {
            "recipe": "20 RGB 1920x1080 PNG: (index*11,80,160), compression=6; manifest audio-pcm.wav",
            "sha256": digests, "project_references": 21, "timeline_clips": 0,
            "library_candidates": 42, "page_size": 20,
        },
        "warm_open_ms": samples,
        "warm_open_p95_ms": percentile95(samples),
        "library_page_ms": list_samples,
        "library_page_p95_ms": percentile95(list_samples),
        "unselected_preview_requests": 0,
        "selected_preview_requests": len(previews),
    }
    (tmp_path / "w1-5-shell-measurements.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8",
    )
    print("W1-5 measurements: " + json.dumps(report))
    assert not errors
