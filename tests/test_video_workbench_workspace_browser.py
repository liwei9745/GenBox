"""Workspace preset behavior for the shared video-workbench state."""

from playwright.sync_api import expect

from test_video_workbench_browser import wb


def test_workspace_presets_switch_without_submitting_or_replacing_state(wb):
    page, _, _, errors = wb
    posts = []
    page.on(
        "request",
        lambda request: posts.append(request.url)
        if request.method == "POST" and "/api/video-workbench" in request.url
        else None,
    )

    root = page.locator("#pageWorkbench")
    expect(root).to_have_attribute("data-workspace", "a1")
    expect(page.locator('button[data-workspace="a1"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    assert page.locator("button[data-workspace]").count() == 5
    expect(page.locator("#wbPrimarySplitter")).to_be_visible()
    expect(page.locator("#wbStageSplitter")).to_be_visible()

    page.locator('button[data-workspace="a2"]').click()
    expect(root).to_have_attribute("data-workspace", "a2")
    expect(page.locator(".wb-inspector")).to_be_visible()

    page.locator('button[data-workspace="d1"]').click()
    expect(root).to_have_attribute("data-workspace", "d1")
    assert page.locator("#wbManualTools").evaluate("node => node.open") is True

    page.locator('button[data-workspace="d2"]').click()
    expect(root).to_have_attribute("data-workspace", "d2")
    assert page.locator("#wbManualTools").evaluate("node => node.open") is False
    expect(page.locator(".wb-ai-result-stage")).to_be_visible()
    expect(page.locator(".wb-ai-instruction-stage")).not_to_be_visible()

    page.locator('button[data-workspace="e1"]').click()
    expect(root).to_have_attribute("data-workspace", "e1")
    assert page.locator("#wbManualTools").evaluate("node => node.open") is False
    expect(page.locator(".wb-ai-source-stage")).to_be_visible()
    expect(page.locator(".wb-ai-instruction-stage")).not_to_be_visible()
    page.locator('button[data-e1-stage="intent"]').click()
    expect(page.locator(".wb-ai-source-stage")).not_to_be_visible()
    expect(page.locator(".wb-ai-instruction-stage")).to_be_visible()
    expect(page.locator(".wb-ai-run-stage")).to_be_visible()
    page.locator('button[data-e1-stage="review"]').click()
    expect(page.locator(".wb-ai-result-stage")).to_be_visible()

    assert page.evaluate(
        "localStorage.getItem('genbox.workbench.v1.workspace')"
    ) == "e1"
    assert posts == []
    assert not errors


def test_workspace_splitters_are_keyboard_adjustable_resettable_and_responsive(wb):
    page, _, _, errors = wb
    vertical = page.locator("#wbPrimarySplitter")
    horizontal = page.locator("#wbStageSplitter")

    expect(vertical).to_have_attribute("aria-valuenow", "360")
    vertical.press("ArrowLeft")
    expect(vertical).to_have_attribute("aria-valuenow", "384")
    expect(horizontal).to_have_attribute("aria-valuenow", "620")
    horizontal.press("ArrowUp")
    expect(horizontal).to_have_attribute("aria-valuenow", "588")
    stored = page.evaluate(
        "JSON.parse(localStorage.getItem('genbox.workbench.v1.workspaceSizes'))"
    )
    assert stored["a1"] == {"ai": 384, "stage": 588}

    vertical.dblclick()
    expect(vertical).to_have_attribute("aria-valuenow", "360")
    expect(horizontal).to_have_attribute("aria-valuenow", "620")

    page.set_viewport_size({"width": 390, "height": 844})
    expect(vertical).not_to_be_visible()
    expect(horizontal).not_to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors
