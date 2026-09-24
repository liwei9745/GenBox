"""Workspace preset behavior for the shared video-workbench state."""

import re

from playwright.sync_api import expect

from test_video_workbench_browser import api, import_files, save, wb
from test_video_workbench_timeline_browser import add_clip, imported, select_clip


def test_workbench_themes_switch_persist_and_do_not_submit(wb):
    page, _, _, errors = wb
    root = page.locator("#pageWorkbench")
    selector = page.locator("#wbTheme")
    posts = []
    page.on(
        "request",
        lambda request: posts.append(request.url)
        if request.method == "POST" and "/api/video-workbench" in request.url
        else None,
    )

    expect(root).to_have_attribute("data-wb-theme", "mica")
    assert selector.locator("option").evaluate_all(
        "nodes => nodes.map(node => [node.value, node.textContent])"
    ) == [
        ["mica", "云母银白"], ["cloud", "云海蓝白"],
        ["pearl", "珍珠暖灰"], ["sage", "薄雾鼠尾草"],
        ["lilac", "月光紫灰"], ["navy", "海军钢蓝"],
        ["arctic", "极地青灰"],
    ]
    colors = {}
    for theme in ("mica", "cloud", "pearl", "sage", "lilac", "navy", "arctic"):
        selector.select_option(theme)
        expect(root).to_have_attribute("data-wb-theme", theme)
        colors[theme] = root.evaluate(
            "node => getComputedStyle(node).getPropertyValue('--wb-app-bg').trim()"
        )
    assert len(set(colors.values())) == 7
    assert page.evaluate(
        "localStorage.getItem('genbox.workbench.v1.theme')"
    ) == "arctic"
    page.reload(wait_until="domcontentloaded")
    expect(root).to_have_attribute("data-wb-theme", "arctic")
    expect(selector).to_have_value("arctic")
    assert posts == []
    assert not errors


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
    expect(page.locator(".wb-preview-pane")).to_be_visible()
    expect(page.locator(".wb-inspector")).not_to_be_visible()
    page.locator('button[data-panel="details"]').click()
    expect(page.locator(".wb-inspector")).to_be_visible()
    expect(page.locator(".wb-preview-pane")).not_to_be_visible()
    page.locator('button[data-panel="preview"]').click()
    expect(page.locator(".wb-preview-pane")).to_be_visible()
    expect(page.locator(".wb-inspector")).not_to_be_visible()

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
    expect(page.locator('button[data-e1-stage="source"]')).to_have_attribute(
        "aria-current", "step"
    )
    page.locator('button[data-e1-stage="intent"]').click()
    expect(page.locator(".wb-ai-source-stage")).not_to_be_visible()
    expect(page.locator(".wb-ai-instruction-stage")).to_be_visible()
    expect(page.locator(".wb-ai-run-stage")).to_be_visible()
    expect(page.locator('button[data-e1-stage="intent"]')).to_have_attribute(
        "aria-current", "step"
    )
    page.locator('button[data-e1-stage="review"]').click()
    expect(page.locator(".wb-ai-result-stage")).to_be_visible()
    expect(page.locator('button[data-e1-stage="review"]')).to_have_attribute(
        "aria-controls", "wbAIResultStageTitle"
    )

    assert page.evaluate(
        "localStorage.getItem('genbox.workbench.v1.workspace')"
    ) == "e1"
    assert posts == []
    assert not errors


def test_e1_guidance_explains_unsaved_project_and_keeps_action_non_mutating(wb):
    page, _, _, errors = wb
    posts = []
    page.on(
        "request",
        lambda request: posts.append(request.url)
        if request.method == "POST" and "/api/video-workbench" in request.url
        else None,
    )
    page.locator('button[data-workspace="e1"]').click()
    expect(page.locator("#wbE1Guide")).to_be_visible()
    expect(page.locator("#wbE1GuideTitle")).to_have_text("保存工程后再开始")
    page.locator("#wbE1GuideAction").click()
    expect(page.locator("#wbSave")).to_be_focused()
    assert posts == []
    assert not errors


def test_e1_guidance_moves_from_source_to_saved_intent_and_review_empty_state(wb):
    page, _, url, errors = wb
    media = imported(wb, "cfr-h264.mp4")
    add_clip(page, media["video"], end="0.5")
    identity = save(page, "E1 guidance project")
    document = api(page, url, "/projects/" + identity)
    clip = document["tracks"][0]["clips"][0]
    page.locator(f'button[data-workspace="e1"]').click()
    page.locator("#wbAIClip").select_option(clip["clip_id"])
    expect(page.locator("#wbE1GuideTitle")).to_have_text("下一步：描述你想怎么改")
    page.locator('button[data-e1-stage="intent"]').click()
    expect(page.locator("#wbE1GuideTitle")).to_have_text("先保存手工意图")
    page.locator('button[data-e1-stage="review"]').click()
    expect(page.locator("#wbE1GuideTitle")).to_have_text("暂无任务记录")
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


