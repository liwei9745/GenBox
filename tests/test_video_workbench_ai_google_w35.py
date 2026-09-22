"""W3-5 preparation tests: synthetic HTTP only, no real Google request."""

import base64
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import json
import logging
from pathlib import Path

import httpx
import pytest

from video_workbench.ai.contracts import AIContractError
from video_workbench.ai import records
from video_workbench.ai.cost_gate import BoundedBillingRiskApproval
from video_workbench.ai.google_w35 import (
    COST_CAP_USD,
    FILES_UPLOAD_ENDPOINT,
    INTERACTIONS_ENDPOINT,
    MODEL_ID,
    GoogleOmniW35Transport,
    W35Controller,
    W35CostEvidence,
    W35Error,
    W35NotAuthorized,
    W35Unknown,
    W35AttemptJournal,
    build_interaction_payload,
    callbacks_for_transport,
    prepare_preflight,
    run_with_transport,
)
from video_workbench.ai.omni_wire import parse_inline_response
from video_workbench.assets import WORKSPACE_OWNER
from test_video_workbench_ai_lifecycle import rig, FIXTURES, snapshot
from test_video_workbench_ai_runner import queued


ROOT = Path(__file__).resolve().parent / "fixtures" / "video_workbench"
SOURCE = ROOT / "cfr-h264.mp4"
KEY = "synthetic-w35-key"
MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isommp42"


@pytest.fixture(autouse=True)
def prohibit_real_http(monkeypatch):
    def blocked(*_args, **_kwargs):
        pytest.fail("W3-5 tests must never use real HTTP")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)


def fake_probe(_path):
    return {
        "mime_type": "video/mp4",
        "byte_length": SOURCE.stat().st_size,
        "duration_us": 2_000_000,
        "audio_streams": 0,
        "width": 640,
        "height": 360,
        "video_codec": "h264",
    }


def inline_payload(interaction_id="interaction1"):
    return json.dumps({
        "id": interaction_id,
        "status": "completed",
        "model": MODEL_ID,
        "object": "interaction",
        "steps": [{
            "type": "model_output",
            "content": [{
                "type": "video",
                "mime_type": "video/mp4",
                "data": base64.b64encode(MP4).decode("ascii"),
            }],
        }],
    }, separators=(",", ":")).encode()


def client_factory(handler):
    def factory(**kwargs):
        assert kwargs["follow_redirects"] is False
        assert kwargs["trust_env"] is False
        return httpx.Client(transport=httpx.MockTransport(handler), **kwargs)
    return factory


@pytest.fixture
def make_transport(tmp_path):
    journals = []

    def make(key, **kwargs):
        # Synthetic attestations exercise the real gate, never real billing.
        controller = W35Controller(prepare_preflight(
            SOURCE, 0, 2_000_000, probe=fake_probe,
        ))
        permit = controller.arm(
            real_request_approved=True, estimated_cost_usd=5,
            cost_evidence=W35CostEvidence(True, 5, 5, True, True),
        )
        journal = kwargs.pop("journal", None)
        if journal is None:
            journal = W35AttemptJournal(tmp_path / f"mock-attempt-{len(journals)}.jsonl")
        journals.append(journal)
        return GoogleOmniW35Transport(
            key, controller=controller, permit=permit, journal=journal, **kwargs,
        )

    yield make
    for journal in journals:
        journal.close()


def test_preflight_is_fixture_bound_silent_and_does_not_authorize():
    result = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    assert result.model == MODEL_ID
    assert result.files_upload_endpoint == FILES_UPLOAD_ENDPOINT
    assert result.interactions_endpoint == INTERACTIONS_ENDPOINT
    assert result.source_audio_streams == 0
    assert (result.source_width, result.source_height) == (640, 360)
    assert result.response_resolution == "360p"
    assert result.response_aspect_ratio == "16:9"
    assert result.response_delivery == "uri"
    assert result.output_audio_policy == "silent_required"
    assert result.real_request_approved is False
    assert result.submission_permit_available is True
    assert result.old_image_path_blocked is True
    assert result.cost_cap_usd == "5.00"


