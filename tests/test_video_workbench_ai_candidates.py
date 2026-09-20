"""L4 candidate fixture/helpers; candidate service ports are implementation-owned."""

from copy import deepcopy
from pathlib import Path

from video_workbench.ai import records
from video_workbench.ai.runner import AIRunner, FixtureCallbacks, FixtureReceipt
from video_workbench.projects import schema
from test_video_workbench_ai_lifecycle import (
    OWNER, PROFILE_ID, UNDERSTAND_ID, FIXTURES, make_plan, plan_ref, rejected,
    rig, snapshot,
)


import pytest


@pytest.fixture
def candidate_rig(rig):
    """Real imported MP4/project rig shared by future candidate contract tests."""
    return rig


def edit_task(candidate_rig):
    """Create the queued edit task that L4 candidate tests will settle."""
    profile = candidate_rig.workflow.profiles[PROFILE_ID]
    transport = candidate_rig.workflow.transport_policies[PROFILE_ID]
    assert profile["operation"] == "video_edit"
    assert transport["profile_digest"] == records.make_value("profile", profile)["digest"]
    plan = make_plan(candidate_rig, "edit")
    consent = candidate_rig.workflow.grant_consent(
        OWNER, plan_ref(plan), ["upload", "submit"],
    )
    task = candidate_rig.workflow.submit(OWNER, consent["consent_id"])
    return task, plan, consent


def candidate_materialization(candidate_rig):
    state = snapshot(candidate_rig)
    assert len(state["materializations"]) == 1
    return state["materializations"][0]


def candidate_path(candidate_rig, materialization=None):
    materialization = materialization or candidate_materialization(candidate_rig)
    return candidate_rig.service.media.assets_root / materialization["asset_id"] / "original"


def source_path(candidate_rig):
    return candidate_rig.asset.storage_path


def project_path(candidate_rig, project_id=None):
    return candidate_rig.service.projects._path(
        project_id or candidate_rig.project["project_id"],
    )


def bytes_before_candidate_claim(candidate_rig):
    return {
        "source": source_path(candidate_rig).read_bytes(),
        "project": project_path(candidate_rig).read_bytes(),
        "snapshot": deepcopy(snapshot(candidate_rig)),
    }


def assert_source_and_private_state_unchanged(candidate_rig, before):
    assert source_path(candidate_rig).read_bytes() == before["source"]
    assert project_path(candidate_rig).read_bytes() == before["project"]
    current = snapshot(candidate_rig)
    # Candidate execution may add its own instruction/plan/task lineage, but
    # it must not rewrite prior review state or the source project.
    for key in ("instructions", "analyses", "edit_plans"):
        assert current[key][:len(before["snapshot"][key])] == before["snapshot"][key]


def copied_candidate_bytes(candidate_rig):
    """Use a copied synthetic MP4, never the managed source path itself."""
    return (FIXTURES / "cfr-h264.mp4").read_bytes()


def copied_candidate_path(tmp_path):
    path = Path(tmp_path) / "candidate-copy.mp4"
    path.write_bytes((FIXTURES / "cfr-h264.mp4").read_bytes())
    return path


def candidate_record(candidate_rig, candidate_id=None):
    candidates = snapshot(candidate_rig)["candidates"]
    if candidate_id is None:
        assert len(candidates) == 1
        return candidates[0]
    for item in candidates:
        if item["candidate_id"] == candidate_id:
            return item
    raise AssertionError(f"candidate not found: {candidate_id}")


def candidate_facts(candidate_rig, candidate_id=None):
    return candidate_record(candidate_rig, candidate_id)["facts"]


def assert_candidate_facts_are_private(facts):
    assert set(facts) == {
        "mime_type", "byte_length", "duration_us", "width", "height",
        "video_codec", "pixel_format", "fps", "time_base", "frame_count",
        "first_pts_us", "last_frame_end_us", "max_cadence_error_us", "audio",
    }


def assert_candidate_claim_is_not_anordinary_asset(candidate_rig, candidate):
    from video_workbench.media import MediaIngestError

    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.service.asset(OWNER, candidate["asset_id"])
    assert caught.value.code in {"not_found", "unsupported_capability", "conflict"}


def assert_candidate_ref_is_empty(project):
    assert project["candidate_refs"] == []


def run_candidate(candidate_rig, payload=None):
    task, plan, consent = edit_task(candidate_rig)
    payload = payload if payload is not None else copied_candidate_bytes(candidate_rig)
    finished = AIRunner(
        candidate_rig.workflow,
        FixtureCallbacks(submit=lambda *_: FixtureReceipt("complete", result=payload)),
    ).run(OWNER, task["task_id"])
    return finished, plan, consent


