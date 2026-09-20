"""Offline L2 lifecycle using real owned storage and synthetic imported video."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
import socket
import threading
from types import MappingProxyType, SimpleNamespace

import pytest

from video_workbench.ai import lifecycle, records, validation
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.assets import AssetService, WORKSPACE_OWNER
from video_workbench.media import MediaIngestError
from video_workbench.projects import schema
from test_video_workbench_ai_records import (
    DIGEST, NOW, output_policy, profile_value, transport_policy,
)


OWNER = WORKSPACE_OWNER
CLIP = "fixture_clip"
PROFILE_ID = "cap_" + "3" * 32
UNDERSTAND_ID = "cap_" + "4" * 32
FIXTURES = Path(__file__).parent / "fixtures" / "video_workbench"
PROJECT_OUTPUT = {
    "profile_id": "landscape_1080p_30", "canvas": {"width": 1920, "height": 1080},
    "fps": {"num": 30, "den": 1}, "fit_mode": "contain",
}


@pytest.fixture
def rig(tmp_path, monkeypatch):
    clock = [NOW]
    monkeypatch.setattr(lifecycle, "_now", lambda: clock[0])
    monkeypatch.setattr(validation, "EVIDENCE_REFS", MappingProxyType({"fixture_doc": "fixture"}))
    monkeypatch.setattr(validation, "PREDICATES", MappingProxyType({}))

    def no_network(*_args, **_kwargs):
        raise AssertionError("L2 must not open a network connection")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    service = AssetService(tmp_path / "media", tmp_path / "gallery", tmp_path / "videos")
    imported = service.import_files(
        OWNER, "fixture_import", [("fixture.mp4", (FIXTURES / "cfr-h264.mp4").read_bytes())],
    )
    assert imported["job"]["state"] == "succeeded", imported
    asset = service.asset(OWNER, imported["files"][0]["asset_id"])
    project = service.projects.create(OWNER, "Synthetic lifecycle project", PROJECT_OUTPUT)
    project["asset_refs"] = [{
        "asset_id": asset.asset_id, "kind": "video", "digest": "sha256:" + asset.content_sha256,
    }]
    project["tracks"][0]["clips"] = [{
        "clip_id": CLIP, "asset_id": asset.asset_id, "source_in_us": 0,
        "source_out_us": asset.metadata.duration_us, "timeline_start_us": 0,
        "duration_us": asset.metadata.duration_us, "playback_rate": {"num": 1, "den": 1},
    }]
    project = service.projects.save(OWNER, project["project_id"], project["revision"], project)
    profiles = {}
    for profile_id, operation in ((PROFILE_ID, "video_edit"), (UNDERSTAND_ID, "video_understand")):
        raw = profile_value(operation)
        raw["profile_id"] = profile_id
        profiles[profile_id] = raw
    transports = {
        key: transport_policy(records.make_value("profile", raw)["digest"], media_delivery=(
            "inline_post" if key == PROFILE_ID else "none"))
        for key, raw in profiles.items()
    }
    output = output_policy(
        records.make_value("profile", profiles[PROFILE_ID])["digest"],
        expected_duration_us=asset.metadata.duration_us,
        canvas={"width": asset.metadata.width, "height": asset.metadata.height},
    )
    workflow = AIWorkflow(service, profiles=profiles, output_policies={PROFILE_ID: output},
                          transport_policies=transports)
    result = SimpleNamespace(
        workflow=workflow, service=service, project=project, asset=asset, clock=clock,
        selection={
            "project_id": project["project_id"], "expected_project_revision": project["revision"],
            "clip_id": CLIP, "source": {
                "asset_id": asset.asset_id, "digest": "sha256:" + asset.content_sha256,
                "source_in_us": 0, "source_out_us": asset.metadata.duration_us,
            }, "references": [],
        },
    )
    yield result
    service.close()


def fields(**changes):
    result = {
        "instruction_id": None, "clip_id": CLIP, "preset_id": "free_edit",
        "user_instruction": "Make the jacket green.",
        "target_description": "The jacket is green; the person remains unchanged.",
        "changes": [{"target": "jacket", "property": "clothing", "instruction": "Make it green."}],
        "preserve": [{"target": "person", "property": "identity"}], "unresolved": [],
    }
    result.update(changes)
    return result


def snapshot(rig):
    return rig.workflow.store.read(OWNER, rig.project["project_id"])


def source_snapshot(rig):
    return (
        rig.service.projects._path(rig.project["project_id"]).read_bytes(),
        rig.asset.storage_path.read_bytes(),
    )


def save(rig, expected=0, **changes):
    return rig.workflow.save_instruction(OWNER, rig.project["project_id"], expected, fields(**changes))


def ins_ref(instruction):
    return {key: instruction[key] for key in ("instruction_id", "revision")}


def make_plan(rig, operation="analysis", instruction=None, selection=None):
    instruction = instruction or save(rig)
    selection = selection or rig.selection
    if operation == "analysis":
        return rig.workflow.plan_analysis(OWNER, ins_ref(instruction), UNDERSTAND_ID, {}, selection)
    return rig.workflow.plan_edit(OWNER, ins_ref(instruction), PROFILE_ID, {}, selection, "silent")


def plan_ref(plan):
    analysis = "analysis_id" in plan
    return {"operation": "analysis" if analysis else "edit",
            "plan_id": plan["analysis_id" if analysis else "edit_plan_id"],
            "revision": plan["revision"], "digest": records.digest(plan)}


def consent(rig, operation="analysis"):
    plan = make_plan(rig, operation)
    actions = ["submit"] if operation == "analysis" else ["upload", "submit"]
    return rig.workflow.grant_consent(OWNER, plan_ref(plan), actions)


def rejected(call, *args, codes=("invalid_request",), **kwargs):
    with pytest.raises(MediaIngestError) as caught:
        call(*args, **kwargs)
    assert caught.value.code in codes
    return caught.value


def test_save_create_update_returns_detached_instruction_and_preserves_sources(rig):
    original = source_snapshot(rig)
    instruction = save(rig)
    assert records.validate_record("instructions", instruction) == instruction
    assert instruction["revision"] == 1
    assert instruction["target_origin"] == "manual"
    assert instruction["accepted_analysis"] is None
    assert instruction["instruction_id"].startswith("int_")
    updated = save(rig, 1, instruction_id=instruction["instruction_id"],
                   user_instruction="Make the jacket blue.")
    assert updated["revision"] == 2
    assert updated["instruction_id"] == instruction["instruction_id"]
    assert updated["target_origin"] == "manual" and updated["accepted_analysis"] is None
    assert [item["revision"] for item in snapshot(rig)["instructions"]] == [1, 2]
    updated["changes"][0]["target"] = "Caller mutation"
    assert snapshot(rig)["instructions"][1]["changes"][0]["target"] == "jacket"
    assert source_snapshot(rig) == original


@pytest.mark.parametrize("expected", [1, True, -1, 1.0])
def test_creation_requires_exact_zero_head(rig, expected):
    rejected(save, rig, expected, codes=("conflict", "invalid_request"))
    assert snapshot(rig)["instructions"] == []


@pytest.mark.parametrize("expected", [0, 2, True])
def test_update_checks_instruction_head_cas(rig, expected):
    instruction = save(rig)
    before = snapshot(rig)
    rejected(save, rig, expected, instruction_id=instruction["instruction_id"],
             codes=("conflict", "invalid_request"))
    assert snapshot(rig) == before


@pytest.mark.parametrize("patch", [
    {"clip_id": "missing_clip"}, {"instruction_id": "int_" + "f" * 32},
    {"clip_id": "../clip"}, {"user_instruction": ""},
    {"accepted_analysis": {}}, {"target_origin": "analysis_reviewed"},
    {"revision": 99}, {"created_at": NOW}, {"unresolved": "not an array"},
])
def test_instruction_fields_fail_closed_before_any_record(rig, patch):
    rejected(save, rig, **patch, codes=("invalid_request", "not_found"))
    assert snapshot(rig)["instructions"] == []


@pytest.mark.parametrize("preset,property_name", [
    ("local_add", "presence"), ("local_remove", "presence"),
    ("local_replace", "identity"), ("attribute_change", "clothing"),
    ("global_change", "lighting"), ("complex_edit", None), ("free_edit", None),
])
def test_all_seven_families_preserve_explicit_changes(rig, preset, property_name):
    changes = [{"target": "subject", "property": property_name or "clothing", "instruction": "Change."}]
    if preset == "complex_edit":
        changes.append({"target": "scene", "property": "lighting", "instruction": "Soften light."})
    instruction = save(rig, preset_id=preset, changes=changes)
    assert instruction["changes"] == changes
    assert instruction["preset_id"] == preset


@pytest.mark.parametrize("operation", ["analysis", "edit"])
def test_plan_returns_record_with_complete_profile_and_policy_digests(rig, operation):
    before = source_snapshot(rig)
    instruction = save(rig)
    plan = make_plan(rig, operation, instruction)
    values = {item["digest"]: item["content"] for item in snapshot(rig)["values"]}
    binding = plan["binding"]
    profile_id = UNDERSTAND_ID if operation == "analysis" else PROFILE_ID
    assert binding["profile_digest"] == records.make_value("profile", rig.workflow.profiles[profile_id])["digest"]
    assert binding["transport_policy_digest"] == records.make_value(
        "transport_policy", rig.workflow.transport_policies[profile_id])["digest"]
    assert binding["disclosure_digest"] == records.digest(rig.workflow.profiles[profile_id]["disclosure"])
    assert binding["disclosure_digest"] not in values
    assert binding["instruction"] == ins_ref(instruction)
    assert schema.timestamp(plan["expires_at"]) - schema.timestamp(plan["created_at"]) == timedelta(minutes=15)
    assert type(binding["parameter_values"]) is dict
    assert type(binding["provider_omissions"]) is list
    if operation == "analysis":
        expected = {"operation": "video_understand", **{
            key: instruction[key] for key in (
                "user_instruction", "preset_id", "target_description", "changes", "preserve", "unresolved",
            )}}
        assert values[binding["compiled_digest"]]["value"] == records.canonical(expected).decode("utf-8")
        assert binding["output_policy_digest"] is None
    else:
        intent = values[plan["intent_digest"]]["value"]
        assert (intent["intent_id"], intent["revision"]) == (
            instruction["instruction_id"], instruction["revision"],
        )
        assert intent["source"] == rig.selection["source"]
        assert binding["output_policy_digest"] == records.make_value(
            "output_policy", rig.workflow.output_policies[PROFILE_ID])["digest"]
    assert source_snapshot(rig) == before


@pytest.mark.parametrize("operation", ["analysis", "edit"])
def test_plan_uses_one_clock_read_for_exact_fifteen_minute_expiry(rig, monkeypatch, operation):
    instruction = save(rig)
    ticks = []

    def ticking_clock():
        tick = schema.timestamp(NOW) + timedelta(microseconds=len(ticks))
        ticks.append(tick)
        return tick.isoformat(timespec="microseconds").replace("+00:00", "Z")

    monkeypatch.setattr(lifecycle, "_now", ticking_clock)
    plan = make_plan(rig, operation, instruction)
    assert schema.timestamp(plan["expires_at"]) - schema.timestamp(plan["created_at"]) == timedelta(minutes=15)


def test_analysis_accepts_incomplete_manual_target_but_edit_does_not(rig):
    instruction = save(rig, target_description="", unresolved=["Choose the appearance."])
    assert make_plan(rig, "analysis", instruction)["binding"]["output_policy_digest"] is None
    before = snapshot(rig)
    rejected(make_plan, rig, "edit", instruction)
    assert snapshot(rig) == before


@pytest.mark.parametrize("operation", ["analysis", "edit"])
@pytest.mark.parametrize("bad", ["duration", "width", "bytes", "mime", "unavailable"])
def test_analysis_and_edit_intersect_real_source_with_profile_rules(rig, operation, bad):
    profile_id = UNDERSTAND_ID if operation == "analysis" else PROFILE_ID
    profile = rig.workflow.profiles[profile_id]
    rule = profile["input_rules"][0]
    if bad == "duration":
        rule["max_duration_us"] = rig.asset.metadata.duration_us - 1
    elif bad == "width":
        rule["max_width"] = rig.asset.metadata.width - 1
    elif bad == "bytes":
        rule["max_bytes_each"] = rig.asset.byte_length - 1
    elif bad == "mime":
        rule["mime_types"] = ["video/webm"]
    else:
        profile.update(readiness="unavailable", unavailable_reason="missing_evidence")
    profile_digest = records.make_value("profile", profile)["digest"]
    rig.workflow.transport_policies[profile_id]["profile_digest"] = profile_digest
    if operation == "edit":
        rig.workflow.output_policies[profile_id]["profile_digest"] = profile_digest
    instruction = save(rig)
    before = snapshot(rig)
    rejected(make_plan, rig, operation, instruction, codes=("invalid_request", "unsupported_capability", "conflict"))
    assert snapshot(rig) == before


@pytest.mark.parametrize("operation", ["analysis", "edit"])
@pytest.mark.parametrize("bad", ["revision", "digest", "interval", "extra_source_field", "duplicate_reference"])
def test_selection_validation_precedes_plan_commit(rig, operation, bad):
    instruction = save(rig)
    selected = deepcopy(rig.selection)
    if bad == "revision":
        selected["expected_project_revision"] -= 1
    elif bad == "digest":
        selected["source"]["digest"] = DIGEST
    elif bad == "interval":
        selected["source"]["source_out_us"] += 1
    elif bad == "extra_source_field":
        selected["source"]["url"] = "not permitted"
    else:
        selected["references"] = [{
            "asset_id": rig.asset.asset_id, "digest": rig.selection["source"]["digest"],
            "role": "reference_video",
        }]
    before = snapshot(rig)
    rejected(make_plan, rig, operation, instruction, selected, codes=("conflict", "invalid_request"))
    assert snapshot(rig) == before


def test_edit_output_duration_cannot_disagree_with_selected_interval(rig):
    instruction = save(rig)
    rig.workflow.output_policies[PROFILE_ID]["expected_duration_us"] += 1
    rejected(make_plan, rig, "edit", instruction, codes=("invalid_request", "conflict"))
    assert snapshot(rig)["edit_plans"] == []


@pytest.mark.parametrize("operation", ["analysis", "edit"])
def test_planning_with_stale_project_head_cannot_commit_new_values(rig, operation):
    instruction = save(rig)
    change_bound_input(rig, "project")
    before = snapshot(rig)
    rejected(make_plan, rig, operation, instruction, codes=("conflict",))
    assert snapshot(rig) == before


@pytest.mark.parametrize("operation", ["analysis", "edit"])
def test_project_save_cannot_interleave_plan_preflight_and_commit(rig, monkeypatch, operation):
    instruction = save(rig)
    project = rig.service.projects.read(OWNER, rig.project["project_id"])
    project["title"] = "Concurrent project update"
    entered, release = threading.Event(), threading.Event()
    original_policies = rig.workflow._policies

    def held_policies(*args, **kwargs):
        policies = original_policies(*args, **kwargs)
        entered.set()
        assert release.wait(5)
        return policies

    monkeypatch.setattr(rig.workflow, "_policies", held_policies)
    with ThreadPoolExecutor(max_workers=1) as pool:
        planning = pool.submit(make_plan, rig, operation, instruction)
        try:
            assert entered.wait(5)
            rejected(rig.service.projects.save, OWNER, project["project_id"],
                     project["revision"], project, codes=("conflict",))
        finally:
            release.set()
        plan = planning.result(timeout=5)
    assert plan["binding"]["expected_project_revision"] == project["revision"]
    rig.service.projects.save(OWNER, project["project_id"], project["revision"], project)
    before = snapshot(rig)
    actions = ["submit"] if operation == "analysis" else ["upload", "submit"]
    rejected(rig.workflow.grant_consent, OWNER, plan_ref(plan), actions, codes=("conflict",))
    assert snapshot(rig) == before


@pytest.mark.parametrize("delivery,actions", [
    ("none", ["submit"]), ("inline_post", ["upload", "submit"]),
    ("separate_upload", ["upload", "submit"]),
])
def test_consent_actions_bind_transport_and_expire_at_minimum(rig, delivery, actions):
    rig.workflow.transport_policies[UNDERSTAND_ID]["media_delivery"] = delivery
    plan = make_plan(rig)
    rig.clock[0] = "2026-09-20T00:13:00Z"
    granted = rig.workflow.grant_consent(OWNER, plan_ref(plan), actions)
    assert records.validate_record("consents", granted) == granted
    assert granted["authorized_actions"] == actions
    assert granted["expires_at"] == plan["expires_at"]
    assert granted["plan"] == plan_ref(plan)


@pytest.mark.parametrize("actions", [[], ["upload"], ["upload", "submit"], ["submit", "submit"], "submit", None])
def test_consent_rejects_invalid_actions_without_writing(rig, actions):
    plan = make_plan(rig)
    before = snapshot(rig)
    rejected(rig.workflow.grant_consent, OWNER, plan_ref(plan), actions)
    assert snapshot(rig) == before


def test_analysis_consent_cannot_authorize_edit_operation(rig):
    plan = make_plan(rig)
    forged = plan_ref(plan)
    forged["operation"] = "edit"
    rejected(rig.workflow.grant_consent, OWNER, forged, ["submit"],
             codes=("invalid_request", "not_found"))
    assert snapshot(rig)["consents"] == []


def test_expired_plan_and_expired_consent_are_rejected_without_consumption(rig):
    plan = make_plan(rig)
    granted = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["submit"])
    rig.clock[0] = granted["expires_at"]
    rejected(rig.workflow.submit, OWNER, granted["consent_id"], codes=("conflict",))
    assert snapshot(rig)["submits"] == []
    rig.clock[0] = plan["expires_at"]
    rejected(rig.workflow.grant_consent, OWNER, plan_ref(plan), ["submit"], codes=("conflict",))
    assert len(snapshot(rig)["consents"]) == 1


def change_bound_input(rig, change):
    if change == "project":
        current = rig.service.projects.read(OWNER, rig.project["project_id"])
        current["title"] = "New project revision"
        rig.service.projects.save(OWNER, current["project_id"], current["revision"], current)
    elif change == "instruction":
        item = snapshot(rig)["instructions"][-1]
        save(rig, item["revision"], instruction_id=item["instruction_id"],
             user_instruction="Another reviewed instruction.")
    elif change == "source":
        with rig.asset.storage_path.open("ab") as handle:
            handle.write(b"synthetic changed source")
    elif change == "profile":
        rig.workflow.profiles[UNDERSTAND_ID]["endpoint_revision"] += 1
    else:
        rig.workflow.transport_policies[UNDERSTAND_ID]["media_delivery"] = "inline_post"


@pytest.mark.parametrize("stage", ["consent", "submit"])
@pytest.mark.parametrize("change", ["project", "instruction", "source", "profile", "transport"])
def test_changed_bound_input_blocks_new_consent_or_consumption(rig, stage, change):
    plan = make_plan(rig)
    granted = None
    if stage == "submit":
        granted = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["submit"])
    change_bound_input(rig, change)
    before = snapshot(rig)
    if stage == "consent":
        rejected(rig.workflow.grant_consent, OWNER, plan_ref(plan), ["submit"],
                 codes=("conflict", "invalid_request", "not_found", "unsupported_capability"))
    else:
        rejected(rig.workflow.submit, OWNER, granted["consent_id"],
                 codes=("conflict", "invalid_request", "not_found", "unsupported_capability"))
    assert snapshot(rig) == before


@pytest.mark.parametrize("operation", ["analysis", "edit"])
def test_submit_atomically_returns_queued_task_and_exact_replay_without_new_records(rig, operation):
    granted = consent(rig, operation)
    before = snapshot(rig)
    task = rig.workflow.submit(OWNER, granted["consent_id"])
    assert records.validate_record("tasks", task) == task
    assert task["state"] == "queued" and task["result_ref"] is None
    assert (task["upload_boundary"], task["post_boundary"]) == ("none", "not_reached")
    committed = snapshot(rig)
    assert committed["store_revision"] == before["store_revision"] + 1
    assert len(committed["submits"]) == len(committed["tasks"]) == 1
    assert committed["metadata_reservations"] == [{
        "operation_id": task["task_id"], "reserved_bytes": records.TASK_RESERVATION,
        "reserved_records": 16,
    }]
    assert len(committed["materializations"]) == (operation == "edit")
    if operation == "edit":
        allocation = committed["materializations"][0]
        assert allocation["task_id"] == task["task_id"] and allocation["state"] == "reserved"
        assert allocation["reserved_bytes"] == records.MEDIA_RESERVATION
        assert allocation["digest"] is allocation["byte_length"] is None
    rig.clock[0] = "2026-09-21T00:00:00Z"
    change_bound_input(rig, "project")
    assert rig.workflow.submit(OWNER, granted["consent_id"]) == task
    assert snapshot(rig) == committed


def test_concurrent_double_submit_never_creates_two_receipts(rig):
    granted = consent(rig)
    barrier = threading.Barrier(2)

    def attempt():
        barrier.wait(timeout=5)
        try:
            return rig.workflow.submit(OWNER, granted["consent_id"])
        except MediaIngestError as error:
            assert error.code == "conflict"
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt) for _ in range(2)]
        results = [item.result(timeout=10) for item in futures]
    returned = [item for item in results if item is not None]
    assert returned and all(item == returned[0] for item in returned)
    assert len(snapshot(rig)["tasks"]) == len(snapshot(rig)["submits"]) == 1


def test_submit_write_failure_cannot_partially_consume_consent(rig, monkeypatch):
    granted = consent(rig, "edit")
    before = snapshot(rig)

    def failed_write(*_):
        raise OSError("Synthetic write failure")

    from video_workbench.ai import store
    with monkeypatch.context() as patch:
        patch.setattr(store.os, "replace", failed_write)
        rejected(rig.workflow.submit, OWNER, granted["consent_id"], codes=("disk_space",))
    assert snapshot(rig) == before
    assert snapshot(rig)["tasks"] == snapshot(rig)["submits"] == []
    assert snapshot(rig)["metadata_reservations"] == snapshot(rig)["materializations"] == []


@pytest.mark.parametrize("operation", ["analysis", "edit"])
def test_wrong_owner_cannot_plan_consent_or_submit(rig, operation):
    instruction = save(rig)
    if operation == "analysis":
        rejected(rig.workflow.plan_analysis, "other-owner", ins_ref(instruction), UNDERSTAND_ID,
                 {}, rig.selection, codes=("forbidden",))
    else:
        rejected(rig.workflow.plan_edit, "other-owner", ins_ref(instruction), PROFILE_ID,
                 {}, rig.selection, "silent", codes=("forbidden",))
    plan = make_plan(rig, operation, instruction)
    actions = ["submit"] if operation == "analysis" else ["upload", "submit"]
    rejected(rig.workflow.grant_consent, "other-owner", plan_ref(plan), actions, codes=("forbidden",))
    granted = rig.workflow.grant_consent(OWNER, plan_ref(plan), actions)
    rejected(rig.workflow.submit, "other-owner", granted["consent_id"], codes=("forbidden",))
    assert snapshot(rig)["submits"] == []


def completed_analysis(rig, **changes):
    """Seed only the future runner's durable transitions, never a provider callback."""
    granted = consent(rig)
    task = rig.workflow.submit(OWNER, granted["consent_id"])
    for state, boundary in (("submitted", "possible"), ("polling", "confirmed")):
        draft = snapshot(rig)
        draft["tasks"][0].update(
            state=state, post_boundary=boundary,
            revision=draft["tasks"][0]["revision"] + 1,
        )
        rig.workflow.store.commit(OWNER, rig.project["project_id"], draft["store_revision"], draft)
    draft = snapshot(rig)
    result = {
        "record_version": 1, "analysis_id": granted["plan"]["plan_id"], "result_revision": 1,
        "plan": granted["plan"], "task_id": task["task_id"],
        "target_description": "The jacket is green with no changes to the face.",
        "ambiguity": "none",
        "changes": [{"target": "jacket", "property": "clothing", "instruction": "Change to green."}],
        "preserve": [{"target": "face", "property": "identity"}], "unresolved": [],
        "created_at": NOW, "expires_at": "2026-09-21T00:00:00Z",
    }
    result.update(changes)
    draft["results"].append(result)
    draft["tasks"][0].update(
        state="completed", revision=draft["tasks"][0]["revision"] + 1,
        result_ref={"kind": "analysis", "id": result["analysis_id"], "revision": 1},
    )
    draft["metadata_reservations"] = []
    rig.workflow.store.commit(
        OWNER, rig.project["project_id"], draft["store_revision"], draft,
        settlement_id=task["task_id"],
    )
    return result


