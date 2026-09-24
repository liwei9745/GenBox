"""W3-4 real loopback UI, synthetic media only, no model or network adapter."""

import pytest
from playwright.sync_api import expect

from test_video_workbench_browser import api, login, save, wb
from test_video_workbench_timeline_browser import add_clip, imported


def prepared(wb, full=False):
    page, _, url, _ = wb
    media = imported(wb, "cfr-h264.mp4")
    add_clip(page, media["video"], end=str(media["video"]["metadata"]["duration_us"] / 1_000_000) if full else "0.5")
    identity = save(page, "Synthetic prompt project")
    expect(page.locator("#wbAIRestore")).to_be_enabled()
    document = api(page, url, "/projects/" + identity)
    clip = document["tracks"][0]["clips"][0]
    page.locator("#wbAIClip").select_option(clip["clip_id"])
    return identity, clip


def fill_intent(page):
    page.locator("#wbAIInstruction").fill("Make the jacket green.")
    page.locator("#wbAITarget").fill("Green jacket, unchanged person.")
    page.locator("#wbAIAddChange").click()
    page.locator("#wbAIChanges input").nth(0).fill("jacket")
    page.locator("#wbAIChanges select").select_option("clothing")
    page.locator("#wbAIChanges input").nth(1).fill("Make it green")
    page.locator("#wbAIAddPreserve").click()
    page.locator("#wbAIPreserve input").fill("person")
    page.locator("#wbAIPreserve select").select_option("identity")


