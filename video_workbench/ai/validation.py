"""Strict side-effect-free capability and parameter validation."""

from dataclasses import fields
from decimal import Decimal
from fractions import Fraction
import json
import math
import re
import unicodedata
from types import MappingProxyType

from .contracts import (
    AIContractError, CapabilityProfile, DisclosureRule, EvidenceRecord, InputRule,
    NormalizedParameters, OutputRule, ParameterRule, TransportRule, Value,
)
from ..media.models import MediaLimits
from ..projects.schema import timestamp
from ..media import MediaIngestError


LIMITS = MediaLimits()
LOCAL_ID = r"[a-zA-Z0-9_-]{1,128}"
VIDEO_MIMES = {"video/mp4", "video/webm"}
IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp"}
# No application entries in W3-1. Tests inject local, read-only registries.
EVIDENCE_REFS = MappingProxyType({})
PREDICATES = MappingProxyType({})


def invalid(field, category="invalid_input"):
    raise AIContractError(category, field) from None


def text(value, field, maximum=2048, *, empty=False):
    if type(value) is not str or len(value) > maximum or (
        not empty and not value.strip()
    ) or any(unicodedata.category(char) in {"Cc", "Cs"} for char in value):
        invalid(field)
    return value


def integer(value, field, minimum=1, maximum=None):
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        invalid(field)
    return value


def identifier(value, field, pattern=LOCAL_ID):
    if type(value) is not str or not re.fullmatch(pattern, value):
        invalid(field)
    return value


def choice(value, allowed, field):
    if type(value) is not str or value not in allowed:
        invalid(field)
    return value


def keys(value, expected, field):
    if type(value) is not dict or set(value) != set(expected):
        invalid(field)
    return value


def record(value, cls, field):
    return keys(value, (item.name for item in fields(cls)), field)


def sequence(value, field, maximum, minimum=0):
    if type(value) not in (tuple, list) or not minimum <= len(value) <= maximum:
        invalid(field)
    return tuple(value)


def unique(values, field):
    if len(set(values)) != len(values):
        invalid(field)
    return values


def bounded(raw, field):
    try:
        if isinstance(raw, Value):
            raw = raw.as_dict()
        encoded = json.dumps(raw, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":"), sort_keys=True).encode("utf-8")
    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError):
        invalid(field)
    if len(encoded) > 65536:
        invalid(field)
    return raw


def _finite(value, kind, field):
    if type(value) not in ((int,) if kind == "integer" else (int, float)):
        invalid(field)
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        invalid(field)
    return value


def _parameter_value(rule, value, field):
    if rule.value_type == "enum":
        choice(value, rule.allowed_values, field)
    elif rule.value_type == "boolean":
        if type(value) is not bool:
            invalid(field)
    else:
        _finite(value, rule.value_type, field)
        # Fraction(Decimal(str(...))) keeps decimal steps exact even when the
        # quotient would exceed Decimal's current precision context.
        number, low, high, step = (
            Fraction(Decimal(str(item)))
            for item in (value, rule.minimum, rule.maximum, rule.step)
        )
        if not low <= number <= high or ((number - low) / step).denominator != 1:
            invalid(field)
    return value


def _parameter(raw):
    record(raw, ParameterRule, "parameters")
    identifier(raw["key"], "parameters.key", r"[a-zA-Z_][a-zA-Z0-9_]{0,63}")
    text(raw["label"], "parameters.label", 128)
    if raw["unit"] is not None:
        text(raw["unit"], "parameters.unit")
    identifier(raw["evidence_ref"], "parameters.evidence_ref")
    for key in ("required", "editable"):
        if type(raw[key]) is not bool:
            invalid("parameters." + key)
    kind = choice(raw["value_type"], {"enum", "integer", "number", "boolean"}, "parameters.value_type")
    choice(raw["default_mode"], {"none", "value", "provider_omission"}, "parameters.default_mode")
    if kind == "enum":
        values = sequence(raw["allowed_values"], "parameters.allowed_values", 64, 1)
        unique(tuple(text(item, "parameters.allowed_values", 128) for item in values),
               "parameters.allowed_values")
    elif raw["allowed_values"] is not None:
        invalid("parameters.allowed_values")
    if kind in {"integer", "number"}:
        for key in ("minimum", "maximum", "step"):
            _finite(raw[key], kind, "parameters." + key)
        if raw["minimum"] > raw["maximum"] or raw["step"] <= 0:
            invalid("parameters.step")
    elif any(raw[key] is not None for key in ("minimum", "maximum", "step")):
        invalid("parameters.minimum")
    rule = ParameterRule(**raw)
    if rule.default_mode == "value":
        _parameter_value(rule, rule.default_value, "parameters.default_value")
    elif rule.default_value is not None:
        invalid("parameters.default_value")
    if not rule.editable and rule.default_mode != "value":
        invalid("parameters.editable")
    return rule