def test_preflight_rejects_a_model_different_from_the_fixed_submission():
    with pytest.raises(W35Error):
        prepare_preflight(
            SOURCE, 0, 2_000_000, model="gemini-omni-flash-preview",
            fixture_root=ROOT, probe=fake_probe,
        )


def test_w35_model_matches_the_official_parser_identity():
    assert parse_inline_response(
        inline_payload(), expected_interaction_id="interaction1",
    ).data == MP4
    assert GoogleOmniW35Transport.receive_inline(
        inline_payload(), "interaction1",
    ).data == MP4


def test_w35_rejects_output_from_a_different_model():
    payload = json.loads(inline_payload())
    payload["model"] = "gemini-omni-flash-preview"
    with pytest.raises(AIContractError):
        GoogleOmniW35Transport.receive_inline(
            json.dumps(payload).encode(), "interaction1",
        )


@pytest.mark.parametrize("start,end", [
    (-1, 1), (1, 0), (0, 10_000_001), (0, 2_000_001),
])
def test_preflight_rejects_unbounded_intervals(start, end):
    with pytest.raises(W35Error):
        prepare_preflight(SOURCE, start, end, fixture_root=ROOT, probe=fake_probe)


def test_preflight_rejects_audio_and_private_paths(tmp_path):
    def with_audio(_path):
        facts = fake_probe(_path)
        return {**facts, "audio_streams": 1}

    with pytest.raises(W35Error):
        prepare_preflight(SOURCE, 0, 1_000_000, fixture_root=ROOT, probe=with_audio)
    private = tmp_path / "private.mp4"
    private.write_bytes(b"not uploaded")
    with pytest.raises(W35Error):
        prepare_preflight(private, 0, 1_000_000, fixture_root=ROOT, probe=fake_probe)


def test_preflight_rejects_canvas_without_exact_omni_output_mapping():
    def unsupported(_path):
        return {**fake_probe(_path), "width": 854, "height": 480}

    with pytest.raises(W35Error):
        prepare_preflight(SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=unsupported)


@pytest.mark.parametrize(("width", "height", "resolution", "ratio"), [
    (640, 360, "360p", "16:9"), (360, 640, "360p", "9:16"),
    (1280, 720, "720p", "16:9"), (720, 1280, "720p", "9:16"),
    (1920, 1080, "1080p", "16:9"), (1080, 1920, "1080p", "9:16"),
    (3840, 2160, "4k", "16:9"), (2160, 3840, "4k", "9:16"),
])
def test_preflight_maps_only_exact_supported_output_canvas(
    width, height, resolution, ratio,
):
    def sized(_path):
        return {**fake_probe(_path), "width": width, "height": height}

    result = prepare_preflight(SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=sized)
    assert result.response_resolution == resolution
    assert result.response_aspect_ratio == ratio
    assert result.response_delivery == "uri"


def test_payload_is_files_backed_video_edit_and_not_image_path():
    payload = build_interaction_payload(
        "https://generativelanguage.googleapis.com/v1beta/files/source1",
        "remove the red marker",
        resolution="360p", aspect_ratio="16:9", delivery="uri",
    )
    assert payload["model"] == MODEL_ID
    assert payload["input"][0] == {
        "type": "video",
        "uri": "https://generativelanguage.googleapis.com/v1beta/files/source1",
    }
    assert payload["input"][1] == {
        "type": "text",
        "text": "remove the red marker",
    }
    assert "generation_config" not in payload
    assert payload["response_format"] == {
        "type": "video", "resolution": "360p",
        "aspect_ratio": "16:9", "delivery": "uri",
    }
    assert "image" not in json.dumps(payload)


