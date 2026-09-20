"""Real local API browser journeys using synthetic media and isolated storage."""

from contextlib import contextmanager
from pathlib import Path
import socket
import threading
import time
import re
import shutil

import pytest
from playwright.sync_api import expect, sync_playwright
import uvicorn

from scripts.workbench_lab import create_lab


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "video_workbench"
KEY = "synthetic-workbench-browser-key"


@contextmanager
def running_lab(root, *, dev_no_login=False):
    app = create_lab(root, KEY, dev_no_login=dev_no_login)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    # Bound connection draining without skipping the router's lifespan close.
    server = uvicorn.Server(uvicorn.Config(
        app,
        access_log=False,
        log_level="error",
        timeout_graceful_shutdown=1,
    ))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(.02)
        assert server.started, "Synthetic workbench server did not start"
        yield f"http://127.0.0.1:{sock.getsockname()[1]}", app.state.workbench_service
    finally:
        server.should_exit = True
        thread.join(timeout=20)
        sock.close()
        app.state.workbench_service.close()
        assert not thread.is_alive(), "Synthetic workbench server did not stop"


@pytest.fixture
def wb(tmp_path):
    with running_lab(tmp_path) as (url, service), sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.add_init_script("""(() => {
            const create = URL.createObjectURL.bind(URL), revoke = URL.revokeObjectURL.bind(URL);
            window.wbLiveURLs = new Set();
            URL.createObjectURL = blob => { const url = create(blob); wbLiveURLs.add(url); return url; };
            URL.revokeObjectURL = url => { wbLiveURLs.delete(url); revoke(url); };
        })();""")
        # A failed test must never access a provider or remote CDN.
        page.route("**/*", lambda route: route.continue_()
                   if route.request.url.startswith(url + "/")
                   else route.abort())
        errors = []
        page.on("pageerror", lambda error: errors.append(error.stack))
        page.goto(url + "/#/workbench", wait_until="domcontentloaded")
        login(page)
        yield page, service, url, errors
        browser.close()


def test_lab_shutdown_runs_router_lifespan_before_fallback_close(tmp_path, monkeypatch):
    from urllib.request import Request, urlopen

    closed_by = []
    with running_lab(tmp_path) as (url, service):
        close = service.close

        def recorded_close():
            close()
            closed_by.append(threading.get_ident())

        monkeypatch.setattr(service, "close", recorded_close)
        with urlopen(Request(url + "/api/video-workbench/assets",
                             headers={"X-Admin-Key": KEY}), timeout=15) as response:
            assert response.status == 200
    assert len(closed_by) == 2
    assert closed_by[0] != threading.get_ident()
    assert closed_by[1] == threading.get_ident()


def login(page):
    expect(page.locator("#loginPage")).to_be_visible()
    page.evaluate("""() => {
        window.wbLoginComplete = false;
        window.addEventListener('genbox-authenticated', () => {
            window.wbLoginComplete = true;
        }, {once: true});
    }""")
    page.locator("#loginKeyInput").fill(KEY)
    page.locator('#loginPage button').click()
    page.wait_for_function("window.wbLoginComplete === true")
    expect(page.locator("#loginPage")).not_to_be_visible()
    expect(page.locator("#pageWorkbench")).to_be_visible()


def test_loopback_dev_workbench_opens_without_key(tmp_path):
    with running_lab(tmp_path, dev_no_login=True) as (url, _), sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.route("**/*", lambda route: route.continue_()
                       if route.request.url.startswith(url + "/") else route.abort())
            page.goto(url + "/#/workbench")
            expect(page.locator("#loginPage")).not_to_be_visible()
            expect(page.locator("#pageWorkbench")).to_be_visible()
            expect(page.locator("#wbAuth")).not_to_be_visible()
            assert page.evaluate("window._adminKey") == ""
            import_files(page, "still.png")
            expect(page.locator(".wb-asset")).to_have_count(1)
            save(page, "Local DEV without login")
            assert KEY not in page.evaluate("JSON.stringify(localStorage)+JSON.stringify(sessionStorage)")
        finally:
            browser.close()