def _input(raw):
    record(raw, InputRule, "input_rules")
    role = choice(raw["role"], {"source_video", "reference_image", "reference_video"}, "input_rules.role")
    image = role == "reference_image"
    kinds = sequence(raw["kinds"], "input_rules.kinds", 1, 1)
    if kinds != (("image",) if image else ("video",)):
        invalid("input_rules.kinds")
    mimes = sequence(raw["mime_types"], "input_rules.mime_types", 8, 1)
    unique(tuple(choice(item, IMAGE_MIMES if image else VIDEO_MIMES,
                        "input_rules.mime_types") for item in mimes), "input_rules.mime_types")
    integer(raw["min_count"], "input_rules.min_count", 0, 8)
    integer(raw["max_count"], "input_rules.max_count", 1, 8)
    if raw["min_count"] > raw["max_count"] or (
        role == "source_video" and (raw["min_count"], raw["max_count"]) != (1, 1)
    ):
        invalid("input_rules.min_count")
    integer(raw["max_bytes_each"], "input_rules.max_bytes_each", 1,
            LIMITS.max_still_bytes if image else LIMITS.max_video_audio_bytes)
    integer(raw["max_width"], "input_rules.max_width", 1,
            LIMITS.max_still_width if image else LIMITS.max_video_width)
    integer(raw["max_height"], "input_rules.max_height", 1,
            LIMITS.max_still_height if image else LIMITS.max_video_height)
    if image:
        if raw["min_duration_us"] is not None or raw["max_duration_us"] is not None:
            invalid("input_rules.duration")
    else:
        integer(raw["min_duration_us"], "input_rules.min_duration_us")
        integer(raw["max_duration_us"], "input_rules.max_duration_us")
        if raw["max_duration_us"] < raw["min_duration_us"]:
            invalid("input_rules.max_duration_us")
    return InputRule(**raw)


