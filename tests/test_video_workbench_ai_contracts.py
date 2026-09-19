"""Synthetic W3-1 contracts only: no providers, media, credentials or storage."""

import builtins
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import io
import json
import logging
import os
import socket
import subprocess
import traceback
from types import MappingProxyType

import pytest

from video_workbench.ai import validation
from video_workbench.ai.contracts import (
    AIContractError, Change, ClipFact, NormalizedParameters, Preserve,
    SourceFact, ValidationContext,
)
from video_workbench.ai.intents import validate_intent
from video_workbench.ai.presets import compile_review, create_preset
from video_workbench.ai.validation import (
    initial_parameters, validate_parameters, validate_profile,
)


PROJECT = "prj_" + "1" * 32
PROFILE = "cap_" + "2" * 32
SOURCE = "fixture_source"
DIGEST = "sha256:" + "a" * 64
REFERENCE = "fixture_reference"
REFERENCE_DIGEST = "sha256:" + "b" * 64


def parameter(key="quality", **overrides):
    result = dict(
        key=key, label="Fixture quality", value_type="enum", unit=None,
        required=True, editable=True, allowed_values=["draft", "fine"],
        minimum=None, maximum=None, step=None, default_mode="value",
        default_value="draft", evidence_ref="fixture_doc",
    )
    result.update(overrides)
    return result


def input_rule(role="source_video", **overrides):
    image = role == "reference_image"
    result = dict(
        role=role, kinds=["image" if image else "video"],
        mime_types=["image/png" if image else "video/mp4"],
        min_count=0 if image else 1, max_count=2 if image else 1,
        max_bytes_each=1024 * 1024, min_duration_us=None if image else 1_000_000,
        max_duration_us=None if image else 10_000_000,
        max_width=1920, max_height=1080,
    )
    result.update(overrides)
    return result


def profile_raw():
    return dict(
        contract_version=1, profile_id=PROFILE, adapter_id="fixture_sync",
        provider_id="fixture_provider", model_id="Fixture Edit",
        endpoint_revision=1, operation="video_edit", capability_revision=1,
        readiness="experimental", unavailable_reason=None,
        input_rules=[input_rule(), input_rule("reference_image")],
        output_rule=dict(kinds=["video"], mime_types=["video/mp4"],
                         duration_behavior="preserve", audio_behavior="preserves_source",
                         canvas_behavior="preserve"),
        parameters=[
            parameter(),
            parameter("strength", value_type="number", allowed_values=None,
                      minimum=0.1, maximum=0.9, step=0.2, default_value=0.3),
            parameter("sound", value_type="boolean", allowed_values=None,
                      required=False, default_mode="none", default_value=None),
            parameter("canvas", editable=False, default_value="fine"),
            parameter("seed", value_type="integer", allowed_values=None,
                      minimum=0, maximum=100, step=1,
                      default_mode="provider_omission", default_value=None),
        ],
        constraint_ids=[],
        transport=dict(submission_mode="sync", idempotency="unsupported",
                       cancellation="unsupported", reconciliation="unavailable"),
        disclosure=dict(revision=1, retention="unknown",
                        retention_summary="Fixture retention is unknown.",
                        cleanup="unsupported", pricing="unknown",
                        pricing_summary="Fixture has no paid execution."),
        evidence=dict(level="fixture", reviewed_at="2026-09-19T00:00:00Z",
                      source_refs=["fixture_doc"], verified_scope="Synthetic contract only."),
    )


@pytest.fixture
def registry(monkeypatch):
    monkeypatch.setattr(validation, "EVIDENCE_REFS", MappingProxyType({
        "fixture_doc": "fixture", "documented_doc": "documented",
        "live_doc": "live_scoped",
    }))
    monkeypatch.setattr(validation, "PREDICATES", MappingProxyType({}))


@pytest.fixture
def profile(registry):
    return validate_profile(profile_raw())


def values():
    return dict(quality="draft", strength=0.3, canvas="fine")


def raw_intent(profile):
    return dict(
        contract_version=1, intent_id="int_" + "3" * 32, revision=1,
        project_id=PROJECT, expected_project_revision=1, clip_id="fixture_clip",
        source=dict(asset_id=SOURCE, digest=DIGEST,
                    source_in_us=1_000_000, source_out_us=5_000_000),
        references=[], preset_id="free_edit",
        user_instruction="Make the jacket green; keep the person's face unchanged.",
        target_description="The jacket is green, with the original face and motion.",
        target_origin="manual",
        changes=[dict(target="jacket", property="clothing", instruction="Make it green.")],
        preserve=[dict(target="person", property="identity")], unresolved=[],
        profile_id=profile.profile_id, capability_revision=profile.capability_revision,
        parameter_values=values(), audio_policy="preserve_source",
    )


def source_fact(**overrides):
    result = dict(asset_id=SOURCE, digest=DIGEST, kind="video", mime_type="video/mp4",
                  byte_length=4096, width=1280, height=720,
                  duration_us=600_000_000, ready=True, owner_matches=True)
    result.update(overrides)
    return SourceFact(**result)


def reference_fact(**overrides):
    result = dict(asset_id=REFERENCE, digest=REFERENCE_DIGEST, kind="image",
                  mime_type="image/png", duration_us=None)
    result.update(overrides)
    return source_fact(**result)


def context(profile, **overrides):
    result = dict(
        project_id=PROJECT, project_revision=1,
        clip=ClipFact("fixture_clip", SOURCE, 0, 10_000_000),
        current_profile=profile, assets=[source_fact()],
    )
    result.update(overrides)
    return ValidationContext(**result)


def resolver(snapshot):
    def resolve(project_id, clip_id, profile_id):
        assert (project_id, clip_id, profile_id) == (
            PROJECT, "fixture_clip", snapshot.current_profile.profile_id,
        )
        return snapshot
    return resolve


