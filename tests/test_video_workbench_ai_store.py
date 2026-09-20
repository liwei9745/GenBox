"""L1 companion snapshots against isolated, owner-bound temporary stores."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

from video_workbench.ai import records, store
from video_workbench.assets import AssetService, WORKSPACE_OWNER
from video_workbench.media import MediaIngestError
from test_video_workbench_ai_records import evidence, task_snapshot


OWNER = WORKSPACE_OWNER
OUTPUT = {"profile_id": "landscape_1080p_30", "canvas": {"width": 1920, "height": 1080},
          "fps": {"num": 30, "den": 1}, "fit_mode": "contain"}
NOW = "2026-09-20T00:00:00Z"


@pytest.fixture
def service(tmp_path):
    service = AssetService(tmp_path / "media", tmp_path / "gallery", tmp_path / "videos")
    yield service
    service.close()


@pytest.fixture
def project(service):
    return service.projects.create(OWNER, "Synthetic AI project", OUTPUT)


@pytest.fixture
def ai(service):
    return store.AIStore(service)


def path_for(service, project):
    return service.media.root / "ai" / project["project_id"] / "state.json"


def add_instruction(snapshot, *, identity="int_" + "2" * 32, revision=1, text="Green coat."):
    snapshot["instructions"].append({
        "record_version": 1, "instruction_id": identity, "revision": revision,
        "project_id": snapshot["project_id"], "clip_id": "fixture_clip", "preset_id": "free_edit",
        "user_instruction": text, "target_description": "",
        "target_origin": "manual", "changes": [], "preserve": [],
        "unresolved": ["target_description_required"], "accepted_analysis": None,
        "created_at": NOW,
    })
    return snapshot


def commit_first(ai, project):
    draft = add_instruction(ai.read(OWNER, project["project_id"]))
    return ai.commit(OWNER, project["project_id"], 0, draft)


def error_code(call, *args, **kwargs):
    with pytest.raises(MediaIngestError) as caught:
        call(*args, **kwargs)
    return caught.value.code


def test_missing_store_returns_empty_without_creating_snapshot(ai, service, project):
    source = service.projects._path(project["project_id"]).read_bytes()
    result = ai.read(OWNER, project["project_id"])
    assert result == records.empty_snapshot(project["project_id"])
    assert not path_for(service, project).exists()
    assert service.projects._path(project["project_id"]).read_bytes() == source


def test_missing_project_or_wrong_owner_never_creates_store(ai, service, project):
    assert error_code(ai.read, OWNER, "prj_" + "9" * 32) == "not_found"
    assert error_code(ai.read, "other-owner", project["project_id"]) == "forbidden"
    snapshot = records.empty_snapshot(project["project_id"])
    assert error_code(ai.commit, "other-owner", project["project_id"], 0, snapshot) == "forbidden"
    assert not (service.media.root / "ai").exists()


@pytest.mark.parametrize("bad", ["../outside", "prj_" + "A" * 32, None, True])
def test_project_path_is_not_caller_supplied(ai, service, bad):
    assert error_code(ai.read, OWNER, bad) == "invalid_request"
    assert not (service.media.root / "ai").exists()


def test_commit_detached_canonical_restart_and_original_project_unchanged(ai, service, project):
    original = service.projects._path(project["project_id"]).read_bytes()
    draft = add_instruction(ai.read(OWNER, project["project_id"]))
    before = deepcopy(draft)
    committed = ai.commit(OWNER, project["project_id"], 0, draft)
    assert draft == before
    assert committed["store_revision"] == 1
    assert records.decode(path_for(service, project).read_bytes()) == committed
    committed["instructions"][0]["user_instruction"] = "Changed caller copy"
    draft["instructions"].clear()
    actual = ai.read(OWNER, project["project_id"])
    assert actual["instructions"][0]["user_instruction"] == "Green coat."
    assert service.projects._path(project["project_id"]).read_bytes() == original
    service.close()
    reopened = AssetService(service.media.root, service.gallery, service.videos)
    try:
        assert store.AIStore(reopened).read(OWNER, project["project_id"]) == actual
        assert reopened.projects._path(project["project_id"]).read_bytes() == original
    finally:
        reopened.close()


@pytest.mark.parametrize("bad", [True, 1.0, -1, 2**53])
def test_expected_revision_is_strict_and_bounded(ai, service, project, bad):
    draft = ai.read(OWNER, project["project_id"])
    assert error_code(ai.commit, OWNER, project["project_id"], bad, draft) == "invalid_request"
    assert not path_for(service, project).exists()


def test_cas_checks_both_expected_revision_and_input_revision(ai, service, project):
    draft = ai.read(OWNER, project["project_id"])
    committed = commit_first(ai, project)
    original = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 0, draft) == "conflict"
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft) == "conflict"
    assert error_code(ai.commit, OWNER, project["project_id"], 0, committed) == "conflict"
    assert path_for(service, project).read_bytes() == original


def test_instruction_append_retains_history_and_forbids_rewrite_or_pruning(ai, service, project):
    first = commit_first(ai, project)
    second = ai.commit(OWNER, project["project_id"], 1,
                       add_instruction(deepcopy(first), revision=2, text="Blue coat."))
    assert [item["revision"] for item in second["instructions"]] == [1, 2]
    original = path_for(service, project).read_bytes()
    for mutate in ("delete", "rewrite"):
        draft = deepcopy(second)
        if mutate == "delete":
            draft["instructions"] = []
        else:
            draft["instructions"][0]["user_instruction"] = "Rewritten history"
        assert error_code(ai.commit, OWNER, project["project_id"], 2, draft) in {
            "conflict", "invalid_request",
        }
        assert path_for(service, project).read_bytes() == original


def test_value_history_cannot_be_silently_pruned(ai, service, project):
    draft = ai.read(OWNER, project["project_id"])
    draft["values"] = [records.make_value("compiled", "Synthetic visible instruction.")]
    committed = ai.commit(OWNER, project["project_id"], 0, draft)
    committed["values"] = []
    assert error_code(ai.commit, OWNER, project["project_id"], 1, committed) in {
        "conflict", "invalid_request",
    }
    assert len(ai.read(OWNER, project["project_id"])["values"]) == 1


def test_concurrent_commits_publish_exactly_one_revision(ai, service, project):
    draft = ai.read(OWNER, project["project_id"])
    barrier = threading.Barrier(2)

    def attempt(index):
        candidate = add_instruction(deepcopy(draft), identity="int_" + str(index) * 32)
        barrier.wait(timeout=5)
        try:
            return ai.commit(OWNER, project["project_id"], 0, candidate)
        except MediaIngestError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, [3, 4]))
    successes = [value for value in results if isinstance(value, dict)]
    failures = [value for value in results if isinstance(value, MediaIngestError)]
    assert len(successes) == len(failures) == 1
    assert failures[0].code == "conflict"
    assert successes[0]["store_revision"] == 1
    assert ai.read(OWNER, project["project_id"]) == successes[0]


def test_second_process_cannot_acquire_existing_media_root(ai, service, project):
    commit_first(ai, project)
    script = """
