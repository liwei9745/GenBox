"""WSP-10 offline capability-type result routing and private review closure."""

import pytest
from playwright.sync_api import expect

from test_video_workbench_api import HEADERS, PREFIX, runtime
from test_video_workbench_browser import api, import_files, save, wb
from test_video_workbench_timeline_browser import add_clip
from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.synthetic_protocol import (
    SyntheticGenerationSession,
    SyntheticProtocolSession,
    build_generation_request,
    build_synthetic_request,
    generation_event,
    route_capability_result,
    synthetic_event,
)
from video_workbench.ai.understanding_catalog import (
    RESULT_LANES,
    capability_decision,
    capability_catalog,
    result_lane,
)


MEDIA = b"synthetic-wsp10-media"
QWEN = ("qwen", "qwen-vl-video-candidate")
SEEDANCE = ("seedance", "seedance-video-generation-candidate")


def suggestion():
    return {
        "target_description": "主体清晰，构图不变。",
        "ambiguity": "none",
        "changes": [{
            "target": "subject", "property": "appearance",
            "instruction": "轻微提升清晰度。",
        }],
        "preserve": [{"target": "composition", "property": "camera"}],
        "unresolved": [],
    }


def understanding_decision():
    return capability_decision(*QWEN, "understanding")


def generation_decision():
    return capability_decision(*SEEDANCE, "generation")


def test_result_lanes_are_frozen_and_editing_is_blocked():
    assert RESULT_LANES == {
        "understanding": "private_understanding_suggestion",
        "generation": "private_candidate",
        "editing": "blocked_unverified",
    }
    assert result_lane("editing") == "blocked_unverified"
    assert result_lane("unknown_type") == "blocked_unverified"
    assert all(item["capability"] != "editing" for item in capability_catalog())

    decision = capability_decision(*SEEDANCE, "editing")
    assert decision["capability_matches"] is False
    assert decision["result_lane"] == "blocked_unverified"
    assert decision["reuse_api"] is None
    routed = route_capability_result(
        decision, state="succeeded", has_video_url=True,
        decision_id=decision["decision_id"],
    )
    assert routed["success"] is False
    assert routed["reason"] == "capability_blocked_unverified"
    assert routed["automatic_accept"] is False
    assert routed["replaces_source"] is False
    assert routed["modifies_original_project"] is False


def test_understanding_success_routes_to_private_suggestion_area():
    decision = understanding_decision()
    request = build_synthetic_request(
        *QWEN, media=MEDIA, prompt="理解画面", input_mode="native_video_file",
    )
    session = SyntheticProtocolSession(*QWEN, request)
    session.submit()
    completed = session.apply(synthetic_event(
        state="completed", request_digest=session.request_digest,
        suggestion=suggestion(),
    ))
    assert completed["state"] == "completed"

    routed = route_capability_result(
        decision, state=completed["state"],
        has_suggestion=bool(completed.get("suggestion")),
        decision_id=decision["decision_id"],
    )
    assert routed["success"] is True
    assert routed["lane"] == "private_understanding_suggestion"
    assert routed["reuse_api"] == "analysis"
    assert routed["disposition"] == "private"
    assert routed["requires_explicit_review"] is True
    assert routed["automatic_accept"] is False
    assert routed["modifies_original_project"] is False
    assert routed["replaces_source"] is False

    failed = session.apply(synthetic_event(
        state="failed", request_digest=session.request_digest, reason_code="synthetic_failed",
    ))
    blocked = route_capability_result(
        decision, state=failed["state"], has_suggestion=False,
        decision_id=decision["decision_id"],
    )
    assert blocked["success"] is False
    assert blocked["disposition"] is None