def set_path(value, path, replacement):
    parts = path.split(".")
    for part in parts[:-1]:
        value = value[int(part)] if isinstance(value, list) else value[part]
    last = parts[-1]
    value[int(last) if isinstance(value, list) else last] = replacement


@pytest.mark.parametrize("path,bad", [
    ("contract_version", True), ("contract_version", 2),
    ("profile_id", "cap_" + "A" * 32), ("adapter_id", "https://example.invalid"),
    ("provider_id", "../fixture"), ("model_id", ""), ("model_id", "x" * 257),
    ("model_id", "private\x00value"), ("model_id", "\ud800"),
    ("endpoint_revision", True), ("endpoint_revision", 0),
    ("capability_revision", 1.0), ("operation", "video_generate"),
    ("readiness", "ready"), ("unavailable_reason", "missing_credentials"),
    ("input_rules.0.min_count", True), ("input_rules.0.max_count", 2),
    ("input_rules.0.max_bytes_each", 0), ("input_rules.0.max_width", True),
    ("input_rules.0.max_height", 0), ("input_rules.0.min_duration_us", 0),
    ("input_rules.0.max_duration_us", 1), ("input_rules.0.kinds", ["image"]),
    ("input_rules.0.mime_types", []), ("input_rules.0.mime_types", ["video/avi"]),
    ("input_rules.0.mime_types", ["video/mp4", "video/mp4"]),
    ("input_rules.1.min_count", 3), ("input_rules.1.max_count", 9),
    ("input_rules.1.min_duration_us", 1), ("input_rules.1.kinds", ["image", "video"]),
    ("output_rule.kinds", ["text"]), ("output_rule.mime_types", ["text/plain"]),
    ("output_rule.duration_behavior", None), ("output_rule.audio_behavior", "copy"),
    ("output_rule.canvas_behavior", "auto"), ("transport.submission_mode", "stream"),
    ("transport.idempotency", True), ("transport.cancellation", "cancel"),
    ("transport.reconciliation", "retry"), ("disclosure.revision", False),
    ("disclosure.retention", "forever"), ("disclosure.retention_summary", "x" * 2049),
    ("disclosure.pricing_summary", ""), ("evidence.level", "official"),
    ("evidence.reviewed_at", "2026-09-19"), ("evidence.source_refs", []),
    ("evidence.source_refs", ["missing"]), ("evidence.source_refs", ["fixture_doc"] * 2),
    ("constraint_ids", ["unregistered"]), ("constraint_ids", ["x"] * 33),
])
def test_profile_rejects_invalid_fields(registry, path, bad):
    raw = profile_raw()
    set_path(raw, path, bad)
    with pytest.raises(AIContractError) as caught:
        validate_profile(raw)
    assert caught.value.category == "invalid_input"


@pytest.mark.parametrize("section", [
    None, "input_rules", "output_rule", "parameters", "transport", "disclosure", "evidence",
])
@pytest.mark.parametrize("mutation", ["extra", "missing"])
def test_profile_requires_exact_nested_fields(registry, section, mutation):
    raw = profile_raw()
    target = raw if section is None else raw[section]
    if isinstance(target, list):
        target = target[0]
    if mutation == "extra":
        target["private_wire_option"] = "not accepted"
    else:
        target.pop(next(iter(target)))
    with pytest.raises(AIContractError):
        validate_profile(raw)


@pytest.mark.parametrize("mutation", [
    "duplicate_roles", "missing_source", "duplicate_parameters", "too_many_parameters",
    "too_many_references", "video_bytes", "image_bytes", "video_width", "image_height",
    "whole_size",
])
def test_profile_global_and_frozen_media_limits(registry, mutation):
    raw = profile_raw()
    limits = validation.LIMITS
    if mutation == "duplicate_roles":
        raw["input_rules"].append(deepcopy(raw["input_rules"][0]))
    elif mutation == "missing_source":
        raw["input_rules"].pop(0)
    elif mutation == "duplicate_parameters":
        raw["parameters"].append(deepcopy(raw["parameters"][0]))
    elif mutation == "too_many_parameters":
        raw["parameters"] = [parameter(f"p{i}") for i in range(33)]
    elif mutation == "too_many_references":
        raw["evidence"]["source_refs"] = [f"ref{i}" for i in range(33)]
    elif mutation == "video_bytes":
        raw["input_rules"][0]["max_bytes_each"] = limits.max_video_audio_bytes + 1
    elif mutation == "image_bytes":
        raw["input_rules"][1]["max_bytes_each"] = limits.max_still_bytes + 1
    elif mutation == "video_width":
        raw["input_rules"][0]["max_width"] = limits.max_video_width + 1
    elif mutation == "image_height":
        raw["input_rules"][1]["max_height"] = limits.max_still_height + 1
    else:
        raw["parameters"] = [parameter(f"p{i}", label="\u754c" * 128,
                                      unit="\u754c" * 2048) for i in range(32)]
    with pytest.raises(AIContractError):
        validate_profile(raw)


def canonical_size(raw):
    return len(json.dumps(raw, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":"), sort_keys=True).encode("utf-8"))


def descriptor_at_size(size):
    raw = profile_raw()
    raw["parameters"] = [parameter(f"p{index}", unit="x") for index in range(32)]
    remaining = size - canonical_size(raw)
    assert remaining > 0
    for rule in raw["parameters"]:
        extra = min(remaining, 2047)
        rule["unit"] += "x" * extra
        remaining -= extra
    assert remaining == 0
    assert canonical_size(raw) == size
    return raw


