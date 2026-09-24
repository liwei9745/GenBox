"""Offline synthetic protocol adapters for the WSP-7 capability catalogue.

This is deliberately not a provider client.  It gives tests one small,
provider-shaped state machine for Qwen and Doubao without URLs, credentials,
network calls, polling threads, retries, or production registration.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib

from . import records
from .contracts import AIContractError
from .understanding import MAX_RESPONSE, parse_suggestion


MAX_VIDEO_BYTES = 8 * 1024 * 1024
MAX_VIDEO_SECONDS = 10
SUPPORTED_PROVIDERS = {
    "qwen": {"modes": {"native_video_file", "frame_sequence"}},
    "doubao": {"modes": {"file_id", "video_url"}},
}
TERMINAL_STATES = {"completed", "failed", "truncated", "unknown"}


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
) -> dict:
    """Build a redacted, deterministic test envelope for one selected model.

    ``media`` is hashed and never embedded.  ``remote_state`` is required only
    for Doubao's ACTIVE-gated file/url simulation; it is not a real remote
    handle or URL.
    """
    if provider_id not in SUPPORTED_PROVIDERS:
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
        "protocol": "wsp7.synthetic.video_understand.v1",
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
