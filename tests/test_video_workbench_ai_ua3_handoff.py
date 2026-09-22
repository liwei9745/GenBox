"""UA-3 isolated admission tests; synthetic evidence and no external I/O."""

import base64
from copy import deepcopy
import json
from types import MappingProxyType

import httpx
import pytest

from video_workbench.ai import records as r, understanding as u, validation as v
from video_workbench.ai.admission import UA3_EDIT_REF
from video_workbench.ai.controlled_edit import ControlledOmniEdit, EditAuthority
from video_workbench.ai.google_w35 import FILES_UPLOAD_ENDPOINT, INTERACTIONS_ENDPOINT, MODEL_ID
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai.runner import AIRunner, FixtureCallbacks
from video_workbench.media import MediaIngestError
from test_video_workbench_ai_controlled_analysis import configure, controlled, queued
from test_video_workbench_ai_google_w35 import SOURCE, client_factory, make_transport
from test_video_workbench_ai_lifecycle import (
    OWNER, PROFILE_ID, UNDERSTAND_ID, rig, ins_ref, plan_ref, save, snapshot, source_snapshot,
)


def isolated(rig, monkeypatch, *, edit_root=True):
    configure(rig, monkeypatch, level="live_scoped")
    monkeypatch.setattr(v, "EVIDENCE_REFS", MappingProxyType({
        "fixture_doc": "fixture", u.PROTOCOL_REF: "live_scoped",
        UA3_EDIT_REF: "documented",
    }))
    flow = rig.workflow
    profile = flow.profiles[PROFILE_ID]
    profile.update(
        adapter_id="google-omni-interactions", provider_id="google",
        model_id="gemini-omni-1.1-flash",
    )
    profile["input_rules"][0]["max_duration_us"] = 10_000_000
    profile["evidence"].update(
        level="documented", source_refs=[UA3_EDIT_REF],
        verified_scope="SYNTHETIC UA-3 eligibility; no real model compatibility.",
    )
    digest = r.make_value("profile", profile)["digest"]
    flow.transport_policies[PROFILE_ID].update(
        profile_digest=digest, media_delivery="separate_upload", evidence_level="documented",
    )
    flow.output_policies[PROFILE_ID].update(profile_digest=digest, evidence_level="documented")
    rig.workflow = AIWorkflow(
        rig.service, profiles=flow.profiles, output_policies=flow.output_policies,
        transport_policies=flow.transport_policies,
        controlled_analysis_root=rig.service.media.root,
        controlled_edit_root=rig.service.media.root if edit_root else None,
    )


def accepted(rig):
    task, analysis_consent, analysis = queued(rig)
    local, calls = controlled(rig, task)
    assert AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])["state"] == "completed"
    assert calls == ["factory", "submit"]
    reviewed = rig.workflow.accept_analysis(OWNER, analysis["analysis_id"], 1)
    assert reviewed["target_origin"] == "analysis_reviewed"
    return reviewed, analysis_consent


def edit_task(rig):
    reviewed, _ = accepted(rig)
    plan = rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, rig.selection, "silent")
    consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
    return rig.workflow.submit(OWNER, consent["consent_id"]), consent


def test_real_origin_handoff_is_separate_and_unadmitted_runner_cannot_dispatch(rig, monkeypatch):
    isolated(rig, monkeypatch)
    original = source_snapshot(rig)
    reviewed, analysis_consent = accepted(rig)
    plan = rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, rig.selection, "silent")
    edit_consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
    assert edit_consent["consent_id"] != analysis_consent["consent_id"]
    assert plan["binding"]["source"] == rig.selection["source"]
    assert snapshot(rig)["edit_plans"][-1] == plan
    task = rig.workflow.submit(OWNER, edit_consent["consent_id"])
    calls = []
    result = AIRunner(rig.workflow, FixtureCallbacks(
        submit=lambda *_: calls.append("submit"), upload=lambda *_: calls.append("upload"),
    )).run(OWNER, task["task_id"])
    assert result["state"] == "interrupted" and not calls
    assert rig.workflow.submit(OWNER, edit_consent["consent_id"])["task_id"] == task["task_id"]
    assert len(snapshot(rig)["tasks"]) == 2
    assert not snapshot(rig)["candidates"]
    assert source_snapshot(rig) == original


