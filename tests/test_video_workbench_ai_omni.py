"""Synthetic qualification scaffolding. No fixture claims to be Google wire."""

import builtins
from dataclasses import FrozenInstanceError, replace
import json
import logging
from pathlib import Path
import socket
import traceback
from types import MappingProxyType

import pytest

from video_workbench.ai import validation
from video_workbench.ai.contracts import AIContractError, ClipFact
from video_workbench.ai.omni import (
    OMNI_EVIDENCE_REF, OMNI_MAX_BYTES, OMNI_MAX_DURATION_US,
    compile_fixture_request, normalize_fixture_response, omni_profile_raw,
    prepare_fixture_selection,
)
from test_video_workbench_ai_contracts import (
    context, raw_intent, resolver, set_path, source_fact,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("network forbidden in offline qualification")
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setattr(socket.socket, "connect", denied)


@pytest.fixture
def profile(monkeypatch):
    monkeypatch.setattr(validation, "EVIDENCE_REFS",
                        MappingProxyType({OMNI_EVIDENCE_REF: "fixture"}))
    raw = omni_profile_raw()
    raw.update(readiness="experimental", unavailable_reason=None)
    return validation.validate_profile(raw)


def intent(profile):
    raw = raw_intent(profile)
    raw.update(audio_policy="silent", parameter_values={})
    return raw


def prepare(raw, profile, snapshot=None):
    return prepare_fixture_selection(
        raw, profile, resolver(context(profile) if snapshot is None else snapshot),
    )


def compile_request(raw, profile, selection, snapshot=None, fixture_id="fixture_input"):
    return compile_fixture_request(
        raw, profile, resolver(context(profile) if snapshot is None else snapshot),
        selection, input_fixture_id=fixture_id,
    )


def response(status="completed"):
    return {
        "status": status, "interaction_id": "fixture_job",
        "output_file_id": "fixture_output" if status == "completed" else None,
        "mime_type": "video/mp4" if status == "completed" else None,
        "byte_length": 8192 if status == "completed" else None,
        "reason_code": "submission_unknown" if status == "failed" else None,
    }


def normalize(raw, **kwargs):
    return normalize_fixture_response(raw, expected_interaction_id="fixture_job", **kwargs)


def test_default_profile_unavailable_and_registries_unchanged():
    before = dict(validation.EVIDENCE_REFS)
    raw = omni_profile_raw()
    assert raw["readiness"] == "unavailable"
    assert raw["unavailable_reason"] == "missing_evidence"
    assert raw["evidence"]["level"] == "fixture"
    assert raw["output_rule"]["audio_behavior"] == "unknown"
    assert raw["output_rule"]["duration_behavior"] == "unknown"
    assert raw["transport"]["reconciliation"] == "unavailable"
    assert dict(validation.EVIDENCE_REFS) == before == {}
    with pytest.raises(AIContractError):
        validation.validate_profile(raw)


@pytest.mark.parametrize("path,value", [
    ("provider_id", "other"), ("model_id", "other"), ("adapter_id", "other"),
    ("endpoint_revision", 2), ("capability_revision", 2),
    ("output_rule.audio_behavior", "silent"), ("output_rule.duration_behavior", "preserve"),
    ("input_rules.0.max_duration_us", 11_000_000),
    ("transport.reconciliation", "read_only"), ("readiness", "verified"),
])
def test_profile_cannot_grant_unqualified_capabilities(profile, path, value):
    raw_profile = profile.as_dict()
    set_path(raw_profile, path, value)
    with pytest.raises(AIContractError):
        prepare(intent(profile), raw_profile)


def test_unavailable_profile_cannot_be_used_even_with_injected_evidence(profile):
    with pytest.raises(AIContractError):
        prepare(intent(profile), validation.validate_profile(omni_profile_raw()))


def test_late_short_selection_of_long_source_is_retained_exactly(profile):
    raw = intent(profile)
    raw["source"].update(source_in_us=126_000_000, source_out_us=127_000_000)
    snapshot = context(profile, clip=ClipFact("fixture_clip", raw["source"]["asset_id"],
                                             125_000_000, 130_000_000))
    plan = prepare(raw, profile, snapshot)
    assert (plan.source_in_us, plan.source_out_us) == (126_000_000, 127_000_000)
    assert plan.original_byte_length == 4096
    assert snapshot.assets[0].duration_us == 600_000_000
    assert "path" not in plan.as_dict()


@pytest.mark.parametrize("duration,accepted", [(1, True), (OMNI_MAX_DURATION_US, True),
                                              (OMNI_MAX_DURATION_US + 1, False)])
def test_local_interval_limit(profile, duration, accepted):
    raw = intent(profile)
    raw["source"].update(source_in_us=0, source_out_us=duration)
    snapshot = context(profile, clip=ClipFact("fixture_clip", raw["source"]["asset_id"],
                                             0, 120_000_000))
    if accepted:
        assert prepare(raw, profile, snapshot).source_out_us == duration
    else:
        with pytest.raises(AIContractError, match="source.duration_us"):
            prepare(raw, profile, snapshot)


@pytest.mark.parametrize("field,value", [
    ("owner_matches", False), ("ready", False), ("mime_type", "video/avi"),
    ("byte_length", OMNI_MAX_BYTES + 1), ("width", 1921),
    ("height", 1081), ("byte_length", True),
    ("digest", "sha256:" + "b" * 64),
])
def test_invalid_trusted_source_facts_rejected(profile, field, value):
    with pytest.raises(AIContractError):
        prepare(intent(profile), profile,
                context(profile, assets=[source_fact(**{field: value})]))


@pytest.mark.parametrize("path,value", [
    ("audio_policy", "preserve_source"), ("audio_policy", "use_generated"),
    ("unresolved", ["missing target"]), ("target_description", ""),
    ("parameter_values", {"seed": 42}), ("expected_project_revision", 2),
    ("changes.0.property", "audio"), ("preserve.0.property", "audio"),
    ("references", [{"asset_id": "another", "digest": "sha256:" + "b" * 64,
                     "role": "reference_image"}]),
])
def test_invalid_intent_not_silently_rewritten(profile, path, value):
    raw = intent(profile)
    set_path(raw, path, value)
    with pytest.raises(AIContractError):
        prepare(raw, profile)


@pytest.mark.parametrize("field,value", [
    ("digest", "sha256:" + "b" * 64), ("source_in_us", 0),
    ("source_out_us", 5_000_001), ("project_revision", 2),
    ("clip_id", "another"), ("asset_id", "another"),
    ("original_byte_length", 8192), ("width", 640),
    ("capability_revision", 2),
])
def test_compiler_revalidates_exact_selection(profile, field, value):
    raw = intent(profile)
    plan = prepare(raw, profile)
    with pytest.raises(AIContractError):
        compile_request(raw, profile, replace(plan, **{field: value}))


def test_compiler_rechecks_source_after_preparation(profile):
    raw = intent(profile)
    plan = prepare(raw, profile)
    with pytest.raises(AIContractError):
        compile_request(raw, profile, plan,
                        context(profile, assets=[source_fact(owner_matches=False)]))


def test_mapping_source_facts_use_the_core_normalized_snapshot(profile):
    raw = intent(profile)
    snapshot = context(profile, assets=[source_fact().as_dict()])
    selection = prepare(raw, profile, snapshot)
    assert selection == prepare(raw, profile)
    assert compile_request(raw, profile, selection, snapshot) == compile_request(
        raw, profile, selection,
    )


def test_private_values_are_immutable_and_do_not_open_files(profile, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("qualification must not open files or stage media")
    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    raw = intent(profile)
    selection = prepare(raw, profile)
    compiled = compile_request(raw, profile, selection)
    receipt = normalize(response())
    with pytest.raises(FrozenInstanceError):
        selection.source_in_us = 0
    with pytest.raises(FrozenInstanceError):
        compiled.reviewed_instruction = "changed"
    with pytest.raises(FrozenInstanceError):
        receipt.byte_length = 1
    raw["user_instruction"] = "changed"
    exported = compiled.as_dict()
    exported["reviewed_instruction"] = "changed"
    assert compiled.reviewed_instruction != "changed"


def test_review_keeps_literal_prompt_and_does_not_claim_wire_schema(profile, caplog):
    raw = intent(profile)
    marker = "PRIVATE_FIXTURE_PROMPT"
    raw["user_instruction"] = marker + " https://example.invalid $() <b>literal</b>"
    with caplog.at_level(logging.DEBUG):
        plan = prepare(raw, profile)
        compiled = compile_request(raw, profile, plan)
    detail = json.loads(compiled.reviewed_instruction)
    assert detail == {key: raw[key] for key in
                      ("user_instruction", "target_description", "changes", "preserve")}
    assert compile_request(raw, profile, plan) == compiled
    assert set(compiled.as_dict()) == {
        "model", "operation", "input_fixture_id", "reviewed_instruction",
    }
    assert marker not in repr(compiled) + repr(plan) + caplog.text
    assert compiled.model == profile.model_id


@pytest.mark.parametrize("identifier", [
    "", "fixture_", "fixture_" + "x" * 129, "https://example.invalid/private",
    r"C:\private\video.mp4", "../private", "fixture_x?key=secret",
    "fixture_x\nsecret", [], True,
])
def test_compiler_rejects_invalid_fixture_handles(profile, identifier):
    raw = intent(profile)
    with pytest.raises(AIContractError):
        compile_request(raw, profile, prepare(raw, profile), fixture_id=identifier)


@pytest.mark.parametrize("status", ["queued", "in_progress", "completed", "failed"])
def test_synthetic_receipt_states(status):
    receipt = normalize(response(status))
    assert receipt.status == status
    assert receipt.as_dict() == response(status)


@pytest.mark.parametrize("field,value", [
    ("status", []), ("status", "unknown"), ("interaction_id", ""),
    ("interaction_id", "fixture_other"), ("interaction_id", []),
    ("interaction_id", "https://example.invalid/private"),
    ("output_file_id", "https://example.invalid/private"),
    ("mime_type", []), ("mime_type", "video/avi"),
    ("byte_length", True), ("byte_length", 0),
    ("byte_length", OMNI_MAX_BYTES + 1), ("reason_code", "secret"),
])
def test_synthetic_receipts_reject_malformed_or_cross_task_metadata(field, value):
    raw = response()
    raw[field] = value
    with pytest.raises(AIContractError):
        normalize(raw)


@pytest.mark.parametrize("status", ["queued", "in_progress", "failed"])
@pytest.mark.parametrize("field,value", [
    ("output_file_id", "fixture_unexpected"), ("mime_type", "video/mp4"),
    ("byte_length", 8192), ("reason_code", []),
])
def test_nonterminal_and_failed_metadata_cannot_smuggle_output(status, field, value):
    raw = response(status)
    raw[field] = value
    with pytest.raises(AIContractError):
        normalize(raw)


@pytest.mark.parametrize("mutation", ["extra", "missing"])
def test_exact_synthetic_receipt_keys(mutation):
    raw = response()
    if mutation == "extra":
        raw["private_url"] = "https://example.invalid"
    else:
        raw.pop("reason_code")
    with pytest.raises(AIContractError):
        normalize(raw)


@pytest.mark.parametrize("limit", [True, 0, -1, OMNI_MAX_BYTES + 1, float("inf")])
def test_response_budget_cannot_be_raised_or_malformed(limit):
    with pytest.raises(AIContractError):
        normalize(response(), max_bytes=limit)


def test_lower_response_budget_is_enforced():
    with pytest.raises(AIContractError):
        normalize(response(), max_bytes=4096)


def test_exception_and_logs_do_not_echo_untrusted_provider_marker(caplog):
    marker = "PRIVATE_PROVIDER_FIXTURE_SECRET"
    raw = response("failed")
    raw["reason_code"] = marker
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(AIContractError) as caught:
            normalize(raw)
    assert marker not in "".join(traceback.format_exception(caught.value)) + caplog.text