def test_analysis_acceptance_creates_one_reviewed_revision_and_replays_exactly(rig):
    result = completed_analysis(rig)
    before = snapshot(rig)
    sources = source_snapshot(rig)
    rig.clock[0] = "2026-09-20T01:00:00Z"
    accepted = rig.workflow.accept_analysis(OWNER, result["analysis_id"], 1)
    assert accepted["revision"] == 2 and accepted["target_origin"] == "analysis_reviewed"
    assert accepted["instruction_id"] == before["instructions"][0]["instruction_id"]
    for field in ("target_description", "changes", "preserve", "unresolved"):
        assert accepted[field] == result[field]
    assert accepted["accepted_analysis"] == {
        "analysis_id": result["analysis_id"], "result_revision": 1,
        "plan_digest": result["plan"]["digest"], "input_instruction_revision": 1,
        "output_instruction_revision": 2, "accepted_at": rig.clock[0],
    }
    committed = snapshot(rig)
    assert committed["store_revision"] == before["store_revision"] + 1
    assert committed["instructions"][0] == before["instructions"][0]
    rig.clock[0] = result["expires_at"]
    assert rig.workflow.accept_analysis(OWNER, result["analysis_id"], 1) == accepted
    assert snapshot(rig) == committed
    assert source_snapshot(rig) == sources