@pytest.mark.parametrize("size", [65500, 65536])
def test_valid_near_limit_profile_retains_own_budget_inside_context(registry, size):
    profile = validate_profile(descriptor_at_size(size))
    assert canonical_size(profile.as_dict()) == size
    snapshot = context(profile)
    assert canonical_size(snapshot.as_dict()) > 65536
    raw = raw_intent(profile)
    raw["parameter_values"] = dict(initial_parameters(profile).values)
    result = validate_intent(raw, profile, resolver(snapshot))
    assert result.profile_id == profile.profile_id
    assert len(result.parameter_values) == 32
    assert compile_review(result, profile).user_instruction == raw["user_instruction"]


def test_profile_one_byte_over_limit_rejected_directly_and_inside_context(registry):
    over_limit = descriptor_at_size(65537)
    with pytest.raises(AIContractError) as caught:
        validate_profile(over_limit)
    assert caught.value.field == "profile"
    profile = validate_profile(descriptor_at_size(65536))
    raw = raw_intent(profile)
    raw["parameter_values"] = dict(initial_parameters(profile).values)
    snapshot = context(profile, current_profile=over_limit)
    with pytest.raises(AIContractError) as caught:
        validate_intent(raw, profile, lambda *_: snapshot)
    assert caught.value.field == "profile"


@pytest.mark.parametrize("level,refs", [
    ("fixture", ["fixture_doc"]), ("documented", ["documented_doc"]),
    ("live_scoped", ["fixture_doc"]), ("live_scoped", ["live_doc", "fixture_doc"]),
])
def test_verified_requires_trusted_live_evidence_not_claimed_promotion(registry, level, refs):
    raw = profile_raw()
    raw["readiness"] = "verified"
    raw["evidence"].update(level=level, source_refs=refs)
    for rule in raw["parameters"]:
        rule["evidence_ref"] = refs[0]
    with pytest.raises(AIContractError):
        validate_profile(raw)


def test_trusted_live_evidence_is_structurally_distinct_from_fixture(registry):
    raw = profile_raw()
    raw["readiness"] = "verified"
    raw["evidence"].update(level="live_scoped", source_refs=["live_doc"])
    for rule in raw["parameters"]:
        rule["evidence_ref"] = "live_doc"
    assert validate_profile(raw).readiness == "verified"


@pytest.mark.parametrize("field", ["retention_summary", "pricing_summary"])
def test_disclosure_is_plain_text_not_html(registry, field):
    raw = profile_raw()
    raw["disclosure"][field] = "<strong>Fixture disclosure</strong>"
    with pytest.raises(AIContractError):
        validate_profile(raw)


@pytest.mark.parametrize("update", [
    {"key": "bad.key"}, {"key": "a" * 65}, {"label": "x" * 129},
    {"required": 1}, {"editable": 0}, {"allowed_values": ["draft", "draft"]},
    {"allowed_values": ["x" * 129]}, {"allowed_values": ["x"] * 65},
    {"allowed_values": []}, {"allowed_values": [True]}, {"minimum": 0},
    {"default_mode": "fallback"}, {"default_value": "unknown"},
    {"default_mode": "none"}, {"default_mode": "provider_omission"},
    {"editable": False, "default_mode": "none", "default_value": None},
    {"evidence_ref": "unregistered"},
    {"value_type": "string"}, {"value_type": "boolean"},
])
def test_parameter_rule_invalid_combinations(registry, update):
    raw = profile_raw()
    raw["parameters"][0].update(update)
    with pytest.raises(AIContractError):
        validate_profile(raw)


@pytest.mark.parametrize("kind,minimum,maximum,step,default", [
    ("number", 1, 0, 1, 0), ("number", 0, 1, 0, 0),
    ("number", 0, 1, -1, 0), ("number", 0, float("inf"), 1, 0),
    ("number", float("nan"), 1, 1, 0), ("number", 0, 1, True, 0),
    ("number", 0.1, 0.9, 0.2, 0.2), ("integer", 0.0, 10, 1, 1),
    ("integer", 0, 10, 1.0, 1), ("integer", 0, 10, 1, 1.0),
    ("integer", 0, 10, 1, True), ("number", 0, 1, 0.1, False),
])
def test_numeric_rule_bounds_and_default_are_strict(registry, kind, minimum, maximum, step, default):
    raw = profile_raw()
    raw["parameters"] = [parameter(value_type=kind, allowed_values=None,
                                    minimum=minimum, maximum=maximum, step=step,
                                    default_value=default)]
    with pytest.raises(AIContractError):
        validate_profile(raw)


def test_initialization_is_not_revalidation_or_coercion(profile):
    initialized = initial_parameters(profile)
    assert dict(initialized.values) == values()
    assert initialized.provider_omissions == ("seed",)
    assert "sound" not in initialized.values
    with pytest.raises(AIContractError):
        validate_parameters(profile, {})
    submitted = values() | {"sound": False, "seed": 0}
    normalized = validate_parameters(profile, submitted)
    assert dict(normalized.values) == submitted
    assert normalized.provider_omissions == ()
    assert normalized.values["sound"] is False
    assert type(normalized.values["seed"]) is int


@pytest.mark.parametrize("key,bad", [
    ("quality", "unknown"), ("quality", 0), ("strength", True),
    ("strength", "0.3"), ("strength", 0.2), ("strength", 0.9000000000000001),
    ("strength", 0.09999999999999999), ("strength", float("nan")),
    ("strength", float("inf")), ("canvas", "draft"), ("sound", 0), ("sound", "false"),
    ("seed", False), ("seed", 1.0), ("seed", -1), ("vendor_steps", 5),
])
def test_parameter_values_never_coerce_or_expand_options(profile, key, bad):
    with pytest.raises(AIContractError):
        validate_parameters(profile, values() | {key: bad})


@pytest.mark.parametrize("number", [0.1, 0.3, 0.5, 0.7, 0.9])
def test_decimal_steps_use_minimum_anchor_without_float_equality_trap(profile, number):
    assert validate_parameters(profile, values() | {"strength": number}).values["strength"] == number