def test_generation_success_routes_to_private_candidate_and_expiry_is_not_success():
    decision = generation_decision()
    request = build_generation_request(*SEEDANCE, prompt="生成短片")
    session = SyntheticGenerationSession(*SEEDANCE, request)
    session.submit()
    succeeded = session.apply(generation_event(
        state="succeeded", request_digest=session.request_digest,
        video_url="https://synthetic.invalid/seedance.mp4", expires_at=200,
    ), now=100)
    assert succeeded["state"] == "succeeded"

    routed = route_capability_result(
        decision, state=succeeded["state"], has_video_url=bool(succeeded.get("video_url")),
        decision_id=decision["decision_id"],
    )
    assert routed["success"] is True
    assert routed["lane"] == "private_candidate"
    assert routed["reuse_api"] == "candidate"
    assert routed["disposition"] == "private"

    expired = session.apply(generation_event(
        state="succeeded", request_digest=session.request_digest,
        video_url="https://synthetic.invalid/seedance.mp4", expires_at=100,
    ), now=100)
    assert expired["state"] == "expired"
    routed_expired = route_capability_result(
        decision, state=expired["state"], has_video_url=False,
        decision_id=decision["decision_id"],
    )
    assert routed_expired["success"] is False
    assert routed_expired["reason"] == "expired_not_success"
    assert routed_expired["disposition"] is None


def test_unknown_expired_and_submission_unknown_never_become_success():
    for decision, state in (
        (understanding_decision(), "unknown"),
        (understanding_decision(), "submission_unknown"),
        (understanding_decision(), "expired"),
        (generation_decision(), "unknown"),
        (generation_decision(), "submission_unknown"),
        (generation_decision(), "expired"),
        (generation_decision(), "failed"),
        (understanding_decision(), "truncated"),
    ):
        routed = route_capability_result(
            decision, state=state, has_suggestion=True, has_video_url=True,
            decision_id=decision["decision_id"],
        )
        assert routed["success"] is False, (decision["model_id"], state)
        assert routed["disposition"] is None
        assert routed["reason"] in {
            "unknown_not_success", "submission_unknown_not_success",
            "expired_not_success", "non_success_state",
        }

    with pytest.raises(AIContractError):
        route_capability_result(understanding_decision(), state="not_a_state")


def test_model_or_capability_change_invalidates_the_frozen_decision():
    qwen = understanding_decision()
    doubao = capability_decision("doubao", "doubao-video-understanding-candidate", "understanding")
    assert qwen["decision_id"] != doubao["decision_id"]
    mismatched = capability_decision(*SEEDANCE, "editing")
    assert mismatched["decision_id"] != generation_decision()["decision_id"]

    stale = route_capability_result(
        generation_decision(), state="succeeded", has_video_url=True,
        decision_id="sha256:" + "0" * 64,
    )
    assert stale["success"] is False
    assert stale["reason"] == "stale_decision"
    assert stale["decision_id"] == generation_decision()["decision_id"]


def _route(client, decision, **overrides):
    payload = {
        "provider_id": decision["provider_id"],
        "model_id": decision["model_id"],
        "capability": decision["capability"],
        "state": "completed",
        "has_suggestion": False,
        "has_video_url": False,
        "expired": False,
        "decision_id": decision["decision_id"],
    }
    payload.update(overrides)
    response = client.post(
        PREFIX + "/ai/capability-result-route",
        headers={**HEADERS, "Content-Type": "application/json"},
        json=payload,
    )
    return response


def test_catalog_exposes_frozen_result_routing(runtime):
    client, _ = runtime
    response = client.get(PREFIX + "/ai/capability-catalog", headers=HEADERS)
    assert response.status_code == 200
    routing = response.json()["result_routing"]
    assert routing["lanes"]["understanding"] == "private_understanding_suggestion"
    assert routing["lanes"]["generation"] == "private_candidate"
    assert routing["lanes"]["editing"] == "blocked_unverified"
    assert routing["reuse_api"]["private_candidate"] == "candidate"
    assert routing["automatic_accept"] is False
    assert routing["modifies_original_project"] is False