def test_workbench_route_and_memory_only_login(wb):
    page, _, _, errors = wb
    assert page.url.endswith("#/workbench")
    expect(page.locator("#pageWorkbench h1")).to_have_text("AI 视频导演工作台")
    expect(page.locator("#navWorkbench .nav-label")).to_have_text("AI 视频导演")
    expect(page.locator("#navWorkbench")).to_have_attribute("aria-label", "AI 视频导演工作台")
    expect(page.locator('.dock-item[data-page="workbench"]')).to_have_attribute(
        "title", "AI 视频导演工作台")
    assert page.evaluate("window._adminKey") == KEY
    assert KEY not in page.evaluate("JSON.stringify(localStorage)")
    assert KEY not in page.evaluate("JSON.stringify(sessionStorage)")
    assert page.locator("#loginKeyInput").input_value() == ""
    assert page.evaluate("""() => {
        const first = precisionWorkflowHistoryCalendarState();
        return first.anchor instanceof Date &&
            first === precisionWorkflowHistoryCalendarState() &&
            typeof precisionWorkflowHistoryCalendarState === 'function';
    }""")
    page.evaluate("switchNav('video', document.getElementById('navVideo'))")
    expect(page.locator("#pageVideo")).to_be_visible()
    expect(page.locator("#pageWorkbench")).not_to_be_visible()
    page.evaluate("switchNav('workbench', document.getElementById('navWorkbench'))")
    expect(page.locator("#pageWorkbench")).to_be_visible()
    expect(page.locator("#pageVideo")).not_to_be_visible()
    assert not errors


def api(page, url, path, method="get", data=None):
    response = page.request.fetch(url + "/api/video-workbench" + path, method=method,
                                  headers={"X-Admin-Key": KEY, "Origin": url}, data=data)
    assert response.ok, response.text()
    return response.json()


def import_files(page, *names):
    page.locator("#wbFileInput").set_input_files([str(FIXTURES / name) for name in names])
    expect(page.locator("#wbJobList")).to_contain_text("已导入", timeout=20000)


def save(page, title):
    page.locator("#wbProjectTitle").fill(title)
    page.locator("#wbSave").click()
    expect(page.locator("#wbSaveState")).to_have_text("已保存", timeout=15000)
    return page.locator("#wbProjectID").inner_text()


def test_import_preview_place_save_and_refresh(wb, tmp_path):
    page, _, url, errors = wb
    imports = []
    page.on("request", lambda request: imports.append(request.url)
            if request.method == "POST" and request.url.endswith("/imports") else None)
    import_files(page, "still.png", "cfr-h264.mp4", "audio-pcm.wav")
    expect(page.locator(".wb-asset")).to_have_count(3, timeout=20000)
    for kind, media in [("image", "img"), ("video", "video"), ("audio", "audio")]:
        asset = next(item for item in api(page, url, "/assets")["items"] if item["kind"] == kind)
        page.locator(f'.wb-asset[data-asset-id="{asset["asset_id"]}"]').click()
        expect(page.locator("#wbPreview " + media)).to_be_visible(timeout=15000)
        if kind == "image":
            expect(page.locator("#wbPreview img")).to_have_js_property("naturalWidth", asset["metadata"]["width"])
        page.locator("#wbAddAsset").click()
    expect(page.locator("#wbRefCount")).to_have_text("3")
    identity = save(page, "Synthetic browser project")
    doc = api(page, url, "/projects/" + identity)
    assert len(doc["asset_refs"]) == 3
    assert all(track["clips"] == [] for track in doc["tracks"])
    assert doc["candidate_refs"] == []
    assert len(imports) == 1
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbProjectID")).to_have_text(identity, timeout=15000)
    expect(page.locator("#wbRefCount")).to_have_text("3")
    expect(page.locator("#wbProjectTitle")).to_have_value("Synthetic browser project")
    assert len(imports) == 1
    page.screenshot(path=str(tmp_path / "saved-project.png"))
    assert not errors


def test_library_is_lazy_explicit_and_dismissible(wb):
    page, _, url, errors = wb
    previews, registrations = [], []
    def record(request):
        if request.url.endswith("/library/preview"):
            previews.append(request)
        if request.url.endswith("/library") and request.method == "POST":
            registrations.append(request.post_data_json)
    page.on("request", record)
    page.locator("#wbLibrary").click()
    expect(page.locator(".wb-library-item")).to_have_count(2)
    assert previews == registrations == []
    page.keyboard.press("Escape")
    expect(page.locator(".wb-dialog")).to_have_count(0)
    expect(page.locator("#wbLibrary")).to_be_focused()
    page.locator("#wbLibrary").click()
    page.locator(".wb-library-item").filter(has_text="synthetic-still").click()
    expect(page.locator("#wbLibraryRegister")).to_be_enabled(timeout=15000)
    expect(page.locator(".wb-library-preview img")).to_be_visible()
    assert len(previews) == 1 and not registrations
    assert api(page, url, "/assets")["items"] == []
    page.locator("#wbLibraryRegister").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    expect(page.locator(".wb-asset")).to_have_count(1)
    assert len(registrations) == 1
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", registrations[0]["expected_sha256"])
    assert registrations[0]["library_item_id"] == "synthetic-still"
    assert not errors