@pytest.mark.parametrize("missing", ["quality", "strength", "canvas"])
def test_required_and_fixed_defaults_are_not_reinserted(profile, missing):
    submitted = values()
    submitted.pop(missing)
    with pytest.raises(AIContractError):
        validate_parameters(profile, submitted)


def test_profile_switch_preserves_values_and_reports_conflicts(profile):
    raw = profile.as_dict()
    raw["parameters"][0]["allowed_values"] = ["fine"]
    raw["parameters"][0]["default_value"] = "fine"
    changed = validate_profile(raw)
    submitted = values()
    with pytest.raises(AIContractError):
        validate_parameters(changed, submitted)
    assert submitted == values()
    assert initial_parameters(changed).values["quality"] == "fine"


@pytest.mark.parametrize("predicate_result", [False, None, 1, "yes"])
def test_registered_predicate_requires_strict_true(registry, monkeypatch, predicate_result):
    seen = []
    def predicate(normalized):
        assert type(normalized) is NormalizedParameters
        seen.append(normalized)
        return predicate_result
    monkeypatch.setattr(validation, "PREDICATES", MappingProxyType({"fixture_check": predicate}))
    raw = profile_raw()
    raw["constraint_ids"] = ["fixture_check"]
    with pytest.raises(AIContractError):
        validate_parameters(validate_profile(raw), values())
    assert len(seen) == 1
    assert seen[0].provider_omissions == ("seed",)


def test_predicate_acceptance_and_sanitized_failure(registry, monkeypatch):
    raw = profile_raw()
    raw["constraint_ids"] = ["fixture_check"]
    monkeypatch.setattr(validation, "PREDICATES",
                        MappingProxyType({"fixture_check": lambda normalized: True}))
    assert validate_parameters(validate_profile(raw), values()).values["quality"] == "draft"
    def failing(_):
        raise ValueError("PRIVATE_FIXTURE_VALUE")
    monkeypatch.setattr(validation, "PREDICATES", MappingProxyType({"fixture_check": failing}))
    with pytest.raises(RuntimeError, match="^AI parameter constraint failed$") as caught:
        validate_parameters(validate_profile(raw), values())
    assert caught.value.__suppress_context__
    assert "PRIVATE" not in str(caught.value)
    assert "PRIVATE_FIXTURE_VALUE" not in "".join(traceback.format_exception(caught.value))


def preset_fields(**overrides):
    fields = dict(user_instruction="Apply the requested visible change.",
                  target_description="A reviewed target.",
                  target="subject", property="presence", change_instruction="Add the subject.",
                  changes=[], preserve=[dict(target="background", property="appearance")])
    fields.update(overrides)
    return fields


@pytest.mark.parametrize("preset,property_name", [
    ("local_add", "presence"), ("local_remove", "presence"),
    ("local_replace", "identity"), ("attribute_change", "appearance"),
    ("attribute_change", "clothing"), ("global_change", "background"),
    ("global_change", "lighting"), ("global_change", "camera"),
    ("global_change", "style"), ("complex_edit", None), ("free_edit", None),
])
def test_all_seven_preset_families_preserve_explicit_editable_text(preset, property_name):
    fields = preset_fields(property=property_name)
    if property_name is None:
        fields.update(target=None, change_instruction=None, changes=[
            dict(target="coat", property="clothing", instruction="Make it green."),
            dict(target="scene", property="lighting", instruction="Use soft light."),
        ] if preset == "complex_edit" else [])
    result = create_preset(preset, fields)
    assert result.preset_id == preset
    assert result.user_instruction == fields["user_instruction"]
    assert result.target_description == fields["target_description"]
    assert result.target_origin == "manual"
    assert result.unresolved == ()
    assert result.preserve == (Preserve("background", "appearance"),)
    expected = fields["changes"] if property_name is None else [
        dict(target=fields["target"], property=property_name,
             instruction=fields["change_instruction"]),
    ]
    assert [item.as_dict() for item in result.changes] == expected


@pytest.mark.parametrize("preset,updates", [
    ("local_add", {"target": ""}), ("local_remove", {"property": "identity"}),
    ("local_replace", {"property": "presence"}),
    ("attribute_change", {"property": "motion"}), ("global_change", {"property": "identity"}),
    ("local_add", {"change_instruction": ""}), ("local_add", {"changes": [{}]}),
    ("complex_edit", {"target": None, "property": None, "change_instruction": None, "changes": []}),
    ("free_edit", {}), ("not_registered", {}),
])
def test_preset_missing_or_contradictory_shape_is_rejected(preset, updates):
    with pytest.raises(AIContractError):
        create_preset(preset, preset_fields(**updates))


@pytest.mark.parametrize("mutation", ["unknown", "missing", "too_many_changes", "too_many_preserve"])
def test_preset_exact_fields_and_collection_bounds(mutation):
    fields = preset_fields(target=None, property=None, change_instruction=None)
    if mutation == "unknown":
        fields["source"] = "not authorized"
    elif mutation == "missing":
        fields.pop("preserve")
    else:
        key = "changes" if mutation == "too_many_changes" else "preserve"
        fields[key] = [dict(target=str(i), property="identity") for i in range(17)]
        if key == "changes":
            for entry in fields[key]:
                entry["instruction"] = "Change."
    with pytest.raises(AIContractError):
        create_preset("free_edit", fields)


@pytest.mark.parametrize("target", ["  PERSON  ", "\uff30\uff25\uff32\uff33\uff2f\uff2e", "PerSon"])
def test_nfkc_casefold_target_conflicts_are_rejected(target):
    with pytest.raises(AIContractError) as caught:
        create_preset("local_replace", preset_fields(
            target=target, property="identity",
            preserve=[dict(target="person", property="identity")],
        ))
    assert caught.value.category == "unresolved_intent"


