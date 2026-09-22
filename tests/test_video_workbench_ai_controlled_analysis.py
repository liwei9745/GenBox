"""UA-2 synthetic admission tests; no account evidence or actual remote outputs."""

from copy import deepcopy
import time
from types import MappingProxyType

import pytest

from video_workbench.ai import records as r, understanding as u, validation as v
from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai.dispatcher import AIDispatcher
from video_workbench.ai.runner import AIRunner, FixtureCallbacks
from video_workbench.ai.views import AIViews
from video_workbench.media import MediaIngestError
from test_video_workbench_ai_lifecycle import (
    OWNER, UNDERSTAND_ID, PROFILE_ID, rig, make_plan, plan_ref, save, snapshot,
    source_snapshot,
)
from test_video_workbench_ai_understanding import install
from test_video_workbench_ai_understanding_rest import synthetic_envelope


def configure(rig, monkeypatch, *, level="documented", isolated=True):
    """Explicit fabricated eligibility evidence, not official account evidence."""
    install(rig.workflow, monkeypatch)
    monkeypatch.setattr(v, "EVIDENCE_REFS", MappingProxyType({
        "fixture_doc": "fixture", u.PROTOCOL_REF: level,
    }))
    flow = rig.workflow
    raw = flow.profiles[UNDERSTAND_ID]
    raw["evidence"].update(level=level, source_refs=[u.PROTOCOL_REF],
                           verified_scope="SYNTHETIC UA-2 admission test; NOT a real model result.")
    flow.transport_policies[UNDERSTAND_ID].update(
        profile_digest=r.make_value("profile", raw)["digest"], evidence_level=level,
    )
    rig.workflow = AIWorkflow(
        rig.service, profiles=flow.profiles, output_policies=flow.output_policies,
        transport_policies=flow.transport_policies,
        controlled_analysis_root=rig.service.media.root if isolated else None,
    )
    return rig.workflow


def queued(rig):
    plan = make_plan(rig)
    consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
    return rig.workflow.submit(OWNER, consent["consent_id"]), consent, plan


def controlled(rig, task, *, factory=None, permit=True):
    authority = u.AnalysisAuthority(rig.workflow, OWNER)
    token = authority.issue(task["task_id"]) if permit else object()
    calls = []

    def synthetic_factory():
        current = rig.workflow.get_task(OWNER, task["task_id"])
        assert current["state"] == "submitted"
        assert current["post_boundary"] == "possible"
        # This read uses the persisted snapshot, not an in-memory state flag.
        assert snapshot(rig)["tasks"][-1]["post_boundary"] == "possible"
        calls.append("factory")

        def send(raw):
            assert type(raw) is bytes
            calls.append("submit")
            return 200, r.canonical(synthetic_envelope())
        return send

    adapter = u.ControlledUnderstanding(
        authority, token, client_factory=factory or synthetic_factory,
    )
    return adapter, calls


@pytest.mark.parametrize("level", ["documented", "live_scoped"])
def test_scoped_disclosure_synthetic_review_accept_and_manual(rig, monkeypatch, level):
    configure(rig, monkeypatch, level=level)
    before = source_snapshot(rig)
    task, consent, plan = queued(rig)
    view = AIViews(rig.service)
    assert view.profiles(OWNER)["execution_mode"] == "controlled_live"
    review = view._plan_view(OWNER, "analysis", plan["analysis_id"])
    assert review["disclosure"]["execution_mode"] == "controlled_live"
    local, calls = controlled(rig, task)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "completed"
    assert calls == ["factory", "submit"] and local.submit_count == 1
    assert snapshot(rig)["instructions"][-1]["target_origin"] == "manual"
    accepted = rig.workflow.accept_analysis(OWNER, plan["analysis_id"], 1)
    assert accepted["target_origin"] == "analysis_reviewed"
    assert accepted["accepted_analysis"]["analysis_id"] == plan["analysis_id"]
    assert rig.workflow.accept_analysis(OWNER, plan["analysis_id"], 1) == accepted
    assert not snapshot(rig)["edit_plans"] and not snapshot(rig)["candidates"]
    assert len(snapshot(rig)["consents"]) == 1
    assert rig.workflow.submit(OWNER, consent["consent_id"]) == result
    assert AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"]) == result
    assert calls == ["factory", "submit"]
    manual = save(rig, 2, instruction_id=accepted["instruction_id"], target_description="Human correction.")
    assert manual["target_origin"] == "manual" and manual["accepted_analysis"] is None
    assert source_snapshot(rig) == before
    assert not local._prepared


