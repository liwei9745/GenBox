"""UA-2 bounded transport tests; synthetic bytes only, no real request."""

import logging
import socket

import httpx
import pytest

from video_workbench.ai import records as r, understanding as u
from video_workbench.ai.runner import AIRunner
from video_workbench.ai.understanding import MAX_REQUEST, MAX_RESPONSE
from video_workbench.ai.understanding_transport import (
    ControlledUnderstandingHTTPTransport,
    UnderstandingTransportError,
    UnderstandingUnknownError,
)
from test_video_workbench_ai_understanding_rest import synthetic_envelope
from test_video_workbench_ai_lifecycle import OWNER, rig, make_plan, plan_ref
from test_video_workbench_ai_controlled_analysis import configure


def transport(**kwargs):
    kwargs.setdefault("api_key", "synthetic-server-side-key")
    return ControlledUnderstandingHTTPTransport(**kwargs)


class _FakeResponse:
    def __init__(self, *, status_code=200, chunks=(b"{}",), error=None):
        self.status_code = status_code
        self._chunks = chunks
        self._error = error

    def iter_bytes(self, chunk_size):
        for chunk in self._chunks:
            yield chunk
        if self._error is not None:
            raise self._error


class _FakeClient:
    def __init__(self, response):
        self._response = response

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def stream(self, method, url, headers=None, content=None):
        self.method, self.url = method, url
        self.headers, self.content = headers, content
        return _Context(self._response)


class _Context:
    def __init__(self, response):
        self._response = response

    def __enter__(self):
        return self._response

    def __exit__(self, *_):
        return False


def test_success_returns_status_and_bounded_response():
    envelope = r.canonical(synthetic_envelope())
    client = _FakeClient(_FakeResponse(chunks=(envelope[:16], envelope[16:])))
    result = transport(client_factory=lambda **_: client).submit(b"{}")
    assert result == (200, envelope)
    assert client.headers["x-goog-api-key"] == "synthetic-server-side-key"
    assert client.headers["content-type"] == "application/json"


def _oversize():
    return b"x" * (MAX_REQUEST + 1)


@pytest.mark.parametrize(
    "request_bytes", [None, b"", pytest.param(_oversize(), id="over-limit")],
)
def test_oversize_or_invalid_request_is_rejected_locally(request_bytes):
    with pytest.raises(UnderstandingTransportError, match="请求大小无效"):
        transport().submit(request_bytes)


@pytest.mark.parametrize("exc", [httpx.ConnectError("boom"), OSError("io")])
def test_network_failure_is_unknown_without_retry(exc):
    with pytest.raises(UnderstandingUnknownError, match="状态未知"):
        transport(client_factory=lambda **_: _BoomClient(exc)).submit(b"{}")


class _BoomClient:
    def __init__(self, exc):
        self._exc = exc

    def __enter__(self):
        raise self._exc

    def __exit__(self, *_):
        return False


def test_oversize_response_fails_unknown():
    client = _FakeClient(_FakeResponse(chunks=(b"x" * (MAX_RESPONSE + 1),)))
    with pytest.raises(UnderstandingUnknownError, match="状态未知"):
        transport(client_factory=lambda **_: client).submit(b"{}")


def test_midstream_error_fails_unknown():
    client = _FakeClient(_FakeResponse(chunks=(b"partial",), error=httpx.ReadError("boom")))
    with pytest.raises(UnderstandingUnknownError, match="状态未知"):
        transport(client_factory=lambda **_: client).submit(b"{}")


def test_non_200_status_is_returned_for_parser_to_reject():
    client = _FakeClient(_FakeResponse(status_code=429, chunks=(b"{}",)))
    status, _ = transport(client_factory=lambda **_: client).submit(b"{}")
    assert status == 429


def test_key_never_appears_in_error_or_log(monkeypatch):
    key = "synthetic-server-side-secret"
    seen = []
    handler = logging.Handler()
    handler.emit = lambda record: seen.append(record.getMessage())
    logging.getLogger("httpx").addHandler(handler)
    try:
        with pytest.raises(UnderstandingUnknownError) as info:
            transport(api_key=key, client_factory=lambda **_: _BoomClient(OSError("io"))).submit(b"{}")
    finally:
        logging.getLogger("httpx").removeHandler(handler)
    assert key not in str(info.value)
    assert key not in repr(info.value)
    assert all(key not in line for line in seen)


def test_external_egress_denied_but_loopback_allowed(monkeypatch):
    connect = socket.socket.connect

    def local_only(sock, address):
        if not isinstance(address, tuple) or address[0] not in {"127.0.0.1", "::1"}:
            raise AssertionError("UA-2 transport test forbids external network")
        return connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", local_only)
    transport()  # construction does not open sockets; requests would be denied


def test_controlled_lifecycle_with_fake_http_transport(rig, monkeypatch):
    flow = configure(rig, monkeypatch, level="documented")
    plan = make_plan(rig)
    consent = flow.grant_consent(OWNER, plan_ref(plan), ["upload", "submit"])
    task = flow.submit(OWNER, consent["consent_id"])
    authority = u.AnalysisAuthority(flow, OWNER)
    permit = authority.issue(task["task_id"])
    envelope = r.canonical(synthetic_envelope())
    http = ControlledUnderstandingHTTPTransport(
        "synthetic-server-side-key",
        client_factory=lambda **_: _FakeClient(_FakeResponse(chunks=(envelope,))),
    )
    adapter = u.ControlledUnderstanding(
        authority, permit, client_factory=lambda: http.submit,
    )
    result = AIRunner(flow, adapter.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "completed"
    assert http.submit_calls == 1
