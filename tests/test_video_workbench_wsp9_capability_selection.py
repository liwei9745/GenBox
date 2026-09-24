"""WSP-9 offline capability selection and preflight conformance."""

import pytest
from playwright.sync_api import expect

from test_video_workbench_api import HEADERS, PREFIX, runtime
from test_video_workbench_browser import api, import_files, save, wb
from test_video_workbench_timeline_browser import add_clip
from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.synthetic_protocol import (
    SyntheticGenerationSession,
    build_generation_request,
    generation_event,
)
from video_workbench.ai.understanding_catalog import capability_catalog


MEDIA = b"synthetic-wsp9-media"


def test_provider_model_capability_matrix_keeps_capabilities_independent():
    entries = capability_catalog()
    matrix = {
        (item["provider_id"], item["model_id"]): item["capability"]
        for item in entries
        if item["model_id"] in {
            "qwen-vl-video-candidate",
            "seedance-video-generation-candidate",
            "minimax-h3-context-ir-candidate",
            "minimax-h3-video-generation-candidate",
        }
    }
    assert matrix == {
        ("qwen", "qwen-vl-video-candidate"): "understanding",
        ("seedance", "seedance-video-generation-candidate"): "generation",
        ("minimax", "minimax-h3-context-ir-candidate"): "understanding",
        ("minimax", "minimax-h3-video-generation-candidate"): "generation",
    }
    assert all(item["availability"] == "blocked" for item in entries
               if item["model_id"] in {key[1] for key in matrix})
    assert all(item["capability"] != "editing" for item in entries)


def test_capability_catalog_route_is_read_only_and_preflight_matches_selection(runtime):
    client, _ = runtime
    catalog_response = client.get(PREFIX + "/ai/capability-catalog", headers=HEADERS)
    assert catalog_response.status_code == 200
    payload = catalog_response.json()
    qwen = next(item for item in payload["capabilities"]
                if item["model_id"] == "qwen-vl-video-candidate")
    assert payload["execution_mode"] == "offline_catalog"
    assert qwen["capability"] == "understanding"
    assert qwen["availability"] == "blocked"
    assert qwen["local_input_boundary"]["preserve_source"] is True

    response = client.post(
        PREFIX + "/ai/capability-preflight",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={
            "provider_id": qwen["provider_id"],
            "model_id": qwen["model_id"],
            "capability": qwen["capability"],
        },
    )
    assert response.status_code == 200
    result = response.json()
    assert result["allowed"] is False
    assert result["reason"] == "missing_or_unverified_evidence"
    assert result["profile"]["model_id"] == qwen["model_id"]
    assert result["result_disposition"] == "private_candidate"
    assert result["mutation"] == "none"
    assert result["automatic_retry"] is False
    assert result["automatic_model_switch"] is False


def test_capability_mismatch_is_rejected_without_fallback(runtime):
    client, _ = runtime
    response = client.post(
        PREFIX + "/ai/capability-preflight",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={
            "provider_id": "seedance",
            "model_id": "seedance-video-generation-candidate",
            "capability": "editing",
        },
    )
    assert response.status_code == 200
    result = response.json()
    assert result["provider_id"] == "seedance"
    assert result["model_id"] == "seedance-video-generation-candidate"
    assert result["allowed"] is False
    assert result["availability"] == "blocked"
    assert result["reason"] == "capability_mismatch"
    assert result["automatic_fallback"] is False
    assert result["capability"] == "generation"
    assert result["catalog_revision"] == 3
    assert result["profile"]["capability"] == "generation"
    assert result["result_disposition"] == "private_candidate"
    assert result["mutation"] == "none"
    assert result["automatic_retry"] is False
    assert result["automatic_model_switch"] is False


def test_unknown_expired_and_submission_unknown_never_become_success():
    request = build_generation_request(
        "seedance", "seedance-video-generation-candidate", prompt="synthetic",
        media=MEDIA,
    )
    session = SyntheticGenerationSession("seedance", "seedance-video-generation-candidate", request)
    session.submit()
    unknown = session.apply(generation_event(
        state="unknown", request_digest=session.request_digest,
        reason_code="submission_unknown",
    ), now=10)
    assert unknown["state"] == "unknown"
    with pytest.raises(AIContractError):
        session.apply(generation_event(
            state="submission_unknown", request_digest=session.request_digest,
            reason_code="submission_unknown",
        ), now=10)
    expired = session.apply(generation_event(
        state="succeeded", request_digest=session.request_digest,
        video_url="https://synthetic.invalid/seedance.mp4", expires_at=20,
    ), now=20)
    assert expired["state"] == "expired"
    assert expired.get("disposition") is None


def test_workbench_selection_and_catalog_preflight_stay_consistent(wb):
    page, _, url, errors = wb
    catalog = api(page, url, "/ai/capability-catalog")
    qwen = next(item for item in catalog["capabilities"]
                if item["model_id"] == "qwen-vl-video-candidate")
    option = "catalog:" + qwen["profile_id"]
    expect(page.locator(f'#wbAIProfile option[value="{option}"]')).to_have_count(1)
    page.locator("#wbAIProfile").select_option(option)
    expect(page.locator("#wbAICapabilitySummary")).to_contain_text(
        "qwen/qwen-vl-video-candidate"
    )
    expect(page.locator("#wbAIAvailability")).to_contain_text("blocked")
    expect(page.locator("#wbAIPreflight")).to_be_disabled()

    import_files(page, "cfr-h264.mp4")
    asset = next(item for item in api(page, url, "/assets")["items"] if item["kind"] == "video")
    add_clip(page, asset, end="0.5")
    save(page, "WSP-9 selection")
    clip = api(page, url, "/projects/" + page.locator("#wbProjectID").inner_text())["tracks"][0]["clips"][0]
    page.locator("#wbAIClip").select_option(clip["clip_id"])
    page.locator("#wbAIInstruction").fill("Describe the selected clip.")
    page.locator("#wbAITarget").fill("A concise description.")
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    page.locator("#wbAIProfile").select_option(option)
    expect(page.locator("#wbAIPreflight")).to_be_enabled()
    with page.expect_response(lambda response: response.url.endswith("/ai/capability-preflight")) as pending:
        page.locator("#wbAIPreflight").click()
    assert pending.value.ok
    expect(page.locator("#wbAIReview")).to_contain_text("阻断")
    expect(page.locator("#wbAIReview")).to_contain_text("private_candidate")
    assert not errors