def test_preview_viewport_fills_stage_and_supports_local_anchor_zoom(wb):
    page, _, url, errors = wb
    import_files(page, "cfr-h264.mp4")
    asset = next(item for item in api(page, url, "/assets")["items"]
                 if item["kind"] == "video")
    page.locator(f'.wb-asset[data-asset-id="{asset["asset_id"]}"]').click()
    video = page.locator("#wbPreview video")
    expect(video).to_be_visible(timeout=15000)

    preview_box = page.locator("#wbPreview").bounding_box()
    video_box = video.bounding_box()
    assert abs(preview_box["width"] - video_box["width"]) < 1
    assert abs(preview_box["height"] - video_box["height"]) < 1
    expect(page.locator("#wbPreviewZoom")).to_be_enabled()

    posts = []
    page.on("request", lambda request: posts.append(request.url)
            if request.method == "POST" and "/api/video-workbench" in request.url
            else None)
    page.locator("#wbPreviewAnchor").click()
    expect(page.locator("#wbPreviewAnchor")).to_have_attribute("aria-pressed", "true")
    page.locator("#wbPreview").click(position={"x": preview_box["width"] * .72,
                                                "y": preview_box["height"] * .38})
    expect(page.locator("#wbPreview")).to_have_class(re.compile(r"wb-preview-anchor-visible"))
    expect(page.locator("#wbPreviewAnchor")).to_have_attribute("aria-pressed", "false")

    page.locator("#wbPreviewZoom").fill("275")
    expect(page.locator("#wbPreviewZoomValue")).to_have_text("275%")
    assert video.evaluate("node => node.style.transform") == "scale(2.75)"
    assert video.evaluate("node => node.style.transformOrigin") != "50.00% 50.00%"

    page.locator("#wbPreviewFit").click()
    expect(page.locator("#wbPreviewZoomValue")).to_have_text("适合")
    expect(page.locator("#wbPreview")).not_to_have_class(re.compile(r"wb-preview-anchor-visible"))
    assert video.evaluate("node => node.style.transform") == "scale(1)"
    assert posts == []
    assert not errors


def test_preview_first_stage_uses_available_height_and_empty_actions(wb):
    page, _, _, errors = wb
    page.set_viewport_size({"width": 1494, "height": 994})

    media_box = page.locator("#wbMediaWorkspace").bounding_box()
    workspace_box = page.locator(".wb-workspace").bounding_box()
    preview_box = page.locator("#wbPreview").bounding_box()
    assert workspace_box["height"] >= media_box["height"] - 42
    assert preview_box["height"] >= 420
    assert 1.4 <= preview_box["width"] / preview_box["height"] <= 2.4

    clicks = page.evaluate(
        """() => {
          window.__emptyImportClicks = 0;
          document.querySelector('#wbFileInput').addEventListener(
            'click', () => { window.__emptyImportClicks += 1; }
          );
          return window.__emptyImportClicks;
        }"""
    )
    assert clicks == 0
    page.locator("#wbPreview button[aria-label='导入视频']").click()
    assert page.evaluate("window.__emptyImportClicks") == 1

    page.locator("#wbPreview button[aria-label='从图库选择']").click()
    expect(page.locator("dialog.wb-dialog")).to_be_visible()
    expect(page.locator("#wbDialogTitle")).to_have_text("GenBox 图库")
    assert not errors


def test_d1_navigates_existing_picture_clips_without_mutation(wb):
    page, _, _, errors = wb
    video = imported(wb, "cfr-h264.mp4")["video"]
    add_clip(page, video, start="0.1", end="0.8")
    select_clip(page)
    page.locator("#wbDuplicateClip").click()
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-track").first.locator(".wb-clip")).to_have_count(2)

    page.locator('button[data-workspace="d1"]').click()
    page.locator(".wb-track").first.locator(".wb-clip").first.click()
    expect(page.locator("#wbD1Position")).to_have_text("镜头 1 / 2")
    expect(page.locator("#wbD1Details")).to_contain_text("源 0.1–0.8 秒")
    expect(page.locator("#wbD1Previous")).to_be_disabled()
    expect(page.locator("#wbD1Next")).to_be_enabled()

    stored_before = page.evaluate("JSON.stringify(localStorage)")
    posts = []
    page.on("request", lambda request: posts.append(request.url)
            if request.method == "POST" and "/api/video-workbench" in request.url
            else None)
    page.locator("#wbD1Next").click()
    expect(page.locator("#wbD1Position")).to_have_text("镜头 2 / 2")
    expect(page.locator("#wbPreviewKind")).to_contain_text("源片段")
    expect(page.locator("#wbD1Next")).to_be_disabled()
    page.locator("#wbD1Adjust").click()
    expect(page.locator("#wbClipIn")).to_have_value("0.1")
    expect(page.locator("#wbClipOut")).to_have_value("0.8")

    assert posts == []
    assert page.evaluate("JSON.stringify(localStorage)") == stored_before
    assert not errors


def test_a2_reports_existing_state_and_opens_existing_task_center(wb):
    page, _, _, errors = wb
    video = imported(wb, "cfr-h264.mp4")["video"]
    add_clip(page, video, start="0", end="1")
    page.locator('button[data-workspace="a2"]').click()
    page.locator('button[data-panel="details"]').click()

    expect(page.locator("#wbA2Source")).to_contain_text(video["asset_id"])
    expect(page.locator("#wbA2Canvas")).to_have_text("横屏 · 1920 × 1080 · 30 fps")
    expect(page.locator("#wbA2Project")).to_have_text("未保存 · 有未保存更改")
    expect(page.locator("#wbA2TaskSummary")).to_contain_text("1 项")

    save(page, "A2 diagnostics")
    expect(page.locator("#wbA2Project")).to_contain_text("已保存 · r")
    page.locator("#wbProjectTitle").fill("A2 diagnostics changed")
    expect(page.locator("#wbA2Project")).to_contain_text("有未保存更改")

    page.locator("#wbTaskCenter").evaluate("node => { node.open = false; }")
    posts = []
    page.on("request", lambda request: posts.append(request.url)
            if request.method == "POST" and "/api/video-workbench" in request.url
            else None)
    page.locator("#wbA2ShowTasks").click()
    assert page.locator("#wbTaskCenter").evaluate("node => node.open") is True
    assert posts == []

    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors
