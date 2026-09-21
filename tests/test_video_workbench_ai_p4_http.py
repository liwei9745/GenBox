"""A1 P4 synthetic HTTP prompt-to-candidate-to-adoption acceptance."""

import socket
import time
import json
import os
from pathlib import Path
import subprocess
import sys
import asyncio
from threading import Event

from fastapi.testclient import TestClient
import pytest

import main
from video_workbench.assets import AssetService
from video_workbench.ai.runner import FixtureCallbacks, FixtureReceipt
from video_workbench.ai.lifecycle import AIWorkflow
from video_workbench.ai import validation
from types import MappingProxyType

from test_video_workbench_ai_runner import output
from test_video_workbench_ai_lifecycle import (
    PROFILE_ID, UNDERSTAND_ID, fields, ins_ref, rig,
)
from test_video_workbench_api import HEADERS, PREFIX
from test_video_workbench_ai_candidates import candidate_rig, FIXTURES
from test_video_workbench_ai_lifecycle import OWNER
from test_video_workbench_ai_lifecycle import consent, make_plan, plan_ref, save, snapshot


_REAL_CREATE_CONNECTION = socket.create_connection
_REAL_SOCKET_CONNECT = socket.socket.connect
_REAL_GETADDRINFO = socket.getaddrinfo


def _loopback_address(address):
    assert isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}, (
        "offline test attempted a non-loopback connection"
    )


def _loopback_connect(sock, address):
    _loopback_address(address)
    return _REAL_SOCKET_CONNECT(sock, address)


def _loopback_connection(address, *args, **kwargs):
    _loopback_address(address)
    return _REAL_CREATE_CONNECTION(address, *args, **kwargs)


def _loopback_lookup(host, *args, **kwargs):
    assert host in {"127.0.0.1", "::1"}, "offline test attempted DNS"
    return _REAL_GETADDRINFO(host, *args, **kwargs)


def _http_restart_readback(root, candidate_id, expected, task):
    """New interpreter, real application routes, no provider registration."""
    root = Path(root)
    socket.create_connection = _loopback_connection
    socket.socket.connect = _loopback_connect
    socket.getaddrinfo = _loopback_lookup
    os.environ["APP_MODE"] = "prod"
    os.environ["ADMIN_KEY"] = HEADERS["X-Admin-Key"]
    validation.EVIDENCE_REFS = MappingProxyType({"fixture_doc": "fixture"})
    validation.PREDICATES = MappingProxyType({})
    service = AssetService(root, root.parent / "gallery", root.parent / "videos")
    main._workbench_asset_service = service
    with TestClient(main.app) as client:
        assert client.get(PREFIX + "/ai/candidates/" + candidate_id).status_code == 401
        response = client.get(PREFIX + "/ai/candidates/" + candidate_id, headers=HEADERS)
        assert response.status_code == 200, response.text
        assert response.json() == expected
        assert response.headers["cache-control"] == "private, no-store"
        task_response = client.get(PREFIX + "/ai/tasks/" + task["task_id"], headers=HEADERS)
        assert task_response.status_code == 200
        assert task_response.json() == task
        content = client.get(
            PREFIX + "/ai/candidates/" + candidate_id + "/content", headers=HEADERS,
        )
        if expected["disposition"] == "private":
            assert content.status_code == 200
            assert content.content == (FIXTURES / "cfr-h264.mp4").read_bytes()
        else:
            assert content.status_code == 409
            assert client.get(
                PREFIX + "/projects/" + expected["destination_project_id"], headers=HEADERS,
            ).status_code == 200
        assert not service.runtime._leases
        assert service._ai_dispatcher is None
    print(json.dumps({"pid": os.getpid(), "verified": True}))


def _assert_process_readback(service, candidate_id, expected, task):
    service.close()
    script = (
        "import sys,json; sys.path.insert(0,'tests'); "
        "from test_video_workbench_ai_p4_http import _http_restart_readback; "
        "_http_restart_readback(*json.loads(sys.stdin.read()))"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", script],
        input=json.dumps([str(service.media.root), candidate_id, expected, task]),
        text=True, capture_output=True, timeout=60,
        cwd=Path(__file__).resolve().parents[1],
    )
    assert result.returncode == 0, result.stderr
    evidence = json.loads(result.stdout)
    assert evidence["verified"] is True and evidence["pid"] != os.getpid()
    return evidence["pid"]


def _wait_task(client, task_id):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        response = client.get(PREFIX + "/ai/tasks/" + task_id, headers=HEADERS)
        assert response.status_code == 200, response.text
        task = response.json()
        if task["state"] in {
            "completed", "failed", "cancelled", "upload_unknown",
            "submission_unknown", "interrupted",
        }:
            return task
        time.sleep(0.01)
    raise AssertionError("synthetic HTTP task did not settle")


