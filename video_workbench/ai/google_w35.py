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

import base64
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Callable, Mapping
from urllib.parse import urlsplit

import httpx

from .omni_wire import MAX_INLINE_VIDEO_BYTES, parse_inline_response
from .runner import FixtureCallbacks, FixtureReceipt


GOOGLE_HOST = "generativelanguage.googleapis.com"
GOOGLE_BASE = f"https://{GOOGLE_HOST}/v1beta"
FILES_UPLOAD_ENDPOINT = f"https://{GOOGLE_HOST}/upload/v1beta/files"
INTERACTIONS_ENDPOINT = f"{GOOGLE_BASE}/interactions"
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
    return parsed.quantize(Decimal("0.01"))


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
    return W35Preflight(
        MODEL_ID, FILES_UPLOAD_ENDPOINT, INTERACTIONS_ENDPOINT,
        facts.mime_type, facts.byte_length, facts.duration_us,
        selected_in_us, selected_out_us, selected_duration,
        facts.audio_streams, ("video/mp4",), "silent_required",
        format(cap, "f"), False, True, True,
    )


def build_interaction_payload(file_uri: str, instruction: str) -> dict[str, object]:
    """Build only the Files-backed video-edit request, never image input."""
    if not isinstance(file_uri, str) or not _FILE_NAME.fullmatch(file_uri.rsplit("/v1beta/", 1)[-1]):
        _reject("Files 视频引用无效。")
    parsed = urlsplit(file_uri)
    if parsed.scheme != "https" or parsed.hostname != GOOGLE_HOST or parsed.username or parsed.password:
        _reject("Files 视频引用未通过安全校验。")
    if not isinstance(instruction, str) or not instruction.strip() or len(instruction) > 32_768:
        _reject("审核后的编辑指令无效。")
    return {
        "model": MODEL_ID,
        "input": [{
            "type": "user_input",
            "content": [
                {"type": "video", "uri": file_uri},
                {"type": "text", "text": instruction},
            ],
        }],
        "generation_config": {"video_config": {"task": "edit"}},
        "background": False,
        "store": False,
        "stream": False,
    }


