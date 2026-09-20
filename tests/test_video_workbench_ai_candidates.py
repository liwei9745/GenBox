"""L4 candidate fixture/helpers; candidate service ports are implementation-owned."""

from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import time

from video_workbench.ai import records
from video_workbench.ai.runner import AIRunner, FixtureCallbacks, FixtureReceipt
from video_workbench.media import MediaIngestError
from video_workbench.media.ingest import _fail, run_media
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


@pytest.fixture
def one_second_candidate(candidate_rig, tmp_path):
    path = tmp_path / "one-second-edit.mp4"
    result = run_media([
        candidate_rig.service.media.ffmpeg, "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=green:s=640x360:r=30:d=1",
        "-an", "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", str(path),
    ], cwd=tmp_path, timeout=10)
    assert result.returncode == 0
    return path.read_bytes()


def _select_project(test_rig, document, start, end):
    project = test_rig.service.projects.save(
        OWNER, document["project_id"], document["revision"], document,
    )
    test_rig.project = project
    test_rig.selection.update(
        project_id=project["project_id"], expected_project_revision=project["revision"],
    )
    test_rig.selection["source"].update(source_in_us=start, source_out_us=end)
    test_rig.workflow.output_policies[PROFILE_ID]["expected_duration_us"] = end - start
    return project


@pytest.mark.parametrize("schema_version", [1, 2])
@pytest.mark.parametrize("start,end", [(0, 1_000_000), (500_000, 1_500_000), (1_000_000, 2_000_000)])
def test_partial_adoption_preserves_populated_project(
    candidate_rig, one_second_candidate, schema_version, start, end,
):
    service = candidate_rig.service
    source_clip = deepcopy(candidate_rig.project["tracks"][0]["clips"][0])
    document = service.projects.create(
        OWNER, "Populated source", candidate_rig.project["output_profile"],
        schema_version=schema_version,
    )
    document["asset_refs"] = deepcopy(candidate_rig.project["asset_refs"])
    if schema_version == 2:
        source_clip["audio"] = None
        imported = service.import_files(
            OWNER, "retained_audio", [("audio.wav", (FIXTURES / "audio-pcm.wav").read_bytes())],
        )
        assert imported["job"]["state"] == "succeeded"
        audio = service.asset(OWNER, imported["files"][0]["asset_id"])
        document["asset_refs"].append({
            "asset_id": audio.asset_id, "kind": "audio", "digest": "sha256:" + audio.content_sha256,
        })
        document["tracks"][1]["clips"] = [{
            "clip_id": "retained_audio", "asset_id": audio.asset_id, "source_in_us": 0,
            "source_out_us": 1_000_000, "duration_us": 1_000_000,
            "timeline_start_us": 750_000, "playback_rate": {"num": 1, "den": 1},
            "audio": {"muted": True, "gain_milli": 750},
        }]
    prefix = {**deepcopy(source_clip), "clip_id": "before", "source_out_us": 1_000_000,
              "duration_us": 1_000_000}
    selected = {**deepcopy(source_clip), "timeline_start_us": 1_000_000}
    suffix = {**deepcopy(prefix), "clip_id": "after", "timeline_start_us": 3_000_000}
    document["tracks"][0]["clips"] = [prefix, selected, suffix]
    project = _select_project(candidate_rig, document, start, end)
    source_bytes = project_path(candidate_rig).read_bytes()
    originals = {
        ref["asset_id"]: service.asset(OWNER, ref["asset_id"]).storage_path.read_bytes()
        for ref in project["asset_refs"]
    }
    result, _, _ = run_candidate(candidate_rig, one_second_candidate)
    assert result["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    destination = service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, project["revision"],
    )
    assert destination["project_id"] != project["project_id"]
    assert destination["revision"] == 1 and destination["candidate_refs"] == []
    assert destination["title"] == project["title"]
    assert destination["schema_version"] == schema_version
    assert destination["output_profile"] == project["output_profile"]
    assert destination["asset_refs"][:-1] == project["asset_refs"]
    assert destination["tracks"][1] == project["tracks"][1]
    clips = destination["tracks"][0]["clips"]
    assert clips[0] == prefix and clips[-1] == suffix
    middle = clips[1:-1]
    expected_ranges = (
        ([(candidate_rig.asset.asset_id, 0, start)] if start else [])
        + [(candidate["asset_id"], 0, 1_000_000)]
        + ([(candidate_rig.asset.asset_id, end, 2_000_000)] if end < 2_000_000 else [])
    )
    assert [(clip["asset_id"], clip["source_in_us"], clip["source_out_us"])
            for clip in middle] == expected_ranges
    assert middle[0]["clip_id"] == selected["clip_id"]
    ids = [clip["clip_id"] for clip in clips]
    assert len(ids) == len(set(ids))
    assert all(clip["clip_id"] not in {prefix["clip_id"], selected["clip_id"], suffix["clip_id"]}
               for clip in middle[1:])
    cursor = 0
    for clip in clips:
        assert clip["timeline_start_us"] == cursor
        assert clip["playback_rate"] == {"num": 1, "den": 1}
        if schema_version == 2:
            assert clip["audio"] is None
        cursor += clip["duration_us"]
    assert cursor == 4_000_000
    assert project_path(candidate_rig).read_bytes() == source_bytes
    for asset_id, raw in originals.items():
        assert service.asset(OWNER, asset_id).storage_path.read_bytes() == raw


