"""A1 offline projections and authenticated review routes."""

from video_workbench.ai.views import AIViews

from test_video_workbench_ai_lifecycle import (
    OWNER, make_plan, plan_ref, rig, save,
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


def test_ai_instruction_and_history_views_do_not_leak_private_values(rig):
    instruction = save(rig)
    views = AIViews(rig.service)
    result = views.instruction(OWNER, rig.project["project_id"], instruction["instruction_id"])
    assert result["instruction_id"] == instruction["instruction_id"]
    assert "accepted_analysis" not in result
    history = views.history(OWNER, rig.project["project_id"], "instructions", None, 50)
    assert history["items"][0]["id"] == instruction["instruction_id"]
    assert "digest" not in str(history)