def test_conflict_keeps_draft_and_save_as_preserves_remote(wb):
    page, _, url, errors = wb
    identity = save(page, "Initial")
    newer = api(page, url, "/projects/" + identity)
    newer["title"] = "Saved elsewhere"
    remote = api(page, url, "/projects/" + identity, "put",
                 {"expected_revision": newer["revision"], "document": newer})
    page.locator("#wbProjectTitle").fill("Local draft")
    page.locator("#wbSave").click()
    expect(page.locator("#wbConflict")).to_be_visible()
    expect(page.locator("#wbProjectTitle")).to_have_value("Local draft")
    page.locator("#wbConflictSaveAs").click()
    expect(page.locator("#wbSaveState")).to_have_text("已保存", timeout=15000)
    copy_id = page.locator("#wbProjectID").inner_text()
    assert copy_id != identity
    assert api(page, url, "/projects/" + identity) == remote
    assert api(page, url, "/projects/" + copy_id)["title"] == "Local draft"
    assert not errors


@pytest.mark.parametrize("conflicting", [False, True])
def test_save_as_keeps_api_created_video_segments(wb, conflicting):
    page, _, url, errors = wb
    import_files(page, "cfr-h264.mp4")
    expect(page.locator(".wb-asset")).to_have_count(1)
    page.locator(".wb-asset").click()
    expect(page.locator("#wbAddAsset")).to_be_enabled()
    page.locator("#wbAddAsset").click()
    # Keep this legacy journey explicitly on schema 1. New UI projects use
    # schema 2 so they can host still/audio clips; this case verifies that
    # schema-1 save-as remains compatible for older callers.
    asset = api(page, url, "/assets")["items"][0]
    doc = api(page, url, "/projects", "post", {
        "title": "Source segment project", "output_profile": {
            "profile_id": "landscape_1080p_30",
            "canvas": {"width": 1920, "height": 1080},
            "fps": {"num": 30, "den": 1}, "fit_mode": "contain",
        }, "schema_version": 1,
    })
    doc["asset_refs"] = [{
        "asset_id": asset["asset_id"], "kind": "video",
        "digest": asset["content_sha256"],
    }]
    doc = api(page, url, "/projects/" + doc["project_id"], "put", {
        "expected_revision": doc["revision"], "document": doc,
    })
    identity = doc["project_id"]
    page.locator("#wbOpen").click()
    page.locator("#wbOpenID").fill(identity)
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("dialog button", has_text="打开工程").click()
    expect(page.locator("#wbProjectID")).to_have_text(identity, timeout=15000)
    expect(page.locator("#wbRevision")).to_have_text(str(doc["revision"]), timeout=15000)
    doc = api(page, url, "/projects/" + identity)
    doc["tracks"][0]["clips"] = [{
        "clip_id": "clip_browser_synthetic", "asset_id": doc["asset_refs"][0]["asset_id"],
        "source_in_us": 100_000, "source_out_us": 1_000_000,
        "timeline_start_us": 0, "duration_us": 900_000,
        "playback_rate": {"num": 1, "den": 1},
    }]
    source = api(page, url, "/projects/" + identity, "put",
                 {"expected_revision": doc["revision"], "document": doc})
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbRevision")).to_have_text(str(source["revision"]), timeout=15000)
    retained_tracks = source["tracks"]
    if conflicting:
        source["title"] = "Concurrent source edit"
        source["tracks"][0]["clips"][0].update(source_in_us=200_000, duration_us=800_000)
        source = api(page, url, "/projects/" + identity, "put",
                     {"expected_revision": source["revision"], "document": source})
        # Recover the browser's loaded draft, not the newer server interval.
        retained_tracks = doc["tracks"]
        page.locator("#wbProjectTitle").fill("Local segment draft")
        page.locator("#wbSave").click()
        expect(page.locator("#wbConflict")).to_be_visible()
        page.locator("#wbConflictSaveAs").click()
    else:
        page.locator("#wbSaveAs").click()
    expect(page.locator("#wbSaveState")).to_have_text("已保存", timeout=15000)
    copy_id = page.locator("#wbProjectID").inner_text()
    assert copy_id != identity
    copied = api(page, url, "/projects/" + copy_id)
    assert copied["tracks"] == retained_tracks
    assert copied["asset_refs"] == doc["asset_refs"]
    assert api(page, url, "/projects/" + identity) == source
    assert not errors