import sys
from pathlib import Path
from video_workbench.assets import AssetService, WORKSPACE_OWNER
from video_workbench.ai.store import AIStore
from video_workbench.media import MediaIngestError
service = AssetService(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
try:
    AIStore(service).read(WORKSPACE_OWNER, sys.argv[4])
except MediaIngestError as error:
    print(error.code, error.stage)
else:
    raise SystemExit("Second writer unexpectedly admitted")
finally:
    service.close()
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(service.media.root), str(service.gallery),
         str(service.videos), project["project_id"]],
        capture_output=True, text=True, timeout=15, check=True,
    )
    assert result.stdout.strip() == "conflict runtime"


@pytest.mark.parametrize("raw", [
    b"{broken", b'{"store_version":1,"store_version":1}', b"[]",
    b'{"version":2}', b"\xff", b'{"private":NaN}',
])
def test_corrupt_snapshot_blocks_read_and_commit_without_rebuild(ai, service, project, raw):
    draft = commit_first(ai, project)
    path = path_for(service, project)
    path.write_bytes(raw)
    assert error_code(ai.read, OWNER, project["project_id"]) in {"invalid_request", "internal"}
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft) in {"invalid_request", "internal"}
    assert path.read_bytes() == raw


def test_future_snapshot_version_is_not_rewritten(ai, service, project):
    draft = commit_first(ai, project)
    draft["store_version"] = 2
    raw = records.canonical(draft)
    path_for(service, project).write_bytes(raw)
    assert error_code(ai.read, OWNER, project["project_id"]) in {"invalid_request", "internal"}
    assert path_for(service, project).read_bytes() == raw


