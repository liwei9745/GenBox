"""Server-owned, single-use Google Omni W3-5 preparation boundary.

This module is intentionally separate from ``providers.google_video``.  It
does not register a provider, expose a browser route, or send a request by
default.  The only execution path is an explicitly armed, in-memory permit
created after a human approval and a bounded cost estimate.

The transport vocabulary is based on the reviewed Google Files/Interactions
documentation.  It is not part of the existing workbench DTO or provider
registry contract.  Output bytes are handed to the existing private candidate
pipeline only; adoption remains a separate user action.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
from typing import Callable, Mapping
from urllib.parse import urlsplit

import httpx

from . import records
from .contracts import AIContractError
from .cost_gate import BoundedBillingRiskApproval, CostNotAuthorized
from .omni_wire import MAX_INLINE_VIDEO_BYTES, parse_inline_response
from .runner import FixtureCallbacks, FixtureReceipt


GOOGLE_HOST = "generativelanguage.googleapis.com"
GOOGLE_BASE = f"https://{GOOGLE_HOST}/v1beta"
FILES_UPLOAD_ENDPOINT = f"https://{GOOGLE_HOST}/upload/v1beta/files"
INTERACTIONS_ENDPOINT = f"{GOOGLE_BASE}/interactions"
# Official Omni documentation currently names this model
# ``gemini-omni-1.1-flash``.  Readiness remains unavailable until the full
# Files/Interactions and output qualification gates are closed.
MODEL_ID = "gemini-omni-1.1-flash"
MAX_SELECTED_DURATION_US = 10_000_000
MAX_SOURCE_BYTES = 512 * 1024 * 1024
MAX_JSON_BYTES = 8 * 1024 * 1024
MAX_POLL_COUNT = 60
MAX_POLL_SECONDS = 600
COST_CAP_USD = Decimal("5.00")
_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
_FILE_NAME = re.compile(r"^files/([A-Za-z0-9_-]{1,256})$")
_MIME = {"video/mp4"}


class W35Error(RuntimeError):
    """Bounded public error; never contains provider text or credentials."""


class W35NotAuthorized(W35Error):
    pass


class W35Unknown(W35Error):
    """The provider may have received a request; never retry automatically."""


@dataclass(frozen=True)
class W35Preflight:
    model: str
    files_upload_endpoint: str
    interactions_endpoint: str
    source_mime_type: str
    source_byte_length: int
    source_duration_us: int
    selected_in_us: int
    selected_out_us: int
    selected_duration_us: int
    source_audio_streams: int
    source_width: int
    source_height: int
    response_resolution: str
    response_aspect_ratio: str
    response_delivery: str
    output_mime_types: tuple[str, ...]
    output_audio_policy: str
    cost_cap_usd: str
    real_request_approved: bool
    submission_permit_available: bool
    old_image_path_blocked: bool

    def as_public_dict(self) -> dict[str, object]:
        return {
            "model": self.model,
            "files_upload_endpoint": self.files_upload_endpoint,
            "interactions_endpoint": self.interactions_endpoint,
            "source_mime_type": self.source_mime_type,
            "source_byte_length": self.source_byte_length,
            "source_duration_us": self.source_duration_us,
            "selected_in_us": self.selected_in_us,
            "selected_out_us": self.selected_out_us,
            "selected_duration_us": self.selected_duration_us,
            "source_audio_streams": self.source_audio_streams,
            "source_width": self.source_width,
            "source_height": self.source_height,
            "response_resolution": self.response_resolution,
            "response_aspect_ratio": self.response_aspect_ratio,
            "response_delivery": self.response_delivery,
            "output_mime_types": list(self.output_mime_types),
            "output_audio_policy": self.output_audio_policy,
            "cost_cap_usd": self.cost_cap_usd,
            "real_request_approved": self.real_request_approved,
            "submission_permit_available": self.submission_permit_available,
            "old_image_path_blocked": self.old_image_path_blocked,
        }


@dataclass(frozen=True)
class W35SourceFacts:
    mime_type: str
    byte_length: int
    duration_us: int
    audio_streams: int
    width: int
    height: int
    video_codec: str


@dataclass(frozen=True)
class W35ExecutionPermit:
    """In-memory, single-use permit.  It is never serialized or persisted."""

    nonce: str
    estimated_cost_usd: str
    used: bool = False


@dataclass(frozen=True)
class W35CostEvidence:
    """External cost evidence required before a real-call permit can exist.

    These fields are an admission record, not a billing guarantee. The
    provider account's hard stop must be verified outside this module; this
    transport cannot query or enforce Google billing.
    """

    price_card_verified: bool
    worst_case_cost_usd: Decimal
    account_hard_stop_usd: object
    account_hard_stop_verified: bool
    worst_case_verified: bool = False

    def validate(
        self,
        cap: Decimal,
        *,
        bounded_risk_approval: BoundedBillingRiskApproval | None = None,
    ) -> None:
        if (
            type(self.price_card_verified) is not bool
            or type(self.account_hard_stop_verified) is not bool
            or type(self.worst_case_verified) is not bool
            or not self.price_card_verified
            or not self.worst_case_verified
        ):
            raise W35NotAuthorized("费用证据未核验；禁止发放真实调用许可。")
        worst = _decimal(self.worst_case_cost_usd, field="worst_case_cost_usd")
        if worst > cap:
            raise W35NotAuthorized("最坏费用超过本次费用上限。")
        if self.account_hard_stop_verified:
            hard_stop = _decimal(self.account_hard_stop_usd, field="account_hard_stop_usd")
            if worst > hard_stop or hard_stop > cap:
                raise W35NotAuthorized("最坏费用或账户硬停止超过本次费用上限。")
            return
        if self.account_hard_stop_usd is not None:
            raise W35NotAuthorized("未核验的账户硬停止数值不能作为费用证据。")
        if type(bounded_risk_approval) is not BoundedBillingRiskApproval:
            raise W35NotAuthorized("缺少账户硬停止或已批准的有限计费风险确认。")
        try:
            bounded_risk_approval.validate(
                expected_channel="editing",
                expected_cap=COST_CAP_USD,
            )
        except CostNotAuthorized as error:
            raise W35NotAuthorized(str(error)) from None


@dataclass(frozen=True, repr=False)
class W35TransportReceipt:
    interaction_id: str
    mime_type: str
    data: bytes


def _reject(message="W3-5 预检未通过。"):
    raise W35Error(message)


def _decimal(value: object, *, field: str) -> Decimal:
    if isinstance(value, bool):
        _reject(f"{field} 无效。")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        _reject(f"{field} 无效。")
    if not parsed.is_finite() or parsed <= 0:
        _reject(f"{field} 无效。")
    return parsed


def _fixture_root() -> Path:
    return Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "video_workbench"


def _confined_fixture(path: os.PathLike[str] | str, root: Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    try:
        resolved_root = root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(resolved_root)
    except (OSError, ValueError):
        _reject("W3-5 只允许使用仓库内确认的无敏感测试视频。")
    if not resolved.is_file() or resolved.is_symlink():
        _reject("W3-5 测试视频不可用。")
    return resolved


def _probe_fixture(path: Path, *, probe: Callable[[Path], Mapping[str, object]] | None = None) -> W35SourceFacts:
    if probe is not None:
        raw = probe(path)
        try:
            facts = W35SourceFacts(
                str(raw["mime_type"]),
                int(raw["byte_length"]),
                int(raw["duration_us"]),
                int(raw["audio_streams"]),
                int(raw["width"]),
                int(raw["height"]),
                str(raw["video_codec"]),
            )
        except (KeyError, TypeError, ValueError):
            _reject("测试视频媒体信息无效。")
    else:
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            _reject("W3-5 预检缺少 FFprobe。")
        command = [
            ffprobe, "-v", "error", "-show_entries",
            "format=format_name,duration:stream=codec_type,codec_name,width,height",
            "-of", "json", str(path),
        ]
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=10,
                check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            raw = json.loads(result.stdout) if result.returncode == 0 else {}
        except (OSError, subprocess.SubprocessError, ValueError):
            _reject("测试视频媒体校验失败。")
        streams = raw.get("streams") if isinstance(raw, dict) else None
        fmt = raw.get("format") if isinstance(raw, dict) else None
        if not isinstance(streams, list) or not isinstance(fmt, dict):
            _reject("测试视频媒体信息无效。")
        videos = [item for item in streams if isinstance(item, dict) and item.get("codec_type") == "video"]
        audios = [item for item in streams if isinstance(item, dict) and item.get("codec_type") == "audio"]
        if len(videos) != 1:
            _reject("测试视频必须包含一个视频轨。")
        video = videos[0]
        try:
            duration_us = int(Decimal(str(fmt["duration"])) * 1_000_000)
            facts = W35SourceFacts(
                "video/mp4" if "mp4" in str(fmt.get("format_name", "")).split(",") else "",
                path.stat().st_size, duration_us, len(audios),
                int(video["width"]), int(video["height"]), str(video["codec_name"]),
            )
        except (KeyError, OSError, TypeError, ValueError, InvalidOperation):
            _reject("测试视频媒体信息无效。")
    if (
        facts.mime_type not in _MIME
        or facts.byte_length <= 0
        or facts.byte_length > MAX_SOURCE_BYTES
        or facts.duration_us <= 0
        or facts.width <= 0
        or facts.height <= 0
        or facts.audio_streams != 0
    ):
        _reject("W3-5 只接受不含音频的 MP4 测试视频。")
    return facts


def prepare_preflight(
    source_path: os.PathLike[str] | str,
    selected_in_us: int,
    selected_out_us: int,
    *,
    model: str = MODEL_ID,
    cost_cap_usd: object = COST_CAP_USD,
    fixture_root: os.PathLike[str] | str | None = None,
    probe: Callable[[Path], Mapping[str, object]] | None = None,
) -> W35Preflight:
    """Build a sanitized execution plan without reading credentials or sending HTTP."""
    if model != MODEL_ID:
        _reject("W3-5 仅允许已批准的 Gemini Omni 编辑模型。")
    if type(selected_in_us) is not int or type(selected_out_us) is not int:
        _reject("选定区间无效。")
    root = Path(fixture_root) if fixture_root is not None else _fixture_root()
    path = _confined_fixture(source_path, root)
    facts = _probe_fixture(path, probe=probe)
    if not (0 <= selected_in_us < selected_out_us <= facts.duration_us):
        _reject("选定区间必须位于源视频内。")
    selected_duration = selected_out_us - selected_in_us
    if selected_duration > MAX_SELECTED_DURATION_US:
        _reject("选定区间不得超过 10 秒。")
    cap = _decimal(cost_cap_usd, field="cost_cap_usd")
    if cap > COST_CAP_USD:
        _reject("费用上限不得超过已批准的 5 USD。")
    response = _response_format(facts.width, facts.height)
    return W35Preflight(
        MODEL_ID, FILES_UPLOAD_ENDPOINT, INTERACTIONS_ENDPOINT,
        facts.mime_type, facts.byte_length, facts.duration_us,
        selected_in_us, selected_out_us, selected_duration,
        facts.audio_streams, facts.width, facts.height,
        response["resolution"], response["aspect_ratio"], response["delivery"],
        ("video/mp4",), "silent_required",
        format(cap, "f"), False, True, True,
    )


def _response_format(width: int, height: int) -> dict[str, str]:
    formats = {
        (640, 360): ("360p", "16:9"), (360, 640): ("360p", "9:16"),
        (1280, 720): ("720p", "16:9"), (720, 1280): ("720p", "9:16"),
        (1920, 1080): ("1080p", "16:9"), (1080, 1920): ("1080p", "9:16"),
        (3840, 2160): ("4k", "16:9"), (2160, 3840): ("4k", "9:16"),
    }
    selected = formats.get((width, height))
    if selected is None:
        _reject("源画布无法映射到 Omni 的精确输出规格；禁止提交。")
    return {
        "type": "video", "resolution": selected[0],
        "aspect_ratio": selected[1], "delivery": "uri",
    }


def build_interaction_payload(
    file_uri: str,
    instruction: str,
    *,
    resolution: str,
    aspect_ratio: str,
    delivery: str,
) -> dict[str, object]:
    """Build only the Files-backed video-edit request, never image input."""
    if not isinstance(file_uri, str) or not _FILE_NAME.fullmatch(file_uri.rsplit("/v1beta/", 1)[-1]):
        _reject("Files 视频引用无效。")
    parsed = urlsplit(file_uri)
    if (
        parsed.scheme != "https" or parsed.netloc != GOOGLE_HOST
        or parsed.query or parsed.fragment
        or not re.fullmatch(r"/v1beta/files/[A-Za-z0-9_-]{1,256}", parsed.path)
    ):
        _reject("Files 视频引用未通过安全校验。")
    if not isinstance(instruction, str) or not instruction.strip() or len(instruction) > 32_768:
        _reject("审核后的编辑指令无效。")
    if resolution not in {"360p", "720p", "1080p", "4k"} or (
        aspect_ratio not in {"16:9", "9:16"} or delivery != "uri"
    ):
        _reject("Omni 输出规格无效。")
    return {
        "model": MODEL_ID,
        "input": [
            {"type": "video", "uri": file_uri},
            {"type": "text", "text": instruction},
        ],
        "background": False,
        "store": False,
        "stream": False,
        "response_format": {
            "type": "video", "resolution": resolution,
            "aspect_ratio": aspect_ratio, "delivery": delivery,
        },
    }


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            _reject("Google 响应字段重复。")
        value[key] = item
    return value


def _invalid_constant(_value):
    _reject("Google 响应包含非法常量。")


def _safe_json(response: httpx.Response, *, max_bytes=MAX_JSON_BYTES) -> dict[str, object]:
    data = bytearray()
    try:
        for chunk in response.iter_bytes(chunk_size=64 * 1024):
            data.extend(chunk)
            if len(data) > max_bytes:
                _reject("Google 响应超过本地大小限制。")
        raw = json.loads(data, object_pairs_hook=_unique_object,
                         parse_constant=_invalid_constant)
    except (httpx.HTTPError, ValueError, UnicodeError, RecursionError):
        _reject("Google 响应无效。")
    if not isinstance(raw, dict):
        _reject("Google 响应格式无效。")
    return raw


class W35AttemptJournal:
    """Exclusive local attempt marker with sanitized, durable status events.

    An existing marker is never resumed for execution. Remote identities are
    deliberately memory-only; an interrupted pending cleanup needs manual
    reconciliation, not file listing or guessed deletes.
    """

    def __init__(self, path: Path):
        self._path = Path(path)
        try:
            self._fd = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except OSError:
            raise W35NotAuthorized("单次测试检查点已存在或不可写；禁止重放。") from None
        self._lock = threading.Lock()
        self._claimed = False
        try:
            self.write(stage="prepared", cleanup="not_needed", failure="none")
        except Exception:
            self.close()
            raise

    def claim(self):
        with self._lock:
            if self._claimed or self._fd is None:
                raise W35NotAuthorized("单次测试检查点已使用；禁止重放。")
            self._claimed = True

    def write(self, *, stage: str, cleanup: str, failure: str) -> None:
        if stage not in {
            "prepared", "uploading", "ready", "submitting", "received",
            "failed", "cleanup",
        } or cleanup not in {"not_needed", "cleanup_pending", "cleaned"} or failure not in {
            "none", "upload_failed", "submission_unknown", "receive_failed",
            "cleanup_failed", "cleanup_identity_unknown",
        }:
            raise W35Error("测试状态字段无效。")
        record = json.dumps({
            "stage": stage, "cleanup": cleanup, "failure": failure,
        }, separators=(",", ":")).encode("ascii") + b"\n"
        with self._lock:
            try:
                if self._fd is None:
                    raise OSError()
                if os.write(self._fd, record) != len(record):
                    raise OSError()
                os.fsync(self._fd)
            except OSError:
                raise W35Error("测试检查点写入失败；禁止继续执行。") from None

    def close(self):
        with self._lock:
            if self._fd is not None:
                os.close(self._fd)
                self._fd = None


class _PrivateHTTPLogFilter(logging.Filter):
    """Suppress this attempt's HTTP URLs/headers, not other worker threads."""

    def __init__(self):
        super().__init__()
        self.thread_id = threading.get_ident()

    def filter(self, record):
        return record.thread != self.thread_id