@pytest.mark.parametrize("original_count,accepted", [(18, True), (19, False), (20, False)])
def test_partial_adoption_enforces_final_clip_limit(
    candidate_rig, one_second_candidate, original_count, accepted,
):
    document = deepcopy(candidate_rig.project)
    selected = document["tracks"][0]["clips"][0]
    document["tracks"][0]["clips"] = [
        {**deepcopy(selected), "clip_id": selected["clip_id"] if index == 0 else f"other_{index}",
         "timeline_start_us": index * 2_000_000}
        for index in range(original_count)
    ]
    project = _select_project(candidate_rig, document, 500_000, 1_500_000)
    run_candidate(candidate_rig, one_second_candidate)
    candidate = candidate_record(candidate_rig)
    before = project_path(candidate_rig).read_bytes()
    files = set(candidate_rig.service.projects.root.iterdir())
    accept = candidate_rig.service.ai_candidates.accept_candidate
    arguments = (OWNER, candidate["candidate_id"], 1, project["revision"])
    if accepted:
        destination = accept(*arguments)
        assert len(destination["tracks"][0]["clips"]) == 20
        assert sum(clip["duration_us"] for clip in destination["tracks"][0]["clips"]) == 36_000_000
    else:
        with pytest.raises(MediaIngestError) as caught:
            accept(*arguments)
        assert caught.value.code == "conflict"
        assert snapshot(candidate_rig)["acceptances"] == []
        assert set(candidate_rig.service.projects.root.iterdir()) == files
    assert project_path(candidate_rig).read_bytes() == before


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_adoption_checks_unrelated_unselected_assets(candidate_rig, damage):
    service = candidate_rig.service
    imported = service.import_files(
        OWNER, "unrelated_asset", [("still.png", (FIXTURES / "still.png").read_bytes())],
    )
    assert imported["job"]["state"] == "succeeded"
    asset = service.asset(OWNER, imported["files"][0]["asset_id"])
    document = deepcopy(candidate_rig.project)
    document["asset_refs"].append({
        "asset_id": asset.asset_id, "kind": asset.kind, "digest": "sha256:" + asset.content_sha256,
    })
    _select_project(candidate_rig, document, 0, 2_000_000)
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    before = project_path(candidate_rig).read_bytes()
    if damage == "missing":
        asset.storage_path.unlink()
    else:
        asset.storage_path.write_bytes(b"changed synthetic unrelated asset")
    with pytest.raises(MediaIngestError):
        service.ai_candidates.accept_candidate(
            OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
        )
    assert snapshot(candidate_rig)["acceptances"] == []
    assert candidate_record(candidate_rig)["disposition"] == "private"
    assert project_path(candidate_rig).read_bytes() == before


@pytest.mark.parametrize("operation", ["preview", "accept", "discard"])
def test_candidate_operations_reject_wrong_owner_without_mutation(candidate_rig, operation):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    before = snapshot(candidate_rig)
    candidates = candidate_rig.service.ai_candidates
    args = ("other-owner", candidate["candidate_id"])
    method = candidates.preview_candidate
    if operation == "accept":
        method = candidates.accept_candidate
        args += (1, candidate_rig.project["revision"])
    elif operation == "discard":
        method = candidates.discard_candidate
        args += (1,)
    with pytest.raises(MediaIngestError) as caught:
        method(*args)
    assert caught.value.code == "forbidden"
    assert snapshot(candidate_rig) == before


def test_private_candidate_cannot_enter_ordinary_save_or_export(candidate_rig):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    service = candidate_rig.service
    draft = deepcopy(candidate_rig.project)
    draft["asset_refs"].append({
        "asset_id": candidate["asset_id"], "kind": "video", "digest": candidate["digest"],
    })
    draft["tracks"][0]["clips"][0]["asset_id"] = candidate["asset_id"]
    before = project_path(candidate_rig).read_bytes()
    with pytest.raises(MediaIngestError):
        service.projects.save(OWNER, draft["project_id"], draft["revision"], draft)
    # Simulate an on-disk bypass of the public save validation. Export must
    # independently resolve claims instead of trusting the project document.
    project_path(candidate_rig).write_bytes(schema.encode(draft))
    try:
        with pytest.raises(MediaIngestError):
            service.exports.plan(OWNER, draft["project_id"], draft["revision"])
        assert not service.exports.plans_root.exists() or not list(service.exports.plans_root.iterdir())
    finally:
        project_path(candidate_rig).write_bytes(before)
    assert candidate_record(candidate_rig)["disposition"] == "private"