def test_hardlinked_snapshot_is_rejected_without_touching_alias(ai, service, project, tmp_path):
    committed = commit_first(ai, project)
    path = path_for(service, project)
    alias = tmp_path / "snapshot-alias.json"
    os.link(path, alias)
    before = alias.read_bytes()
    assert error_code(ai.read, OWNER, project["project_id"]) in {"conflict", "internal", "invalid_request"}
    assert error_code(ai.commit, OWNER, project["project_id"], 1, committed) in {
        "conflict", "internal", "invalid_request",
    }
    assert path.read_bytes() == alias.read_bytes() == before


def test_symlinked_snapshot_fails_closed(ai, service, project, tmp_path):
    committed = commit_first(ai, project)
    path = path_for(service, project)
    outside = tmp_path / "outside-state.json"
    path.rename(outside)
    try:
        path.symlink_to(outside)
    except OSError as error:
        outside.rename(path)
        pytest.skip(f"Host cannot create symlinks: {error.winerror if os.name == 'nt' else error.errno}")
    original = outside.read_bytes()
    assert error_code(ai.read, OWNER, project["project_id"]) in {"internal", "invalid_request", "conflict"}
    assert error_code(ai.commit, OWNER, project["project_id"], 1, committed) in {
        "internal", "invalid_request", "conflict",
    }
    assert outside.read_bytes() == original


@pytest.mark.parametrize("fault", ["fsync", "replace"])
def test_precommit_failure_preserves_prior_and_unknown_neighbors(ai, service, project, monkeypatch, fault):
    draft = commit_first(ai, project)
    path = path_for(service, project)
    before = path.read_bytes()
    unknown = path.parent / ".unowned-synthetic.tmp"
    unknown.write_bytes(b"Not owned by this transaction.")
    original = unknown.read_bytes()
    add_instruction(draft, revision=2, text="Blue coat.")

    def failed(*_):
        raise OSError("PRIVATE_FIXTURE_STORAGE_FAILURE")

    with monkeypatch.context() as patch:
        patch.setattr(store.os, fault, failed)
        with pytest.raises(MediaIngestError) as caught:
            ai.commit(OWNER, project["project_id"], 1, draft)
    assert caught.value.code == "disk_space"
    assert caught.value.retryable
    assert "PRIVATE" not in str(caught.value)
    assert path.read_bytes() == before
    assert unknown.read_bytes() == original
    assert sorted(entry.name for entry in path.parent.iterdir()) == [unknown.name, "state.json"]


def test_flush_precedes_replace_and_postcommit_failure_requires_reload(ai, service, project, monkeypatch):
    draft = commit_first(ai, project)
    add_instruction(draft, revision=2, text="Blue coat.")
    real_sync, real_replace = store.os.fsync, store.os.replace
    events = []

    def sync(fd):
        events.append("fsync")
        return real_sync(fd)

    def replace(source, destination):
        assert events and events[0] == "fsync"
        events.append("replace")
        return real_replace(source, destination)

    def directory_failure(root):
        raise OSError("PRIVATE_DIRECTORY_SYNC_FAILURE")

    with monkeypatch.context() as patch:
        patch.setattr(store.os, "fsync", sync)
        patch.setattr(store.os, "replace", replace)
        patch.setattr(ai, "_sync_directory", directory_failure)
        with pytest.raises(MediaIngestError) as caught:
            ai.commit(OWNER, project["project_id"], 1, draft)
    assert caught.value.code == "conflict"
    assert not caught.value.retryable
    assert events == ["fsync", "replace"]
    restored = ai.read(OWNER, project["project_id"])
    assert restored["store_revision"] == 2
    assert restored["instructions"][-1]["user_instruction"] == "Blue coat."
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft) == "conflict"


