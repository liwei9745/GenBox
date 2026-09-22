"""Server-only UA-2 understanding credential boundary.

Design reference: ``docs/VIDEO-WORKBENCH-UA2-CREDENTIAL-AND-COST-GATE-PROPOSAL.md``
section 1.  This module never reads the environment or a file at import time,
is not wired into any registry or default configuration, and exposes the
plaintext through exactly one accessor used to build the request header.
"""

from __future__ import annotations

import os
from pathlib import Path
import stat
import string
import threading


# One fixed name.  Nothing accepts a caller-supplied variable name.
ENV_NAME = "GENBOX_UA2_UNDERSTANDING_KEY"
MAX_SECRET_BYTES = 4096
_ALLOWED = frozenset(string.ascii_letters + string.digits + "-_")
_MASK = frozenset("*.")


class CredentialError(RuntimeError):
    """Bounded public error; never contains the credential value."""


class CredentialUnavailable(CredentialError):
    """No server-side credential is configured; understanding stays unavailable."""


class CredentialHandle:
    """Opaque reference to one attempt's secret.

    The value is reachable only through :meth:`header_value`, which the header
    construction path calls.  ``repr``/``str`` are fixed and the object refuses
    serialization so it cannot be persisted or copied into records.
    """

    __slots__ = ("_origin", "_secret")

    def __init__(self, origin: str, secret: str):
        self._origin = origin
        self._secret = secret

    @property
    def origin(self) -> str:
        return self._origin

    def header_value(self) -> str:
        return self._secret

    def __repr__(self) -> str:
        return f"CredentialHandle(origin={self._origin!r}, value=<redacted>)"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("credential handles are not serializable")


def _validate(secret: object, origin: str) -> CredentialHandle:
    if not isinstance(secret, str):
        raise CredentialError("凭据值无效。")
    if not secret or secret != secret.strip():
        raise CredentialError("凭据值无效。")
    if len(secret.encode("utf-8")) > MAX_SECRET_BYTES:
        raise CredentialError("凭据值超出长度限制。")
    if any(character not in _ALLOWED for character in secret):
        raise CredentialError("凭据值包含不允许的字符。")
    if _MASK & set(secret):
        raise CredentialError("凭据值为掩码占位符，不是真实凭据。")
    return CredentialHandle(origin, secret)


class ServerCredentialLoader:
    """Single-use reader for exactly one fixed server-side source.

    Construct one loader per authorized attempt.  A second :meth:`load` on the
    same instance is rejected, so a retry or a second submission cannot reuse
    the same read; nothing is cached across attempts.
    """

    def __init__(
        self,
        *,
        source: str = "env",
        env_name: str = ENV_NAME,
        environ=None,
        path: object = None,
    ):
        if source not in {"env", "file"}:
            raise CredentialError("凭据来源无效。")
        if source == "env" and path is not None:
            raise CredentialError("env 与文件来源不能同时使用。")
        if source == "file" and path is None:
            raise CredentialError("文件来源缺少路径。")
        if source == "env" and env_name != ENV_NAME:
            raise CredentialError("只允许固定的服务端变量名。")
        self._source = source
        self._env_name = env_name
        self._environ = environ
        self._path = Path(path) if path is not None else None
        self._lock = threading.Lock()
        self._used = False

    def load(self) -> CredentialHandle:
        with self._lock:
            if self._used:
                raise CredentialError("凭据读取许可已使用；禁止重放。")
            self._used = True
        if self._source == "env":
            return self._from_environment()
        return self._from_file()

    def _from_environment(self) -> CredentialHandle:
        environ = os.environ if self._environ is None else self._environ
        raw = environ.get(self._env_name)
        if raw is None or not str(raw).strip():
            raise CredentialUnavailable("服务端理解凭据未配置；理解能力不可用。")
        return _validate(str(raw).strip(), f"env:{self._env_name}")

    def _from_file(self) -> CredentialHandle:
        path = self._path
        if path is None or not path.is_absolute():
            raise CredentialError("凭据文件必须是绝对路径。")
        try:
            info = os.stat(path, follow_symlinks=False)
        except OSError:
            raise CredentialUnavailable("服务端理解凭据未配置；理解能力不可用。") from None
        if not stat.S_ISREG(info.st_mode) or (
            getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
        ):
            raise CredentialError("凭据文件类型不允许。")
        try:
            with open(path, "rb") as handle:
                raw = handle.read(MAX_SECRET_BYTES + 1)
        except OSError:
            raise CredentialError("凭据文件不可读。") from None
        if len(raw) > MAX_SECRET_BYTES:
            raise CredentialError("凭据值超出长度限制。")
        try:
            text = raw.decode("utf-8").rstrip("\r\n")
        except UnicodeError:
            raise CredentialError("凭据文件编码无效。") from None
        return _validate(text, "file")


def transport_for_handle(handle, *, client_factory=None):
    """Build one transport from a handle; the only place plaintext is used."""
    from .understanding_transport import ControlledUnderstandingHTTPTransport

    if type(handle) is not CredentialHandle:
        raise CredentialError("凭据句柄无效。")
    if client_factory is None:
        return ControlledUnderstandingHTTPTransport(handle.header_value())
    return ControlledUnderstandingHTTPTransport(
        handle.header_value(), client_factory=client_factory,
    )