def test_schema2_save_as_retains_version_audio_and_source_project(wb):
    page, _, url, errors = wb
    import_files(page, "av-aac.mp4")
    expect(page.locator(".wb-asset")).to_have_count(1)
    asset = api(page, url, "/assets")["items"][0]
    profile = {
        "profile_id": "landscape_1080p_30", "canvas": {"width": 1920, "height": 1080},
        "fps": {"num": 30, "den": 1}, "fit_mode": "contain",
    }
    doc = api(page, url, "/projects", "post", {
        "title": "Version two audio", "output_profile": profile, "schema_version": 2,
    })
    doc["asset_refs"] = [{
        "asset_id": asset["asset_id"], "kind": "video", "digest": asset["content_sha256"],
    }]
    doc["tracks"][0]["clips"] = [{
        "clip_id": "clip_browser_audio", "asset_id": asset["asset_id"],
        "source_in_us": 0, "source_out_us": 1_000_000,
        "timeline_start_us": 0, "duration_us": 1_000_000,
        "playback_rate": {"num": 1, "den": 1}, "audio": {"muted": True, "gain_milli": 600},
    }]
    source = api(page, url, "/projects/" + doc["project_id"], "put",
                 {"expected_revision": doc["revision"], "document": doc})
    page.locator("#wbOpen").click()
    page.locator("#wbOpenID").fill(source["project_id"])
    page.locator("#wbOpenID").press("Enter")
    expect(page.locator("#wbProjectID")).to_have_text(source["project_id"], timeout=15000)
    page.locator("#wbSaveAs").click()
    expect(page.locator("#wbSaveState")).to_have_text("已保存", timeout=15000)
    copy_id = page.locator("#wbProjectID").inner_text()
    assert copy_id != source["project_id"]
    copied = api(page, url, "/projects/" + copy_id)
    assert copied["schema_version"] == 2
    assert copied["tracks"] == source["tracks"]
    assert copied["asset_refs"] == source["asset_refs"]
    assert api(page, url, "/projects/" + source["project_id"]) == source
    assert not errors


def test_missing_reference_survives_reopen_and_rename(wb):
    page, service, url, errors = wb
    import_files(page, "still.png")
    expect(page.locator(".wb-asset")).to_have_count(1)
    page.locator(".wb-asset").click()
    expect(page.locator("#wbAddAsset")).to_be_enabled()
    page.locator("#wbAddAsset").click()
    identity = save(page, "Before missing")
    doc = api(page, url, "/projects/" + identity)
    from video_workbench.assets import WORKSPACE_OWNER
    asset = service.asset(WORKSPACE_OWNER, doc["asset_refs"][0]["asset_id"])
    # This is this test's own temporary synthetic copy, never a library original.
    asset.storage_path.unlink()
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator(".wb-missing")).to_have_text("素材缺失", timeout=15000)
    save(page, "After missing")
    assert api(page, url, "/projects/" + identity)["asset_refs"] == doc["asset_refs"]
    assert not errors


