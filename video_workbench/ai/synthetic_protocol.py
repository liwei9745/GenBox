"""Offline synthetic protocol adapters for the WSP-7 capability catalogue.

This is deliberately not a provider client.  It gives tests one small,
provider-shaped state machine for Qwen and Doubao without URLs, credentials,
network calls, polling threads, retries, or production registration.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import time

from . import records
from .contracts import AIContractError
from .understanding import MAX_RESPONSE, parse_suggestion


MAX_VIDEO_BYTES = 8 * 1024 * 1024
MAX_VIDEO_SECONDS = 10
SUPPORTED_PROVIDERS = {
    "qwen": {"modes": {"native_video_file", "video_url", "frame_sequence"}},
    "doubao": {"modes": {"file_id", "video_url"}},
    "minimax": {"modes": {"prompt_context", "video_url", "frame_sequence"}},
}
TERMINAL_STATES = {"completed", "failed", "truncated", "unknown"}
GENERATION_STATES = {"queued", "running", "cancelled", "succeeded", "failed", "unknown"}

# WSP-10: states accepted by the offline result-routing projection.  The set is
# intentionally wider than the synthetic protocol because real tasks can also
# report upload/submission unknown or interrupted.
ROUTABLE_STATES = frozenset({
    "queued", "running", "uploading", "submitted", "submitting", "polling",
    "downloading", "completed", "succeeded", "failed", "cancelled", "truncated",
    "unknown", "expired", "submission_unknown", "upload_unknown", "interrupted",
})
# These states can never be treated as a successful result, regardless of the
# selected capability or of any payload the caller claims to carry.
NON_SUCCESS_STATES = frozenset({
    "failed", "cancelled", "truncated", "unknown", "expired",
    "submission_unknown", "upload_unknown", "interrupted",
})
RESULT_ROUTING_SCHEMA = "wsp10.result_routing.v1"


def _non_success_reason(state: str) -> str:
    if state == "expired":
        return "expired_not_success"
    if state == "submission_unknown":
        return "submission_unknown_not_success"
    if state == "unknown":
        return "unknown_not_success"
    return "non_success_state"


def route_capability_result(
    decision: dict,
    *,
    state: str,
    has_suggestion: bool = False,
    has_video_url: bool = False,
    expired: bool = False,
    decision_id: str | None = None,
) -> dict:
    """Route one offline outcome to its frozen private lane.

    The function is a pure projection: it never accepts a candidate, replaces a
    source, modifies the original project, retries or falls back.  ``unknown``,
    ``expired`` and ``submission_unknown`` are always reported as non-success.
    """
    if type(decision) is not dict or "decision_id" not in decision:
        raise AIContractError("invalid_input", "decision")
    if state not in ROUTABLE_STATES:
        _reject("state")
    lane = decision["result_lane"]
    base = {
        "schema": RESULT_ROUTING_SCHEMA,
        "provider_id": decision["provider_id"],
        "model_id": decision["model_id"],
        "capability": decision["capability"],
        "decision_id": decision["decision_id"],
        "lane": lane,
        "reuse_api": decision["reuse_api"],
        "state": state,
        "requires_explicit_review": True,
        "automatic_accept": False,
        "automatic_retry": False,
        "automatic_fallback": False,
        "automatic_model_switch": False,
        "replaces_source": False,
        "modifies_original_project": False,
    }
    if decision_id is not None and decision_id != decision["decision_id"]:
        return {**base, "success": False, "disposition": None, "reason": "stale_decision"}
    if lane == "blocked_unverified":
        return {**base, "success": False, "disposition": None,
                "reason": "capability_blocked_unverified"}
    if state in NON_SUCCESS_STATES:
        return {**base, "success": False, "disposition": None,
                "reason": _non_success_reason(state)}
    if lane == "private_understanding_suggestion":
        success = state == "completed" and has_suggestion
        return {
            **base, "success": success,
            "disposition": "private" if success else None,
            "reason": None if success else (
                "missing_suggestion" if state == "completed" else "non_success_state"
            ),
        }
    if lane == "private_candidate":
        success = state == "succeeded" and has_video_url and not expired
        return {
            **base, "success": success,
            "disposition": "private" if success else None,
            "reason": None if success else (
                "expired_url" if expired else
                "missing_video_url" if state == "succeeded" else "non_success_state"
            ),
        }
    return {**base, "success": False, "disposition": None, "reason": "unknown_lane"}



def _reject(field: str):
    raise AIContractError("invalid_input", field)


def _digest(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def validate_video_boundary(
    media: bytes,
    *,
    mime_type: str = "video/mp4",
    codec: str = "h264",
    audio: str = "silent",
    duration_seconds: int | float = 0,
    source_interval: str = "full_source_only",
    preserve_source: bool = True,
) -> dict:
    """Validate GenBox's shared offline input boundary.

    The checks are product constraints, not vendor maximums.  No conversion,
    clipping, mixing, or audio expansion is performed here.
    """
    if type(media) is not bytes or not media or len(media) > MAX_VIDEO_BYTES:
        _reject("video_bytes")
    if mime_type != "video/mp4" or codec.lower() != "h264":
        _reject("video_format")
    if audio != "silent" or source_interval != "full_source_only":
        _reject("video_audio_or_interval")
    if type(duration_seconds) not in (int, float) or not 0 < duration_seconds <= MAX_VIDEO_SECONDS:
        _reject("video_duration")
    if preserve_source is not True:
        _reject("preserve_source")
    return {
        "digest": _digest(media),
        "byte_length": len(media),
        "mime_type": mime_type,
        "codec": codec.lower(),
        "audio": audio,
        "duration_seconds": duration_seconds,
        "source_interval": source_interval,
        "preserve_source": True,
    }


def _canonical_payload(value: dict) -> bytes:
    try:
        raw = records.canonical(value, limit=MAX_RESPONSE)
    except Exception:
        _reject("synthetic_payload")
    return raw


def build_synthetic_request(
    provider_id: str,
    model_id: str,
    *,
    media: bytes,
    prompt: str,
    input_mode: str,
    duration_seconds: int | float = 1,
    remote_state: str | None = None,
    capability: str = "understanding",
) -> dict:
    """Build a redacted, deterministic test envelope for one selected model.

    ``media`` is hashed and never embedded.  ``remote_state`` is required only
    for Doubao's ACTIVE-gated file/url simulation; it is not a real remote
    handle or URL.
    """
    if provider_id not in SUPPORTED_PROVIDERS or capability != "understanding":
        _reject("provider_id")
    if type(model_id) is not str or not model_id.strip():
        _reject("model_id")
    if input_mode not in SUPPORTED_PROVIDERS[provider_id]["modes"]:
        _reject("input_mode")
    if type(prompt) is not str or not prompt.strip() or len(prompt) > 8000:
        _reject("prompt")
    boundary = validate_video_boundary(media, duration_seconds=duration_seconds)
    if provider_id == "doubao" and input_mode in {"file_id", "video_url"}:
        if remote_state != "ACTIVE":
            _reject("remote_state")
    return {
        "protocol": "wsp8.synthetic.video_understand.v1",
        "capability": capability,
        "provider_id": provider_id,
        "model_id": model_id,
        "input_mode": input_mode,
        "media": boundary,
        "prompt": prompt,
        "remote_state": "ACTIVE" if provider_id == "doubao" else None,
        "network": "disabled",
        "retry": False,
        "fallback": False,
        "model_switch": False,
    }


def build_generation_request(
    provider_id: str,
    model_id: str,
    *,
    prompt: str,
    media: bytes | None = None,
    input_mode: str = "text_prompt",
    duration_seconds: int | float = 1,
) -> dict:
    """Build a redacted local generation envelope; no URL or media is sent."""
    allowed = {
        ("seedance", "seedance-video-generation-candidate"),
        ("minimax", "minimax-h3-video-generation-candidate"),
    }
    if (provider_id, model_id) not in allowed:
        _reject("generation_capability")
    if type(prompt) is not str or not prompt.strip() or len(prompt) > 8000:
        _reject("prompt")
    if input_mode not in {"text_prompt", "video_url"}:
        _reject("input_mode")
    boundary = None
    if media is not None:
        boundary = validate_video_boundary(media, duration_seconds=duration_seconds)
    return {
        "protocol": "wsp8.synthetic.video_generate.v1",
        "capability": "generation",
        "provider_id": provider_id,
        "model_id": model_id,
        "input_mode": input_mode,
        "prompt": prompt,
        "media": boundary,
        "audio": "silent_only",
        "network": "disabled",
        "retry": False,
        "fallback": False,
        "model_switch": False,
    }


def normalize_synthetic_event(event: dict, *, expected_request_digest: str) -> dict:
    """Validate one local event and discard opaque provider metadata."""
    if type(event) is not dict or set(event) != {"state", "request_digest", "payload", "reason_code"}:
        _reject("synthetic_event")
    state = event["state"]
    if state not in {"completed", "failed", "truncated", "unknown"}:
        _reject("synthetic_state")
    if event["request_digest"] != expected_request_digest:
        _reject("synthetic_request_digest")
    payload, reason = event["payload"], event["reason_code"]
    if state == "completed":
        if type(payload) is not bytes or not payload or reason is not None:
            _reject("synthetic_event")
        if len(payload) > MAX_RESPONSE:
            _reject("synthetic_response")
    else:
        if payload is not None or type(reason) is not str or not reason:
            _reject("synthetic_event")
    return {"state": state, "payload": payload, "reason_code": reason}


@dataclass
class SyntheticProtocolSession:
    """Single-use local state machine; counters make replay visible in tests."""

    provider_id: str
    model_id: str
    request: dict
    submitted: bool = False
    submit_calls: int = 0
    poll_calls: int = 0

    @property
    def request_digest(self) -> str:
        return records.digest(self.request)

    def submit(self) -> dict:
        self.submit_calls += 1
        if self.submitted:
            raise AIContractError("stale_profile", "synthetic_submission_replay")
        self.submitted = True
        return {
            "state": "submitted",
            "request_digest": self.request_digest,
            "automatic_fallback": False,
            "automatic_retry": False,
        }

    def apply(self, event: dict, *, preset_id: str = "free_edit") -> dict:
        self.poll_calls += 1
        normalized = normalize_synthetic_event(
            event, expected_request_digest=self.request_digest,
        )
        if normalized["state"] != "completed":
            return {
                "state": normalized["state"],
                "reason_code": normalized["reason_code"],
                "automatic_retry": False,
                "automatic_fallback": False,
            }
        suggestion = parse_suggestion(normalized["payload"], preset_id)
        return {
            "state": "completed",
            "suggestion": suggestion,
            "automatic_retry": False,
            "automatic_fallback": False,
        }


def synthetic_event(*, state: str, request_digest: str, suggestion: dict | None = None,
                    reason_code: str | None = None) -> dict:
    """Convenience constructor used by isolated tests; still validates on apply."""
    payload = None
    if state == "completed":
        if suggestion is None:
            _reject("suggestion")
        payload = _canonical_payload(suggestion)
    return {
        "state": state,
        "request_digest": request_digest,
        "payload": payload,
        "reason_code": reason_code,
    }


def normalize_generation_event(event: dict, *, expected_request_digest: str) -> dict:
    """Validate a local async generation event and never dereference its URL."""
    required = {"state", "request_digest", "video_url", "expires_at", "reason_code"}
    if type(event) is not dict or set(event) != required:
        _reject("generation_event")
    if event["request_digest"] != expected_request_digest:
        _reject("generation_request_digest")
    state = event["state"]
    if state not in GENERATION_STATES:
        _reject("generation_state")
    url, expires_at, reason = event["video_url"], event["expires_at"], event["reason_code"]
    if url is not None and (type(url) is not str or not url.startswith("https://synthetic.invalid/")):
        _reject("generation_video_url")
    if expires_at is not None and (type(expires_at) not in (int, float) or expires_at <= 0):
        _reject("generation_expiry")
    if state == "succeeded":
        if url is None or expires_at is None or reason is not None:
            _reject("generation_event")
    elif state in {"queued", "running"}:
        if url is not None or expires_at is not None or reason is not None:
            _reject("generation_event")
    elif state in {"cancelled", "failed", "unknown"}:
        if url is not None or expires_at is not None or type(reason) is not str or not reason:
            _reject("generation_event")
    return {"state": state, "video_url": url, "expires_at": expires_at, "reason_code": reason}


@dataclass
class SyntheticGenerationSession:
    """Single-submit async generation fixture with private result disposition."""

    provider_id: str
    model_id: str
    request: dict
    submitted: bool = False
    submit_calls: int = 0
    poll_calls: int = 0
    result: dict | None = None

    @property
    def request_digest(self) -> str:
        return records.digest(self.request)

    def submit(self) -> dict:
        self.submit_calls += 1
        if self.submitted:
            raise AIContractError("stale_profile", "synthetic_generation_replay")
        self.submitted = True
        return {"state": "queued", "request_digest": self.request_digest, "automatic_retry": False}

    def apply(self, event: dict, *, now: float | None = None) -> dict:
        self.poll_calls += 1
        normalized = normalize_generation_event(event, expected_request_digest=self.request_digest)
        now = time.time() if now is None else now
        if normalized["state"] != "succeeded":
            self.result = {"state": normalized["state"], "reason_code": normalized["reason_code"]}
            return {**self.result, "automatic_retry": False, "automatic_fallback": False}
        if now >= normalized["expires_at"]:
            self.result = {"state": "expired", "reason_code": "video_url_expired"}
            return {**self.result, "automatic_retry": False, "automatic_fallback": False}
        self.result = {
            "state": "succeeded", "video_url": normalized["video_url"],
            "expires_at": normalized["expires_at"], "disposition": "private_candidate",
        }
        return {**self.result, "automatic_retry": False, "automatic_fallback": False}

    def download(self, *, now: float | None = None, outcome: str = "ok") -> dict:
        now = time.time() if now is None else now
        if not self.result or self.result.get("state") != "succeeded":
            return {"state": "download_unavailable", "automatic_retry": False}
        if now >= self.result["expires_at"]:
            return {"state": "expired", "reason_code": "video_url_expired", "automatic_retry": False}
        if outcome != "ok":
            return {"state": "download_failed", "reason_code": "synthetic_download_failed", "automatic_retry": False}
        return {"state": "private_candidate_ready", "disposition": "private_candidate", "automatic_retry": False}


def generation_event(*, state: str, request_digest: str, video_url: str | None = None,
                     expires_at: float | None = None, reason_code: str | None = None) -> dict:
    return {
        "state": state,
        "request_digest": request_digest,
        "video_url": video_url,
        "expires_at": expires_at,
        "reason_code": reason_code,
    }
