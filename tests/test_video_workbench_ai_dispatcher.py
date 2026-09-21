"""P2 service-owned fixture executor tests."""

from threading import Barrier, Event
from concurrent.futures import ThreadPoolExecutor
import time

import pytest

from video_workbench.ai import records
from video_workbench.media import MediaIngestError
from video_workbench.ai.runner import FixtureCallbacks, FixtureReceipt
from video_workbench.ai.views import AIViews
import video_workbench.ai.dispatcher as dispatcher_module
from video_workbench.ai.runner import AIRunner

from test_video_workbench_ai_lifecycle import (
    OWNER, PROFILE_ID, consent, rig, save,
)


def _analysis_result():
    return {
        "target_description": "A reviewed synthetic target.",
        "ambiguity": "none",
        "changes": [{"target": "jacket", "property": "clothing", "instruction": "Make it green."}],
        "preserve": [{"target": "person", "property": "identity"}],
        "unresolved": [],
    }


def _wait_terminal(rig, task_id):
    for _ in range(200):
        view = AIViews(rig.service).task(OWNER, task_id)
        if view["state"] in {
            "completed", "failed", "cancelled", "upload_unknown",
            "submission_unknown", "interrupted",
        }:
            return view
        time.sleep(0.005)
    raise AssertionError("fixture task did not settle")


def test_dispatcher_owns_one_callback_and_replay_is_idempotent(rig):
    started, release = Event(), Event()
    calls = []

    def submit(_context, _uploaded):
        calls.append("submit")
        started.set()
        assert release.wait(2)
        return FixtureReceipt("complete", result=_analysis_result())

    rig.service.configure_ai_fixture(FixtureCallbacks(submit=submit))
    granted = consent(rig, "analysis")
    first = rig.service.submit_ai(OWNER, granted["consent_id"])
    assert started.wait(2)
    replay = rig.service.submit_ai(OWNER, granted["consent_id"])
    assert replay["task_id"] == first["task_id"]
    release.set()
    result = _wait_terminal(rig, first["task_id"])
    assert result["state"] == "completed"
    assert calls == ["submit"]


def test_dispatcher_rejects_legacy_non_silent_edit_consent_before_new_submit(rig):
    profile = rig.workflow.profiles[PROFILE_ID]
    profile["output_rule"]["audio_behavior"] = "preserves_source"
    profile_digest = records.make_value("profile", profile)["digest"]
    rig.workflow.transport_policies[PROFILE_ID]["profile_digest"] = profile_digest
    rig.workflow.output_policies[PROFILE_ID].update(
        profile_digest=profile_digest,
        audio_policy="preserve_source",
        audio={"codec": "aac", "sample_rate_hz": 48000, "channels": 1},
    )
    instruction = save(rig)
    plan = rig.workflow.plan_edit(
        OWNER, {"instruction_id": instruction["instruction_id"], "revision": instruction["revision"]},
        PROFILE_ID, {}, rig.selection, "preserve_source",
    )
    granted = rig.workflow.grant_consent(
        OWNER,
        rig.workflow.plan_ref(plan) | {"digest": records.digest(plan)},
        ["upload", "submit"],
    )
    rig.service.configure_ai_fixture(FixtureCallbacks(
        submit=lambda *_: FixtureReceipt("complete", result={}),
    ))
    try:
        rig.service.submit_ai(OWNER, granted["consent_id"])
    except Exception as error:
        assert error.code == "unsupported_capability"
    else:
        raise AssertionError("non-silent legacy consent was admitted")


def test_dispatcher_close_is_bounded_and_keeps_unknown_callback_owned(rig):
    started, release = Event(), Event()

    def submit(_context, _uploaded):
        started.set()
        release.wait(30)
        return FixtureReceipt("complete", result=_analysis_result())

    rig.service.configure_ai_fixture(FixtureCallbacks(submit=submit))
    granted = consent(rig, "analysis")
    task = rig.service.submit_ai(OWNER, granted["consent_id"])
    assert started.wait(2)
    assert rig.service._ai_dispatcher.close(timeout=0) is True
    with pytest.raises(MediaIngestError):
        rig.service.close()
    release.set()
    _wait_terminal(rig, task["task_id"])
    assert rig.service._ai_dispatcher.close(timeout=2) is False


