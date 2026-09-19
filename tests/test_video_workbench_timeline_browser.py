"""Auxiliary editing against a real isolated API and synthetic media only."""

from copy import deepcopy
import hashlib

import pytest
from playwright.sync_api import expect

from test_video_workbench_browser import api, import_files, login, save, wb
from test_video_workbench_projects import PROFILE
from video_workbench.assets import WORKSPACE_OWNER


def imported(wb, *names):
    page, _, url, _ = wb
    import_files(page, *names)
    expect(page.locator(".wb-asset")).to_have_count(len(names), timeout=20000)
    return {asset["kind"]: asset for asset in api(page, url, "/assets")["items"]}


def select_asset(page, asset):
    if not page.locator(".wb-assets").is_visible():
        page.locator('button[data-panel="assets"]').click()
    page.locator(f'.wb-asset[data-asset-id="{asset["asset_id"]}"]').click()
    expect(page.locator("#wbAddClip")).to_be_enabled(timeout=15000)


def add_clip(page, asset, *, start="0", end="1", position=None, duration="1"):
    select_asset(page, asset)
    page.locator("#wbAddClip").click()
    if asset["kind"] == "image":
        expect(page.locator("#wbClipDuration")).to_be_visible()
        page.locator("#wbClipDuration").fill(duration)
    else:
        expect(page.locator("#wbClipIn")).to_be_visible()
        page.locator("#wbClipIn").fill(start)
        page.locator("#wbClipOut").fill(end)
    if position is not None:
        page.locator("#wbClipPosition").fill(position)
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog")).to_have_count(0, timeout=15000)


def select_clip(page, index=0, audio=False):
    page.locator('.wb-track').nth(int(audio)).locator('.wb-clip').nth(index).click()
    expect(page.locator("#wbEditClip")).to_be_visible()


def open_project(page, identity):
    page.locator("#wbOpen").click()
    page.locator("#wbOpenID").fill(identity)
    page.locator("#wbOpenID").press("Enter")
    expect(page.locator("#wbProjectID")).to_have_text(identity, timeout=15000)


def saved_document(page, url, title="Synthetic timeline"):
    return api(page, url, "/projects/" + save(page, title))


def test_mixed_add_trim_split_audio_undo_save_reopen_and_original_hashes(wb):
    page, service, url, errors = wb
    assets = imported(wb, "av-aac.mp4", "still.png", "audio-pcm.wav")
    originals = [
        service.asset(WORKSPACE_OWNER, asset["asset_id"]).storage_path
        for asset in assets.values()
    ]
    before = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in originals}
    add_clip(page, assets["video"], start="0.1", end="1.9")
    add_clip(page, assets["image"], duration="1")
    add_clip(page, assets["audio"], start="0.2", end="1.2", position="4")
    select_clip(page)
    page.locator("#wbEditClip").click()
    expect(page.locator("#wbClipIn")).to_have_value("0.1")
    page.locator("#wbClipIn").fill("0.100001")
    page.locator("#wbClipOut").fill("1.800001")
    page.locator("#wbClipMuted").check()
    page.locator("#wbClipGain").fill("1750")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    page.locator("#wbEditClip").click()
    expect(page.locator("#wbClipSplitAt")).to_be_visible()
    page.locator("#wbClipSplitAt").fill("1.000001")
    page.locator("#wbClipSplit").click()
    expect(page.locator(".wb-track").first.locator(".wb-clip")).to_have_count(3)
    page.locator("#wbUndo").click()
    expect(page.locator(".wb-track").first.locator(".wb-clip")).to_have_count(2)
    page.locator("#wbRedo").click()
    expect(page.locator(".wb-track").first.locator(".wb-clip")).to_have_count(3)
    doc = saved_document(page, url)
    picture, audio = [track["clips"] for track in doc["tracks"]]
    assert doc["schema_version"] == 2
    assert [(clip["source_in_us"], clip["source_out_us"], clip["timeline_start_us"])
            for clip in picture] == [(100001, 1000001, 0), (1000001, 1800001, 900000), (0, 1000000, 1700000)]
    assert picture[0]["audio"] == picture[1]["audio"] == {"muted": True, "gain_milli": 1750}
    assert audio[0]["timeline_start_us"] == 4000000
    assert len({clip["clip_id"] for clip in picture + audio}) == 4
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbProjectID")).to_have_text(doc["project_id"], timeout=15000)
    expect(page.locator(".wb-clip")).to_have_count(4)
    assert api(page, url, "/projects/" + doc["project_id"]) == doc
    assert {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in originals} == before
    stored = page.evaluate("JSON.stringify(localStorage)")
    assert "source_in_us" not in stored and "gain_milli" not in stored
    assert not errors


