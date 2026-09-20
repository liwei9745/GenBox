"""Durable candidate issuance and conservative cleanup under injected faults."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from video_workbench.ai import records
from video_workbench.ai import lifecycle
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

    def reject(staged, *, ai_candidate=False):
        assert ai_candidate is True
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


def test_queued_cancel_keeps_reservation_for_unexpected_staging(candidate_rig):
    task, _, _ = edit_task(candidate_rig)
    directory = candidate_rig.service.media.staging_root / task["task_id"]
    directory.mkdir()
    unknown = directory / "unknown"
    unknown.write_bytes(b"unowned bytes")
    assert candidate_rig.workflow.cancel(OWNER, task["task_id"])["state"] == "cancelled"
    material = candidate_materialization(candidate_rig)
    assert material["state"] == "quarantined"
    assert material["reserved_bytes"] == records.MEDIA_RESERVATION
    assert unknown.read_bytes() == b"unowned bytes"


@pytest.mark.parametrize("root_name,prefix", [
    ("assets_root", "ai_"), ("staging_root", "task_"),
    ("staging_root", "ai_candidate_"),
])
def test_orphan_candidate_blocks_admission_without_consuming_consent(candidate_rig, root_name, prefix):
    task, _, _ = edit_task(candidate_rig)
    candidate_rig.workflow.cancel(OWNER, task["task_id"])
    directory = getattr(candidate_rig.service.media, root_name) / (prefix + "f" * 32)
    directory.mkdir()
    unknown = directory / "unknown"
    unknown.write_bytes(b"retained orphan")
    before = snapshot(candidate_rig)
    with pytest.raises(MediaIngestError) as caught:
        edit_task(candidate_rig)
    assert caught.value.code == "internal"
    after = snapshot(candidate_rig)
    for field in ("submits", "tasks", "materializations", "metadata_reservations"):
        assert before[field] == after[field]
    assert unknown.read_bytes() == b"retained orphan"


def test_capacity_counts_extra_published_and_staged_bytes_once(candidate_rig, monkeypatch):
    run_candidate(candidate_rig)
    material = candidate_materialization(candidate_rig)
    media = candidate_rig.service.media
    published = media.assets_root / material["asset_id"]
    stage = media.staging_root / material["task_id"]
    stage.mkdir()
    (stage / "leftover").write_bytes(b"x" * 20000)
    nested = published / "unknown"
    nested.mkdir()
    (nested / "extra").write_bytes(b"y" * 20000)
    workflow = candidate_rig.workflow
    physical = workflow._material_bytes(published) + workflow._material_bytes(stage)
    assert physical > material["byte_length"] + 16384
    monkeypatch.setattr(lifecycle.shutil, "disk_usage",
                        lambda _: SimpleNamespace(free=physical + records.MEDIA_RESERVATION))
    workflow._media_capacity(candidate_rig.project["project_id"])
    monkeypatch.setattr(lifecycle.shutil, "disk_usage",
                        lambda _: SimpleNamespace(free=physical + records.MEDIA_RESERVATION - 1))
    with pytest.raises(MediaIngestError) as caught:
        workflow._media_capacity(candidate_rig.project["project_id"])
    assert caught.value.code == "disk_space"
    assert (nested / "extra").read_bytes() == b"y" * 20000
    assert (stage / "leftover").exists()


@pytest.mark.parametrize("root_name", ["assets_root", "staging_root"])
def test_released_allocation_with_new_remnants_blocks_admission(candidate_rig, root_name):
    task, _, _ = edit_task(candidate_rig)
    candidate_rig.workflow.cancel(OWNER, task["task_id"])
    material = candidate_materialization(candidate_rig)
    name = material["asset_id"] if root_name == "assets_root" else task["task_id"]
    path = getattr(candidate_rig.service.media, root_name) / name
    path.mkdir()
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.workflow._media_capacity(candidate_rig.project["project_id"])
    assert caught.value.code == "internal"
    assert path.is_dir()
    assert candidate_materialization(candidate_rig) == material


@pytest.mark.parametrize("fault", ["hardlink", "unreadable", "symlink"])
def test_physical_accounting_fails_closed_for_unsafe_entries(candidate_rig, monkeypatch, fault):
    task, _, _ = edit_task(candidate_rig)
    directory = candidate_rig.service.media.staging_root / task["task_id"]
    directory.mkdir()
    original = directory / "original"
    original.write_bytes(b"retained")
    if fault == "hardlink":
        os.link(original, directory / "duplicate")
    elif fault == "symlink":
        # Inject the same reparse/link rejection used on Windows, without
        # requiring a privileged symlink creation in the test environment.
        confined = candidate_rig.service.media._assert_confined

        def reject_link(path, root):
            if path == original:
                raise _fail("internal", "storage")
            return confined(path, root)

        monkeypatch.setattr(candidate_rig.service.media, "_assert_confined", reject_link)
    else:
        iterdir = Path.iterdir

        def unreadable(path):
            if path == directory:
                raise PermissionError
            return iterdir(path)

        monkeypatch.setattr(Path, "iterdir", unreadable)
    # submit's service boundary sanitizes native filesystem failures.
    candidate_rig.workflow.cancel(OWNER, task["task_id"])
    with pytest.raises(MediaIngestError) as caught:
        edit_task(candidate_rig)
    assert caught.value.code == "internal"
    assert original.read_bytes() == b"retained"


def test_actual_excess_enforces_project_limit(candidate_rig, monkeypatch):
    task, _, _ = edit_task(candidate_rig)
    candidate_rig.workflow.cancel(OWNER, task["task_id"])
    # Keep a counted quarantine; emulate large measured sizes without writing
    # gigabytes of synthetic media. Native small-tree measurement is tested above.
    state = snapshot(candidate_rig)
    state["materializations"][0]["state"] = "quarantined"
    state["materializations"][0]["reserved_bytes"] = records.MEDIA_RESERVATION
    read = candidate_rig.workflow.store._read
    monkeypatch.setattr(candidate_rig.workflow.store, "_read",
                        lambda path, **kwargs: state if path.name == "state.json" else read(path, **kwargs))
    material = state["materializations"][0]
    monkeypatch.setattr(candidate_rig.workflow, "_material_bytes",
                        lambda path: 2 * 1024**3 if path.name == material["asset_id"] else 0)
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.workflow._media_capacity(candidate_rig.project["project_id"])
    assert caught.value.code == "disk_space"


@pytest.mark.parametrize("prefix", [".audio-", ".audio-frames-", ".frames-"])
def test_source_decoder_orphan_blocks_admission_without_deletion(candidate_rig, prefix):
    source = candidate_rig.asset.storage_path
    scratch = source.parent / (prefix + "orphan")
    scratch.write_bytes(b"retained decoder output")
    with pytest.raises(MediaIngestError) as caught:
        edit_task(candidate_rig)
    assert caught.value.code == "internal"
    assert snapshot(candidate_rig)["tasks"] == []
    assert scratch.read_bytes() == b"retained decoder output"


def test_physical_measurement_rejects_changed_entry(candidate_rig, monkeypatch):
    directory = candidate_rig.service.media.staging_root / "test-measurement"
    directory.mkdir()
    path = directory / "original"
    path.write_bytes(b"before")
    confined = candidate_rig.service.media._assert_confined
    checks = []

    def mutate_between_stats(candidate, root):
        confined(candidate, root)
        if candidate == path:
            checks.append(candidate)
            if len(checks) == 2:
                candidate.write_bytes(b"changed size")

    monkeypatch.setattr(candidate_rig.service.media, "_assert_confined", mutate_between_stats)
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.workflow._material_bytes(directory)
    assert caught.value.code == "internal"
    assert path.read_bytes() == b"changed size"


def test_physical_measurement_bounds_nested_unknown_directories(candidate_rig):
    directory = candidate_rig.service.media.staging_root / "test-measurement"
    directory.mkdir()
    child = directory
    for _ in range(33):
        child = child / "d"
        child.mkdir()
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.workflow._material_bytes(directory)
    assert caught.value.code == "internal"
    assert child.is_dir()


def test_root_capacity_aggregates_other_projects(candidate_rig, monkeypatch):
    workflow = candidate_rig.workflow
    root = workflow.store.root
    root.mkdir(exist_ok=True)
    # Pure accounting boundary: validated snapshot IO is substituted, not a
    # real multi-project acceptance claim. Real-store admission is covered above.
    states = {}
    for index in range(5):
        project_id = "prj_" + f"{index + 1:032x}"
        (root / project_id).mkdir()
        states[project_id] = {"materializations": [{
            "task_id": "task_" + f"{index + 1:032x}",
            "asset_id": "ai_" + f"{index + 1:032x}",
            "state": "quarantined", "reserved_bytes": records.MEDIA_RESERVATION,
            "byte_length": None,
        }]}
    monkeypatch.setattr(workflow.store, "_read",
                        lambda path, **kwargs: states[path.parent.name])
    measured = (8 * 1024**3 - records.MEDIA_RESERVATION) // 5
    monkeypatch.setattr(workflow, "_material_bytes",
                        lambda path: measured if path.name.startswith("ai_") else 0)
    monkeypatch.setattr(lifecycle.shutil, "disk_usage", lambda _: SimpleNamespace(free=20 * 1024**3))
    workflow._media_capacity(candidate_rig.project["project_id"])
    measured += 1
    with pytest.raises(MediaIngestError) as caught:
        workflow._media_capacity(candidate_rig.project["project_id"])
    assert caught.value.code == "disk_space"