@pytest.fixture
def http_p4(candidate_rig, monkeypatch):
    monkeypatch.setenv("APP_MODE", "prod")
    monkeypatch.setenv("ADMIN_KEY", HEADERS["X-Admin-Key"])
    monkeypatch.setattr(main, "_workbench_asset_service", candidate_rig.service)
    # The lifecycle fixture blocks network; TestClient itself needs loopback.
    monkeypatch.setattr(socket, "create_connection", _loopback_connection)
    monkeypatch.setattr(socket.socket, "connect", _loopback_connect)
    monkeypatch.setattr(socket, "getaddrinfo", _loopback_lookup)
    with TestClient(main.app) as client:
        yield client, candidate_rig


def test_http_prompt_review_edit_compare_adopt_and_refresh(http_p4):
    client, rig = http_p4
    source_before = rig.asset.storage_path.read_bytes()
    project_path = rig.service.projects._path(rig.project["project_id"])
    project_before = project_path.read_bytes()
    calls = []

    def submit(context, _uploaded):
        calls.append(context["operation"])
        if context["operation"] == "analysis":
            return FixtureReceipt("complete", result=output())
        return FixtureReceipt(
            "complete", result=(FIXTURES / "cfr-h264.mp4").read_bytes(),
        )

    rig.service.configure_ai_fixture(FixtureCallbacks(submit=submit))

    instruction_response = client.post(
        PREFIX + "/ai/projects/" + rig.project["project_id"] + "/instructions",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={
            "expected_head_revision": 0,
            "fields": fields(
                user_instruction="Change the jacket to green while preserving identity.",
            ),
        },
    )
    assert instruction_response.status_code == 200, instruction_response.text
    instruction = instruction_response.json()
    selection = {
        "project_id": rig.selection["project_id"],
        "expected_project_revision": rig.selection["expected_project_revision"],
        "clip_id": rig.selection["clip_id"],
        "source": {key: value for key, value in rig.selection["source"].items() if key != "digest"},
        "references": [],
    }

    analysis_plan_response = client.post(
        PREFIX + "/ai/analysis-plans",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={
            "instruction_ref": ins_ref(instruction),
            "profile_id": UNDERSTAND_ID,
            "parameter_values": {},
            "selection": selection,
        },
    )
    assert analysis_plan_response.status_code == 200, analysis_plan_response.text
    analysis_plan = analysis_plan_response.json()
    analysis_consent = client.post(
        PREFIX + "/ai/consents",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"plan_ref": analysis_plan["plan_ref"], "authorized_actions": ["submit"]},
    )
    assert analysis_consent.status_code == 200, analysis_consent.text
    analysis_submit = client.post(
        PREFIX + "/ai/submissions",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"consent_id": analysis_consent.json()["consent_id"]},
    )
    assert analysis_submit.status_code in {200, 202}, analysis_submit.text
    analysis_task = _wait_task(client, analysis_submit.json()["task_id"])
    assert analysis_task["state"] == "completed", analysis_task
    analysis_id = analysis_task["result"]["analysis_id"]

    analysis = client.get(
        PREFIX + "/ai/analyses/" + analysis_id + "/result", headers=HEADERS,
    )
    assert analysis.status_code == 200
    assert analysis.json()["target_description"] == output()["target_description"]
    accepted = client.post(
        PREFIX + "/ai/analyses/" + analysis_id + "/accept",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"expected_instruction_revision": instruction["revision"]},
    )
    assert accepted.status_code == 200, accepted.text
    reviewed_instruction = accepted.json()
    assert reviewed_instruction["target_origin"] == "analysis_reviewed"

    edit_plan_response = client.post(
        PREFIX + "/ai/edit-plans",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={
            "instruction_ref": ins_ref(reviewed_instruction),
            "profile_id": PROFILE_ID,
            "parameter_values": {},
            "selection": selection,
            "audio_policy": "silent",
        },
    )
    assert edit_plan_response.status_code == 200, edit_plan_response.text
    edit_plan = edit_plan_response.json()
    assert edit_plan["expected_output"]["audio_mode"] == "silent"
    edit_consent = client.post(
        PREFIX + "/ai/consents",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={
            "plan_ref": edit_plan["plan_ref"],
            "authorized_actions": ["upload", "submit"],
        },
    )
    assert edit_consent.status_code == 200, edit_consent.text
    edit_submit = client.post(
        PREFIX + "/ai/submissions",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"consent_id": edit_consent.json()["consent_id"]},
    )
    assert edit_submit.status_code in {200, 202}, edit_submit.text
    edit_task = _wait_task(client, edit_submit.json()["task_id"])
    assert edit_task["state"] == "completed"
    assert calls == ["analysis", "edit"]

    candidate_id = edit_task["result"]["candidate_id"]
    candidate = client.get(
        PREFIX + "/ai/candidates/" + candidate_id, headers=HEADERS,
    )
    assert candidate.status_code == 200
    candidate_view = candidate.json()
    assert candidate_view["preview_available"] is True
    content = client.get(
        PREFIX + "/ai/candidates/" + candidate_id + "/content", headers=HEADERS,
    )
    assert content.status_code == 200
    assert content.content == (FIXTURES / "cfr-h264.mp4").read_bytes()

    private_pid = _assert_process_readback(
        rig.service, candidate_id, candidate_view, edit_task,
    )
    restored = AssetService(
        rig.service.media.root, rig.service.gallery, rig.service.videos,
    )
    AIWorkflow(
        restored, profiles=rig.workflow.profiles,
        output_policies=rig.workflow.output_policies,
        transport_policies=rig.workflow.transport_policies,
    )
    main._workbench_asset_service = restored
    rig.service = restored
    rig.workflow = restored.ai_workflow

    accepted_candidate = client.post(
        PREFIX + "/ai/candidates/" + candidate_id + "/accept",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={
            "expected_candidate_revision": candidate_view["revision"],
            "expected_project_revision": rig.project["revision"],
        },
    )
    assert accepted_candidate.status_code == 200, accepted_candidate.text
    adoption = accepted_candidate.json()
    destination = client.get(
        PREFIX + "/projects/" + adoption["destination_project_id"],
        headers=HEADERS,
    )
    assert destination.status_code == 200
    candidate_record = next(
        item for item in rig.workflow.store.read(
            OWNER, rig.project["project_id"],
        )["candidates"] if item["candidate_id"] == candidate_id
    )
    assert any(
        ref["asset_id"] == candidate_record["asset_id"]
        for ref in destination.json()["asset_refs"]
    )
    assert adoption["destination_project_id"].startswith("prj_")

    # Refresh is read-only and exact adoption replay does not create a fork.
    refreshed_candidate = client.get(
        PREFIX + "/ai/candidates/" + candidate_id, headers=HEADERS,
    )
    assert refreshed_candidate.status_code == 200
    replay = client.post(
        PREFIX + "/ai/candidates/" + candidate_id + "/accept",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={
            "expected_candidate_revision": candidate_view["revision"],
            "expected_project_revision": rig.project["revision"],
        },
    )
    assert replay.status_code == 200
    assert replay.json() == adoption
    assert calls == ["analysis", "edit"]
    accepted_pid = _assert_process_readback(
        rig.service, candidate_id, refreshed_candidate.json(), edit_task,
    )
    assert accepted_pid != private_pid

    # Rebuild the service against the same durable root. No callback registry
    # is restored, so post-restart reads are deliberately read-only.
    profiles = rig.workflow.profiles
    output_policies = rig.workflow.output_policies
    transport_policies = rig.workflow.transport_policies
    rig.service.close()
    restored = AssetService(
        rig.service.media.root, rig.service.gallery, rig.service.videos,
    )
    AIWorkflow(
        restored,
        profiles=profiles,
        output_policies=output_policies,
        transport_policies=transport_policies,
    )
    main._workbench_asset_service = restored
    after_restart = client.get(
        PREFIX + "/ai/candidates/" + candidate_id, headers=HEADERS,
    )
    assert after_restart.status_code == 200
    assert after_restart.json()["destination_project_id"] == adoption["destination_project_id"]
    assert client.get(
        PREFIX + "/projects/" + adoption["destination_project_id"], headers=HEADERS,
    ).status_code == 200
    assert client.get(
        PREFIX + "/ai/candidates/" + candidate_id + "/content", headers=HEADERS,
    ).status_code == 409

    assert rig.asset.storage_path.read_bytes() == source_before
    assert project_path.read_bytes() == project_before