def test_fixture_analysis_cannot_launder_synthetic_review_into_nonfixture_edit(rig, monkeypatch):
    isolated(rig, monkeypatch)
    reviewed, _ = accepted(rig)
    # Current accepted result remains; changing the registered analysis profile
    # invalidates its exact provenance instead of relabeling it as live.
    rig.workflow.profiles[UNDERSTAND_ID]["evidence"]["level"] = "fixture"
    with pytest.raises(MediaIngestError):
        rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, rig.selection, "silent")
    assert not snapshot(rig)["edit_plans"]


def test_no_isolated_edit_root_or_changed_input_rejects_before_plan(rig, monkeypatch):
    isolated(rig, monkeypatch, edit_root=False)
    reviewed, _ = accepted(rig)
    with pytest.raises(MediaIngestError):
        rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, rig.selection, "silent")
    rig.workflow.controlled_edit_root = rig.service.media.root.resolve(strict=True)
    selection = deepcopy(rig.selection)
    selection["source"]["source_in_us"] += 1
    with pytest.raises(MediaIngestError):
        rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, selection, "silent")
    assert not snapshot(rig)["edit_plans"]


def test_nonallowlisted_edit_model_and_output_policy_reject(rig, monkeypatch):
    isolated(rig, monkeypatch)
    reviewed, _ = accepted(rig)
    profile = rig.workflow.profiles[PROFILE_ID]
    profile["model_id"] = "another-model"
    with pytest.raises(MediaIngestError):
        rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, rig.selection, "silent")
    profile["model_id"] = "gemini-omni-1.1-flash"
    rig.workflow.output_policies[PROFILE_ID]["evidence_level"] = "fixture"
    with pytest.raises(MediaIngestError):
        rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, rig.selection, "silent")
    assert not snapshot(rig)["edit_plans"]


def test_manual_origin_cannot_be_used_to_bypass_controlled_edit(rig, monkeypatch):
    isolated(rig, monkeypatch)
    manual = save(rig)
    with pytest.raises(MediaIngestError):
        rig.workflow.plan_edit(OWNER, ins_ref(manual), PROFILE_ID, {}, rig.selection, "silent")
    assert not snapshot(rig)["edit_plans"]


def test_stale_instruction_and_policy_invalidate_separate_edit_consent(rig, monkeypatch):
    isolated(rig, monkeypatch)
    reviewed, _ = accepted(rig)
    plan = rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, rig.selection, "silent")
    consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
    assert consent["plan"] == plan_ref(plan)
    save(rig, reviewed["revision"], instruction_id=reviewed["instruction_id"],
         user_instruction="Make the jacket blue.")
    with pytest.raises(MediaIngestError) as stale:
        rig.workflow.submit(OWNER, consent["consent_id"])
    assert stale.value.code == "conflict"
    assert len(snapshot(rig)["tasks"]) == 1
    assert not snapshot(rig)["candidates"]


def test_isolated_snapshot_reopens_without_implicit_edit_dispatch(rig, monkeypatch):
    isolated(rig, monkeypatch)
    reviewed, _ = accepted(rig)
    plan = rig.workflow.plan_edit(OWNER, ins_ref(reviewed), PROFILE_ID, {}, rig.selection, "silent")
    consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
    current = rig.workflow
    rig.workflow = AIWorkflow(
        rig.service, profiles=current.profiles, output_policies=current.output_policies,
        transport_policies=current.transport_policies,
        controlled_analysis_root=rig.service.media.root,
        controlled_edit_root=rig.service.media.root,
    )
    assert rig.workflow.store.read(OWNER, rig.project["project_id"])["edit_plans"] == [plan]
    task = rig.workflow.submit(OWNER, consent["consent_id"])
    assert task["state"] == "queued"
    rig.workflow.recover(OWNER)
    assert rig.workflow.get_task(OWNER, task["task_id"])["state"] == "interrupted"
    assert rig.workflow.submit(OWNER, consent["consent_id"])["task_id"] == task["task_id"]
    assert len(snapshot(rig)["tasks"]) == 2