def test_read_holds_runtime_lock_through_write_publication(ai, service, project, monkeypatch):
    draft = commit_first(ai, project)
    entered, release = threading.Event(), threading.Event()
    real_write = ai._write

    def held(path, raw):
        entered.set()
        assert release.wait(5)
        return real_write(path, raw)

    monkeypatch.setattr(ai, "_write", held)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writing = pool.submit(ai.commit, OWNER, project["project_id"], 1, draft)
        assert entered.wait(5)
        reading = pool.submit(ai.read, OWNER, project["project_id"])
        try:
            assert not reading.done()
        finally:
            release.set()
        assert reading.result(timeout=5) == writing.result(timeout=5)


def lower_limit(monkeypatch, name, value):
    monkeypatch.setattr(records, name, value)
    if hasattr(store, name):
        monkeypatch.setattr(store, name, value)


def test_project_store_count_limit_allows_replacement_not_new_store(ai, service, project, monkeypatch):
    first = commit_first(ai, project)
    second = service.projects.create(OWNER, "Second project", OUTPUT)
    lower_limit(monkeypatch, "MAX_PROJECTS", 1)
    assert ai.commit(OWNER, project["project_id"], 1, first)["store_revision"] == 2
    assert error_code(ai.commit, OWNER, second["project_id"], 0,
                      records.empty_snapshot(second["project_id"])) in {"disk_space", "conflict"}
    assert not path_for(service, second).exists()


def test_root_bytes_uses_replacement_delta_and_never_erases_history(ai, service, project, monkeypatch):
    first = commit_first(ai, project)
    path = path_for(service, project)
    before = path.read_bytes()
    lower_limit(monkeypatch, "MAX_ROOT_BYTES", len(before))
    same = ai.commit(OWNER, project["project_id"], 1, first)
    assert same["store_revision"] == 2
    after = path.read_bytes()
    growing = add_instruction(deepcopy(same), revision=2, text="Another instruction.")
    assert error_code(ai.commit, OWNER, project["project_id"], 2, growing) in {"disk_space", "conflict"}
    assert path.read_bytes() == after


def test_other_malformed_store_is_counted_and_unreadable_accounting_fails_closed(
    ai, service, project, monkeypatch,
):
    first = commit_first(ai, project)
    other = service.projects.create(OWNER, "Other project", OUTPUT)
    other_path = path_for(service, other)
    other_path.parent.mkdir(parents=True)
    other_path.write_bytes(b"malformed synthetic snapshot" * 50)
    lower_limit(monkeypatch, "MAX_ROOT_BYTES", path_for(service, project).stat().st_size + 1)
    before = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 1, first) in {
        "disk_space", "conflict", "internal", "invalid_request",
    }
    assert path_for(service, project).read_bytes() == before
    assert other_path.read_bytes() == b"malformed synthetic snapshot" * 50


def queued_store(ai, project, *, operation="analysis", delivery="none"):
    draft = task_snapshot(project["project_id"], operation=operation, delivery=delivery)
    return ai.commit(OWNER, project["project_id"], 0, draft)


def interrupted_draft(previous):
    draft = deepcopy(previous)
    draft["tasks"][0].update(state="interrupted", revision=previous["tasks"][0]["revision"] + 1,
                             reason_code="internal", updated_at="2026-09-20T00:00:01Z")
    draft["metadata_reservations"] = []
    return draft