@pytest.mark.parametrize("failure", ["disconnect", "cancel"])
def test_lost_http_submission_response_keeps_worker_and_reconciles(http_p4, failure):
    client, rig = http_p4
    granted = consent(rig)
    started, release = Event(), Event()
    calls = []

    def submit(context, _uploaded):
        calls.append(context["task_id"])
        started.set()
        assert release.wait(15)
        return FixtureReceipt("complete", result=output())

    rig.service.configure_ai_fixture(FixtureCallbacks(submit=submit))
    payload = json.dumps({"consent_id": granted["consent_id"]}).encode()
    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1", "method": "POST", "scheme": "http",
        "path": PREFIX + "/ai/submissions",
        "raw_path": (PREFIX + "/ai/submissions").encode(),
        "query_string": b"", "root_path": "",
        "server": ("testserver", 80), "client": ("127.0.0.1", 12345),
        "headers": [
            (b"host", b"testserver"), (b"content-type", b"application/json"),
            (b"content-length", str(len(payload)).encode()),
            *[(name.lower().encode(), value.encode()) for name, value in HEADERS.items()],
        ],
    }
    lost = []

    async def interrupted_request():
        delivered = False

        async def receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": payload, "more_body": False}
            await asyncio.Event().wait()

        async def send(message):
            if message["type"] == "http.response.start":
                assert message["status"] in {200, 202}
                lost.append(True)
                if failure == "cancel":
                    raise asyncio.CancelledError()
                raise OSError("synthetic lost submission response")

        error = asyncio.CancelledError if failure == "cancel" else OSError
        with pytest.raises(error):
            await main.app(scope, receive, send)

    try:
        asyncio.run(interrupted_request())
        assert lost == [True]
        assert started.wait(5)
        # Recover from the consent/history, not by replaying the POST.
        reconciled = client.get(
            PREFIX + "/ai/consents/" + granted["consent_id"], headers=HEADERS,
        )
        assert reconciled.status_code == 200
        task_id = reconciled.json()["task_id"]
        assert task_id == calls[0]
        history = client.post(
            PREFIX + "/ai/projects/" + rig.project["project_id"] + "/history",
            headers=HEADERS, json={"kind": "tasks", "cursor": None, "limit": 50},
        )
        assert history.status_code == 200
        assert [item["id"] for item in history.json()["items"]] == [task_id]
        task = client.get(PREFIX + "/ai/tasks/" + task_id, headers=HEADERS).json()
        assert task["cancel_requested"] is False
        assert task["state"] == "submitted"
        assert task_id in rig.service._ai_dispatcher._threads
    finally:
        release.set()
    assert _wait_task(client, task_id)["state"] == "completed"
    assert calls == [task_id]
    state = snapshot(rig)
    assert len(state["tasks"]) == len(state["submits"]) == 1


