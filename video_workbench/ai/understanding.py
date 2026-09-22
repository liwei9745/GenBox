"""UA-1 offline understanding protocol; no HTTP client, credentials or registry.

The documented single-text REST subset can be parsed offline. Only explicit
local fixtures supply suggestion text to the existing fixture runner.
"""

import base64
from contextlib import contextmanager
import hashlib
import json
import os
import stat
import threading
import time
from types import MethodType

from . import records as r
from .admission import controlled_profile
from .contracts import AIContractError
from .presets import PROPERTIES, validate_edits, validate_preset_shape
from .runner import AIRunner, FixtureCallbacks, FixtureReceipt
from .validation import text
from ..media import MediaIngestError
from ..projects import schema


MODEL = "gemini-3.8-flash"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
ADAPTER = "ua1_understanding_fixture"
REVISION = 2
MAX_SOURCE = 8 * 1024 * 1024
MAX_REQUEST = 12 * 1024 * 1024
MAX_RESPONSE = 256 * 1024
MAX_SECONDS = 60
FIELDS = "target_description ambiguity changes preserve unresolved"


def _reject():
    raise AIContractError("invalid_input", "understanding")


def output_schema():
    def string(length):
        return {"type": "string", "minLength": 1, "maxLength": length}

    def edits(change):
        props = {
            "target": string(256),
            "property": {"type": "string", "enum": sorted(PROPERTIES - {"audio"})},
        }
        if change:
            props["instruction"] = string(2048)
        return {"type": "array", "maxItems": 16, "items": {
            "type": "object", "properties": props, "required": list(props),
            "additionalProperties": False,
        }}

    properties = {
        "target_description": {
            **string(8000), "description": "The requested edited visual result.",
        },
        "ambiguity": {"type": "string", "enum": ["none", "low", "medium", "high"]},
        "changes": {**edits(True), "description": "Requested visual changes grounded in user intent."},
        "preserve": {**edits(False), "description": "Visible elements the user wants preserved."},
        "unresolved": {"type": "array", "maxItems": 16, "items": string(512),
                       "description": "Uncertainty requiring human review."},
    }
    return {"type": "object", "properties": properties, "required": FIELDS.split(),
            "additionalProperties": False}


# Digest binds schema plus static behavior; it is disclosed in fixture evidence.
PROTOCOL_REF = "ua1_" + hashlib.sha256(r.canonical({
    "schema": output_schema(), "model": MODEL, "endpoint": ENDPOINT,
    "revision": REVISION, "mode": "static_inline_no_store",
    "limits": [MAX_SOURCE, MAX_REQUEST, MAX_RESPONSE, MAX_SECONDS],
    "response": "http200_completed_exact_model_one_model_output_one_text_no_errors_v1",
})).hexdigest()


def _json(raw, limit):
    if type(raw) is not bytes or not raw or len(raw) > limit:
        _reject()
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=schema._unique_pairs,
                           parse_constant=schema._reject_constant)
        r.canonical(value, limit=limit)
        return value
    except (ValueError, UnicodeError, RecursionError):
        _reject()


def parse_suggestion(raw, preset_id):
    """Parse already-extracted text, not a qualified Google response envelope."""
    value = _json(raw, r.MAX_RECORD_BYTES)
    r.keys(value, FIELDS)
    text(value["target_description"], "target_description", 8000)
    r.enum(value["ambiguity"], "none low medium high")
    changes, preserve = validate_edits(value["changes"], value["preserve"])
    validate_preset_shape(preset_id, changes)
    if any(item.property == "audio" for item in (*changes, *preserve)):
        _reject()
    r.array(value["unresolved"], 16)
    for item in value["unresolved"]:
        text(item, "unresolved", 512)
    return value


