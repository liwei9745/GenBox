"""Actual interpreter interruption of UA-1's existing persistent boundaries."""

import json
import os
from pathlib import Path
import subprocess
import sys
from types import MappingProxyType, SimpleNamespace

import pytest

from video_workbench.ai import lifecycle, records, understanding as u, validation
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai.runner import AIRunner, FixtureCallbacks
from video_workbench.assets import AssetService
from test_video_workbench_ai_lifecycle import OWNER, NOW, make_plan, plan_ref, rig
from test_video_workbench_ai_runner import output
from test_video_workbench_ai_understanding import install


def child(root, phase, point):
    root = Path(root)

    def deny(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.bind"}:
            raise AssertionError("UA-1 child must remain offline")

    sys.addaudithook(deny)
    lifecycle._now = lambda: NOW
    validation.EVIDENCE_REFS = MappingProxyType({"fixture_doc": "fixture", u.PROTOCOL_REF: "fixture"})
    config = json.loads((root / "ua1-config.json").read_text())
    service = AssetService(root / "media", root / "gallery", root / "videos")
    flow = AIWorkflow(service, profiles=config["profiles"], output_policies=config["outputs"],
                      transport_policies=config["transports"])
    local = u.OfflineUnderstanding(flow, OWNER, suggestion=records.canonical(output()))
    try:
        if phase == "run":
            fixture = SimpleNamespace(workflow=flow, project=config["project"],
                                      selection=config["selection"])
            plan = make_plan(fixture)
            consent = flow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
            task = flow.submit(OWNER, consent["consent_id"])
            config.update(plan=plan, consent=consent, task=task)
            (root / "ua1-config.json").write_text(json.dumps(config))
            task_id = task["task_id"]
            if point == "queued":
                os._exit(71)
            if point == "possible":
                def interrupted(context, uploaded):
                    os._exit(71)
                callbacks = FixtureCallbacks(submit=interrupted, prepare=local.prepare)
            else:
                callbacks = local.callbacks()
            result = AIRunner(flow, callbacks).run(OWNER, task_id)
            assert result["state"] == "completed"
            if point == "accepted":
                flow.accept_analysis(OWNER, config["plan"]["analysis_id"], 1)
            os._exit(71)
        task_id = config["task"]["task_id"]
        flow.recover(OWNER)
        result = AIRunner(flow, local.callbacks()).run(OWNER, task_id)
        expected = {"queued": "interrupted", "possible": "submission_unknown"}.get(point, "completed")
        assert result["state"] == expected
        assert flow.submit(OWNER, config["consent"]["consent_id"]) == result
        assert local.submit_count == 0
        state = flow.store.read(OWNER, config["project"]["project_id"])
        if point in {"completed", "accepted"}:
            accepted = flow.accept_analysis(OWNER, config["plan"]["analysis_id"], 1)
            assert accepted["revision"] == 2
            assert flow.accept_analysis(OWNER, config["plan"]["analysis_id"], 1) == accepted
        else:
            assert not state["results"]
        assert not state["edit_plans"] and not state["candidates"]
        assert len(state["consents"]) == 1
        print(result["state"])
    finally:
        service.close()


@pytest.mark.parametrize("point", ["queued", "possible", "completed", "accepted"])
def test_new_process_reconciles_without_execution(rig, monkeypatch, tmp_path, point):
    install(rig.workflow, monkeypatch)
    config = {
        "profiles": rig.workflow.profiles, "outputs": rig.workflow.output_policies,
        "transports": rig.workflow.transport_policies, "project": rig.project,
        "selection": rig.selection,
    }
    before = rig.service.projects._path(rig.project["project_id"]).read_bytes()
    (tmp_path / "ua1-config.json").write_text(json.dumps(config))
    rig.service.close()
    script = ("import sys; sys.path.insert(0,'tests'); "
              "from test_video_workbench_ai_understanding_process import child; child(*sys.argv[1:])")
    for phase, code in [("run", 71), ("recover", 0), ("replay", 0)]:
        result = subprocess.run([sys.executable, "-B", "-c", script, str(tmp_path), phase, point],
                                capture_output=True, text=True, timeout=40,
                                cwd=Path(__file__).resolve().parents[1])
        assert result.returncode == code, result.stderr
        assert "Make the jacket" not in result.stdout + result.stderr
    assert rig.service.projects._path(rig.project["project_id"]).read_bytes() == before