@pytest.mark.parametrize("width,height", [(1440, 900), (1114, 994), (1024, 768), (390, 844)])
def test_responsive_keyboard_and_preview_bounds(wb, tmp_path, width, height):
    page, _, _, errors = wb
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#wbSave")).to_be_visible()
    expect(page.locator("#wbPreview")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    preview = page.locator("#wbPreview").bounding_box()
    assert preview["width"] >= (320 if width > 390 else 260)
    assert preview["height"] >= 180
    # Accessible panel buttons are used on mobile instead of hidden desktop actions.
    if width == 390:
        page.locator('button[data-panel="assets"]').click()
    page.locator("#wbLibrary").focus()
    page.keyboard.press("Enter")
    expect(page.locator(".wb-library-item")).to_have_count(2)
    assert page.locator(".wb-dialog").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    page.keyboard.press("Escape")
    expect(page.locator("#wbLibrary")).to_be_focused()
    if width == 390:
        page.locator('button[data-panel="preview"]').click()
    page.screenshot(path=str(tmp_path / f"workbench-{width}x{height}.png"))
    assert not errors


@pytest.mark.parametrize("next_action", ["new", "open"])
def test_content_disappearing_after_metadata_disables_add(wb, next_action):
    page, service, url, errors = wb
    project_id = save(page, "Empty project")
    import_files(page, "still.png")
    expect(page.locator(".wb-asset")).to_have_count(1)
    identity = api(page, url, "/assets")["items"][0]["asset_id"]
    from video_workbench.assets import WORKSPACE_OWNER
    original = service.asset(WORKSPACE_OWNER, identity).storage_path
    def remove_before_content(route):
        original.unlink()
        route.continue_()
    page.route("**/assets/" + identity + "/content", remove_before_content)
    page.locator(".wb-asset").click()
    expect(page.locator("#wbPreview")).to_contain_text("不存在", timeout=15000)
    expect(page.locator("#wbAddAsset")).to_be_disabled()
    expect(page.locator("#wbRefCount")).to_have_text("0")
    if next_action == "new":
        page.locator("#wbNew").click()
    else:
        page.locator("#wbOpen").click()
        page.locator("#wbOpenID").fill(project_id)
        page.locator(".wb-dialog").get_by_role("button", name="打开工程", exact=True).click()
        expect(page.locator("#wbSaveState")).to_have_text("已保存")
    expect(page.locator("#wbAddAsset")).to_be_disabled()
    expect(page.locator("#wbRefCount")).to_have_text("0")
    assert not errors


def test_library_content_changed_after_metadata_disables_add(wb):
    page, service, url, errors = wb
    page.locator("#wbLibrary").click()
    page.locator(".wb-library-item").filter(has_text="synthetic-still").click()
    expect(page.locator("#wbLibraryRegister")).to_be_enabled(timeout=15000)
    page.locator("#wbLibraryRegister").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    expect(page.locator(".wb-asset")).to_have_count(1)
    identity = api(page, url, "/assets")["items"][0]["asset_id"]
    def replace_before_content(route):
        from PIL import Image
        Image.new("RGB", (320, 180), (30, 140, 50)).save(service.gallery / "synthetic-still.png")
        route.continue_()

    page.route("**/assets/" + identity + "/content", replace_before_content)
    page.locator(".wb-asset").click()
    expect(page.locator("#wbPreview")).to_contain_text("变化", timeout=15000)
    expect(page.locator("#wbAddAsset")).to_be_disabled()
    expect(page.locator("#wbRefCount")).to_have_text("0")
    identity = save(page, "Changed library source")
    assert api(page, url, "/projects/" + identity)["asset_refs"] == []
    assert not errors


def test_partial_batch_keeps_success_and_reports_bad_file(wb):
    page, _, url, errors = wb
    import_files(page, "still.png", "corrupt.mp4")
    expect(page.locator(".wb-asset")).to_have_count(1)
    expect(page.locator("#wbJobList")).to_contain_text("corrupt.mp4")
    expect(page.locator(".wb-file-result.wb-error-text")).to_have_count(1)
    assert len(api(page, url, "/assets")["items"]) == 1
    assert page.locator('#pageWorkbench [role="progressbar"][aria-valuenow]').count() == 0
    assert not errors


def test_preview_object_urls_released_on_selection_and_exit(wb):
    page, _, url, errors = wb
    import_files(page, "still.png", "cfr-h264.mp4")
    expect(page.locator(".wb-asset")).to_have_count(2)
    for asset in api(page, url, "/assets")["items"]:
        page.locator(f'.wb-asset[data-asset-id="{asset["asset_id"]}"]').click()
        expect(page.locator("#wbPreview img, #wbPreview video")).to_be_visible(timeout=15000)
        assert page.evaluate("wbLiveURLs.size") == 1
    page.evaluate("switchNav('video', document.getElementById('navVideo'))")
    assert page.evaluate("wbLiveURLs.size") == 0
    assert page.locator("#wbPreview video").count() == 0
    assert not errors


def test_proxy_completes_and_uses_authenticated_local_preview(wb):
    page, _, url, errors = wb
    import_files(page, "cfr-vp9.webm")
    expect(page.locator(".wb-asset")).to_have_count(1)
    page.locator(".wb-asset").click()
    expect(page.locator("#wbPreview img")).to_be_visible(timeout=15000)
    page.locator("#wbProxy").click()
    expect(page.locator("#wbPreview video")).to_be_visible(timeout=25000)
    identity = api(page, url, "/assets")["items"][0]["asset_id"]
    response = page.request.get(url + "/api/video-workbench/assets/" + identity + "/proxy",
                                headers={"X-Admin-Key": KEY})
    assert response.ok
    assert response.headers["content-type"] == "video/mp4"
    assert not errors


def test_refresh_reattaches_active_job_without_reimport(wb, monkeypatch):
    page, service, _, errors = wb
    entered, release = threading.Event(), threading.Event()
    original = service.media.probe
    def held_probe(*args, **kwargs):
        entered.set()
        assert release.wait(15)
        return original(*args, **kwargs)
    monkeypatch.setattr(service.media, "probe", held_probe)
    imports = []
    page.on("request", lambda request: imports.append(request.url)
            if request.method == "POST" and request.url.endswith("/imports") else None)
    try:
        page.locator("#wbFileInput").set_input_files(str(FIXTURES / "still.png"))
        expect(page.locator(".wb-job")).to_have_count(1)
        assert entered.wait(2)
        job_id = page.locator(".wb-job").get_attribute("data-job-id")
        page.reload(wait_until="domcontentloaded")
        login(page)
        expect(page.locator(f'.wb-job[data-job-id="{job_id}"]')).to_be_visible()
        assert len(imports) == 1
    finally:
        release.set()
    expect(page.locator(".wb-asset")).to_have_count(1, timeout=20000)
    assert len(imports) == 1
    assert not errors


def test_lost_accepted_import_response_never_replays_after_refresh(wb):
    page, _, url, errors = wb
    requests = []
    page.on("request", lambda request: requests.append(request.url)
            if request.method == "POST" and request.url.endswith("/imports") else None)

    page.evaluate("""() => {
        const original = window.fetch;
        window.fetch = async (...args) => {
            const response = await original(...args);
            if (String(args[0]).endsWith('/imports')) {
                window.acceptedImportJob = (await response.clone().json()).job.job_id;
                throw new TypeError('Synthetic lost response');
            }
            return response;
        };
    }""")
    page.locator("#wbFileInput").set_input_files(str(FIXTURES / "still.png"))
    expect(page.locator("#wbNotice")).to_contain_text("结果可能已保存")
    accepted = page.evaluate("window.acceptedImportJob")
    assert accepted and len(requests) == 1
    assert page.evaluate("localStorage.getItem('genbox.workbench.v1.jobs')") is None
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator(".wb-asset")).to_have_count(1, timeout=15000)
    expect(page.locator(".wb-job")).to_have_count(0)
    assert len(requests) == 1
    assert api(page, url, "/jobs/" + accepted)["job"]["state"] == "succeeded"
    assert not errors