def test_picture_duplicate_move_remove_keeps_audio_position_and_blocks_used_reference(wb):
    page, _, url, errors = wb
    assets = imported(wb, "cfr-h264.mp4", "still.png", "audio-pcm.wav")
    add_clip(page, assets["video"])
    add_clip(page, assets["image"], duration="2")
    add_clip(page, assets["audio"], position="5")
    before = saved_document(page, url)
    select_clip(page, 1)
    page.locator("#wbDuplicateClip").click()
    expect(page.locator("#wbClipDuration")).to_have_value("2")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-track").first.locator(".wb-clip")).to_have_count(3)
    page.locator("#wbMoveLeft").click()
    expect(page.locator("#wbSaveState")).to_have_text("有未保存更改")
    page.locator("#wbRemoveClip").click()
    expect(page.locator(".wb-track").first.locator(".wb-clip")).to_have_count(2)
    after = saved_document(page, url)
    assert after["tracks"] == before["tracks"]
    used = page.get_by_role("button", name="从工程移除 " + assets["video"]["asset_id"], exact=True)
    expect(used).to_be_disabled()
    assert not errors


def test_audio_split_duplicate_requires_nonoverlap_and_preserves_exact_positions(wb):
    page, _, url, errors = wb
    assets = imported(wb, "audio-pcm.wav")
    add_clip(page, assets["audio"], start="0.1", end="1.9", position="3")
    page.locator("#wbEditClip").click()
    expect(page.locator("#wbClipSplitAt")).to_be_visible()
    page.locator("#wbClipSplitAt").fill("1")
    page.locator("#wbClipSplit").click()
    expect(page.locator(".wb-track").nth(1).locator(".wb-clip")).to_have_count(2)
    select_clip(page, 0, audio=True)
    page.locator("#wbDuplicateClip").click()
    expect(page.locator("#wbClipPosition")).to_have_value("4.8")
    page.locator("#wbClipPosition").fill("3.5")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("重叠")
    expect(page.locator(".wb-track").nth(1).locator(".wb-clip")).to_have_count(2)
    page.locator("#wbClipPosition").fill("6")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    audio = saved_document(page, url)["tracks"][1]["clips"]
    assert [(clip["source_in_us"], clip["source_out_us"], clip["timeline_start_us"])
            for clip in audio] == [(100000, 1000000, 3000000), (1000000, 1900000, 3900000), (100000, 1000000, 6000000)]
    assert not errors


@pytest.mark.parametrize("value", ["0.0000001", "1e0", "-1", "NaN", " 1", "01"])
def test_time_input_rejects_inexact_or_non_decimal_values_without_mutation(wb, value):
    page, _, url, errors = wb
    assets = imported(wb, "cfr-h264.mp4")
    add_clip(page, assets["video"])
    original = saved_document(page, url)
    select_clip(page)
    page.locator("#wbEditClip").click()
    expect(page.locator("#wbClipIn")).to_be_visible()
    page.locator("#wbClipIn").fill(value)
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("时间")
    assert api(page, url, "/projects/" + original["project_id"]) == original
    assert not errors


def test_still_split_keeps_virtual_source_zero_and_bounded_duration(wb):
    page, _, url, errors = wb
    assets = imported(wb, "still.png")
    add_clip(page, assets["image"], duration="1.5")
    page.locator("#wbEditClip").click()
    expect(page.locator("#wbClipSplitAt")).to_be_visible()
    page.locator("#wbClipSplitAt").fill("0.4")
    page.locator("#wbClipSplit").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("0.5")
    page.locator("#wbClipSplitAt").fill("0.5")
    page.locator("#wbClipSplit").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    clips = saved_document(page, url)["tracks"][0]["clips"]
    assert [(clip["source_in_us"], clip["source_out_us"], clip["duration_us"])
            for clip in clips] == [(0, 500000, 500000), (0, 1000000, 1000000)]
    assert not errors