def test_dispatcher_exception_after_provider_boundary_settles_unknown_state(rig, monkeypatch):
    """A worker crash must not strand a durable nonterminal task."""
    granted = consent(rig, "analysis")

    class ExplodingRunner:
        def __init__(self, workflow, callbacks, *, stop_event=None):
            self.workflow = workflow

        def run(self, owner, task_id):
            with self.workflow._locked(owner):
                snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
                self.workflow._change_task(
                    task, state="submitted", post_boundary="possible",
                )
                self.workflow._settle(snapshot, task_id)
            raise RuntimeError("synthetic worker crash")

    monkeypatch.setattr(dispatcher_module, "AIRunner", ExplodingRunner)
    rig.service.configure_ai_fixture(FixtureCallbacks(
        submit=lambda *_: FixtureReceipt("complete", result=_analysis_result()),
    ))
    task = rig.service.submit_ai(OWNER, granted["consent_id"])
    settled = _wait_terminal(rig, task["task_id"])
    assert settled["state"] == "submission_unknown"
    assert settled["reason_code"] == "internal"


@pytest.mark.parametrize("after_boundary", [False, True])
def test_worker_retains_ownership_during_settlement_contention(rig, monkeypatch, after_boundary):
    entered, release, crashed = Event(), Event(), Event()
    granted = consent(rig, "analysis")

    class ControlledRunner:
        def __init__(self, workflow, callbacks, *, stop_event=None):
            self.workflow = workflow

        def run(self, owner, task_id):
            if after_boundary:
                with self.workflow._locked(owner):
                    state, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
                    self.workflow._change_task(task, state="submitted", post_boundary="possible")
                    self.workflow._settle(state, task_id)
            entered.set()
            assert release.wait(10)
            crashed.set()
            raise RuntimeError("synthetic failure")

    monkeypatch.setattr(dispatcher_module, "AIRunner", ControlledRunner)
    rig.service.configure_ai_fixture(FixtureCallbacks(submit=lambda *_: pytest.fail("callback")))
    dispatcher = rig.service._ai_dispatcher
    task = rig.service.submit_ai(OWNER, granted["consent_id"])
    try:
        assert entered.wait(5)
        with rig.service._exclusive():
            release.set()
            assert crashed.wait(5)
            assert dispatcher.close(timeout=0) is True
            assert task["task_id"] in dispatcher._threads
    finally:
        release.set()
    assert dispatcher.close(timeout=5) is False
    finished = _wait_terminal(rig, task["task_id"])
    assert finished["state"] == ("submission_unknown" if after_boundary else "interrupted")


def test_shutdown_before_runner_registration_never_dispatches(rig, monkeypatch):
    entered, release = Event(), Event()
    calls = []
    granted = consent(rig, "analysis")

    class DelayedRunner(AIRunner):
        def run(self, owner, task_id):
            entered.set()
            assert release.wait(10)
            return super().run(owner, task_id)

    monkeypatch.setattr(dispatcher_module, "AIRunner", DelayedRunner)
    rig.service.configure_ai_fixture(FixtureCallbacks(submit=lambda *_: calls.append("submit")))
    task = rig.service.submit_ai(OWNER, granted["consent_id"])
    try:
        assert entered.wait(5)
        assert rig.service._ai_active == {}
        assert rig.service._ai_dispatcher.close(timeout=0) is True
    finally:
        release.set()
    assert rig.service._ai_dispatcher.close(timeout=5) is False
    assert _wait_terminal(rig, task["task_id"])["state"] == "cancelled"
    assert calls == []


def test_thread_start_failure_settles_without_callback(rig, monkeypatch):
    granted = consent(rig)
    rig.service.configure_ai_fixture(FixtureCallbacks(submit=lambda *_: pytest.fail("callback")))

    def fail_start(_self):
        raise RuntimeError("synthetic start failure")

    monkeypatch.setattr(dispatcher_module.threading.Thread, "start", fail_start)
    task = rig.service.submit_ai(OWNER, granted["consent_id"])
    assert task["state"] == "interrupted"
    assert rig.service._ai_dispatcher.close(timeout=0) is False


def test_shutdown_during_durable_admission_retains_runtime(rig, monkeypatch):
    entered, release = Event(), Event()
    granted = consent(rig)
    original = rig.workflow.submit

    def paused(*args, **kwargs):
        task = original(*args, **kwargs)
        entered.set()
        assert release.wait(10)
        return task

    monkeypatch.setattr(rig.workflow, "submit", paused)
    rig.service.configure_ai_fixture(FixtureCallbacks(submit=lambda *_: pytest.fail("callback")))
    dispatcher = rig.service._ai_dispatcher
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(rig.service.submit_ai, OWNER, granted["consent_id"])
        try:
            assert entered.wait(5)
            assert dispatcher.close(timeout=0) is True
            with pytest.raises(MediaIngestError):
                rig.service.close()
        finally:
            release.set()
        assert future.result(timeout=5)["state"] == "interrupted"
    assert dispatcher.close(timeout=0) is False