def test_import_cancel_is_visible_and_does_not_publish(wb, monkeypatch):
    page, service, url, errors = wb
    entered, release = threading.Event(), threading.Event()
    original = service.media.probe

    def held_probe(*args, **kwargs):
        entered.set()
        assert release.wait(15)
        return original(*args, **kwargs)

    monkeypatch.setattr(service.media, "probe", held_probe)
    try:
        page.locator("#wbFileInput").set_input_files(str(FIXTURES / "still.png"))
        expect(page.locator(".wb-job")).to_have_count(1)
        assert entered.wait(2)
        with page.expect_response(lambda response: response.url.endswith("/cancel")) as cancelled:
            page.locator(".wb-job").get_by_role("button", name="取消", exact=True).click()
        assert cancelled.value.ok
        assert cancelled.value.json()["job"]["state"] == "cancel_requested"
    finally:
        release.set()
    expect(page.locator(".wb-job")).to_contain_text("已取消", timeout=20000)
    expect(page.locator(".wb-asset")).to_have_count(0)
    assert api(page, url, "/assets")["items"] == []
    assert not errors


def test_delayed_cleanup_failure_remains_polled_and_visible(wb, monkeypatch):
    from video_workbench.media.ingest import _fail

    page, service, _, errors = wb
    entered, release = threading.Event(), threading.Event()
    original = service.media.cleanup_staged

    def delayed_failure(staged):
        entered.set()
        assert release.wait(15)
        raise _fail("cleanup_pending", "cleanup", retryable=True)

    monkeypatch.setattr(service.media, "cleanup_staged", delayed_failure)
    try:
        page.locator("#wbFileInput").set_input_files(str(FIXTURES / "still.png"))
        expect(page.locator(".wb-job")).to_have_count(1)
        assert entered.wait(2)
        expect(page.locator(".wb-job")).to_contain_text("清理暂存", timeout=5000)
        expect(page.locator(".wb-job")).not_to_contain_text("已完成")
    finally:
        release.set()
    try:
        expect(page.locator(".wb-job")).to_contain_text("失败", timeout=15000)
        expect(page.locator(".wb-file-result.wb-error-text")).to_have_count(1)
        expect(page.locator(".wb-asset")).to_have_count(1)
        assert not errors
    finally:
        monkeypatch.setattr(service.media, "cleanup_staged", original)
        for staged in tuple(service.media._issued.values()):
            original(staged)