def test_accepted_candidate_reuses_existing_save_and_export(candidate_rig, one_second_candidate):
    _select_project(candidate_rig, deepcopy(candidate_rig.project), 500_000, 1_500_000)
    source_project_bytes = project_path(candidate_rig).read_bytes()
    run_candidate(candidate_rig, one_second_candidate)
    candidate = candidate_record(candidate_rig)
    service = candidate_rig.service
    destination = service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"],
    )
    destination["title"] = "Accepted candidate ordinary save"
    saved = service.projects.save(
        OWNER, destination["project_id"], destination["revision"], destination,
    )
    plan = service.exports.plan(OWNER, saved["project_id"], saved["revision"])
    submitted = service.exports.submit(OWNER, plan["plan_id"], "candidate-adoption-export")
    job_id = submitted["job"]["job_id"]
    deadline = time.monotonic() + 45
    while True:
        result = service.exports.get(OWNER, job_id)
        if result["job"]["state"] in {"succeeded", "failed", "cancelled", "interrupted"}:
            break
        assert time.monotonic() < deadline, "local synthetic export did not settle"
        time.sleep(.05)
    assert result["job"]["state"] == "succeeded", result
    exported = service.asset(OWNER, result["job"]["asset_ids"][0])
    assert exported.origin == "derived"
    assert exported.metadata.duration_us == 2_000_000
    assert candidate_path(candidate_rig).read_bytes() == one_second_candidate
    assert source_path(candidate_rig).read_bytes() == copied_candidate_bytes(candidate_rig)
    assert project_path(candidate_rig).read_bytes() == source_project_bytes
    # Decode every frame at a small fixed size. This verifies the actual output
    # pixels and splice boundaries, not just project refs or container duration.
    decoded = []
    frame_size = 16 * 9 * 3
    for path in (source_path(candidate_rig), exported.storage_path):
        pixels = io.BytesIO()
        result = run_media([
            service.media.ffmpeg, "-hide_banner", "-v", "error", "-nostdin",
            "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn",
            "-vf", "scale=16:9:flags=area", "-pix_fmt", "rgb24", "-threads", "1",
            "-f", "rawvideo", "pipe:1",
        ], cwd=path.parent, timeout=15, kind="decode",
            stdout_sink=pixels, stdout_limit=frame_size * 61)
        assert result.returncode == 0
        raw = pixels.getvalue()
        assert len(raw) == frame_size * 60
        decoded.append([raw[index:index + frame_size] for index in range(0, len(raw), frame_size)])
    source_frames, output_frames = decoded
    green = bytes((0, 128, 0)) * (16 * 9)
    for index, frame in enumerate(output_frames):
        expected = green if 15 <= index < 45 else source_frames[index]
        assert sum(abs(a - b) for a, b in zip(frame, expected)) / frame_size < 5, index
    assert all(
        sum(abs(a - b) for a, b in zip(frame, green)) / frame_size > 25
        for frame in source_frames[15:45]
    )
    assert not service.gallery.exists() or not list(service.gallery.iterdir())
    assert not service.videos.exists() or not list(service.videos.iterdir())


@pytest.mark.parametrize("schema_version", [1, 2])
def test_partial_adoption_of_already_trimmed_source(
    candidate_rig, one_second_candidate, schema_version,
):
    service = candidate_rig.service
    document = service.projects.create(
        OWNER, "Already trimmed source", candidate_rig.project["output_profile"],
        schema_version=schema_version,
    )
    document["asset_refs"] = deepcopy(candidate_rig.project["asset_refs"])
    clip = deepcopy(candidate_rig.project["tracks"][0]["clips"][0])
    clip.update(source_in_us=500_000, source_out_us=2_000_000, duration_us=1_500_000)
    if schema_version == 2:
        clip["audio"] = None
    document["tracks"][0]["clips"] = [clip]
    project = _select_project(candidate_rig, document, 750_000, 1_750_000)
    before = project_path(candidate_rig).read_bytes()
    result, _, _ = run_candidate(candidate_rig, one_second_candidate)
    assert result["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    destination = service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], 1, project["revision"],
    )
    clips = destination["tracks"][0]["clips"]
    assert [
        (item["asset_id"], item["source_in_us"], item["source_out_us"],
         item["timeline_start_us"], item["duration_us"])
        for item in clips
    ] == [
        (candidate_rig.asset.asset_id, 500_000, 750_000, 0, 250_000),
        (candidate["asset_id"], 0, 1_000_000, 250_000, 1_000_000),
        (candidate_rig.asset.asset_id, 1_750_000, 2_000_000, 1_250_000, 250_000),
    ]
    assert clips[0]["clip_id"] == clip["clip_id"]
    assert len({item["clip_id"] for item in clips}) == 3
    if schema_version == 2:
        assert all(item["audio"] is None for item in clips)
    assert destination["schema_version"] == schema_version
    assert project_path(candidate_rig).read_bytes() == before
    assert source_path(candidate_rig).read_bytes() == copied_candidate_bytes(candidate_rig)


