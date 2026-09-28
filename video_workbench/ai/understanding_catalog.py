"""Offline video-understanding capability catalog.

This module is a read-only evidence projection, not a provider registry or a
transport.  Entries deliberately use the same profile-shaped vocabulary as
the existing AI capability records while keeping model-specific evidence out
of the production ``profiles`` mapping.
"""

from copy import deepcopy
import hashlib
import json


CATALOG_REVISION = 3

# WSP-10 capability-type result routing.  A capability has exactly one allowed
# private result lane; ``editing`` stays blocked/unverified because no editing
# profile is registered.  This is a routing declaration, not an executor.
RESULT_LANES = {
    "understanding": "private_understanding_suggestion",
    "generation": "private_candidate",
    "editing": "blocked_unverified",
}
LANE_REUSE_API = {
    "private_understanding_suggestion": "analysis",
    "private_candidate": "candidate",
    "blocked_unverified": None,
}
DECISION_SCHEMA = "wsp10.capability_decision.v1"
DECISION_FIELDS = (
    "schema catalog_revision provider_id model_id capability entry_capability "
    "capability_matches profile_id operation availability allowed reason result_lane reuse_api"
)


def result_lane(capability):
    """Return the frozen private lane for one capability type."""
    return RESULT_LANES.get(capability, "blocked_unverified")


def _canonical(value):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _digest(value):
    return "sha256:" + hashlib.sha256(_canonical(value)).hexdigest()

# These are GenBox input guards, not claims about any vendor's maximums.
LOCAL_INPUT_BOUNDARY = {
    "container": "mp4",
    "video_codec": "h264",
    "audio": "silent_only",
    "max_bytes": 8 * 1024 * 1024,
    "max_duration_seconds": 10,
    "source_interval": "full_source_only",
    "preserve_source": True,
}


def _entry(
    *,
    provider_id,
    model_id,
    availability,
    input_modes,
    structured_output,
    response_text_path,
    file_readiness,
    limits,
    pricing,
    retention,
    source_refs,
    notes,
    protocol,
    capability="understanding",
    operation="video_understand",
):
    profile_id = "cap_" + hashlib.sha256(
        f"catalog:{provider_id}:{model_id}".encode("utf-8")
    ).hexdigest()[:32]
    return {
        "contract_version": 1,
        "catalog_revision": CATALOG_REVISION,
        "profile_id": profile_id,
        "adapter_id": "offline_capability_catalog",
        "provider_id": provider_id,
        "model_id": model_id,
        "endpoint_revision": 0,
        "operation": operation,
        "capability": capability,
        "capability_revision": CATALOG_REVISION,
        "availability": availability,
        "readiness": "unavailable" if availability != "available" else "experimental",
        "unavailable_reason": "missing_evidence" if availability != "available" else None,
        "input_modes": tuple(input_modes),
        "structured_output": structured_output,
        "response_text_path": response_text_path,
        "file_readiness": dict(file_readiness),
        "limits": dict(limits),
        "pricing": dict(pricing),
        "retention": dict(retention),
        "automatic_fallback": False,
        "local_input_boundary": dict(LOCAL_INPUT_BOUNDARY),
        "evidence": {
            "level": "documented" if availability == "available" else "unverified",
            "source_refs": tuple(source_refs),
        },
        "notes": tuple(notes),
        # This is an evidence-shaped adapter description, not a wire DTO.
        "synthetic_protocol": dict(protocol),
        "synthetic_only": protocol.get("adapter") == "synthetic_only",
    }