def test_transport_upload_submit_and_inline_receive_once(caplog, make_transport):
    caplog.set_level(logging.DEBUG)
    calls = []

    def handler(request):
        calls.append(request)
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            assert request.headers["x-goog-api-key"] == KEY
            assert request.headers["x-goog-upload-command"] == "start"
            return httpx.Response(
                200,
                headers={
                    "x-goog-upload-url":
                    "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1",
                },
            )
        if request.url.path.endswith("/upload/v1beta/files/upload1"):
            assert "x-goog-api-key" not in request.headers
            assert request.content == SOURCE.read_bytes()
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.url.path.endswith("/files/source1"):
            if request.method == "DELETE":
                return httpx.Response(204)
            return httpx.Response(
                200, json={"name": "files/source1", "state": "ACTIVE"},
            )
        if request.url == httpx.URL(INTERACTIONS_ENDPOINT):
            assert request.headers["x-goog-api-key"] == KEY
            body = json.loads(request.content)
            assert body == build_interaction_payload(
                "https://generativelanguage.googleapis.com/v1beta/files/source1",
                "make the subject wave",
                resolution="360p", aspect_ratio="16:9", delivery="uri",
            )
            return httpx.Response(200, content=inline_payload())
        raise AssertionError(request.url)

    transport = make_transport(
        KEY, client_factory=client_factory(handler), sleep=lambda _: None,
    )
    file_name = transport.upload(SOURCE.read_bytes())
    response = transport.submit(file_name, "make the subject wave")
    interaction_id = transport._interaction
    result = transport.receive(response, interaction_id)
    assert file_name == "files/source1"
    assert interaction_id == "interaction1"
    assert result.data == MP4
    assert transport.upload_calls == transport.submit_calls == 1
    assert sum(item.method == "POST" for item in calls) == 3
    assert sum(item.method == "GET" for item in calls) == 1

    with pytest.raises(W35Error):
        transport.submit(file_name, "second submission")
    assert transport.cleanup() == "cleaned"
    assert all(value not in caplog.text for value in
               (KEY, "source1", "upload1", "interaction1", "x-goog-api-key"))


def test_transport_uri_receive_is_bounded_and_key_stays_in_headers(make_transport):
    calls = []
    uri_payload = json.dumps({
        "id": "interaction1", "status": "completed", "model": MODEL_ID,
        "object": "interaction", "steps": [{
            "type": "model_output",
            "content": [{
                "type": "video",
                "mime_type": "video/mp4",
                "uri": "https://generativelanguage.googleapis.com/v1beta/files/result1",
            }],
        }],
    }, separators=(",", ":")).encode()

    def handler(request):
        calls.append(request)
        if request.url.path.endswith("/interactions/interaction1"):
            return httpx.Response(200, content=uri_payload)
        if request.url.path.endswith("/files/result1"):
            assert request.headers["x-goog-api-key"] == KEY
            return httpx.Response(
                200, json={"name": "files/result1", "state": "ACTIVE"},
            )
        if request.url.path.endswith("/files/result1:download"):
            assert request.headers["x-goog-api-key"] == KEY
            return httpx.Response(
                200, headers={"content-type": "video/mp4"}, content=MP4,
            )
        raise AssertionError(request.url)

    transport = make_transport(
        KEY, client_factory=client_factory(handler), sleep=lambda _: None,
    )
    result = transport.receive(uri_payload, "interaction1")
    assert result.data == MP4
    assert all(KEY not in str(request.url) for request in calls)


def test_controller_requires_separate_approval_and_consumes_single_permit():
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    controller = W35Controller(preflight)
    evidence = W35CostEvidence(
        price_card_verified=True,
        worst_case_cost_usd=5,
        account_hard_stop_usd=5,
        account_hard_stop_verified=True,
        worst_case_verified=True,
    )
    with pytest.raises(W35NotAuthorized):
        controller.arm(real_request_approved=False, estimated_cost_usd=1)
    permit = controller.arm(
        real_request_approved=True, estimated_cost_usd=5, cost_evidence=evidence,
    )
    controller.consume(permit)
    with pytest.raises(W35NotAuthorized):
        controller.consume(permit)
    with pytest.raises(W35Error):
        controller.arm(real_request_approved=True, estimated_cost_usd=5,
                       cost_evidence=evidence)


def editing_bounded_risk(**changes):
    values = {
        "channel": "editing",
        "application_estimate_cap_usd": Decimal("5.00"),
        "user_approved": True,
        "no_hard_stop_acknowledged": True,
        "decision_revision": 1,
    }
    values.update(changes)
    return BoundedBillingRiskApproval(**values)