def test_settlement_storage_failure_retains_owner_until_recovery(rig, monkeypatch):
    granted = consent(rig)
    rig.service.configure_ai_fixture(FixtureCallbacks(submit=lambda *_: None))
    dispatcher = rig.service._ai_dispatcher
    original = dispatcher._settle_unstarted

    def unavailable(*args, **kwargs):
        raise OSError("synthetic storage failure")

    class BrokenRunner:
        def __init__(self, *args, **kwargs):
            pass

        def run(self, *args):
            raise RuntimeError("synthetic worker failure")

    monkeypatch.setattr(dispatcher_module, "AIRunner", BrokenRunner)
    monkeypatch.setattr(dispatcher, "_settle_unstarted", unavailable)
    task = rig.service.submit_ai(OWNER, granted["consent_id"])
    try:
        assert dispatcher.close(timeout=5) is True
        assert task["task_id"] in dispatcher._threads
        with pytest.raises(MediaIngestError):
            rig.service.close()
        assert rig.service.runtime._handle is not None
    finally:
        # Test-only repair of the injected storage fault permits fixture teardown.
        monkeypatch.setattr(dispatcher, "_settle_unstarted", original)
        original(OWNER, task["task_id"], wait=True)
        dispatcher._threads.pop(task["task_id"])
        dispatcher._slots.release()


def test_two_slot_bound_rejects_without_consuming_third_consent(rig):
    from copy import deepcopy
    from types import SimpleNamespace
    from test_video_workbench_ai_lifecycle import PROJECT_OUTPUT, snapshot

    locals_ = [rig]
    for index in range(2):
        project = rig.service.projects.create(OWNER, f"Synthetic slot {index}", PROJECT_OUTPUT)
        project["asset_refs"] = deepcopy(rig.project["asset_refs"])
        project["tracks"] = deepcopy(rig.project["tracks"])
        project = rig.service.projects.save(OWNER, project["project_id"], 1, project)
        selection = deepcopy(rig.selection)
        selection.update(project_id=project["project_id"], expected_project_revision=project["revision"])
        locals_.append(SimpleNamespace(
            workflow=rig.workflow, service=rig.service, project=project, selection=selection,
        ))
    granted = [consent(local) for local in locals_]
    entered = [Event(), Event()]
    release = Event()
    calls = []

    def submit(context, _uploaded):
        index = len(calls)
        calls.append(context["task_id"])
        entered[index].set()
        assert release.wait(10)
        return FixtureReceipt("complete", result=_analysis_result())

    rig.service.configure_ai_fixture(FixtureCallbacks(submit=submit))
    try:
        for index in range(2):
            rig.service.submit_ai(OWNER, granted[index]["consent_id"])
            assert entered[index].wait(5)
        def replay(_):
            try:
                return rig.service.submit_ai(OWNER, granted[0]["consent_id"])
            except MediaIngestError as error:
                assert error.code == "conflict"
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(replay, range(2)))
        results.append(rig.service.submit_ai(OWNER, granted[0]["consent_id"]))
        assert {item["task_id"] for item in results if item is not None} == {calls[0]}
        with pytest.raises(MediaIngestError) as error:
            rig.service.submit_ai(OWNER, granted[2]["consent_id"])
        assert error.value.code == "conflict"
        assert snapshot(locals_[2])["submits"] == []
    finally:
        release.set()
        rig.service._ai_dispatcher.close(timeout=5)
    assert len(calls) == 2


@pytest.mark.parametrize("after_replace", [False, True])
def test_submit_commit_fault_never_grants_uncertain_dispatch(rig, monkeypatch, after_replace):
    from video_workbench.assets import AssetService
    from test_video_workbench_ai_lifecycle import snapshot

    granted = consent(rig)
    before = snapshot(rig)
    calls = []

    def submit(*_args):
        calls.append("submit")
        return FixtureReceipt("complete", result=_analysis_result())

    rig.service.configure_ai_fixture(FixtureCallbacks(submit=submit))
    dispatcher = rig.service._ai_dispatcher
    store = rig.workflow.store
    state_path = store._path(rig.project["project_id"])
    if after_replace:
        original = store._sync_directory

        def fail_sync(path):
            raise OSError("synthetic post-replace failure")

        monkeypatch.setattr(store, "_sync_directory", fail_sync)
    else:
        import video_workbench.ai.store as store_module
        original = store_module.os.replace

        def fail_replace(source, destination):
            if destination == state_path:
                raise OSError("synthetic pre-replace failure")
            return original(source, destination)

        monkeypatch.setattr(store_module.os, "replace", fail_replace)
    with pytest.raises(MediaIngestError) as error:
        rig.service.submit_ai(OWNER, granted["consent_id"])
    assert error.value.code == ("conflict" if after_replace else "disk_space")
    assert calls == []
    assert dispatcher._threads == {} and dispatcher._admitting == 0
    # Both permits remain available; the rejected request cannot leak a slot.
    assert dispatcher._slots.acquire(blocking=False)
    assert dispatcher._slots.acquire(blocking=False)
    assert not dispatcher._slots.acquire(blocking=False)
    dispatcher._slots.release()
    dispatcher._slots.release()
    state = snapshot(rig)
    assert state["consents"] == before["consents"]
    if after_replace:
        monkeypatch.setattr(store, "_sync_directory", original)
        assert len(state["tasks"]) == len(state["submits"]) == 1
        task = rig.service.submit_ai(OWNER, granted["consent_id"])
        assert task["task_id"] == state["tasks"][0]["task_id"]
        assert task["state"] == "queued"
        assert calls == []
        rig.service.close()
        restored = AssetService(rig.service.media.root, rig.service.gallery, rig.service.videos)
        try:
            restored.configure_ai_fixture(FixtureCallbacks(submit=submit))
            recovered = AIViews(restored).task(OWNER, task["task_id"])
            assert recovered["state"] == "interrupted"
            replay = restored.submit_ai(OWNER, granted["consent_id"])
            assert replay["task_id"] == task["task_id"]
            assert replay["state"] == "interrupted"
            assert calls == []
        finally:
            restored.close()
    else:
        monkeypatch.setattr(store_module.os, "replace", original)
        assert state == before
        task = rig.service.submit_ai(OWNER, granted["consent_id"])
        assert _wait_terminal(rig, task["task_id"])["state"] == "completed"
        assert calls == ["submit"]