def _check_response(response: httpx.Response, stage: str) -> None:
    if response.is_success:
        return
    code = response.status_code
    if stage == "submit":
        raise W35Unknown("Google 视频提交状态未知；未自动重试。")
    _reject(f"Google W3-5 {stage}失败（HTTP {code}）。")


def _file_name(value: object) -> str:
    if not isinstance(value, str) or not _FILE_NAME.fullmatch(value):
        _reject("Google Files 标识无效。")
    return value


def _interaction_id(value: object) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        _reject("Google Interactions 标识无效。")
    return value


class GoogleOmniW35Transport:
    """One server-owned transport.  No default registry or browser wiring."""

    def __init__(
        self,
        api_key: str,
        *,
        journal: W35AttemptJournal | None = None,
        client_factory=httpx.Client,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        controller: W35Controller | None = None,
        permit: W35ExecutionPermit | None = None,
    ):
        if not isinstance(api_key, str) or not api_key.strip():
            raise W35NotAuthorized("服务端 Google Provider 尚未配置。")
        # Apply the same admission to every factory, including test injection.
        # No custom factory is invoked before the durable marker and permit.
        if type(journal) is not W35AttemptJournal or type(controller) is not W35Controller:
            raise W35NotAuthorized("传输需要费用许可和持久单次检查点。")
        journal.claim()
        controller.consume(permit)
        self.preflight = controller.preflight
        self._api_key = api_key
        self._client_factory = client_factory
        self._sleep = sleep
        self._clock = clock
        self._journal = journal
        self._lock = threading.RLock()
        self._submitted = False
        self._owned_file = None
        self._ready_file = None
        self._interaction = None
        self._cleanup_attempted = False
        self._closed = False
        self.cleanup_state = "not_needed"
        self.failure_code = "none"
        self.cleanup_failure_code = "none"
        self.upload_calls = 0
        self.submit_calls = 0

    def _record(self, stage, failure="none"):
        self._journal.write(
            stage=stage, cleanup=self.cleanup_state, failure=failure,
        )

    @contextmanager
    def _client(self, **kwargs):
        client = self._client_factory(**kwargs)
        # Client construction loads httpcore's loggers before any request.
        names = {"httpx", "httpcore"} | {
            name for name in tuple(logging.root.manager.loggerDict)
            if name.startswith(("httpx.", "httpcore."))
        }
        loggers = [logging.getLogger(name) for name in names]
        guard = _PrivateHTTPLogFilter()
        for logger in loggers:
            logger.addFilter(guard)
        try:
            with client:
                yield client
        finally:
            for logger in loggers:
                logger.removeFilter(guard)

    def __enter__(self):
        if self._closed:
            raise W35Error("单次测试已结束。")
        return self

    def __exit__(self, *_args):
        try:
            self.cleanup()
        finally:
            self._closed = True
            self._journal.close()

    def cleanup(self) -> str:
        """Delete only this upload's confirmed name, at most once, without retry."""
        with self._lock:
            if self._cleanup_attempted or self._closed:
                return self.cleanup_state
            self._cleanup_attempted = True
            self._ready_file = None
            if self.cleanup_state == "not_needed":
                return self.cleanup_state
            if self._owned_file is None:
                self.cleanup_failure_code = "cleanup_identity_unknown"
                self._record("cleanup", self.cleanup_failure_code)
                return self.cleanup_state
            # Persist pending intent before the DELETE. A crash never means clean.
            self._record("cleanup")
            try:
                with self._client(
                    timeout=httpx.Timeout(30, connect=10),
                    follow_redirects=False, trust_env=False,
                ) as client:
                    with client.stream(
                        "DELETE", f"{GOOGLE_BASE}/{self._owned_file}",
                        headers=self._headers(),
                    ) as response:
                        if response.status_code not in {200, 204, 404}:
                            raise W35Error("远端文件清理失败。")
                self.cleanup_state = "cleaned"
                self._record("cleanup")
            except (W35Error, httpx.HTTPError, OSError):
                self.cleanup_state = "cleanup_pending"
                self.cleanup_failure_code = "cleanup_failed"
                self._record("cleanup", self.cleanup_failure_code)
            return self.cleanup_state

    def _wait_active(self, client, name):
        started = self._clock()
        for _ in range(MAX_POLL_COUNT):
            if self._clock() - started >= MAX_POLL_SECONDS:
                break
            with client.stream(
                "GET", f"{GOOGLE_BASE}/{name}", headers=self._headers(),
            ) as response:
                _check_response(response, "文件就绪查询")
                body = _safe_json(response)
            if self._clock() - started >= MAX_POLL_SECONDS:
                break
            file_data = body.get("file", body)
            if not isinstance(file_data, dict) or file_data.get("name") != name:
                _reject("Google 文件就绪回执身份不匹配。")
            state = file_data.get("state")
            if state == "ACTIVE":
                return
            if state != "PROCESSING":
                _reject("Google 文件未明确就绪；禁止提交。")
            self._sleep(5)
        raise W35Unknown("Google 文件就绪查询超时；未自动重试。")

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self._api_key}

    def upload(self, selected_bytes: bytes, mime_type: str = "video/mp4") -> str:
        with self._lock:
            if self.upload_calls or self._closed or self._cleanup_attempted:
                raise W35Error("W3-5 Files 上传许可已使用。")
            self.upload_calls += 1
        if not isinstance(selected_bytes, bytes) or not selected_bytes or len(selected_bytes) > MAX_SOURCE_BYTES:
            _reject("选定视频字节不符合限制。")
        if mime_type not in _MIME:
            _reject("W3-5 仅接受 video/mp4。")
        self.cleanup_state = "cleanup_pending"
        self._record("uploading")
        try:
            with self._client(
                timeout=httpx.Timeout(120, connect=30),
                follow_redirects=False, trust_env=False,
            ) as client:
                start_headers = {
                    **self._headers(),
                    "x-goog-upload-protocol": "resumable",
                    "x-goog-upload-command": "start",
                    "x-goog-upload-header-content-length": str(len(selected_bytes)),
                    "x-goog-upload-header-content-type": mime_type,
                }
                with client.stream(
                    "POST", FILES_UPLOAD_ENDPOINT,
                    headers=start_headers,
                    json={"file": {"display_name": "genbox-w35-selected.mp4"}},
                ) as start:
                    _check_response(start, "Files 初始化")
                    upload_url = start.headers.get("x-goog-upload-url", "")
                parsed = urlsplit(upload_url)
                if (
                    parsed.scheme != "https" or parsed.netloc != GOOGLE_HOST
                    or parsed.fragment or not parsed.path.startswith("/upload/v1beta/files")
                ):
                    _reject("Google Files 上传地址未通过安全校验。")
                with client.stream(
                    "POST", upload_url,
                    headers={
                        "x-goog-upload-offset": "0",
                        "x-goog-upload-command": "upload, finalize",
                        "content-type": mime_type,
                    },
                    content=selected_bytes,
                ) as finish:
                    _check_response(finish, "Files 上传")
                    body = _safe_json(finish)
                file_data = body.get("file")
                if not isinstance(file_data, dict):
                    _reject("Google Files 上传回执无效。")
                self._owned_file = _file_name(file_data.get("name"))
                self._wait_active(client, self._owned_file)
                self._ready_file = self._owned_file
                self._record("ready")
                return self._ready_file
        except W35Error:
            self.failure_code = "upload_failed"
            self._record("failed", self.failure_code)
            raise
        except (httpx.HTTPError, OSError):
            self.failure_code = "upload_failed"
            self._record("failed", self.failure_code)
            raise W35Unknown("Google Files 上传状态未知；未自动重试。") from None

    def submit(self, file_name: str, instruction: str) -> bytes:
        with self._lock:
            if self._submitted or self._closed or self._cleanup_attempted:
                raise W35Error("W3-5 Interactions 提交许可已使用。")
            if file_name != self._ready_file or self._ready_file is None:
                raise W35Error("上传文件未明确 ACTIVE；禁止提交。")
            self._submitted = True
        file_name = _file_name(file_name)
        file_uri = f"{GOOGLE_BASE}/{file_name}"
        payload = build_interaction_payload(
            file_uri, instruction,
            resolution=self.preflight.response_resolution,
            aspect_ratio=self.preflight.response_aspect_ratio,
            delivery=self.preflight.response_delivery,
        )
        self._record("submitting")
        try:
            with self._client(
                timeout=httpx.Timeout(120, connect=30),
                follow_redirects=False, trust_env=False,
            ) as client:
                self.submit_calls += 1
                with client.stream(
                    "POST", INTERACTIONS_ENDPOINT, headers=self._headers(), json=payload,
                ) as response:
                    _check_response(response, "submit")
                    body = _safe_json(response)
                self._interaction = _interaction_id(body.get("id"))
                if body.get("status") != "completed":
                    raise W35Unknown("同步提交未明确完成；不查询未存储任务、不重试。")
                return json.dumps(body, separators=(",", ":")).encode("utf-8")
        except (W35Error, httpx.HTTPError, OSError):
            self.failure_code = "submission_unknown"
            self._record("failed", self.failure_code)
            raise W35Unknown("Google Interactions 提交状态未知；未自动重试。") from None

    def poll(self, interaction_id: str) -> bytes:
        raise W35Error("store=false 的同步测试禁止查询任务；只能接收本次提交结果。")

    @staticmethod
    def receive_inline(interaction_payload: bytes, interaction_id: str) -> W35TransportReceipt:
        parsed = parse_inline_response(
            interaction_payload,
            expected_interaction_id=interaction_id,
            max_video_bytes=MAX_INLINE_VIDEO_BYTES,
            accepted_models=(MODEL_ID,),
        )
        return W35TransportReceipt(interaction_id, parsed.mime_type, parsed.data)

    @staticmethod
    def _uri_from_response(payload: bytes, interaction_id: str) -> str:
        if not isinstance(payload, bytes) or len(payload) > MAX_JSON_BYTES:
            _reject("Google 视频结果超过本地响应限制。")
        try:
            raw = json.loads(payload.decode("utf-8"),
                             object_pairs_hook=_unique_object,
                             parse_constant=_invalid_constant)
        except (ValueError, UnicodeError, RecursionError):
            _reject("Google 视频结果不是有效 JSON。")
        if (
            not isinstance(raw, dict)
            or raw.get("id") != interaction_id
            or raw.get("status") != "completed"
            or raw.get("model") != MODEL_ID
            or raw.get("object") != "interaction"
            or not isinstance(raw.get("steps"), list)
            or not 1 <= len(raw["steps"]) <= 64
        ):
            _reject("Google 视频结果格式无效。")
        found = None
        for step in raw["steps"]:
            if not isinstance(step, dict) or step.get("type") not in {
                "user_input", "thought", "model_output",
            } or not isinstance(step.get("content"), list):
                _reject("Google 视频结果步骤无效。")
            if not 1 <= len(step["content"]) <= 32:
                _reject("Google 视频结果内容数量无效。")
            if step["type"] != "model_output":
                continue
            for part in step["content"]:
                if not isinstance(part, dict):
                    _reject("Google 视频结果内容无效。")
                if part.get("type") != "video":
                    continue
                if (
                    set(part) != {"type", "mime_type", "uri"}
                    or part["mime_type"] != "video/mp4" or found is not None
                ):
                    _reject("Google 视频结果引用无效。")
                found = part["uri"]
        if not isinstance(found, str):
            _reject("Google 未返回可接收的视频结果。")
        return found

    @staticmethod
    def _file_name_from_uri(uri: str) -> str:
        parsed = urlsplit(uri)
        if (
            parsed.scheme != "https" or parsed.netloc != GOOGLE_HOST
            or parsed.fragment or parsed.query not in {"", "alt=media"}
        ):
            _reject("Google 视频结果地址未通过安全校验。")
        match = re.fullmatch(r"/v1beta/(files/[A-Za-z0-9_-]{1,256})(?::download)?", parsed.path)
        if not match:
            _reject("Google 视频结果文件标识无效。")
        return match[1]

    def receive(self, interaction_payload: bytes, interaction_id: str) -> W35TransportReceipt:
        """Accept only a bounded inline result or a trusted Google Files URI."""
        try:
            return self.receive_inline(interaction_payload, interaction_id)
        except (AIContractError, ValueError, W35Error):
            uri = self._uri_from_response(interaction_payload, interaction_id)
        file_name = self._file_name_from_uri(uri)
        file_id = file_name.split("/", 1)[1]
        try:
            with self._client(
                timeout=httpx.Timeout(120, connect=30),
                follow_redirects=False, trust_env=False,
            ) as client:
                self._wait_active(client, file_name)
                with client.stream(
                    "GET", f"{GOOGLE_BASE}/files/{file_id}:download?alt=media",
                    headers=self._headers(),
                ) as response:
                    _check_response(response, "结果下载")
                    if response.headers.get("content-type", "").split(";")[0].strip() != "video/mp4":
                        _reject("Google 视频结果 MIME 无效。")
                    data = bytearray()
                    for chunk in response.iter_bytes(chunk_size=64 * 1024):
                        data.extend(chunk)
                        if len(data) > MAX_INLINE_VIDEO_BYTES:
                            _reject("Google 视频结果超过本地候选大小限制。")
                raw = bytes(data)
                if len(raw) < 12 or raw[4:8] != b"ftyp":
                    _reject("Google 视频结果不是有效 MP4。")
                return W35TransportReceipt(interaction_id, "video/mp4", raw)
        except W35Error:
            raise
        except (httpx.HTTPError, OSError):
            raise W35Unknown("Google 视频结果接收状态未知；未自动重试。") from None