def test_controller_accepts_channel_specific_bounded_risk_without_hard_stop():
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    controller = W35Controller(preflight)
    evidence = W35CostEvidence(True, 5, None, False, True)
    with pytest.raises(W35NotAuthorized, match="风险确认"):
        controller.arm(
            real_request_approved=True,
            estimated_cost_usd=5,
            cost_evidence=evidence,
        )
    permit = controller.arm(
        real_request_approved=True,
        estimated_cost_usd=5,
        cost_evidence=evidence,
        bounded_risk_approval=editing_bounded_risk(),
    )
    controller.consume(permit)
    with pytest.raises(W35NotAuthorized, match="已使用"):
        controller.consume(permit)


@pytest.mark.parametrize("changes", [
    {"channel": "understanding"},
    {"application_estimate_cap_usd": Decimal("5.01")},
    {"decision_revision": 0},
    {"user_approved": False},
    {"no_hard_stop_acknowledged": False},
])
def test_controller_rejects_wrong_or_incomplete_editing_risk_approval(changes):
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    with pytest.raises(W35NotAuthorized):
        W35Controller(preflight).arm(
            real_request_approved=True,
            estimated_cost_usd=5,
            cost_evidence=W35CostEvidence(True, 5, None, False, True),
            bounded_risk_approval=editing_bounded_risk(**changes),
        )


def test_controller_rejects_unverified_numeric_hard_stop_despite_risk_approval():
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    with pytest.raises(W35NotAuthorized, match="未核验"):
        W35Controller(preflight).arm(
            real_request_approved=True,
            estimated_cost_usd=5,
            cost_evidence=W35CostEvidence(True, 5, 5, False, True),
            bounded_risk_approval=editing_bounded_risk(),
        )


@pytest.mark.parametrize("evidence", [
    W35CostEvidence(False, 5, None, False, True),
    W35CostEvidence(True, 5, None, False, False),
    W35CostEvidence(True, Decimal("5.01"), None, False, True),
])
def test_editing_risk_never_replaces_price_or_worst_case_evidence(evidence):
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    with pytest.raises(W35NotAuthorized):
        W35Controller(preflight).arm(
            real_request_approved=True,
            estimated_cost_usd=5,
            cost_evidence=evidence,
            bounded_risk_approval=editing_bounded_risk(),
        )


def test_editing_risk_record_has_no_credential_or_remote_identity():
    text = repr(editing_bounded_risk())
    assert KEY not in text
    for token in ("files/", "interactions/", "http://", "https://"):
        assert token not in text


def test_controller_rejects_estimate_over_cap():
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    with pytest.raises(W35NotAuthorized):
        W35Controller(preflight).arm(
            real_request_approved=True, estimated_cost_usd=COST_CAP_USD + 1,
        )


def test_controller_rejects_without_external_cost_evidence():
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    with pytest.raises(W35NotAuthorized):
        W35Controller(preflight).arm(
            real_request_approved=True, estimated_cost_usd=5,
        )


@pytest.mark.parametrize("evidence", [
    W35CostEvidence(False, 1, 5, True, True),
    W35CostEvidence(True, 5, 5, False, True),
    W35CostEvidence(True, 5, 5, True, False),
    W35CostEvidence(True, 5.001, 5, True, True),
    W35CostEvidence(True, 4, 5.001, True, True),
    W35CostEvidence(True, 4, 3, True, True),
])
def test_controller_rejects_unverified_or_over_cap_cost_evidence(evidence):
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    with pytest.raises(W35NotAuthorized):
        W35Controller(preflight).arm(
            real_request_approved=True,
            estimated_cost_usd=5,
            cost_evidence=evidence,
        )


def test_controller_rejects_estimate_below_verified_worst_case():
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    evidence = W35CostEvidence(True, 5, 5, True, True)
    with pytest.raises(W35NotAuthorized):
        W35Controller(preflight).arm(
            real_request_approved=True,
            estimated_cost_usd=4,
            cost_evidence=evidence,
        )


def test_callbacks_use_private_candidate_runner_boundary_only(make_transport):
    source = SOURCE.read_bytes()
    transport = make_transport(
        KEY, client_factory=client_factory(lambda request: httpx.Response(500)),
    )
    callbacks = callbacks_for_transport(transport, lambda _context: source)
    assert callbacks.upload is not None
    assert callbacks.submit is not None
    assert callbacks.download is not None