@pytest.mark.parametrize("settlement_id", [None, "task_" + "b" * 32])
def test_reservation_removal_requires_owning_settlement_id(
    ai, service, project, evidence, settlement_id,
):
    previous = queued_store(ai, project)
    before = path_for(service, project).read_bytes()
    draft = interrupted_draft(previous)
    assert records.validate_snapshot(draft, project["project_id"]) == draft
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft,
                      settlement_id=settlement_id) == "invalid_request"
    assert path_for(service, project).read_bytes() == before
    assert ai.read(OWNER, project["project_id"])["tasks"][0]["state"] == "queued"


def test_owning_settlement_atomically_releases_reservation_and_persists_terminal_task(
    ai, service, project, evidence,
):
    previous = queued_store(ai, project)
    task_id = previous["tasks"][0]["task_id"]
    draft = interrupted_draft(previous)
    settled = ai.commit(OWNER, project["project_id"], 1, draft, settlement_id=task_id)
    assert settled["store_revision"] == 2
    assert settled["tasks"][0]["revision"] == 2
    assert settled["tasks"][0]["state"] == "interrupted"
    assert settled["metadata_reservations"] == []
    assert settled["instructions"] == previous["instructions"]
    assert settled["submits"] == previous["submits"]
    assert ai.read(OWNER, project["project_id"]) == settled
    assert previous["metadata_reservations"][0]["reserved_bytes"] == 1024**2


@pytest.mark.parametrize("field,value", [
    ("reserved_bytes", 1024**2 - 1), ("reserved_bytes", 1), ("reserved_records", 15),
])
def test_active_reservation_cannot_shrink_without_durable_growth(
    ai, service, project, evidence, field, value,
):
    previous = queued_store(ai, project)
    draft = deepcopy(previous)
    draft["metadata_reservations"][0][field] = value
    before = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft) == "invalid_request"
    assert path_for(service, project).read_bytes() == before
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft,
                      settlement_id=previous["tasks"][0]["task_id"]) == "invalid_request"
    assert path_for(service, project).read_bytes() == before


def test_active_owner_spends_only_matching_durable_metadata_growth(
    ai, service, project, evidence,
):
    previous = queued_store(ai, project, operation="edit")
    draft = deepcopy(previous)
    draft["materializations"][0].update(
        state="staging", revision=2, stage_identity={"device": "1", "inode": "a"},
        original_identity={"device": "1", "inode": "b"},
        manifest_identity={"device": "1", "inode": "c"},
    )
    original_reserve = previous["metadata_reservations"][0]["reserved_bytes"]
    for _ in range(10):
        growth = len(records.canonical(draft)) - len(records.canonical(previous))
        remaining = original_reserve - growth
        if draft["metadata_reservations"][0]["reserved_bytes"] == remaining:
            break
        draft["metadata_reservations"][0]["reserved_bytes"] = remaining
    assert growth > 0
    assert original_reserve - draft["metadata_reservations"][0]["reserved_bytes"] == growth
    before = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft) == "invalid_request"
    assert path_for(service, project).read_bytes() == before
    committed = ai.commit(OWNER, project["project_id"], 1, draft,
                          settlement_id=previous["tasks"][0]["task_id"])
    assert committed["materializations"][0]["stage_identity"] == {"device": "1", "inode": "a"}
    assert committed["metadata_reservations"][0]["reserved_bytes"] == remaining
    assert committed["metadata_reservations"][0]["reserved_records"] == 16


