"""P2 service-owned fixture executor tests."""

from threading import Event
import time

import pytest

from video_workbench.ai import records
from video_workbench.media import MediaIngestError
from video_workbench.ai.runner import FixtureCallbacks, FixtureReceipt
from video_workbench.ai.views import AIViews
import video_workbench.ai.dispatcher as dispatcher_module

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
        def __init__(self, workflow, callbacks):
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
