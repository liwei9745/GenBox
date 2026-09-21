"""Hand-authored offline cases against the 2026-09-22 official REST schema.

Every successful envelope below is SYNTHETIC, not a captured Google response
or an official example. Source/provenance is recorded in the protocol ledger.
"""

from copy import deepcopy
import json
import traceback

import pytest

from video_workbench.ai import records, understanding as u
from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.runner import AIRunner
from test_video_workbench_ai_lifecycle import OWNER, rig, snapshot
from test_video_workbench_ai_runner import output
from test_video_workbench_ai_understanding import adapter, queue


SECRET_MARKER = "SYNTHETIC_PRIVATE_REMOTE_METADATA_6281"


def synthetic_envelope():
    return {
        "id": "synthetic-interaction-not-a-remote-handle",
        "model": u.MODEL, "status": "completed",
        "steps": [{"type": "model_output", "content": [
            {"type": "text", "text": json.dumps(output())},
        ]}],
    }


def parse(value, **kwargs):
    return u.parse_remote_response(
        records.canonical(value), http_status=kwargs.get("http_status", 200),
        preset_id=kwargs.get("preset_id", "free_edit"),
    )


def test_synthetic_single_completed_text_extracts_only_suggestion():
    raw = synthetic_envelope()
    result = parse(raw)
    assert result == output()
    assert set(result) == set(u.FIELDS.split())
    result["changes"][0]["target"] = "mutated local result"
    assert parse(raw) == output()


def test_optional_official_metadata_is_validated_and_discarded():
    raw = synthetic_envelope()
    raw.update(
        id=SECRET_MARKER, object="interaction",
        created="2026-09-22T00:00:00Z", updated="2026-09-22T00:00:01Z",
        errors=[], usage={
            "input_tokens_by_modality": [{"modality": "video", "tokens": 10}],
            "output_tokens_by_modality": [{"modality": "text", "tokens": 20}],
            "total_input_tokens": 10, "total_output_tokens": 20,
            "total_tokens": 30, "total_thought_tokens": 0,
            "total_cached_tokens": 0, "total_tool_use_tokens": 0,
            "grounding_tool_count": [], "tool_use_tokens_by_modality": [],
        },
    )
    raw["steps"][0]["content"][0]["annotations"] = []
    assert parse(raw) == output()
    assert SECRET_MARKER not in repr(parse(raw))


@pytest.mark.parametrize("status", [
    "in_progress", "requires_action", "failed", "cancelled", "incomplete",
    "budget_exceeded", "queued", "refused", "unknown_future_state",
    "COMPLETED", None, 1, True, [],
])
def test_noncompleted_states_rejected_even_with_valid_suggestion(status):
    raw = synthetic_envelope()
    raw["status"] = status
    with pytest.raises(AIContractError, match="understanding_response_protocol"):
        parse(raw)


@pytest.mark.parametrize("status", [0, 201, 202, 204, 400, 401, 429, 500, "200", True, None])
def test_http_error_or_unverified_status_never_accepts_success_body(status):
    with pytest.raises(AIContractError):
        parse(synthetic_envelope(), http_status=status)


@pytest.mark.parametrize("field", ["id", "model", "status", "steps"])
def test_missing_required_local_admission_fields(field):
    raw = synthetic_envelope()
    del raw[field]
    with pytest.raises(AIContractError):
        parse(raw)


@pytest.mark.parametrize("kind", [
    "two_steps", "two_texts", "empty_steps", "empty_content",
    "thought_then_text", "tool_then_text", "refusal_content", "image_content",
])
def test_multi_output_and_unsupported_steps_are_not_joined_or_selected(kind):
    raw = synthetic_envelope()
    step = raw["steps"][0]
    if kind == "two_steps":
        raw["steps"].append(deepcopy(step))
    elif kind == "two_texts":
        step["content"].append(deepcopy(step["content"][0]))
    elif kind == "empty_steps":
        raw["steps"] = []
    elif kind == "empty_content":
        step["content"] = []
    elif kind == "thought_then_text":
        raw["steps"].insert(0, {"type": "thought", "signature": SECRET_MARKER})
    elif kind == "tool_then_text":
        raw["steps"].insert(0, {"type": "function_call", "name": "read_key"})
    else:
        step["content"] = [{"type": "refusal" if kind == "refusal_content" else "image",
                            "data": SECRET_MARKER}]
    with pytest.raises(AIContractError):
        parse(raw)