def validate_profile(raw):
    raw = bounded(raw, "profile")
    record(raw, CapabilityProfile, "profile")
    if type(raw["contract_version"]) is not int or raw["contract_version"] != 1:
        invalid("contract_version")
    identifier(raw["profile_id"], "profile_id", r"cap_[a-f0-9]{32}")
    for key in ("adapter_id", "provider_id"):
        identifier(raw[key], key)
    text(raw["model_id"], "model_id", 256)
    for key in ("endpoint_revision", "capability_revision"):
        integer(raw[key], key)
    choice(raw["operation"], {"video_understand", "video_edit"}, "operation")
    choice(raw["readiness"], {"unavailable", "experimental", "verified"}, "readiness")
    if raw["readiness"] == "unavailable":
        choice(raw["unavailable_reason"], {
            "not_implemented", "unsupported_operation", "missing_evidence",
            "missing_credentials", "account_unavailable", "stale_profile",
        }, "unavailable_reason")
    elif raw["unavailable_reason"] is not None:
        invalid("unavailable_reason")
    inputs = tuple(_input(item) for item in sequence(raw["input_rules"], "input_rules", 3))
    unique(tuple(item.role for item in inputs), "input_rules.role")
    if raw["operation"] == "video_edit" and not any(item.role == "source_video" for item in inputs):
        invalid("input_rules")
    parameters = tuple(_parameter(item) for item in sequence(raw["parameters"], "parameters", 32))
    unique(tuple(item.key for item in parameters), "parameters.key")
    constraints = unique(tuple(identifier(item, "constraint_ids") for item in
                               sequence(raw["constraint_ids"], "constraint_ids", 32)), "constraint_ids")
    if any(item not in PREDICATES or not callable(PREDICATES[item]) for item in constraints):
        invalid("constraint_ids")

    output = record(raw["output_rule"], OutputRule, "output_rule")
    kinds = unique(tuple(choice(item, {"video", "text"}, "output_rule.kinds")
                         for item in sequence(output["kinds"], "output_rule.kinds", 2, 1)), "output_rule.kinds")
    mimes = unique(tuple(choice(item, VIDEO_MIMES | {"text/plain", "application/json"},
                               "output_rule.mime_types")
                         for item in sequence(output["mime_types"], "output_rule.mime_types", 8, 1)),
                   "output_rule.mime_types")
    if any((mime in VIDEO_MIMES and "video" not in kinds) or
           (mime not in VIDEO_MIMES and "text" not in kinds) for mime in mimes):
        invalid("output_rule.mime_types")
    if kinds != (("video",) if raw["operation"] == "video_edit" else ("text",)):
        invalid("output_rule.kinds")
    for key, values in {
        "duration_behavior": {"preserve", "variable", "unknown"},
        "audio_behavior": {"preserves_source", "generates", "silent", "unknown"},
        "canvas_behavior": {"preserve", "parameterized", "fixed", "unknown"},
    }.items():
        choice(output[key], values, "output_rule." + key)
    transport = record(raw["transport"], TransportRule, "transport")
    for key, values in {
        "submission_mode": {"sync", "async"}, "idempotency": {"unsupported", "documented"},
        "cancellation": {"unsupported", "request_only", "confirmed"},
        "reconciliation": {"unavailable", "read_only"},
    }.items():
        choice(transport[key], values, "transport." + key)
    disclosure = record(raw["disclosure"], DisclosureRule, "disclosure")
    integer(disclosure["revision"], "disclosure.revision")
    for key in ("retention", "pricing"):
        choice(disclosure[key], {"known", "unknown"}, "disclosure." + key)
        summary = text(disclosure[key + "_summary"], "disclosure." + key + "_summary")
        if "<" in summary or ">" in summary:
            invalid("disclosure." + key + "_summary")
    choice(disclosure["cleanup"], {"unsupported", "owned_uploads"}, "disclosure.cleanup")
    evidence = record(raw["evidence"], EvidenceRecord, "evidence")
    choice(evidence["level"], {"fixture", "documented", "live_scoped"}, "evidence.level")
    try:
        timestamp(evidence["reviewed_at"])
    except MediaIngestError:
        invalid("evidence.reviewed_at")
    refs = unique(tuple(identifier(item, "evidence.source_refs") for item in
                        sequence(evidence["source_refs"], "evidence.source_refs", 32, 1)),
                  "evidence.source_refs")
    text(evidence["verified_scope"], "evidence.verified_scope")
    if raw["readiness"] == "verified" and evidence["level"] != "live_scoped":
        invalid("readiness")
    if any(item.evidence_ref not in refs for item in parameters):
        invalid("parameters.evidence_ref")
    if any(item not in EVIDENCE_REFS for item in refs):
        invalid("evidence.source_refs")
    levels = {"fixture": 0, "documented": 1, "live_scoped": 2}
    if any(EVIDENCE_REFS[item] not in levels or
           levels[EVIDENCE_REFS[item]] < levels[evidence["level"]] for item in refs):
        invalid("evidence.level")
    return CapabilityProfile(**{
        **raw, "input_rules": inputs, "parameters": parameters, "constraint_ids": constraints,
        "output_rule": OutputRule(**output), "transport": TransportRule(**transport),
        "disclosure": DisclosureRule(**disclosure), "evidence": EvidenceRecord(**evidence),
    })


def initial_parameters(profile):
    profile = validate_profile(profile)
    return NormalizedParameters(
        {item.key: item.default_value for item in profile.parameters if item.default_mode == "value"},
        tuple(item.key for item in profile.parameters if item.default_mode == "provider_omission"),
    )


def validate_parameters(profile, user_values):
    profile = validate_profile(profile)
    user_values = bounded(user_values, "parameter_values")
    if type(user_values) is not dict or len(user_values) > 32:
        invalid("parameter_values")
    rules = {item.key: item for item in profile.parameters}
    if set(user_values) - rules.keys():
        invalid("parameter_values")
    values, omissions = {}, []
    for key, rule in rules.items():
        if key not in user_values:
            if rule.default_mode == "provider_omission":
                omissions.append(key)
            elif rule.required or not rule.editable:
                invalid("parameter_values")
            continue
        value = _parameter_value(rule, user_values[key], "parameter_values")
        if not rule.editable and value != rule.default_value:
            invalid("parameter_values")
        values[key] = value
    normalized = NormalizedParameters(values, tuple(omissions))
    for predicate_id in profile.constraint_ids:
        try:
            accepted = PREDICATES[predicate_id](normalized)
        except Exception:
            raise RuntimeError("AI parameter constraint failed") from None
        if accepted is not True:
            invalid("parameter_values")
    return normalized