def test_library_cannot_switch_candidate_during_registration(wb, monkeypatch):
    page, service, _, errors = wb
    entered, release = threading.Event(), threading.Event()
    original = service.register_library
    registrations = []

    def held_registration(*args, **kwargs):
        registrations.append(kwargs["library_item_id"])
        entered.set()
        assert release.wait(15)
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "register_library", held_registration)
    page.locator("#wbLibrary").click()
    page.locator(".wb-library-item").filter(has_text="synthetic-still").click()
    expect(page.locator("#wbLibraryRegister")).to_be_enabled(timeout=15000)
    try:
        page.locator("#wbLibraryRegister").click()
        assert entered.wait(2)
        page.locator(".wb-library-item").filter(has_text="synthetic-video").click()
        expect(page.locator(".wb-library-preview")).to_contain_text("synthetic-still")
        expect(page.locator("#wbLibraryRegister")).to_be_disabled()
        assert registrations == ["synthetic-still"]
    finally:
        release.set()
    expect(page.locator(".wb-dialog")).to_have_count(0, timeout=15000)
    expect(page.locator(".wb-asset")).to_have_count(1)
    assert not errors


def test_explicit_open_and_discard_cancel_keep_draft(wb):
    page, _, _, errors = wb
    identity = save(page, "Saved title")
    page.locator("#wbProjectTitle").fill("Unsaved title")
    page.locator("#wbOpen").click()
    page.locator("#wbOpenID").fill(identity)
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.locator(".wb-dialog").get_by_role("button", name="打开工程", exact=True).click()
    expect(page.locator("#wbProjectTitle")).to_have_value("Unsaved title")
    page.keyboard.press("Escape")
    page.locator("#wbOpen").click()
    page.locator("#wbOpenID").fill(identity)
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".wb-dialog").get_by_role("button", name="打开工程", exact=True).click()
    expect(page.locator("#wbProjectTitle")).to_have_value("Saved title")
    assert not errors


def test_workbench_login_validates_real_key_without_provider_bypass(wb):
    page, _, _, errors = wb
    page.evaluate("() => { window._adminKey = ''; genboxWorkbench.enter(); }")
    expect(page.locator("#wbAuth")).to_be_visible()
    page.locator("#wbLogin").click()
    page.locator("#wbAuthKey").fill("synthetic-invalid-key")
    page.locator(".wb-dialog").get_by_role("button", name="验证并登录", exact=True).click()
    expect(page.locator("#wbAuthKey")).to_have_value("")
    assert page.evaluate("window._adminKey") == ""
    page.locator("#wbAuthKey").fill(KEY)
    expect(page.locator("#wbAuthKey")).to_be_enabled()
    page.locator(".wb-dialog").get_by_role("button", name="验证并登录", exact=True).click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    expect(page.locator("#wbAuth")).not_to_be_visible()
    assert page.evaluate("window._adminKey") == KEY
    assert KEY not in page.evaluate("JSON.stringify(localStorage)+JSON.stringify(sessionStorage)")
    assert not errors


def test_library_pagination_search_and_backdrop_close(wb):
    page, service, _, errors = wb
    for i in range(24):
        shutil.copyfile(FIXTURES / "still.png", service.gallery / f"extra-{i:02}.png")
    page.locator("#wbLibrary").click()
    expect(page.locator(".wb-library-item")).to_have_count(20)
    page.locator(".wb-dialog").get_by_role("button", name="加载更多").click()
    expect(page.locator(".wb-library-item")).to_have_count(26)
    page.locator("#wbLibraryKind").select_option("image")
    expect(page.locator(".wb-library-item")).to_have_count(20)
    page.locator(".wb-dialog").get_by_role("searchbox").fill("extra-23")
    page.locator(".wb-dialog").get_by_role("button", name="搜索", exact=True).click()
    expect(page.locator(".wb-library-item")).to_have_count(1)
    expect(page.locator(".wb-library-item")).to_contain_text("extra-23")
    page.mouse.click(60, 5)
    expect(page.locator(".wb-dialog")).to_have_count(0)
    expect(page.locator("#wbLibrary")).to_be_focused()
    assert not errors