def test_result_route_endpoint_matches_preflight_decision(runtime):
    client, _ = runtime
    preflight = client.post(
        PREFIX + "/ai/capability-preflight",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"provider_id": QWEN[0], "model_id": QWEN[1], "capability": "understanding"},
    ).json()
    assert preflight["result_lane"] == "private_understanding_suggestion"
    assert preflight["reuse_api"] == "analysis"
    assert preflight["decision"]["decision_id"] == preflight["decision_id"]

    routed = _route(
        client, preflight["decision"], state="completed",
        has_suggestion=True, decision_id=preflight["decision_id"],
    )
    assert routed.status_code == 200
    body = routed.json()
    assert body["success"] is True
    assert body["lane"] == "private_understanding_suggestion"
    assert body["reuse_api"] == "analysis"
    assert body["automatic_accept"] is False

    stale = _route(
        client, preflight["decision"], state="completed",
        has_suggestion=True, decision_id="sha256:" + "0" * 64,
    ).json()
    assert stale["success"] is False
    assert stale["reason"] == "stale_decision"

    unknown = _route(
        client, preflight["decision"], state="submission_unknown",
        decision_id=preflight["decision_id"],
    ).json()
    assert unknown["success"] is False
    assert unknown["reason"] == "submission_unknown_not_success"


def test_result_route_endpoint_blocks_editing_and_rejects_unknown_keys(runtime):
    client, _ = runtime
    preflight = client.post(
        PREFIX + "/ai/capability-preflight",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"provider_id": SEEDANCE[0], "model_id": SEEDANCE[1], "capability": "editing"},
    ).json()
    assert preflight["result_lane"] == "blocked_unverified"
    routed = _route(
        client, preflight["decision"], capability="editing", state="succeeded",
        has_video_url=True, decision_id=preflight["decision_id"],
    ).json()
    assert routed["success"] is False
    assert routed["reason"] == "capability_blocked_unverified"

    response = client.post(
        PREFIX + "/ai/capability-result-route",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"provider_id": SEEDANCE[0], "hidden": True},
    )
    assert response.status_code in {400, 422}


def test_workbench_shows_frozen_result_lane_and_clears_on_selection_change(wb):
    page, _, url, errors = wb
    catalog = api(page, url, "/ai/capability-catalog")
    qwen = next(item for item in catalog["capabilities"]
                if item["model_id"] == QWEN[1])
    seedance = next(item for item in catalog["capabilities"]
                    if item["model_id"] == SEEDANCE[1])
    qwen_option = "catalog:" + qwen["profile_id"]
    seedance_option = "catalog:" + seedance["profile_id"]

    page.locator("#wbAIProfile").select_option(qwen_option)
    expect(page.locator("#wbAICapabilitySummary")).to_contain_text("私有理解建议区")
    expect(page.locator("#wbAICapabilitySummary")).to_contain_text(
        "private_understanding_suggestion")

    page.locator("#wbAIProfile").select_option(seedance_option)
    expect(page.locator("#wbAICapabilitySummary")).to_contain_text("私有候选区")
    expect(page.locator("#wbAICapabilitySummary")).to_contain_text("private_candidate")

    page.locator("#wbAIProfile").select_option(qwen_option)
    import_files(page, "cfr-h264.mp4")
    asset = next(item for item in api(page, url, "/assets")["items"] if item["kind"] == "video")
    add_clip(page, asset, end="0.5")
    save(page, "WSP-10 routing")
    clip = api(page, url, "/projects/" + page.locator("#wbProjectID").inner_text())["tracks"][0]["clips"][0]
    page.locator("#wbAIClip").select_option(clip["clip_id"])
    page.locator("#wbAIInstruction").fill("Describe the selected clip.")
    page.locator("#wbAITarget").fill("A concise description.")
    page.locator("#wbAISave").click()
    expect(page.locator("#wbAIOrigin")).to_have_text("手工填写 · 已保存")
    page.locator("#wbAIProfile").select_option(qwen_option)
    expect(page.locator("#wbAIPreflight")).to_be_enabled()
    with page.expect_response(lambda response: response.url.endswith("/ai/capability-preflight")) as pending:
        page.locator("#wbAIPreflight").click()
    assert pending.value.ok
    expect(page.locator("#wbAIReview")).to_contain_text("结果路由")
    expect(page.locator("#wbAIReview")).to_contain_text("private_understanding_suggestion")
    expect(page.locator("#wbAIReview")).to_contain_text("冻结决定")

    page.locator("#wbAIProfile").select_option(seedance_option)
    expect(page.locator("#wbAIReview")).to_have_text("")
    assert not errors