def _usage(value):
    """Validate bounded inert accounting metadata, then discard it."""
    totals = {
        "total_cached_tokens", "total_input_tokens", "total_output_tokens",
        "total_thought_tokens", "total_tokens", "total_tool_use_tokens",
    }
    modalities = {
        "cached_tokens_by_modality", "input_tokens_by_modality",
        "output_tokens_by_modality", "tool_use_tokens_by_modality",
    }
    if type(value) is not dict or value.keys() - totals - modalities - {"grounding_tool_count"}:
        _reject()
    for key, item in value.items():
        if key in totals:
            r.number(item, 0, 2**31 - 1)
            if key == "total_tool_use_tokens" and item != 0:
                _reject()
        elif key == "grounding_tool_count":
            if item != []:
                _reject()
        else:
            r.array(item, 16)
            if key == "tool_use_tokens_by_modality" and item:
                _reject()
            for count in item:
                r.keys(count, "modality tokens")
                r.enum(count["modality"], "text image audio video document")
                r.number(count["tokens"], 0, 2**31 - 1)


def parse_remote_response(raw, *, http_status, preset_id):
    """Parse a narrow v1beta REST envelope; no execution or acceptance authority.

    Source: official interactions.openapi.json, retrieved 2026-09-22.
    Only one model_output/text is supported. Known alternative steps, unknown
    fields and incomplete/error states fail closed, never select a last output.
    """
    try:
        if type(http_status) is not int or http_status != 200:
            _reject()
        value = _json(raw, MAX_RESPONSE)
        required = {"id", "model", "status", "steps"}
        optional = {"object", "created", "updated", "errors", "usage"}
        if type(value) is not dict or not required <= value.keys() or (
            value.keys() - required - optional
            or value["status"] != "completed" or value["model"] != MODEL
        ):
            _reject()
        text(value["id"], "interaction", 512)
        if "object" in value and value["object"] != "interaction":
            _reject()
        if "errors" in value and value["errors"] != []:
            _reject()
        for name in ("created", "updated"):
            if name in value:
                schema.timestamp(value[name])
        if "usage" in value:
            _usage(value["usage"])
        r.array(value["steps"], 1)
        if len(value["steps"]) != 1:
            _reject()
        step = value["steps"][0]
        r.keys(step, "type content")
        if step["type"] != "model_output":
            _reject()
        r.array(step["content"], 1)
        if len(step["content"]) != 1:
            _reject()
        content = step["content"][0]
        if type(content) is not dict or not {"type", "text"} <= content.keys() or (
            content.keys() - {"type", "text", "annotations"} or content["type"] != "text"
            or ("annotations" in content and content["annotations"] != [])
            or type(content["text"]) is not str
        ):
            _reject()
        # Metadata/remote IDs never enter the result or any error surface.
        return parse_suggestion(content["text"].encode("utf-8"), preset_id)
    except (AIContractError, MediaIngestError, ValueError, TypeError, KeyError,
            OverflowError, RecursionError):
        raise AIContractError("invalid_input", "understanding_response_protocol") from None


def build_request(context, source):
    """Pure bounded construction. Returned bytes are never sent by this module."""
    profile = context["profile"]
    binding = context["plan"]["binding"]
    if context["operation"] != "analysis" or (
        profile["operation"] != "video_understand"
        or profile["adapter_id"] != ADAPTER or profile["model_id"] != MODEL
        or profile["endpoint_revision"] != REVISION
        or profile["capability_revision"] != REVISION
        or (profile["evidence"]["level"] != "fixture" and not controlled_profile(profile))
        or PROTOCOL_REF not in profile["evidence"]["source_refs"]
        or binding["profile_digest"] != r.make_value("profile", profile)["digest"]
        or binding["references"] or binding["parameter_values"]
        or binding["provider_omissions"] or binding["output_policy_digest"] is not None
    ):
        _reject()
    compiled = context["compiled_instruction"]
    if r.make_value("compiled", compiled)["digest"] != binding["compiled_digest"]:
        _reject()
    instruction = _json(compiled.encode("utf-8"), 256 * 1024)
    r.keys(instruction, "operation user_instruction preset_id target_description changes preserve unresolved")
    if instruction["operation"] != "video_understand":
        _reject()
    if type(source) is not bytes or not 0 < len(source) <= MAX_SOURCE or (
        "sha256:" + hashlib.sha256(source).hexdigest() != binding["source"]["digest"]
    ):
        _reject()
    return r.canonical({
        "model": MODEL,
        "input": [{"type": "video", "data": base64.b64encode(source).decode("ascii"),
                   "mime_type": "video/mp4", "processing": "static"},
                  {"type": "text", "text": compiled}],
        "response_format": {"type": "text", "mime_type": "application/json",
                            "schema": output_schema()},
        "background": False, "stream": False, "store": False,
    }, limit=MAX_REQUEST)