def _safe_json(response: httpx.Response, *, max_bytes=MAX_JSON_BYTES) -> dict[str, object]:
    data = bytearray()
    try:
        for chunk in response.iter_bytes(chunk_size=64 * 1024):
            data.extend(chunk)
            if len(data) > max_bytes:
                _reject("Google 响应超过本地大小限制。")
        raw = json.loads(data)
    except (httpx.HTTPError, ValueError, UnicodeError, RecursionError):
        _reject("Google 响应无效。")
    if not isinstance(raw, dict):
        _reject("Google 响应格式无效。")
    return raw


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
        client_factory=httpx.Client,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if not isinstance(api_key, str) or not api_key.strip():
            raise W35NotAuthorized("服务端 Google Provider 尚未配置。")
        self._api_key = api_key
        self._client_factory = client_factory
        self._sleep = sleep
        self._submitted = False
        self.upload_calls = 0
        self.submit_calls = 0

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self._api_key}

    def upload(self, selected_bytes: bytes, mime_type: str = "video/mp4") -> str:
        if self.upload_calls:
            raise W35Error("W3-5 Files 上传许可已使用。")
        if not isinstance(selected_bytes, bytes) or not selected_bytes or len(selected_bytes) > MAX_SOURCE_BYTES:
            _reject("选定视频字节不符合限制。")
        if mime_type not in _MIME:
            _reject("W3-5 仅接受 video/mp4。")
        self.upload_calls += 1
        try:
            with self._client_factory(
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
                start = client.post(
                    FILES_UPLOAD_ENDPOINT,
                    headers=start_headers,
                    json={"file": {"display_name": "genbox-w35-selected.mp4"}},
                )
                _check_response(start, "Files 初始化")
                upload_url = start.headers.get("x-goog-upload-url", "")
                parsed = urlsplit(upload_url)
                if parsed.scheme != "https" or parsed.hostname != GOOGLE_HOST or parsed.username or parsed.password or parsed.fragment:
                    _reject("Google Files 上传地址未通过安全校验。")
                finish = client.post(
                    upload_url,
                    headers={
                        "x-goog-upload-offset": "0",
                        "x-goog-upload-command": "upload, finalize",
                        "content-type": mime_type,
                    },
                    content=selected_bytes,
                )
                _check_response(finish, "Files 上传")
                body = _safe_json(finish)
                file_data = body.get("file")
                if not isinstance(file_data, dict):
                    _reject("Google Files 上传回执无效。")
                return _file_name(file_data.get("name"))
        except W35Error:
            raise
        except (httpx.HTTPError, OSError):
            raise W35Unknown("Google Files 上传状态未知；未自动重试。") from None

    def submit(self, file_name: str, instruction: str) -> str:
        if self._submitted:
            raise W35Error("W3-5 Interactions 提交许可已使用。")
        self._submitted = True
        file_name = _file_name(file_name)
        file_uri = f"{GOOGLE_BASE}/{file_name}"
        payload = build_interaction_payload(file_uri, instruction)
        try:
            with self._client_factory(
                timeout=httpx.Timeout(120, connect=30),
                follow_redirects=False, trust_env=False,
            ) as client:
                response = client.post(
                    INTERACTIONS_ENDPOINT, headers=self._headers(), json=payload,
                )
                _check_response(response, "submit")
                body = _safe_json(response)
                return _interaction_id(body.get("id"))
        except W35Unknown:
            raise
        except (W35Error, httpx.HTTPError, OSError):
            raise W35Unknown("Google Interactions 提交状态未知；未自动重试。") from None
        finally:
            self.submit_calls += 1

    def poll(self, interaction_id: str) -> bytes:
        interaction_id = _interaction_id(interaction_id)
        started = time.monotonic()
        try:
            with self._client_factory(
                timeout=httpx.Timeout(120, connect=30),
                follow_redirects=False, trust_env=False,
            ) as client:
                for _ in range(MAX_POLL_COUNT):
                    if time.monotonic() - started >= MAX_POLL_SECONDS:
                        break
                    response = client.get(
                        f"{INTERACTIONS_ENDPOINT}/{interaction_id}",
                        headers=self._headers(),
                    )
                    _check_response(response, "状态查询")
                    body = _safe_json(response)
                    status = body.get("status")
                    if status == "completed":
                        return json.dumps(body, separators=(",", ":")).encode("utf-8")
                    if status == "failed":
                        _reject("Google Interactions 任务失败；未自动重试。")
                    if status not in {"in_progress", "queued"}:
                        _reject("Google Interactions 状态未知。")
                    self._sleep(5)
        except W35Error:
            raise
        except (httpx.HTTPError, OSError):
            raise W35Unknown("Google Interactions 状态查询未知；未自动重试。") from None
        raise W35Unknown("Google Interactions 状态查询超时；未自动重试。")

    @staticmethod
    def receive_inline(interaction_payload: bytes, interaction_id: str) -> W35TransportReceipt:
        parsed = parse_inline_response(
            interaction_payload,
            expected_interaction_id=interaction_id,
            max_video_bytes=MAX_INLINE_VIDEO_BYTES,
        )
        return W35TransportReceipt(interaction_id, parsed.mime_type, parsed.data)

    @staticmethod
    def _uri_from_response(payload: bytes, interaction_id: str) -> str:
        if not isinstance(payload, bytes) or len(payload) > MAX_JSON_BYTES:
            _reject("Google 视频结果超过本地响应限制。")
        try:
            raw = json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeError, RecursionError):
            _reject("Google 视频结果不是有效 JSON。")
        if (
            not isinstance(raw, dict)
            or raw.get("id") != interaction_id
            or raw.get("status") != "completed"
            or raw.get("model") != MODEL_ID
            or raw.get("object") != "interaction"
            or not isinstance(raw.get("steps"), list)
        ):
            _reject("Google 视频结果格式无效。")
        found = None
        for step in raw["steps"]:
            if not isinstance(step, dict) or step.get("type") not in {
                "user_input", "thought", "model_output",
            } or not isinstance(step.get("content"), list):
                _reject("Google 视频结果步骤无效。")
            if step["type"] != "model_output":
                continue
            for part in step["content"]:
                if not isinstance(part, dict):
                    _reject("Google 视频结果内容无效。")
                if part.get("type") != "video":
                    continue
                if set(part) != {"type", "uri"} or found is not None:
                    _reject("Google 视频结果引用无效。")
                found = part["uri"]
        if not isinstance(found, str):
            _reject("Google 未返回可接收的视频结果。")
        return found

    @staticmethod
    def _file_name_from_uri(uri: str) -> str:
        parsed = urlsplit(uri)
        if (
            parsed.scheme != "https" or parsed.hostname != GOOGLE_HOST
            or parsed.username or parsed.password or parsed.fragment
        ):
            _reject("Google 视频结果地址未通过安全校验。")
        match = re.fullmatch(r"/v1beta/(files/[A-Za-z0-9_-]{1,256})", parsed.path)
        if not match:
            _reject("Google 视频结果文件标识无效。")
        return match[1]

    def receive(self, interaction_payload: bytes, interaction_id: str) -> W35TransportReceipt:
        """Accept only a bounded inline result or a trusted Google Files URI."""
        try:
            return self.receive_inline(interaction_payload, interaction_id)
        except (ValueError, W35Error):
            uri = self._uri_from_response(interaction_payload, interaction_id)
        file_name = self._file_name_from_uri(uri)
        file_id = file_name.split("/", 1)[1]
        try:
            with self._client_factory(
                timeout=httpx.Timeout(120, connect=30),
                follow_redirects=False, trust_env=False,
            ) as client:
                for _ in range(MAX_POLL_COUNT):
                    state_response = client.get(
                        f"{GOOGLE_BASE}/{file_name}", headers=self._headers(),
                    )
                    _check_response(state_response, "结果文件查询")
                    state = _safe_json(state_response)
                    if state.get("state") == "ACTIVE":
                        break
                    if state.get("state") == "FAILED":
                        _reject("Google 视频结果文件处理失败。")
                    if state.get("state") != "PROCESSING":
                        _reject("Google 视频结果文件状态未知。")
                    self._sleep(5)
                else:
                    raise W35Unknown("Google 视频结果文件处理超时；未自动重试。")
                response = client.get(
                    f"{GOOGLE_BASE}/files/{file_id}:download?alt=media",
                    headers=self._headers(),
                )
                _check_response(response, "结果下载")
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

    def arm(self, *, real_request_approved: bool, estimated_cost_usd: object) -> W35ExecutionPermit:
        if not real_request_approved:
            raise W35NotAuthorized("尚未单独批准发送真实请求。")
        estimate = _decimal(estimated_cost_usd, field="estimated_cost_usd")
        cap = Decimal(self.preflight.cost_cap_usd)
        if estimate > cap:
            raise W35NotAuthorized("预计费用超过本次 W3-5 费用上限。")
        if self._permit is not None and not self._permit.used:
            raise W35Error("W3-5 已存在未使用的单次许可。")
        nonce = hashlib.sha256(f"{time.time_ns()}".encode()).hexdigest()[:24]
        self._permit = W35ExecutionPermit(nonce, format(estimate, "f"))
        return self._permit

    def consume(self, permit: W35ExecutionPermit) -> None:
        if self._permit is None or permit is not self._permit or permit.used:
            raise W35NotAuthorized("W3-5 单次许可无效或已使用。")
        object.__setattr__(permit, "used", True)


def callbacks_for_transport(
    transport: GoogleOmniW35Transport,
    selected_bytes: bytes,
    instruction: str,
) -> FixtureCallbacks:
    """Adapt the transport to the existing private-candidate runner.

    This function is intentionally not wired into the application registry.
    ``AIRunner`` remains responsible for upload/submit uncertainty and private
    candidate materialization; no adoption callback is provided.
    """
    file_name = None
    interaction_id = None

    def upload(_context):
        nonlocal file_name
        file_name = transport.upload(selected_bytes)
        return file_name

    def submit(_context, uploaded):
        nonlocal interaction_id
        if uploaded != file_name:
            raise W35Error("W3-5 Files 回执与提交上下文不一致。")
        interaction_id = transport.submit(file_name, instruction)
        return FixtureReceipt("pending", handle=interaction_id)

    def poll(_context, handle):
        if handle != interaction_id:
            raise W35Error("W3-5 Interactions 句柄不一致。")
        raw = transport.poll(interaction_id)
        return FixtureReceipt("complete", result=raw)

    def download(_context, raw):
        return transport.receive(raw, interaction_id).data

    return FixtureCallbacks(
        submit=submit, upload=upload, poll=poll, download=download,
    )
