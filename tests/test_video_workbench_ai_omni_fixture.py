"""Offline Omni Files/Interactions lifecycle qualification.

These tests exercise only injected callbacks and local synthetic bytes.  They
do not prove Google availability or authorize an online provider.
"""

import base64
import json

import pytest

from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.omni_fixture import (
    OmniOfflineCallbacks,
    normalize_file_event,
    normalize_interaction_event,
)
from video_workbench.ai.runner import AIRunner
from video_workbench.assets import WORKSPACE_OWNER
from test_video_workbench_ai_lifecycle import FIXTURES, rig
from test_video_workbench_ai_runner import queued


def inline_payload(media=b"synthetic-inline-video"):
    return json.dumps({
        "id": "fixture_interaction",
        "status": "completed",
        "model": "gemini-omni-1.1-flash",
        "object": "interaction",
        "steps": [{
            "type": "model_output",
            "content": [{
                "type": "video",
                "mime_type": "video/mp4",
                "data": base64.b64encode(media).decode("ascii"),
            }],
        }],
    }, separators=(",", ":")).encode("utf-8")


def file_event(state, reason=None):
    return {"state": state, "reason_code": reason}


def interaction_event(status, payload=None, reason=None):
    return {
        "status": status, "interaction_id": "fixture_interaction",
        "payload": payload, "reason_code": reason,
    }


@pytest.mark.parametrize("raw", [
    {"state": "PROCESSING", "reason_code": None},
    {"state": "ACTIVE", "reason_code": None},
    {"state": "FAILED", "reason_code": "remote_failed"},
])
def test_file_fixture_states_are_allowlisted(raw):
    assert normalize_file_event(raw) == (raw["state"], raw["reason_code"])


@pytest.mark.parametrize("raw", [
    {"state": "READY", "reason_code": None},
    {"state": "FAILED", "reason_code": None},
    {"state": "ACTIVE", "reason_code": "secret"},
    {"state": "ACTIVE", "reason_code": None, "uri": "https://private.invalid"},
])
def test_file_fixture_rejects_unknown_or_private_fields(raw):
    with pytest.raises(AIContractError):
        normalize_file_event(raw)


def test_interaction_fixture_rejects_wrong_owner_and_malformed_result():
    valid = interaction_event("completed", inline_payload())
    assert normalize_interaction_event(
        valid, expected_interaction_id="fixture_interaction",
    )[0] == "completed"
    for mutation in (
        {"interaction_id": "fixture_other"},
        {"payload": b""},
        {"status": "failed", "payload": None, "reason_code": None},
        {"private_url": "https://private.invalid"},
    ):
        raw = dict(valid)
        raw.update(mutation)
        with pytest.raises(AIContractError):
            normalize_interaction_event(
                raw, expected_interaction_id="fixture_interaction",
            )


def test_upload_processing_then_inline_edit_stays_private(rig):
    task, _, _ = queued(rig, mode="separate_upload", operation="edit")
    session = OmniOfflineCallbacks(
        file_events=(file_event("PROCESSING"), file_event("ACTIVE")),
        interaction_id="fixture_interaction",
        poll_events=(
            interaction_event("in_progress"),
            interaction_event("completed", inline_payload(
                (FIXTURES / "cfr-h264.mp4").read_bytes()
            )),
        ),
    )
    finished = AIRunner(rig.workflow, session.callbacks()).run(
        WORKSPACE_OWNER,
        task["task_id"],
    )
    assert finished["state"] == "completed"
    assert session.upload_calls == session.submit_calls == 1
    assert session.poll_calls == 2 and session.download_calls == 1
    candidate = rig.workflow.store.read(
        WORKSPACE_OWNER,
        rig.project["project_id"],
    )["candidates"][0]
    assert candidate["disposition"] == "private"


def test_omni_fixture_candidate_requires_explicit_populated_fork_adoption(rig):
    task, _, _ = queued(rig, mode="separate_upload", operation="edit")
    source_project_bytes = rig.service.projects._path(
        rig.project["project_id"],
    ).read_bytes()
    session = OmniOfflineCallbacks(
        file_events=(file_event("ACTIVE"),),
        interaction_id="fixture_interaction",
        poll_events=(interaction_event("completed", inline_payload(
            (FIXTURES / "cfr-h264.mp4").read_bytes()
        )),),
    )
    finished = AIRunner(rig.workflow, session.callbacks()).run(
        WORKSPACE_OWNER, task["task_id"],
    )
    assert finished["state"] == "completed"
    state = rig.workflow.store.read(WORKSPACE_OWNER, rig.project["project_id"])
    candidate = state["candidates"][0]
    assert candidate["disposition"] == "private"
    destination = rig.service.ai_candidates.accept_candidate(
        WORKSPACE_OWNER,
        candidate["candidate_id"],
        candidate["revision"],
        rig.project["revision"],
    )
    assert destination["project_id"] != rig.project["project_id"]
    assert any(
        item["asset_id"] == candidate["asset_id"]
        for item in destination["asset_refs"]
    )
    assert rig.service.projects._path(rig.project["project_id"]).read_bytes() == source_project_bytes
    accepted = rig.workflow.store.read(
        WORKSPACE_OWNER, rig.project["project_id"],
    )["candidates"][0]
    assert accepted["disposition"] == "accepted"