def _file_identity(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or (
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
    ):
        _reject()
    # Windows stat/fstat disagree on ctime semantics; identity and content hash
    # must agree, while each handle's own metadata is checked before/after.
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


@contextmanager
def authorized_source(workflow, owner, context):
    """Use owned ingest facts and hash the same bounded bytes used in the request."""
    service = workflow.service
    source = context["plan"]["binding"]["source"]
    asset = service.asset(owner, source["asset_id"])
    meta = asset.metadata
    if asset.kind != "video" or asset.state != "ready" or (
        meta.format != "mp4" or meta.video_codec != "h264"
        or meta.video_streams != 1 or meta.audio_streams != 0 or meta.audio_codec is not None
        or not 0 < meta.duration_us <= 10_000_000
        or not 0 < meta.width <= 1920 or not 0 < meta.height <= 1080
        or not 0 < asset.byte_length <= MAX_SOURCE
        or source["source_in_us"] != 0 or source["source_out_us"] != meta.duration_us
        or source["digest"] != "sha256:" + asset.content_sha256
    ):
        _reject()
    path = service.media.assets_root / asset.asset_id / "original"
    service.media._assert_confined(path, service.media.assets_root)
    if asset.storage_path != path:
        _reject()
    with service.runtime.lease(path):
        before = _file_identity(path.lstat())
        with path.open("rb") as handle:
            if _file_identity(os.fstat(handle.fileno())) != before:
                _reject()
            data = handle.read(MAX_SOURCE + 1)
            if len(data) != asset.byte_length or (
                hashlib.sha256(data).hexdigest() != asset.content_sha256
                or _file_identity(os.fstat(handle.fileno())) != before
                or _file_identity(path.lstat()) != before
            ):
                _reject()
            # Ingest metadata belongs to this exact digest, not an untrusted DTO.
            yield data


class OfflineUnderstanding:
    """Explicit local suggestion fixture with no client_factory or network hook."""

    def __init__(self, workflow, owner, *, suggestion):
        if type(suggestion) is not bytes or len(suggestion) > r.MAX_RECORD_BYTES:
            _reject()
        self.workflow, self.owner = workflow, owner
        self._suggestion = suggestion
        self._prepared = {}
        self._lock = threading.RLock()
        self.submit_count = 0

    def _check(self, context, *, submitted):
        if type(self) is OfflineUnderstanding and context["profile"]["evidence"]["level"] != "fixture":
            _reject()
        runner = AIRunner(self.workflow, FixtureCallbacks(submit=self.submit))
        snapshot, task, submit, plan = runner._task(self.owner, context["task_id"])
        expected = runner._context(task["task_id"], snapshot, submit, plan)
        if context != expected or task["task_id"] not in self.workflow.service._ai_active or (
            task["state"] != ("submitted" if submitted else "queued")
            or task["cancel_requested"]
            or task["post_boundary"] != ("possible" if submitted else "not_reached")
        ):
            _reject()
        transport = self.workflow._value(snapshot, plan["binding"]["transport_policy_digest"],
                                         "transport_policy")
        if transport["media_delivery"] != "inline_post":
            _reject()
        return snapshot, task, submit, plan

    @contextmanager
    def prepare(self, context):
        from contextlib import ExitStack

        with ExitStack() as resources:
            with self.workflow._locked(self.owner):
                snapshot, _, submit, plan = self._check(context, submitted=False)
                runner = AIRunner(self.workflow, FixtureCallbacks(submit=self.submit))
                runner._check_boundary(self.owner, snapshot, submit, plan, resources)
                source = resources.enter_context(authorized_source(self.workflow, self.owner, context))
                request = build_request(context, source)
            identity = context["task_id"]
            with self._lock:
                if identity in self._prepared:
                    _reject()
                self._prepared[identity] = (r.digest(context), request, time.monotonic())
            try:
                yield
            finally:
                with self._lock:
                    self._prepared.pop(identity, None)

    def submit(self, context, uploaded):
        with self.workflow._locked(self.owner), self._lock:
            self._check(context, submitted=True)
            prepared = self._prepared.pop(context["task_id"], None)
            if uploaded is not None or prepared is None or prepared[0] != r.digest(context) or (
                time.monotonic() - prepared[2] > MAX_SECONDS
            ):
                _reject()
            # No function/factory supplied by the caller is invoked here.
            self.submit_count += 1
        preset = _json(context["compiled_instruction"].encode(), 256 * 1024)["preset_id"]
        try:
            value = parse_suggestion(self._suggestion, preset)
        except Exception:
            # Explicit fixture completion, but invalid output: runner owns failure.
            value = None
        return FixtureReceipt("complete", result=value)

    def callbacks(self):
        return FixtureCallbacks(submit=self.submit, prepare=self.prepare)


class AnalysisAuthority:
    """Explicit in-memory grants for one service/root and consent-bound task.

    This internal issuer is not an HTTP API or proof of account/budget approval.
    A future live runner must obtain separate external approval before issuing.
    No permit, factory or remote handle is persisted.
    """

    def __init__(self, workflow, owner):
        self.workflow, self.owner = workflow, owner
        self._grants = {}
        self._issued_consents = set()
        self._lock = threading.RLock()
        self._root()

    def _root(self):
        root = self.workflow.controlled_analysis_root
        if root is None or root != self.workflow.service.media.root.resolve(strict=True):
            _reject()
        return root

    def issue(self, task_id):
        with self.workflow._locked(self.owner), self._lock:
            runner = AIRunner(self.workflow, FixtureCallbacks(submit=lambda *_: None))
            snapshot, task, submit, plan = runner._task(self.owner, task_id)
            context = runner._context(task_id, snapshot, submit, plan)
            if not controlled_profile(context["profile"]) or (
                context["operation"] != "analysis" or task["state"] != "queued"
                or task["post_boundary"] != "not_reached" or task["cancel_requested"]
            ):
                _reject()
            return self._issue(submit["consent_id"], r.digest(plan), r.digest(context))

    def _issue(self, consent_id, plan_digest, context_digest=None):
        if consent_id in self._issued_consents:
            _reject()
        token = object()
        self._grants[token] = {
            "consent_id": consent_id, "plan_digest": plan_digest,
            "context_digest": context_digest, "root": self._root(),
            "issued": time.monotonic(),
        }
        self._issued_consents.add(consent_id)
        return token

    def issue_consent(self, consent_id):
        """Arm one reviewed consent before dispatcher creates its durable task."""
        from contextlib import ExitStack

        with self.workflow._locked(self.owner), self._lock, ExitStack() as resources:
            snapshot, consent = self.workflow._locate(
                self.owner, "consents", "consent_id", consent_id,
            )
            _, plan = self.workflow._locate_plan(self.owner, consent["plan"])
            profile = self.workflow._value(snapshot, plan["binding"]["profile_digest"], "profile")
            if consent["plan"]["operation"] != "analysis" or not controlled_profile(profile) or any(
                item["consent_id"] == consent_id for item in snapshot["submits"]
            ):
                _reject()
            self.workflow._revalidate(self.owner, snapshot, plan, resources)
            return self._issue(consent_id, r.digest(plan))

    def check(self, context, token, *, consume=False):
        with self._lock:
            grant = self._grants.get(token)
            if grant is None or grant["root"] != self._root() or (
                time.monotonic() - grant["issued"] > MAX_SECONDS
            ):
                _reject()
            runner = AIRunner(self.workflow, FixtureCallbacks(submit=lambda *_: None))
            snapshot, task, submit, plan = runner._task(self.owner, context["task_id"])
            if submit["consent_id"] != grant["consent_id"] or (
                r.digest(plan) != grant["plan_digest"]
                or context != runner._context(task["task_id"], snapshot, submit, plan)
                or task["state"] not in {"queued", "submitted"}
                or task["cancel_requested"]
            ):
                _reject()
            digest = r.digest(context)
            if grant["context_digest"] is not None and grant["context_digest"] != digest:
                _reject()
            grant["context_digest"] = digest
            if consume:
                del self._grants[token]


class ControlledUnderstanding(OfflineUnderstanding):
    """Allowlisted synchronous hook; no default client or credential reader.

    A supplied factory is trusted server code. It is invoked only after the
    durable task boundary and single-use grant, and returns a callable accepting
    request bytes and returning (HTTP status, bounded REST bytes).
    Offline tests supply synthetic callbacks and deny all socket connections.
    """

    def __init__(self, authority, permit, *, client_factory):
        if type(authority) is not AnalysisAuthority or not callable(client_factory):
            _reject()
        super().__init__(authority.workflow, authority.owner, suggestion=b"{}")
        self.authority, self.permit = authority, permit
        self._client_factory = client_factory

    def admit(self, workflow, owner, context):
        if workflow is not self.workflow or owner != self.owner or (
            not controlled_profile(context["profile"]) or context["operation"] != "analysis"
        ):
            _reject()
        self.authority.check(context, self.permit)

    @contextmanager
    def prepare(self, context):
        self.admit(self.workflow, self.owner, context)
        with super().prepare(context):
            yield

    def submit(self, context, uploaded):
        with self.workflow._locked(self.owner), self._lock:
            snapshot, _, submit, plan = self._check(context, submitted=True)
            from contextlib import ExitStack
            with ExitStack() as resources:
                AIRunner(self.workflow, self.callbacks())._check_boundary(
                    self.owner, snapshot, submit, plan, resources,
                )
            prepared = self._prepared.pop(context["task_id"], None)
            if uploaded is not None or prepared is None or prepared[0] != r.digest(context) or (
                time.monotonic() - prepared[2] > MAX_SECONDS
            ):
                _reject()
            self.authority.check(context, self.permit, consume=True)
            self.submit_count += 1
        # No injected code is invoked until both durable and in-memory checks pass.
        client = self._client_factory()
        status, raw = client(prepared[1])
        # A late synchronous return cannot be accepted. Blocking I/O deadlines
        # still belong to the separately qualified future transport.
        if time.monotonic() - prepared[2] > MAX_SECONDS:
            _reject()
        preset = _json(context["compiled_instruction"].encode(), 256 * 1024)["preset_id"]
        result = parse_remote_response(raw, http_status=status, preset_id=preset)
        return FixtureReceipt("complete", result=result)


def admit_callbacks(workflow, owner, context, callbacks):
    """Prevent direct runner/dispatcher or fixture callback bypass."""
    adapter = callbacks.submit.__self__ if type(callbacks.submit) is MethodType else None
    controlled = context["profile"]["evidence"]["level"] != "fixture"
    if not controlled:
        if adapter is not None:
            from .controlled_edit import ControlledOmniEdit
            if type(adapter) in {ControlledUnderstanding, ControlledOmniEdit}:
                _reject()
        return
    from .admission import controlled_edit_profile
    if controlled_edit_profile(context["profile"]):
        from .controlled_edit import ControlledOmniEdit
        if type(adapter) is not ControlledOmniEdit or any(
            type(hook) is not MethodType or hook.__self__ is not adapter or hook.__func__ is not method
            for hook, method in (
                (callbacks.prepare, ControlledOmniEdit.prepare),
                (callbacks.upload, ControlledOmniEdit.upload),
                (callbacks.submit, ControlledOmniEdit.submit),
                (callbacks.download, ControlledOmniEdit.download),
            )
        ) or callbacks.poll is not None:
            _reject()
        ControlledOmniEdit.admit(adapter, workflow, owner, context)
        return
    if type(adapter) is not ControlledUnderstanding or (
        callbacks.submit.__func__ is not ControlledUnderstanding.submit
        or type(callbacks.prepare) is not MethodType
        or callbacks.prepare.__self__ is not adapter
        or callbacks.prepare.__func__ is not ControlledUnderstanding.prepare
        or any(hook is not None for hook in (callbacks.upload, callbacks.poll, callbacks.download))
    ):
        _reject()
    ControlledUnderstanding.admit(adapter, workflow, owner, context)
