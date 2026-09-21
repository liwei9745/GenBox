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


@pytest.mark.parametrize("width,height", [(1440, 900), (390, 844)])
def test_u1_manual_intent_save_restore_and_unavailable(wb, tmp_path, width, height):
    page, _, url, errors = wb
    page.set_viewport_size({"width": width, "height": height})
    identity, clip = prepared(wb)
    expect(page.locator("#wbAIAvailability")).to_have_text("AI 理解/编辑不可用")
    expect(page.locator("#wbAIPreflight")).to_be_disabled()
    assert page.locator("#wbAIPreset option").evaluate_all("(nodes) => nodes.map(n => n.value)") == [
        "local_add", "local_remove", "local_replace", "attribute_change",
        "global_change", "complex_edit", "free_edit",
    ]
    fill_intent(page)
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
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