class W35Controller:
    """Preflight and explicit permit gate for the not-yet-authorized live call."""

    def __init__(self, preflight: W35Preflight):
        self.preflight = preflight
        self._permit: W35ExecutionPermit | None = None
        self._lock = threading.Lock()

    def arm(
        self,
        *,
        real_request_approved: bool,
        estimated_cost_usd: object,
        cost_evidence: W35CostEvidence | None = None,
        bounded_risk_approval: BoundedBillingRiskApproval | None = None,
    ) -> W35ExecutionPermit:
        if real_request_approved is not True:
            raise W35NotAuthorized("尚未单独批准发送真实请求。")
        estimate = _decimal(estimated_cost_usd, field="estimated_cost_usd")
        cap = _decimal(self.preflight.cost_cap_usd, field="cost_cap_usd")
        if cap > COST_CAP_USD:
            raise W35NotAuthorized("费用上限不得超过 5 USD。")
        if estimate > cap:
            raise W35NotAuthorized("预计费用超过本次 W3-5 费用上限。")
        if type(cost_evidence) is not W35CostEvidence:
            raise W35NotAuthorized("缺少价格卡、最坏费用和账户硬停止证据；禁止发放许可。")
        cost_evidence.validate(cap, bounded_risk_approval=bounded_risk_approval)
        worst = _decimal(cost_evidence.worst_case_cost_usd, field="worst_case_cost_usd")
        if estimate < worst:
            raise W35NotAuthorized("调用方估价低于已核验的最坏费用；禁止发放许可。")
        with self._lock:
            if self._permit is not None:
                raise W35Error("W3-5 单次许可已创建；禁止再次授权。")
            nonce = hashlib.sha256(f"{time.time_ns()}".encode()).hexdigest()[:24]
            self._permit = W35ExecutionPermit(nonce, format(estimate, "f"))
            return self._permit

    def consume(self, permit: W35ExecutionPermit) -> None:
        with self._lock:
            if self._permit is None or permit is not self._permit or permit.used:
                raise W35NotAuthorized("W3-5 单次许可无效或已使用。")
            object.__setattr__(permit, "used", True)


