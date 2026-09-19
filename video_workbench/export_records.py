"""Bounded strict private export journals; disk records are untrusted."""

from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import uuid

from .media.ingest import _fail, _safe_id, _SAFE_MESSAGES
from .media import MediaIngestError
from .media.models import AssetRecord, ProbeMetadata
from .projects import schema
from .render.compiler import compile_snapshot, FPS, US
from .render.metadata import valid_export_metadata


PLAN_ID = re.compile(r"pln_[a-f0-9]{32}")
JOB_ID = re.compile(r"exp_[a-f0-9]{32}")
IDEMPOTENCY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
DIGEST = re.compile(r"[a-f0-9]{64}")
STAGE = re.compile(r"stage_[a-f0-9]{32}")
MAX_BYTES = schema.MAX_PROJECT_BYTES + 256 * 1024
TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}
STATES = TERMINAL | {"queued", "preparing", "running", "finalizing", "cancel_requested"}
STAGES = {"admission", "preflight", "render", "publish", "cleanup", "worker", "recovery", "cancel"}
PLAN_VIEW = {
    "contract_version", "plan_id", "project_id", "project_revision", "snapshot_sha256",
    "output_profile", "duration_us", "has_audio", "warnings", "created_at", "expires_at",
}
VIEW_KEYS = {
    "job_id", "operation", "state", "stage", "progress", "asset_ids", "project_id",
    "request_id", "created_at", "updated_at",
}
JOB_KEYS = {
    "contract_version", "owner", "plan_id", "idempotency_key", "snapshot_sha256", "snapshot",
    "view", "error", "outcome", "staging", "output", "publication",
}
STAGING_FILES = tuple(
    [f"picture_{index:02d}.mp4" for index in range(21)]
    + [f"audio_{index:02d}.wav" for index in range(40)]
    + ["pictures.txt", "output.mp4"]
)


def stamp(value=None):
    return (value or datetime.now(timezone.utc)).isoformat(timespec="microseconds").replace("+00:00", "Z")


