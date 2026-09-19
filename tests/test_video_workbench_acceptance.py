"""W1-5 reproducible local-shell measurements, not timeline benchmarks."""

import hashlib
import io
import json
import math
import platform
import shutil
import time

from PIL import Image
from playwright.sync_api import expect

from test_video_workbench_browser import FIXTURES, api, wb
from video_workbench.assets import WORKSPACE_OWNER


PROFILE = {
    "profile_id": "landscape_1080p_30",
    "canvas": {"width": 1920, "height": 1080},
    "fps": {"num": 30, "den": 1},
    "fit_mode": "contain",
}


def percentile95(values):
    return sorted(values)[math.ceil(len(values) * .95) - 1]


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
