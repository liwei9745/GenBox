"""Warm real-browser timing for the frozen two-minute auxiliary timeline."""

import hashlib
import json
import math
import platform
import subprocess

import psutil
from playwright.sync_api import expect

from test_video_workbench_browser import FIXTURES, KEY, api, wb
from test_video_workbench_projects import PROFILE
from video_workbench.assets import WORKSPACE_OWNER
from video_workbench.media.worker import run_media


def p95(values):
    return sorted(values)[math.ceil(len(values) * .95) - 1]


def test_warm_twenty_clip_open_and_one_hundred_visible_timeline_actions(wb, tmp_path):
    page, service, url, errors = wb
    generated = tmp_path / "synthetic-timeline-1080p.mp4"
    result = run_media([
        service.media.ffmpeg, "-v", "error", "-nostdin", "-n",
        "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=6",
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(generated),
    ], cwd=tmp_path, timeout=120, kind="render")
    assert result.returncode == 0
    sources = []
    for index, path in enumerate((generated, FIXTURES / "audio-pcm.wav")):
        response = page.request.post(
            url + "/api/video-workbench/imports",
            headers={"X-Admin-Key": KEY, "Origin": url},
            multipart={
                "request_id": f"timeline-performance-{index}",
                "files": {"name": path.name, "mimeType": "application/octet-stream", "buffer": path.read_bytes()},
            },
        )
        assert response.ok, response.text()
        assert response.json()["job"]["state"] == "succeeded", response.text()
        identity = response.json()["files"][0]["asset_id"]
        sources.append(api(page, url, "/assets/" + identity))
    video, audio = sources
    assert (video["metadata"]["width"], video["metadata"]["height"]) == (1920, 1080)
    document = api(page, url, "/projects", "post", {
        "title": "Synthetic 120-second timeline", "output_profile": PROFILE, "schema_version": 2,
    })
    document["asset_refs"] = [
        {"asset_id": asset["asset_id"], "kind": asset["kind"], "digest": asset["content_sha256"]}
        for asset in sources
    ]
    document["tracks"][0]["clips"] = [{
        "clip_id": f"clip_performance_{index:02d}", "asset_id": video["asset_id"],
        "source_in_us": 0, "source_out_us": 6000000, "duration_us": 6000000,
        "timeline_start_us": index * 6000000, "playback_rate": {"num": 1, "den": 1},
        "audio": None,
    } for index in range(20)]
    document["tracks"][1]["clips"] = [{
        "clip_id": "clip_performance_audio", "asset_id": audio["asset_id"],
        "source_in_us": 0, "source_out_us": 2000000, "duration_us": 2000000,
        "timeline_start_us": 118000000, "playback_rate": {"num": 1, "den": 1},
        "audio": {"muted": False, "gain_milli": 1000},
    }]
    document = api(page, url, "/projects/" + document["project_id"], "put", {
        "expected_revision": document["revision"], "document": document,
    })
    media_paths = [service.asset(WORKSPACE_OWNER, asset["asset_id"]).storage_path for asset in sources]
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in media_paths]
    page.locator("#wbRefreshAssets").click()
    expect(page.locator(".wb-asset")).to_have_count(2)
    page.locator("#wbOpen").click()
    page.locator("#wbOpenID").fill(document["project_id"])
    page.locator("#wbOpenID").press("Enter")
    expect(page.locator(".wb-clip")).to_have_count(21)
    expect(page.locator("#wbSave")).to_be_enabled()
    # An excluded complete selection warms original bytes, decode and server validation.
    page.locator(".wb-track").first.locator(".wb-clip").first.click()
    expect(page.locator("#wbPreview video")).to_be_visible(timeout=15000)
    page.wait_for_function("document.querySelector('#wbPreview video')?.readyState >= 2")
    measurements = page.evaluate("""async identity => {
        const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
        const ready = async (predicate, label) => {
            const start = performance.now();
            do {
                await frame();
                if (predicate()) { await frame(); return; }
            } while (performance.now() - start < 10000);
            throw new Error('Timed out awaiting real editor state: ' + label);
        };
        const visible = node => node && node.getClientRects().length > 0;
        const clips = () => [...document.querySelectorAll('.wb-track:first-child .wb-clip')];
        const order = () => clips().map(node => node.dataset.clipId).join(',');
        const enabled = id => {
            const node = document.getElementById(id);
            return visible(node) && !node.disabled;
        };
        const openSamples = [];
        for (let index = 0; index < 10; index++) {
            document.getElementById('wbOpen').click();
            const input = document.getElementById('wbOpenID');
            input.value = identity;
            input.dispatchEvent(new Event('input', {bubbles: true}));
            const confirm = [...document.querySelectorAll('.wb-dialog button')]
                .find(node => node.textContent === '打开工程');
            const start = performance.now();
            confirm.click();
            await ready(() => !document.querySelector('.wb-dialog') &&
                document.getElementById('wbProjectID').textContent === identity &&
                clips().length === 20 && enabled('wbSave') &&
                document.querySelectorAll('.wb-track:nth-child(2) .wb-clip').length === 1,
                'loaded twenty-clip controls');
            openSamples.push(performance.now() - start);
        }
        clips()[0].click();
        await ready(() => enabled('wbMoveRight') &&
            document.querySelector('#wbPreview video')?.readyState >= 2, 'source preview');
        document.querySelector('.wb-timeline').scrollIntoView({block: 'center'});
        await frame();
        const initial = order();
        const changed = initial.split(',');
        [changed[0], changed[1]] = [changed[1], changed[0]];
        const swapped = changed.join(',');
        const audioBefore = document.querySelector('.wb-track:nth-child(2)').textContent;
        const actions = [];
        for (let index = 0; index < 100; index++) {
            const step = index % 4;
            const id = ['wbMoveRight', 'wbUndo', 'wbRedo', 'wbUndo'][step];
            const expected = step === 0 || step === 2 ? swapped : initial;
            if (!enabled(id)) throw new Error('Action unexpectedly disabled: ' + id);
            const start = performance.now();
            document.getElementById(id).click();
            await ready(() => order() === expected && enabled('wbSave') &&
                document.getElementById('wbSaveState').textContent === '有未保存更改' &&
                visible(clips()[0]), id);
            const elapsed_ms = performance.now() - start;
            if (document.querySelector('.wb-track:nth-child(2)').textContent !== audioBefore)
                throw new Error('Independent audio moved');
            actions.push({index, action: id, elapsed_ms});
        }
        return {open_ms: openSamples, actions, final_order: order(),
            audio_text: audioBefore, browser: navigator.userAgent,
            logical_cpus: navigator.hardwareConcurrency,
            browser_memory_gib: navigator.deviceMemory ?? null};
    }""", document["project_id"])
    ffmpeg = subprocess.run(
        [service.media.ffmpeg, "-version"], capture_output=True, text=True, check=True, timeout=15,
    ).stdout.splitlines()[0]
    build = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=FIXTURES.parents[2],
        capture_output=True, text=True, check=True, timeout=15,
    ).stdout.strip()
    actions = [item["elapsed_ms"] for item in measurements["actions"]]
    report = {
        "scope": "Warm real API 120-second/20-picture-clip timeline with independent audio",
        "runtime": {
            "os": platform.platform(), "cpu": platform.processor(),
            "physical_cpu_count": psutil.cpu_count(logical=False),
            "logical_cpu_count": psutil.cpu_count(), "ram_bytes": psutil.virtual_memory().total,
            "python": platform.python_version(), "browser": page.context.browser.version,
            "ffmpeg": ffmpeg, "git_head": build, "viewport": page.viewport_size,
            "workbench_js_sha256": hashlib.sha256((FIXTURES.parents[2] / "static/js/workbench.js").read_bytes()).hexdigest(),
            "cache": "Warm process and OS files; one excluded open/decoded source selection; "
                     "10 real API opens then 100 DOM/rAF-timed actions, metadata requests and preview refresh remain enabled",
        },
        "source_sha256": before, "picture_clips": 20, "project_duration_us": 120000000,
        "open_max_ms": max(measurements["open_ms"]), "open_p95_ms": p95(measurements["open_ms"]),
        "action_p95_ms": p95(actions), "action_max_ms": max(actions),
        **measurements,
    }
    (tmp_path / "timeline-performance.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("WB-2 timeline performance: " + json.dumps(report))
    assert len(actions) == 100
    assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in media_paths] == before
    assert api(page, url, "/projects/" + document["project_id"]) == document
    assert report["open_max_ms"] <= 2000, report
    assert report["action_p95_ms"] <= 100, report
    assert not errors
