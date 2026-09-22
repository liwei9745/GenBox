"""Private W3-2 canonical records; no transport or execution authority."""

from copy import deepcopy
from datetime import timedelta
from fractions import Fraction
import hashlib
import json
import math
import re

from . import validation as v
from .contracts import AIContractError, EditIntent
from .intents import validate_intent_fields
from .presets import compile_review, validate_edits, validate_preset_shape
from ..media.ingest import _fail, _SAFE_MESSAGES
from ..projects import schema


MAX_RECORD_BYTES = 65536
MAX_SNAPSHOT_BYTES = 32 * 1024 * 1024
MAX_RECORDS = 2048
MAX_ROOT_BYTES = 256 * 1024 * 1024
MAX_PROJECTS = 128
MAX_INTEGER = 2**53 - 1
MEDIA_RESERVATION = 512 * 1024 * 1024 + 16384
TASK_RESERVATION = 1024 * 1024
ACCEPT_RESERVATION = 256 * 1024
TERMINAL = frozenset({
    "completed", "failed", "cancelled", "upload_unknown",
    "submission_unknown", "interrupted",
})
STATES = TERMINAL | {"queued", "uploading", "submitted", "polling", "downloading"}
COLLECTIONS = (
    "values", "instructions", "analyses", "results", "edit_plans", "consents",
    "submits", "tasks", "materializations", "candidates", "acceptances",
    "metadata_reservations",
)
FIELDS = {
    "instructions": "record_version instruction_id revision project_id clip_id preset_id "
                    "user_instruction target_description target_origin changes preserve unresolved "
                    "accepted_analysis created_at",
    "analyses": "record_version analysis_id revision binding created_at expires_at",
    "results": "record_version analysis_id result_revision plan task_id target_description "
               "ambiguity changes preserve unresolved created_at expires_at",
    "edit_plans": "record_version edit_plan_id revision binding intent_digest created_at expires_at",
    "consents": "record_version consent_id plan authorized_actions created_at expires_at",
    "submits": "record_version submit_id task_id consent_id plan idempotency_key created_at",
    "tasks": "record_version task_id revision submit_id state upload_boundary post_boundary "
             "result_ref cancel_requested reason_code created_at updated_at",
    "materializations": "record_version task_id revision candidate_id asset_id state reserved_bytes "
                        "stage_identity original_identity manifest_identity digest byte_length "
                        "created_at updated_at",
    "candidates": "record_version candidate_id revision task_id plan asset_id digest facts "
                  "disposition acceptance_id created_at updated_at",
    "acceptances": "record_version acceptance_id candidate_id candidate_revision "
                   "source_project_id source_project_revision source_project_digest plan_digest "
                   "destination_project_id destination_snapshot_digest state created_at updated_at",
    "metadata_reservations": "operation_id reserved_bytes reserved_records",
}
IDENTITIES = {
    "instructions": ("instruction_id", "revision"),
    "analyses": ("analysis_id",), "results": ("analysis_id",),
    "edit_plans": ("edit_plan_id",), "consents": ("consent_id",),
    "submits": ("submit_id",), "tasks": ("task_id",),
    "materializations": ("task_id",), "candidates": ("candidate_id",),
    "acceptances": ("acceptance_id",), "metadata_reservations": ("operation_id",),
    "values": ("digest",),
}


def invalid():
    raise _fail("invalid_request", "admission", field="ai_record")


def _tree(value, depth=0):
    if depth > 32:
        invalid()
    if value is None or type(value) in (bool, int):
        return
    if type(value) is float:
        if not math.isfinite(value):
            invalid()
    elif type(value) is str:
        if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
            invalid()
    elif type(value) is list:
        for item in value:
            _tree(item, depth + 1)
    elif type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                invalid()
            _tree(key, depth + 1)
            _tree(item, depth + 1)
    else:
        invalid()


def canonical(value, limit=MAX_SNAPSHOT_BYTES):
    try:
        _tree(value)
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False,
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(raw) > limit:
            invalid()
        return raw
    except (TypeError, ValueError, OverflowError, RecursionError):
        invalid()


def decode(raw):
    try:
        if type(raw) is not bytes or len(raw) > MAX_SNAPSHOT_BYTES:
            invalid()
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=schema._unique_pairs,
                           parse_constant=schema._reject_constant)
        if canonical(value) != raw:
            invalid()
        return value
    except (ValueError, TypeError, RecursionError, UnicodeError):
        invalid()


def digest(value):
    return "sha256:" + hashlib.sha256(canonical(value)).hexdigest()


def keys(value, names):
    if type(value) is not dict or set(value) != set(names.split()):
        invalid()


def number(value, minimum=1, maximum=MAX_INTEGER):
    if type(value) is not int or not minimum <= value <= maximum:
        invalid()