@pytest.mark.parametrize("stage", ["probe", "cleanup"])
def test_library_failed_job_does_not_announce_success(wb, monkeypatch, stage):
    from video_workbench.media.ingest import _fail

    page, service, url, errors = wb
    page.locator("#wbLibrary").click()
    page.locator(".wb-library-item").filter(has_text="synthetic-still").click()
    expect(page.locator("#wbLibraryRegister")).to_be_enabled(timeout=15000)
    def fail_operation(*args, **kwargs):
        raise _fail("disk_space" if stage == "probe" else "cleanup_pending",
                    stage, retryable=True)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(service.media, "probe" if stage == "probe" else "cleanup_staged", fail_operation)
            page.locator("#wbLibraryRegister").click()
            expect(page.locator("#wbNotice")).to_have_class(re.compile("is-error"))
            expect(page.locator("#wbLibraryRegister")).to_be_enabled()
        expect(page.locator(".wb-dialog")).to_be_visible()
        assert page.locator("#wbNotice").inner_text() != "图库素材已导入。"
        if stage == "probe":
            expect(page.locator("#wbNotice")).to_contain_text("空间不足")
            assert api(page, url, "/assets")["items"] == []
        else:
            expect(page.locator("#wbNotice")).to_contain_text("已注册")
            assert len(api(page, url, "/assets")["items"]) == 1
        page.keyboard.press("Escape")
        assert not errors
    finally:
        # Injected cleanup failure deliberately retains a process-wide slot.
        for staged in tuple(service.media._issued.values()):
            service.media.cleanup_staged(staged)


def test_dependency_failure_is_visible_and_retry_is_explicit(wb, monkeypatch):
    from video_workbench.media.ingest import _fail

    page, service, _, errors = wb
    def missing_dependency(*args, **kwargs):
        raise _fail("dependency_missing", "probe")
    with monkeypatch.context() as patch:
        patch.setattr(service.media, "probe", missing_dependency)
        page.locator("#wbFileInput").set_input_files(str(FIXTURES / "still.png"))
        expect(page.locator("#wbJobList")).to_contain_text("FFmpeg", timeout=15000)
        expect(page.locator(".wb-asset")).to_have_count(0)
    import_files(page, "still.png")
    expect(page.locator(".wb-asset")).to_have_count(1)
    assert not errors


def test_library_source_change_requires_new_preview(wb):
    page, service, url, errors = wb
    page.locator("#wbLibrary").click()
    page.locator(".wb-library-item").filter(has_text="synthetic-still").click()
    expect(page.locator("#wbLibraryRegister")).to_be_enabled(timeout=15000)
    from PIL import Image
    Image.new("RGB", (320, 180), (12, 90, 130)).save(service.gallery / "synthetic-still.png")
    page.locator("#wbLibraryRegister").click()
    expect(page.locator(".wb-dialog")).to_contain_text("源素材已变化")
    expect(page.locator("#wbLibraryRegister")).to_be_disabled()
    assert api(page, url, "/assets")["items"] == []
    page.keyboard.press("Escape")
    assert not errors


@pytest.mark.parametrize("width,height", [(1440, 900), (1114, 994), (1024, 768), (390, 844)])
def test_populated_preview_and_mobile_save_journey(wb, tmp_path, width, height):
    page, _, url, errors = wb
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(reduced_motion="reduce")
    if width == 390:
        page.locator('button[data-panel="assets"]').click()
    # Real file chooser is also the keyboard alternative to dropping.
    import_button = page.locator("#wbImport")
    expect(import_button).to_be_visible()
    expect(import_button).to_be_enabled()
    with page.expect_file_chooser() as chooser:
        import_button.press("Enter")
    chooser.value.set_files(str(FIXTURES / "cfr-h264.mp4"))
    expect(page.locator(".wb-asset")).to_have_count(1, timeout=20000)
    page.locator(".wb-asset").click()
    video = page.locator("#wbPreview video")
    expect(video).to_be_visible(timeout=15000)
    page.wait_for_function("document.querySelector('#wbPreview video')?.readyState >= 2")
    assert video.evaluate("v => v.videoWidth > 0 && v.videoHeight > 0")
    video.evaluate("v => { v.muted = true; return v.play(); }")
    page.wait_for_function("document.querySelector('#wbPreview video').currentTime > 0.05")
    video.evaluate("v => v.pause()")
    page.screenshot(path=str(tmp_path / f"workbench-media-{width}x{height}.png"))
    if width == 390:
        page.locator('button[data-panel="details"]').click()
    page.locator("#wbAddAsset").click()
    identity = save(page, "Responsive synthetic project")
    assert len(api(page, url, "/projects/" + identity)["asset_refs"]) == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors


def test_file_drop_imports_real_bytes(wb):
    page, _, _, errors = wb
    transfer = page.evaluate_handle("""data => {
        const transfer = new DataTransfer();
        transfer.items.add(new File([new Uint8Array(data)], 'drop.png', {type:'image/png'}));
        return transfer;
    }""", list((FIXTURES / "still.png").read_bytes()))
    page.locator("#pageWorkbench").dispatch_event("drop", {"dataTransfer": transfer})
    expect(page.locator(".wb-asset")).to_have_count(1, timeout=20000)
    expect(page.locator("#wbJobList")).to_contain_text("drop.png")
    assert not errors
