"""UA-2 actual child termination; every response and eligibility fact is synthetic."""

import json
import os
from pathlib import Path
import subprocess
import sys
from types import MappingProxyType, SimpleNamespace

import pytest

from video_workbench.ai import lifecycle, records as r, understanding as u, validation as v
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai.runner import AIRunner
from video_workbench.assets import AssetService
from test_video_workbench_ai_lifecycle import OWNER, NOW, rig, make_plan, plan_ref
from test_video_workbench_ai_controlled_analysis import configure
from test_video_workbench_ai_understanding_rest import synthetic_envelope


def child(root, phase, point):
    root = Path(root)

    def deny(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.bind"}:
            raise AssertionError("UA-2 child forbids network")

    sys.addaudithook(deny)
    lifecycle._now = lambda: NOW
    v.EVIDENCE_REFS = MappingProxyType({"fixture_doc": "fixture", u.PROTOCOL_REF: "documented"})
    config = json.loads((root / "ua2-config.json").read_text())
    service = AssetService(root / "media", root / "gallery", root / "videos")
    flow = AIWorkflow(
        service, profiles=config["profiles"], output_policies=config["outputs"],
        transport_policies=config["transports"], controlled_analysis_root=root / "media",
    )
    try:
        if phase == "run":
            local_rig = SimpleNamespace(workflow=flow, project=config["project"], selection=config["selection"])
            plan = make_plan(local_rig)
            consent = flow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
            task = flow.submit(OWNER, consent["consent_id"])
            config.update(plan=plan, consent=consent, task=task)
            (root / "ua2-config.json").write_text(json.dumps(config))
            if point == "queued":
                os._exit(71)
            authority = u.AnalysisAuthority(flow, OWNER)
            permit = authority.issue(task["task_id"])

            def synthetic_factory():
                state = flow.get_task(OWNER, task["task_id"])
                assert state["post_boundary"] == "possible"
                if point == "possible":
                    os._exit(71)
                return lambda _: (200, r.canonical(synthetic_envelope()))

            local = u.ControlledUnderstanding(authority, permit, client_factory=synthetic_factory)
            result = AIRunner(flow, local.callbacks()).run(OWNER, task["task_id"])
            assert result["state"] == "completed"
            if point == "accepted":
                flow.accept_analysis(OWNER, plan["analysis_id"], 1)
            os._exit(71)
        flow.recover(OWNER)
        authority = u.AnalysisAuthority(flow, OWNER)

        def forbidden_factory():
            raise AssertionError("restart must never invoke factory")

        local = u.ControlledUnderstanding(authority, object(), client_factory=forbidden_factory)
        task_id = config["task"]["task_id"]
        expected = {"queued": "interrupted", "possible": "submission_unknown"}.get(point, "completed")
        assert AIRunner(flow, local.callbacks()).run(OWNER, task_id)["state"] == expected
        assert flow.submit(OWNER, config["consent"]["consent_id"])["state"] == expected
        assert local.submit_count == 0
        with pytest.raises(u.AIContractError):
            authority.issue(task_id)
        if expected == "completed":
            accepted = flow.accept_analysis(OWNER, config["plan"]["analysis_id"], 1)
            assert accepted["target_origin"] == "analysis_reviewed"
            assert flow.accept_analysis(OWNER, config["plan"]["analysis_id"], 1) == accepted
        state = flow.store.read(OWNER, config["project"]["project_id"])
        assert not state["edit_plans"] and not state["candidates"]
        assert len(state["consents"]) == 1
        print(expected)
    finally:
        service.close()


@pytest.mark.parametrize("point", ["queued", "possible", "completed", "accepted"])
def test_controlled_process_restart_never_replays(rig, monkeypatch, tmp_path, point):
    configure(rig, monkeypatch)
    config = {
        "profiles": rig.workflow.profiles, "outputs": rig.workflow.output_policies,
        "transports": rig.workflow.transport_policies, "project": rig.project,
        "selection": rig.selection,
    }
    before = rig.service.projects._path(rig.project["project_id"]).read_bytes()
    (tmp_path / "ua2-config.json").write_text(json.dumps(config))
    rig.service.close()
    script = ("import sys; sys.path.insert(0,'tests'); "
              "from test_video_workbench_ai_controlled_process import child; child(*sys.argv[1:])")
    for phase, code in [("run", 71), ("recover", 0), ("replay", 0)]:
        result = subprocess.run(
            [sys.executable, "-B", "-c", script, str(tmp_path), phase, point],
            capture_output=True, text=True, timeout=40, cwd=Path(__file__).resolve().parents[1],
        )
        assert result.returncode == code, result.stderr
    assert rig.service.projects._path(rig.project["project_id"]).read_bytes() == before
