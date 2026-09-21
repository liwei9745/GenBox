"""Offline Omni qualification scaffolding, NOT a Google wire adapter.

The fixture vocabulary below is synthetic, not a Files/Interactions schema.
No network, credentials, media preparation, registry mutation or audio conversion
is performed here. Documented wire/output qualification remains a separate gate.
"""

from dataclasses import dataclass

from .contracts import AIContractError, Value
from .intents import _context, validate_intent
from .presets import compile_review
from .validation import identifier, integer, validate_profile


OMNI_ADAPTER_ID = "google-omni-interactions"
OMNI_PROVIDER_ID = "google"
OMNI_MODEL_ID = "gemini-omni-1.1-flash"
OMNI_PROFILE_ID = "cap_" + "7" * 32
OMNI_EVIDENCE_REF = "omni_qualification_fixture"
# Approved LOCAL envelope, not a newly verified vendor maximum.
OMNI_MAX_DURATION_US = 10_000_000
OMNI_MAX_BYTES = 512 * 1024 * 1024


def omni_profile_raw():
    """Return an unavailable candidate; injected evidence is still required."""
    return {
        "contract_version": 1, "profile_id": OMNI_PROFILE_ID,
        "adapter_id": OMNI_ADAPTER_ID, "provider_id": OMNI_PROVIDER_ID,
        "model_id": OMNI_MODEL_ID, "endpoint_revision": 1,
        "operation": "video_edit", "capability_revision": 1,
        "readiness": "unavailable", "unavailable_reason": "missing_evidence",
        "input_rules": [{
            "role": "source_video", "kinds": ["video"],
            "mime_types": ["video/mp4", "video/webm"],
            "min_count": 1, "max_count": 1, "max_bytes_each": OMNI_MAX_BYTES,
            "min_duration_us": 1, "max_duration_us": OMNI_MAX_DURATION_US,
            "max_width": 1920, "max_height": 1080,
        }],
        "output_rule": {
            "kinds": ["video"], "mime_types": ["video/mp4", "video/webm"],
            "duration_behavior": "unknown", "audio_behavior": "unknown",
            "canvas_behavior": "unknown",
        },
        "parameters": [], "constraint_ids": [],
        "transport": {
            "submission_mode": "async", "idempotency": "unsupported",
            "cancellation": "unsupported", "reconciliation": "unavailable",
        },
        "disclosure": {
            "revision": 1, "retention": "unknown",
            "retention_summary": "Provider retention is not qualified.",
            "cleanup": "unsupported", "pricing": "unknown",
            "pricing_summary": "Provider pricing is not qualified.",
        },
        "evidence": {
            "level": "fixture", "reviewed_at": "2026-09-21T00:00:00Z",
            "source_refs": [OMNI_EVIDENCE_REF],
            "verified_scope": "Synthetic local boundaries only; not Google wire evidence.",
        },
    }


@dataclass(frozen=True, repr=False)
class OmniSelectionPlan(Value):
    """Private selected interval, NOT staged/uploadable bytes or permission."""

    project_id: str
    project_revision: int
    clip_id: str
    asset_id: str
    digest: str
    source_in_us: int
    source_out_us: int
    mime_type: str
    original_byte_length: int
    width: int
    height: int
    profile_id: str
    capability_revision: int


@dataclass(frozen=True, repr=False)
class OmniFixtureRequest(Value):
    """Synthetic handoff fields; must never be serialized to Google."""

    model: str
    operation: str
    input_fixture_id: str
    reviewed_instruction: str


@dataclass(frozen=True, repr=False)
class OmniFixtureReceipt(Value):
    """Synthetic metadata only; not decoded media or an authorized candidate."""

    status: str
    interaction_id: str | None
    output_file_id: str | None
    mime_type: str | None
    byte_length: int | None
    reason_code: str | None


def _fixture_profile(profile):
    profile = validate_profile(profile)
    expected = omni_profile_raw()
    expected.update(readiness="experimental", unavailable_reason=None)
    if profile.as_dict() != expected:
        raise AIContractError("unavailable", "profile")
    return profile