def test_manual_edit_after_review_clears_provenance_without_rewriting_history(rig):
    result = completed_analysis(rig)
    reviewed = rig.workflow.accept_analysis(OWNER, result["analysis_id"], 1)
    manual = save(rig, 2, instruction_id=reviewed["instruction_id"])
    assert manual["revision"] == 3
    assert manual["target_origin"] == "manual" and manual["accepted_analysis"] is None
    assert snapshot(rig)["instructions"][1] == reviewed
    committed = snapshot(rig)
    assert rig.workflow.accept_analysis(OWNER, result["analysis_id"], 1) == reviewed
    assert snapshot(rig) == committed


def test_reviewed_edit_uses_distinct_profiles_and_does_not_expire_with_analysis_plan(rig):
    result = completed_analysis(rig)
    reviewed = rig.workflow.accept_analysis(OWNER, result["analysis_id"], 1)
    rig.clock[0] = "2026-09-20T01:00:00Z"
    edit = make_plan(rig, "edit", reviewed)
    analysis = snapshot(rig)["analyses"][0]
    assert edit["binding"]["profile_digest"] != analysis["binding"]["profile_digest"]
    assert edit["binding"]["profile_digest"] == records.make_value(
        "profile", rig.workflow.profiles[PROFILE_ID])["digest"]
    assert analysis["binding"]["profile_digest"] == records.make_value(
        "profile", rig.workflow.profiles[UNDERSTAND_ID])["digest"]
    assert edit["binding"]["instruction"] == ins_ref(reviewed)
    granted = rig.workflow.grant_consent(OWNER, plan_ref(edit), ["upload", "submit"])
    task = rig.workflow.submit(OWNER, granted["consent_id"])
    assert task["state"] == "queued"
    committed = snapshot(rig)
    assert len(committed["submits"]) == len(committed["tasks"]) == 2
    assert len(committed["materializations"]) == 1
    assert rig.workflow.submit(OWNER, granted["consent_id"]) == task
    assert snapshot(rig) == committed


