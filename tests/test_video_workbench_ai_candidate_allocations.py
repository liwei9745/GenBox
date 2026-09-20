"""Durable candidate issuance and conservative cleanup under injected faults."""

import pytest

from video_workbench.ai import records
from video_workbench.ai.runner import AIRunner, FixtureCallbacks, FixtureReceipt
from video_workbench.assets import AssetService
from video_workbench.media import MediaIngestError
from video_workbench.media.ingest import _fail
from test_video_workbench_ai_lifecycle import rig, OWNER, snapshot
from test_video_workbench_ai_candidates import (
    candidate_rig, edit_task, run_candidate, copied_candidate_bytes,
    candidate_materialization,
)


@pytest.mark.parametrize("field", ["stage_identity", "original_identity", "manifest_identity"])
@pytest.mark.parametrize("committed", [False, True])
def test_identity_commit_precedes_writes_and_uncertainty_stops_progress(
    candidate_rig, monkeypatch, field, committed,
):
    service = candidate_rig.service.ai_candidates
    original = service._record_material
    observed = []

    def fail_boundary(owner, task_id, **changes):
        if field not in changes:
            return original(owner, task_id, **changes)
        directory = service._stage_directory(task_id)
        if field == "stage_identity":
            assert list(directory.iterdir()) == []
        else:
            path = directory / ("original" if field == "original_identity" else "asset.json")
            assert path.stat().st_size == 0
        observed.append(directory)
        if committed:
            original(owner, task_id, **changes)
        raise _fail("disk_space", "publish")

    monkeypatch.setattr(service, "_record_material", fail_boundary)
    result, _, _ = run_candidate(candidate_rig)
    assert result["state"] == "failed" and result["result_ref"] is None
    material = candidate_materialization(candidate_rig)
    assert len(observed) == 1
    assert material["state"] == ("released" if committed else "quarantined")
    assert material["reserved_bytes"] == (0 if committed else records.MEDIA_RESERVATION)
    assert observed[0].exists() is not committed
    assert not (candidate_rig.service.media.assets_root / material["asset_id"]).exists()
    assert snapshot(candidate_rig)["candidates"] == []


def test_repeated_failed_decode_releases_only_verified_cleanup(candidate_rig):
    for _ in range(5):
        result, _, _ = run_candidate(candidate_rig, b"invalid synthetic video")
        assert result["state"] == "failed"
    state = snapshot(candidate_rig)
    assert len(state["materializations"]) == 5
    assert all(item["state"] == "released" and item["reserved_bytes"] == 0
               for item in state["materializations"])
    assert state["candidates"] == state["metadata_reservations"] == []
    assert not list(candidate_rig.service.media.staging_root.glob("task_*"))


def test_uncertain_final_commit_reports_conflict_without_replaying_or_deleting(candidate_rig, monkeypatch):
    task, _, _ = edit_task(candidate_rig)
    commit = candidate_rig.workflow._commit
    calls = []

    def uncertain_commit(state, **kwargs):
        result = commit(state, **kwargs)
        if state["tasks"][0]["state"] == "completed":
            raise _fail("conflict", "publish")
        return result

    def submit(*_):
        calls.append("submit")
        return FixtureReceipt("complete", result=copied_candidate_bytes(candidate_rig))

    monkeypatch.setattr(candidate_rig.workflow, "_commit", uncertain_commit)
    runner = AIRunner(candidate_rig.workflow, FixtureCallbacks(submit=submit))
    with pytest.raises(MediaIngestError) as caught:
        runner.run(OWNER, task["task_id"])
    assert caught.value.code == "conflict"
    assert caught.value.retryable is False
    state = snapshot(candidate_rig)
    assert state["tasks"][0]["state"] == "completed"
    material = state["materializations"][0]
    path = candidate_rig.service.media.assets_root / material["asset_id"] / "original"
    assert path.read_bytes() == copied_candidate_bytes(candidate_rig)
    candidate_rig.workflow.recover(OWNER)
    assert runner.run(OWNER, task["task_id"])["state"] == "completed"
    assert calls == ["submit"]


@pytest.mark.parametrize("tamper", ["directory", "original", "unknown"])
def test_failed_decode_preserves_substituted_or_unknown_staging(candidate_rig, monkeypatch, tamper):
    preserved = []

    def reject(staged):
        directory = staged.path.parent
        if tamper == "directory":
            directory.rename(directory.with_name("retained-issued-directory"))
            directory.mkdir()
            staged.path.write_bytes(b"unowned replacement")
            preserved.append(staged.path)
        elif tamper == "original":
            staged.path.rename(directory.with_name("retained-issued-original"))
            staged.path.write_bytes(b"unowned replacement")
            preserved.append(staged.path)
        else:
            path = directory / "unknown"
            path.write_bytes(b"unowned replacement")
            preserved.append(path)
        raise _fail("invalid_result", "probe")

    monkeypatch.setattr(candidate_rig.service.media, "probe", reject)
    result, _, _ = run_candidate(candidate_rig)
    assert result["state"] == "failed"
    material = candidate_materialization(candidate_rig)
    assert material["state"] == "quarantined"
    assert material["reserved_bytes"] == records.MEDIA_RESERVATION
    assert preserved[0].read_bytes() == b"unowned replacement"


class SimulatedCrash(BaseException):
    pass


@pytest.mark.parametrize("boundary", [
    "stage_identity", "original_identity", "manifest_identity", "published",
])
def test_restart_retains_interrupted_material_without_fabricating_candidate(
    candidate_rig, monkeypatch, boundary,
):
    service = candidate_rig.service
    candidates = service.ai_candidates
    record = candidates._record_material
    publish = candidates._publish_private

    def crash_after_record(owner, task_id, **changes):
        result = record(owner, task_id, **changes)
        if boundary in changes:
            raise SimulatedCrash
        return result

    def crash_after_publish(*args):
        publish(*args)
        raise SimulatedCrash

    monkeypatch.setattr(candidates, "_record_material", crash_after_record)
    monkeypatch.setattr(candidates, "_publish_private", crash_after_publish)
    task, _, _ = edit_task(candidate_rig)
    callbacks = []

    def submit(*_):
        callbacks.append("submit")
        return FixtureReceipt("complete", result=copied_candidate_bytes(candidate_rig))

    with pytest.raises(SimulatedCrash):
        AIRunner(candidate_rig.workflow, FixtureCallbacks(submit=submit)).run(OWNER, task["task_id"])
    material = candidate_materialization(candidate_rig)
    directory = (
        service.media.assets_root / material["asset_id"] if boundary == "published"
        else candidates._stage_directory(task["task_id"])
    )
    identity = candidates._identity(directory)
    root, gallery, videos = service.media.root, service.gallery, service.videos
    service.close()
    restarted = AssetService(root, gallery, videos)
    try:
        restarted._ready(OWNER)
        state = restarted.ai.read(OWNER, candidate_rig.project["project_id"])
        assert state["tasks"][0]["state"] == "submission_unknown"
        assert state["candidates"] == []
        assert state["materializations"][0]["state"] == "quarantined"
        assert state["materializations"][0]["reserved_bytes"] == records.MEDIA_RESERVATION
        assert candidates._identity(directory) == identity
        runner = AIRunner(restarted.ai_workflow, FixtureCallbacks(submit=submit))
        assert runner.run(OWNER, task["task_id"])["state"] == "submission_unknown"
        assert callbacks == ["submit"]
    finally:
        restarted.close()