def test_failed_settlement_commit_keeps_full_reservation_and_nonterminal_task(
    ai, service, project, evidence, monkeypatch,
):
    previous = queued_store(ai, project)
    before = path_for(service, project).read_bytes()

    def fail_replace(*_):
        raise OSError("Synthetic settlement publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(store.os, "replace", fail_replace)
        assert error_code(ai.commit, OWNER, project["project_id"], 1, interrupted_draft(previous),
                          settlement_id=previous["tasks"][0]["task_id"]) == "disk_space"
    assert path_for(service, project).read_bytes() == before
    assert ai.read(OWNER, project["project_id"]) == previous


def test_settlement_cannot_decrease_another_operations_reservation():
    own = "task_" + "7" * 32
    other = "acc_" + "8" * 32
    previous = records.empty_snapshot("prj_" + "1" * 32)
    previous["metadata_reservations"] = [
        {"operation_id": own, "reserved_bytes": 1024**2, "reserved_records": 16},
        {"operation_id": other, "reserved_bytes": 256 * 1024, "reserved_records": 4},
    ]
    draft = deepcopy(previous)
    draft["metadata_reservations"].pop(0)
    store.AIStore._reservations(previous, draft, own)
    draft["metadata_reservations"][0]["reserved_bytes"] -= 1
    assert error_code(store.AIStore._reservations, previous, draft, own) == "invalid_request"
    draft["metadata_reservations"].pop()
    assert error_code(store.AIStore._reservations, previous, draft, own) == "invalid_request"


@pytest.mark.parametrize("unrelated", ["instruction", "value", "plan", "consent"])
def test_settlement_cannot_spend_task_reserve_on_unrelated_history(
    ai, service, project, evidence, unrelated,
):
    previous = queued_store(ai, project)
    draft = interrupted_draft(previous)
    if unrelated == "instruction":
        add_instruction(draft, revision=2, text="Unrelated new revision.")
    elif unrelated == "value":
        draft["values"].append(records.make_value("compiled", "Unrelated new compiled value."))
    elif unrelated == "plan":
        plan = deepcopy(draft["analyses"][0])
        plan["analysis_id"] = "ana_" + "b" * 32
        draft["analyses"].append(plan)
    else:
        consent = deepcopy(draft["consents"][0])
        consent["consent_id"] = "con_" + "b" * 32
        draft["consents"].append(consent)
    assert records.validate_snapshot(draft, project["project_id"]) == draft
    before = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft,
                      settlement_id=previous["tasks"][0]["task_id"]) == "invalid_request"
    assert path_for(service, project).read_bytes() == before


def test_full_reserved_project_and_root_still_allow_terminal_settlement(
    ai, service, project, evidence, monkeypatch,
):
    previous = queued_store(ai, project)
    reserved = previous["metadata_reservations"][0]
    accounted_bytes = len(records.canonical(previous)) + reserved["reserved_bytes"]
    accounted_records = sum(len(previous[key]) for key in records.COLLECTIONS) + reserved["reserved_records"]
    lower_limit(monkeypatch, "MAX_SNAPSHOT_BYTES", accounted_bytes)
    lower_limit(monkeypatch, "MAX_ROOT_BYTES", accounted_bytes)
    lower_limit(monkeypatch, "MAX_RECORDS", accounted_records)
    unrelated = deepcopy(previous)
    unrelated["values"].append(records.make_value("compiled", "Cannot spend reserved capacity."))
    assert error_code(ai.commit, OWNER, project["project_id"], 1, unrelated) in {
        "invalid_request", "disk_space",
    }
    assert ai.read(OWNER, project["project_id"]) == previous
    settled = ai.commit(OWNER, project["project_id"], 1, interrupted_draft(previous),
                        settlement_id=previous["tasks"][0]["task_id"])
    assert settled["tasks"][0]["state"] == "interrupted"
    assert settled["metadata_reservations"] == []
    assert len(records.canonical(settled)) < accounted_bytes


def test_store_revision_nine_to_ten_counts_final_snapshot_at_full_quota(
    ai, service, project, evidence, monkeypatch,
):
    current = queued_store(ai, project, operation="analysis", delivery="none")
    task_id = current["tasks"][0]["task_id"]
    current["tasks"][0].update(
        state="submitted", revision=2, post_boundary="possible",
        updated_at="2026-09-20T00:00:01Z",
    )
    current = ai.commit(OWNER, project["project_id"], current["store_revision"], current)
    current["tasks"][0].update(
        state="polling", revision=3, post_boundary="confirmed",
        updated_at="2026-09-20T00:00:02Z",
    )
    current = ai.commit(OWNER, project["project_id"], current["store_revision"], current)
    while current["store_revision"] < 9:
        current["tasks"][0].update(
            state="polling", revision=current["tasks"][0]["revision"] + 1,
            updated_at=f"2026-09-20T00:00:{current['store_revision'] + 1:02d}Z",
        )
        current = ai.commit(OWNER, project["project_id"], current["store_revision"], current)
    assert current["store_revision"] == 9
    reserve = current["metadata_reservations"][0]
    quota = len(records.canonical(current)) + reserve["reserved_bytes"]
    lower_limit(monkeypatch, "MAX_ROOT_BYTES", quota)
    draft = deepcopy(current)
    draft["tasks"][0].update(
        revision=draft["tasks"][0]["revision"] + 1,
        updated_at="2026-09-20T00:00:10Z",
    )
    before = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 9, draft) == "disk_space"
    assert path_for(service, project).read_bytes() == before
    assert ai.read(OWNER, project["project_id"])["store_revision"] == 9