def test_callbacks_finish_in_private_candidate_only(rig, make_transport):
    calls = []

    def handler(request):
        calls.append(request)
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            return httpx.Response(
                200,
                headers={
                    "x-goog-upload-url":
                    "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1",
                },
            )
        if request.url.path.endswith("/upload/v1beta/files/upload1"):
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.url.path.endswith("/files/source1"):
            if request.method == "DELETE":
                return httpx.Response(204)
            return httpx.Response(
                200, json={"name": "files/source1", "state": "ACTIVE"},
            )
        if request.url == httpx.URL(INTERACTIONS_ENDPOINT):
            payload = json.loads(inline_payload("interaction1"))
            payload["steps"][0]["content"][0]["data"] = base64.b64encode(
                FIXTURES.joinpath("cfr-h264.mp4").read_bytes(),
            ).decode("ascii")
            return httpx.Response(
                200, content=json.dumps(payload, separators=(",", ":")).encode(),
            )
        raise AssertionError(request.url)

    task, _, plan = queued(rig, mode="separate_upload", operation="edit")
    compiled = rig.workflow._value(
        snapshot(rig), plan["binding"]["compiled_digest"], "compiled",
    )
    source_bytes = FIXTURES.joinpath("cfr-h264.mp4").read_bytes()
    transport = make_transport(
        KEY, client_factory=client_factory(handler), sleep=lambda _: None,
    )
    finished = run_with_transport(
        rig.workflow, WORKSPACE_OWNER, task["task_id"], transport,
        lambda _context: source_bytes,
    )
    assert transport.cleanup_state == "cleaned"
    assert finished["state"] == "completed"
    state = rig.workflow.store.read(WORKSPACE_OWNER, rig.project["project_id"])
    assert len(state["candidates"]) == 1
    assert state["candidates"][0]["disposition"] == "private"
    assert sum(item.method == "POST" for item in calls) == 3
    uploaded = next(
        item for item in calls
        if item.url.path.endswith("/upload/v1beta/files/upload1")
    )
    assert uploaded.content == source_bytes
    submitted = next(item for item in calls if item.url == httpx.URL(INTERACTIONS_ENDPOINT))
    assert json.loads(submitted.content)["input"][1]["text"] == compiled


def authorized_context(rig):
    task, _, plan = queued(rig, mode="separate_upload", operation="edit")
    compiled = rig.workflow._value(
        snapshot(rig), plan["binding"]["compiled_digest"], "compiled",
    )
    return {
        "task_id": task["task_id"],
        "operation": "edit",
        "plan": deepcopy(plan),
        "compiled_instruction": compiled,
        "idempotency_key": "submit-1",
    }


@pytest.mark.parametrize("case,message", [
    ("operation", "仅允许已授权"),
    ("plan", "授权计划缺失"),
    ("source", "授权素材绑定缺失"),
    ("interval", "素材区间与授权预检不一致"),
    ("instruction", "审核指令与授权计划不一致"),
    ("idempotency", "幂等授权上下文缺失"),
    ("type", "服务端解析的素材与预检不一致"),
    ("length", "服务端解析的素材与预检不一致"),
    ("digest", "实际素材与授权计划不一致"),
    ("subrange", "禁止上传区间外素材"),
])
def test_callbacks_reject_each_unbound_input_before_network(make_transport, rig, case, message):
    context = authorized_context(rig)
    assert records.make_value("compiled", context["compiled_instruction"])["digest"] == (
        context["plan"]["binding"]["compiled_digest"]
    )
    selected = SOURCE.read_bytes()
    calls = []
    transport = make_transport(
        KEY, client_factory=client_factory(lambda request: calls.append(request) or httpx.Response(500)),
    )
    if case == "operation":
        context["operation"] = "analysis"
    elif case == "plan":
        context.pop("plan")
    elif case == "source":
        context["plan"]["binding"].pop("source")
    elif case == "interval":
        context["plan"]["binding"]["source"]["source_in_us"] = 1
    elif case == "instruction":
        context["compiled_instruction"] += "changed"
    elif case == "idempotency":
        context.pop("idempotency_key")
    elif case == "type":
        selected = bytearray(selected)
    elif case == "length":
        selected = selected[:-1]
    elif case == "digest":
        selected = bytes([selected[0] ^ 1]) + selected[1:]
    elif case == "subrange":
        context["plan"]["binding"]["source"]["source_in_us"] = 1_000_000
        transport.preflight = replace(
            transport.preflight, selected_in_us=1_000_000, selected_duration_us=1_000_000,
        )
    callbacks = callbacks_for_transport(transport, lambda _context: selected)
    with pytest.raises(W35Error, match=message):
        callbacks.upload(context)
    assert transport.upload_calls == 0
    assert calls == []