def test_http_status_history_diagnostics_redact_private_review_and_callback(http_p4, caplog):
    client, rig = http_p4
    prompt = "SYNTHETIC_PRIVATE_HTTP_PROMPT_9171"
    target = "SYNTHETIC_PRIVATE_HTTP_TARGET_9272"
    handle = "https://synthetic.invalid/private-provider-handle-9373"
    instruction = save(rig, user_instruction=prompt, target_description=target)
    plan = make_plan(rig, instruction=instruction)
    granted = rig.workflow.grant_consent(OWNER, plan_ref(plan), ["submit"])
    calls = []

    def fail_submit(context, _uploaded):
        assert prompt in context["compiled_instruction"]
        calls.append(context["task_id"])
        raise RuntimeError(handle)

    rig.service.configure_ai_fixture(FixtureCallbacks(submit=fail_submit))
    submitted = client.post(
        PREFIX + "/ai/submissions", headers=HEADERS,
        json={"consent_id": granted["consent_id"]},
    )
    assert submitted.status_code in {200, 202}
    task = _wait_task(client, submitted.json()["task_id"])
    assert task["state"] == "submission_unknown"
    assert task["reason_code"] == "internal"
    responses = [submitted]
    for path in (
        "/ai/tasks/" + task["task_id"],
        "/ai/consents/" + granted["consent_id"],
        "/diagnostics", "/projects/" + rig.project["project_id"],
        "/assets",
    ):
        response = client.get(PREFIX + path, headers=HEADERS)
        assert response.status_code == 200
        responses.append(response)
    for kind in ("instructions", "plans", "consents", "tasks", "analyses", "candidates"):
        response = client.post(
            PREFIX + "/ai/projects/" + rig.project["project_id"] + "/history",
            headers=HEADERS, json={"kind": kind, "cursor": None, "limit": 50},
        )
        assert response.status_code == 200
        responses.append(response)
    invalid = client.post(
        PREFIX + "/ai/submissions", headers=HEADERS,
        json={"consent_id": granted["consent_id"], "private": handle},
    )
    assert invalid.status_code == 422
    responses.append(invalid)
    observed = "".join(response.text for response in responses) + caplog.text
    for marker in (prompt, target, handle, str(rig.service.media.root), HEADERS["X-Admin-Key"]):
        assert marker not in observed
    review = client.get(
        PREFIX + "/ai/projects/" + rig.project["project_id"] + "/instructions/"
        + instruction["instruction_id"], headers=HEADERS,
    )
    assert review.status_code == 200
    assert review.json()["user_instruction"] == prompt
    assert review.headers["cache-control"] == "private, no-store"
    assert client.get(
        PREFIX + "/ai/projects/" + rig.project["project_id"] + "/instructions/"
        + instruction["instruction_id"],
    ).status_code == 401
    state_path = rig.workflow.store._path(rig.project["project_id"])
    assert handle.encode() not in state_path.read_bytes()
    for path in rig.service.media.root.rglob("*.json"):
        if path != state_path:
            assert all(marker.encode() not in path.read_bytes() for marker in (prompt, target, handle))
    assert calls == [task["task_id"]]
