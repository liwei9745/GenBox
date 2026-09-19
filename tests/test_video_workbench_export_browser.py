"""Real loopback export journeys; all media and fault injection are synthetic."""

import json
import re
import threading

import pytest
from playwright.sync_api import expect

from test_video_workbench_browser import KEY, api, login, save, wb
from test_video_workbench_timeline_browser import add_clip, imported
from video_workbench.media.ingest import _fail


def prepared(wb, *, mixed=False):
    page, _, _, _ = wb
    media = imported(wb, *(
        ("av-aac.mp4", "still.png", "audio-pcm.wav") if mixed else ("still.png",)
    ))
    if mixed:
        add_clip(page, media["video"], end="0.5")
    add_clip(page, media["image"], duration="0.5")
    if mixed:
        add_clip(page, media["audio"], end="0.5", position="1.5")
        page.locator("#wbEditClip").click()
        page.locator("#wbClipGain").fill("1500")
        page.locator("#wbClipApply").click()
        expect(page.locator(".wb-dialog")).to_have_count(0)
    return save(page, "Synthetic export project")


def submit(page):
    page.locator("#wbExport").click()
    expect(page.locator("#wbExportConfirm")).to_be_enabled(timeout=20000)
    page.locator("#wbExportConfirm").click()
    row = page.locator('.wb-job[data-job-id^="exp_"]')
    expect(row).to_have_count(1, timeout=20000)
    return row