def test_files_must_be_active_before_submit(make_transport):
    def handler(request):
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            return httpx.Response(200, headers={
                "x-goog-upload-url":
                "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1",
            })
        if request.url.path.endswith("/upload/v1beta/files/upload1"):
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.url.path.endswith("/files/source1"):
            return httpx.Response(
                200, json={"name": "files/source1", "state": "PROCESSING"},
            )
        raise AssertionError(request.url)

    transport = make_transport(
        KEY, client_factory=client_factory(handler), sleep=lambda _: None,
    )
    with pytest.raises(W35Unknown):
        transport.upload(SOURCE.read_bytes())
    with pytest.raises(W35Error):
        transport.submit("files/source1", "edit")


def test_interrupted_upload_is_not_retried_or_deleted_without_identity(make_transport):
    def handler(request):
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            raise httpx.ReadError("disconnected")
        raise AssertionError(request.url)

    transport = make_transport(
        KEY, client_factory=client_factory(handler),
    )
    with pytest.raises(W35Unknown):
        transport.upload(SOURCE.read_bytes())
    assert transport.upload_calls == 1
    assert transport.cleanup_state == "cleanup_pending"


def test_cleanup_failure_is_pending_and_delete_is_not_retried(make_transport):
    calls = []

    def handler(request):
        calls.append(request)
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            return httpx.Response(200, headers={
                "x-goog-upload-url":
                "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1",
            })
        if request.url.path.endswith("/upload/v1beta/files/upload1"):
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.url.path.endswith("/files/source1") and request.method == "GET":
            return httpx.Response(
                200, json={"name": "files/source1", "state": "ACTIVE"},
            )
        if request.method == "DELETE":
            return httpx.Response(500)
        raise AssertionError(request.url)

    transport = make_transport(
        KEY, client_factory=client_factory(handler), sleep=lambda _: None,
    )
    assert transport.upload(SOURCE.read_bytes()) == "files/source1"
    assert transport.cleanup() == "cleanup_pending"
    assert transport.cleanup() == "cleanup_pending"
    assert sum(item.method == "DELETE" for item in calls) == 1


def test_journal_is_exclusive_and_redacted(tmp_path):
    path = tmp_path / "attempt.jsonl"
    journal = W35AttemptJournal(path)
    journal.write(stage="failed", cleanup="cleanup_pending",
                  failure="submission_unknown")
    journal.close()
    assert "source1" not in path.read_text()
    with pytest.raises(W35NotAuthorized):
        W35AttemptJournal(path)


def test_real_transport_refuses_missing_gate_without_network():
    with pytest.raises(W35NotAuthorized):
        GoogleOmniW35Transport(KEY)


@pytest.mark.parametrize("missing", ["journal", "controller", "permit", "consumed"])
def test_custom_client_factory_cannot_bypass_admission(tmp_path, missing):
    calls = []

    def custom_factory(**kwargs):
        calls.append(kwargs)
        pytest.fail("unauthorized custom factory must not be invoked")

    controller = W35Controller(prepare_preflight(SOURCE, 0, 2_000_000, probe=fake_probe))
    permit = controller.arm(
        real_request_approved=True, estimated_cost_usd=5,
        cost_evidence=W35CostEvidence(True, 5, 5, True, True),
    )
    journal = W35AttemptJournal(tmp_path / "attempt.jsonl")
    if missing == "consumed":
        controller.consume(permit)
    try:
        with pytest.raises(W35NotAuthorized):
            GoogleOmniW35Transport(
                KEY, client_factory=custom_factory,
                journal=None if missing == "journal" else journal,
                controller=None if missing == "controller" else controller,
                permit=None if missing == "permit" else permit,
            )
        assert calls == []
    finally:
        journal.close()