def test_two_fresh_submissions_share_one_task_and_callback(rig, monkeypatch):
    from test_video_workbench_ai_lifecycle import snapshot

    granted = consent(rig)
    admissions = Barrier(2)
    release_worker = Event()
    calls = []

    def submit(*_args):
        calls.append("submit")
        return FixtureReceipt("complete", result=_analysis_result())

    class DelayedRunner(AIRunner):
        def run(self, *args):
            assert release_worker.wait(10)
            return super().run(*args)

    rig.service.configure_ai_fixture(FixtureCallbacks(submit=submit))
    dispatcher = rig.service._ai_dispatcher
    original = dispatcher._task_info

    def fresh(*args):
        # Serialize only the snapshot read. Both callers then race from the
        # same fresh observation, before either receives a dispatch permit.
        with dispatcher._lock:
            info = original(*args)
        assert info == (None, True)
        admissions.wait(timeout=5)
        return info

    monkeypatch.setattr(dispatcher, "_task_info", fresh)
    monkeypatch.setattr(dispatcher_module, "AIRunner", DelayedRunner)

    def start():
        try:
            return rig.service.submit_ai(OWNER, granted["consent_id"])
        except MediaIngestError as error:
            assert error.code == "conflict"
            return None

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [pool.submit(start) for _ in range(2)]
            results = [item.result(timeout=5) for item in requests]
        state = snapshot(rig)
        assert len(state["tasks"]) == len(state["submits"]) == 1
        task_id = state["tasks"][0]["task_id"]
        assert {item["task_id"] for item in results if item} == {task_id}
        assert len(dispatcher._threads) == 1 and dispatcher._admitting == 0
    finally:
        release_worker.set()
        monkeypatch.setattr(dispatcher, "_task_info", original)
    assert _wait_terminal(rig, task_id)["state"] == "completed"
    replay = rig.service.submit_ai(OWNER, granted["consent_id"])
    assert replay["task_id"] == task_id
    assert calls == ["submit"]


def test_start_failure_and_write_contention_keep_pending_owner(rig, monkeypatch):
    from test_video_workbench_ai_lifecycle import snapshot

    granted = consent(rig)
    calls = []
    rig.service.configure_ai_fixture(FixtureCallbacks(submit=lambda *_: calls.append("submit")))
    dispatcher = rig.service._ai_dispatcher
    held = []

    def fail_start(_thread):
        assert rig.service._mutation.acquire(blocking=False)
        held.append(True)
        raise RuntimeError("synthetic thread start and write contention")

    with monkeypatch.context() as patch:
        patch.setattr(dispatcher_module.threading.Thread, "start", fail_start)
        try:
            with pytest.raises(MediaIngestError) as error:
                rig.service.submit_ai(OWNER, granted["consent_id"])
            assert error.value.code == "conflict"
        finally:
            if held:
                rig.service._mutation.release()
    task_id = snapshot(rig)["tasks"][0]["task_id"]
    try:
        assert dispatcher._threads == {task_id: None}
        assert dispatcher.close(timeout=0) is True
        with pytest.raises(MediaIngestError) as error:
            rig.service.close()
        assert error.value.code == "cleanup_pending"
        assert rig.service.runtime._handle is not None
        assert calls == []
    finally:
        # Test-only settlement removes the injected fault for fixture cleanup.
        dispatcher._settle_unstarted(OWNER, task_id, wait=True)
        dispatcher._threads.pop(task_id)
        dispatcher._slots.release()