_CATALOG = (
    _entry(
        provider_id="google",
        model_id="gemini-3.8-flash",
        availability="blocked",
        input_modes=("native_video_file", "file_id"),
        structured_output="documented_json_schema",
        response_text_path="steps[].model_output.content[].text",
        file_readiness={"required": True, "states": ("ACTIVE",), "submit_before_active": False},
        limits={
            "duration_seconds": "vendor_limit_not_reused",
            "size_bytes": "vendor_limit_not_reused",
            "formats": ("video/mp4",),
            "frame_sampling": "provider_managed",
        },
        pricing={
            "status": "blocked_unknown_video_input_price",
            "input_text_usd_per_1m": 0.75,
            "input_video_usd_per_1m": None,
            "output_usd_per_1m_including_thinking": 3.75,
            "effective_through": "2026-12-31",
        },
        retention={"status": "account_scope_unverified", "region": "unverified"},
        source_refs=(
            "google_gemini_video_understanding_2026-09-22",
            "google_gemini_files_api_2026-09-22",
            "google_gemini_interactions_api_2026-09-22",
            "google_gemini_pricing_2026-09-22",
        ),
        notes=(
            "Native video protocol is documented, but video-input pricing and retention evidence are missing.",
            "Omni and Veo are separate generation/editing providers, not this understanding entry.",
        ),
        protocol={
            "adapter": "not_callable",
            "input_state": "ACTIVE_required_when_file_mode_is_used",
            "terminal_states": ("completed", "failed", "truncated", "unknown"),
        },
    ),
    _entry(
        provider_id="qwen",
        model_id="qwen-vl-video-candidate",
        availability="blocked",
        input_modes=("native_video_file", "video_url", "frame_sequence"),
        structured_output="documented_or_model_specific",
        response_text_path="response.output_text_or_content_text",
        file_readiness={"required": "provider_specific", "states": ("unknown",), "submit_before_active": False},
        limits={
            "duration_seconds": "not_verified",
            "size_bytes": "not_verified",
            "formats": ("video/mp4", "provider_specific"),
            "frame_sampling": "provider_specific",
        },
        pricing={"status": "not_verified", "input_video_usd_per_1m": None, "output_usd_per_1m": None},
        retention={"status": "not_verified", "region": "not_verified"},
        source_refs=("aliyun_model_studio_qwen_video_2026-09-22",),
        notes=(
            "Candidate layer only; official evidence is insufficient to authorize a callable profile.",
            "No Qwen client, upload path or frame extraction is introduced here.",
        ),
        protocol={
            "adapter": "synthetic_only",
            "submission_modes": ("native_video_file", "video_url", "frame_sequence"),
            "terminal_states": ("completed", "failed", "truncated", "unknown"),
            "response_text_path": "response.output_text_or_content_text",
        },
    ),
    _entry(
        provider_id="doubao",
        model_id="doubao-video-understanding-candidate",
        availability="blocked",
        input_modes=("file_id", "video_url"),
        structured_output="not_verified",
        response_text_path="unknown_provider_response_path",
        file_readiness={"required": True, "states": ("ACTIVE",), "submit_before_active": False},
        limits={
            "duration_seconds": "not_verified",
            "size_bytes": "not_verified",
            "formats": ("video/mp4", "provider_specific"),
            "frame_sampling": "provider_specific",
        },
        pricing={"status": "not_verified", "input_video_usd_per_1m": None, "output_usd_per_1m": None},
        retention={"status": "not_verified", "region": "not_verified"},
        source_refs=("volcengine_doubao_video_protocol_2026-09-22",),
        notes=(
            "file_id/video_url and ACTIVE are retained as verification targets, not as proven GenBox protocol.",
            "No automatic polling, fallback or provider registration is allowed.",
        ),
        protocol={
            "adapter": "synthetic_only",
            "submission_modes": ("file_id", "video_url"),
            "required_ready_state": "ACTIVE",
            "terminal_states": ("completed", "failed", "truncated", "unknown"),
            "response_text_path": "synthetic.payload.target_description",
        },
    ),
    _entry(
        provider_id="seedance",
        model_id="seedance-video-generation-candidate",
        availability="blocked",
        input_modes=("text_prompt", "video_url"),
        structured_output="not_verified",
        response_text_path="response.video_url",
        file_readiness={"required": False, "states": (), "submit_before_active": True},
        limits={
            "duration_seconds": "not_verified",
            "size_bytes": "not_verified",
            "formats": ("video/mp4", "provider_specific"),
            "frame_sampling": "not_applicable",
        },
        pricing={"status": "not_verified", "input_video_usd_per_1m": None, "output_usd_per_second": None},
        retention={"status": "not_verified", "region": "not_verified", "url_ttl": "not_verified"},
        source_refs=("volcengine_seedance_video_generation_2026-09-24",),
        notes=(
            "Generation candidate only; success URL, expiry and download lifecycle are synthetic evidence targets.",
            "Generation does not imply video editing and no editing profile is registered.",
        ),
        protocol={
            "adapter": "synthetic_only",
            "submission_modes": ("text_prompt", "video_url"),
            "terminal_states": ("queued", "running", "cancelled", "succeeded", "failed", "unknown"),
            "success_fields": ("video_url", "expires_at"),
        },
        capability="generation",
        operation="video_generate",
    ),
    _entry(
        provider_id="minimax",
        model_id="minimax-h3-context-ir-candidate",
        availability="blocked",
        input_modes=("prompt_context", "video_url", "frame_sequence"),
        structured_output="documented_or_model_specific",
        response_text_path="response.output_text_or_content_text",
        file_readiness={"required": False, "states": (), "submit_before_active": True},
        limits={
            "duration_seconds": "not_verified",
            "size_bytes": "not_verified",
            "formats": ("video/mp4", "provider_specific"),
            "frame_sampling": "provider_specific",
        },
        pricing={"status": "not_verified", "input_video_usd_per_1m": None, "output_usd_per_1m": None},
        retention={"status": "not_verified", "region": "not_verified"},
        source_refs=("minimax_h3_context_ir_2026-09-24",),
        notes=(
            "Context-IR is a multimodal prompt/context understanding candidate only.",
            "Editing remains blocked and no video-generation behavior is inferred from this profile.",
        ),
        protocol={
            "adapter": "synthetic_only",
            "submission_modes": ("prompt_context", "video_url", "frame_sequence"),
            "terminal_states": ("completed", "failed", "unknown"),
        },
        capability="understanding",
        operation="video_understand",
    ),
    _entry(
        provider_id="minimax",
        model_id="minimax-h3-video-generation-candidate",
        availability="blocked",
        input_modes=("text_prompt", "video_url"),
        structured_output="not_verified",
        response_text_path="response.video_url",
        file_readiness={"required": False, "states": (), "submit_before_active": True},
        limits={
            "duration_seconds": "not_verified",
            "size_bytes": "not_verified",
            "formats": ("video/mp4", "provider_specific"),
            "frame_sampling": "not_applicable",
        },
        pricing={"status": "not_verified", "input_video_usd_per_1m": None, "output_usd_per_second": None},
        retention={"status": "not_verified", "region": "not_verified", "url_ttl": "not_verified"},
        source_refs=("minimax_h3_video_generation_2026-09-24",),
        notes=(
            "H3 video generation candidate only; editing remains blocked/unverified.",
            "No output URL is treated as durable or downloadable without explicit expiry evidence.",
        ),
        protocol={
            "adapter": "synthetic_only",
            "submission_modes": ("text_prompt", "video_url"),
            "terminal_states": ("queued", "running", "cancelled", "succeeded", "failed", "unknown"),
            "success_fields": ("video_url", "expires_at"),
        },
        capability="generation",
        operation="video_generate",
    ),
    _entry(
        provider_id="openai",
        model_id="gpt-4o",
        availability="blocked",
        input_modes=("frame_sequence",),
        structured_output="documented_json_schema_for_text_outputs",
        response_text_path="response_output_text_or_content_text_not_video_native",
        file_readiness={"required": False, "states": (), "submit_before_active": True},
        limits={
            "duration_seconds": "not_applicable_without_frame_contract",
            "size_bytes": "per_image_limits",
            "formats": ("image/jpeg", "image/png", "image/webp"),
            "frame_sampling": "not_implemented",
        },
        pricing={"status": "model_and_image_token_pricing_requires_recheck", "input_video_usd_per_1m": None, "output_usd_per_1m": None},
        retention={"status": "account_policy_must_be_rechecked", "region": "account_scope_unverified"},
        source_refs=("openai_vision_image_input_2026-09-22",),
        notes=(
            "OpenAI is listed only as a frame-sequence candidate; native video-file understanding is not claimed.",
            "Any extraction, sampling and upload contract requires a separate approved proposal.",
        ),
        protocol={
            "adapter": "not_implemented",
            "terminal_states": ("unknown",),
        },
    ),
    _entry(
        provider_id="glm",
        model_id="glm-video-unknown",
        availability="unverified",
        input_modes=(),
        structured_output="unknown",
        response_text_path=None,
        file_readiness={"required": "unknown", "states": (), "submit_before_active": False},
        limits={"duration_seconds": "unknown", "size_bytes": "unknown", "formats": (), "frame_sampling": "unknown"},
        pricing={"status": "unknown", "input_video_usd_per_1m": None, "output_usd_per_1m": None},
        retention={"status": "unknown", "region": "unknown"},
        source_refs=("glm_video_official_evidence_missing_2026-09-22",),
        notes=("Kept outside the callable catalog until official protocol, price and retention evidence exists.",),
        protocol={"adapter": "not_implemented", "terminal_states": ("unknown",)},
    ),
    _entry(
        provider_id="minimax",
        model_id="minimax-video-unknown",
        availability="unverified",
        input_modes=(),
        structured_output="unknown",
        response_text_path=None,
        file_readiness={"required": "unknown", "states": (), "submit_before_active": False},
        limits={"duration_seconds": "unknown", "size_bytes": "unknown", "formats": (), "frame_sampling": "unknown"},
        pricing={"status": "unknown", "input_video_usd_per_1m": None, "output_usd_per_1m": None},
        retention={"status": "unknown", "region": "unknown"},
        source_refs=("minimax_video_official_evidence_missing_2026-09-22",),
        notes=("Kept outside the callable catalog until official protocol, price and retention evidence exists.",),
        protocol={"adapter": "not_implemented", "terminal_states": ("unknown",)},
    ),
)


