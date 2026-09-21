"""UA-1 browser journey; explicitly injected local suggestions, no Google I/O."""

from pathlib import Path
from types import MappingProxyType

import pytest
from playwright.sync_api import expect

from video_workbench.ai import records, validation
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai.understanding import OfflineUnderstanding
from video_workbench.assets import WORKSPACE_OWNER
from test_video_workbench_ai_browser import prepared, fill_intent
from test_video_workbench_ai_lifecycle import UNDERSTAND_ID
from test_video_workbench_ai_records import profile_value
from test_video_workbench_ai_runner import output
from test_video_workbench_ai_understanding import install
from test_video_workbench_browser import api, login, wb


@pytest.mark.parametrize("width", [1440, 390])
def test_ua1_simulated_analysis_review_manual_refresh(wb, monkeypatch, width):
    page, service, url, errors = wb
    page.set_viewport_size({"width": width, "height": 900})
    identity, clip = prepared(wb, full=True)
    expect(page.locator("#wbAIAvailability")).to_have_text("AI 理解/编辑不可用")
    before = api(page, url, "/projects/" + identity)
    monkeypatch.setattr(validation, "EVIDENCE_REFS", MappingProxyType({"fixture_doc": "fixture"}))
    profile = profile_value("video_understand")
    profile["profile_id"] = UNDERSTAND_ID
    flow = AIWorkflow(service, profiles={UNDERSTAND_ID: profile}, transport_policies={})
    install(flow, monkeypatch)
    reply = output()
    reply["target_description"] = "<script>fetch('https://synthetic.invalid')</script> Green jacket."
    local = OfflineUnderstanding(flow, WORKSPACE_OWNER, suggestion=records.canonical(reply))
    service.configure_ai_fixture(local.callbacks())
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAIAvailability")).to_contain_text("隔离模拟")
    expect(page.locator("#wbAIRestore")).to_be_enabled()
    page.locator("#wbAIClip").select_option(clip["clip_id"])
    fill_intent(page)
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    page.locator("#wbAIProfile").select_option(UNDERSTAND_ID)
    page.locator("#wbAIPreflight").click()
    expect(page.locator("#wbAIConfirm")).to_be_visible()
    expect(page.locator("#wbAIConfirm")).to_be_disabled()
    page.locator("#wbAIConsentCheck").check()
    submissions = []

    def lost_response(route):
        submissions.append(route.request.post_data_json)
        response = route.fetch()
        assert response.ok
        route.abort()

    page.route("**/ai/submissions", lost_response)
    page.locator("#wbAIConfirm").click()
    expect(page.locator("#wbAINotice")).to_contain_text("不会自动重发")
    page.locator("#wbAIRefreshTasks").click()
    expect(page.locator("#wbAITasks")).to_contain_text("已完成", timeout=20000)
    assert local.submit_count == len(submissions) == 1
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAITasks")).to_contain_text("已完成", timeout=15000)
    page.get_by_role("button", name="审阅模拟分析", exact=True).click()
    expect(page.locator("#wbAIAcceptAnalysis")).to_be_enabled()
    expect(page.locator("#wbAIReview")).to_contain_text("隔离模拟分析，非真实 AI")
    expect(page.locator("#wbAIReview")).to_contain_text(reply["target_description"])
    assert page.locator("#wbAIReview script").count() == 0
    evidence = Path(__file__).resolve().parents[1] / "artifacts" / "ua1-offline"
    evidence.mkdir(parents=True, exist_ok=True)
    page.locator("#wbAIReview").scroll_into_view_if_needed()
    page.screenshot(path=str(evidence / f"ua1-review-{width}.png"), full_page=True)
    page.locator("#wbAIAcceptAnalysis").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("已审阅分析结果")
    expect(page.locator("#wbAITarget")).to_have_value(reply["target_description"])
    assert local.submit_count == 1
    assert api(page, url, "/projects/" + identity) == before
    history = api(page, url, f"/ai/projects/{identity}/history", "post",
                  {"kind": "consents", "cursor": None, "limit": 50})
    assert len(history["items"]) == 1
    page.locator("#wbAITarget").fill("Manually reviewed green jacket.")
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbAITarget")).to_have_value("Manually reviewed green jacket.", timeout=15000)
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    assert local.submit_count == 1 and not local._prepared
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#wbAIInstruction").scroll_into_view_if_needed()
    page.screenshot(path=str(evidence / f"ua1-browser-{width}.png"), full_page=True)
    assert not errors