def legacy_project(page, url, asset):
    doc = api(page, url, "/projects", "post", {"title": "Old project", "output_profile": PROFILE})
    doc["asset_refs"] = [{"asset_id": asset["asset_id"], "kind": asset["kind"], "digest": asset["content_sha256"]}]
    doc["tracks"][0]["clips"] = [{
        "clip_id": "clip_legacy", "asset_id": asset["asset_id"], "source_in_us": 100000,
        "source_out_us": 1100000, "timeline_start_us": 0, "duration_us": 1000000,
        "playback_rate": {"num": 1, "den": 1},
    }]
    return api(page, url, "/projects/" + doc["project_id"], "put", {"expected_revision": doc["revision"], "document": doc})


@pytest.mark.parametrize("missing", [False, True])
def test_explicit_upgrade_preserves_schema1_bytes_and_missing_blocks_conversion(wb, missing):
    page, service, url, errors = wb
    asset = imported(wb, "av-aac.mp4")["video"]
    original = legacy_project(page, url, asset)
    path = service.projects.root / (original["project_id"] + ".json")
    before = path.read_bytes()
    open_project(page, original["project_id"])
    expect(page.locator("#wbUpgrade")).to_be_visible()
    if missing:
        service.asset(WORKSPACE_OWNER, asset["asset_id"]).storage_path.unlink()
    page.locator("#wbUpgrade").click()
    if missing:
        expect(page.locator("#wbNotice")).to_contain_text("不存在", timeout=15000)
        expect(page.locator("#wbProjectID")).to_have_text(original["project_id"])
        expect(page.locator(".wb-clip")).to_have_count(1)
    else:
        expect(page.locator("#wbUpgrade")).to_be_hidden(timeout=15000)
        identity = page.locator("#wbProjectID").inner_text()
        assert identity != original["project_id"]
        converted = api(page, url, "/projects/" + identity)
        assert converted["schema_version"] == 2
        assert converted["tracks"][0]["clips"][0]["audio"] == {"muted": False, "gain_milli": 1000}
        assert converted["tracks"][0]["clips"][0]["source_in_us"] == 100000
    assert path.read_bytes() == before
    assert api(page, url, "/projects/" + original["project_id"]) == original
    assert not errors


def test_undo_after_save_keeps_current_revision_and_conflict_preserves_clip_draft(wb):
    page, _, url, errors = wb
    asset = imported(wb, "cfr-h264.mp4")["video"]
    add_clip(page, asset)
    first = saved_document(page, url)
    select_clip(page)
    page.locator("#wbDuplicateClip").click()
    expect(page.locator("#wbClipApply")).to_be_visible()
    page.locator("#wbClipApply").click()
    second = saved_document(page, url)
    page.locator("#wbUndo").click()
    third = saved_document(page, url)
    assert third["revision"] == second["revision"] + 1
    assert third["tracks"] == first["tracks"]
    newer = deepcopy(third)
    newer["title"] = "Another editor"
    remote = api(page, url, "/projects/" + third["project_id"], "put", {"expected_revision": third["revision"], "document": newer})
    page.locator("#wbRedo").click()
    page.locator("#wbSave").click()
    expect(page.locator("#wbConflict")).to_be_visible()
    expect(page.locator(".wb-clip")).to_have_count(2)
    page.locator("#wbConflictSaveAs").click()
    expect(page.locator("#wbSaveState")).to_have_text("已保存")
    copied = api(page, url, "/projects/" + page.locator("#wbProjectID").inner_text())
    assert copied["project_id"] != third["project_id"]
    assert copied["tracks"] == second["tracks"]
    assert api(page, url, "/projects/" + third["project_id"]) == remote
    assert not errors


def test_source_preview_seek_and_play_stay_in_selected_original_interval(wb):
    page, _, _, errors = wb
    asset = imported(wb, "cfr-h264.mp4")["video"]
    add_clip(page, asset, start="0.3", end="0.6")
    media = page.locator("#wbPreview video")
    expect(media).to_be_visible()
    expect(page.locator("#wbPreviewKind")).to_have_text("源片段 · 0.3–0.6 秒")
    page.wait_for_function("document.querySelector('#wbPreview video').readyState >= 2")
    media.evaluate("(node) => { node.currentTime = 0; }")
    page.wait_for_function("document.querySelector('#wbPreview video').currentTime >= .3")
    media.evaluate("(node) => { node.currentTime = 1.5; }")
    page.wait_for_function("document.querySelector('#wbPreview video').currentTime <= .6")
    media.evaluate("(node) => node.play()")
    page.wait_for_function("document.querySelector('#wbPreview video').paused", timeout=5000)
    assert .3 <= media.evaluate("(node) => node.currentTime") <= .6
    assert not errors