def test_upload_failure_never_submits(rig):
    task, _, _ = queued(rig, mode="separate_upload", operation="edit")
    session = OmniOfflineCallbacks(
        file_events=(file_event("PROCESSING"), file_event("FAILED", "remote_failed")),
        interaction_id="fixture_interaction",
    )
    finished = AIRunner(rig.workflow, session.callbacks()).run(WORKSPACE_OWNER, task["task_id"])
    assert finished["state"] == "upload_unknown"
    assert session.upload_calls == 1 and session.submit_calls == 0
    assert AIRunner(rig.workflow, session.callbacks()).run(WORKSPACE_OWNER, task["task_id"]) == finished
    assert session.submit_calls == 0


def test_submission_unknown_never_polls_or_retries(rig):
    task, _, _ = queued(rig, mode="separate_upload", operation="edit")
    session = OmniOfflineCallbacks(
        file_events=(file_event("ACTIVE"),),
        interaction_id="fixture_interaction",
        submit_status="unknown",
    )
    finished = AIRunner(rig.workflow, session.callbacks()).run(WORKSPACE_OWNER, task["task_id"])
    assert finished["state"] == "submission_unknown"
    assert session.submit_calls == 1 and session.poll_calls == 0
    assert AIRunner(rig.workflow, session.callbacks()).run(WORKSPACE_OWNER, task["task_id"]) == finished
    assert session.submit_calls == 1


def test_poll_failure_after_submit_is_unknown_and_has_no_candidate(rig):
    task, _, _ = queued(rig, mode="separate_upload", operation="edit")
    session = OmniOfflineCallbacks(
        file_events=(file_event("ACTIVE"),),
        interaction_id="fixture_interaction",
        poll_events=(interaction_event("failed", reason="remote_failed"),),
    )
    finished = AIRunner(rig.workflow, session.callbacks()).run(WORKSPACE_OWNER, task["task_id"])
    assert finished["state"] == "submission_unknown"
    assert session.submit_calls == 1 and session.poll_calls == 1
    assert rig.workflow.store.read(WORKSPACE_OWNER, rig.project["project_id"])["candidates"] == []


def test_poll_exhaustion_is_unknown_and_never_resubmits(rig):
    task, _, _ = queued(rig, mode="separate_upload", operation="edit")
    session = OmniOfflineCallbacks(
        file_events=(file_event("ACTIVE"),),
        interaction_id="fixture_interaction",
        poll_events=(),
    )
    finished = AIRunner(rig.workflow, session.callbacks()).run(
        WORKSPACE_OWNER, task["task_id"],
    )
    assert finished["state"] == "submission_unknown"
    assert session.submit_calls == 1 and session.poll_calls == 1
    assert AIRunner(rig.workflow, session.callbacks()).run(
        WORKSPACE_OWNER, task["task_id"],
    ) == finished
    assert session.submit_calls == 1


@pytest.mark.parametrize("mutation", ["oversized", "wrong_mime"])
def test_invalid_inline_candidate_is_unknown_and_not_published(rig, mutation):
    task, _, _ = queued(rig, mode="separate_upload", operation="edit")
    payload = inline_payload(b"too-large" if mutation == "oversized" else b"valid")
    if mutation == "wrong_mime":
        raw = json.loads(payload)
        raw["steps"][0]["content"][0]["mime_type"] = "video/webm"
        payload = json.dumps(raw, separators=(",", ":")).encode("utf-8")
    session = OmniOfflineCallbacks(
        file_events=(file_event("ACTIVE"),),
        interaction_id="fixture_interaction",
        poll_events=(interaction_event("completed", payload),),
        inline_limit=1 if mutation == "oversized" else None,
    )
    finished = AIRunner(rig.workflow, session.callbacks()).run(
        WORKSPACE_OWNER, task["task_id"],
    )
    assert finished["state"] == "submission_unknown"
    assert session.submit_calls == 1 and session.poll_calls == 1
    assert rig.workflow.store.read(WORKSPACE_OWNER, rig.project["project_id"])["candidates"] == []


def test_failure_marker_is_not_echoed_in_exception_or_logs(caplog):
    marker = "PRIVATE_OMNI_PROVIDER_MARKER"
    with caplog.at_level("DEBUG"):
        with pytest.raises(AIContractError) as caught:
            normalize_interaction_event(
                interaction_event("failed", reason=marker),
                expected_interaction_id="fixture_interaction",
            )
    assert marker not in str(caught.value) + caplog.text
