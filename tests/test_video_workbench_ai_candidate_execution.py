"""One qualification budget and real native cancellation for offline candidates."""

import sys
import os
import threading
import time
from types import SimpleNamespace

import pytest

from video_workbench.ai.runner import AIRunner, FixtureCallbacks, FixtureReceipt
from video_workbench.ai import candidates as candidate_module
from video_workbench.media import MediaIngestError
from video_workbench.media import worker
from video_workbench.media.ingest import _fail
from test_video_workbench_ai_lifecycle import rig, OWNER, snapshot
from test_video_workbench_ai_candidates import (
    candidate_rig, edit_task, run_candidate, copied_candidate_bytes,
    candidate_materialization, _prepare_with_crash,
)
from test_video_workbench_worker_lifecycle import wait_for


def test_total_budget_expiry_cannot_publish_a_qualified_candidate(candidate_rig, monkeypatch):
    candidates = candidate_rig.service.ai_candidates
    details = candidates._details

    def expire_after_decode(*args, **kwargs):
        result = details(*args, **kwargs)
        deadline = worker._DEADLINE.get()
        assert deadline is not None and 0 < deadline - time.monotonic() <= 120
        worker._DEADLINE.set(time.monotonic() - 1)
        return result

    monkeypatch.setattr(candidates, "_details", expire_after_decode)
    result, _, _ = run_candidate(candidate_rig)
    assert result["state"] == "failed"
    assert result["reason_code"] == "probe_timeout"
    assert snapshot(candidate_rig)["candidates"] == []
    assert candidate_materialization(candidate_rig)["state"] == "released"
    assert worker._DEADLINE.get() is None
    assert worker.current_execution() is None


@pytest.mark.parametrize("uncertain", [False, True])
def test_cancel_during_native_qualification_stops_process_and_releases_bytes(
    candidate_rig, monkeypatch, tmp_path, uncertain,
):
    started, finished = tmp_path / "native-started", tmp_path / "native-finished"
    code = (
        "from pathlib import Path; import time;"
        f"Path({str(started)!r}).touch(); time.sleep(2);"
        f"Path({str(finished)!r}).touch()"
    )

    def blocked_details(*_args, **_kwargs):
        worker.run_media(
            [sys.executable, "-c", code], cwd=tmp_path, timeout=120, kind="decode",
        )
        pytest.fail("qualification was not cancelled")

    monkeypatch.setattr(candidate_rig.service.ai_candidates, "_details", blocked_details)
    task, _, _ = edit_task(candidate_rig)
    results, errors = [], []
    runner = AIRunner(candidate_rig.workflow, FixtureCallbacks(
        submit=lambda *_: FixtureReceipt("complete", result=copied_candidate_bytes(candidate_rig)),
    ))

    def run():
        try:
            results.append(runner.run(OWNER, task["task_id"]))
        except BaseException as error:
            errors.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    try:
        wait_for(started.exists)
        if uncertain:
            commit = candidate_rig.workflow._commit
            injected = []

            def uncertain_commit(state, **kwargs):
                result = commit(state, **kwargs)
                if state["tasks"][0]["cancel_requested"] and not injected:
                    injected.append(True)
                    raise _fail("conflict", "publish")
                return result

            monkeypatch.setattr(candidate_rig.workflow, "_commit", uncertain_commit)
            with pytest.raises(MediaIngestError) as caught:
                candidate_rig.workflow.cancel(OWNER, task["task_id"])
            assert caught.value.code == "conflict"
        candidate_rig.workflow.cancel(OWNER, task["task_id"])
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert errors == []
        assert results[0]["state"] == "submission_unknown"
        assert results[0]["cancel_requested"] is True
        assert snapshot(candidate_rig)["candidates"] == []
        assert candidate_materialization(candidate_rig)["state"] == "released"
        time.sleep(2.1)
        assert not finished.exists()
    finally:
        candidate_rig.workflow.cancel(OWNER, task["task_id"])
        thread.join(timeout=6)


def test_decoder_cleanup_preserves_replacement_file(candidate_rig):
    candidates = candidate_rig.service.ai_candidates
    directory = candidate_rig.service.media.staging_root / "synthetic-decoder"
    directory.mkdir()
    path, handle, identity = candidates._decoder_temp(
        SimpleNamespace(path=directory / "original"), ".frames-", ".json",
    )
    handle.close()
    retained = path.with_suffix(".retained")
    path.rename(retained)
    path.write_bytes(b"unowned replacement")
    with pytest.raises(MediaIngestError) as caught:
        candidates._remove_decoder_temp(path, identity)
    assert caught.value.code == "cleanup_pending"
    assert path.read_bytes() == b"unowned replacement"
    assert retained.exists()


def test_native_decoder_never_overwrites_a_substituted_output_path(candidate_rig, monkeypatch, tmp_path):
    service = candidate_rig.service.ai_candidates
    create_temp = service._decoder_temp
    run_native = candidate_module.run_media
    outputs, checked = [], []

    def capture(*args):
        result = create_temp(*args)
        outputs.append(result[0])
        return result

    sentinel = tmp_path / "unowned-sentinel"
    sentinel.write_bytes(b"preserve this unrelated file")

    def substitute(command, **kwargs):
        if kwargs.get("stdout_sink") is not None and not checked:
            path = outputs[-1]
            try:
                os.replace(sentinel, path)
            except PermissionError:
                # Windows may refuse replacement while the issued handle is open.
                checked.append(sentinel)
            else:
                checked.append(path)
        return run_native(command, **kwargs)

    monkeypatch.setattr(service, "_decoder_temp", capture)
    monkeypatch.setattr(candidate_module, "run_media", substitute)
    run_candidate(candidate_rig)
    assert checked and checked[0].read_bytes() == b"preserve this unrelated file"


@pytest.mark.parametrize("code", ["probe_timeout", "dependency_missing"])
def test_transient_recovery_failure_keeps_prepared_acceptance_retryable(candidate_rig, monkeypatch, code):
    _prepare_with_crash(candidate_rig, monkeypatch, "exact")
    service = candidate_rig.service.ai_candidates
    original = service._candidate_asset

    def unavailable(*_args):
        raise _fail(code, "probe")

    monkeypatch.setattr(service, "_candidate_asset", unavailable)
    candidate_rig.workflow.recover(OWNER)
    assert snapshot(candidate_rig)["acceptances"][0]["state"] == "prepared"
    assert snapshot(candidate_rig)["metadata_reservations"]
    monkeypatch.setattr(service, "_candidate_asset", original)
    candidate_rig.workflow.recover(OWNER)
    assert snapshot(candidate_rig)["acceptances"][0]["state"] == "completed"