def test_no_isolation_opt_in_hides_controlled_profiles(rig, monkeypatch):
    configure(rig, monkeypatch, isolated=False)
    profiles = AIViews(rig.service).profiles(OWNER)["profiles"]
    assert all(p["profile_id"] != UNDERSTAND_ID for p in profiles)
    with pytest.raises(MediaIngestError):
        make_plan(rig)
    with pytest.raises(AIContractError):
        u.AnalysisAuthority(rig.workflow, OWNER)


@pytest.mark.parametrize("key,value", [
    ("adapter_id", "other"), ("model_id", "other"),
    ("endpoint_revision", 1), ("capability_revision", 1),
    ("operation", "video_edit"),
])
def test_nonallowlisted_profiles_cannot_plan(rig, monkeypatch, key, value):
    configure(rig, monkeypatch)
    rig.workflow.profiles[UNDERSTAND_ID][key] = value
    with pytest.raises(MediaIngestError):
        make_plan(rig)


@pytest.mark.parametrize("key,value", [
    ("evidence_level", "fixture"), ("evidence_level", "live_scoped"),
    ("media_delivery", "none"), ("media_delivery", "separate_upload"),
])
def test_policy_must_match_whole_controlled_profile(rig, monkeypatch, key, value):
    configure(rig, monkeypatch)
    rig.workflow.transport_policies[UNDERSTAND_ID][key] = value
    with pytest.raises(MediaIngestError):
        make_plan(rig)
    assert not snapshot(rig)["analyses"]


def test_fixture_hooks_cannot_execute_controlled_profile(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    calls = []
    callbacks = FixtureCallbacks(submit=lambda *_: calls.append("submit"),
                                prepare=lambda *_: calls.append("prepare"))
    result = AIRunner(rig.workflow, callbacks).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached"
    assert result["state"] == "interrupted" and not calls


def test_missing_permission_rejects_before_factory_or_boundary(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task, permit=False)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


@pytest.mark.parametrize("failure", ["factory", "connection", "parser", "http"])
def test_uncertain_submission_no_retry_or_sensitive_error(rig, monkeypatch, failure, caplog):
    configure(rig, monkeypatch)
    task, consent, _ = queued(rig)
    calls = []
    secret = "SYNTHETIC_REMOTE_HANDLE_DO_NOT_EXPOSE"

    def factory():
        calls.append("factory")
        if failure == "factory":
            raise RuntimeError(secret)

        def send(raw):
            calls.append("submit")
            if failure == "connection":
                raise ConnectionError(secret)
            if failure == "parser":
                return 200, r.canonical({"error": secret})
            return 503, r.canonical(synthetic_envelope())
        return send

    local, _ = controlled(rig, task, factory=factory)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "submission_unknown"
    assert not snapshot(rig)["results"] and not snapshot(rig)["edit_plans"]
    once = list(calls)
    assert AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"]) == result
    assert rig.workflow.submit(OWNER, consent["consent_id"]) == result
    assert calls == once
    assert secret not in r.canonical(snapshot(rig)).decode() + caplog.text


def test_durable_write_failure_never_invokes_factory(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    original = rig.workflow._settle

    def fail_after_write(state, identity):
        original(state, identity)
        raise OSError("synthetic write acknowledgement lost")
    monkeypatch.setattr(rig.workflow, "_settle", fail_after_write)
    with pytest.raises(MediaIngestError):
        AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert not calls
    assert snapshot(rig)["tasks"][-1]["post_boundary"] == "possible"
    monkeypatch.setattr(rig.workflow, "_settle", original)
    rig.workflow.recover(OWNER)
    assert rig.workflow.get_task(OWNER, task["task_id"])["state"] == "submission_unknown"
    assert AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])["state"] == "submission_unknown"
    assert not calls


