"""Real interpreter crashes/restarts of the offline prompt-to-candidate journey."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import MappingProxyType, SimpleNamespace

import pytest

from video_workbench.ai import lifecycle, validation
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai.runner import AIRunner, FixtureCallbacks, FixtureReceipt
from video_workbench.assets import AssetService
from video_workbench.media import MediaIngestError
from video_workbench.projects import schema
from test_video_workbench_ai_lifecycle import (
    OWNER, PROFILE_ID, UNDERSTAND_ID, NOW, FIXTURES,
    rig, save, ins_ref, make_plan, plan_ref, snapshot,
)
from test_video_workbench_ai_runner import output


PROMPT_MARKER = "SYNTHETIC_PRIVATE_INSTRUCTION_7158"
REPLY_MARKER = "SYNTHETIC_PRIVATE_REPLY_8279"
HANDLE_MARKER = "https://synthetic.invalid/private-handle-9380"
CRASH_EXIT = 71


def _event(root, name):
    with (root / "events.jsonl").open("a", encoding="ascii") as handle:
        handle.write(json.dumps({"event": name, "pid": os.getpid()}) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _child(root, phase, mode):
    """Only synthetic local data; no server, transport, credential or model."""
    root = Path(root)

    def deny_network(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.bind"}:
            _event(root, "network_attempt")
            raise AssertionError("offline journey attempted networking")

    sys.addaudithook(deny_network)
    lifecycle._now = lambda: NOW
    validation.EVIDENCE_REFS = MappingProxyType({"fixture_doc": "fixture"})
    validation.PREDICATES = MappingProxyType({})
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    service = AssetService(root / "media", root / "gallery", root / "videos")
    flow = AIWorkflow(
        service, profiles=config["profiles"], output_policies=config["outputs"],
        transport_policies=config["transports"],
    )
    local = SimpleNamespace(
        service=service, workflow=flow, project=config["project"],
        selection=config["selection"],
    )
    original_write = service.projects._write

    def counted_write(*args, **kwargs):
        _event(root, "project_write")
        return original_write(*args, **kwargs)

    service.projects._write = counted_write

    def no_callback(*args):
        _event(root, "unexpected_callback")
        raise AssertionError("restart dispatched a callback")

    try:
        _event(root, phase)
        if phase == "run":
            instruction = save(local, user_instruction=PROMPT_MARKER)
            analysis_plan = make_plan(local, instruction=instruction)
            consent = flow.grant_consent(OWNER, plan_ref(analysis_plan), ["submit"])
            analysis_task = flow.submit(OWNER, consent["consent_id"])

            def analysis(context, receipt):
                _event(root, "analysis_submit")
                assert PROMPT_MARKER in context["compiled_instruction"]
                reply = output()
                reply["target_description"] = REPLY_MARKER
                return FixtureReceipt("complete", result=reply)

            analysis_done = AIRunner(flow, FixtureCallbacks(submit=analysis)).run(
                OWNER, analysis_task["task_id"],
            )
            assert analysis_done["state"] == "completed"
            reviewed = flow.accept_analysis(OWNER, analysis_plan["analysis_id"], 1)
            assert reviewed["target_origin"] == "analysis_reviewed"
            assert reviewed["target_description"] == REPLY_MARKER
            assert flow.accept_analysis(OWNER, analysis_plan["analysis_id"], 1) == reviewed
            edit = make_plan(local, "edit", instruction=reviewed)
            granted = flow.grant_consent(OWNER, plan_ref(edit), ["upload", "submit"])
            task = flow.submit(OWNER, granted["consent_id"])

            def submit(context, receipt):
                _event(root, "edit_submit")
                assert PROMPT_MARKER in context["compiled_instruction"]
                assert REPLY_MARKER in context["compiled_instruction"]
                if mode == "submission_unknown":
                    os._exit(CRASH_EXIT)
                if mode == "private_error":
                    raise RuntimeError(HANDLE_MARKER)
                return FixtureReceipt("complete", result=(root / "candidate.mp4").read_bytes())

            completed = AIRunner(flow, FixtureCallbacks(submit=submit)).run(
                OWNER, task["task_id"],
            )
            if mode == "private_error":
                assert completed["state"] == "submission_unknown"
                print(json.dumps(completed))
                return
            assert completed["state"] == "completed"
            state = snapshot(local)
            candidate = state["candidates"][0]
            comparison = service.ai_candidates.preview_candidate(OWNER, candidate["candidate_id"])
            assert comparison["candidate_id"] == candidate["candidate_id"]
            assert candidate["disposition"] == "private"
            with pytest.raises(MediaIngestError):
                service.asset(OWNER, candidate["asset_id"])
            with pytest.raises(MediaIngestError):
                service.ai_candidates.preview_candidate("other-owner", candidate["candidate_id"])
            assert candidate["asset_id"] not in {
                item["asset_id"] for item in service.list_assets(OWNER, kind="video")["items"]
            }
            original_fork = service.projects._write_populated_fork

            def crash_at_fork(owner, document, assets):
                if mode == "exact":
                    original_fork(owner, document, assets)
                elif mode == "conflict":
                    altered = deepcopy(document)
                    altered["title"] = "Synthetic conflicting destination"
                    service.projects._write(
                        service.projects._path(document["project_id"]), schema.encode(altered),
                    )
                os._exit(CRASH_EXIT)

            if mode in {"missing", "exact", "conflict"}:
                service.projects._write_populated_fork = crash_at_fork
            destination = service.ai_candidates.accept_candidate(
                OWNER, candidate["candidate_id"], 1, local.project["revision"],
            )
            assert destination["project_id"] != local.project["project_id"]
        else:
            flow.recover(OWNER)
            state = snapshot(local)
            callbacks = FixtureCallbacks(submit=no_callback, upload=no_callback, poll=no_callback)
            executor = AIRunner(flow, callbacks)
            for task in state["tasks"]:
                submit_record = next(row for row in state["submits"] if row["task_id"] == task["task_id"])
                assert flow.submit(OWNER, submit_record["consent_id"]) == task
                assert executor.run(OWNER, task["task_id"]) == task
            if mode in {"submission_unknown", "private_error"}:
                assert state["tasks"][-1]["state"] == "submission_unknown"
                assert state["candidates"] == state["acceptances"] == []
                assert state["metadata_reservations"] == []
            else:
                candidate = state["candidates"][0]
                acceptance = state["acceptances"][0]
                arguments = (OWNER, candidate["candidate_id"], 1, local.project["revision"])
                if mode == "conflict":
                    assert acceptance["state"] == "conflict"
                    with pytest.raises(MediaIngestError):
                        service.ai_candidates.accept_candidate(*arguments)
                    assert service.projects._read(
                        service.projects._path(acceptance["destination_project_id"]),
                    )["title"] == "Synthetic conflicting destination"
                else:
                    if phase == "recover" and mode == "missing":
                        assert acceptance["state"] == "interrupted"
                        assert not service.projects._path(acceptance["destination_project_id"]).exists()
                        _event(root, "explicit_retry")
                    else:
                        assert acceptance["state"] == "completed"
                    destination = service.ai_candidates.accept_candidate(*arguments)
                    assert destination["project_id"] == acceptance["destination_project_id"]
                    assert service.ai_candidates.accept_candidate(*arguments) == destination
                    assert service.asset(OWNER, candidate["asset_id"]).origin == "ai_candidate"
                    if mode == "completed" and phase == "recover":
                        planned = service.exports.plan(OWNER, destination["project_id"], destination["revision"])
                        started = service.exports.submit(OWNER, planned["plan_id"], "process-journey-export")
                        deadline = time.monotonic() + 45
                        while True:
                            job = service.exports.get(OWNER, started["job"]["job_id"])
                            if job["job"]["state"] in {"succeeded", "failed", "cancelled"}:
                                break
                            assert time.monotonic() < deadline
                            time.sleep(0.05)
                        assert job["job"]["state"] == "succeeded"
                        assert service.asset(OWNER, job["job"]["asset_ids"][0]).origin == "derived"
            assert not service.runtime._leases
            assert not service._ai_active
            assert not service.gallery.exists() or not list(service.gallery.iterdir())
            assert not service.videos.exists() or not list(service.videos.iterdir())
            print(json.dumps({"state": state["tasks"][-1]["state"], "pid": os.getpid()}))
    finally:
        service.close()


def _invoke(root, phase, mode):
    script = (
        "import sys; sys.path.insert(0, 'tests'); "
        "from test_video_workbench_ai_process_journey import _child; "
        "_child(*sys.argv[1:])"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", script, str(root), phase, mode],
        cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=90,
    )
    for marker in (PROMPT_MARKER, REPLY_MARKER, HANDLE_MARKER):
        assert marker not in result.stdout + result.stderr
    return result


@pytest.mark.parametrize("mode", [
    "completed", "missing", "exact", "conflict", "submission_unknown", "private_error",
])
def test_offline_prompt_journey_survives_actual_process_restart(rig, tmp_path, mode):
    source_before = rig.asset.storage_path.read_bytes()
    project_path = rig.service.projects._path(rig.project["project_id"])
    project_before = project_path.read_bytes()
    config = {
        "profiles": rig.workflow.profiles, "outputs": rig.workflow.output_policies,
        "transports": rig.workflow.transport_policies,
        "project": rig.project, "selection": rig.selection,
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    (tmp_path / "candidate.mp4").write_bytes((FIXTURES / "cfr-h264.mp4").read_bytes())
    rig.service.close()

    first = _invoke(tmp_path, "run", mode)
    assert first.returncode == (
        CRASH_EXIT if mode in {"missing", "exact", "conflict", "submission_unknown"} else 0
    ), first.stderr
    recovered = _invoke(tmp_path, "recover", mode)
    assert recovered.returncode == 0, recovered.stderr
    replay = _invoke(tmp_path, "replay", mode)
    assert replay.returncode == 0, replay.stderr
    events = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    names = [item["event"] for item in events]
    assert names.count("analysis_submit") == names.count("edit_submit") == 1
    assert "unexpected_callback" not in names
    assert "network_attempt" not in names
    assert len({item["pid"] for item in events if item["event"] in {"run", "recover", "replay"}}) == 3
    expected_writes = 0 if mode in {"submission_unknown", "private_error"} else 1
    assert names.count("project_write") == expected_writes
    assert names.count("explicit_retry") == (1 if mode == "missing" else 0)
    assert project_path.read_bytes() == project_before
    assert rig.asset.storage_path.read_bytes() == source_before
    state_path = tmp_path / "media" / "ai" / rig.project["project_id"] / "state.json"
    state_bytes = state_path.read_bytes()
    assert PROMPT_MARKER.encode() in state_bytes
    assert REPLY_MARKER.encode() in state_bytes
    assert HANDLE_MARKER.encode() not in state_bytes
    state = json.loads(state_bytes)
    assert state["metadata_reservations"] == []
    assert len(state["submits"]) == len(state["tasks"]) == 2
    captured = first.stdout + first.stderr + recovered.stdout + recovered.stderr + replay.stdout + replay.stderr
    assert rig.asset.content_sha256 not in captured
    for candidate in state["candidates"]:
        path = tmp_path / "media" / "assets" / candidate["asset_id"] / "original"
        assert "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() == candidate["digest"]
        assert candidate["digest"].removeprefix("sha256:") not in captured
    # Private instructions/results may live only in the private AI snapshot,
    # never ordinary asset/project/export JSON or the callback/write ledger.
    for path in (tmp_path / "media").rglob("*.json"):
        if path == state_path:
            continue
        content = path.read_bytes()
        assert all(marker.encode() not in content for marker in (PROMPT_MARKER, REPLY_MARKER, HANDLE_MARKER))
