"""Offline L3 dispatch boundaries on real L2 tasks and owned temporary storage."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
import threading

import pytest

from video_workbench.ai import records, runner, store
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai.runner import AIRunner, FixtureCallbacks, FixtureReceipt
from video_workbench.assets import AssetService
from video_workbench.projects import schema
from test_video_workbench_ai_lifecycle import (
    OWNER, PROFILE_ID, UNDERSTAND_ID, change_bound_input, make_plan, plan_ref,
    rejected, rig, save, snapshot, source_snapshot,
)


def output():
    return {
        "target_description": "The jacket is green.", "ambiguity": "none",
        "changes": [{"target": "jacket", "property": "clothing", "instruction": "Make it green."}],
        "preserve": [{"target": "face", "property": "identity"}], "unresolved": [],
    }


def queued(rig, mode="none", operation="analysis"):
    profile_id = UNDERSTAND_ID if operation == "analysis" else PROFILE_ID
    rig.workflow.transport_policies[profile_id]["media_delivery"] = mode
    plan = make_plan(rig, operation)
    granted = rig.workflow.grant_consent(
        OWNER, plan_ref(plan), ["submit"] if mode == "none" else ["upload", "submit"],
    )
    task = rig.workflow.submit(OWNER, granted["consent_id"])
    return task, granted, plan


def boundaries(rig, identity):
    task = rig.workflow.get_task(OWNER, identity)
    return task["state"], task["upload_boundary"], task["post_boundary"]


def settle_draft(rig, **changes):
    draft = snapshot(rig)
    task = draft["tasks"][0]
    task.update(changes, revision=task["revision"] + 1)
    return rig.workflow.store.commit(
        OWNER, rig.project["project_id"], draft["store_revision"], draft,
    )


@pytest.mark.parametrize("mode", ["none", "inline_post", "separate_upload"])
def test_sync_analysis_commits_boundaries_before_calls_and_exact_result(rig, mode):
    task, granted, plan = queued(rig, mode)
    before = source_snapshot(rig)
    calls = []
    upload_receipt = object()

    def upload(context):
        calls.append(("upload", boundaries(rig, task["task_id"])))
        assert context["compiled_instruction"] == records.canonical({
            "operation": "video_understand", **{
                key: snapshot(rig)["instructions"][0][key] for key in (
                    "user_instruction", "preset_id", "target_description", "changes", "preserve", "unresolved",
                )
            },
        }).decode()
        return upload_receipt

    def submit(context, receipt):
        calls.append(("submit", boundaries(rig, task["task_id"])))
        assert set(context) == {
            "task_id", "operation", "compiled_instruction", "plan", "profile", "idempotency_key",
        }
        assert context["plan"] == plan
        assert context["profile"] == rig.workflow.profiles[UNDERSTAND_ID]
        assert context["operation"] == "analysis"
        assert receipt is (upload_receipt if mode == "separate_upload" else None)
        context["plan"]["binding"]["source"]["digest"] = "caller mutation"
        return FixtureReceipt("complete", result=output())

    executor = AIRunner(rig.workflow, FixtureCallbacks(submit=submit, upload=upload))
    finished = executor.run(OWNER, task["task_id"])
    assert finished["state"] == "completed"
    expected_upload = "none" if mode == "none" else "possible" if mode == "inline_post" else "confirmed"
    expected = [("submit", ("submitted", expected_upload, "possible"))]
    if mode == "separate_upload":
        expected.insert(0, ("upload", ("uploading", "possible", "not_reached")))
    assert calls == expected
    committed = snapshot(rig)
    result = committed["results"][0]
    assert {key: result[key] for key in output()} == output()
    assert result["plan"] == plan_ref(plan)
    assert schema.timestamp(result["expires_at"]) - schema.timestamp(result["created_at"]) == timedelta(hours=24)
    assert finished["result_ref"] == {"kind": "analysis", "id": plan["analysis_id"], "revision": 1}
    assert committed["metadata_reservations"] == []
    assert executor.run(OWNER, task["task_id"]) == finished
    assert rig.workflow.submit(OWNER, granted["consent_id"]) == finished
    assert rig.workflow.cancel(OWNER, task["task_id"]) == finished
    rig.workflow.recover(OWNER)
    assert snapshot(rig) == committed
    assert source_snapshot(rig) == before
    assert len(calls) == len(expected)
    assert rig.service._ai_active == {}


@pytest.mark.parametrize("mode", ["none", "inline_post", "separate_upload"])
def test_async_analysis_polls_and_downloads_without_rechecking_expired_consent(rig, mode):
    task, _, _ = queued(rig, mode)
    calls = []
    handle = object()
    raw_result = object()

    def submit(context, receipt):
        calls.append("submit")
        rig.clock[0] = "2026-09-21T00:00:00Z"
        return FixtureReceipt("pending", handle=handle)

    def poll(context, received):
        assert received is handle
        assert boundaries(rig, task["task_id"])[2] == "confirmed"
        calls.append("poll")
        return FixtureReceipt("pending", handle=handle) if calls.count("poll") == 1 else FixtureReceipt(
            "complete", result=raw_result,
        )

    def download(context, received):
        assert received is raw_result
        calls.append("download")
        return output()

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        submit=submit, upload=lambda _: None, poll=poll, download=download,
    ))
    assert executor.run(OWNER, task["task_id"])["state"] == "completed"
    assert calls == ["submit", "poll", "poll", "download"]
    assert b"object at" not in records.canonical(snapshot(rig))


@pytest.mark.parametrize("operation", ["analysis", "edit"])
@pytest.mark.parametrize("mode,stage,expected", [
    ("separate_upload", "upload", "upload_unknown"),
    ("separate_upload", "submit", "submission_unknown"),
    ("inline_post", "submit", "submission_unknown"),
    ("none", "submit", "submission_unknown"),
    ("none", "poll", "submission_unknown"),
    ("none", "download", "submission_unknown"),
])
def test_ambiguous_callback_never_retries_or_fabricates_results(rig, operation, mode, stage, expected):
    task, _, _ = queued(rig, mode, operation)
    calls = []

    def invoke(name, value):
        calls.append(name)
        if name == stage:
            raise RuntimeError("PRIVATE_SYNTHETIC_PROVIDER_FAILURE")
        return value

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        upload=lambda _: invoke("upload", None),
        submit=lambda *_: invoke("submit", FixtureReceipt("pending", handle=object())),
        poll=lambda *_: invoke("poll", FixtureReceipt("complete", result=object())),
        download=lambda *_: invoke("download", output()),
    ))
    finished = executor.run(OWNER, task["task_id"])
    assert finished["state"] == expected and finished["result_ref"] is None
    assert calls.count("submit") <= 1 and calls.count("upload") <= 1
    before = deepcopy(calls)
    committed = snapshot(rig)
    assert committed["results"] == committed["candidates"] == committed["metadata_reservations"] == []
    assert b"PRIVATE_SYNTHETIC" not in records.canonical(committed)
    if operation == "edit":
        assert committed["materializations"][0]["reserved_bytes"] == records.MEDIA_RESERVATION
        assert committed["materializations"][0]["state"] == "quarantined"
    assert executor.run(OWNER, task["task_id"]) == finished
    assert rig.workflow.cancel(OWNER, task["task_id"]) == finished
    rig.workflow.recover(OWNER)
    assert snapshot(rig) == committed and calls == before


@pytest.mark.parametrize("mode", ["none", "inline_post", "separate_upload"])
def test_proven_rejection_is_terminal_failed_and_never_retried(rig, mode):
    task, _, _ = queued(rig, mode)
    calls = []

    def submit(*_):
        calls.append("submit")
        return FixtureReceipt("rejected", reason_code="unsupported_capability")

    executor = AIRunner(rig.workflow, FixtureCallbacks(submit=submit, upload=lambda _: None))
    finished = executor.run(OWNER, task["task_id"])
    assert finished["state"] == "failed" and finished["reason_code"] == "unsupported_capability"
    assert executor.run(OWNER, task["task_id"]) == finished
    assert calls == ["submit"]


@pytest.mark.parametrize("receipt", [
    None, {}, FixtureReceipt("unrecognized"), FixtureReceipt("pending"),
    FixtureReceipt([]), FixtureReceipt({}), FixtureReceipt(True),
    FixtureReceipt("rejected", reason_code=[]), FixtureReceipt("rejected", reason_code={}),
    FixtureReceipt("rejected", reason_code="PRIVATE_PROVIDER_CODE"),
    FixtureReceipt("complete", handle="private handle", result=output()),
])
def test_invalid_receipt_is_unknown_not_a_success_or_retry(rig, receipt):
    task, _, _ = queued(rig)
    calls = []

    def submit(*_):
        calls.append("submit")
        return receipt

    executor = AIRunner(rig.workflow, FixtureCallbacks(submit=submit))
    finished = executor.run(OWNER, task["task_id"])
    assert finished["state"] == "submission_unknown"
    assert snapshot(rig)["results"] == []
    assert executor.run(OWNER, task["task_id"]) == finished
    assert calls == ["submit"]


def test_poll_rejection_after_confirmed_submission_cannot_claim_no_operation(rig):
    task, _, _ = queued(rig)
    calls = []

    def submit(*_):
        calls.append("submit")
        return FixtureReceipt("pending", handle=object())

    def poll(*_):
        calls.append("poll")
        return FixtureReceipt("rejected", reason_code="unsupported_capability")

    executor = AIRunner(rig.workflow, FixtureCallbacks(submit=submit, poll=poll))
    finished = executor.run(OWNER, task["task_id"])
    assert finished["state"] == "submission_unknown" and finished["post_boundary"] == "confirmed"
    assert executor.run(OWNER, task["task_id"]) == finished
    assert calls == ["submit", "poll"]
    assert snapshot(rig)["results"] == []


@pytest.mark.parametrize("bad", [None, {}, {**output(), "raw_reply": "private"}, {**output(), "ambiguity": "unknown"}])
def test_received_invalid_analysis_is_failed_not_unknown(rig, bad):
    task, _, _ = queued(rig)
    executor = AIRunner(rig.workflow, FixtureCallbacks(
        submit=lambda *_: FixtureReceipt("complete", result=bad),
    ))
    finished = executor.run(OWNER, task["task_id"])
    assert finished["state"] == "failed" and finished["reason_code"] == "invalid_result"
    assert finished["post_boundary"] == "confirmed"
    assert snapshot(rig)["results"] == []


@pytest.mark.parametrize("mode", ["none", "inline_post", "separate_upload"])
def test_cancel_before_run_prevents_every_callback(rig, mode):
    task, _, _ = queued(rig, mode)
    finished = rig.workflow.cancel(OWNER, task["task_id"])
    assert finished["state"] == "cancelled"
    calls = []
    executor = AIRunner(rig.workflow, FixtureCallbacks(
        submit=lambda *_: calls.append("submit"), upload=lambda _: calls.append("upload"),
    ))
    assert executor.run(OWNER, task["task_id"]) == finished
    assert calls == [] and snapshot(rig)["metadata_reservations"] == []


@pytest.mark.parametrize("stage,raises,expected", [
    ("upload", False, "cancelled"), ("upload", True, "upload_unknown"),
    ("submit", False, "submission_unknown"), ("submit", True, "submission_unknown"),
    ("poll", False, "submission_unknown"), ("download", False, "submission_unknown"),
])
def test_cancel_during_callback_records_request_and_blocks_further_calls(rig, stage, raises, expected):
    task, _, _ = queued(rig, "separate_upload")
    calls = []
    observed = []

    def invoke(name, value):
        calls.append(name)
        if name == stage:
            requested = rig.workflow.cancel(OWNER, task["task_id"])
            observed.append(requested)
            assert requested["cancel_requested"] and requested["state"] not in records.TERMINAL
            if raises:
                raise RuntimeError("Synthetic ambiguous cancellation")
        return value

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        upload=lambda _: invoke("upload", None),
        submit=lambda *_: invoke("submit", FixtureReceipt("pending", handle=object())),
        poll=lambda *_: invoke("poll", FixtureReceipt("complete", result=output())),
        download=lambda *_: invoke("download", output()),
    ))
    finished = executor.run(OWNER, task["task_id"])
    assert len(observed) == 1 and finished["state"] == expected
    assert finished["cancel_requested"]
    assert calls == ["upload", "submit", "poll", "download"][:["upload", "submit", "poll", "download"].index(stage) + 1]
    assert snapshot(rig)["results"] == snapshot(rig)["metadata_reservations"] == []


@pytest.mark.parametrize("change", ["expiry", "project", "instruction", "source", "profile", "transport"])
@pytest.mark.parametrize("stage", ["before_run", "after_upload"])
def test_each_dispatch_boundary_revalidates_without_new_submit(rig, change, stage):
    task, _, _ = queued(rig, "separate_upload")
    calls = []

    def mutate():
        if change == "expiry":
            rig.clock[0] = "2026-09-20T00:05:00Z"
        else:
            change_bound_input(rig, change)

    def upload(_):
        calls.append("upload")
        mutate()

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        upload=upload, submit=lambda *_: calls.append("submit"),
    ))
    if stage == "before_run":
        mutate()
    finished = executor.run(OWNER, task["task_id"])
    assert finished["state"] == "interrupted"
    assert finished["post_boundary"] == "not_reached"
    assert calls == (["upload"] if stage == "after_upload" else [])
    assert len(snapshot(rig)["submits"]) == 1


def test_concurrent_runner_objects_share_one_dispatch_permit(rig):
    task, _, _ = queued(rig)
    entered, release = threading.Event(), threading.Event()
    calls = []

    def submit(*_):
        calls.append("submit")
        entered.set()
        assert release.wait(5)
        return FixtureReceipt("complete", result=output())

    callbacks = FixtureCallbacks(submit=submit)
    first, second = AIRunner(rig.workflow, callbacks), AIRunner(rig.workflow, callbacks)
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(first.run, OWNER, task["task_id"])
        try:
            assert entered.wait(5)
            assert second.run(OWNER, task["task_id"])["state"] == "submitted"
            rig.workflow.recover(OWNER)
            assert boundaries(rig, task["task_id"])[0] == "submitted"
        finally:
            release.set()
        assert running.result(timeout=5)["state"] == "completed"
    assert calls == ["submit"]


@pytest.mark.parametrize("limit", ["attempts", "time", "lost_handle"])
def test_polling_is_bounded_and_never_resubmits(rig, monkeypatch, limit):
    task, _, _ = queued(rig)
    calls = []
    ticks = [0]
    monkeypatch.setattr(runner.time, "monotonic", lambda: ticks[0])

    def poll(*_):
        calls.append("poll")
        if limit == "time":
            ticks[0] = 600
        return FixtureReceipt("pending", handle=object())

    def submit(*_):
        calls.append("submit")
        return FixtureReceipt("pending", handle=object())

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        submit=submit, poll=None if limit == "lost_handle" else poll,
    ))
    assert executor.run(OWNER, task["task_id"])["state"] == "submission_unknown"
    assert calls.count("submit") == 1
    assert calls.count("poll") == {"attempts": 60, "time": 1, "lost_handle": 0}[limit]


@pytest.mark.parametrize("mode,state,upload,post,expected", [
    ("none", "queued", "none", "not_reached", "interrupted"),
    ("separate_upload", "uploading", "possible", "not_reached", "upload_unknown"),
    ("separate_upload", "uploading", "confirmed", "not_reached", "interrupted"),
    ("none", "submitted", "none", "possible", "submission_unknown"),
    ("inline_post", "submitted", "possible", "possible", "submission_unknown"),
    ("separate_upload", "submitted", "confirmed", "possible", "submission_unknown"),
    ("none", "polling", "none", "confirmed", "submission_unknown"),
    ("inline_post", "downloading", "confirmed", "confirmed", "submission_unknown"),
])
def test_fresh_service_recovers_durable_boundary_without_callbacks(rig, mode, state, upload, post, expected):
    task, _, _ = queued(rig, mode)
    if mode == "separate_upload" and state != "queued":
        settle_draft(rig, state="uploading", upload_boundary="possible")
        if upload == "confirmed":
            settle_draft(rig, upload_boundary="confirmed")
    if post != "not_reached":
        settle_draft(rig, state="submitted", upload_boundary=(
            "possible" if mode == "inline_post" else upload), post_boundary="possible")
    if state in {"polling", "downloading"}:
        settle_draft(rig, state=state, upload_boundary=upload, post_boundary=post)
    rig.service.close()
    reopened = AssetService(rig.service.media.root, rig.service.gallery, rig.service.videos)
    try:
        flow = AIWorkflow(reopened, profiles=rig.workflow.profiles,
                          transport_policies=rig.workflow.transport_policies,
                          output_policies=rig.workflow.output_policies)
        recovered = flow.get_task(OWNER, task["task_id"])
        assert recovered["state"] == expected
        assert recovered["upload_boundary"] == upload and recovered["post_boundary"] == post
        calls = []
        executor = AIRunner(flow, FixtureCallbacks(submit=lambda *_: calls.append("submit")))
        assert executor.run(OWNER, task["task_id"]) == recovered
        assert flow.cancel(OWNER, task["task_id"]) == recovered
        before = flow.store.read(OWNER, rig.project["project_id"])
        flow.recover(OWNER)
        assert flow.store.read(OWNER, rig.project["project_id"]) == before
        assert before["metadata_reservations"] == [] and calls == []
    finally:
        reopened.close()


@pytest.mark.parametrize("fault", ["replace", "after_replace"])
@pytest.mark.parametrize("mode", ["none", "inline_post", "separate_upload"])
def test_failed_or_uncertain_boundary_commit_dispatches_zero_callbacks(rig, monkeypatch, fault, mode):
    task, _, _ = queued(rig, mode)
    calls = []

    def failure(*_):
        raise OSError("PRIVATE_SYNTHETIC_COMMIT_FAILURE")

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        submit=lambda *_: calls.append("submit"), upload=lambda _: calls.append("upload"),
    ))
    with monkeypatch.context() as patch:
        if fault == "replace":
            patch.setattr(store.os, "replace", failure)
        else:
            patch.setattr(rig.workflow.store, "_sync_directory", failure)
        rejected(executor.run, OWNER, task["task_id"], codes=("disk_space", "conflict"))
    assert calls == [] and rig.service._ai_active == {}
    rig.workflow.recover(OWNER)
    expected = "interrupted" if fault == "replace" else (
        "upload_unknown" if mode == "separate_upload" else "submission_unknown")
    assert rig.workflow.get_task(OWNER, task["task_id"])["state"] == expected
    assert snapshot(rig)["metadata_reservations"] == []


def test_run_cancel_recover_enforce_owner_before_callbacks(rig):
    task, _, _ = queued(rig)
    calls = []
    executor = AIRunner(rig.workflow, FixtureCallbacks(submit=lambda *_: calls.append("submit")))
    before = snapshot(rig)
    rejected(executor.run, "other-owner", task["task_id"], codes=("forbidden",))
    rejected(rig.workflow.cancel, "other-owner", task["task_id"], codes=("forbidden",))
    rejected(rig.workflow.recover, "other-owner", codes=("forbidden",))
    assert snapshot(rig) == before and calls == []


@pytest.mark.parametrize("mode", ["none", "inline_post", "separate_upload"])
def test_source_lease_spans_every_callback_and_releases_at_terminal(rig, mode):
    task, _, _ = queued(rig, mode)
    calls = []

    def observe(name, value):
        assert rig.service.runtime.leased(rig.asset.storage_path)
        calls.append(name)
        return value

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        upload=lambda _: observe("upload", None),
        submit=lambda *_: observe("submit", FixtureReceipt("pending", handle=object())),
        poll=lambda *_: observe("poll", FixtureReceipt("complete", result=output())),
        download=lambda *_: observe("download", output()),
    ))
    assert not rig.service.runtime.leased(rig.asset.storage_path)
    assert executor.run(OWNER, task["task_id"])["state"] == "completed"
    assert calls == (["upload"] if mode == "separate_upload" else []) + ["submit", "poll", "download"]
    assert not rig.service.runtime.leased(rig.asset.storage_path)


@pytest.mark.parametrize("stage,expected", [("upload", "cancelled"), ("submit", "submission_unknown")])
def test_other_thread_can_cancel_inflight_callback_without_dispatching_again(rig, stage, expected):
    task, _, _ = queued(rig, "separate_upload")
    entered, release = threading.Event(), threading.Event()
    calls = []

    def invoke(name, result):
        calls.append(name)
        if name == stage:
            entered.set()
            assert release.wait(5)
        return result

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        upload=lambda _: invoke("upload", None),
        submit=lambda *_: invoke("submit", FixtureReceipt("complete", result=output())),
    ))
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(executor.run, OWNER, task["task_id"])
        try:
            assert entered.wait(5)
            requested = rig.workflow.cancel(OWNER, task["task_id"])
            assert requested["cancel_requested"] and requested["state"] not in records.TERMINAL
            assert rig.workflow.cancel(OWNER, task["task_id"]) == requested
        finally:
            release.set()
        finished = running.result(timeout=5)
    assert finished["state"] == expected
    assert calls == (["upload"] if stage == "upload" else ["upload", "submit"])
    assert snapshot(rig)["results"] == []
    assert not rig.service.runtime.leased(rig.asset.storage_path)


@pytest.mark.parametrize("fault", ["replace", "after_replace"])
def test_post_boundary_commit_failure_after_confirmed_upload_cannot_dispatch_post(rig, monkeypatch, fault):
    task, _, _ = queued(rig, "separate_upload")
    calls = []
    original = rig.workflow._settle

    def failed_settle(draft, identity):
        if draft["tasks"][0]["post_boundary"] == "possible":
            def fail(*_):
                raise OSError("Synthetic POST publication failure")

            with monkeypatch.context() as patch:
                if fault == "replace":
                    patch.setattr(store.os, "replace", fail)
                else:
                    patch.setattr(rig.workflow.store, "_sync_directory", fail)
                return original(draft, identity)
        return original(draft, identity)

    monkeypatch.setattr(rig.workflow, "_settle", failed_settle)
    executor = AIRunner(rig.workflow, FixtureCallbacks(
        upload=lambda _: calls.append("upload"), submit=lambda *_: calls.append("submit"),
    ))
    rejected(executor.run, OWNER, task["task_id"], codes=("disk_space", "conflict"))
    assert calls == ["upload"]
    monkeypatch.setattr(rig.workflow, "_settle", original)
    rig.workflow.recover(OWNER)
    finished = rig.workflow.get_task(OWNER, task["task_id"])
    assert finished["state"] == ("interrupted" if fault == "replace" else "submission_unknown")
    assert finished["upload_boundary"] == "confirmed"
    assert snapshot(rig)["metadata_reservations"] == []


@pytest.mark.parametrize("terminal", [
    "completed", "failed", "cancelled", "interrupted", "upload_unknown", "submission_unknown",
])
def test_fresh_service_preserves_all_terminal_states_byte_for_byte(rig, terminal):
    mode = "separate_upload" if terminal == "upload_unknown" else "none"
    task, _, _ = queued(rig, mode)
    calls = []

    def submit(*_):
        calls.append("submit")
        if terminal == "submission_unknown":
            raise RuntimeError("Synthetic submission ambiguity")
        return FixtureReceipt("rejected", reason_code="invalid_request") if terminal == "failed" else FixtureReceipt(
            "complete", result=output(),
        )

    def upload(_):
        calls.append("upload")
        raise RuntimeError("Synthetic upload ambiguity")

    executor = AIRunner(rig.workflow, FixtureCallbacks(submit=submit, upload=upload))
    if terminal == "cancelled":
        rig.workflow.cancel(OWNER, task["task_id"])
    elif terminal == "interrupted":
        rig.workflow.recover(OWNER)
    else:
        executor.run(OWNER, task["task_id"])
    finished = rig.workflow.get_task(OWNER, task["task_id"])
    assert finished["state"] == terminal
    state_path = rig.workflow.store._path(rig.project["project_id"])
    original = state_path.read_bytes()
    original_calls = list(calls)
    rig.service.close()
    reopened = AssetService(rig.service.media.root, rig.service.gallery, rig.service.videos)
    try:
        flow = reopened.ai_workflow
        assert flow.get_task(OWNER, task["task_id"]) == finished
        assert AIRunner(flow, FixtureCallbacks(submit=submit, upload=upload)).run(
            OWNER, task["task_id"],
        ) == finished
        assert flow.cancel(OWNER, task["task_id"]) == finished
        flow.recover(OWNER)
        assert state_path.read_bytes() == original and calls == original_calls
    finally:
        reopened.close()


@pytest.mark.parametrize("consent_timing", ["upfront", "after_terminal"])
@pytest.mark.parametrize("outcome", ["completed", "failed", "submission_unknown"])
def test_second_consent_cannot_execute_analysis_plan_again_but_new_plan_can(rig, consent_timing, outcome):
    task, first_consent, plan = queued(rig)
    second_consent = None
    if consent_timing == "upfront":
        second_consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["submit"])
    calls = []

    def submit(context, _):
        calls.append(context["plan"]["analysis_id"])
        if len(calls) == 1:
            if outcome == "failed":
                return FixtureReceipt("rejected", reason_code="invalid_request")
            if outcome == "submission_unknown":
                raise RuntimeError("Synthetic ambiguous first analysis")
        return FixtureReceipt("complete", result=output())

    executor = AIRunner(rig.workflow, FixtureCallbacks(submit=submit))
    finished = executor.run(OWNER, task["task_id"])
    assert finished["state"] == outcome
    if consent_timing == "after_terminal":
        second_consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["submit"])
    before = snapshot(rig)
    rejected(rig.workflow.submit, OWNER, second_consent["consent_id"], codes=("conflict",))
    assert snapshot(rig) == before
    assert rig.workflow.submit(OWNER, first_consent["consent_id"]) == finished
    assert executor.run(OWNER, task["task_id"]) == finished
    assert calls == [plan["analysis_id"]]
    assert len(before["submits"]) == len(before["tasks"]) == 1

    next_plan = make_plan(rig, instruction=before["instructions"][0])
    assert next_plan["analysis_id"] != plan["analysis_id"]
    granted = rig.workflow.grant_consent(OWNER, plan_ref(next_plan), ["submit"])
    next_task = rig.workflow.submit(OWNER, granted["consent_id"])
    assert executor.run(OWNER, next_task["task_id"])["state"] == "completed"
    assert calls == [plan["analysis_id"], next_plan["analysis_id"]]
    assert len(snapshot(rig)["submits"]) == len(snapshot(rig)["tasks"]) == 2


def test_snapshot_closure_rejects_two_submits_for_one_analysis_plan(rig):
    task, _, plan = queued(rig)
    second_consent = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["submit"])
    executor = AIRunner(rig.workflow, FixtureCallbacks(
        submit=lambda *_: FixtureReceipt("complete", result=output()),
    ))
    assert executor.run(OWNER, task["task_id"])["state"] == "completed"
    draft = snapshot(rig)
    assert records.validate_snapshot(draft, rig.project["project_id"]) == draft
    second_submit = deepcopy(draft["submits"][0])
    second_submit.update(
        submit_id="sub_" + "e" * 32, task_id="task_" + "e" * 32,
        consent_id=second_consent["consent_id"], idempotency_key="idem_" + "e" * 32,
    )
    second_task = deepcopy(task)
    second_task.update(task_id=second_submit["task_id"], submit_id=second_submit["submit_id"])
    draft["submits"].append(second_submit)
    draft["tasks"].append(second_task)
    draft["metadata_reservations"].append({
        "operation_id": second_task["task_id"], "reserved_bytes": records.TASK_RESERVATION,
        "reserved_records": 16,
    })
    rejected(records.validate_snapshot, draft, rig.project["project_id"])


@pytest.mark.parametrize("fault", ["replace", "after_replace"])
@pytest.mark.parametrize("phase", ["upload_confirmation", "receipt_confirmation", "final_result"])
def test_confirmation_and_result_commit_faults_recover_without_redispatch(rig, monkeypatch, fault, phase):
    mode = "separate_upload" if phase == "upload_confirmation" else "none"
    task, _, plan = queued(rig, mode)
    original_settle = rig.workflow._settle
    calls = []
    faults = []

    def guarded_settle(draft, identity):
        current = draft["tasks"][0]
        target = {
            "upload_confirmation": current["state"] == "uploading" and current["upload_boundary"] == "confirmed",
            "receipt_confirmation": current["state"] == "polling",
            "final_result": current["state"] == "completed",
        }[phase]
        if target:
            faults.append(phase)

            def fail(*_):
                raise OSError("Synthetic confirmation durability failure")

            with monkeypatch.context() as patch:
                if fault == "replace":
                    patch.setattr(store.os, "replace", fail)
                else:
                    patch.setattr(rig.workflow.store, "_sync_directory", fail)
                return original_settle(draft, identity)
        return original_settle(draft, identity)

    def upload(_):
        calls.append("upload")

    def submit(*_):
        calls.append("submit")
        return FixtureReceipt("pending", handle=object()) if phase == "receipt_confirmation" else FixtureReceipt(
            "complete", result=output(),
        )

    executor = AIRunner(rig.workflow, FixtureCallbacks(
        upload=upload, submit=submit,
        poll=lambda *_: calls.append("poll"), download=None if phase == "final_result" else (
            lambda *_: calls.append("download")),
    ))
    monkeypatch.setattr(rig.workflow, "_settle", guarded_settle)
    rejected(executor.run, OWNER, task["task_id"], codes=("disk_space", "conflict"))
    assert faults == [phase]
    assert calls == (["upload"] if phase == "upload_confirmation" else ["submit"])
    assert rig.service._ai_active == {}
    assert not rig.service.runtime.leased(rig.asset.storage_path)
    rig.service.close()
    reopened = AssetService(rig.service.media.root, rig.service.gallery, rig.service.videos)
    try:
        flow = reopened.ai_workflow
        recovered = flow.get_task(OWNER, task["task_id"])
        if phase == "upload_confirmation":
            expected = "upload_unknown" if fault == "replace" else "interrupted"
        elif phase == "final_result" and fault == "after_replace":
            expected = "completed"
        else:
            expected = "submission_unknown"
        assert recovered["state"] == expected
        restored = flow.store.read(OWNER, rig.project["project_id"])
        if expected == "completed":
            assert recovered["result_ref"] == {"kind": "analysis", "id": plan["analysis_id"], "revision": 1}
            assert {key: restored["results"][0][key] for key in output()} == output()
        else:
            assert recovered["result_ref"] is None and restored["results"] == []
        assert restored["metadata_reservations"] == []
        assert AIRunner(flow, executor.callbacks).run(OWNER, task["task_id"]) == recovered
        assert calls == (["upload"] if phase == "upload_confirmation" else ["submit"])
        assert flow.store.read(OWNER, rig.project["project_id"]) == restored
    finally:
        reopened.close()


def test_unrelated_write_cannot_spend_reserved_result_settlement_headroom(rig, monkeypatch):
    task, _, _ = queued(rig)
    initial = snapshot(rig)
    reservation = initial["metadata_reservations"][0]
    maximum_bytes = len(records.canonical(initial)) + reservation["reserved_bytes"]
    maximum_records = sum(len(initial[key]) for key in records.COLLECTIONS) + reservation["reserved_records"]
    monkeypatch.setattr(records, "MAX_SNAPSHOT_BYTES", maximum_bytes)
    monkeypatch.setattr(records, "MAX_ROOT_BYTES", maximum_bytes)
    monkeypatch.setattr(records, "MAX_RECORDS", maximum_records)
    calls = []

    def submit(*_):
        calls.append("submit")
        before = snapshot(rig)
        rejected(save, rig, user_instruction="Unrelated instruction must not consume settlement slots.",
                 codes=("invalid_request", "disk_space"))
        assert snapshot(rig) == before
        return FixtureReceipt("complete", result=output())

    finished = AIRunner(rig.workflow, FixtureCallbacks(submit=submit)).run(OWNER, task["task_id"])
    assert finished["state"] == "completed" and calls == ["submit"]
    committed = snapshot(rig)
    assert committed["instructions"] == initial["instructions"]
    assert len(committed["results"]) == 1
    assert committed["metadata_reservations"] == []
    assert len(records.canonical(committed)) <= maximum_bytes
