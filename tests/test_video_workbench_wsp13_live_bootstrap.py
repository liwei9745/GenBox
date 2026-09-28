"""WSP-13 offline tests for the controlled live-understanding bootstrap.

The bootstrap constructs an isolated controlled runtime from synthetic media.
Synthetic credentials and a fake HTTP client are supplied for the one call; no
real request is sent.
"""

import pytest

from video_workbench.ai import cost_gate as cg
from video_workbench.ai import credentials as cred
from video_workbench.ai import live_bootstrap as lb
from video_workbench.ai import understanding as u
from video_workbench.ai import validation as v
from video_workbench.ai.admission import controlled_profile
from video_workbench.media import MediaIngestError
from test_video_workbench_ai_lifecycle import FIXTURES
from test_video_workbench_wsp12_authorized_call import (
    KEY, CountingLoader, _Environ, authorization, boom_client, envelope_client,
)


REVIEWED_AT = "2026-09-28T00:00:00Z"


def fixture_bytes():
    return (FIXTURES / "cfr-h264.mp4").read_bytes()


def stage(root):
    return lb.stage_synthetic_task(
        root, media_bytes=fixture_bytes(),
        instruction={"user_instruction": "Describe the clip."},
    )


def run(runtime, *, loader, client, authorization_value=None, attempt_id):
    return lb.run_authorized_understanding(
        runtime, authorization_value or authorization(),
        credential_loader=loader, client_factory=client, attempt_id=attempt_id,
    )


def test_controlled_profile_matches_the_frozen_protocol():
    profile = lb.controlled_understanding_profile(
        reviewed_at=REVIEWED_AT, verified_scope="WSP-13 test.",
    )
    assert profile["profile_id"] == lb.controlled_profile_id()
    assert profile["profile_id"].startswith("cap_") and len(profile["profile_id"]) == 36
    assert profile["adapter_id"] == u.ADAPTER
    assert profile["model_id"] == u.MODEL
    assert profile["endpoint_revision"] == u.REVISION
    assert profile["evidence"]["source_refs"] == [u.PROTOCOL_REF]
    with lb.controlled_evidence_registry():
        validated = v.validate_profile(profile)
    assert controlled_profile(validated.as_dict())
    assert validated.operation == "video_understand"
    assert validated.output_rule.kinds == ("text",)


def test_evidence_registry_scope_is_restored():
    assert dict(v.EVIDENCE_REFS) == {}
    with lb.controlled_evidence_registry():
        assert v.EVIDENCE_REFS[u.PROTOCOL_REF] == "live_scoped"
    assert dict(v.EVIDENCE_REFS) == {}


def test_staging_requires_the_evidence_registry(tmp_path):
    with pytest.raises(MediaIngestError):
        stage(tmp_path)


def test_staged_task_is_controlled_and_queued(tmp_path):
    runtime = None
    try:
        with lb.controlled_evidence_registry():
            runtime = stage(tmp_path)
            assert runtime.workflow.controlled_analysis_root == (
                runtime.service.media.root.resolve(strict=True)
            )
            assert runtime.workflow.profiles[runtime.profile_id]["evidence"]["level"] == "live_scoped"
            task = runtime.workflow.get_task(runtime.owner, runtime.task_id)
            assert task["state"] == "queued" and task["post_boundary"] == "not_reached"
            analysis = runtime.workflow.store.read(
                runtime.owner, runtime.project_id,
            )["analyses"][0]
            assert analysis["binding"]["source"]["source_in_us"] == 0
            assert analysis["binding"]["source"]["source_out_us"] == 2_000_000
    finally:
        if runtime is not None:
            runtime.close()


def test_full_offline_call_completes_exactly_once(tmp_path):
    loader = CountingLoader(_Environ({cred.ENV_NAME: KEY}))
    runtime = None
    try:
        with lb.controlled_evidence_registry():
            runtime = stage(tmp_path)
            project_path = runtime.service.projects._path(runtime.project_id)
            before = project_path.read_bytes()
            result = run(
                runtime, loader=loader, client=envelope_client(),
                attempt_id="wsp13-call-1",
            )
        assert result["state"] == "completed"
        assert result["submit_calls"] == 1
        assert result["journal_claimed"] is True
        assert result["cleanup"] == "not_needed"
        assert loader.calls == 1
        assert KEY not in repr(result)
        assert project_path.read_bytes() == before
    finally:
        if runtime is not None:
            runtime.close()


def test_missing_approval_refuses_before_reading_the_key(tmp_path):
    loader = CountingLoader(_Environ({cred.ENV_NAME: KEY}))
    runtime = None
    try:
        with lb.controlled_evidence_registry():
            runtime = stage(tmp_path)
            with pytest.raises(cg.CostNotAuthorized, match="尚未单独批准"):
                run(
                    runtime, loader=loader, client=envelope_client(),
                    authorization_value=authorization(real_request_approved=False),
                    attempt_id="wsp13-call-2",
                )
    finally:
        if runtime is not None:
            runtime.close()
    assert loader.calls == 0


def test_missing_key_fails_closed_and_never_submits(tmp_path):
    loader = CountingLoader(_Environ({}))
    runtime = None
    try:
        with lb.controlled_evidence_registry():
            runtime = stage(tmp_path)
            with pytest.raises(cred.CredentialUnavailable):
                run(
                    runtime, loader=loader, client=envelope_client(),
                    attempt_id="wsp13-call-4",
                )
    finally:
        if runtime is not None:
            runtime.close()
    assert loader.calls == 1


def test_unknown_call_is_not_retried(tmp_path):
    loader = CountingLoader(_Environ({cred.ENV_NAME: KEY}))
    runtime = None
    try:
        with lb.controlled_evidence_registry():
            runtime = stage(tmp_path)
            project_path = runtime.service.projects._path(runtime.project_id)
            before = project_path.read_bytes()
            result = run(
                runtime, loader=loader, client=boom_client(), attempt_id="wsp13-call-3",
            )
            assert result["state"] in {"submission_unknown", "interrupted"}
            assert result["submit_calls"] == 1
            assert loader.calls == 1
            assert project_path.read_bytes() == before
    finally:
        if runtime is not None:
            runtime.close()