@pytest.mark.parametrize("field,value", [
    ("model", "gemini-3.6-flash"), ("id", ""), ("id", "x" * 513),
    ("object", "chat.completion"), ("errors", None),
    ("errors", [{"code": "https://synthetic.invalid/private", "message": SECRET_MARKER}]),
    ("error", {"message": SECRET_MARKER}), ("refusal", SECRET_MARKER),
    ("finish_reason", "MAX_TOKENS"), ("incomplete_details", {"reason": "max_tokens"}),
    ("output_text", SECRET_MARKER), ("outputs", []), ("candidates", []),
    ("private_url", SECRET_MARKER), ("tools", []), ("created", "not-a-time"),
    ("updated", None), ("usage", {"total_tokens": True}),
    ("usage", {"total_output_tokens": -1}), ("usage", {"total_tokens": 2**31}),
    ("usage", {"total_tool_use_tokens": 1}),
    ("usage", {"total_tokens": 1, "unknown_secret_field": SECRET_MARKER}),
    ("usage", {"input_tokens_by_modality": [{"modality": "future", "tokens": 1}]}),
], ids=[
    "wrong-model", "empty-id", "long-id", "object", "errors-null", "diagnostic",
    "error", "refusal", "finish-reason", "incomplete-details", "sdk-output-text",
    "old-outputs", "generate-content-candidates", "private-url", "tools",
    "created", "updated", "bool-tokens", "negative-tokens", "tokens-overflow",
    "tool-count", "usage-unknown", "modality-unknown",
])
def test_malformed_or_unscoped_envelope_fields(field, value, caplog):
    raw = synthetic_envelope()
    raw[field] = value
    raw["id"] = SECRET_MARKER if field != "id" else value
    with pytest.raises(AIContractError) as caught:
        parse(raw)
    assert caught.value.public_code == "invalid_request"
    visible = str(caught.value) + repr(caught.value) + "".join(
        traceback.format_exception(caught.value)
    ) + caplog.text
    assert SECRET_MARKER not in visible


@pytest.mark.parametrize("location", ["step", "content"])
def test_unknown_nested_fields_fail_closed(location):
    raw = synthetic_envelope()
    target = raw["steps"][0] if location == "step" else raw["steps"][0]["content"][0]
    target["finish_reason"] = "length"
    with pytest.raises(AIContractError):
        parse(raw)


@pytest.mark.parametrize("text", [
    "I cannot comply with this request.", "{}", "[]", '{"ambiguity":NaN}',
    '{"target_description":"one","target_description":"two"}',
    '{"target_origin":"analysis_reviewed"}', "```json\n{}\n```",
    '{"target_description":', "x" * (65536 + 1),
], ids=["refusal-text", "missing-fields", "array", "nan", "duplicate", "origin",
        "fence", "truncated-json", "suggestion-overflow"])
def test_invalid_structured_text_reuses_existing_validation(text):
    raw = synthetic_envelope()
    raw["steps"][0]["content"][0]["text"] = text
    with pytest.raises(AIContractError):
        parse(raw)


def test_preset_and_conflict_checks_are_not_bypassed():
    raw = synthetic_envelope()
    with pytest.raises(AIContractError):
        parse(raw, preset_id="local_remove")
    suggestion = output()
    suggestion["preserve"] = [{"target": "jacket", "property": "clothing"}]
    raw["steps"][0]["content"][0]["text"] = json.dumps(suggestion)
    with pytest.raises(AIContractError):
        parse(raw)


@pytest.mark.parametrize("raw", [
    b"{" + b" " * u.MAX_RESPONSE + b"}",
    b'{"id":"one","id":"two"}', b'{"status":Infinity}',
    b"\xff", b"[" * 40 + b"0" + b"]" * 40,
], ids=["envelope-overflow", "duplicate", "nonfinite", "utf8", "depth"])
def test_bounded_raw_response(raw, caplog):
    with pytest.raises(AIContractError) as caught:
        u.parse_remote_response(raw, http_status=200, preset_id="free_edit")
    assert str(caught.value) == "invalid_input: understanding_response_protocol"
    assert not caplog.records


def test_nonempty_annotations_not_used_as_urls_or_text():
    raw = synthetic_envelope()
    raw["steps"][0]["content"][0]["annotations"] = [
        {"type": "url_citation", "url": "https://synthetic.invalid/private"},
    ]
    with pytest.raises(AIContractError):
        parse(raw)


def test_synthetic_parsed_suggestion_uses_existing_private_review(rig, monkeypatch):
    task, _, plan = queue(rig, monkeypatch)
    raw = synthetic_envelope()
    raw["id"] = SECRET_MARKER
    local = adapter(rig, records.canonical(parse(raw)))
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "completed"
    state = snapshot(rig)
    assert state["instructions"][-1]["target_origin"] == "manual"
    assert SECRET_MARKER.encode() not in records.canonical(state)
    accepted = rig.workflow.accept_analysis(OWNER, plan["analysis_id"], 1)
    assert accepted["target_origin"] == "analysis_reviewed"
    assert not snapshot(rig)["edit_plans"] and local.submit_count == 1


def test_revision_one_profile_cannot_build_new_protocol_request(rig, monkeypatch):
    task, _, _ = queue(rig, monkeypatch)
    local = adapter(rig)
    runner = AIRunner(rig.workflow, local.callbacks())
    snap, _, submit, plan = runner._task(OWNER, task["task_id"])
    context = runner._context(task["task_id"], snap, submit, plan)
    context["profile"]["endpoint_revision"] = 1
    context["profile"]["capability_revision"] = 1
    context["plan"]["binding"]["profile_digest"] = records.make_value(
        "profile", context["profile"],
    )["digest"]
    with pytest.raises(AIContractError):
        u.build_request(context, rig.asset.storage_path.read_bytes())