@pytest.mark.parametrize("submit_unknown", [False, True])
def test_controlled_edit_boundaries_private_candidate_and_explicit_accept(
    rig, monkeypatch, make_transport, submit_unknown,
):
    isolated(rig, monkeypatch)
    before = source_snapshot(rig)
    task, consent = edit_task(rig)
    authority = EditAuthority(rig.workflow, OWNER)
    permit = authority.issue(task["task_id"])
    with pytest.raises(MediaIngestError):
        authority.issue(task["task_id"])
    events = []
    payload = json.dumps({
        "id": "interaction1", "object": "interaction", "model": MODEL_ID,
        "status": "completed", "steps": [{"type": "model_output", "content": [{
            "type": "video", "mime_type": "video/mp4",
            "data": base64.b64encode(SOURCE.read_bytes()).decode("ascii"),
        }]}],
    }).encode()

    def handler(request):
        events.append(request.method + " " + request.url.path)
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            return httpx.Response(200, headers={
                "x-goog-upload-url": "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1",
            })
        if request.url.path.endswith("/upload/v1beta/files/upload1"):
            assert request.content == rig.asset.storage_path.read_bytes()
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.url.path.endswith("/files/source1"):
            return httpx.Response(204) if request.method == "DELETE" else httpx.Response(
                200, json={"name": "files/source1", "state": "ACTIVE"},
            )
        if request.url == httpx.URL(INTERACTIONS_ENDPOINT):
            assert json.loads(request.content)["model"] == MODEL_ID
            return httpx.Response(503) if submit_unknown else httpx.Response(200, content=payload)
        raise AssertionError("unexpected mock request")

    def factory(context):
        current = rig.workflow.get_task(OWNER, context["task_id"])
        assert current["state"] == "uploading"
        assert current["upload_boundary"] == "possible"
        events.append("factory after durable upload boundary")
        return make_transport(
            "synthetic-ua3-key", client_factory=client_factory(handler), sleep=lambda _: None,
        )

    adapter = ControlledOmniEdit(
        authority, permit, transport_factory=factory,
        source_resolver=lambda _: rig.asset.storage_path.read_bytes(),
    )
    result = AIRunner(rig.workflow, adapter.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == ("submission_unknown" if submit_unknown else "completed")
    assert events[0] == "factory after durable upload boundary"
    assert sum(event == "POST /v1beta/interactions" for event in events) == 1
    assert sum(event == "DELETE /v1beta/files/source1" for event in events) == 1
    if submit_unknown:
        assert not snapshot(rig)["candidates"]
        assert source_snapshot(rig) == before
        assert rig.workflow.submit(OWNER, consent["consent_id"])["task_id"] == task["task_id"]
        assert sum(event == "POST /v1beta/interactions" for event in events) == 1
        return
    candidate = snapshot(rig)["candidates"][0]
    assert candidate["disposition"] == "private"
    assert candidate["facts"]["audio"] is None
    assert source_snapshot(rig) == before
    preview = rig.service.ai_candidates.preview_candidate(OWNER, candidate["candidate_id"])
    assert preview["candidate_id"] == candidate["candidate_id"]
    adopted = rig.service.ai_candidates.accept_candidate(
        OWNER, candidate["candidate_id"], candidate["revision"], rig.project["revision"],
    )
    assert adopted["project_id"] != rig.project["project_id"]
    assert source_snapshot(rig) == before
    assert rig.workflow.submit(OWNER, consent["consent_id"])["task_id"] == task["task_id"]


def test_factory_failure_after_durable_boundary_stays_unknown_and_never_retries(rig, monkeypatch):
    isolated(rig, monkeypatch)
    task, consent = edit_task(rig)
    authority = EditAuthority(rig.workflow, OWNER)
    calls = []

    def factory(context):
        assert rig.workflow.get_task(OWNER, context["task_id"])["upload_boundary"] == "possible"
        calls.append("factory")
        raise RuntimeError("synthetic factory failure")

    adapter = ControlledOmniEdit(
        authority, authority.issue(task["task_id"]), transport_factory=factory,
        source_resolver=lambda _: pytest.fail("no source read after factory failure"),
    )
    result = AIRunner(rig.workflow, adapter.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "upload_unknown" and calls == ["factory"]
    assert AIRunner(rig.workflow, adapter.callbacks()).run(OWNER, task["task_id"]) == result
    assert rig.workflow.submit(OWNER, consent["consent_id"])["task_id"] == task["task_id"]
    assert calls == ["factory"] and not snapshot(rig)["candidates"]