def hold_asset_response(page, asset):
    page.evaluate("""identity => {
        const original = window.fetch;
        window.heldAssetResponse = false;
        let held = false;
        const gate = new Promise(resolve => { window.releaseAssetResponse = resolve; });
        window.fetch = async (...args) => {
            const response = await original(...args);
            if (!held && String(args[0]).endsWith('/assets/' + identity)) {
                held = true; window.heldAssetResponse = true;
                await gate;
            }
            return response;
        };
    }""", asset["asset_id"])


def test_closed_range_dialog_cannot_apply_late_metadata_to_new_draft(wb):
    page, _, _, errors = wb
    asset = imported(wb, "cfr-h264.mp4")["video"]
    select_asset(page, asset)
    hold_asset_response(page, asset)
    page.locator("#wbAddClip").click()
    page.wait_for_function("window.heldAssetResponse")
    page.keyboard.press("Escape")
    page.locator("#wbNew").click()
    page.evaluate("window.releaseAssetResponse()")
    expect(page.locator(".wb-dialog")).to_have_count(0)
    expect(page.locator(".wb-clip")).to_have_count(0)
    expect(page.locator("#wbProjectID")).to_have_text("未保存")
    expect(page.locator("#wbSaveState")).to_have_text("尚未保存")
    assert not errors


def test_navigation_during_conversion_does_not_replace_original_or_create_project(wb):
    page, service, url, errors = wb
    asset = imported(wb, "av-aac.mp4")["video"]
    original = legacy_project(page, url, asset)
    open_project(page, original["project_id"])
    select_asset(page, asset)
    expect(page.locator("#wbPreview video")).to_be_visible()
    before = {path.name: path.read_bytes() for path in service.projects.root.glob("*.json")}
    hold_asset_response(page, asset)
    page.locator("#wbUpgrade").click()
    page.wait_for_function("window.heldAssetResponse")
    page.evaluate("window.genboxWorkbench.leave(); window.genboxWorkbench.enter(); window.releaseAssetResponse()")
    expect(page.locator("#wbUpgrade")).to_be_enabled(timeout=15000)
    expect(page.locator("#wbProjectID")).to_have_text(original["project_id"])
    assert {path.name: path.read_bytes() for path in service.projects.root.glob("*.json")} == before
    assert not errors


def test_late_completed_upgrade_response_does_not_replace_active_original_draft(wb):
    page, service, url, errors = wb
    asset = imported(wb, "av-aac.mp4")["video"]
    original = legacy_project(page, url, asset)
    open_project(page, original["project_id"])
    original_path = service.projects.root / (original["project_id"] + ".json")
    before = original_path.read_bytes()
    page.evaluate("""() => {
        const original = window.fetch;
        const gate = new Promise(resolve => { window.releaseUpgradeSave = resolve; });
        window.fetch = async (...args) => {
            const response = await original(...args);
            if (String(args[0]).includes('/projects/') && args[1]?.method === 'PUT') {
                window.completedUpgrade = (await response.clone().json()).project_id;
                await gate;
            }
            return response;
        };
    }""")
    page.locator("#wbUpgrade").click()
    page.wait_for_function("window.completedUpgrade")
    page.evaluate("window.genboxWorkbench.leave(); window.genboxWorkbench.enter(); window.releaseUpgradeSave()")
    expect(page.locator("#wbUpgrade")).to_be_enabled(timeout=15000)
    expect(page.locator("#wbProjectID")).to_have_text(original["project_id"])
    assert original_path.read_bytes() == before
    assert api(page, url, "/projects/" + page.evaluate("window.completedUpgrade"))["schema_version"] == 2
    assert not errors