def test_prepared_destination_blocks_ordinary_save_and_discard(candidate_rig, monkeypatch):
    candidate = _prepare_with_crash(candidate_rig, monkeypatch, "exact")
    acceptance = snapshot(candidate_rig)["acceptances"][0]
    service = candidate_rig.service
    destination = service.projects.read(OWNER, acceptance["destination_project_id"])
    original = schema.encode(destination)
    destination["title"] = "Must not overwrite prepared destination"
    with pytest.raises(MediaIngestError) as caught:
        service.projects.save(OWNER, destination["project_id"], destination["revision"], destination)
    assert caught.value.code == "conflict"
    with pytest.raises(MediaIngestError) as caught:
        service.ai_candidates.discard_candidate(OWNER, candidate["candidate_id"], 1)
    assert caught.value.code == "conflict"
    assert service.projects._path(destination["project_id"]).read_bytes() == original
    candidate_rig.workflow.recover(OWNER)
    assert snapshot(candidate_rig)["acceptances"][0]["state"] == "completed"
    saved = service.projects.save(OWNER, destination["project_id"], destination["revision"], destination)
    assert saved["revision"] == 2


@pytest.mark.parametrize("stage", ["prepared", "completed"])
@pytest.mark.parametrize("committed", [False, True])
def test_acceptance_commit_uncertainty_never_recreates_destination(
    candidate_rig, monkeypatch, stage, committed,
):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    workflow = candidate_rig.workflow
    commit = workflow._commit
    observed = []

    def fail_commit(state, **kwargs):
        if state["acceptances"] and state["acceptances"][-1]["state"] == stage:
            observed.append(state["acceptances"][-1]["destination_project_id"])
            if committed:
                commit(state, **kwargs)
            raise _fail("conflict", "publish")
        return commit(state, **kwargs)

    monkeypatch.setattr(workflow, "_commit", fail_commit)
    args = (OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"])
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.service.ai_candidates.accept_candidate(*args)
    assert caught.value.code == "conflict"
    assert len(observed) == 1
    destination_path = candidate_rig.service.projects._path(observed[0])
    assert destination_path.exists() is (stage == "completed")
    monkeypatch.setattr(workflow, "_commit", commit)
    workflow.recover(OWNER)
    state = snapshot(candidate_rig)
    if stage == "prepared" and not committed:
        assert state["acceptances"] == []
        assert not destination_path.exists()
    else:
        assert state["acceptances"][0]["state"] == (
            "completed" if stage == "completed" else "interrupted"
        )
        destination = candidate_rig.service.ai_candidates.accept_candidate(*args)
        assert destination["project_id"] == observed[0]
        assert len(snapshot(candidate_rig)["acceptances"]) == 1
    assert project_path(candidate_rig).read_bytes() == schema.encode(candidate_rig.project)


@pytest.mark.parametrize("damage", ["missing", "corrupt"])
def test_completed_adoption_replay_never_recreates_lost_destination(candidate_rig, damage):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    args = (OWNER, candidate["candidate_id"], 1, candidate_rig.project["revision"])
    destination = candidate_rig.service.ai_candidates.accept_candidate(*args)
    path = candidate_rig.service.projects._path(destination["project_id"])
    if damage == "missing":
        path.unlink()
    else:
        path.write_bytes(b"synthetic corrupt destination")
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.service.ai_candidates.accept_candidate(*args)
    assert caught.value.code == "conflict"
    assert len(snapshot(candidate_rig)["acceptances"]) == 1
    if damage == "missing":
        assert not path.exists()
    else:
        assert path.read_bytes() == b"synthetic corrupt destination"


__all__ = [
    "OWNER", "PROFILE_ID", "UNDERSTAND_ID", "candidate_rig", "edit_task",
    "candidate_materialization", "candidate_path", "source_path", "project_path",
    "bytes_before_candidate_claim", "assert_source_and_private_state_unchanged",
    "copied_candidate_bytes", "copied_candidate_path", "candidate_record",
    "candidate_facts", "assert_candidate_facts_are_private",
    "assert_candidate_claim_is_not_anordinary_asset", "assert_candidate_ref_is_empty",
]