def test_edit_output_becomes_private_decoded_candidate(candidate_rig):
    finished, _, _ = run_candidate(candidate_rig)
    before = bytes_before_candidate_claim(candidate_rig)
    assert finished["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    assert candidate["disposition"] == "private"
    assert_candidate_facts_are_private(candidate["facts"])
    assert candidate["facts"]["frame_count"] == 60
    assert candidate["facts"]["first_pts_us"] == 0
    assert candidate["facts"]["last_frame_end_us"] == 2_000_000
    assert candidate["facts"]["max_cadence_error_us"] == 0
    assert_candidate_claim_is_not_anordinary_asset(candidate_rig, candidate)
    assert_source_and_private_state_unchanged(candidate_rig, before)
    assert candidate_rig.workflow.store.read(OWNER, candidate_rig.project["project_id"])["candidates"]
    assert not any(
        item["asset_id"] == candidate["asset_id"]
        for item in candidate_rig.service.list_assets(OWNER, kind="video", limit=50)["items"]
    )


def test_private_candidate_preview_discard_is_cas_and_idempotent(candidate_rig):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    preview = candidate_rig.service.ai_candidates.preview_candidate(OWNER, candidate["candidate_id"])
    assert preview["candidate_id"] == candidate["candidate_id"]
    discarded = candidate_rig.service.ai_candidates.discard_candidate(
        OWNER, candidate["candidate_id"], candidate["revision"],
    )
    assert discarded["disposition"] == "discarded"
    assert candidate_rig.service.ai_candidates.discard_candidate(
        OWNER, candidate["candidate_id"], discarded["revision"],
    )["disposition"] == "discarded"
    with pytest.raises(Exception):
        candidate_rig.service.ai_candidates.preview_candidate(OWNER, candidate["candidate_id"])


def test_accept_candidate_creates_populated_fork_and_exposes_only_after_acceptance(candidate_rig):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    destination = candidate_rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], candidate["revision"],
        candidate_rig.project["revision"],
    )
    assert destination["revision"] == 1
    assert destination["candidate_refs"] == []
    assert any(ref["asset_id"] == candidate["asset_id"] for ref in destination["asset_refs"])
    assert candidate_rig.service.asset(OWNER, candidate["asset_id"]).origin == "ai_candidate"
    listed = candidate_rig.service.list_assets(OWNER, kind="video", limit=50)
    assert any(item["asset_id"] == candidate["asset_id"] for item in listed["items"])
    accepted = candidate_record(candidate_rig)
    assert accepted["disposition"] == "accepted"
    replay = candidate_rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], accepted["revision"],
        candidate_rig.project["revision"],
    )
    assert replay["project_id"] == destination["project_id"]


def test_tampered_candidate_bytes_block_acceptance(candidate_rig):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    path = candidate_path(candidate_rig)
    original = path.read_bytes()
    path.write_bytes(original + b"tampered")
    with pytest.raises(Exception):
        candidate_rig.service.ai_candidates.accept_candidate(
            OWNER, candidate["candidate_id"], candidate["revision"],
            candidate_rig.project["revision"],
        )
    assert candidate_record(candidate_rig)["disposition"] == "private"


def test_source_project_mutation_blocks_candidate_acceptance(candidate_rig):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    project = candidate_rig.service.projects.read(OWNER, candidate_rig.project["project_id"])
    project["title"] = "Changed before acceptance"
    candidate_rig.service.projects.save(
        OWNER, project["project_id"], project["revision"], project,
    )
    with pytest.raises(Exception):
        candidate_rig.service.ai_candidates.accept_candidate(
            OWNER, candidate["candidate_id"], candidate["revision"],
            candidate_rig.project["revision"],
        )
    assert candidate_record(candidate_rig)["disposition"] == "private"


def _prepare_with_crash(candidate_rig, monkeypatch, mode="missing"):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    original = candidate_rig.service.projects._write_populated_fork
    original_settle = candidate_rig.service.ai_candidates._settle_acceptance

    def crash(owner, destination, assets):
        if mode == "exact":
            original(owner, destination, assets)
        elif mode == "conflict":
            altered = deepcopy(destination)
            altered["title"] = "conflicting destination"
            candidate_rig.service.projects._write(
                candidate_rig.service.projects._path(destination["project_id"]),
                schema.encode(altered),
            )
        raise RuntimeError("simulated write interruption")

    def settlement_crash(*_args, **_kwargs):
        raise RuntimeError("simulated settlement interruption")

    monkeypatch.setattr(candidate_rig.service.projects, "_write_populated_fork", crash)
    monkeypatch.setattr(candidate_rig.service.ai_candidates, "_settle_acceptance", settlement_crash)
    try:
        with pytest.raises(Exception):
            candidate_rig.service.ai_candidates.accept_candidate(
                OWNER, candidate["candidate_id"], candidate["revision"],
                candidate_rig.project["revision"],
            )
    finally:
        # Restore only the two injected seams; keep the fixture's clock and
        # validation guards active for the remainder of the test.
        monkeypatch.setattr(candidate_rig.service.projects, "_write_populated_fork", original)
        monkeypatch.setattr(candidate_rig.service.ai_candidates, "_settle_acceptance", original_settle)
    return candidate