@pytest.mark.parametrize("change", ["interval", "references", "project_revision"])
def test_reviewed_edit_rejects_changed_selection_that_manual_revision_can_use(rig, change):
    reference = None
    if change == "references":
        imported = rig.service.import_files(
            OWNER, "reference_import", [("still.png", (FIXTURES / "still.png").read_bytes())],
        )
        assert imported["job"]["state"] == "succeeded"
        reference = rig.service.asset(OWNER, imported["files"][0]["asset_id"])
        for profile_id in (UNDERSTAND_ID, PROFILE_ID):
            profile = rig.workflow.profiles[profile_id]
            profile["input_rules"].append({
                "role": "reference_image", "kinds": ["image"], "mime_types": ["image/png"],
                "min_count": 0, "max_count": 1, "max_bytes_each": 1_000_000,
                "min_duration_us": None, "max_duration_us": None,
                "max_width": 1920, "max_height": 1080,
            })
            digest = records.make_value("profile", profile)["digest"]
            rig.workflow.transport_policies[profile_id]["profile_digest"] = digest
            if profile_id == PROFILE_ID:
                rig.workflow.output_policies[profile_id]["profile_digest"] = digest
    result = completed_analysis(rig)
    reviewed = rig.workflow.accept_analysis(OWNER, result["analysis_id"], 1)
    selected = deepcopy(rig.selection)
    if change == "interval":
        selected["source"]["source_in_us"] += 1
        rig.workflow.output_policies[PROFILE_ID]["expected_duration_us"] -= 1
    elif change == "references":
        selected["references"] = [{
            "asset_id": reference.asset_id, "digest": "sha256:" + reference.content_sha256,
            "role": "reference_image",
        }]
    else:
        change_bound_input(rig, "project")
        selected["expected_project_revision"] += 1
    before = snapshot(rig)
    rejected(make_plan, rig, "edit", reviewed, selected, codes=("conflict",))
    assert snapshot(rig) == before
    manual = save(rig, 2, instruction_id=reviewed["instruction_id"])
    edit = make_plan(rig, "edit", manual, selected)
    assert edit["binding"]["source"] == selected["source"]
    assert edit["binding"]["references"] == selected["references"]
    assert edit["binding"]["expected_project_revision"] == selected["expected_project_revision"]