def test_ai_first_information_hierarchy(wb):
    page, _, _, errors = wb
    expect(page.get_by_role("heading", name="AI 视频编辑", exact=True)).to_be_visible()
    assert page.locator(".wb-ai-path span").all_text_contents() == [
        "片段", "意图", "预检", "候选",
    ]
    assert page.locator("#wbAIPresetShelf [data-ai-preset]").count() == 7
    expect(page.locator('[data-ai-preset="free_edit"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    page.locator('[data-ai-preset="attribute_change"]').click()
    expect(page.locator("#wbAIPreset")).to_have_value("attribute_change")
    expect(page.locator('[data-ai-preset="attribute_change"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(page.locator("#wbAIDraftState")).to_contain_text("工程尚未保存")
    assert page.locator("#wbMediaWorkspace").evaluate("node => node.open") is True
    assert page.locator("#wbManualTools").evaluate("node => node.open") is False
    assert page.locator("#wbTaskCenter").evaluate("node => node.open") is False
    expect(page.locator("#wbAIImport")).to_be_visible()
    expect(page.locator("#wbAILibrary")).to_be_visible()
    expect(page.locator("#wbAIShowMedia")).to_be_visible()
    assert not errors


@pytest.mark.parametrize("width,height", [(1440, 900), (390, 844)])
def test_u1_manual_intent_save_restore_and_unavailable(wb, tmp_path, width, height):
    page, _, url, errors = wb
    page.set_viewport_size({"width": width, "height": height})
    identity, clip = prepared(wb)
    assert page.locator("#wbManualTools").evaluate("node => node.open") is True
    expect(page.locator("#wbAIAvailability")).to_have_text("AI 理解/编辑不可用")
    expect(page.locator("#wbAIPreflight")).to_be_disabled()
    assert page.locator("#wbAIPreset option").evaluate_all("(nodes) => nodes.map(n => n.value)") == [
        "local_add", "local_remove", "local_replace", "attribute_change",
        "global_change", "complex_edit", "free_edit",
    ]
    fill_intent(page)
    expect(page.locator("#wbAIDraftState")).to_contain_text("未保存修改")
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    expect(page.locator("#wbAIDraftState")).to_contain_text("没有可用 AI 能力")
    history = api(page, url, f"/ai/projects/{identity}/history", "post",
                  {"kind": "instructions", "cursor": None, "limit": 50})
    record = api(page, url, f"/ai/projects/{identity}/instructions/{history['items'][0]['id']}")
    assert record["target_origin"] == "manual"
    assert record["clip_id"] == clip["clip_id"]
    assert record["changes"][0]["property"] == "clothing"
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAIInstruction")).to_have_value("Make the jacket green.", timeout=15000)
    expect(page.locator("#wbAITarget")).to_have_value("Green jacket, unchanged person.")
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    expect(page.locator("#wbAIPreflight")).to_be_disabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#wbAIInstruction").scroll_into_view_if_needed()
    page.screenshot(path=str(tmp_path / f"u1-{width}.png"), full_page=True)
    assert not errors


def simulated(wb, monkeypatch):
    """Explicit injection into this test's temporary lab, never the default app."""
    from types import MappingProxyType
    from video_workbench.ai import records, validation
    from video_workbench.ai.lifecycle import AIWorkflow
    from video_workbench.ai.runner import FixtureCallbacks, FixtureReceipt
    from test_video_workbench_ai_records import profile_value, transport_policy, output_policy
    from test_video_workbench_ai_lifecycle import PROFILE_ID, UNDERSTAND_ID
    from test_video_workbench_ai_runner import output
    from test_video_workbench_browser import FIXTURES

    page, service, url, _ = wb
    identity, clip = prepared(wb, full=True)
    asset = api(page, url, "/assets/" + clip["asset_id"])
    monkeypatch.setattr(validation, "EVIDENCE_REFS", MappingProxyType({"fixture_doc": "fixture"}))
    monkeypatch.setattr(validation, "PREDICATES", MappingProxyType({}))
    profiles = {}
    for key, operation in [(PROFILE_ID, "video_edit"), (UNDERSTAND_ID, "video_understand")]:
        profiles[key] = profile_value(operation)
        profiles[key]["profile_id"] = key
    profiles[PROFILE_ID]["parameters"] = [{
        "key": "fixture_strength", "label": "模拟参数", "value_type": "integer",
        "unit": None, "required": False, "editable": True, "allowed_values": None,
        "minimum": 1, "maximum": 3, "step": 1, "default_mode": "value",
        "default_value": 1, "evidence_ref": "fixture_doc",
    }]
    AIWorkflow(service, profiles=profiles, output_policies={
        PROFILE_ID: output_policy(
            records.make_value("profile", profiles[PROFILE_ID])["digest"],
            expected_duration_us=clip["duration_us"],
            canvas={"width": asset["metadata"]["width"], "height": asset["metadata"]["height"]},
        ),
    }, transport_policies={
        key: transport_policy(records.make_value("profile", raw)["digest"],
                              media_delivery="inline_post" if key == PROFILE_ID else "none")
        for key, raw in profiles.items()
    })
    calls = []

    def submit(context, _uploaded):
        calls.append(context["operation"])
        return FixtureReceipt("complete", result=output() if context["operation"] == "analysis"
                              else (FIXTURES / "cfr-h264.mp4").read_bytes())

    service.configure_ai_fixture(FixtureCallbacks(submit=submit))
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAIAvailability")).to_contain_text("隔离模拟")
    expect(page.locator("#wbAIRestore")).to_be_enabled()
    page.locator("#wbAIClip").select_option(clip["clip_id"])
    fill_intent(page)
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    page.locator("#wbAIProfile").select_option(PROFILE_ID)
    return identity, calls


def preflight(page):
    with page.expect_response(lambda response: response.url.endswith("/ai/edit-plans")) as pending:
        page.locator("#wbAIPreflight").click()
    assert pending.value.ok, pending.value.text()
    expect(page.locator("#wbAIConfirm")).to_be_visible()
    expect(page.locator("#wbAIConfirm")).to_be_disabled()
    page.locator("#wbAIConsentCheck").check()
    expect(page.locator("#wbAIConfirm")).to_be_enabled()


def test_u2_plan_invalidation_and_explicit_simulated_submit(wb, monkeypatch):
    page, _, _, errors = wb
    _, calls = simulated(wb, monkeypatch)
    preflight(page)
    page.locator("#wbAIInstruction").fill("Changed instruction")
    expect(page.locator("#wbAIConfirm")).to_have_count(0)
    expect(page.locator("#wbAIPreflight")).to_be_disabled()
    expect(page.locator("#wbAIDraftState")).to_contain_text("旧确认已失效")
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    preflight(page)
    page.locator("#wbProjectTitle").fill("Unsaved")
    expect(page.locator("#wbAIConfirm")).to_have_count(0)
    expect(page.locator("#wbAIPreflight")).to_be_disabled()
    save(page, "Saved again")
    preflight(page)
    assert calls == []
    page.locator("#wbAIConfirm").click()
    expect(page.locator("#wbAITasks")).to_contain_text("已完成", timeout=20000)
    assert calls == ["edit"]
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAITasks")).to_contain_text("已完成", timeout=15000)
    assert calls == ["edit"]
    assert not errors


def test_u2_lost_submit_response_reconciles_without_resubmission(wb, monkeypatch):
    page, _, _, errors = wb
    _, calls = simulated(wb, monkeypatch)
    posts = []

    def lost(route):
        posts.append(route.request.post_data_json)
        response = route.fetch()
        assert response.ok
        route.abort()

    page.route("**/ai/submissions", lost)
    preflight(page)
    page.locator("#wbAIConfirm").click()
    expect(page.locator("#wbAINotice")).to_contain_text("不会自动重发")
    page.locator("#wbAIRefreshTasks").click()
    expect(page.locator("#wbAITasks")).to_contain_text("已完成", timeout=20000)
    assert calls == ["edit"]
    assert len(posts) == 1
    assert not errors


def candidate_ready(wb, monkeypatch):
    page, _, url, _ = wb
    identity, calls = simulated(wb, monkeypatch)
    before = api(page, url, "/projects/" + identity)
    preflight(page)
    page.locator("#wbAIConfirm").click()
    expect(page.locator("#wbAITasks")).to_contain_text("已完成", timeout=20000)
    page.get_by_role("button", name="比较私有候选", exact=True).click()
    expect(page.locator(".wb-ai-candidate-state")).to_contain_text("尚未接受")
    return identity, before, calls


def submit_candidate(page):
    preflight(page)
    page.locator("#wbAIConfirm").click()
    expect(page.get_by_role("button", name="比较私有候选", exact=True).last).to_be_visible(timeout=20000)


def test_u3_multiple_candidates_navigate_read_only_in_d2_and_release_old_blobs(wb, monkeypatch):
    page, _, _, errors = wb
    _, calls = simulated(wb, monkeypatch)
    submit_candidate(page)
    page.locator("#wbAIInstruction").fill("Make the jacket blue.")
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    submit_candidate(page)
    expect(page.get_by_role("button", name="比较私有候选", exact=True)).to_have_count(
        2, timeout=20000
    )

    traffic = []
    page.on("request", lambda request: traffic.append((request.method, request.url))
            if "/api/video-workbench/ai/" in request.url else None)
    page.get_by_role("button", name="比较私有候选", exact=True).first.click()
    expect(page.locator("#pageWorkbench")).to_have_attribute("data-workspace", "d2")
    expect(page.locator("#wbAICandidatePosition")).to_have_text("候选 1 / 2")
    expect(page.locator("#wbAICandidatePrevious")).to_be_disabled()
    expect(page.locator("#wbAICandidateNext")).to_be_enabled()
    expect(page.locator("#wbAICandidateEligibility")).to_contain_text("可以接收")
    expect(page.locator("#wbAIComparison video")).to_have_count(2, timeout=20000)
    page.locator('[data-candidate-view="source"]').click()
    expect(page.locator(".wb-ai-compare-grid")).to_have_attribute("data-view", "source")
    expect(page.locator(".wb-ai-compare-candidate")).not_to_be_visible()
    page.locator('[data-candidate-view="candidate"]').click()
    expect(page.locator(".wb-ai-compare-grid")).to_have_attribute("data-view", "candidate")
    expect(page.locator(".wb-ai-compare-source")).not_to_be_visible()
    page.locator('[data-candidate-view="both"]').click()
    expect(page.locator(".wb-ai-compare-grid")).to_have_attribute("data-view", "both")
    old_urls = page.locator("#wbAIComparison video").evaluate_all("nodes => nodes.map(node => node.src)")

    page.locator("#wbAICandidateNext").click()
    expect(page.locator("#wbAICandidatePosition")).to_have_text("候选 2 / 2")
    expect(page.locator("#wbAICandidatePrevious")).to_be_enabled()
    expect(page.locator("#wbAICandidateNext")).to_be_disabled()
    expect(page.locator("#wbAIComparison video")).to_have_count(2, timeout=20000)
    assert page.evaluate("urls => urls.every(url => !wbLiveURLs.has(url))", old_urls)
    mutation_paths = ("/ai/submissions", "/ai/consents", "/accept", "/discard", "-plans")
    assert not [(method, url) for method, url in traffic
                if method == "POST" and any(path in url for path in mutation_paths)]
    assert calls == ["edit", "edit"]
    assert not errors


def test_u3_candidate_eligibility_explains_unsaved_intent_project_and_stale_revision(wb, monkeypatch):
    page, _, _, errors = wb
    candidate_ready(wb, monkeypatch)
    expect(page.locator("#wbAICandidateEligibility")).to_contain_text("可以接收")

    page.locator('button[data-workspace="a1"]').click()
    page.locator("#wbAITarget").fill("Unsaved target change")
    page.get_by_role("button", name="比较私有候选", exact=True).click()
    expect(page.locator("#wbAICandidateEligibility")).to_contain_text("手工意图有未保存修改")
    expect(page.locator("#wbAIAcceptCandidate")).to_be_disabled()

    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.get_by_role("button", name="比较私有候选", exact=True)).to_be_visible(timeout=15000)
    page.get_by_role("button", name="比较私有候选", exact=True).click()
    expect(page.locator("#wbAICandidateEligibility")).to_contain_text("可以接收")

    page.locator("#wbProjectTitle").fill("Unsaved project title")
    page.get_by_role("button", name="比较私有候选", exact=True).click()
    expect(page.locator("#wbAICandidateEligibility")).to_contain_text("工程有未保存修改")
    page.locator("#wbSave").click()
    expect(page.locator("#wbSaveState")).to_contain_text("已保存")
    page.get_by_role("button", name="比较私有候选", exact=True).click()
    expect(page.locator("#wbAICandidateEligibility")).to_contain_text("工程版本已变化")
    expect(page.locator("#wbAIAcceptCandidate")).to_be_disabled()
    assert not errors


@pytest.mark.parametrize("action,width", [("accept", 1440), ("discard", 390)])
def test_u3_private_preview_adopt_discard_and_source_unchanged(wb, monkeypatch, tmp_path, action, width):
    from test_video_workbench_browser import KEY

    page, _, url, errors = wb
    page.set_viewport_size({"width": width, "height": 900})
    preview_requests = []
    page.on("request", lambda request: preview_requests.append(request)
            if "/ai/candidates/" in request.url and request.url.endswith("/content") else None)
    identity, before, calls = candidate_ready(wb, monkeypatch)
    expect(page.locator("#wbAIComparison video")).to_have_count(2, timeout=20000)
    page.wait_for_function("Array.from(document.querySelectorAll('#wbAIComparison video')).every(v => v.readyState >= 2)")
    assert len(preview_requests) == 1
    assert preview_requests[0].headers["x-admin-key"] == KEY
    assert KEY not in preview_requests[0].url
    assert page.locator("#wbAIComparison video").evaluate_all("(nodes) => nodes.every(n => n.src.startsWith('blob:'))")
    urls = page.locator("#wbAIComparison video").evaluate_all("(nodes) => nodes.map(n => n.src)")
    assert api(page, url, "/projects/" + identity) == before
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#wbAIComparison").scroll_into_view_if_needed()
    page.screenshot(path=str(tmp_path / f"u3-{action}-{width}.png"), full_page=True)
    page.on("dialog", lambda dialog: dialog.accept())
    page.locator("#wbAIAcceptCandidate" if action == "accept" else "#wbAIDiscardCandidate").click()
    expect(page.locator(".wb-ai-candidate-state")).to_contain_text(
        "已接受为新工程" if action == "accept" else "已放弃", timeout=20000)
    assert page.evaluate("(urls) => urls.every(u => !wbLiveURLs.has(u))", urls)
    assert api(page, url, "/projects/" + identity) == before
    if action == "accept":
        page.get_by_role("button", name="打开新工程", exact=True).click()
        expect(page.locator("#wbProjectID")).not_to_have_text(identity)
        destination = api(page, url, "/projects/" + page.locator("#wbProjectID").inner_text())
        assert destination["tracks"][0]["clips"]
    assert calls == ["edit"]
    assert not errors


def test_u3_preview_limit_and_route_cleanup(wb, monkeypatch):
    page, _, _, errors = wb
    candidate_ready(wb, monkeypatch)
    expect(page.locator("#wbAIComparison video")).to_have_count(2, timeout=20000)
    page.get_by_role("button", name="关闭比较", exact=True).click()
    assert page.locator("#wbAIComparison video").count() == 0

    def oversized(route):
        response = route.fetch()
        value = response.json()
        value["actual"]["byte_length"] = 64 * 1024 * 1024 + 1
        route.fulfill(response=response, json=value)

    page.route("**/ai/candidates/cand_*", oversized)
    page.get_by_role("button", name="比较私有候选", exact=True).click()
    expect(page.locator("#wbAIComparison")).to_contain_text("超过 64 MiB", timeout=15000)
    expect(page.locator("#wbAIComparison video")).to_have_count(1)
    urls = page.locator("#wbAIComparison video").evaluate_all("(nodes) => nodes.map(n => n.src)")
    page.evaluate("switchNav('video', document.getElementById('navVideo'))")
    assert page.evaluate("(urls) => urls.every(u => !wbLiveURLs.has(u))", urls)
    assert not errors


def test_u2_parameter_range_and_late_consent_invalidate(wb, monkeypatch):
    page, _, _, errors = wb
    _, calls = simulated(wb, monkeypatch)
    preflight(page)
    page.locator('#wbAIParameters input').fill("2")
    expect(page.locator("#wbAIConfirm")).to_have_count(0)
    preflight(page)
    page.locator("#wbAIRange").click()
    page.locator("#wbClipIn").fill("0.1")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    expect(page.locator("#wbAIConfirm")).to_have_count(0)
    expect(page.locator("#wbAIPreflight")).to_be_disabled()
    # Restore the already approved output interval; do not weaken its contract.
    page.locator("#wbAIRange").click()
    page.locator("#wbClipIn").fill("0")
    page.locator("#wbClipApply").click()
    save(page, "Saved interval")
    preflight(page)

    def changed_during_consent(route):
        response = route.fetch()
        assert response.ok
        page.locator("#wbProjectTitle").fill("Changed during confirmation")
        route.fulfill(response=response)

    page.route("**/ai/consents", changed_during_consent)
    page.locator("#wbAIConfirm").click()
    expect(page.locator("#wbAINotice")).to_contain_text("未提交")
    assert calls == []
    assert not errors


def test_u2_analysis_review_is_explicit_and_edit_has_separate_consent(wb, monkeypatch):
    from test_video_workbench_ai_lifecycle import PROFILE_ID, UNDERSTAND_ID

    page, _, url, errors = wb
    identity, calls = simulated(wb, monkeypatch)
    page.locator("#wbAIProfile").select_option(UNDERSTAND_ID)
    page.locator("#wbAIPreflight").click()
    expect(page.locator("#wbAIConfirm")).to_be_visible()
    page.locator("#wbAIConsentCheck").check()
    page.locator("#wbAIConfirm").click()
    expect(page.locator("#wbAITasks")).to_contain_text("已完成", timeout=20000)
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    page.get_by_role("button", name="审阅模拟分析", exact=True).click()
    expect(page.locator("#wbAIAcceptAnalysis")).to_be_enabled()
    page.locator("#wbAIAcceptAnalysis").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("已审阅分析结果")
    assert calls == ["analysis"]
    page.locator("#wbAIProfile").select_option(PROFILE_ID)
    preflight(page)
    page.locator("#wbAIConfirm").click()
    expect(page.get_by_role("button", name="比较私有候选", exact=True)).to_be_visible(timeout=20000)
    assert calls == ["analysis", "edit"]
    history = api(page, url, f"/ai/projects/{identity}/history", "post",
                  {"kind": "consents", "cursor": None, "limit": 50})
    assert len(history["items"]) == 2
    assert not errors


def test_u3_lost_accept_response_only_reconciles(wb, monkeypatch):
    page, _, url, errors = wb
    identity, before, _ = candidate_ready(wb, monkeypatch)
    posts = []

    def lost(route):
        posts.append(route.request.post_data_json)
        response = route.fetch()
        assert response.ok
        route.abort()

    page.route("**/ai/candidates/*/accept", lost)
    page.on("dialog", lambda dialog: dialog.accept())
    page.locator("#wbAIAcceptCandidate").click()
    expect(page.locator(".wb-ai-candidate-state")).to_contain_text("结果待对账")
    page.locator("#wbAICandidateRefresh").click()
    expect(page.locator(".wb-ai-candidate-state")).to_contain_text("已接受为新工程")
    assert len(posts) == 1
    assert api(page, url, "/projects/" + identity) == before
    assert not errors


def test_u1_dirty_project_and_intent_are_not_overwritten(wb):
    page, _, url, errors = wb
    identity, _ = prepared(wb)
    fill_intent(page)
    page.locator("#wbProjectTitle").fill("Unsaved engineering draft")
    expect(page.locator("#wbAISave")).to_be_disabled()
    expect(page.locator("#wbAIPreflight")).to_be_disabled()
    assert api(page, url, "/projects/" + identity)["title"] == "Synthetic prompt project"
    page.on("dialog", lambda dialog: dialog.dismiss())
    page.locator("#wbNew").click()
    expect(page.locator("#wbProjectTitle")).to_have_value("Unsaved engineering draft")
    expect(page.locator("#wbAIInstruction")).to_have_value("Make the jacket green.")
    assert not errors


def test_u1_failed_save_retains_draft_without_retry(wb):
    page, _, _, errors = wb
    prepared(wb)
    fill_intent(page)
    calls = []

    def fail(route):
        calls.append(route.request.method)
        route.abort()

    page.route("**/ai/projects/*/instructions", fail)
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAINotice")).to_contain_text("不自动重发")
    expect(page.locator("#wbAIInstruction")).to_have_value("Make the jacket green.")
    assert calls == ["POST"]
    assert not errors


def test_u1_prompt_entry_prepares_selected_video(wb):
    from test_video_workbench_timeline_browser import select_asset

    page, _, url, errors = wb
    media = imported(wb, "cfr-h264.mp4")
    select_asset(page, media["video"])
    expect(page.locator("#wbAIPrepare")).to_be_enabled()
    page.locator("#wbAIPrepare").click()
    expect(page.locator("#wbClipIn")).to_be_visible()
    page.locator("#wbClipIn").fill("0.1")
    page.locator("#wbClipOut").fill("0.5")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    identity = save(page, "Prompt entry project")
    document = api(page, url, "/projects/" + identity)
    clip = document["tracks"][0]["clips"][0]
    assert (clip["source_in_us"], clip["source_out_us"]) == (100000, 500000)
    page.locator("#wbAIClip").select_option(clip["clip_id"])
    fill_intent(page)
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    assert not errors


def test_leave_before_mount_is_safe(wb):
    page, _, url, _ = wb
    # A separate document starts on another page: workbench has never mounted.
    page.goto(url + "/#/dashboard", wait_until="domcontentloaded")
    page.evaluate("window.genboxWorkbench.leave()")
    page.evaluate("window.genboxWorkbench.leave()")


@pytest.mark.parametrize("preset,prop", [
    ("local_add", "presence"), ("local_remove", "presence"),
    ("local_replace", "identity"), ("attribute_change", "clothing"),
    ("global_change", "style"), ("complex_edit", "clothing"), ("free_edit", "clothing"),
])
def test_u1_all_existing_presets_save_manual(wb, preset, prop):
    page, _, url, errors = wb
    identity, _ = prepared(wb)
    fill_intent(page)
    page.locator("#wbAIPreset").select_option(preset)
    page.locator("#wbAIChanges select").select_option(prop)
    if preset == "complex_edit":
        page.locator("#wbAIAddChange").click()
        row = page.locator("#wbAIChanges .wb-ai-row").last
        row.locator("input").nth(0).fill("background")
        row.locator("select").select_option("lighting")
        row.locator("input").nth(1).fill("Soft light")
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    history = api(page, url, f"/ai/projects/{identity}/history", "post",
                  {"kind": "instructions", "cursor": None, "limit": 50})
    record = api(page, url, f"/ai/projects/{identity}/instructions/{history['items'][0]['id']}")
    assert record["preset_id"] == preset
    assert record["target_origin"] == "manual"
    assert not errors