@pytest.mark.parametrize("duplicate_side", ["changes", "preserve"])
def test_unicode_whitespace_and_duplicate_keys_are_normalized(duplicate_side):
    entries = [dict(target="  Main\u2003  SUBJECT ", property="identity"),
               dict(target="main subject", property="identity")]
    if duplicate_side == "changes":
        entries = [entry | {"instruction": "Change the identity."} for entry in entries]
    fields = preset_fields(target=None, property=None, change_instruction=None,
                           changes=[], preserve=[])
    fields[duplicate_side] = entries
    with pytest.raises(AIContractError):
        create_preset("free_edit", fields)


def test_conflict_normalization_does_not_rewrite_display_text_or_guess_synonyms():
    fields = preset_fields(target="  Main\u2003 SUBJECT ", property="identity",
                           preserve=[dict(target="protagonist", property="identity")])
    result = create_preset("local_replace", fields)
    assert result.changes[0].target == fields["target"]
    assert result.preserve[0].target == "protagonist"


def test_blank_draft_target_is_unresolved_and_cannot_be_bypassed(profile):
    fields = create_preset("local_add", preset_fields(target_description=""))
    assert fields.unresolved == ("target_description_required",)
    raw = raw_intent(profile) | fields.as_dict()
    raw["unresolved"] = []
    with pytest.raises(AIContractError) as caught:
        validate_intent(raw, profile, resolver(context(profile)))
    assert caught.value.category == "unresolved_intent"


def test_manual_target_works_without_understanding_and_long_original_is_admitted(profile):
    snapshot = context(profile)
    raw = raw_intent(profile)
    result = validate_intent(raw, profile, resolver(snapshot))
    assert snapshot.assets[0].duration_us == 600_000_000
    assert result.source.source_out_us - result.source.source_in_us == 4_000_000
    assert result.target_origin == "manual"


def test_analysis_reviewed_is_fixture_only_not_a_self_asserted_execution_grant(profile):
    raw = raw_intent(profile)
    raw["target_origin"] = "analysis_reviewed"
    assert validate_intent(raw, profile, resolver(context(profile)))
    documented_raw = profile.as_dict()
    documented_raw["evidence"].update(level="documented", source_refs=["documented_doc"])
    for rule in documented_raw["parameters"]:
        rule["evidence_ref"] = "documented_doc"
    documented = validate_profile(documented_raw)
    with pytest.raises(AIContractError) as caught:
        validate_intent(raw, documented, resolver(context(documented)))
    assert caught.value.category == "unresolved_intent"


def test_whole_intent_utf8_limit_applies_even_when_individual_texts_fit(profile):
    raw = raw_intent(profile)
    raw["changes"] = [dict(target=f"fixture_{index}", property="other",
                           instruction="\u754c" * 2048) for index in range(16)]
    with pytest.raises(AIContractError):
        validate_intent(raw, profile, resolver(context(profile)))


@pytest.mark.parametrize("path,bad", [
    ("contract_version", True), ("revision", 0), ("expected_project_revision", True),
    ("intent_id", "int_" + "X" * 32), ("project_id", "project"),
    ("clip_id", "../clip"), ("source.digest", "a" * 64),
    ("source.source_in_us", False), ("source.source_out_us", 1_000_000),
    ("source.source_in_us", -1), ("source.source_out_us", 121_000_001),
    ("user_instruction", ""), ("user_instruction", "x" * 8001),
    ("user_instruction", "command\x00"), ("target_description", ""),
    ("target_description", "x" * 8001), ("target_origin", "analysis_unreviewed"),
    ("unresolved", ["ambiguity"]), ("unresolved", ["x" * 513]),
    ("unresolved", ["x"] * 17), ("audio_policy", "automatic"),
    ("references", [{}] * 9), ("parameter_values", {"vendor_option": "ignored?"}),
    ("changes.0.target", "x" * 257), ("changes.0.instruction", "x" * 2049),
    ("changes.0.property", "arbitrary"), ("preserve.0.target", ""),
    ("preset_id", "complex_edit"),
])
def test_intent_invalid_fields_fail_preflight(profile, path, bad):
    raw = raw_intent(profile)
    set_path(raw, path, bad)
    with pytest.raises(AIContractError):
        validate_intent(raw, profile, resolver(context(profile)))


@pytest.mark.parametrize("field", ["intent", "source", "changes", "preserve", "references"])
@pytest.mark.parametrize("mutation", ["unknown", "missing"])
def test_intent_nested_exact_fields(profile, field, mutation):
    raw = raw_intent(profile)
    raw["references"] = [dict(asset_id=REFERENCE, digest=REFERENCE_DIGEST, role="reference_image")]
    target = raw if field == "intent" else raw[field]
    if isinstance(target, list):
        target = target[0]
    if mutation == "unknown":
        target["remote_command"] = "fixture data"
    else:
        target.pop(next(iter(target)))
    with pytest.raises(AIContractError):
        validate_intent(raw, profile, resolver(context(profile)))


@pytest.mark.parametrize("field,bad", [
    ("ready", False), ("owner_matches", False), ("ready", 1), ("owner_matches", 1),
    ("digest", "sha256:" + "c" * 64), ("byte_length", 2 * 1024 * 1024),
    ("width", 1921), ("height", 1081), ("mime_type", "video/webm"),
    ("duration_us", 4_000_000), ("duration_us", True), ("byte_length", False),
])
def test_trusted_source_checks_are_not_claimed_by_intent(profile, field, bad):
    snapshot = context(profile, assets=[source_fact(**{field: bad})])
    with pytest.raises(AIContractError):
        validate_intent(raw_intent(profile), profile, resolver(snapshot))


