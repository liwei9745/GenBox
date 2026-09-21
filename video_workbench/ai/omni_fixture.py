"""Offline Files/Interactions lifecycle fixtures for the Omni qualification packet.

This module is deliberately not a provider adapter.  Its envelopes are local
test vocabulary derived from the reviewed lifecycle states; they are not
Google request/response DTOs.  No network, credentials, paths, URLs or media
uploads are used here.
"""

from dataclasses import dataclass

from .contracts import AIContractError
from .omni_wire import parse_inline_response
from .runner import FixtureCallbacks, FixtureReceipt


_FILE_STATES = {"PROCESSING", "ACTIVE", "FAILED"}
_INTERACTION_STATES = {"in_progress", "completed", "failed"}
_REASONS = {
    "account_unavailable", "rate_limited", "remote_failed",
    "submission_unknown", "invalid_result",
}


@dataclass(frozen=True)
class OmniFixtureFileHandle:
    """Opaque local handle; it is not a Files API name or URI."""

    token: str


def _reject(field):
    raise AIContractError("invalid_input", field)


def normalize_file_event(raw):
    """Validate one local upload-processing state without exposing details."""
    if type(raw) is not dict or set(raw) != {"state", "reason_code"}:
        _reject("file_status")
    state, reason = raw["state"], raw["reason_code"]
    if type(state) is not str or state not in _FILE_STATES:
        _reject("file_status")
    if state == "FAILED":
        if type(reason) is not str or reason not in _REASONS:
            _reject("file_status")
    elif reason is not None:
        _reject("file_status")
    return state, reason


def normalize_interaction_event(raw, *, expected_interaction_id):
    """Validate one local interaction status event.

    ``payload`` is an already-bounded inline REST fixture body.  It is parsed
    only by ``download`` and is never treated as an authorized candidate.
    """
    if type(raw) is not dict or set(raw) != {
        "status", "interaction_id", "payload", "reason_code",
    }:
        _reject("interaction_status")
    status, interaction_id = raw["status"], raw["interaction_id"]
    if type(status) is not str or status not in _INTERACTION_STATES:
        _reject("interaction_status")
    if type(interaction_id) is not str or interaction_id != expected_interaction_id:
        _reject("interaction_status")
    payload, reason = raw["payload"], raw["reason_code"]
    if status == "completed":
        if type(payload) is not bytes or not payload or reason is not None:
            _reject("interaction_status")
    elif payload is not None:
        _reject("interaction_status")
    if status == "failed":
        if type(reason) is not str or reason not in _REASONS:
            _reject("interaction_status")
    elif reason is not None:
        _reject("interaction_status")
    return status, payload, reason


class OmniOfflineCallbacks:
    """Explicitly injected callbacks for the existing ``AIRunner``.

    A session is single-use and records call counts so tests can prove that a
    timeout or uncertainty never causes a second paid submission.
    """

    def __init__(
        self,
        *,
        file_events,
        interaction_id,
        submit_status="accepted",
        poll_events=(),
        inline_limit=None,
    ):
        if type(file_events) is not tuple or not file_events:
            raise ValueError("file_events must be a non-empty tuple")
        if type(interaction_id) is not str or not interaction_id:
            raise ValueError("interaction_id required")
        if submit_status not in {"accepted", "rejected", "unknown"}:
            raise ValueError("invalid submit status")
        if type(poll_events) is not tuple:
            raise ValueError("poll_events must be a tuple")
        self.file_events = file_events
        self.interaction_id = interaction_id
        self.submit_status = submit_status
        self.poll_events = poll_events
        self.inline_limit = inline_limit
        self.upload_calls = 0
        self.submit_calls = 0
        self.poll_calls = 0
        self.download_calls = 0
        self._uploaded = None
        self._poll_index = 0
        self._submitted = False

    def upload(self, _context):
        self.upload_calls += 1
        if self._uploaded is not None:
            raise RuntimeError("fixture upload replay")
        for raw in self.file_events:
            state, reason = normalize_file_event(raw)
            if state == "PROCESSING":
                continue
            if state == "FAILED":
                raise RuntimeError(reason)
            self._uploaded = OmniFixtureFileHandle("fixture_file")
            return self._uploaded
        raise RuntimeError("upload incomplete")

    def submit(self, _context, uploaded):
        self.submit_calls += 1
        if self._submitted or (
            type(uploaded) is not OmniFixtureFileHandle
            and uploaded is not None
        ):
            raise RuntimeError("fixture submission replay")
        self._submitted = True
        if self.submit_status == "unknown":
            raise RuntimeError("submission outcome unknown")
        if self.submit_status == "rejected":
            return FixtureReceipt("rejected", reason_code="unsupported_capability")
        return FixtureReceipt(
            "pending", handle=OmniFixtureFileHandle("fixture_interaction"),
        )

    def poll(self, _context, handle):
        self.poll_calls += 1
        if type(handle) is not OmniFixtureFileHandle or (
            handle.token != "fixture_interaction"
        ):
            raise RuntimeError("unknown interaction handle")
        if self._poll_index >= len(self.poll_events):
            raise RuntimeError("poll exhausted")
        raw = self.poll_events[self._poll_index]
        self._poll_index += 1
        status, payload, reason = normalize_interaction_event(
            raw, expected_interaction_id=self.interaction_id,
        )
        if status == "in_progress":
            return FixtureReceipt(
                "pending", handle=OmniFixtureFileHandle("fixture_interaction"),
            )
        if status == "failed":
            return FixtureReceipt("rejected", reason_code=reason)
        return FixtureReceipt("complete", result=payload)

    def download(self, _context, payload):
        self.download_calls += 1
        result = parse_inline_response(
            payload,
            expected_interaction_id=self.interaction_id,
            **({"max_video_bytes": self.inline_limit} if self.inline_limit is not None else {}),
        )
        return result.data

    def callbacks(self):
        return FixtureCallbacks(
            submit=self.submit,
            upload=self.upload,
            poll=self.poll,
            download=self.download,
        )