def test_missing_source_after_range_dialog_open_cannot_authorize_trim(wb):
    page, service, url, errors = wb
    asset = imported(wb, "cfr-h264.mp4")["video"]
    add_clip(page, asset)
    before = saved_document(page, url)
    select_clip(page)
    page.locator("#wbEditClip").click()
    expect(page.locator("#wbClipOut")).to_be_visible()
    service.asset(WORKSPACE_OWNER, asset["asset_id"]).storage_path.unlink()
    page.locator("#wbClipOut").fill("0.5")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("不存在")
    page.keyboard.press("Escape")
    expect(page.locator(".wb-clip")).to_contain_text("源 0–1 秒")
    after = saved_document(page, url)
    assert after["tracks"] == before["tracks"]
    assert not errors


def test_missing_clip_reopen_remains_visible_and_can_be_removed_explicitly(wb):
    page, service, url, errors = wb
    asset = imported(wb, "cfr-h264.mp4")["video"]
    add_clip(page, asset)
    original = saved_document(page, url)
    service.asset(WORKSPACE_OWNER, asset["asset_id"]).storage_path.unlink()
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator(".wb-clip")).to_contain_text("素材缺失", timeout=15000)
    select_clip(page)
    expect(page.locator("#wbEditClip")).to_be_disabled()
    expect(page.locator("#wbDuplicateClip")).to_be_disabled()
    page.locator("#wbRemoveClip").click()
    expect(page.locator(".wb-clip")).to_have_count(0)
    removed = saved_document(page, url)
    assert removed["tracks"][0]["clips"] == []
    assert removed["asset_refs"] == original["asset_refs"]
    assert not errors


def test_audio_gain_and_project_end_limits_are_rejected_without_clamping(wb):
    page, _, url, errors = wb
    asset = imported(wb, "audio-pcm.wav")["audio"]
    add_clip(page, asset, position="119")
    before = saved_document(page, url)
    select_clip(page, audio=True)
    page.locator("#wbEditClip").click()
    expect(page.locator("#wbClipPosition")).to_be_visible()
    page.locator("#wbClipGain").fill("2001")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("0–2000")
    expect(page.locator("#wbClipGain")).to_have_value("2001")
    page.locator("#wbClipGain").fill("2000")
    page.locator("#wbClipPosition").fill("119.000001")
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("120")
    assert api(page, url, "/projects/" + before["project_id"]) == before
    assert not errors


def test_twenty_picture_clips_cannot_be_duplicated_past_limit(wb):
    page, _, url, errors = wb
    asset = imported(wb, "still.png")["image"]
    doc = api(page, url, "/projects", "post", {"title": "Twenty clips", "output_profile": PROFILE, "schema_version": 2})
    doc["asset_refs"] = [{"asset_id": asset["asset_id"], "kind": asset["kind"], "digest": asset["content_sha256"]}]
    doc["tracks"][0]["clips"] = [{
        "clip_id": f"clip_{index}", "asset_id": asset["asset_id"], "source_in_us": 0,
        "source_out_us": 6000000, "duration_us": 6000000, "timeline_start_us": index * 6000000,
        "playback_rate": {"num": 1, "den": 1}, "audio": None,
    } for index in range(20)]
    saved = api(page, url, "/projects/" + doc["project_id"], "put", {"expected_revision": doc["revision"], "document": doc})
    open_project(page, saved["project_id"])
    select_clip(page, 19)
    page.locator("#wbDuplicateClip").click()
    expect(page.locator("#wbClipDuration")).to_be_visible()
    page.locator("#wbClipApply").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("20")
    expect(page.locator(".wb-clip")).to_have_count(20)
    assert api(page, url, "/projects/" + doc["project_id"]) == saved
    assert not errors


def open_relink(page, source, replacement):
    select_asset(page, replacement)
    action = page.get_by_role("button", name="替换工程素材 " + source["asset_id"], exact=True)
    expect(action).to_be_enabled()
    action.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#wbRelinkConfirm")).to_be_focused()
    expect(page.locator(".wb-relink-summary")).to_contain_text(replacement["asset_id"])