def _selection(raw, profile, resolve_context):
    profile = _fixture_profile(profile)
    snapshots = []

    def resolve(*args):
        context = resolve_context(*args)
        snapshots.append(context)
        return context

    intent = validate_intent(raw, profile, resolve)
    if intent.audio_policy != "silent":
        raise AIContractError("unavailable", "audio_policy")
    # Unknown vendor audio support cannot authorize edits to, or preservation
    # promises about, audio. Audio policy itself is not silently rewritten.
    if any(item.property == "audio" for item in (*intent.changes, *intent.preserve)):
        raise AIContractError("unavailable", "audio_policy")
    # Normalize the captured snapshot after core validation so fact errors
    # retain the core error category instead of becoming resolver failures.
    context = _context(snapshots[0])
    fact = next(item for item in context.assets if item.asset_id == intent.source.asset_id)
    plan = OmniSelectionPlan(
        intent.project_id, intent.expected_project_revision, intent.clip_id,
        intent.source.asset_id, intent.source.digest,
        intent.source.source_in_us, intent.source.source_out_us,
        fact.mime_type, fact.byte_length, fact.width, fact.height,
        profile.profile_id, profile.capability_revision,
    )
    return intent, profile, plan


def prepare_fixture_selection(raw, profile, resolve_context):
    """Revalidate source identity/ownership/revision; never open or upload it."""
    return _selection(raw, profile, resolve_context)[2]


def compile_fixture_request(raw, profile, resolve_context, selection, *, input_fixture_id):
    """Recheck the exact selection and preserve every reviewed instruction."""
    intent, profile, expected = _selection(raw, profile, resolve_context)
    if type(selection) is not OmniSelectionPlan or selection != expected:
        raise AIContractError("invalid_input", "source")
    identifier(input_fixture_id, "input_fixture_id", r"fixture_[A-Za-z0-9_-]{1,128}")
    reviewed = compile_review(intent, profile)
    return OmniFixtureRequest(
        OMNI_MODEL_ID, "edit", input_fixture_id, reviewed.final_instruction,
    )


def normalize_fixture_response(raw, *, expected_interaction_id, max_bytes=OMNI_MAX_BYTES):
    """Strict synthetic response check; no retry, polling or native admission."""
    fields = {
        "status", "interaction_id", "output_file_id", "mime_type",
        "byte_length", "reason_code",
    }
    integer(max_bytes, "max_bytes", 1, OMNI_MAX_BYTES)
    identifier(expected_interaction_id, "interaction_id", r"fixture_[A-Za-z0-9_-]{1,128}")
    if type(raw) is not dict or set(raw) != fields:
        raise AIContractError("invalid_input", "provider_response")
    status = raw["status"]
    if type(status) is not str or status not in {"queued", "in_progress", "completed", "failed"}:
        raise AIContractError("invalid_input", "provider_response.status")
    identifier(raw["interaction_id"], "provider_response.interaction_id",
               r"fixture_[A-Za-z0-9_-]{1,128}")
    if raw["interaction_id"] != expected_interaction_id:
        raise AIContractError("invalid_input", "provider_response.interaction_id")
    if status in {"queued", "in_progress", "failed"}:
        if any(raw[key] is not None for key in ("output_file_id", "mime_type", "byte_length")):
            raise AIContractError("invalid_input", "provider_response")
        if status == "failed":
            reason = raw["reason_code"]
            if type(reason) is not str or reason not in {
                "account_unavailable", "rate_limited", "remote_failed",
                "submission_unknown", "invalid_result",
            }:
                raise AIContractError("invalid_input", "provider_response.reason_code")
        elif raw["reason_code"] is not None:
            raise AIContractError("invalid_input", "provider_response.reason_code")
    else:
        identifier(raw["output_file_id"], "provider_response.output_file_id",
                   r"fixture_[A-Za-z0-9_-]{1,128}")
        if type(raw["mime_type"]) is not str or raw["mime_type"] not in {"video/mp4", "video/webm"}:
            raise AIContractError("invalid_input", "provider_response.mime_type")
        integer(raw["byte_length"], "provider_response.byte_length", 1, max_bytes)
        if raw["reason_code"] is not None:
            raise AIContractError("invalid_input", "provider_response.reason_code")
    return OmniFixtureReceipt(**raw)
