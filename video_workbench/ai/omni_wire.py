"""Bounded offline parser for the documented Omni REST inline-result subset.

No network or native media admission. Decoded bytes remain unqualified until
the existing candidate pipeline checks ownership, full decode and output policy.
"""

import base64
import binascii
from dataclasses import dataclass
import json

from .contracts import AIContractError
from .validation import identifier, integer


MAX_INLINE_VIDEO_BYTES = 4 * 1024 * 1024  # Local qualification budget.
JSON_OVERHEAD_BYTES = 64 * 1024


@dataclass(frozen=True, repr=False)
class OmniInlinePayload:
    interaction_id: str
    mime_type: str
    data: bytes


def _reject():
    raise AIContractError("invalid_input", "provider_response") from None


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            _reject()
        value[key] = item
    return value


def _constant(_value):
    _reject()


def parse_inline_response(payload, *, expected_interaction_id,
                          max_video_bytes=MAX_INLINE_VIDEO_BYTES,
                          accepted_models=("gemini-omni-1.1-flash",)):
    """Parse only the pinned completed/inline/MP4 shape; never fetch a URI."""
    integer(max_video_bytes, "max_video_bytes", 1, MAX_INLINE_VIDEO_BYTES)
    identifier(expected_interaction_id, "interaction_id", r"[A-Za-z0-9_-]{1,256}")
    max_encoded = 4 * ((max_video_bytes + 2) // 3)
    if type(payload) is not bytes or len(payload) > max_encoded + JSON_OVERHEAD_BYTES:
        _reject()
    try:
        raw = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object,
                         parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError):
        _reject()
    if type(raw) is not dict or set(raw) != {"id", "status", "model", "object", "steps"}:
        _reject()
    if (
        raw["id"] != expected_interaction_id
        or raw["status"] != "completed"
        or raw["model"] not in accepted_models
        or raw["object"] != "interaction"
    ):
        _reject()
    steps = raw["steps"]
    if type(steps) is not list or not 1 <= len(steps) <= 64:
        _reject()
    video = None
    for step in steps:
        if type(step) is not dict or set(step) != {"type", "content"}:
            _reject()
        kind = step["type"]
        if type(kind) is not str or kind not in {"user_input", "thought", "model_output"}:
            _reject()
        content = step["content"]
        if type(content) is not list or not 1 <= len(content) <= 32:
            _reject()
        if kind != "model_output":
            continue  # Never return input echoes or model thoughts.
        for part in content:
            if type(part) is not dict or set(part) != {"type", "mime_type", "data"}:
                _reject()
            if part["type"] != "video" or part["mime_type"] != "video/mp4" or video is not None:
                _reject()
            encoded = part["data"]
            if type(encoded) is not str or not 0 < len(encoded) <= max_encoded:
                _reject()
            try:
                video = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error):
                _reject()
            if not video or len(video) > max_video_bytes:
                _reject()
    if video is None:
        _reject()
    return OmniInlinePayload(expected_interaction_id, "video/mp4", video)