@pytest.mark.parametrize("missing", [False, True])
def test_relink_all_video_clips_preserves_ranges_original_bytes_undo_and_save(wb, missing):
    page, service, url, errors = wb
    imported(wb, "cfr-h264.mp4", "vfr-h264.mp4")
    assets = api(page, url, "/assets")["items"]
    source = next(asset for asset in assets if asset["metadata"]["width"] == 640)
    replacement = next(asset for asset in assets if asset["metadata"]["width"] == 320)
    original_path = service.asset(WORKSPACE_OWNER, source["asset_id"]).storage_path
    replacement_path = service.asset(WORKSPACE_OWNER, replacement["asset_id"]).storage_path
    original_bytes, replacement_bytes = original_path.read_bytes(), replacement_path.read_bytes()
    add_clip(page, source, start="0.1", end="0.9")
    add_clip(page, source, start="1", end="1.8")
    before = saved_document(page, url)
    if missing:
        original_path.unlink()
        page.reload(wait_until="domcontentloaded")
        login(page)
        expect(page.locator(".wb-clip .wb-error-text")).to_have_count(2, timeout=15000)
    open_relink(page, source, replacement)
    page.keyboard.press("Enter")
    expect(page.locator(".wb-dialog")).to_have_count(0)
    expect(page.locator(".wb-clip")).to_have_count(2)
    expect(page.locator("#wbRefCount")).to_have_text("1")
    # Undo before saving must preserve the old missing-source exception.
    page.locator("#wbUndo").click()
    unchanged = saved_document(page, url)
    assert unchanged["tracks"] == before["tracks"]
    assert unchanged["asset_refs"] == before["asset_refs"]
    page.locator("#wbRedo").click()
    relinked = saved_document(page, url)
    expected = deepcopy(before["tracks"])
    for clip in expected[0]["clips"]:
        clip["asset_id"] = replacement["asset_id"]
    assert relinked["tracks"] == expected
    assert relinked["asset_refs"] == [{
        "asset_id": replacement["asset_id"], "kind": "video", "digest": replacement["content_sha256"],
    }]
    assert replacement_path.read_bytes() == replacement_bytes
    if not missing:
        assert original_path.read_bytes() == original_bytes
        page.locator("#wbUndo").click()
        restored = saved_document(page, url)
        assert restored["revision"] == relinked["revision"] + 1
        assert restored["tracks"] == before["tracks"]
    else:
        assert not original_path.exists()
    page.reload(wait_until="domcontentloaded")
    login(page)
    expect(page.locator("#wbProjectID")).to_have_text(before["project_id"], timeout=15000)
    expect(page.locator(".wb-clip")).to_have_count(2)
    assert not errors


def test_relink_rejects_short_audio_replacement_without_clamping(wb):
    page, _, url, errors = wb
    imported(wb, "audio-mp3.mp3", "audio-pcm.wav")
    assets = api(page, url, "/assets")["items"]
    source = next(asset for asset in assets if asset["metadata"]["duration_us"] > 2000000)
    replacement = next(asset for asset in assets if asset["metadata"]["duration_us"] == 2000000)
    add_clip(page, source, start="0.1", end="2.03", position="4")
    before = saved_document(page, url)
    open_relink(page, source, replacement)
    page.locator("#wbRelinkConfirm").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("原始时长")
    page.keyboard.press("Escape")
    after = saved_document(page, url)
    assert after["tracks"] == before["tracks"]
    assert after["asset_refs"] == before["asset_refs"]
    assert not errors


@pytest.mark.parametrize("reverse", [False, True])
def test_relink_rejects_video_audio_presence_change_without_resetting_audio(wb, reverse):
    page, _, url, errors = wb
    imported(wb, "cfr-h264.mp4", "av-aac.mp4")
    assets = api(page, url, "/assets")["items"]
    source = next(asset for asset in assets if bool(asset["metadata"]["audio_streams"]) == reverse)
    replacement = next(asset for asset in assets if bool(asset["metadata"]["audio_streams"]) != reverse)
    add_clip(page, source)
    if reverse:
        page.locator("#wbEditClip").click()
        expect(page.locator("#wbClipGain")).to_be_visible()
        page.locator("#wbClipGain").fill("1700")
        page.locator("#wbClipMuted").check()
        page.locator("#wbClipApply").click()
        expect(page.locator(".wb-dialog")).to_have_count(0)
    before = saved_document(page, url)
    open_relink(page, source, replacement)
    page.locator("#wbRelinkConfirm").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("音轨")
    page.keyboard.press("Escape")
    after = saved_document(page, url)
    assert after["tracks"] == before["tracks"]
    assert after["asset_refs"] == before["asset_refs"]
    assert not errors


