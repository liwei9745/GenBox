"""W3-4 real loopback UI, synthetic media only, no model or network adapter."""

import pytest
from playwright.sync_api import expect

from test_video_workbench_browser import api, login, save, wb
from test_video_workbench_timeline_browser import add_clip, imported


def prepared(wb):
    page, _, url, _ = wb
    media = imported(wb, "cfr-h264.mp4")
    add_clip(page, media["video"], end="0.5")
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