def test_real_transport_consumes_permit_and_journal_once_without_network(tmp_path):
    preflight = prepare_preflight(SOURCE, 0, 2_000_000, probe=fake_probe)
    controller = W35Controller(preflight)
    permit = controller.arm(
        real_request_approved=True, estimated_cost_usd=5,
        cost_evidence=W35CostEvidence(True, 5, 5, True, True),
    )
    journal = W35AttemptJournal(tmp_path / "attempt.jsonl")
    # Construction only: no upload/submit, cleanup is a local no-op.
    with GoogleOmniW35Transport(KEY, journal=journal,
                               controller=controller, permit=permit):
        assert permit.used
        with pytest.raises(W35NotAuthorized):
            GoogleOmniW35Transport(KEY, journal=journal,
                                   controller=controller, permit=permit)


@pytest.mark.parametrize("value", [None, True, 0, -1, "NaN", "Infinity"])
def test_cost_gate_rejects_invalid_worst_case(value):
    controller = W35Controller(prepare_preflight(SOURCE, 0, 2_000_000, probe=fake_probe))
    with pytest.raises(W35Error):
        controller.arm(real_request_approved=True, estimated_cost_usd=5,
                       cost_evidence=W35CostEvidence(True, value, 5, True, True))


def test_cost_gate_cannot_expand_approved_cap():
    preflight = prepare_preflight(SOURCE, 0, 2_000_000, probe=fake_probe)
    with pytest.raises(W35NotAuthorized):
        W35Controller(replace(preflight, cost_cap_usd="6")).arm(
            real_request_approved=True, estimated_cost_usd=6,
            cost_evidence=W35CostEvidence(True, 6, 6, True, True),
        )


@pytest.mark.parametrize("failure", ["disconnect", "timeout", "pending", "http500"])
def test_submission_uncertainty_cleans_once_and_never_polls_or_resubmits(
    tmp_path, failure, make_transport,
):
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path))
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            return httpx.Response(200, headers={"x-goog-upload-url":
                "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1"})
        if request.url.path.endswith("/upload1"):
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.method == "DELETE":
            assert request.url.path == "/v1beta/files/source1"
            return httpx.Response(204)
        if request.url.path == "/v1beta/files/source1":
            return httpx.Response(200, json={"name": "files/source1", "state": "ACTIVE"})
        assert request.url == httpx.URL(INTERACTIONS_ENDPOINT)
        if failure == "disconnect":
            raise httpx.ReadError("private-provider-response")
        if failure == "timeout":
            raise httpx.ReadTimeout("private-provider-response")
        return httpx.Response(500 if failure == "http500" else 200,
                              json={"id": "interaction1", "status": "in_progress"})

    path = tmp_path / "attempt.jsonl"
    transport = make_transport(
        KEY, journal=W35AttemptJournal(path), client_factory=client_factory(handler),
    )
    with transport:
        name = transport.upload(SOURCE.read_bytes())
        with pytest.raises(W35Unknown):
            transport.submit(name, "synthetic instruction")
        with pytest.raises(W35Error):
            transport.submit(name, "synthetic instruction")
        with pytest.raises(W35Error):
            transport.poll("interaction1")
    assert transport.submit_calls == transport.upload_calls == 1
    assert transport.failure_code == "submission_unknown"
    assert transport.cleanup_state == "cleaned"
    assert len(calls) == 5
    text = path.read_text()
    assert "submission_unknown" in text
    assert all(value not in text for value in (KEY, "source1", "interaction1",
                                              "private-provider-response"))


@pytest.mark.parametrize("state", ["FAILED", None, "UNKNOWN"])
def test_nonactive_files_are_cleaned_without_submission(state, make_transport):
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            return httpx.Response(200, headers={"x-goog-upload-url":
                "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1"})
        if request.url.path.endswith("/upload1"):
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(200, json={"name": "files/source1", "state": state})

    transport = make_transport(KEY, client_factory=client_factory(handler))
    with transport:
        with pytest.raises(W35Error):
            transport.upload(SOURCE.read_bytes())
        with pytest.raises(W35Error):
            transport.submit("files/source1", "synthetic")
    assert transport.submit_calls == 0
    assert calls == ["POST", "POST", "GET", "DELETE"]