def test_acceptance_recovery_missing_destination_is_retryable(candidate_rig, monkeypatch):
    candidate = _prepare_with_crash(candidate_rig, monkeypatch, "missing")
    state = snapshot(candidate_rig)
    assert state["acceptances"][0]["state"] == "prepared"
    candidate_rig.service.ai_candidates._recover_locked()
    recovered = snapshot(candidate_rig)
    assert recovered["acceptances"][0]["state"] == "interrupted"
    assert recovered["metadata_reservations"] == []
    assert candidate_record(candidate_rig)["disposition"] == "private"
    destination = candidate_rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], candidate["revision"],
        candidate_rig.project["revision"],
    )
    assert destination["revision"] == 1


def test_acceptance_recovery_exact_destination_completes(candidate_rig, monkeypatch):
    candidate = _prepare_with_crash(candidate_rig, monkeypatch, "exact")
    candidate_rig.service.ai_candidates._recover_locked()
    state = snapshot(candidate_rig)
    assert state["acceptances"][0]["state"] == "completed"
    assert candidate_record(candidate_rig)["disposition"] == "accepted"
    assert state["metadata_reservations"] == []


def test_acceptance_recovery_different_destination_is_conflict(candidate_rig, monkeypatch):
    candidate = _prepare_with_crash(candidate_rig, monkeypatch, "conflict")
    candidate_rig.service.ai_candidates._recover_locked()
    state = snapshot(candidate_rig)
    assert state["acceptances"][0]["state"] == "conflict"
    assert candidate_record(candidate_rig)["disposition"] == "private"
    assert state["metadata_reservations"] == []
    with pytest.raises(Exception):
        candidate_rig.service.ai_candidates.accept_candidate(
            OWNER, candidate["candidate_id"], candidate["revision"],
            candidate_rig.project["revision"],
        )


def test_acceptance_recovery_runs_during_new_service_startup(candidate_rig, monkeypatch):
    candidate = _prepare_with_crash(candidate_rig, monkeypatch, "exact")
    root = candidate_rig.service.media.root
    gallery = candidate_rig.service.gallery
    videos = candidate_rig.service.videos
    candidate_rig.service.close()
    from video_workbench.assets import AssetService

    restarted = AssetService(root, gallery, videos)
    try:
        restarted._ready(OWNER)
        state = restarted.ai.read(OWNER, candidate_rig.project["project_id"])
        assert state["acceptances"][0]["state"] == "completed"
        assert state["candidates"][0]["disposition"] == "accepted"
        destination = restarted.projects.read(
            OWNER, state["acceptances"][0]["destination_project_id"],
        )
        assert destination["revision"] == 1
    finally:
        restarted.close()


@pytest.mark.parametrize("payload", [b"not-an-mp4", b"\x00" * 32])
def test_invalid_output_fails_without_candidate(candidate_rig, payload):
    finished, _, _ = run_candidate(candidate_rig, payload)
    before = bytes_before_candidate_claim(candidate_rig)
    assert finished["state"] == "failed"
    state = snapshot(candidate_rig)
    assert state["candidates"] == []
    assert state["materializations"][0]["state"] in {"reserved", "quarantined", "released"}
    assert_source_and_private_state_unchanged(candidate_rig, before)


def test_decodable_policy_mismatch_is_comparable_but_not_accepted(candidate_rig):
    finished, _, _ = run_candidate(
        candidate_rig, (FIXTURES / "av-aac.mp4").read_bytes(),
    )
    assert finished["state"] == "failed"
    candidate = candidate_record(candidate_rig)
    assert candidate["disposition"] == "mismatch"
    assert candidate["facts"]["audio"] is not None
    with pytest.raises(Exception):
        candidate_rig.service.ai_candidates.accept_candidate(
            OWNER, candidate["candidate_id"], candidate["revision"],
            candidate_rig.project["revision"],
        )


__all__ = [
    "OWNER", "PROFILE_ID", "UNDERSTAND_ID", "candidate_rig", "edit_task",
    "candidate_materialization", "candidate_path", "source_path", "project_path",
    "bytes_before_candidate_claim", "assert_source_and_private_state_unchanged",
    "copied_candidate_bytes", "copied_candidate_path", "candidate_record",
    "candidate_facts", "assert_candidate_facts_are_private",
    "assert_candidate_claim_is_not_anordinary_asset", "assert_candidate_ref_is_empty",
]
