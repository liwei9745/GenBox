"""Official REST envelope shape with invented text/bytes, no vendor requests."""

from copy import deepcopy
import base64
import json
import logging
import traceback

import pytest

from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.omni_wire import (
    JSON_OVERHEAD_BYTES, MAX_INLINE_VIDEO_BYTES, parse_inline_response,
)
from test_video_workbench_ai_omni import no_network


def fixture_response():
    # Shape: official Omni docs #rest_response_schema, read 2026-09-21.
    # The output bytes are intentionally NOT a decodable video.
    return {
        "steps": [
            {"type": "user_input", "content": [{"type": "text", "text": "PRIVATE_FIXTURE_INPUT"}]},
            {"type": "thought", "content": [{"type": "thought", "text": "PRIVATE_FIXTURE_THOUGHT"}]},
            {"type": "model_output", "content": [{
                "type": "video", "mime_type": "video/mp4",
                "data": base64.b64encode(b"unqualified synthetic bytes").decode("ascii"),
            }]},
        ],
        "id": "v1_fixture_result", "status": "completed",
        "model": "gemini-omni-1.1-flash", "object": "interaction",
    }


def parse(raw, **kwargs):
    return parse_inline_response(
        raw if type(raw) is bytes else json.dumps(raw).encode("utf-8"),
        expected_interaction_id="v1_fixture_result", **kwargs,
    )


def test_documented_inline_envelope_without_private_echoes(caplog):
    with caplog.at_level(logging.DEBUG):
        result = parse(fixture_response())
    assert result.data == b"unqualified synthetic bytes"
    assert result.mime_type == "video/mp4"
    assert "PRIVATE_FIXTURE" not in repr(result) + caplog.text
    assert not hasattr(result, "steps")
    assert not hasattr(result, "candidate_id")


@pytest.mark.parametrize("field,value", [
    ("id", "v1_other"), ("status", "in_progress"),
    ("model", "veo-3.1"), ("object", "other"),
    ("steps", []), ("steps", {}), ("steps", [None]),
])
def test_wrong_envelope_rejected(field, value):
    raw = fixture_response()
    raw[field] = value
    with pytest.raises(AIContractError):
        parse(raw)


@pytest.mark.parametrize("mutation", [
    "uri", "multiple", "empty", "mime", "malformed_base64", "non_ascii",
    "missing_video", "unknown_step", "extra", "many_steps", "duplicate_id",
])
def test_unqualified_results_fail_closed(mutation):
    raw = fixture_response()
    part = raw["steps"][-1]["content"][0]
    if mutation == "uri":
        part.pop("data")
        part["uri"] = "https://example.invalid/private"
    elif mutation == "multiple":
        raw["steps"][-1]["content"].append(deepcopy(part))
    elif mutation == "empty":
        part["data"] = ""
    elif mutation == "mime":
        part["mime_type"] = "video/avi"
    elif mutation == "malformed_base64":
        part["data"] = "!!!!"
    elif mutation == "non_ascii":
        part["data"] = "\u754c"
    elif mutation == "missing_video":
        raw["steps"].pop()
    elif mutation == "unknown_step":
        raw["steps"][0]["type"] = []
    elif mutation == "extra":
        raw["private"] = "secret"
    elif mutation == "many_steps":
        raw["steps"] = raw["steps"] * 22
    elif mutation == "duplicate_id":
        raw = json.dumps(raw).replace('"id":', '"id":"v1_other","id":').encode()
    with pytest.raises(AIContractError):
        parse(raw)


@pytest.mark.parametrize("payload", [
    b"\xff", b"null", b'{"value":NaN}', b"[" * 1500 + b"]" * 1500,
    b" " * (JSON_OVERHEAD_BYTES + 8),
], ids=["utf8", "null", "nan", "depth", "budget"])
def test_json_decode_and_envelope_budget_rejected(payload):
    with pytest.raises(AIContractError):
        parse(payload, max_video_bytes=1)


@pytest.mark.parametrize("limit", [0, True, MAX_INLINE_VIDEO_BYTES + 1])
def test_budget_cannot_be_raised(limit):
    with pytest.raises(AIContractError):
        parse(fixture_response(), max_video_bytes=limit)


def test_decoded_byte_limit_not_just_base64_length():
    raw = fixture_response()
    raw["steps"][-1]["content"][0]["data"] = base64.b64encode(b"ab").decode()
    with pytest.raises(AIContractError):
        parse(raw, max_video_bytes=1)


def test_exact_lower_byte_boundary():
    raw = fixture_response()
    raw["steps"][-1]["content"][0]["data"] = base64.b64encode(b"a").decode()
    assert parse(raw, max_video_bytes=1).data == b"a"


def test_provider_error_text_not_in_exception_or_logs(caplog):
    marker = "PRIVATE_FIXTURE_KEY_URL"
    raw = {"error": {"message": marker}}
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(AIContractError) as caught:
            parse(raw)
    assert marker not in "".join(traceback.format_exception(caught.value)) + caplog.text
