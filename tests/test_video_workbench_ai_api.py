"""A1 offline projections and authenticated review routes."""

import pytest

from video_workbench.ai.views import AIViews

from test_video_workbench_ai_lifecycle import (
    OWNER, PROFILE_ID, UNDERSTAND_ID, ins_ref, make_plan, plan_ref, rig, save,
)
from test_video_workbench_api import HEADERS, PREFIX, runtime


def test_profiles_route_is_authenticated_and_truthfully_unavailable(runtime):
    client, _ = runtime
    response = client.get(PREFIX + "/ai/profiles", headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == {
        "profiles": [], "execution_mode": "unavailable",
    }
    assert client.get(PREFIX + "/ai/profiles").status_code == 401


def test_ai_mutations_reject_untrusted_origin_before_body_parsing(runtime):
    client, _ = runtime
    response = client.post(
        PREFIX + "/ai/consents",
        headers={**HEADERS, "Origin": "https://untrusted.invalid"},
        content=b"not-json",
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth_required"


@pytest.mark.parametrize("payload", [
    b'{"plan_ref":{},"authorized_actions":[],"extra":1}',
    b'{"plan_ref":{},"plan_ref":{},"authorized_actions":[]}',
])
def test_ai_json_contract_rejects_unknown_and_duplicate_keys(runtime, payload):
    client, _ = runtime
    response = client.post(
        PREFIX + "/ai/consents",
        headers={**HEADERS, "Content-Type": "application/json"},
        content=payload,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_ai_json_routes_require_json_content_type_and_bound_body(runtime):
    client, _ = runtime
    missing_type = client.post(
        PREFIX + "/ai/consents", headers=HEADERS, content=b"{}",
    )
    assert missing_type.status_code == 422
    oversized = client.post(
        PREFIX + "/ai/consents",
        headers={**HEADERS, "Content-Type": "application/json"},
        content=b"{" + b'"x":"' + b"a" * 5000 + b'"}',
    )
    assert oversized.status_code == 422
    assert oversized.json()["error"]["code"] == "invalid_request"


def test_ai_route_identity_is_validated_before_private_lookup(runtime):
    client, _ = runtime
    response = client.get(
        PREFIX + "/ai/tasks/not-a-task-id", headers=HEADERS,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_submission_route_without_explicit_fixture_executor_is_unavailable(runtime):
    client, _ = runtime
    response = client.post(
        PREFIX + "/ai/submissions",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"consent_id": "con_" + "1" * 32},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsupported_capability"


def test_ai_plan_and_consent_views_are_whitelisted_and_digest_free(rig):
    instruction = save(rig)
    plan = make_plan(rig, "edit", instruction=instruction)
    views = AIViews(rig.service)
    payload = views.plan(OWNER, "edit", plan["edit_plan_id"])
    assert set(payload) == {
        "plan_ref", "instruction", "selection", "profile", "parameter_values",
        "provider_omissions", "compiled_instruction", "audio_policy",
        "disclosure", "expected_output", "authorized_actions", "created_at",
        "expires_at",
    }
    assert payload["expected_output"] == {
        "mime_type": "video/mp4", "container": "mp4", "video_codec": "h264",
        "pixel_format": "yuv420p", "width": rig.asset.metadata.width,
        "height": rig.asset.metadata.height, "fps_num": 30, "fps_den": 1,
        "expected_duration_us": rig.asset.metadata.duration_us,
        "audio_policy": "silent", "audio_mode": "silent",
    }
    assert "digest" not in str(payload["selection"])
    consent = views.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
    assert consent["task_id"] is None
    assert set(consent) == {
        "consent_id", "plan_ref", "authorized_actions", "created_at",
        "expires_at", "task_id",
    }


def test_expected_output_audio_mode_is_behavior_not_codec():
    from video_workbench.ai.views import expected_output_view

    policy = {
        "mime_type": "video/mp4", "container": "mp4", "video_codec": "h264",
        "pixel_format": "yuv420p", "canvas": {"width": 640, "height": 360},
        "fps": {"num": 30, "den": 1}, "expected_duration_us": 2_000_000,
        "audio_policy": "preserve_source",
        "audio": {"codec": "aac", "sample_rate_hz": 48_000, "channels": 2},
    }
    assert expected_output_view(policy)["audio_mode"] == "preserve_source"


@pytest.mark.parametrize("operation", ["analysis", "edit"])
def test_wire_selection_resolves_digest_and_rejects_browser_digest(rig, operation):
    from copy import deepcopy
    from video_workbench.media import MediaIngestError

    instruction = save(rig)
    views = AIViews(rig.service)
    selection = deepcopy(rig.selection)
    selection["source"].pop("digest")
    call = views.create_analysis_plan if operation == "analysis" else views.create_edit_plan
    args = [OWNER, ins_ref(instruction),
            UNDERSTAND_ID if operation == "analysis" else PROFILE_ID, {}, selection]
    if operation == "edit":
        args.append("silent")
    plan = call(*args)
    assert plan["selection"] == selection
    selection["source"]["digest"] = rig.selection["source"]["digest"]
    with pytest.raises(MediaIngestError) as caught:
        call(*args)
    assert caught.value.code == "invalid_request"


def test_ai_instruction_and_history_views_do_not_leak_private_values(rig):
    instruction = save(rig)
    views = AIViews(rig.service)
    result = views.instruction(OWNER, rig.project["project_id"], instruction["instruction_id"])
    assert result["instruction_id"] == instruction["instruction_id"]
    assert "accepted_analysis" not in result
    history = views.history(OWNER, rig.project["project_id"], "instructions", None, 50)
    assert history["items"][0]["id"] == instruction["instruction_id"]
    assert "digest" not in str(history)