def callbacks_for_transport(
    transport: GoogleOmniW35Transport,
    source_resolver: Callable[[Mapping[str, object]], bytes],
) -> FixtureCallbacks:
    """Adapt the transport to the existing private-candidate runner.

    This function is intentionally not wired into the application registry.
    ``AIRunner`` remains responsible for upload/submit uncertainty and private
    candidate materialization; no adoption callback is provided.
    """
    if not callable(source_resolver):
        raise W35Error("缺少服务端授权素材解析器。")
    file_name = None
    interaction_id = None

    def bound_input(context):
        if not isinstance(context, dict):
            raise W35Error("W3-5 授权上下文无效。")
        if context.get("operation") != "edit":
            raise W35Error("W3-5 仅允许已授权的视频编辑计划。")
        plan = context.get("plan")
        if not isinstance(plan, dict):
            raise W35Error("W3-5 授权计划缺失。")
        binding = plan.get("binding")
        source = binding.get("source") if isinstance(binding, dict) else None
        if not isinstance(source, dict):
            raise W35Error("W3-5 授权素材绑定缺失。")
        source_in = source.get("source_in_us")
        source_out = source.get("source_out_us")
        if (
            type(source_in) is not int
            or type(source_out) is not int
            or source_in != transport.preflight.selected_in_us
            or source_out != transport.preflight.selected_out_us
            or source_out <= source_in
            or source_out - source_in > MAX_SELECTED_DURATION_US
        ):
            raise W35Error("W3-5 素材区间与授权预检不一致。")
        # No selected-range media packager exists in this isolated transport.
        # Never upload the whole source for a consented subrange.
        if source_in != 0 or source_out != transport.preflight.source_duration_us:
            raise W35Error("W3-5 尚未具备选段封装资格；禁止上传区间外素材。")
        compiled = context.get("compiled_instruction")
        if not isinstance(compiled, str) or not compiled.strip():
            raise W35Error("W3-5 审核指令缺失。")
        compiled_value = records.make_value("compiled", compiled)
        if (
            not isinstance(binding.get("compiled_digest"), str)
            or compiled_value["digest"] != binding["compiled_digest"]
        ):
            raise W35Error("W3-5 审核指令与授权计划不一致。")
        idempotency_key = context.get("idempotency_key")
        if not isinstance(idempotency_key, str) or not idempotency_key:
            raise W35Error("W3-5 幂等授权上下文缺失。")
        selected = source_resolver(context)
        if (
            not isinstance(selected, bytes)
            or not selected
            or len(selected) != transport.preflight.source_byte_length
        ):
            raise W35Error("W3-5 服务端解析的素材与预检不一致。")
        digest = "sha256:" + hashlib.sha256(selected).hexdigest()
        if digest != source.get("digest"):
            raise W35Error("W3-5 实际素材与授权计划不一致。")
        return selected, compiled

    def upload(context):
        nonlocal file_name
        selected, _ = bound_input(context)
        file_name = transport.upload(selected)
        return file_name

    def submit(context, uploaded):
        nonlocal interaction_id
        if uploaded != file_name:
            raise W35Error("W3-5 Files 回执与提交上下文不一致。")
        _, instruction = bound_input(context)
        raw = transport.submit(file_name, instruction)
        interaction_id = transport._interaction
        return FixtureReceipt("complete", result=raw)

    def download(_context, raw):
        try:
            result = transport.receive(raw, interaction_id).data
            transport._record("received")
            return result
        except Exception:
            transport.failure_code = "receive_failed"
            transport._record("failed", transport.failure_code)
            raise W35Error("Google 视频接收失败；未自动重试。") from None

    return FixtureCallbacks(
        submit=submit, upload=upload, download=download,
    )


def run_with_transport(workflow, owner, task_id, transport, source_resolver):
    """Owned runner boundary: cleanup executes on every return and failure."""
    from .runner import AIRunner

    with transport:
        return AIRunner(
            workflow, callbacks_for_transport(transport, source_resolver),
        ).run(owner, task_id)