def capability_catalog():
    """Return a defensive copy; this function never mutates runtime profiles."""
    return deepcopy(_CATALOG)


def catalog_preflight(provider_id, model_id, capability=None):
    """Evaluate one selected model/capability without selecting a fallback."""
    matches = [
        item for item in _CATALOG
        if item["provider_id"] == provider_id and item["model_id"] == model_id
    ]
    if len(matches) != 1:
        return {
            "provider_id": provider_id,
            "model_id": model_id,
            "allowed": False,
            "availability": "blocked",
            "reason": "model_not_in_catalog",
            "automatic_fallback": False,
        }
    entry = matches[0]
    capability_matches = capability is None or entry["capability"] == capability
    allowed = entry["availability"] == "available" and capability_matches
    result = {
        "provider_id": provider_id,
        "model_id": model_id,
        "allowed": allowed,
        "availability": entry["availability"],
        "reason": (
            None if allowed else
            "capability_mismatch" if not capability_matches else
            "missing_or_unverified_evidence"
        ),
        "automatic_fallback": False,
    }
    if capability is not None:
        result["capability"] = entry["capability"]
    return result


def capability_decision(provider_id, model_id, capability):
    """Freeze one selected provider/model/capability into a stable decision.

    The returned ``decision_id`` binds the selected provider, model, capability,
    catalog revision and the resolved private result lane.  Any change to the
    selection or to the catalog revision produces a different id, which is what
    lets a later result be rejected as stale instead of being routed.
    """
    preflight = catalog_preflight(provider_id, model_id, capability)
    entries = [
        item for item in _CATALOG
        if item["provider_id"] == provider_id and item["model_id"] == model_id
    ]
    entry = entries[0] if len(entries) == 1 else None
    entry_capability = entry["capability"] if entry else None
    matches = entry is not None and entry_capability == capability
    lane = result_lane(capability) if matches else "blocked_unverified"
    binding = {
        "schema": DECISION_SCHEMA,
        "catalog_revision": CATALOG_REVISION,
        "provider_id": provider_id,
        "model_id": model_id,
        "capability": capability,
        "entry_capability": entry_capability,
        "capability_matches": matches,
        "profile_id": entry["profile_id"] if entry else None,
        "operation": entry["operation"] if entry else None,
        "availability": entry["availability"] if entry else "blocked",
        "allowed": preflight["allowed"],
        "reason": preflight["reason"],
        "result_lane": lane,
        "reuse_api": LANE_REUSE_API[lane],
    }
    return {**binding, "decision_id": _digest(binding)}


def default_profiles_unchanged(flow):
    """Explicitly document the non-registration boundary for callers/tests."""
    return not getattr(flow, "profiles", None)