@pytest.mark.parametrize("mutation", [
    "wrong_project", "wrong_revision", "wrong_clip", "wrong_source", "clip_interval",
    "duplicate_facts", "missing_fact", "extra_fact", "dict_context", "image_source",
])
def test_context_requires_exact_current_owned_clip_and_assets(profile, mutation):
    snapshot = context(profile)
    if mutation == "wrong_project":
        snapshot = replace(snapshot, project_id="prj_" + "9" * 32)
    elif mutation == "wrong_revision":
        snapshot = replace(snapshot, project_revision=2)
    elif mutation == "wrong_clip":
        snapshot = replace(snapshot, clip=replace(snapshot.clip, clip_id="other_clip"))
    elif mutation == "wrong_source":
        snapshot = replace(snapshot, clip=replace(snapshot.clip, asset_id="other_asset"))
    elif mutation == "clip_interval":
        snapshot = replace(snapshot, clip=replace(snapshot.clip, source_in_us=2_000_000))
    elif mutation == "duplicate_facts":
        snapshot = replace(snapshot, assets=[source_fact(), source_fact()])
    elif mutation == "missing_fact":
        snapshot = replace(snapshot, assets=[])
    elif mutation == "extra_fact":
        snapshot = replace(snapshot, assets=[source_fact(), reference_fact()])
    elif mutation == "dict_context":
        snapshot = snapshot.as_dict()
    else:
        snapshot = replace(snapshot, assets=[source_fact(kind="image", mime_type="image/png",
                                                       duration_us=None)])
    with pytest.raises(AIContractError):
        validate_intent(raw_intent(profile), profile, lambda *_: snapshot)


@pytest.mark.parametrize("path,new", [
    ("adapter_id", "other_adapter"), ("provider_id", "other_provider"),
    ("model_id", "Other model"), ("endpoint_revision", 2), ("capability_revision", 2),
    ("input_rules.0.max_duration_us", 9_000_000), ("parameters.0.default_value", "fine"),
    ("transport.cancellation", "request_only"), ("disclosure.revision", 2),
    ("evidence.verified_scope", "Another reviewed fixture scope."),
])
def test_entire_current_profile_is_compared_for_staleness(profile, path, new):
    raw = profile.as_dict()
    set_path(raw, path, new)
    current = validate_profile(raw)
    with pytest.raises(AIContractError) as caught:
        validate_intent(raw_intent(profile), profile,
                        lambda *_: context(profile, current_profile=current))
    assert caught.value.category == "stale_profile"


@pytest.mark.parametrize("mode", ["unavailable", "understanding", "stale_id", "stale_revision"])
def test_non_edit_unavailable_and_stale_identity_block(profile, mode):
    raw = raw_intent(profile)
    supplied = profile
    if mode in {"unavailable", "understanding"}:
        changed = profile.as_dict()
        if mode == "unavailable":
            changed.update(readiness="unavailable", unavailable_reason="not_implemented")
        else:
            changed["operation"] = "video_understand"
            changed["output_rule"].update(kinds=["text"], mime_types=["application/json"])
        supplied = validate_profile(changed)
    elif mode == "stale_id":
        raw["profile_id"] = "cap_" + "4" * 32
    else:
        raw["capability_revision"] = 2
    with pytest.raises(AIContractError) as caught:
        validate_intent(raw, supplied, resolver(context(supplied)))
    assert caught.value.category == ("unavailable" if mode in {"unavailable", "understanding"}
                                     else "stale_profile")


def test_source_interval_intersects_profile_and_120_second_local_limit(profile):
    changed = profile.as_dict()
    changed["input_rules"][0]["max_duration_us"] = 200_000_000
    broad = validate_profile(changed)
    raw = raw_intent(broad)
    raw["source"].update(source_in_us=0, source_out_us=120_000_000)
    snapshot = context(broad, clip=ClipFact("fixture_clip", SOURCE, 0, 120_000_000))
    assert validate_intent(raw, broad, resolver(snapshot))
    raw["source"]["source_out_us"] += 1
    with pytest.raises(AIContractError):
        validate_intent(raw, broad, resolver(snapshot))


@pytest.mark.parametrize("mutation", ["none", "wrong_digest", "wrong_role", "duplicate",
                                     "required_absent", "too_many", "wrong_kind"])
def test_reference_identity_role_count_and_limits(profile, mutation):
    raw = raw_intent(profile)
    raw["references"] = [dict(asset_id=REFERENCE, digest=REFERENCE_DIGEST, role="reference_image")]
    facts = [source_fact(), reference_fact()]
    if mutation == "wrong_digest":
        raw["references"][0]["digest"] = DIGEST
    elif mutation == "wrong_role":
        raw["references"][0]["role"] = "reference_video"
    elif mutation == "duplicate":
        raw["references"].append(deepcopy(raw["references"][0]))
    elif mutation == "required_absent":
        changed = profile.as_dict()
        changed["input_rules"][1]["min_count"] = 1
        profile = validate_profile(changed)
        raw["references"] = []
        facts = [source_fact()]
    elif mutation == "too_many":
        for index in range(2):
            asset_id = f"fixture_ref_{index}"
            raw["references"].append(dict(asset_id=asset_id, digest=REFERENCE_DIGEST,
                                          role="reference_image"))
            facts.append(reference_fact(asset_id=asset_id))
    elif mutation == "wrong_kind":
        facts[1] = source_fact(asset_id=REFERENCE, digest=REFERENCE_DIGEST)
    snapshot = context(profile, assets=facts)
    if mutation == "none":
        result = validate_intent(raw, profile, resolver(snapshot))
        assert result.references[0].asset_id == REFERENCE
    else:
        with pytest.raises(AIContractError):
            validate_intent(raw, profile, resolver(snapshot))