def enum(value, options):
    if type(value) is not str or value not in options.split():
        invalid()


def identity(value, prefix):
    if type(value) is not str or not re.fullmatch(prefix + r"_[a-f0-9]{32}", value):
        invalid()


def hash_id(value):
    if type(value) is not str or not re.fullmatch(r"sha256:[a-f0-9]{64}", value):
        invalid()


def asset_id(value):
    v.identifier(value, "asset_id", r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")


def array(value, maximum):
    if type(value) is not list or len(value) > maximum:
        invalid()


def _dates(raw):
    for field in ("created_at", "updated_at", "expires_at"):
        if field in raw:
            schema.timestamp(raw[field])
    if "updated_at" in raw and schema.timestamp(raw["updated_at"]) < schema.timestamp(raw["created_at"]):
        invalid()
    if "expires_at" in raw and schema.timestamp(raw["expires_at"]) <= schema.timestamp(raw["created_at"]):
        invalid()


def _source(raw):
    keys(raw, "asset_id digest source_in_us source_out_us")
    asset_id(raw["asset_id"])
    hash_id(raw["digest"])
    number(raw["source_in_us"], 0)
    number(raw["source_out_us"])
    if not 0 < raw["source_out_us"] - raw["source_in_us"] <= 120_000_000:
        invalid()


def _instruction_ref(raw):
    keys(raw, "instruction_id revision")
    identity(raw["instruction_id"], "int")
    number(raw["revision"])


def _plan_ref(raw):
    keys(raw, "operation plan_id revision digest")
    enum(raw["operation"], "analysis edit")
    identity(raw["plan_id"], "ana" if raw["operation"] == "analysis" else "edit")
    number(raw["revision"], 1, 1)
    hash_id(raw["digest"])


def _binding(raw):
    keys(raw, "project_id expected_project_revision clip_id instruction source references "
         "profile_digest parameter_values provider_omissions compiled_digest disclosure_digest "
         "output_policy_digest transport_policy_digest")
    identity(raw["project_id"], "prj")
    number(raw["expected_project_revision"])
    asset_id(raw["clip_id"])
    _instruction_ref(raw["instruction"])
    _source(raw["source"])
    array(raw["references"], 8)
    seen = {raw["source"]["asset_id"]}
    for ref in raw["references"]:
        keys(ref, "asset_id digest role")
        asset_id(ref["asset_id"])
        hash_id(ref["digest"])
        enum(ref["role"], "reference_image reference_video")
        if ref["asset_id"] in seen:
            invalid()
        seen.add(ref["asset_id"])
    if type(raw["parameter_values"]) is not dict or len(raw["parameter_values"]) > 32:
        invalid()
    array(raw["provider_omissions"], 32)
    if any(type(item) is not str for item in raw["provider_omissions"]) or (
        len(set(raw["provider_omissions"])) != len(raw["provider_omissions"])
    ):
        invalid()
    for field in ("profile_digest", "compiled_digest", "disclosure_digest", "transport_policy_digest"):
        hash_id(raw[field])
    if raw["output_policy_digest"] is not None:
        hash_id(raw["output_policy_digest"])


def _edits(raw, *, preset=True):
    v.text(raw["target_description"], "target_description", 8000, empty=preset)
    changes, _ = validate_edits(raw["changes"], raw["preserve"])
    array(raw["unresolved"], 16)
    for item in raw["unresolved"]:
        v.text(item, "unresolved", 512)
    if preset:
        validate_preset_shape(raw["preset_id"], changes)


def _ratio(raw, *, fps=False):
    keys(raw, "num den")
    number(raw["num"], maximum=60000 if fps else MAX_INTEGER)
    number(raw["den"], maximum=60000 if fps else MAX_INTEGER)
    ratio = Fraction(raw["num"], raw["den"])
    if fps and (not 1 <= ratio <= 60 or math.gcd(raw["num"], raw["den"]) != 1):
        invalid()


def _audio(raw, *, facts=False):
    if raw is None:
        return
    keys(raw, "codec sample_rate_hz channels" + (
        " channel_layout duration_us sample_count pcm_format pcm_digest" if facts else ""))
    enum(raw["codec"], "aac opus vorbis")
    number(raw["sample_rate_hz"], 8000, 96000)
    number(raw["channels"], 1, 2)
    if facts:
        enum(raw["channel_layout"], "mono stereo")
        if (raw["channel_layout"] == "mono") != (raw["channels"] == 1):
            invalid()
        number(raw["duration_us"], maximum=120_000_000 + 2000)
        number(raw["sample_count"], maximum=120 * 96000 + 192)
        enum(raw["pcm_format"], "f64le")
        hash_id(raw["pcm_digest"])


def _container(mime, codec, audio):
    enum(mime, "video/mp4 video/webm")
    if codec not in ({"h264"} if mime == "video/mp4" else {"vp8", "vp9"}):
        invalid()
    if audio is not None and audio["codec"] not in (
        {"aac"} if mime == "video/mp4" else {"opus", "vorbis"}
    ):
        invalid()


def _output_policy(raw):
    keys(raw, "policy_version profile_digest mime_type container video_codec pixel_format "
         "canvas fps expected_duration_us audio_policy audio canvas_binding evidence_level")
    number(raw["policy_version"], 1, 1)
    hash_id(raw["profile_digest"])
    enum(raw["evidence_level"], "fixture documented live_scoped")
    enum(raw["pixel_format"], "yuv420p")
    keys(raw["canvas"], "width height")
    number(raw["canvas"]["width"], maximum=1920)
    number(raw["canvas"]["height"], maximum=1080)
    _ratio(raw["fps"], fps=True)
    number(raw["expected_duration_us"], maximum=120_000_000)
    _audio(raw["audio"])
    _container(raw["mime_type"], raw["video_codec"], raw["audio"])
    if raw["container"] != raw["mime_type"].split("/")[1]:
        invalid()
    enum(raw["audio_policy"], "preserve_source use_generated silent")
    if raw["audio_policy"] == "silent" and raw["audio"] is not None or (
        raw["audio_policy"] == "use_generated" and raw["audio"] is None
    ):
        invalid()
    binding = raw["canvas_binding"]
    keys(binding, "mode parameter_keys")
    enum(binding["mode"], "preserve fixed parameterized")
    array(binding["parameter_keys"], 32)
    for name in binding["parameter_keys"]:
        v.identifier(name, "parameters", r"[a-zA-Z_][a-zA-Z0-9_]{0,63}")
    if len(set(binding["parameter_keys"])) != len(binding["parameter_keys"]) or (
        bool(binding["parameter_keys"]) != (binding["mode"] == "parameterized")
    ):
        invalid()


def _facts(raw):
    keys(raw, "mime_type byte_length duration_us width height video_codec pixel_format fps time_base "
         "frame_count first_pts_us last_frame_end_us max_cadence_error_us audio")
    number(raw["byte_length"], maximum=512 * 1024 * 1024)
    number(raw["duration_us"], maximum=120_000_000 + 2000)
    number(raw["width"], maximum=1920)
    number(raw["height"], maximum=1080)
    enum(raw["pixel_format"], "yuv420p")
    _ratio(raw["fps"], fps=True)
    _ratio(raw["time_base"])
    number(raw["frame_count"], maximum=7202)
    number(raw["first_pts_us"], -MAX_INTEGER)
    number(raw["last_frame_end_us"])
    number(raw["max_cadence_error_us"], 0)
    _audio(raw["audio"], facts=True)
    _container(raw["mime_type"], raw["video_codec"], raw["audio"])


def _value(kind, value):
    enum(kind, "profile intent compiled output_policy transport_policy project_snapshot")
    limit = 256 * 1024 if kind == "compiled" else (
        schema.MAX_PROJECT_BYTES if kind == "project_snapshot" else MAX_RECORD_BYTES)
    canonical(value, limit)
    if kind == "profile":
        v.validate_profile(value)
    elif kind == "intent":
        v.record(value, EditIntent, "intent")
        # Its exact semantic validation requires the separately stored profile.
    elif kind == "compiled":
        if type(value) is not str or not value.strip():
            invalid()
    elif kind == "project_snapshot":
        schema.validate(value)
    elif kind == "output_policy":
        _output_policy(value)
    else:
        keys(value, "policy_version profile_digest media_delivery evidence_level")
        number(value["policy_version"], 1, 1)
        hash_id(value["profile_digest"])
        enum(value["media_delivery"], "none inline_post separate_upload")
        enum(value["evidence_level"], "fixture documented live_scoped")


def make_value(kind, value):
    try:
        _value(kind, value)
        content = {"kind": kind, "value": deepcopy(value)}
        return {"digest": digest(content), "content": content}
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        invalid()


def validate_record(collection, raw):
    try:
        if collection == "values":
            keys(raw, "digest content")
            keys(raw["content"], "kind value")
            if make_value(raw["content"]["kind"], raw["content"]["value"]) != raw:
                invalid()
            return deepcopy(raw)
        if collection not in FIELDS:
            invalid()
        canonical(raw, MAX_RECORD_BYTES)
        keys(raw, FIELDS[collection])
        if collection == "metadata_reservations":
            if type(raw["operation_id"]) is not str or not re.fullmatch(
                r"(?:task|acc)_[a-f0-9]{32}", raw["operation_id"]
            ):
                invalid()
            task = raw["operation_id"].startswith("task_")
            number(raw["reserved_bytes"], 0, TASK_RESERVATION if task else ACCEPT_RESERVATION)
            number(raw["reserved_records"], 0, 16 if task else 4)
            return deepcopy(raw)
        number(raw["record_version"], 1, 1)
        for name, prefix in (("instruction_id", "int"), ("project_id", "prj"),
                             ("analysis_id", "ana"), ("edit_plan_id", "edit"),
                             ("consent_id", "con"), ("submit_id", "sub"), ("task_id", "task"),
                             ("candidate_id", "cand"), ("source_project_id", "prj"),
                             ("destination_project_id", "prj"), ("idempotency_key", "idem")):
            if name in raw:
                identity(raw[name], prefix)
        for name in ("revision", "result_revision", "candidate_revision", "source_project_revision"):
            if name in raw:
                number(raw[name])
        if "acceptance_id" in raw and raw["acceptance_id"] is not None:
            identity(raw["acceptance_id"], "acc")
        _dates(raw)
        if "plan" in raw:
            _plan_ref(raw["plan"])
        if collection == "instructions":
            asset_id(raw["clip_id"])
            v.text(raw["user_instruction"], "user_instruction", 8000)
            _edits(raw)
            enum(raw["target_origin"], "manual analysis_reviewed")
            acceptance = raw["accepted_analysis"]
            if raw["target_origin"] == "manual":
                if acceptance is not None:
                    invalid()
            else:
                keys(acceptance, "analysis_id result_revision plan_digest input_instruction_revision "
                     "output_instruction_revision accepted_at")
                identity(acceptance["analysis_id"], "ana")
                hash_id(acceptance["plan_digest"])
                for name in ("result_revision", "input_instruction_revision", "output_instruction_revision"):
                    number(acceptance[name])
                schema.timestamp(acceptance["accepted_at"])
                if acceptance["output_instruction_revision"] != raw["revision"] or (
                    acceptance["input_instruction_revision"] + 1 != raw["revision"]
                ):
                    invalid()
        elif collection in {"analyses", "edit_plans"}:
            number(raw["revision"], 1, 1)
            _binding(raw["binding"])
            if schema.timestamp(raw["expires_at"]) - schema.timestamp(raw["created_at"]) != timedelta(minutes=15):
                invalid()
            if collection == "edit_plans":
                hash_id(raw["intent_digest"])
        elif collection == "results":
            number(raw["result_revision"], 1, 1)
            _edits(raw, preset=False)
            enum(raw["ambiguity"], "none low medium high")
            if schema.timestamp(raw["expires_at"]) - schema.timestamp(raw["created_at"]) != timedelta(hours=24):
                invalid()
        elif collection == "consents":
            if raw["authorized_actions"] not in (["submit"], ["upload", "submit"]):
                invalid()
            if schema.timestamp(raw["expires_at"]) - schema.timestamp(raw["created_at"]) > timedelta(minutes=5):
                invalid()
        elif collection == "tasks":
            enum(raw["state"], " ".join(STATES))
            enum(raw["upload_boundary"], "none possible confirmed")
            enum(raw["post_boundary"], "not_reached possible confirmed")
            if type(raw["cancel_requested"]) is not bool:
                invalid()
            if raw["reason_code"] is not None and (
                type(raw["reason_code"]) is not str or raw["reason_code"] not in _SAFE_MESSAGES
            ):
                invalid()
            result = raw["result_ref"]
            if result is not None:
                keys(result, "kind id revision")
                enum(result["kind"], "analysis candidate")
                identity(result["id"], "ana" if result["kind"] == "analysis" else "cand")
                number(result["revision"], 1, 1)
            if (raw["state"] == "completed" and result is None) or (
                result is not None and raw["state"] not in {"completed", "failed"}
            ):
                invalid()
        elif collection == "materializations":
            asset_id(raw["asset_id"])
            enum(raw["state"], "reserved staging published quarantined released")
            number(raw["reserved_bytes"], 0, MEDIA_RESERVATION)
            for field in ("stage_identity", "original_identity", "manifest_identity"):
                if raw[field] is not None:
                    keys(raw[field], "device inode")
                    for item in raw[field].values():
                        if type(item) is not str or not re.fullmatch(r"[a-f0-9]{1,32}", item):
                            invalid()
            if (raw["digest"] is None) != (raw["byte_length"] is None):
                invalid()
            if raw["digest"] is not None:
                hash_id(raw["digest"])
                number(raw["byte_length"], maximum=512 * 1024 * 1024)
            if raw["state"] == "published" and (
                raw["digest"] is None or raw["reserved_bytes"] != 0
                or any(raw[name] is None for name in ("stage_identity", "original_identity", "manifest_identity"))
            ):
                invalid()
            if raw["state"] == "released" and raw["reserved_bytes"] != 0:
                invalid()
        elif collection == "candidates":
            asset_id(raw["asset_id"])
            hash_id(raw["digest"])
            _facts(raw["facts"])
            enum(raw["disposition"], "private accepted discarded mismatch")
            if (raw["acceptance_id"] is not None) != (raw["disposition"] == "accepted"):
                invalid()
        elif collection == "acceptances":
            identity(raw["acceptance_id"], "acc")
            for field in ("source_project_digest", "plan_digest", "destination_snapshot_digest"):
                hash_id(raw[field])
            enum(raw["state"], "prepared completed interrupted conflict")
        return deepcopy(raw)
    except (AIContractError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        invalid()


def empty_snapshot(project_id):
    identity(project_id, "prj")
    return dict(store_version=1, project_id=project_id, store_revision=0,
                **{name: [] for name in COLLECTIONS})


def _equal(left, right):
    # Ordinary Python equality conflates 1, 1.0, and True.
    return canonical(left) == canonical(right)


def _closure(data, indexes):
    def value(ref, kind):
        item = indexes["values"][ref]["content"]
        if item["kind"] != kind:
            invalid()
        return item["value"]

    def plan(ref):
        result = indexes["analyses" if ref["operation"] == "analysis" else "edit_plans"][ref["plan_id"]]
        if result["revision"] != ref["revision"] or digest(result) != ref["digest"]:
            invalid()
        return result

    def instruction(ref):
        return indexes["instructions"][(ref["instruction_id"], ref["revision"])]

    project = data["project_id"]
    heads = {}
    for item in data["instructions"]:
        if item["project_id"] != project:
            invalid()
        heads.setdefault(item["instruction_id"], []).append(item["revision"])
    if any(sorted(items) != list(range(1, len(items) + 1)) for items in heads.values()):
        invalid()
    for item in data["values"]:
        kind, raw = item["content"]["kind"], item["content"]["value"]
        if kind in {"transport_policy", "output_policy"}:
            profile = value(raw["profile_digest"], "profile")
            from .admission import output_matches, transport_matches
            if (kind == "output_policy" and not output_matches(profile, raw)) or (
                kind == "transport_policy" and not transport_matches(profile, raw)
            ):
                invalid()
        elif kind == "intent":
            profiles = [entry["content"]["value"] for entry in data["values"]
                        if entry["content"]["kind"] == "profile" and
                        entry["content"]["value"]["profile_id"] == raw["profile_id"] and
                        entry["content"]["value"]["capability_revision"] == raw["capability_revision"]]
            if not profiles:
                invalid()
            # Plan closure below resolves its one exact whole-profile digest.
            valid = False
            for profile in profiles:
                try:
                    validate_intent_fields(raw, profile)
                    valid = True
                    break
                except AIContractError:
                    pass
            if not valid:
                invalid()
    for collection in ("analyses", "edit_plans"):
        for item in data[collection]:
            binding = item["binding"]
            ins = instruction(binding["instruction"])
            if binding["project_id"] != project or ins["clip_id"] != binding["clip_id"]:
                invalid()
            profile_raw = value(binding["profile_digest"], "profile")
            profile = v.validate_profile(profile_raw)
            if profile.operation != ("video_understand" if collection == "analyses" else "video_edit"):
                invalid()
            params = v.validate_parameters(profile, binding["parameter_values"]).as_dict()
            if not _equal(params, {"values": binding["parameter_values"],
                                  "provider_omissions": binding["provider_omissions"]}):
                invalid()
            if digest(profile_raw["disclosure"]) != binding["disclosure_digest"]:
                invalid()
            transport = value(binding["transport_policy_digest"], "transport_policy")
            if transport["profile_digest"] != binding["profile_digest"]:
                invalid()
            compiled = value(binding["compiled_digest"], "compiled")
            if collection == "analyses":
                if binding["output_policy_digest"] is not None:
                    invalid()
                expected = {"operation": "video_understand", **{
                    key: ins[key] for key in ("user_instruction", "preset_id", "target_description",
                                              "changes", "preserve", "unresolved")}}
                if compiled != canonical(expected).decode("utf-8"):
                    invalid()
            else:
                intent = value(item["intent_digest"], "intent")
                clean = validate_intent_fields(intent, profile)
                for name in ("project_id", "expected_project_revision", "clip_id",
                             "source", "references", "parameter_values"):
                    if not _equal(intent[name], binding[name]):
                        invalid()
                if (intent["intent_id"], intent["revision"]) != (
                    ins["instruction_id"], ins["revision"]
                ):
                    invalid()
                for name in ("preset_id", "user_instruction", "target_description",
                             "target_origin", "changes", "preserve", "unresolved"):
                    if not _equal(intent[name], ins[name]):
                        invalid()
                if compiled != compile_review(clean, profile).final_instruction:
                    invalid()
                policy = value(binding["output_policy_digest"], "output_policy")
                if policy["profile_digest"] != binding["profile_digest"] or (
                    policy["expected_duration_us"] != binding["source"]["source_out_us"] -
                    binding["source"]["source_in_us"]
                ) or policy["audio_policy"] != intent["audio_policy"]:
                    invalid()
                if policy["mime_type"] not in profile.output_rule.mime_types or (
                    policy["canvas_binding"]["mode"] != profile.output_rule.canvas_behavior
                ) or profile.output_rule.duration_behavior == "unknown" or (
                    profile.output_rule.audio_behavior == "unknown"
                ):
                    invalid()
                if any(key not in binding["parameter_values"] for key in policy["canvas_binding"]["parameter_keys"]):
                    invalid()
    for result in data["results"]:
        referenced = plan(result["plan"])
        task = indexes["tasks"][result["task_id"]]
        if result["plan"]["operation"] != "analysis" or referenced["analysis_id"] != result["analysis_id"]:
            invalid()
        if task["state"] != "completed" or task["result_ref"] != {
            "kind": "analysis", "id": result["analysis_id"], "revision": result["result_revision"],
        }:
            invalid()
    for ins in data["instructions"]:
        accepted = ins["accepted_analysis"]
        if accepted is None:
            continue
        result = indexes["results"][accepted["analysis_id"]]
        referenced = plan(result["plan"])
        input_ins = instruction(referenced["binding"]["instruction"])
        if result["ambiguity"] not in {"none", "low"} or result["unresolved"] or (
            result["result_revision"] != accepted["result_revision"]
            or digest(referenced) != accepted["plan_digest"]
            or input_ins["revision"] != accepted["input_instruction_revision"]
            or input_ins["instruction_id"] != ins["instruction_id"]
            or input_ins["clip_id"] != ins["clip_id"]
        ):
            invalid()
        for field in ("user_instruction", "preset_id"):
            if ins[field] != input_ins[field]:
                invalid()
        for field in ("target_description", "changes", "preserve", "unresolved"):
            if not _equal(ins[field], result[field]):
                invalid()
        if not schema.timestamp(result["created_at"]) <= schema.timestamp(accepted["accepted_at"]) < schema.timestamp(result["expires_at"]):
            invalid()
    for consent in data["consents"]:
        referenced = plan(consent["plan"])
        transport = value(referenced["binding"]["transport_policy_digest"], "transport_policy")
        expected = ["submit"] if transport["media_delivery"] == "none" else ["upload", "submit"]
        if consent["authorized_actions"] != expected or schema.timestamp(consent["expires_at"]) != min(
            schema.timestamp(consent["created_at"]) + timedelta(minutes=5),
            schema.timestamp(referenced["expires_at"]),
        ) or schema.timestamp(consent["created_at"]) < schema.timestamp(referenced["created_at"]):
            invalid()
    for submit in data["submits"]:
        consent = indexes["consents"][submit["consent_id"]]
        if not _equal(submit["plan"], consent["plan"]):
            invalid()
        if indexes["tasks"][submit["task_id"]]["submit_id"] != submit["submit_id"]:
            invalid()
        if not schema.timestamp(consent["created_at"]) <= schema.timestamp(submit["created_at"]) < schema.timestamp(consent["expires_at"]):
            invalid()
    for field in ("consent_id", "idempotency_key", "task_id"):
        if len({item[field] for item in data["submits"]}) != len(data["submits"]):
            invalid()
    analysis_submits = [
        item["plan"]["plan_id"] for item in data["submits"]
        if item["plan"]["operation"] == "analysis"
    ]
    if len(analysis_submits) != len(set(analysis_submits)):
        invalid()
    for task in data["tasks"]:
        submit = indexes["submits"][task["submit_id"]]
        referenced = plan(submit["plan"])
        mode = value(referenced["binding"]["transport_policy_digest"], "transport_policy")["media_delivery"]
        if submit["task_id"] != task["task_id"]:
            invalid()
        upload, post, state = task["upload_boundary"], task["post_boundary"], task["state"]
        if mode == "none" and upload != "none" or (
            mode == "separate_upload" and post != "not_reached" and upload != "confirmed"
        ) or (mode == "inline_post" and (upload, post) not in {
            ("none", "not_reached"), ("possible", "possible"), ("confirmed", "confirmed"),
        }):
            invalid()
        if state == "queued" and (upload, post) != ("none", "not_reached"):
            invalid()
        if state == "uploading" and (mode != "separate_upload" or upload == "none" or post != "not_reached"):
            invalid()
        if state == "submitted" and post == "not_reached":
            invalid()
        if state in {"polling", "downloading", "completed"} and post != "confirmed":
            invalid()
        if state == "upload_unknown" and (upload != "possible" or post != "not_reached"):
            invalid()
        if state == "submission_unknown" and post == "not_reached":
            invalid()
        if state in {"cancelled", "interrupted"} and (post != "not_reached" or upload == "possible"):
            invalid()
        result = task["result_ref"]
        if result is not None:
            if (result["kind"] == "analysis") != (submit["plan"]["operation"] == "analysis"):
                invalid()
            record = indexes["results" if result["kind"] == "analysis" else "candidates"][result["id"]]
            if record["task_id"] != task["task_id"] or not _equal(record["plan"], submit["plan"]):
                invalid()
        if submit["plan"]["operation"] == "edit":
            if task["task_id"] not in indexes["materializations"]:
                invalid()
        elif task["task_id"] in indexes["materializations"]:
            invalid()
    if sum(task["state"] not in TERMINAL for task in data["tasks"]) > 1:
        invalid()
    for item in data["materializations"]:
        task = indexes["tasks"][item["task_id"]]
        if item["state"] in {"reserved", "staging", "quarantined"} and item["reserved_bytes"] != MEDIA_RESERVATION:
            invalid()
        if item["state"] == "published":
            candidate = indexes["candidates"][item["candidate_id"]]
            if (candidate["task_id"], candidate["asset_id"], candidate["digest"],
                candidate["facts"]["byte_length"]) != (
                task["task_id"], item["asset_id"], item["digest"], item["byte_length"]
            ):
                invalid()
    for candidate in data["candidates"]:
        task = indexes["tasks"][candidate["task_id"]]
        plan(candidate["plan"])
        material = indexes["materializations"][candidate["task_id"]]
        if candidate["plan"]["operation"] != "edit" or material["state"] != "published" or (
            material["candidate_id"] != candidate["candidate_id"]
        ):
            invalid()
        if task["state"] not in {"completed", "failed"} or task["result_ref"] != {
            "kind": "candidate", "id": candidate["candidate_id"], "revision": 1,
        }:
            invalid()
        if task["state"] == "failed" and candidate["disposition"] not in {"mismatch", "discarded"}:
            invalid()
        if candidate["acceptance_id"] is not None:
            acceptance = indexes["acceptances"][candidate["acceptance_id"]]
            if acceptance["state"] != "completed" or acceptance["candidate_id"] != candidate["candidate_id"]:
                invalid()
    destinations, accepted_candidates = set(), set()
    for acceptance in data["acceptances"]:
        candidate = indexes["candidates"][acceptance["candidate_id"]]
        candidate_plan = plan(candidate["plan"])
        snapshot = value(acceptance["destination_snapshot_digest"], "project_snapshot")
        if acceptance["source_project_id"] != project or (
            snapshot["project_id"] != acceptance["destination_project_id"] or snapshot["revision"] != 1
            or digest(candidate_plan) != acceptance["plan_digest"]
            or acceptance["destination_project_id"] == project
            or acceptance["source_project_revision"] != candidate_plan["binding"]["expected_project_revision"]
            or candidate["revision"] != acceptance["candidate_revision"] +
            (1 if acceptance["state"] == "completed" or (
                acceptance["state"] in {"interrupted", "conflict"}
                and candidate["disposition"] == "discarded"
            ) else 0)
        ):
            invalid()
        if acceptance["state"] == "prepared" and candidate["disposition"] != "private":
            invalid()
        if acceptance["destination_project_id"] in destinations or candidate["candidate_id"] in accepted_candidates:
            invalid()
        destinations.add(acceptance["destination_project_id"])
        accepted_candidates.add(candidate["candidate_id"])
        if acceptance["state"] == "completed" and candidate["acceptance_id"] != acceptance["acceptance_id"]:
            invalid()
    active = {task["task_id"] for task in data["tasks"] if task["state"] not in TERMINAL}
    active |= {item["acceptance_id"] for item in data["acceptances"] if item["state"] == "prepared"}
    if set(indexes["metadata_reservations"]) != active:
        invalid()
    if any(item["reserved_bytes"] == 0 or item["reserved_records"] == 0
           for item in data["metadata_reservations"]):
        invalid()


def validate_snapshot(raw, project_id):
    try:
        keys(raw, "store_version project_id store_revision " + " ".join(COLLECTIONS))
        identity(project_id, "prj")
        if raw["project_id"] != project_id:
            invalid()
        number(raw["store_version"], 1, 1)
        number(raw["store_revision"], 0)
        count = 0
        indexes = {}
        for collection in COLLECTIONS:
            array(raw[collection], MAX_RECORDS)
            count += len(raw[collection])
            indexes[collection] = {}
            for item in raw[collection]:
                validate_record(collection, item)
                identity_key = tuple(item[field] for field in IDENTITIES[collection])
                identity_key = identity_key[0] if len(identity_key) == 1 else identity_key
                if identity_key in indexes[collection]:
                    invalid()
                indexes[collection][identity_key] = item
        reserved_bytes = sum(item["reserved_bytes"] for item in raw["metadata_reservations"])
        reserved_records = sum(item["reserved_records"] for item in raw["metadata_reservations"])
        if count + reserved_records > MAX_RECORDS or len(canonical(raw)) + reserved_bytes > MAX_SNAPSHOT_BYTES:
            invalid()
        _closure(raw, indexes)
        return deepcopy(raw)
    except (AIContractError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        invalid()


def validate_change(previous, current):
    """Forbid history rewriting even by a mistaken trusted service caller."""
    immutable = {"values", "instructions", "analyses", "results", "edit_plans", "consents", "submits"}
    for collection in COLLECTIONS:
        old = {tuple(item[name] for name in IDENTITIES[collection]): item for item in previous[collection]}
        new = {tuple(item[name] for name in IDENTITIES[collection]): item for item in current[collection]}
        if collection != "metadata_reservations" and old.keys() - new.keys():
            invalid()
        for key in new.keys() - old.keys():
            item = new[key]
            if collection in {"tasks", "materializations", "candidates"} and item["revision"] != 1:
                invalid()
            if collection == "tasks" and (
                item["state"] != "queued" or item["cancel_requested"] or item["result_ref"] is not None
                or item["created_at"] != item["updated_at"]
            ):
                invalid()
            if collection == "materializations" and (
                item["state"] != "reserved" or item["digest"] is not None
                or any(item[name] is not None for name in ("stage_identity", "original_identity", "manifest_identity"))
            ):
                invalid()
            if collection == "candidates" and item["disposition"] not in {"private", "mismatch"}:
                invalid()
            if collection == "acceptances" and item["state"] != "prepared":
                invalid()
        for key in old.keys() & new.keys():
            before, after = old[key], new[key]
            if _equal(before, after):
                continue
            if collection in immutable:
                invalid()
            if collection == "metadata_reservations":
                continue
            if before["created_at"] != after["created_at"] or (
                schema.timestamp(after["updated_at"]) < schema.timestamp(before["updated_at"])
            ):
                invalid()
            if "revision" in before and after["revision"] != before["revision"] + 1:
                invalid()
            mutable = {
                "tasks": {"revision", "state", "upload_boundary", "post_boundary", "result_ref",
                          "cancel_requested", "reason_code", "updated_at"},
                "materializations": {"revision", "state", "reserved_bytes", "stage_identity",
                                     "original_identity", "manifest_identity", "digest", "byte_length", "updated_at"},
                "candidates": {"revision", "disposition", "acceptance_id", "updated_at"},
                "acceptances": {"state", "updated_at"},
            }[collection]
            if any(not _equal(before[name], after[name]) for name in before.keys() - mutable):
                invalid()
            if collection == "tasks":
                if before["state"] in TERMINAL:
                    invalid()
                allowed = {
                    "queued": {"uploading", "submitted", "cancelled", "interrupted"},
                    "uploading": {"uploading", "submitted", "upload_unknown", "cancelled", "interrupted", "failed"},
                    "submitted": {"submitted", "polling", "downloading", "completed", "failed", "submission_unknown"},
                    "polling": {"polling", "downloading", "completed", "failed", "submission_unknown"},
                    "downloading": {"downloading", "completed", "failed", "submission_unknown"},
                }
                if after["state"] not in allowed[before["state"]]:
                    invalid()
                for field, order in (("upload_boundary", ["none", "possible", "confirmed"]),
                                     ("post_boundary", ["not_reached", "possible", "confirmed"])):
                    if order.index(after[field]) < order.index(before[field]):
                        invalid()
                if before["cancel_requested"] and not after["cancel_requested"]:
                    invalid()
            elif collection == "candidates":
                if before["disposition"] not in {"private", "mismatch"} or after["disposition"] not in {"accepted", "discarded"}:
                    invalid()
                if before["disposition"] == "mismatch" and after["disposition"] == "accepted":
                    invalid()
            elif collection == "acceptances":
                allowed = {"prepared": {"completed", "interrupted", "conflict"},
                           "interrupted": {"prepared", "conflict"}}
                if after["state"] not in allowed.get(before["state"], set()):
                    invalid()
            elif collection == "materializations":
                allowed = {"reserved": {"staging", "quarantined", "released"},
                           "staging": {"staging", "published", "quarantined", "released"},
                           "quarantined": {"released"}}
                if after["state"] not in allowed.get(before["state"], set()):
                    invalid()
                for field in ("stage_identity", "original_identity", "manifest_identity", "digest", "byte_length"):
                    if before[field] is not None and not _equal(before[field], after[field]):
                        invalid()