@pytest.mark.parametrize("stage", ["consent", "submit"])
@pytest.mark.parametrize("change", ["profile", "transport"])
def test_reviewed_edit_revalidates_original_analysis_profile_and_transport(rig, stage, change):
    result = completed_analysis(rig)
    reviewed = rig.workflow.accept_analysis(OWNER, result["analysis_id"], 1)
    edit = make_plan(rig, "edit", reviewed)
    granted = None
    if stage == "submit":
        granted = rig.workflow.grant_consent(OWNER, plan_ref(edit), ["upload", "submit"])
    edit_profile = deepcopy(rig.workflow.profiles[PROFILE_ID])
    edit_transport = deepcopy(rig.workflow.transport_policies[PROFILE_ID])
    change_bound_input(rig, change)
    assert rig.workflow.profiles[PROFILE_ID] == edit_profile
    assert rig.workflow.transport_policies[PROFILE_ID] == edit_transport
    before = snapshot(rig)
    if stage == "consent":
        rejected(rig.workflow.grant_consent, OWNER, plan_ref(edit), ["upload", "submit"],
                 codes=("conflict",))
    else:
        rejected(rig.workflow.submit, OWNER, granted["consent_id"], codes=("conflict",))
    assert snapshot(rig) == before


@pytest.mark.parametrize("patch", [
    {"ambiguity": "high"}, {"unresolved": ["Choose a target."]},
])
def test_unresolved_analysis_cannot_be_accepted(rig, patch):
    result = completed_analysis(rig, **patch)
    before = snapshot(rig)
    rejected(rig.workflow.accept_analysis, OWNER, result["analysis_id"], 1, codes=("conflict",))
    assert snapshot(rig) == before


