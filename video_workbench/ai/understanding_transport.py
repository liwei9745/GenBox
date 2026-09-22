"""Server-owned UA-2 understanding HTTP transport.

This module is intentionally separate from UA-1's offline protocol.  It does
not register a provider, read credentials by default, or expose a browser
route.  The callable's ``submit(request_bytes)`` shape matches the existing
``ControlledUnderstanding`` client factory contract.
"""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager

import httpx

from .understanding import ENDPOINT, MAX_REQUEST, MAX_RESPONSE


class UnderstandingTransportError(RuntimeError):
    """Bounded public transport error; never contains provider details."""


class UnderstandingUnknownError(UnderstandingTransportError):
    """The provider may have received the request; never retry automatically."""


class _PrivateHTTPLogFilter(logging.Filter):
    """Suppress HTTP URLs/headers on the submitting thread only."""

    def __init__(self):
        super().__init__()
        self.thread_id = threading.get_ident()

    def filter(self, record):
        return record.thread != self.thread_id


class ControlledUnderstandingHTTPTransport:
    """One bounded POST; no retries, redirects, polling or provider output."""

    def __init__(self, api_key: str, *, client_factory=httpx.Client):
        if not isinstance(api_key, str) or not api_key.strip():
            raise UnderstandingTransportError("服务端理解 Provider 未配置。")
        self._api_key = api_key
        self._client_factory = client_factory
        self._lock = threading.Lock()
        self.submit_calls = 0

    @contextmanager
    def _client(self, **kwargs):
        client = self._client_factory(**kwargs)
        names = {"httpx", "httpcore"} | {
            name for name in tuple(logging.root.manager.loggerDict)
            if name.startswith(("httpx.", "httpcore."))
        }
        guard = _PrivateHTTPLogFilter()
        for logger in [logging.getLogger(name) for name in names]:
            logger.addFilter(guard)
        try:
            with client:
                yield client
        finally:
            for logger in [logging.getLogger(name) for name in names]:
                logger.removeFilter(guard)

    def submit(self, request_bytes: bytes) -> tuple[int, bytes]:
        """Bounded single POST; unknown I/O failures never imply success."""
        if not isinstance(request_bytes, bytes) or not request_bytes or (
            len(request_bytes) > MAX_REQUEST
        ):
            raise UnderstandingTransportError("理解请求大小无效。")
        with self._lock:
            if self.submit_calls:
                raise UnderstandingTransportError("理解提交许可已使用。")
            self.submit_calls += 1
        try:
            with self._client(
                timeout=httpx.Timeout(60, connect=15),
                follow_redirects=False,
                trust_env=False,
            ) as client:
                with client.stream(
                    "POST",
                    ENDPOINT,
                    headers={"x-goog-api-key": self._api_key,
                             "content-type": "application/json"},
                    content=request_bytes,
                ) as response:
                    data = bytearray()
                    for chunk in response.iter_bytes(chunk_size=64 * 1024):
                        data.extend(chunk)
                        if len(data) > MAX_RESPONSE:
                            raise UnderstandingUnknownError(
                                "理解响应超过本地限制；不重试。",
                            )
                    return response.status_code, bytes(data)
        except (UnderstandingTransportError, httpx.HTTPError, OSError):
            raise UnderstandingUnknownError("理解提交状态未知；未自动重试。") from None