def test_duplicate_result_fields_rejected_without_download(make_transport):
    payload = inline_payload().replace(b'"status":"completed"',
        b'"status":"failed","status":"completed"')
    transport = make_transport(KEY, client_factory=client_factory(
        lambda _: pytest.fail("must not make a request")))
    with pytest.raises(W35Error):
        transport.receive(payload, "interaction1")


def test_files_poll_deadline_stops_before_submit_and_still_cleans(make_transport):
    ticks = iter([0, 0, 601])
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            return httpx.Response(200, headers={"x-goog-upload-url":
                "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1"})
        if request.url.path.endswith("/upload1"):
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(200, json={"name": "files/source1", "state": "ACTIVE"})

    transport = make_transport(
        KEY, client_factory=client_factory(handler), clock=lambda: next(ticks),
    )
    with transport:
        with pytest.raises(W35Unknown):
            transport.upload(SOURCE.read_bytes())
    assert transport.submit_calls == 0
    assert transport.cleanup_state == "cleaned"
    assert calls == ["POST", "POST", "GET", "DELETE"]


@pytest.mark.parametrize("failure", ["disconnect", "wrong_mime", "oversized"])
def test_result_download_failure_is_bounded_and_not_retried(monkeypatch, failure, make_transport):
    import video_workbench.ai.google_w35 as module
    monkeypatch.setattr(module, "MAX_INLINE_VIDEO_BYTES", 32)
    body = json.loads(inline_payload())
    body["steps"][0]["content"][0] = {
        "type": "video", "mime_type": "video/mp4",
        "uri": "https://generativelanguage.googleapis.com/v1beta/files/result1:download?alt=media",
    }
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/files/result1"):
            return httpx.Response(200, json={"name": "files/result1", "state": "ACTIVE"})
        if failure == "disconnect":
            raise httpx.ReadError("private-download-response")
        return httpx.Response(200, content=MP4 * 5,
            headers={"content-type": "text/plain" if failure == "wrong_mime" else "video/mp4"})

    transport = make_transport(KEY, client_factory=client_factory(handler))
    # Direct receiver rejects bytes; no candidate pipeline is entered.
    with pytest.raises(W35Error):
        transport.receive(json.dumps(body).encode(), "interaction1")
    assert calls == ["/v1beta/files/result1", "/v1beta/files/result1:download"]


def test_cleanup_disconnect_remains_pending_and_journal_retains_failure(tmp_path, make_transport):
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.url == httpx.URL(FILES_UPLOAD_ENDPOINT):
            return httpx.Response(200, headers={"x-goog-upload-url":
                "https://generativelanguage.googleapis.com/upload/v1beta/files/upload1"})
        if request.url.path.endswith("/upload1"):
            return httpx.Response(200, json={"file": {"name": "files/source1"}})
        if request.method == "DELETE":
            raise httpx.ReadTimeout("private-cleanup-response")
        return httpx.Response(200, json={"name": "files/source1", "state": "ACTIVE"})

    path = tmp_path / "attempt.jsonl"
    transport = make_transport(
        KEY, journal=W35AttemptJournal(path), client_factory=client_factory(handler),
    )
    with transport:
        transport.upload(SOURCE.read_bytes())
    assert transport.cleanup() == "cleanup_pending"
    assert calls.count("DELETE") == 1
    events = [json.loads(line) for line in path.read_text().splitlines()]
    assert events[-1] == {"stage": "cleanup", "cleanup": "cleanup_pending",
                          "failure": "cleanup_failed"}
    assert "private-cleanup-response" not in path.read_text()


def test_module_does_not_import_legacy_image_omni_path():
    source = Path(__file__).parents[1].joinpath(
        "video_workbench", "ai", "google_w35.py",
    ).read_text(encoding="utf-8")
    assert "from providers.google_video" not in source
    assert "import providers.google_video" not in source
    assert "build_request(" not in source