def test_reference_video_uses_full_duration_not_selected_source_interval(profile):
    changed = profile.as_dict()
    changed["input_rules"].append(input_rule("reference_video", min_count=0))
    profile = validate_profile(changed)
    raw = raw_intent(profile)
    raw["references"] = [dict(asset_id=REFERENCE, digest=REFERENCE_DIGEST, role="reference_video")]
    ref = source_fact(asset_id=REFERENCE, digest=REFERENCE_DIGEST, duration_us=9_000_000)
    assert validate_intent(raw, profile, resolver(context(profile, assets=[source_fact(), ref])))
    too_long = replace(ref, duration_us=11_000_000)
    with pytest.raises(AIContractError) as caught:
        validate_intent(raw, profile,
                        resolver(context(profile, assets=[source_fact(), too_long])))
    assert caught.value.field == "references.duration_us"


def test_resolver_failure_is_sanitized_without_acceptance(profile):
    def broken(*_):
        raise ValueError("PRIVATE_FIXTURE_VALUE")
    with pytest.raises(RuntimeError, match="^AI context resolution failed$") as caught:
        validate_intent(raw_intent(profile), profile, broken)
    assert caught.value.__suppress_context__
    assert caught.value.__cause__ is None
    assert "PRIVATE_FIXTURE_VALUE" not in "".join(traceback.format_exception(caught.value))


def test_resolver_contract_error_field_is_not_trusted_or_exposed(profile):
    marker = "private synthetic resolver marker"

    def broken(*_):
        raise AIContractError("invalid_input", marker)

    with pytest.raises(RuntimeError, match="^AI context resolution failed$") as caught:
        validate_intent(raw_intent(profile), profile, broken)
    assert caught.value.__suppress_context__
    assert caught.value.__cause__ is None
    assert marker not in str(caught.value)
    assert marker not in "".join(traceback.format_exception(caught.value))


def test_serialization_failure_traceback_does_not_include_private_payload(registry):
    marker = "PRIVATE_SERIALIZATION_FIXTURE"
    unsupported_type = type(marker, (), {})
    raw = profile_raw()
    raw["model_id"] = unsupported_type()
    with pytest.raises(AIContractError) as caught:
        validate_profile(raw)
    assert caught.value.field == "profile"
    assert caught.value.__suppress_context__
    assert caught.value.__cause__ is None
    assert marker not in "".join(traceback.format_exception(caught.value))


def test_immutable_defensive_copies_at_all_boundaries(registry):
    raw = profile_raw()
    profile = validate_profile(raw)
    raw["parameters"][0]["allowed_values"].append("injected")
    raw["input_rules"][0]["mime_types"].append("video/webm")
    assert profile.parameters[0].allowed_values == ("draft", "fine")
    assert profile.input_rules[0].mime_types == ("video/mp4",)
    submitted = values()
    normalized = validate_parameters(profile, submitted)
    submitted["quality"] = "fine"
    assert normalized.values["quality"] == "draft"
    facts = [source_fact()]
    snapshot = context(profile, assets=facts)
    facts.clear()
    assert len(snapshot.assets) == 1
    raw_edit = raw_intent(profile)
    result = validate_intent(raw_edit, profile, resolver(snapshot))
    raw_edit["changes"][0]["instruction"] = "injected"
    raw_edit["parameter_values"]["quality"] = "fine"
    assert result.changes[0].instruction == "Make it green."
    assert result.parameter_values["quality"] == "draft"
    exported = result.as_dict()
    exported["source"]["digest"] = "injected"
    exported["changes"][0]["target"] = "injected"
    assert result.source.digest == DIGEST
    assert result.changes[0].target == "jacket"
    with pytest.raises(TypeError):
        result.parameter_values["quality"] = "fine"
    with pytest.raises(FrozenInstanceError):
        result.revision = 2
    with pytest.raises(FrozenInstanceError):
        profile.input_rules[0].max_width = 4096


def test_review_compilation_retains_original_text_and_all_visible_edits(profile):
    raw = raw_intent(profile)
    original = 'Keep this literal: <script>not code</script> https://example.invalid "$()"'
    raw["user_instruction"] = original
    intent = validate_intent(raw, profile, resolver(context(profile)))
    reviewed = compile_review(intent, profile)
    detail = json.loads(reviewed.final_instruction)
    assert reviewed.user_instruction == original == detail["user_instruction"]
    assert reviewed.target_description == detail["target_description"] == raw["target_description"]
    assert detail["changes"] == raw["changes"]
    assert detail["preserve"] == raw["preserve"]
    assert reviewed.profile_id == profile.profile_id
    assert reviewed.capability_revision == profile.capability_revision
    assert "literal" not in repr(intent)


class SyncBytesAdapter:
    """TEST ONLY: synchronous in-memory bytes, with no transport implementation."""

    def __init__(self):
        self.uploads = self.submits = 0
        self.events = []

    def run(self, raw, profile, resolve_context):
        intent = validate_intent(raw, profile, resolve_context)
        reviewed = compile_review(intent, profile)
        self.events.append("preflight")
        self.uploads += 1
        self.submits += 1
        self.events.extend(["fixture_upload", "fixture_submit"])
        return {"media_bytes": b"synthetic-sync", "instruction": reviewed.final_instruction}

    @staticmethod
    def normalize(result):
        return ("fixture_complete", result["media_bytes"])


class AsyncJobAdapter:
    """TEST ONLY: opaque fixture-job shape, deliberately unlike sync bytes."""

    def __init__(self):
        self.uploads = self.submits = 0
        self.events = []
        self.jobs = {}

    def run(self, raw, profile, resolve_context):
        intent = validate_intent(raw, profile, resolve_context)
        compile_review(intent, profile)
        self.events.append("preflight")
        self.uploads += 1
        self.submits += 1
        self.events.extend(["fixture_upload", "fixture_submit"])
        self.jobs["fixture_job_1"] = b"synthetic-async"
        return {"fixture_job": "fixture_job_1", "state": "queued"}

    def normalize(self, result):
        return ("fixture_complete", self.jobs[result["fixture_job"]])