def canonical(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def keys(data, fields):
    if type(data) is not dict or set(data) != fields:
        raise ValueError


def identity(value, pattern):
    if type(value) is not str or not pattern.fullmatch(value):
        raise ValueError


def metadata(data):
    if type(data) is not dict:
        raise ValueError
    values = dict(data)
    tb = values.get("time_base")
    if tb is not None:
        keys(tb, {"num", "den"})
        values["time_base"] = (tb["num"], tb["den"])
    result = ProbeMetadata(**values)
    if result.as_dict() != data:
        raise ValueError
    for name in ("width", "height", "duration_us", "video_streams", "audio_streams",
                 "rotation", "sample_rate_hz", "channels"):
        value = getattr(result, name)
        if value is not None and type(value) is not int:
            raise ValueError
    return result


def snapshot(document, assets):
    return {
        "document": document,
        "inputs": [
            {"asset_id": a.asset_id, "kind": a.kind, "digest": "sha256:" + a.content_sha256,
             "byte_length": a.byte_length, "metadata": a.metadata.as_dict()}
            for a in sorted(assets.values(), key=lambda a: a.asset_id)
        ],
    }


def validate_snapshot(value):
    keys(value, {"document", "inputs"})
    document = schema.validate(value["document"])
    if type(value["inputs"]) is not list or len(value["inputs"]) != len(document["asset_refs"]):
        raise ValueError
    assets = {}
    for item in value["inputs"]:
        keys(item, {"asset_id", "kind", "digest", "byte_length", "metadata"})
        name = _safe_id(item["asset_id"], field="asset_id")
        if name in assets or type(item["byte_length"]) is not int or not 0 < item["byte_length"] <= 512 * 1024**2:
            raise ValueError
        identity(item["digest"], re.compile(r"sha256:[a-f0-9]{64}"))
        assets[name] = AssetRecord(
            name, item["kind"], "upload", item["digest"][7:], item["byte_length"],
            "ready", metadata(item["metadata"]),
        )
    if value["inputs"] != snapshot(document, assets)["inputs"]:
        raise ValueError
    return compile_snapshot(document, assets)


def safe_error(error, stage=None):
    code = error.code if error.code in _SAFE_MESSAGES else "internal"
    stage = stage or (error.stage if error.stage in STAGES else "worker")
    result = _fail(code, stage, retryable=bool(error.retryable)).as_dict()
    # Worker exception fields and messages are never copied into the journal.
    result["field"] = None
    if stage == "recovery" and code == "internal":
        result["message"] = "导出任务已中断，不会自动重新渲染。"
        result["retryable"] = False
    return result


def validate_error(value):
    if value is None:
        return
    keys(value, {"code", "stage", "message", "retryable", "field"})
    if (
        value["code"] not in _SAFE_MESSAGES or value["stage"] not in STAGES
        or type(value["retryable"]) is not bool or value["field"] is not None
    ):
        raise ValueError
    expected = safe_error(_fail(value["code"], value["stage"], retryable=value["retryable"]))
    if value != expected:
        raise ValueError


def validate(data, path, owner, *, plan):
    if data.get("owner") != owner:
        raise _fail("forbidden", "ownership")
    if plan:
        keys(data, PLAN_VIEW | {"owner", "snapshot"})
        identity(data["plan_id"], PLAN_ID)
        if data["plan_id"] != path.stem:
            raise ValueError
    else:
        keys(data, JOB_KEYS)
        identity(data["plan_id"], PLAN_ID)
        identity(data["idempotency_key"], IDEMPOTENCY)
        keys(data["view"], VIEW_KEYS)
        view = data["view"]
        identity(view["job_id"], JOB_ID)
        if (
            view["job_id"] != path.stem or view["operation"] != "export" or view["state"] not in STATES
            or view["stage"] not in STAGES or view["progress"] is not None
            or view["request_id"] != data["idempotency_key"]
            or type(view["asset_ids"]) is not list
        ):
            raise ValueError
        if schema.timestamp(view["updated_at"]) < schema.timestamp(view["created_at"]):
            raise ValueError
        validate_error(data["error"])
        if data["outcome"] not in TERMINAL | {None}:
            raise ValueError
        if view["state"] in {"failed", "interrupted"} and data["error"] is None:
            raise ValueError
        if view["state"] == "succeeded" and (data["output"] is None or data["error"] is not None):
            raise ValueError
        if view["state"] in TERMINAL and data["outcome"] != view["state"]:
            raise ValueError
        stage = data["staging"]
        keys(stage, {"directory", "device", "inode", "files"})
        identity(stage["directory"], STAGE)
        if (
            type(stage["device"]) is not int or type(stage["inode"]) is not int
            or stage["device"] < 0 or stage["inode"] < 0 or stage["files"] != list(STAGING_FILES)
        ):
            raise ValueError
    if type(data["contract_version"]) is not int or data["contract_version"] != 1:
        raise ValueError
    spec = validate_snapshot(data["snapshot"])
    identity(data["snapshot_sha256"], DIGEST)
    if digest(data["snapshot"]) != data["snapshot_sha256"]:
        raise ValueError
    document = data["snapshot"]["document"]
    if plan:
        created, expires = schema.timestamp(data["created_at"]), schema.timestamp(data["expires_at"])
        if (
            expires - created != timedelta(minutes=15)
            or data["project_id"] != document["project_id"]
            or type(data["project_revision"]) is not int or data["project_revision"] != document["revision"]
            or data["output_profile"] != document["output_profile"]
            or type(data["duration_us"]) is not int or data["duration_us"] != spec.duration_us
            or type(data["has_audio"]) is not bool or data["has_audio"] != spec.has_audio
            or data["warnings"] != list(spec.warnings)
        ):
            raise ValueError
    else:
        if view["project_id"] != document["project_id"]:
            raise ValueError
        output = data["output"]
        if output is not None:
            keys(output, {"asset_id", "byte_length", "content_sha256", "metadata"})
            if output["asset_id"] != "ast_" + view["job_id"][4:]:
                raise ValueError
            identity(output["content_sha256"], DIGEST)
            if type(output["byte_length"]) is not int or not 0 < output["byte_length"] < 256 * 1024**2:
                raise ValueError
            info = metadata(output["metadata"])
            if (
                not valid_export_metadata(info) or (info.width, info.height) != (spec.width, spec.height)
                or info.audio_streams != int(spec.has_audio)
                or abs(info.duration_us - spec.frames * US // FPS) > 2000
            ):
                raise ValueError
        if view["asset_ids"] != ([output["asset_id"]] if output else []):
            raise ValueError
        pub = data["publication"]
        if pub is not None:
            keys(pub, {"state", "asset_id", "library_item_id", "digest", "byte_length"})
            if (
                output is None or pub["state"] not in {"pending", "complete"}
                or pub["asset_id"] != output["asset_id"]
                or pub["library_item_id"] != "genbox_" + view["job_id"][4:]
                or pub["digest"] != output["content_sha256"]
                or type(pub["byte_length"]) is not int or pub["byte_length"] != output["byte_length"]
            ):
                raise ValueError
    if len(canonical(data)) > MAX_BYTES:
        raise ValueError
    return data


class Journal:
    def __init__(self, media):
        self.media = media
        self.plans = media.root / "jobs" / "export_plans"
        self.jobs = media.root / "jobs" / "exports"

    def path(self, identity_value, *, plan=False):
        try:
            identity(identity_value, PLAN_ID if plan else JOB_ID)
        except ValueError:
            raise _fail("invalid_request", "admission", field="plan_id" if plan else "job_id") from None
        root = self.plans if plan else self.jobs
        path = root / (identity_value + ".json")
        self.media._assert_confined(path, root)
        return path

    def read(self, path, owner):
        plan = path.parent == self.plans
        root = self.plans if plan else self.jobs
        self.media._assert_confined(path, root)
        try:
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(path, flags | getattr(os, "O_NONBLOCK", 0))
            with os.fdopen(fd, "rb") as handle:
                info = os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
                    raise ValueError
                raw = handle.read(MAX_BYTES + 1)
            data = json.loads(raw, object_pairs_hook=schema._unique_pairs, parse_constant=schema._reject_constant)
            if type(data) is not dict:
                raise ValueError
            return validate(data, path, owner, plan=plan)
        except FileNotFoundError:
            raise _fail("not_found", "lookup") from None
        except MediaIngestError:
            raise
        except (ValueError, TypeError, KeyError, OSError, RecursionError):
            raise _fail("internal", "lookup") from None

    def write(self, path, data):
        plan = path.parent == self.plans
        root = self.plans if plan else self.jobs
        try:
            validate(data, path, data["owner"], plan=plan)
        except (ValueError, TypeError, KeyError, RecursionError):
            raise _fail("internal", "publish") from None
        self.media._ensure_directory(root)
        self.media._assert_confined(path, root)
        temporary = root / (".export-" + uuid.uuid4().hex + ".tmp")
        replaced = False
        issued = None
        try:
            with temporary.open("xb") as handle:
                issued = os.fstat(handle.fileno())
                handle.write(canonical(data))
                handle.flush()
                os.fsync(handle.fileno())
            self.media._assert_confined(temporary, root)
            info = temporary.lstat()
            if (info.st_dev, info.st_ino, info.st_nlink) != (issued.st_dev, issued.st_ino, 1):
                raise _fail("cleanup_pending", "cleanup", retryable=True)
            self.media._assert_confined(path, root)
            os.replace(temporary, path)
            replaced = True
            sync_directory(root)
        except OSError:
            raise _fail("conflict" if replaced else "disk_space", "publish", retryable=not replaced) from None
        finally:
            self.media._assert_confined(temporary, root)
            try:
                if issued is not None and temporary.exists():
                    info = temporary.lstat()
                    if (info.st_dev, info.st_ino, info.st_nlink) != (issued.st_dev, issued.st_ino, 1):
                        raise _fail("cleanup_pending", "cleanup", retryable=True)
                    temporary.unlink()
            except OSError:
                raise _fail("cleanup_pending", "cleanup", retryable=True) from None


def sync_directory(path):
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
