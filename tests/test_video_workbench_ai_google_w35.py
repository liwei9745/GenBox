"""W3-5 preparation tests: synthetic HTTP only, no real Google request."""

import base64
import json
from pathlib import Path

import httpx
import pytest

from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.google_w35 import (
    COST_CAP_USD,
    FILES_UPLOAD_ENDPOINT,
    INTERACTIONS_ENDPOINT,
    MODEL_ID,
    GoogleOmniW35Transport,
    W35Controller,
    W35Error,
    W35NotAuthorized,
    build_interaction_payload,
    callbacks_for_transport,
    prepare_preflight,
)
from video_workbench.ai.runner import AIRunner
from video_workbench.ai.omni_wire import parse_inline_response
from video_workbench.assets import WORKSPACE_OWNER
from test_video_workbench_ai_lifecycle import rig, FIXTURES
from test_video_workbench_ai_runner import queued


ROOT = Path(__file__).resolve().parent / "fixtures" / "video_workbench"
SOURCE = ROOT / "cfr-h264.mp4"
KEY = "synthetic-w35-key"
MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isommp42"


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


def test_preflight_is_fixture_bound_silent_and_does_not_authorize():
    result = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    assert result.model == MODEL_ID
    assert result.files_upload_endpoint == FILES_UPLOAD_ENDPOINT
    assert result.interactions_endpoint == INTERACTIONS_ENDPOINT
    assert result.source_audio_streams == 0
    assert result.output_audio_policy == "silent_required"
    assert result.real_request_approved is False
    assert result.submission_permit_available is True
    assert result.old_image_path_blocked is True
    assert result.cost_cap_usd == "5.00"


def test_preflight_rejects_a_model_different_from_the_fixed_submission():
    with pytest.raises(W35Error):
        prepare_preflight(
            SOURCE, 0, 2_000_000, model="gemini-omni-1.1-flash",
            fixture_root=ROOT, probe=fake_probe,
        )


def test_w35_model_opt_in_does_not_broaden_the_existing_parser_default():
    with pytest.raises(AIContractError):
        parse_inline_response(
            inline_payload(), expected_interaction_id="interaction1",
        )
    assert GoogleOmniW35Transport.receive_inline(
        inline_payload(), "interaction1",
    ).data == MP4


def test_w35_rejects_output_from_a_different_model():
    payload = json.loads(inline_payload())
    payload["model"] = "gemini-omni-1.1-flash"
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


def test_payload_is_files_backed_video_edit_and_not_image_path():
    payload = build_interaction_payload(
        "https://generativelanguage.googleapis.com/v1beta/files/source1",
        "remove the red marker",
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
    assert "response_format" not in payload
    assert "image" not in json.dumps(payload)


def test_transport_upload_submit_poll_and_inline_receive_once():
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
        if request.url == httpx.URL(INTERACTIONS_ENDPOINT):
            assert request.headers["x-goog-api-key"] == KEY
            body = json.loads(request.content)
            assert body == build_interaction_payload(
                "https://generativelanguage.googleapis.com/v1beta/files/source1",
                "make the subject wave",
            )
            return httpx.Response(200, json={"id": "interaction1"})
        if request.url.path.endswith("/interactions/interaction1"):
            return httpx.Response(200, content=inline_payload())
        raise AssertionError(request.url)

    transport = GoogleOmniW35Transport(
        KEY, client_factory=client_factory(handler), sleep=lambda _: None,
    )
    file_name = transport.upload(SOURCE.read_bytes())
    interaction_id = transport.submit(file_name, "make the subject wave")
    result = transport.receive(transport.poll(interaction_id), interaction_id)
    assert file_name == "files/source1"
    assert interaction_id == "interaction1"
    assert result.data == MP4
    assert transport.upload_calls == transport.submit_calls == 1
    assert sum(item.method == "POST" for item in calls) == 3
    assert sum(item.method == "GET" for item in calls) == 1

    with pytest.raises(W35Error):
        transport.submit(file_name, "second submission")


def test_transport_uri_receive_is_bounded_and_key_stays_in_headers():
    calls = []
    uri_payload = json.dumps({
        "id": "interaction1", "status": "completed", "model": MODEL_ID,
        "object": "interaction", "steps": [{
            "type": "model_output",
            "content": [{
                "type": "video",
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
            return httpx.Response(200, json={"state": "ACTIVE"})
        if request.url.path.endswith("/files/result1:download"):
            assert request.headers["x-goog-api-key"] == KEY
            return httpx.Response(200, content=MP4)
        raise AssertionError(request.url)

    transport = GoogleOmniW35Transport(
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
    with pytest.raises(W35NotAuthorized):
        controller.arm(real_request_approved=False, estimated_cost_usd=1)
    permit = controller.arm(real_request_approved=True, estimated_cost_usd=5)
    controller.consume(permit)
    with pytest.raises(W35NotAuthorized):
        controller.consume(permit)


def test_controller_rejects_estimate_over_cap():
    preflight = prepare_preflight(
        SOURCE, 0, 2_000_000, fixture_root=ROOT, probe=fake_probe,
    )
    with pytest.raises(W35NotAuthorized):
        W35Controller(preflight).arm(
            real_request_approved=True, estimated_cost_usd=COST_CAP_USD + 1,
        )


def test_callbacks_use_private_candidate_runner_boundary_only():
    source = SOURCE.read_bytes()
    transport = GoogleOmniW35Transport(
        KEY, client_factory=client_factory(lambda request: httpx.Response(500)),
    )
    callbacks = callbacks_for_transport(transport, source, "reviewed instruction")
    assert callbacks.upload is not None
    assert callbacks.submit is not None
    assert callbacks.poll is not None
    assert callbacks.download is not None


def test_callbacks_finish_in_private_candidate_only(rig):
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
        if request.url == httpx.URL(INTERACTIONS_ENDPOINT):
            return httpx.Response(200, json={"id": "interaction1"})
        if request.url.path.endswith("/interactions/interaction1"):
            payload = json.loads(inline_payload("interaction1"))
            payload["steps"][0]["content"][0]["data"] = base64.b64encode(
                FIXTURES.joinpath("cfr-h264.mp4").read_bytes(),
            ).decode("ascii")
            return httpx.Response(
                200, content=json.dumps(payload, separators=(",", ":")).encode(),
            )
        raise AssertionError(request.url)

    task, _, _ = queued(rig, mode="separate_upload", operation="edit")
    source_bytes = FIXTURES.joinpath("cfr-h264.mp4").read_bytes()
    transport = GoogleOmniW35Transport(
        KEY, client_factory=client_factory(handler), sleep=lambda _: None,
    )
    finished = AIRunner(
        rig.workflow,
        callbacks_for_transport(transport, source_bytes, "reviewed instruction"),
    ).run(WORKSPACE_OWNER, task["task_id"])
    assert finished["state"] == "completed"
    state = rig.workflow.store.read(WORKSPACE_OWNER, rig.project["project_id"])
    assert len(state["candidates"]) == 1
    assert state["candidates"][0]["disposition"] == "private"
    assert sum(item.method == "POST" for item in calls) == 3


def test_module_does_not_import_legacy_image_omni_path():
    source = Path(__file__).parents[1].joinpath(
        "video_workbench", "ai", "google_w35.py",
    ).read_text(encoding="utf-8")
    assert "from providers.google_video" not in source
    assert "import providers.google_video" not in source
    assert "build_request(" not in source