def assert_no_overflow(page):
    assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth""")
    assert page.evaluate("""() => [...document.querySelectorAll(
        '#pageWorkbench .wb-dialog button, #pageWorkbench .wb-job button'
    )].filter(node => node.getClientRects().length).every(node =>
        node.scrollWidth <= node.clientWidth + 1)""")


@pytest.mark.parametrize("viewport", [(1440, 900), (390, 844)])
def test_real_mixed_export_preview_publish_and_preserve_draft(wb, tmp_path, viewport):
    page, service, url, errors = wb
    page.set_viewport_size({"width": viewport[0], "height": viewport[1]})
    project_id = prepared(wb, mixed=True)
    requests = []
    page.on("request", lambda request: requests.append((request.url, request.post_data_json))
            if request.method == "POST" and "/export" in request.url else None)
    page.locator("#wbExport").click()
    expect(page.locator("#wbExportConfirm")).to_be_enabled(timeout=20000)
    expect(page.locator("#wbExportPlan")).to_contain_text("1920 × 1080")
    expect(page.locator("#wbExportPlan")).to_contain_text("2 秒")
    expect(page.locator("#wbExportPlan")).to_contain_text("含音频")
    expect(page.locator("#wbExportPlan")).to_contain_text("黑画面")
    expect(page.locator("#wbExportPlan")).to_contain_text("增益")
    assert_no_overflow(page)
    page.screenshot(path=str(tmp_path / f"export-plan-{viewport[0]}.png"))
    assert not list(service.videos.glob("genbox_*.mp4"))
    page.locator("#wbExportConfirm").click()
    row = page.locator('.wb-job[data-job-id^="exp_"]')
    expect(row).to_contain_text("已完成", timeout=45000)
    identity = row.get_attribute("data-job-id")
    result = api(page, url, "/exports/" + identity)
    assert result["job"]["state"] == "succeeded"
    assert not list(service.videos.glob("genbox_*.mp4"))
    row.get_by_role("button", name="预览成片", exact=True).click()
    expect(page.locator("#wbPreview video")).to_be_visible(timeout=15000)
    expect(page.locator("#wbPreview video")).to_have_attribute("src", re.compile("^blob:"))
    page.wait_for_function("document.querySelector('#wbPreview video').readyState >= 2")
    page.locator("#wbProjectTitle").fill("Unsaved export draft")
    row.get_by_role("button", name="存入图库", exact=True).click()
    expect(row.locator(".wb-export-receipt")).to_contain_text("已存入图库", timeout=15000)
    expect(page.locator("#wbProjectTitle")).to_have_value("Unsaved export draft")
    expect(page.locator("#wbSaveState")).to_have_text("有未保存更改")
    assert api(page, url, "/projects/" + project_id)["title"] == "Synthetic export project"
    assert len(list(service.videos.glob("genbox_*.mp4"))) == 1
    assert sum(path.endswith("/exports") for path, _ in requests) == 1
    assert next(body for path, body in requests if path.endswith("/publish")) == {}
    assert_no_overflow(page)
    page.screenshot(path=str(tmp_path / f"export-result-{viewport[0]}.png"))
    storage = page.evaluate("Object.fromEntries(Object.entries(localStorage).filter(([key]) => key.startsWith('genbox.workbench.')))")
    assert all(isinstance(json.loads(value), list) for value in storage.values())
    assert KEY not in str(storage)
    assert "Unsaved export draft" not in str(storage)
    assert "output_profile" not in str(storage)
    assert not errors


def test_unsaved_dirty_and_stale_revision_block_export(wb):
    page, _, url, errors = wb
    expect(page.locator("#wbExport")).to_be_disabled()
    project_id = prepared(wb)
    page.locator("#wbProjectTitle").fill("Dirty")
    expect(page.locator("#wbExport")).to_be_disabled()
    page.locator("#wbUndo").click()
    # Undo remains an unsaved draft until an explicit save.
    expect(page.locator("#wbExport")).to_be_disabled()
    save(page, "Saved")
    document = api(page, url, "/projects/" + project_id)
    document["title"] = "Changed elsewhere"
    api(page, url, "/projects/" + project_id, "put", {
        "expected_revision": document["revision"], "document": document,
    })
    page.locator("#wbExport").click()
    expect(page.locator("#wbNotice")).to_contain_text("服务器状态已变化", timeout=15000)
    expect(page.locator("#wbExportConfirm")).to_have_count(0)
    expect(page.locator('.wb-job[data-job-id^="exp_"]')).to_have_count(0)
    assert not errors


def test_plan_dismissal_does_not_submit(wb):
    page, _, _, errors = wb
    prepared(wb)
    submitted = []
    page.on("request", lambda request: submitted.append(request)
            if request.method == "POST" and request.url.endswith("/exports") else None)
    page.locator("#wbExport").click()
    expect(page.locator("#wbExportConfirm")).to_be_enabled(timeout=20000)
    page.locator("#wbExportPlanCancel").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    assert submitted == []
    assert not errors


def test_cancel_request_remains_nonterminal_until_worker_cleanup(wb, monkeypatch):
    page, service, _, errors = wb
    prepared(wb)
    entered, release = threading.Event(), threading.Event()
    render = service.exports.renderer.render

    def held_render(*args, **kwargs):
        entered.set()
        assert release.wait(25)
        return render(*args, **kwargs)

    monkeypatch.setattr(service.exports.renderer, "render", held_render)
    cancellations = []
    page.on("request", lambda request: cancellations.append(request.post_data_json)
            if request.url.endswith("/cancel") else None)
    try:
        row = submit(page)
        assert entered.wait(10)
        row.get_by_role("button", name="取消", exact=True).click()
        expect(row).to_contain_text("取消中", timeout=10000)
        expect(row.get_by_role("button", name="取消", exact=True)).to_be_disabled()
        assert "已取消" not in row.inner_text()
        assert cancellations == [{}]
    finally:
        release.set()
    expect(row).to_contain_text("已取消", timeout=20000)
    expect(row.get_by_role("button", name="存入图库", exact=True)).to_have_count(0)
    assert not errors


@pytest.mark.parametrize("code,expected", [
    ("disk_space", "媒体暂存空间不足"),
    ("invalid_result", "导出结果未通过校验"),
    ("internal", "本地处理未完成"),
])
def test_worker_errors_are_safe_and_never_resubmitted(wb, monkeypatch, code, expected):
    page, service, _, errors = wb
    prepared(wb)
    calls = []

    def failed_render(*args, **kwargs):
        calls.append(1)
        if code == "internal":
            raise RuntimeError("synthetic-private-path/never-display.mp4")
        raise _fail(code, "render", retryable=False)

    monkeypatch.setattr(service.exports.renderer, "render", failed_render)
    row = submit(page)
    expect(row).to_contain_text("失败", timeout=20000)
    expect(row).to_contain_text(expected)
    assert "synthetic-private-path" not in page.locator("#pageWorkbench").inner_text()
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator('.wb-job[data-job-id^="exp_"]')).to_contain_text(expected, timeout=15000)
    assert calls == [1]
    assert not errors


@pytest.mark.parametrize("response_kind", ["network", "invalid_json", "invalid_envelope"])
def test_ambiguous_submit_refresh_reuses_exact_intent_without_duplicate_render(wb, monkeypatch, response_kind):
    page, service, _, errors = wb
    prepared(wb)
    render = service.exports.renderer.render
    renders, submits = [], []

    def counted_render(*args, **kwargs):
        renders.append(1)
        return render(*args, **kwargs)

    monkeypatch.setattr(service.exports.renderer, "render", counted_render)

    def lose_response(route):
        submits.append(route.request.post_data_json)
        response = route.fetch()
        assert response.ok
        if len(submits) > 1:
            route.fulfill(response=response)
        elif response_kind == "network":
            route.abort()
        else:
            route.fulfill(status=202, content_type="application/json",
                          body="{" if response_kind == "invalid_json" else '{"job": {}}')

    page.route("**/api/video-workbench/exports", lose_response)
    page.locator("#wbExport").click()
    expect(page.locator("#wbExportConfirm")).to_be_enabled(timeout=20000)
    page.evaluate("""() => {
        const confirm = document.getElementById('wbExportConfirm');
        confirm.click();
        confirm.click();
    }""")
    expect(page.locator("#wbExportPending")).to_contain_text("提交结果尚未确认", timeout=15000)
    expect(page.locator("#wbExport")).to_be_disabled()
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbExportRetry")).to_be_enabled(timeout=15000)
    assert len(submits) == 1
    page.locator("#wbExportRetry").click()
    row = page.locator('.wb-job[data-job-id^="exp_"]')
    expect(row).to_contain_text("已完成", timeout=45000)
    assert len(submits) == 2 and submits[0] == submits[1]
    assert renders == [1]
    assert not list(service.videos.glob("genbox_*.mp4"))
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator('.wb-job[data-job-id^="exp_"]')).to_contain_text("已完成", timeout=15000)
    assert len(submits) == 2 and renders == [1]
    assert not errors


def test_explicit_publish_retry_after_lost_receipt_is_idempotent(wb):
    page, service, _, errors = wb
    prepared(wb)
    row = submit(page)
    expect(row).to_contain_text("已完成", timeout=45000)
    attempts = []

    def lose_receipt(route):
        attempts.append(route.request.post_data_json)
        response = route.fetch()
        assert response.ok
        if len(attempts) == 1:
            route.abort()
        else:
            route.fulfill(response=response)

    page.route("**/api/video-workbench/exports/*/publish", lose_receipt)
    row.get_by_role("button", name="存入图库", exact=True).click()
    expect(row).to_contain_text("入库结果尚未确认", timeout=15000)
    assert len(list(service.videos.glob("genbox_*.mp4"))) == 1
    assert attempts == [{}]
    row.get_by_role("button", name="确认入库结果", exact=True).click()
    expect(row.locator(".wb-export-receipt")).to_contain_text("已存入图库", timeout=15000)
    assert attempts == [{}, {}]
    assert len(list(service.videos.glob("genbox_*.mp4"))) == 1
    assert not errors


@pytest.mark.parametrize("status,code", [(401, "auth_required"), (403, "forbidden"), (409, "conflict")])
def test_ambiguous_submit_keeps_intent_across_auth_and_admission_errors(wb, monkeypatch, status, code):
    page, service, _, errors = wb
    prepared(wb)
    render = service.exports.renderer.render
    renders, submits, accepted = [], [], []

    def counted_render(*args, **kwargs):
        renders.append(1)
        return render(*args, **kwargs)

    monkeypatch.setattr(service.exports.renderer, "render", counted_render)

    def interrupted_confirmation(route):
        submits.append(route.request.post_data_json)
        if len(submits) == 2:
            route.fulfill(status=status, content_type="application/json", body=json.dumps({
                "error": {"code": code, "stage": "admission", "message": "Synthetic fault",
                          "retryable": False, "field": None},
            }))
            return
        response = route.fetch()
        assert response.ok
        accepted.append(response.json()["job"]["job_id"])
        if len(submits) == 1:
            route.abort()
        else:
            route.fulfill(response=response)

    page.route("**/api/video-workbench/exports", interrupted_confirmation)
    page.locator("#wbExport").click()
    expect(page.locator("#wbExportConfirm")).to_be_enabled(timeout=20000)
    page.locator("#wbExportConfirm").click()
    expect(page.locator("#wbExportRetry")).to_be_enabled(timeout=15000)
    pending = page.evaluate("localStorage.getItem('genbox.workbench.v1.exportPending')")
    page.locator("#wbExportRetry").click()
    expect(page.locator("#wbExportRetry")).to_be_enabled(timeout=15000)
    expect(page.locator("#wbExport")).to_be_disabled()
    assert page.evaluate("localStorage.getItem('genbox.workbench.v1.exportPending')") == pending
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbExportRetry")).to_be_enabled(timeout=15000)
    assert len(submits) == 2
    page.locator("#wbExportRetry").click()
    expect(page.locator('.wb-job[data-job-id^="exp_"]')).to_contain_text("已完成", timeout=45000)
    assert submits[0] == submits[1] == submits[2]
    assert accepted[0] == accepted[1]
    assert renders == [1]
    assert not errors


def test_expired_unsubmitted_plan_can_be_replaced(wb, monkeypatch):
    from datetime import timedelta
    from video_workbench import exports

    page, service, _, errors = wb
    prepared(wb)
    page.locator("#wbExport").click()
    expect(page.locator("#wbExportConfirm")).to_be_enabled(timeout=20000)
    expired_now = exports._now() + timedelta(minutes=16)
    monkeypatch.setattr(exports, "_now", lambda: expired_now)
    page.locator("#wbExportConfirm").click()
    expect(page.locator("#wbNotice")).to_contain_text("服务器状态已变化", timeout=15000)
    expect(page.locator("#wbExportPending")).not_to_be_visible()
    expect(page.locator("#wbExport")).to_be_enabled()
    assert not list(service.exports.jobs_root.glob("*.json"))
    assert not errors


def test_cleanup_pending_is_truthful_and_can_finish_on_later_poll(wb, monkeypatch):
    page, service, _, errors = wb
    prepared(wb)
    cleanup = service.exports._cleanup_render

    def failed_cleanup(*args, **kwargs):
        raise _fail("cleanup_pending", "cleanup", retryable=True)

    monkeypatch.setattr(service.exports, "_cleanup_render", failed_cleanup)
    try:
        row = submit(page)
        expect(row).to_contain_text("清理尚未完成", timeout=45000)
        expect(row).to_contain_text("收尾中")
        assert "已完成" not in row.inner_text()
        expect(row.get_by_role("button", name="存入图库", exact=True)).to_have_count(0)
    finally:
        monkeypatch.setattr(service.exports, "_cleanup_render", cleanup)
    expect(row).to_contain_text("已完成", timeout=15000)
    assert not errors