@pytest.mark.parametrize("change", ["project", "instruction", "source", "profile", "transport", "expiry"])
def test_analysis_acceptance_revalidates_bound_inputs_and_result_expiry(rig, change):
    result = completed_analysis(rig)
    if change == "expiry":
        rig.clock[0] = result["expires_at"]
    else:
        change_bound_input(rig, change)
    before = snapshot(rig)
    rejected(rig.workflow.accept_analysis, OWNER, result["analysis_id"], 1,
             codes=("conflict", "invalid_request", "not_found", "unsupported_capability"))
    assert snapshot(rig) == before


def test_analysis_acceptance_checks_owner_and_expected_instruction_revision(rig):
    result = completed_analysis(rig)
    before = snapshot(rig)
    rejected(rig.workflow.accept_analysis, "other-owner", result["analysis_id"], 1,
             codes=("forbidden",))
    rejected(rig.workflow.accept_analysis, OWNER, result["analysis_id"], 2, codes=("conflict",))
    assert snapshot(rig) == before


def test_get_task_returns_detached_owner_bound_record(rig):
    granted = consent(rig)
    task = rig.workflow.submit(OWNER, granted["consent_id"])
    assert rig.workflow.get_task(OWNER, task["task_id"]) == task
    task["state"] = "failed"
    assert rig.workflow.get_task(OWNER, task["task_id"])["state"] == "queued"
    rejected(rig.workflow.get_task, "other-owner", task["task_id"], codes=("forbidden",))
    rejected(rig.workflow.get_task, OWNER, "task_" + "f" * 32, codes=("not_found",))


def test_active_task_blocks_another_consent_without_consuming_it(rig):
    first = consent(rig)
    second = consent(rig)
    first_task = rig.workflow.submit(OWNER, first["consent_id"])
    before = snapshot(rig)
    rejected(rig.workflow.submit, OWNER, second["consent_id"], codes=("conflict",))
    assert snapshot(rig) == before
    assert rig.workflow.submit(OWNER, first["consent_id"]) == first_task


def test_edit_disk_capacity_failure_keeps_consent_and_reservations_unconsumed(rig, monkeypatch):
    granted = consent(rig, "edit")
    before = snapshot(rig)
    monkeypatch.setattr(lifecycle.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    rejected(rig.workflow.submit, OWNER, granted["consent_id"], codes=("disk_space",))
    assert snapshot(rig) == before