def async_profile(profile):
    raw = profile.as_dict()
    raw.update(profile_id="cap_" + "5" * 32, adapter_id="fixture_async",
               model_id="Fixture Job Editor")
    raw["input_rules"] = [input_rule(max_duration_us=5_000_000, max_width=1280,
                                    max_height=720)]
    raw["parameters"] = [parameter("mode", allowed_values=["balanced", "fast"],
                                   default_value="balanced")]
    raw["transport"].update(submission_mode="async", cancellation="request_only",
                            reconciliation="read_only")
    return validate_profile(raw)


@pytest.mark.parametrize("adapter_type", [SyncBytesAdapter, AsyncJobAdapter])
def test_two_distinct_fake_transport_shapes_share_pure_preflight(profile, adapter_type):
    selected = async_profile(profile) if adapter_type is AsyncJobAdapter else profile
    raw = raw_intent(selected)
    if adapter_type is AsyncJobAdapter:
        raw["parameter_values"] = {"mode": "fast"}
    adapter = adapter_type()
    result = adapter.run(raw, selected, resolver(context(selected)))
    state, content = adapter.normalize(result)
    assert state == "fixture_complete"
    assert type(content) is bytes
    assert adapter.uploads == adapter.submits == 1
    assert adapter.events == ["preflight", "fixture_upload", "fixture_submit"]
    assert ("fixture_job" in result) is (adapter_type is AsyncJobAdapter)
    assert ("media_bytes" in result) is (adapter_type is SyncBytesAdapter)


@pytest.mark.parametrize("adapter_type", [SyncBytesAdapter, AsyncJobAdapter])
@pytest.mark.parametrize("invalid_case", [
    "unknown_parameter", "missing_required", "empty_target", "unresolved", "conflict",
    "digest", "owner", "unready", "stale_profile", "outside_clip", "duration",
    "reference_not_selected", "profile_unavailable", "bad_source_type",
])
def test_every_invalid_fake_preflight_has_zero_upload_and_submit(profile, adapter_type, invalid_case):
    selected = async_profile(profile) if adapter_type is AsyncJobAdapter else profile
    raw = raw_intent(selected)
    if adapter_type is AsyncJobAdapter:
        raw["parameter_values"] = {"mode": "fast"}
    snapshot = context(selected)
    if invalid_case == "unknown_parameter":
        raw["parameter_values"]["unregistered"] = 1
    elif invalid_case == "missing_required":
        raw["parameter_values"] = {}
    elif invalid_case == "empty_target":
        raw["target_description"] = ""
    elif invalid_case == "unresolved":
        raw["unresolved"] = ["User choice remains unresolved."]
    elif invalid_case == "conflict":
        raw["preserve"] = [dict(target="JACKET", property="clothing")]
    elif invalid_case == "digest":
        raw["source"]["digest"] = REFERENCE_DIGEST
    elif invalid_case in {"owner", "unready", "bad_source_type"}:
        fact = source_fact(**({"owner_matches": False} if invalid_case == "owner" else
                             {"ready": False} if invalid_case == "unready" else
                             {"kind": "image", "mime_type": "image/png", "duration_us": None}))
        snapshot = replace(snapshot, assets=[fact])
    elif invalid_case == "stale_profile":
        snapshot = replace(snapshot, current_profile=replace(selected, endpoint_revision=2))
    elif invalid_case == "outside_clip":
        raw["source"]["source_out_us"] = 11_000_000
    elif invalid_case == "duration":
        raw["source"]["source_out_us"] = raw["source"]["source_in_us"] + 100
    elif invalid_case == "reference_not_selected":
        snapshot = replace(snapshot, assets=[source_fact(), reference_fact()])
    else:
        selected = replace(selected, readiness="unavailable", unavailable_reason="not_implemented")
    adapter = adapter_type()
    with pytest.raises(AIContractError):
        adapter.run(raw, selected, lambda *_: snapshot)
    assert adapter.uploads == adapter.submits == 0
    assert adapter.events == []
    if adapter_type is AsyncJobAdapter:
        assert adapter.jobs == {}


def test_profiles_do_not_leak_options_or_expand_reference_duration_and_resolution(profile):
    selected = async_profile(profile)
    raw = raw_intent(selected)
    with pytest.raises(AIContractError):
        validate_intent(raw, selected, resolver(context(selected)))
    assert set(initial_parameters(selected).values) == {"mode"}
    raw["parameter_values"] = {"mode": "balanced"}
    for fact in (source_fact(width=1281), source_fact(height=721)):
        with pytest.raises(AIContractError):
            validate_intent(raw, selected, resolver(context(selected, assets=[fact])))
    raw["source"]["source_out_us"] = 7_000_000
    with pytest.raises(AIContractError):
        validate_intent(raw, selected, resolver(context(selected)))
    raw["source"]["source_out_us"] = 5_000_000
    raw["references"] = [dict(asset_id=REFERENCE, digest=REFERENCE_DIGEST, role="reference_image")]
    with pytest.raises(AIContractError):
        validate_intent(raw, selected, resolver(context(selected, assets=[source_fact(), reference_fact()])))


def test_pure_contract_calls_perform_no_io_process_or_logging(profile, monkeypatch):
    raw = raw_intent(profile)
    snapshot = context(profile)
    touched = []
    def forbidden(*args, **kwargs):
        touched.append("unexpected side effect")
        raise AssertionError("Pure W3-1 contract attempted a side effect")
    with monkeypatch.context() as guard:
        for module, name in ((builtins, "open"), (io, "open"), (os, "open"),
                             (socket, "socket"), (subprocess, "Popen"), (logging.Logger, "_log")):
            guard.setattr(module, name, forbidden)
        validated = validate_profile(profile)
        initial_parameters(validated)
        validate_parameters(validated, values())
        create_preset("local_add", preset_fields())
        intent = validate_intent(raw, validated, resolver(snapshot))
        compile_review(intent, validated)
    assert touched == []
    assert snapshot == context(profile)
    assert raw == raw_intent(profile)
