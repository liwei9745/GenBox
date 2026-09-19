"""Synthetic browser journey across two distinct local backend processes."""

from contextlib import contextmanager
import hashlib
import json
import multiprocessing
from pathlib import Path
import shutil
import socket
import threading

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect, sync_playwright
import uvicorn

from test_video_workbench_browser import FIXTURES, KEY, ROOT, api, login, save
from test_video_workbench_export_browser import submit
from test_video_workbench_timeline_browser import add_clip
from video_workbench.api import build_router
from video_workbench.assets import AssetService
from video_workbench.media.worker import run_media


def serve_restart_fixture(root, port, stop, ready):
    root = Path(root)
    service = AssetService(root / "workbench", root / "gallery", root / "videos")
    app = FastAPI()
    app.include_router(build_router(lambda: service, lambda: KEY, lambda: []))
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.get("/")
    async def index():
        return FileResponse(ROOT / "static/index.html")

    @app.get("/api/setup/status")
    async def setup():
        return {"auth_required": True, "needs_provider_setup": False,
                "needs_setup": False, "app_mode": "dev"}

    @app.get("/api/providers")
    async def providers():
        return {"providers": []}

    @app.get("/api/runtime/status")
    async def runtime():
        return {"service": "genbox", "runtime_id": "synthetic-restart-fixture",
                "mode": "dev", "version": "WB2-TEST", "port": port}

    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, access_log=False,
        log_level="error", timeout_graceful_shutdown=1,
    ))

    def control():
        while not stop.wait(.02):
            if server.started:
                ready.set()
        server.should_exit = True

    controller = threading.Thread(target=control)
    controller.start()
    try:
        server.run()
    finally:
        stop.set()
        controller.join(5)
        service.close()


@contextmanager
def restarted_backend(root, port):
    context = multiprocessing.get_context("spawn")
    stop, ready = context.Event(), context.Event()
    process = context.Process(target=serve_restart_fixture, args=(str(root), port, stop, ready))
    process.start()
    try:
        assert ready.wait(20), "Synthetic backend did not start"
        assert process.is_alive()
        yield process.pid
    finally:
        stop.set()
        process.join(20)
        if process.is_alive():
            process.terminate()
            process.join(10)
            raise AssertionError("Synthetic backend did not shut down normally")
        assert process.exitcode == 0
        process.close()


def test_library_mixed_project_survives_process_restart_and_exports(tmp_path):
    gallery, videos = tmp_path / "gallery", tmp_path / "videos"
    gallery.mkdir()
    videos.mkdir()
    library_image = gallery / "synthetic-restart.png"
    shutil.copyfile(FIXTURES / "still.png", library_image)
    library_hash = hashlib.sha256(library_image.read_bytes()).hexdigest()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.route("**/*", lambda route: route.continue_()
                       if route.request.url.startswith(url + "/") else route.abort())
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            with restarted_backend(tmp_path, port) as first_pid:
                page.goto(url + "/#/workbench", wait_until="domcontentloaded")
                login(page)
                page.locator("#wbFileInput").set_input_files([
                    str(FIXTURES / "av-aac.mp4"), str(FIXTURES / "audio-pcm.wav"),
                ])
                expect(page.locator(".wb-asset")).to_have_count(2, timeout=20000)
                page.locator("#wbLibrary").click()
                page.locator(".wb-library-item").filter(has_text="synthetic-restart").click()
                expect(page.locator("#wbLibraryRegister")).to_be_enabled(timeout=15000)
                page.locator("#wbLibraryRegister").click()
                expect(page.locator(".wb-asset")).to_have_count(3, timeout=15000)
                assets = {item["kind"]: item for item in api(page, url, "/assets")["items"]}
                assert assets["image"]["origin"] == "library"
                add_clip(page, assets["video"], end="0.5")
                add_clip(page, assets["image"], duration="0.5")
                add_clip(page, assets["audio"], end="0.5", position="0.5")
                identity = save(page, "Synthetic restart export")
                document = api(page, url, "/projects/" + identity)
                originals = {
                    item["asset_id"]: hashlib.sha256(
                        (tmp_path / "workbench/assets" / item["asset_id"] / "original").read_bytes()
                    ).hexdigest() for item in assets.values()
                }
                page.goto("about:blank")

            with restarted_backend(tmp_path, port) as second_pid:
                assert second_pid != first_pid
                page.goto(url + "/#/workbench", wait_until="domcontentloaded")
                login(page)
                expect(page.locator("#wbProjectID")).to_have_text(identity, timeout=15000)
                expect(page.locator(".wb-clip")).to_have_count(3)
                assert api(page, url, "/projects/" + identity) == document
                restored = api(page, url, "/assets/" + assets["image"]["asset_id"])
                assert restored["origin"] == "library"
                row = submit(page)
                expect(row).to_contain_text("已完成", timeout=45000)
                result = api(page, url, "/exports/" + row.get_attribute("data-job-id"))
                output = api(page, url, "/assets/" + result["job"]["asset_ids"][0])
                assert output["origin"] == "derived"
                assert output["metadata"]["audio_streams"] == 1
                response = page.request.get(
                    url + "/api/video-workbench/assets/" + output["asset_id"] + "/content",
                    headers={"X-Admin-Key": KEY},
                )
                assert response.ok
                result_path = tmp_path / "downloaded-result.mp4"
                result_path.write_bytes(response.body())
                row.get_by_role("button", name="预览成片", exact=True).click()
                page.wait_for_function("document.querySelector('#wbPreview video')?.readyState >= 2")
                assert api(page, url, "/projects/" + identity) == document
                assert originals == {
                    asset_id: hashlib.sha256(
                        (tmp_path / "workbench/assets" / asset_id / "original").read_bytes()
                    ).hexdigest() for asset_id in originals
                }
                assert hashlib.sha256(library_image.read_bytes()).hexdigest() == library_hash
                page.goto("about:blank")

            probe = run_media([
                shutil.which("ffprobe"), "-v", "error", "-count_frames",
                "-show_streams", "-show_format", "-of", "json", str(result_path),
            ], cwd=tmp_path, timeout=10)
            assert probe.returncode == 0
            streams = json.loads(probe.stdout)["streams"]
            picture = next(item for item in streams if item["codec_type"] == "video")
            sound = next(item for item in streams if item["codec_type"] == "audio")
            assert int(picture["nb_read_frames"]) == 30
            assert sound["codec_name"] == "aac"
            decoded = run_media([
                shutil.which("ffmpeg"), "-v", "error", "-nostdin", "-xerror",
                "-i", str(result_path), "-f", "null", "-",
            ], cwd=tmp_path, timeout=10)
            assert decoded.returncode == 0
            assert not errors
        finally:
            browser.close()
