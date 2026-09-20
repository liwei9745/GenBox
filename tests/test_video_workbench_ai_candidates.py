"""L4 candidate fixture/helpers; candidate service ports are implementation-owned."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

from video_workbench.ai import records
from video_workbench.ai.runner import AIRunner, FixtureCallbacks, FixtureReceipt
from video_workbench.projects import schema
from test_video_workbench_ai_lifecycle import (
    OWNER, PROFILE_ID, UNDERSTAND_ID, FIXTURES, make_plan, plan_ref, rejected,
    rig, snapshot, save, ins_ref,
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
    instruction = save(candidate_rig)
    plan = candidate_rig.workflow.plan_edit(
        OWNER, ins_ref(instruction), PROFILE_ID, {}, candidate_rig.selection,
        candidate_rig.workflow.output_policies[PROFILE_ID]["audio_policy"],
    )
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


def test_repeated_queued_cancellation_releases_unused_media_capacity(candidate_rig):
    for _ in range(5):
        task, _, _ = edit_task(candidate_rig)
        finished = candidate_rig.workflow.cancel(OWNER, task["task_id"])
        assert finished["state"] == "cancelled"
        assert candidate_rig.workflow.cancel(OWNER, task["task_id"]) == finished
    state = snapshot(candidate_rig)
    assert len(state["materializations"]) == 5
    assert all(item["state"] == "released" and item["reserved_bytes"] == 0
               for item in state["materializations"])
    assert state["metadata_reservations"] == state["candidates"] == []


def test_queued_cancel_retains_capacity_for_unexpected_asset(candidate_rig):
    task, _, _ = edit_task(candidate_rig)
    material = candidate_materialization(candidate_rig)
    path = candidate_path(candidate_rig, material)
    path.parent.mkdir()
    path.write_bytes(b"unknown synthetic asset")
    candidate_rig.workflow.cancel(OWNER, task["task_id"])
    material = candidate_materialization(candidate_rig)
    assert material["state"] == "quarantined"
    assert material["reserved_bytes"] == records.MEDIA_RESERVATION
    assert path.read_bytes() == b"unknown synthetic asset"


@pytest.mark.parametrize("action", ["cancel", "recover"])
def test_queued_settlement_quarantines_unverifiable_paths(candidate_rig, monkeypatch, action):
    from video_workbench.media.ingest import _fail

    task, _, _ = edit_task(candidate_rig)
    target = candidate_path(candidate_rig).parent
    original = candidate_rig.service.media._assert_confined

    def fail_candidate_path(path, root):
        if path == target:
            raise _fail("internal", "storage")
        return original(path, root)

    monkeypatch.setattr(candidate_rig.service.media, "_assert_confined", fail_candidate_path)
    if action == "cancel":
        candidate_rig.workflow.cancel(OWNER, task["task_id"])
    else:
        candidate_rig.workflow.recover(OWNER)
    assert candidate_rig.workflow.get_task(OWNER, task["task_id"])["state"] == (
        "cancelled" if action == "cancel" else "interrupted"
    )
    assert candidate_materialization(candidate_rig)["state"] == "quarantined"
    assert candidate_materialization(candidate_rig)["reserved_bytes"] == records.MEDIA_RESERVATION


@pytest.mark.parametrize("limit", ["MAX_SNAPSHOT_BYTES", "MAX_ROOT_BYTES"])
def test_candidate_settlement_spends_reserved_capacity(candidate_rig, monkeypatch, limit):
    from video_workbench.media import MediaIngestError

    task, _, _ = edit_task(candidate_rig)

    def complete(*_):
        current = snapshot(candidate_rig)
        headroom = sum(item["reserved_bytes"] for item in current["metadata_reservations"])
        monkeypatch.setattr(records, limit, len(records.canonical(current)) + headroom)
        with pytest.raises(MediaIngestError):
            save(candidate_rig)
        return FixtureReceipt("complete", result=copied_candidate_bytes(candidate_rig))

    result = AIRunner(candidate_rig.workflow, FixtureCallbacks(submit=complete)).run(
        OWNER, task["task_id"],
    )
    assert result["state"] == "completed"
    assert candidate_record(candidate_rig)["disposition"] == "private"
    assert snapshot(candidate_rig)["metadata_reservations"] == []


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


@pytest.mark.parametrize("mutate", ["none", "source", "destination"])
def test_acceptance_exact_request_replay_survives_later_saves(candidate_rig, mutate):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    arguments = (
        OWNER, candidate["candidate_id"], candidate["revision"],
        candidate_rig.project["revision"],
    )
    destination = candidate_rig.service.ai_candidates.accept_candidate(*arguments)
    if mutate != "none":
        document = deepcopy(candidate_rig.project if mutate == "source" else destination)
        document["title"] = "A later ordinary save"
        saved = candidate_rig.service.projects.save(
            OWNER, document["project_id"], document["revision"], document,
        )
        if mutate == "destination":
            destination = saved
    replay = candidate_rig.service.ai_candidates.accept_candidate(*arguments)
    assert replay == destination
    assert len(snapshot(candidate_rig)["acceptances"]) == 1


def test_exact_destination_after_publish_error_remains_recoverable(candidate_rig, monkeypatch):
    from video_workbench.media import MediaIngestError
    from video_workbench.media.ingest import _fail

    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    original = candidate_rig.service.projects._write_populated_fork

    def write_then_fail(*args):
        original(*args)
        raise _fail("conflict", "publish")

    monkeypatch.setattr(candidate_rig.service.projects, "_write_populated_fork", write_then_fail)
    with pytest.raises(MediaIngestError):
        candidate_rig.service.ai_candidates.accept_candidate(
            OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
        )
    assert snapshot(candidate_rig)["acceptances"][0]["state"] == "prepared"
    candidate_rig.workflow.recover(OWNER)
    assert snapshot(candidate_rig)["acceptances"][0]["state"] == "completed"


def test_cancellation_during_decode_does_not_complete_candidate(candidate_rig, monkeypatch):
    original = candidate_rig.service.ai_candidates._details

    def decode_then_cancel(*args, **kwargs):
        facts = original(*args, **kwargs)
        task = snapshot(candidate_rig)["tasks"][0]
        candidate_rig.workflow.cancel(OWNER, task["task_id"])
        return facts

    monkeypatch.setattr(candidate_rig.service.ai_candidates, "_details", decode_then_cancel)
    result, _, _ = run_candidate(candidate_rig)
    assert result["state"] == "submission_unknown"
    assert result["cancel_requested"] is True
    assert snapshot(candidate_rig)["candidates"] == []


@pytest.mark.parametrize("tamper", ["bytes_and_hash", "width", "origin"])
def test_accepted_claim_does_not_trust_rewritten_manifest(candidate_rig, tamper):
    from video_workbench.media import MediaIngestError

    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    candidate_rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
    )
    path = candidate_path(candidate_rig)
    manifest = path.parent / "asset.json"
    content = json.loads(manifest.read_bytes())
    if tamper == "bytes_and_hash":
        payload = path.read_bytes() + b"replaced content"
        path.write_bytes(payload)
        content["content_sha256"] = hashlib.sha256(payload).hexdigest()
        content["byte_length"] = len(payload)
    elif tamper == "width":
        content["metadata"]["width"] = 320
    else:
        content["origin"] = "upload"
    manifest.write_text(json.dumps(content), encoding="ascii")
    with pytest.raises(MediaIngestError):
        candidate_rig.service.asset(OWNER, candidate["asset_id"])
    listed = candidate_rig.service.list_assets(OWNER, kind="video")
    assert candidate["asset_id"] not in {item["asset_id"] for item in listed["items"]}


@pytest.mark.parametrize("tamper", ["directory", "file", "unexpected_child", "none"])
def test_candidate_cleanup_preserves_unidentified_entries(candidate_rig, tamper):
    candidates = candidate_rig.service.ai_candidates
    directory = candidate_rig.service.media.staging_root / "owned-cleanup"
    directory.mkdir()
    path = directory / "original"
    path.write_bytes(b"owned synthetic stage")
    identities = {"directory": candidates._identity(directory), "original": candidates._identity(path)}
    if tamper == "directory":
        directory.rename(directory.with_name("retained-original-directory"))
        directory.mkdir()
        path.write_bytes(b"unowned replacement")
    elif tamper == "file":
        path.rename(directory.with_name("retained-original-file"))
        path.write_bytes(b"unowned replacement")
    elif tamper == "unexpected_child":
        (directory / "unknown").write_bytes(b"unowned child")
    assert candidates._cleanup_private_directory(directory, identities) is (tamper == "none")
    assert directory.exists() is (tamper != "none")


def test_accepted_candidate_cannot_be_discarded(candidate_rig):
    from video_workbench.media import MediaIngestError

    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    candidate_rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
    )
    with pytest.raises(MediaIngestError):
        candidate_rig.service.ai_candidates.discard_candidate(OWNER, candidate["candidate_id"], 2)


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


@pytest.mark.parametrize("prepared", [False, True])
@pytest.mark.parametrize("tamper", ["width", "identity"])
def test_candidate_claim_tamper_blocks_acceptance_and_recovery(candidate_rig, monkeypatch, prepared, tamper):
    from video_workbench.media import MediaIngestError

    if prepared:
        candidate = _prepare_with_crash(candidate_rig, monkeypatch, "exact")
    else:
        run_candidate(candidate_rig)
        candidate = candidate_record(candidate_rig)
    path = candidate_path(candidate_rig)
    if tamper == "width":
        manifest = path.parent / "asset.json"
        content = json.loads(manifest.read_bytes())
        content["metadata"]["width"] = 320
        manifest.write_text(json.dumps(content), encoding="ascii")
    else:
        preserved = path.with_name("retained-original")
        path.rename(preserved)
        path.write_bytes(preserved.read_bytes())
    if prepared:
        candidate_rig.workflow.recover(OWNER)
        assert snapshot(candidate_rig)["acceptances"][0]["state"] == "conflict"
    else:
        with pytest.raises(MediaIngestError):
            candidate_rig.service.ai_candidates.accept_candidate(
                OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
            )
        assert snapshot(candidate_rig)["acceptances"] == []
    assert candidate_record(candidate_rig)["disposition"] == "private"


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