def test_short_subrange_rejected_without_factory(rig, monkeypatch):
    configure(rig, monkeypatch)
    rig.selection["source"]["source_out_us"] -= 1
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_direct_hook_cannot_bypass_active_durable_task(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    runner = AIRunner(rig.workflow, local.callbacks())
    state, _, submit, plan = runner._task(OWNER, task["task_id"])
    context = runner._context(task["task_id"], state, submit, plan)
    with pytest.raises(AIContractError):
        local.submit(context, None)
    with pytest.raises(AIContractError):
        with local.prepare(context):
            pass
    assert not calls


def test_expired_or_replaced_context_permit_fails_closed(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    monkeypatch.setattr(u.time, "monotonic", lambda: 10**15)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_unallowlisted_edit_admission_remains_closed_with_documented_output(rig, monkeypatch):
    configure(rig, monkeypatch)
    edit = rig.workflow.profiles[PROFILE_ID]
    edit["evidence"] = deepcopy(rig.workflow.profiles[UNDERSTAND_ID]["evidence"])
    with pytest.raises(MediaIngestError):
        make_plan(rig, operation="edit")
    output = deepcopy(rig.workflow.output_policies[PROFILE_ID])
    output["evidence_level"] = "documented"
    assert r.make_value("output_policy", output)["content"]["value"] == output
    rig.workflow.output_policies[PROFILE_ID] = output
    with pytest.raises(MediaIngestError):
        make_plan(rig, operation="edit")


def test_isolation_root_mismatch_rejected(rig, tmp_path):
    with pytest.raises(ValueError):
        AIWorkflow(rig.service, controlled_analysis_root=tmp_path)


def test_dispatcher_uses_prearmed_consent_once(rig, monkeypatch):
    configure(rig, monkeypatch)
    plan = make_plan(rig)
    consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
    authority = u.AnalysisAuthority(rig.workflow, OWNER)
    permit = authority.issue_consent(consent["consent_id"])
    with pytest.raises(AIContractError):
        authority.issue_consent(consent["consent_id"])
    calls = []

    def factory():
        calls.append("factory")
        assert snapshot(rig)["tasks"][0]["post_boundary"] == "possible"
        return lambda _: (200, r.canonical(synthetic_envelope()))

    local = u.ControlledUnderstanding(authority, permit, client_factory=factory)
    dispatcher = AIDispatcher(rig.service, local.callbacks())
    try:
        task = dispatcher.submit(OWNER, consent["consent_id"])
        deadline = time.monotonic() + 10
        while rig.workflow.get_task(OWNER, task["task_id"])["state"] not in r.TERMINAL:
            assert time.monotonic() < deadline
            time.sleep(.02)
        assert rig.workflow.get_task(OWNER, task["task_id"])["state"] == "completed"
        assert dispatcher.submit(OWNER, consent["consent_id"])["state"] == "completed"
        assert calls == ["factory"]
    finally:
        assert not dispatcher.close()


@pytest.mark.parametrize("hook", ["prepare", "submit", "upload", "poll", "download"])
def test_replaced_callbacks_rejected_before_injected_code(rig, monkeypatch, hook):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    values = dict(submit=local.submit, prepare=local.prepare)
    values[hook] = lambda *_: calls.append("bypass")
    result = AIRunner(rig.workflow, FixtureCallbacks(**values)).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_token_cannot_execute_another_task(rig, monkeypatch):
    configure(rig, monkeypatch)
    first, _, _ = queued(rig)
    local, calls = controlled(rig, first)
    assert AIRunner(rig.workflow, local.callbacks()).run(OWNER, first["task_id"])["state"] == "completed"
    second, _, _ = queued(rig)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, second["task_id"])
    assert result["post_boundary"] == "not_reached"
    assert calls == ["factory", "submit"]


def test_registry_change_revokes_old_context(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    rig.workflow.profiles[UNDERSTAND_ID]["disclosure"]["revision"] += 1
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_timeout_leaves_unknown_without_retry(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    calls = []

    def factory():
        calls.append(1)
        raise TimeoutError("synthetic timeout")

    local, _ = controlled(rig, task, factory=factory)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "submission_unknown"
    rig.workflow.recover(OWNER)
    assert AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"]) == result
    assert calls == [1]


def test_default_workflow_never_inherits_opt_in_or_profiles(rig, monkeypatch):
    configure(rig, monkeypatch)
    default = AIWorkflow(rig.service)
    assert default.controlled_analysis_root is None
    assert AIViews(rig.service).profiles(OWNER) == {"profiles": [], "execution_mode": "unavailable"}


def test_audio_source_rejected_before_factory(rig, monkeypatch):
    from test_video_workbench_ai_lifecycle import FIXTURES

    configure(rig, monkeypatch)
    imported = rig.service.import_files(
        OWNER, "ua2_audio", [("synthetic.mp4", (FIXTURES / "av-aac.mp4").read_bytes())],
    )
    asset = rig.service.asset(OWNER, imported["files"][0]["asset_id"])
    project = deepcopy(rig.project)
    project["asset_refs"] = [{
        "asset_id": asset.asset_id, "kind": "video", "digest": "sha256:" + asset.content_sha256,
    }]
    clip = project["tracks"][0]["clips"][0]
    clip.update(asset_id=asset.asset_id, source_out_us=asset.metadata.duration_us,
                duration_us=asset.metadata.duration_us)
    rig.project = rig.service.projects.save(OWNER, project["project_id"], project["revision"], project)
    rig.selection["expected_project_revision"] = rig.project["revision"]
    rig.selection["source"].update(asset_id=asset.asset_id, digest="sha256:" + asset.content_sha256,
                                  source_out_us=asset.metadata.duration_us)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_snapshot_policy_evidence_cannot_be_relabelled_fixture(rig, monkeypatch):
    configure(rig, monkeypatch)
    queued(rig)
    state = snapshot(rig)
    for entry in state["values"]:
        if entry["content"]["kind"] == "transport_policy":
            altered = deepcopy(entry["content"]["value"])
            altered["evidence_level"] = "fixture"
            replacement = r.make_value("transport_policy", altered)
            old = entry["digest"]
            entry.update(replacement)
            for plan in state["analyses"]:
                if plan["binding"]["transport_policy_digest"] == old:
                    plan["binding"]["transport_policy_digest"] = entry["digest"]
    with pytest.raises(MediaIngestError):
        r.validate_snapshot(state, rig.project["project_id"])


def test_old_fixture_snapshot_remains_byte_identical(rig, monkeypatch):
    from test_video_workbench_ai_records import analysis_snapshot, PROJECT

    before = analysis_snapshot()
    encoded = r.canonical(before)
    configure(rig, monkeypatch)
    assert r.canonical(r.validate_snapshot(r.decode(encoded), PROJECT)) == encoded


def test_missing_evidence_on_rollback_fails_without_migration(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    path = rig.workflow.store._path(rig.project["project_id"])
    before = path.read_bytes()
    refs = v.EVIDENCE_REFS
    monkeypatch.setattr(v, "EVIDENCE_REFS", MappingProxyType({"fixture_doc": "fixture"}))
    with pytest.raises(MediaIngestError):
        rig.workflow.store.read(OWNER, rig.project["project_id"])
    assert path.read_bytes() == before
    monkeypatch.setattr(v, "EVIDENCE_REFS", refs)
    assert rig.workflow.store.read(OWNER, rig.project["project_id"])["tasks"][-1]["task_id"] == task["task_id"]
    assert path.read_bytes() == before


def test_grant_cannot_follow_a_different_workflow(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    old = rig.workflow
    other = AIWorkflow(
        rig.service, profiles=old.profiles, transport_policies=old.transport_policies,
        output_policies=old.output_policies, controlled_analysis_root=rig.service.media.root,
    )
    result = AIRunner(other, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_grant_cannot_follow_a_changed_isolation_root(rig, monkeypatch, tmp_path):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    rig.workflow.controlled_analysis_root = tmp_path
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_expired_consent_does_not_invoke_factory(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    rig.clock[0] = "2026-09-21T00:00:00Z"
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_cancel_after_preparation_never_calls_factory(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    boundary = AIRunner._boundary

    def cancel(runner, owner, identity, stage, resources):
        assert local._prepared
        rig.workflow.cancel(owner, identity)
        return boundary(runner, owner, identity, stage, resources)

    monkeypatch.setattr(AIRunner, "_boundary", cancel)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "cancelled"
    assert result["post_boundary"] == "not_reached" and not calls


def test_forged_profile_digest_never_calls_factory(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    local, calls = controlled(rig, task)
    build = u.build_request

    def tamper(context, source):
        context["plan"]["binding"]["profile_digest"] = "sha256:" + "0" * 64
        return build(context, source)

    monkeypatch.setattr(u, "build_request", tamper)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["post_boundary"] == "not_reached" and not calls


def test_late_synchronous_return_is_unknown_not_success(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    calls = []
    clock = [100.0]
    monkeypatch.setattr(u.time, "monotonic", lambda: clock[0])

    def factory():
        calls.append(1)

        def send(_):
            clock[0] += u.MAX_SECONDS + 1
            return 200, r.canonical(synthetic_envelope())
        return send

    local, _ = controlled(rig, task, factory=factory)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "submission_unknown" and not snapshot(rig)["results"]
    assert calls == [1]