def test_relink_rejects_different_media_kind_before_mutating_references(wb):
    page, _, url, errors = wb
    assets = imported(wb, "cfr-h264.mp4", "still.png")
    add_clip(page, assets["video"])
    before = saved_document(page, url)
    open_relink(page, assets["video"], assets["image"])
    page.locator("#wbRelinkConfirm").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("类型")
    page.keyboard.press("Escape")
    assert saved_document(page, url)["tracks"] == before["tracks"]
    assert not errors


def test_relink_rechecks_replacement_after_confirmation_and_rejects_missing(wb):
    page, service, url, errors = wb
    imported(wb, "still.png", "still.webp")
    assets = api(page, url, "/assets")["items"]
    source, replacement = assets
    add_clip(page, source)
    before = saved_document(page, url)
    open_relink(page, source, replacement)
    service.asset(WORKSPACE_OWNER, replacement["asset_id"]).storage_path.unlink()
    page.locator("#wbRelinkConfirm").click()
    expect(page.locator(".wb-dialog .wb-error-text")).to_contain_text("不存在")
    page.keyboard.press("Escape")
    after = saved_document(page, url)
    assert after["tracks"] == before["tracks"]
    assert after["asset_refs"] == before["asset_refs"]
    assert not errors


def test_relink_to_existing_reference_deduplicates_and_preserves_independent_audio(wb):
    page, _, url, errors = wb
    imported(wb, "audio-mp3.mp3", "audio-pcm.wav")
    source, replacement = api(page, url, "/assets")["items"]
    add_clip(page, source, position="2")
    add_clip(page, replacement, position="5")
    before = saved_document(page, url)
    open_relink(page, source, replacement)
    page.locator("#wbRelinkConfirm").click()
    expect(page.locator(".wb-dialog")).to_have_count(0)
    after = saved_document(page, url)
    expected = deepcopy(before["tracks"])
    expected[1]["clips"][0]["asset_id"] = replacement["asset_id"]
    assert after["tracks"] == expected
    assert len(after["asset_refs"]) == 1
    assert not errors


@pytest.mark.parametrize("width,height", [(1440, 900), (1114, 994), (1024, 768), (390, 844)])
def test_populated_editor_viewports_keyboard_and_screenshots(wb, tmp_path, width, height):
    page, _, _, errors = wb
    assets = imported(wb, "cfr-h264.mp4", "still.png", "audio-pcm.wav")
    add_clip(page, assets["video"])
    add_clip(page, assets["image"])
    add_clip(page, assets["audio"], position="4")
    page.set_viewport_size({"width": width, "height": height})
    select_clip(page)
    page.locator("#wbEditClip").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#wbClipIn")).to_be_focused()
    page.locator("#wbClipIn").fill("0.1")
    page.locator("#wbClipOut").press("Enter")
    expect(page.locator(".wb-dialog")).to_have_count(0)
    page.locator("#wbUndo").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#wbRedo")).to_be_enabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(page.locator("#wbPreview video")).to_be_visible()
    page.wait_for_function("document.querySelector('#wbPreview video').readyState >= 2")
    assert page.locator("#wbPreview video").evaluate("""video => {
        const canvas = document.createElement('canvas');
        canvas.width = 64; canvas.height = 36;
        const context = canvas.getContext('2d');
        context.drawImage(video, 0, 0, 64, 36);
        const data = context.getImageData(0, 0, 64, 36).data;
        return new Set(Array.from(data)).size > 20;
    }""")
    page.locator("#wbProjectTitle").scroll_into_view_if_needed()
    page.screenshot(path=str(tmp_path / f"workspace-{width}x{height}.png"), full_page=True)
    page.locator(".wb-timeline").scroll_into_view_if_needed()
    page.screenshot(path=str(tmp_path / f"timeline-{width}x{height}.png"), full_page=True)
    boxes = page.locator(".wb-timeline button:visible").evaluate_all("""nodes => nodes.map(node => {
        const b = node.getBoundingClientRect(); return {width: b.width, height: b.height};
    })""")
    assert all(box["width"] >= 24 and box["height"] >= 24 for box in boxes)
    assert not errors