@pytest.mark.parametrize("mutation", ["reason", "cancel", "restart"])
def test_terminal_task_cannot_be_modified_after_settlement(
    ai, service, project, evidence, mutation,
):
    previous = queued_store(ai, project)
    settled = ai.commit(OWNER, project["project_id"], 1, interrupted_draft(previous),
                        settlement_id=previous["tasks"][0]["task_id"])
    draft = deepcopy(settled)
    draft["tasks"][0]["revision"] += 1
    if mutation == "reason":
        draft["tasks"][0]["reason_code"] = "conflict"
    elif mutation == "cancel":
        draft["tasks"][0]["cancel_requested"] = True
    else:
        draft["tasks"][0].update(state="queued", reason_code=None)
        draft["metadata_reservations"] = deepcopy(previous["metadata_reservations"])
    assert records.validate_snapshot(draft, project["project_id"]) == draft
    before = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 2, draft) == "invalid_request"
    assert path_for(service, project).read_bytes() == before


def test_task_cannot_skip_queued_to_completed_even_with_consistent_result_graph(
    ai, service, project, evidence,
):
    previous = queued_store(ai, project)
    draft = deepcopy(previous)
    plan = draft["submits"][0]["plan"]
    draft["tasks"][0].update(
        state="completed", revision=2, post_boundary="confirmed",
        result_ref={"kind": "analysis", "id": plan["plan_id"], "revision": 1},
        updated_at="2026-09-20T00:00:01Z",
    )
    draft["metadata_reservations"] = []
    draft["results"] = [{
        "record_version": 1, "analysis_id": plan["plan_id"], "result_revision": 1,
        "plan": deepcopy(plan), "task_id": previous["tasks"][0]["task_id"],
        "target_description": "A green coat.", "ambiguity": "none",
        "changes": [], "preserve": [], "unresolved": [],
        "created_at": "2026-09-20T00:00:01Z", "expires_at": "2026-09-21T00:00:01Z",
    }]
    assert records.validate_snapshot(draft, project["project_id"]) == draft
    before = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 1, draft,
                      settlement_id=previous["tasks"][0]["task_id"]) == "invalid_request"
    assert path_for(service, project).read_bytes() == before


@pytest.mark.parametrize("field", ["stage_identity", "original_identity", "manifest_identity"])
@pytest.mark.parametrize("replacement", [None, {"device": "1", "inode": "e"}])
def test_issued_materialization_identity_is_immutable(
    ai, service, project, evidence, field, replacement,
):
    previous = queued_store(ai, project, operation="edit")
    draft = deepcopy(previous)
    draft["materializations"][0].update(
        state="staging", revision=2, stage_identity={"device": "1", "inode": "a"},
        original_identity={"device": "1", "inode": "b"},
        manifest_identity={"device": "1", "inode": "c"},
    )
    staged = ai.commit(OWNER, project["project_id"], 1, draft)
    altered = deepcopy(staged)
    altered["materializations"][0]["revision"] += 1
    altered["materializations"][0][field] = replacement
    assert records.validate_snapshot(altered, project["project_id"]) == altered
    before = path_for(service, project).read_bytes()
    assert error_code(ai.commit, OWNER, project["project_id"], 2, altered) == "invalid_request"
    assert path_for(service, project).read_bytes() == before
