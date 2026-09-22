"""Approved W3-2 L1 private records, using synthetic values only."""

from copy import deepcopy
import hashlib
import json
from types import MappingProxyType

import pytest

from video_workbench.ai import records, validation
from video_workbench.ai.intents import validate_intent_fields
from video_workbench.ai.presets import compile_review
from video_workbench.media import MediaIngestError


PROJECT = "prj_" + "1" * 32
INSTRUCTION = "int_" + "2" * 32
NOW = "2026-09-20T00:00:00Z"
EXPIRES = "2026-09-20T00:15:00Z"
DIGEST = "sha256:" + "a" * 64
COLLECTIONS = (
    "values", "instructions", "analyses", "results", "edit_plans", "consents",
    "submits", "tasks", "materializations", "candidates", "acceptances",
    "metadata_reservations",
)


def instruction(**changes):
    result = {
        "record_version": 1, "instruction_id": INSTRUCTION, "revision": 1,
        "project_id": PROJECT, "clip_id": "fixture_clip", "preset_id": "free_edit",
        "user_instruction": "Make the coat green.", "target_description": "A green coat.",
        "target_origin": "manual",
        "changes": [{"target": "coat", "property": "clothing", "instruction": "Make it green."}],
        "preserve": [{"target": "person", "property": "identity"}], "unresolved": [],
        "accepted_analysis": None, "created_at": NOW,
    }
    result.update(changes)
    return result


def profile_value(operation="video_edit"):
    return {
        "contract_version": 1, "profile_id": "cap_" + "3" * 32,
        "adapter_id": "fixture_adapter", "provider_id": "fixture_provider",
        "model_id": "Fixture Model", "endpoint_revision": 1,
        "operation": operation, "capability_revision": 1,
        "readiness": "experimental", "unavailable_reason": None,
        "input_rules": [{
            "role": "source_video", "kinds": ["video"], "mime_types": ["video/mp4"],
            "min_count": 1, "max_count": 1, "max_bytes_each": 1_000_000,
            "min_duration_us": 1, "max_duration_us": 120_000_000,
            "max_width": 1920, "max_height": 1080,
        }],
        "output_rule": {
            "kinds": ["video" if operation == "video_edit" else "text"],
            "mime_types": ["video/mp4" if operation == "video_edit" else "application/json"],
            "duration_behavior": "preserve", "audio_behavior": "silent",
            "canvas_behavior": "preserve",
        },
        "parameters": [], "constraint_ids": [],
        "transport": {"submission_mode": "sync", "idempotency": "unsupported",
                      "cancellation": "unsupported", "reconciliation": "unavailable"},
        "disclosure": {"revision": 1, "retention": "unknown",
                       "retention_summary": "Fixture retention is unknown.",
                       "cleanup": "unsupported", "pricing": "unknown",
                       "pricing_summary": "No paid operation in this fixture."},
        "evidence": {"level": "fixture", "reviewed_at": NOW,
                     "source_refs": ["fixture_doc"], "verified_scope": "Synthetic only."},
    }


def transport_policy(profile_digest=DIGEST, **changes):
    result = {"policy_version": 1, "profile_digest": profile_digest,
              "media_delivery": "none", "evidence_level": "fixture"}
    result.update(changes)
    return result


def output_policy(profile_digest=DIGEST, **changes):
    result = {
        "policy_version": 1, "profile_digest": profile_digest,
        "mime_type": "video/mp4", "container": "mp4", "video_codec": "h264",
        "pixel_format": "yuv420p", "canvas": {"width": 1280, "height": 720},
        "fps": {"num": 30, "den": 1}, "expected_duration_us": 4_000_000,
        "audio_policy": "silent", "audio": None,
        "canvas_binding": {"mode": "preserve", "parameter_keys": []},
        "evidence_level": "fixture",
    }
    result.update(changes)
    return result


@pytest.fixture
def evidence(monkeypatch):
    monkeypatch.setattr(validation, "EVIDENCE_REFS",
                        MappingProxyType({"fixture_doc": "fixture"}))
    monkeypatch.setattr(validation, "PREDICATES", MappingProxyType({}))


def reject(call, *args, **kwargs):
    with pytest.raises(MediaIngestError) as caught:
        call(*args, **kwargs)
    assert caught.value.code == "invalid_request"
    return caught.value


def mutate_path(value, path, replacement):
    parts = path.split(".")
    for part in parts[:-1]:
        value = value[int(part)] if isinstance(value, list) else value[part]
    value[int(parts[-1]) if isinstance(value, list) else parts[-1]] = replacement


def analysis_snapshot(project_id=PROJECT):
    snapshot = records.empty_snapshot(project_id)
    item = instruction(project_id=project_id)
    profile = records.make_value("profile", profile_value("video_understand"))
    compiled_text = records.canonical({
        "operation": "video_understand",
        **{key: item[key] for key in ("user_instruction", "preset_id", "target_description",
                                     "changes", "preserve", "unresolved")},
    }).decode("utf-8")
    compiled = records.make_value("compiled", compiled_text)
    transport = records.make_value("transport_policy", transport_policy(profile["digest"]))
    binding = {
        "project_id": project_id, "expected_project_revision": 1, "clip_id": "fixture_clip",
        "instruction": {"instruction_id": INSTRUCTION, "revision": 1},
        "source": {"asset_id": "fixture_source", "digest": DIGEST,
                   "source_in_us": 1_000_000, "source_out_us": 5_000_000},
        "references": [], "profile_digest": profile["digest"], "parameter_values": {},
        "provider_omissions": [], "compiled_digest": compiled["digest"],
        "disclosure_digest": records.digest(profile["content"]["value"]["disclosure"]),
        "output_policy_digest": None, "transport_policy_digest": transport["digest"],
    }
    plan = {"record_version": 1, "analysis_id": "ana_" + "4" * 32, "revision": 1,
            "binding": binding, "created_at": NOW, "expires_at": EXPIRES}
    snapshot["values"] = [profile, compiled, transport]
    snapshot["instructions"] = [item]
    snapshot["analyses"] = [plan]
    return snapshot


def task_snapshot(project_id=PROJECT, *, operation="analysis", delivery="none"):
    snapshot = analysis_snapshot(project_id)
    binding = snapshot["analyses"][0]["binding"]
    if operation == "edit":
        profile = records.make_value("profile", profile_value())
        binding["profile_digest"] = profile["digest"]
        binding["disclosure_digest"] = records.digest(profile["content"]["value"]["disclosure"])
        item = snapshot["instructions"][0]
        intent = {
            "contract_version": 1, "intent_id": item["instruction_id"], "revision": 1,
            **{key: binding[key] for key in ("project_id", "expected_project_revision",
                                            "clip_id", "source", "references", "parameter_values")},
            **{key: item[key] for key in ("preset_id", "user_instruction", "target_description",
                                         "target_origin", "changes", "preserve", "unresolved")},
            "profile_id": profile["content"]["value"]["profile_id"],
            "capability_revision": 1, "audio_policy": "silent",
        }
        validated_profile = validation.validate_profile(profile["content"]["value"])
        compiled = records.make_value(
            "compiled", compile_review(validate_intent_fields(intent, validated_profile),
                                       validated_profile).final_instruction,
        )
        output = records.make_value("output_policy", output_policy(profile["digest"]))
        intent_value = records.make_value("intent", intent)
        binding["compiled_digest"] = compiled["digest"]
        binding["output_policy_digest"] = output["digest"]
        snapshot["values"] = [profile, compiled, output, intent_value]
        snapshot["edit_plans"] = [{
            "record_version": 1, "edit_plan_id": "edit_" + "4" * 32, "revision": 1,
            "binding": binding, "intent_digest": intent_value["digest"],
            "created_at": NOW, "expires_at": EXPIRES,
        }]
        snapshot["analyses"] = []
    else:
        snapshot["values"] = snapshot["values"][:2]
    transport = records.make_value("transport_policy", transport_policy(
        binding["profile_digest"], media_delivery=delivery,
    ))
    snapshot["values"].append(transport)
    binding["transport_policy_digest"] = transport["digest"]
    plan = snapshot["analyses" if operation == "analysis" else "edit_plans"][0]
    plan_id = plan["analysis_id" if operation == "analysis" else "edit_plan_id"]
    ref = {"operation": operation, "plan_id": plan_id, "revision": 1,
           "digest": records.digest(plan)}
    snapshot["consents"] = [{
        "record_version": 1, "consent_id": "con_" + "5" * 32, "plan": deepcopy(ref),
        "authorized_actions": ["submit"] if delivery == "none" else ["upload", "submit"],
        "created_at": NOW, "expires_at": "2026-09-20T00:05:00Z",
    }]
    snapshot["submits"] = [{
        "record_version": 1, "submit_id": "sub_" + "6" * 32,
        "task_id": "task_" + "7" * 32, "consent_id": "con_" + "5" * 32,
        "plan": deepcopy(ref), "idempotency_key": "idem_" + "8" * 32, "created_at": NOW,
    }]
    snapshot["tasks"] = [{
        "record_version": 1, "task_id": "task_" + "7" * 32, "revision": 1,
        "submit_id": "sub_" + "6" * 32, "state": "queued",
        "upload_boundary": "none", "post_boundary": "not_reached",
        "result_ref": None, "cancel_requested": False, "reason_code": None,
        "created_at": NOW, "updated_at": NOW,
    }]
    snapshot["metadata_reservations"] = [{
        "operation_id": "task_" + "7" * 32, "reserved_bytes": 1024**2, "reserved_records": 16,
    }]
    if operation == "edit":
        snapshot["materializations"] = [{
            "record_version": 1, "task_id": "task_" + "7" * 32, "revision": 1,
            "candidate_id": "cand_" + "9" * 32, "asset_id": "fixture_candidate",
            "state": "reserved", "reserved_bytes": 512 * 1024**2 + 16384,
            "stage_identity": None, "original_identity": None, "manifest_identity": None,
            "digest": None, "byte_length": None, "created_at": NOW, "updated_at": NOW,
        }]
    return snapshot


def completed_candidate_snapshot():
    snapshot = task_snapshot(operation="edit")
    snapshot["metadata_reservations"] = []
    snapshot["tasks"][0].update(
        state="completed", post_boundary="confirmed",
        result_ref={"kind": "candidate", "id": "cand_" + "9" * 32, "revision": 1},
    )
    snapshot["materializations"][0].update(
        state="published", reserved_bytes=0, digest=DIGEST, byte_length=4096,
        stage_identity={"device": "1", "inode": "a"},
        original_identity={"device": "1", "inode": "b"},
        manifest_identity={"device": "1", "inode": "c"},
    )
    snapshot["candidates"] = [{
        "record_version": 1, "candidate_id": "cand_" + "9" * 32, "revision": 1,
        "task_id": "task_" + "7" * 32, "plan": deepcopy(snapshot["submits"][0]["plan"]),
        "asset_id": "fixture_candidate", "digest": DIGEST,
        "facts": {
            "mime_type": "video/mp4", "byte_length": 4096, "duration_us": 4_000_000,
            "width": 1280, "height": 720, "video_codec": "h264", "pixel_format": "yuv420p",
            "fps": {"num": 30, "den": 1}, "time_base": {"num": 1, "den": 15360},
            "frame_count": 120, "first_pts_us": 0, "last_frame_end_us": 4_000_000,
            "max_cadence_error_us": 1, "audio": None,
        },
        "disposition": "private", "acceptance_id": None, "created_at": NOW, "updated_at": NOW,
    }]
    return snapshot


def acceptance_snapshot(state="prepared"):
    snapshot = completed_candidate_snapshot()
    candidate = snapshot["candidates"][0]
    destination_id = "prj_" + "b" * 32
    destination = {
        "schema_version": 1, "project_id": destination_id, "revision": 1,
        "title": "Synthetic accepted project",
        "output_profile": {"profile_id": "landscape_1080p_30",
                           "canvas": {"width": 1920, "height": 1080},
                           "fps": {"num": 30, "den": 1}, "fit_mode": "contain"},
        "asset_refs": [], "tracks": [
            {"track_id": "trk_picture", "kind": "picture", "clips": []},
            {"track_id": "trk_audio", "kind": "audio", "clips": []},
        ],
        "candidate_refs": [], "created_at": NOW, "updated_at": NOW,
    }
    value = records.make_value("project_snapshot", destination)
    snapshot["values"].append(value)
    snapshot["acceptances"] = [{
        "record_version": 1, "acceptance_id": "acc_" + "c" * 32,
        "candidate_id": candidate["candidate_id"], "candidate_revision": candidate["revision"],
        "source_project_id": PROJECT, "source_project_revision": 1,
        "source_project_digest": DIGEST, "plan_digest": candidate["plan"]["digest"],
        "destination_project_id": destination_id, "destination_snapshot_digest": value["digest"],
        "state": state, "created_at": NOW, "updated_at": NOW,
    }]
    if state == "prepared":
        snapshot["metadata_reservations"] = [{
            "operation_id": "acc_" + "c" * 32, "reserved_bytes": 256 * 1024,
            "reserved_records": 4,
        }]
    elif state == "completed":
        candidate.update(disposition="accepted", acceptance_id="acc_" + "c" * 32, revision=2)
    return snapshot


def test_constants_are_the_approved_not_invented_limits():
    assert records.MAX_RECORD_BYTES == 65536
    assert records.MAX_SNAPSHOT_BYTES == 32 * 1024**2
    assert records.MAX_RECORDS == 2048
    assert records.MAX_ROOT_BYTES == 256 * 1024**2
    assert records.MAX_PROJECTS == 128


def test_canonical_utf8_sorted_compact_and_no_unicode_normalization():
    value = {"z": "\u00e9", "a": ["e\u0301", -0.0, 1.0, 1, False, None]}
    expected = '{"a":["e\u0301",-0.0,1.0,1,false,null],"z":"\u00e9"}'.encode("utf-8")
    assert records.canonical(value) == expected
    assert records.decode(expected) == value
    assert records.digest(value) == "sha256:" + hashlib.sha256(expected).hexdigest()
    assert records.digest("\u00e9") != records.digest("e\u0301")
    assert len({records.digest(x) for x in (0, 0.0, -0.0, 1, 1.0, True)}) == 6


@pytest.mark.parametrize("raw", [
    b'{"x":1,"x":2}', b'{"x":{"y":1,"y":2}}', b'{"z":1,"a":2}',
    b'{"x": 1}', b'{"x":1}\n', b'\xef\xbb\xbf{"x":1}', b'{"x":NaN}',
    b'{"x":Infinity}', b'{"x":-Infinity}', b'{"x":1e999}',
    b'{"x":1e0}', b'{"x":-0}', b'{"x":"\\u0061"}',
    b'{"x":"\\ud800"}', b'{"x":"\xff"}', b'{"x":1,}', b'',
])
def test_decode_rejects_duplicates_noncanonical_and_invalid_data(raw):
    reject(records.decode, raw)


@pytest.mark.parametrize("value", [
    float("nan"), float("inf"), -float("inf"), "\ud800", b"bytes",
    (1, 2), {1: "integer key"}, {"x": object()}, {"x": {1, 2}},
])
def test_canonical_rejects_non_json_types_and_unicode(value):
    reject(records.canonical, value)


def test_canonical_depth_and_cycles_fail_closed():
    value = 1
    for _ in range(33):
        value = [value]
    reject(records.canonical, value)
    reject(records.decode, b"[" * 33 + b"1" + b"]" * 33)
    cyclic = []
    cyclic.append(cyclic)
    reject(records.canonical, cyclic)
    assert records.canonical([[[1]]]) == b"[[[1]]]"


def test_canonical_budget_counts_utf8_bytes_and_never_truncates():
    value = "\u754c" * 10
    encoded = records.canonical(value)
    assert len(encoded) == 32
    assert records.canonical(value, limit=32) == encoded
    reject(records.canonical, value, limit=31)


def test_valid_instruction_is_detached_and_manual_can_still_have_questions():
    raw = instruction(target_description="", unresolved=["Choose the final appearance."])
    clean = records.validate_record("instructions", raw)
    assert clean == raw and clean is not raw
    clean["changes"][0]["target"] = "different"
    assert raw["changes"][0]["target"] == "coat"
    assert clean["accepted_analysis"] is None


@pytest.mark.parametrize("path,bad", [
    ("record_version", True), ("record_version", 2), ("revision", False),
    ("revision", 1.0), ("revision", 0), ("revision", 2**53),
    ("instruction_id", "int_" + "A" * 32), ("project_id", "prj_bad"),
    ("clip_id", "../clip"), ("user_instruction", ""), ("user_instruction", "x" * 8001),
    ("user_instruction", "unsafe\x00text"), ("target_description", "x" * 8001),
    ("target_origin", "automatic"), ("accepted_analysis", {}),
    ("preset_id", "unknown"), ("changes.0.target", ""),
    ("changes.0.instruction", "x" * 2049), ("changes.0.property", "arbitrary"),
    ("preserve", [{"target": "COAT", "property": "clothing"}]),
    ("unresolved", ["x"] * 17), ("created_at", "2026-09-20"),
])
def test_instruction_strict_types_text_provenance_and_shapes(path, bad):
    raw = instruction()
    mutate_path(raw, path, bad)
    reject(records.validate_record, "instructions", raw)


@pytest.mark.parametrize("field", list(instruction()))
def test_instruction_missing_is_not_nullable(field):
    raw = instruction()
    raw.pop(field)
    reject(records.validate_record, "instructions", raw)


def test_instruction_unknown_keys_and_collection_names_rejected():
    reject(records.validate_record, "instructions", instruction(private_option="not allowed"))
    reject(records.validate_record, "invented_collection", instruction())


@pytest.mark.parametrize("delivery", ["none", "inline_post", "separate_upload"])
def test_transport_policy_is_fixture_only_and_preserves_delivery(delivery):
    result = records.make_value("transport_policy", transport_policy(media_delivery=delivery))
    assert result["content"] == {"kind": "transport_policy",
                                 "value": transport_policy(media_delivery=delivery)}
    assert result["digest"] == records.digest(result["content"])


@pytest.mark.parametrize("field,value", [
    ("policy_version", True), ("policy_version", 2), ("profile_digest", "a" * 64),
    ("media_delivery", "guess"), ("media_delivery", None),
    ("evidence_level", "unqualified"), ("extra", "vendor_option"),
])
def test_transport_policy_rejects_unapproved_fields(field, value):
    reject(records.make_value, "transport_policy", transport_policy(**{field: value}))


@pytest.mark.parametrize("container,codec,audio", [
    ("mp4", "h264", None), ("mp4", "h264", {"codec": "aac", "sample_rate_hz": 48000, "channels": 2}),
    ("webm", "vp8", None),
    ("webm", "vp9", {"codec": "opus", "sample_rate_hz": 48000, "channels": 2}),
    ("webm", "vp9", {"codec": "vorbis", "sample_rate_hz": 8000, "channels": 1}),
])
def test_output_policy_valid_container_codec_audio_combinations(container, codec, audio):
    raw = output_policy(container=container, mime_type="video/" + container,
                        video_codec=codec, audio=audio,
                        audio_policy="silent" if audio is None else "use_generated")
    value = records.make_value("output_policy", raw)
    assert value["content"]["value"] == raw
    assert value["digest"] == records.digest(value["content"])


@pytest.mark.parametrize("path,bad", [
    ("policy_version", True), ("profile_digest", "invalid"), ("mime_type", "video/avi"),
    ("container", "webm"), ("video_codec", "vp9"), ("pixel_format", "rgba"),
    ("canvas.width", True), ("canvas.width", 0), ("canvas.width", 1921),
    ("canvas.height", 1081), ("canvas.height", 1.5),
    ("fps.num", 0), ("fps.den", False), ("fps.num", 60001), ("fps.den", 60001),
    ("fps", {"num": 61, "den": 1}), ("fps", {"num": 1, "den": 2}),
    ("fps", {"num": 60, "den": 2}), ("expected_duration_us", 0),
    ("expected_duration_us", True), ("expected_duration_us", 120_000_001),
    ("audio_policy", "auto"), ("audio_policy", "use_generated"),
    ("audio", {"codec": "opus", "sample_rate_hz": 48000, "channels": 2}),
    ("canvas_binding.mode", "unknown"), ("canvas_binding.parameter_keys", ["width"]),
    ("evidence_level", "documented"),
])
def test_output_policy_strict_and_rejects_incompatible_shapes(path, bad):
    raw = output_policy()
    mutate_path(raw, path, bad)
    reject(records.make_value, "output_policy", raw)


@pytest.mark.parametrize("path,bad", [
    ("codec", "pcm"), ("sample_rate_hz", 7999), ("sample_rate_hz", 96001),
    ("sample_rate_hz", True), ("channels", 0), ("channels", 3), ("channels", 1.0),
])
def test_output_audio_hard_limits(path, bad):
    audio = {"codec": "aac", "sample_rate_hz": 48000, "channels": 2}
    audio[path] = bad
    reject(records.make_value, "output_policy",
           output_policy(audio_policy="use_generated", audio=audio))


@pytest.mark.parametrize("kind", ["transport_policy", "output_policy"])
def test_policy_nullable_and_exact_keys(kind):
    raw = transport_policy() if kind == "transport_policy" else output_policy()
    for field in raw:
        incomplete = deepcopy(raw)
        incomplete.pop(field)
        reject(records.make_value, kind, incomplete)
    reject(records.make_value, kind, raw | {"private_wire_fields": {}})


def large_profile(size):
    raw = profile_value()
    raw["parameters"] = [{
        "key": f"p{index}", "label": "Fixture", "value_type": "enum", "unit": "x",
        "required": False, "editable": True, "allowed_values": ["keep"],
        "minimum": None, "maximum": None, "step": None, "default_mode": "none",
        "default_value": None, "evidence_ref": "fixture_doc",
    } for index in range(32)]
    remaining = size - len(records.canonical(raw))
    for rule in raw["parameters"]:
        extra = min(remaining, 2047)
        rule["unit"] += "x" * extra
        remaining -= extra
    assert remaining == 0
    assert len(records.canonical(raw)) == size
    return raw


def test_profile_budget_is_independent_from_values_wrapper_and_snapshot(evidence):
    profile = large_profile(65536)
    value = records.make_value("profile", profile)
    assert 65536 < len(records.canonical(value["content"])) <= 65536 + 64
    snapshot = records.empty_snapshot(PROJECT)
    snapshot["values"] = [value]
    assert records.validate_snapshot(snapshot, PROJECT) == snapshot
    reject(records.make_value, "profile", large_profile(65537))


def test_compiled_budget_is_encoded_size_not_character_truncation():
    text = "x" * (256 * 1024 - 2)
    assert len(records.canonical(text)) == 256 * 1024
    assert records.make_value("compiled", text)["content"]["value"] == text
    reject(records.make_value, "compiled", text + "x")


def test_empty_snapshot_exact_shape_and_detached_roundtrip():
    value = records.empty_snapshot(PROJECT)
    assert set(value) == {"store_version", "project_id", "store_revision", *COLLECTIONS}
    assert value["store_version"] == 1 and value["store_revision"] == 0
    assert all(value[key] == [] for key in COLLECTIONS)
    clean = records.validate_snapshot(value, PROJECT)
    assert clean == value and clean is not value
    clean["instructions"].append(instruction())
    assert value["instructions"] == []


@pytest.mark.parametrize("field,bad", [
    ("store_version", True), ("store_version", 2), ("store_revision", True),
    ("store_revision", -1), ("store_revision", 1.0), ("store_revision", 2**53),
    ("project_id", "prj_" + "9" * 32), ("values", {}), ("instructions", None),
    ("unknown", []),
])
def test_snapshot_header_and_collections_are_exact(field, bad):
    snapshot = records.empty_snapshot(PROJECT)
    snapshot[field] = bad
    reject(records.validate_snapshot, snapshot, PROJECT)


def test_snapshot_retains_immutable_instruction_history_and_validates_sequential_revisions():
    snapshot = records.empty_snapshot(PROJECT)
    snapshot["instructions"] = [instruction(), instruction(revision=2, user_instruction="Make it blue.")]
    assert records.validate_snapshot(snapshot, PROJECT) == snapshot
    for broken in ([instruction(revision=2)], [instruction(), instruction()],
                   [instruction(), instruction(revision=3)]):
        snapshot["instructions"] = broken
        reject(records.validate_snapshot, snapshot, PROJECT)


def test_complete_analysis_graph_resolves_values_and_derived_disclosure_hash(evidence):
    snapshot = analysis_snapshot()
    clean = records.validate_snapshot(snapshot, PROJECT)
    assert clean == snapshot
    disclosure = clean["analyses"][0]["binding"]["disclosure_digest"]
    assert disclosure not in {item["digest"] for item in clean["values"]}
    clean["instructions"][0]["changes"][0]["target"] = "detached"
    assert snapshot["instructions"][0]["changes"][0]["target"] == "coat"


@pytest.mark.parametrize("mutation", [
    "missing_profile", "missing_compiled", "missing_transport", "wrong_value_digest",
    "duplicate_value", "changed_value", "wrong_kind", "missing_instruction",
    "different_project", "different_clip", "instruction_revision",
    "bad_disclosure", "policy_profile", "unknown_omission", "unregistered_parameter",
    "source_reference_duplicate", "source_boolean", "extra_output_policy",
])
def test_analysis_snapshot_requires_complete_exact_foreign_closure(evidence, mutation):
    snapshot = analysis_snapshot()
    binding = snapshot["analyses"][0]["binding"]
    if mutation.startswith("missing_") and mutation != "missing_instruction":
        kind = {"missing_profile": "profile", "missing_compiled": "compiled",
                "missing_transport": "transport_policy"}[mutation]
        snapshot["values"] = [v for v in snapshot["values"] if v["content"]["kind"] != kind]
    elif mutation == "wrong_value_digest":
        snapshot["values"][0]["digest"] = DIGEST
    elif mutation == "duplicate_value":
        snapshot["values"].append(deepcopy(snapshot["values"][0]))
    elif mutation == "changed_value":
        snapshot["values"][0]["content"]["value"]["model_id"] = "Changed"
    elif mutation == "wrong_kind":
        binding["compiled_digest"] = binding["profile_digest"]
    elif mutation == "missing_instruction":
        snapshot["instructions"] = []
    elif mutation == "different_project":
        binding["project_id"] = "prj_" + "9" * 32
    elif mutation == "different_clip":
        binding["clip_id"] = "different_clip"
    elif mutation == "instruction_revision":
        binding["instruction"]["revision"] = 2
    elif mutation == "bad_disclosure":
        binding["disclosure_digest"] = DIGEST
    elif mutation == "policy_profile":
        replacement = records.make_value("transport_policy", transport_policy(DIGEST))
        snapshot["values"][2] = replacement
        binding["transport_policy_digest"] = replacement["digest"]
    elif mutation == "unknown_omission":
        binding["provider_omissions"] = ["not_declared"]
    elif mutation == "unregistered_parameter":
        binding["parameter_values"] = {"vendor_switch": True}
    elif mutation == "source_reference_duplicate":
        binding["references"] = [{"asset_id": "fixture_source", "digest": DIGEST,
                                  "role": "reference_video"}]
    elif mutation == "source_boolean":
        binding["source"]["source_in_us"] = False
    else:
        output = records.make_value("output_policy", output_policy(binding["profile_digest"]))
        snapshot["values"].append(output)
        binding["output_policy_digest"] = output["digest"]
    reject(records.validate_snapshot, snapshot, PROJECT)


@pytest.mark.parametrize("collection", COLLECTIONS)
def test_snapshot_requires_every_collection(collection):
    snapshot = records.empty_snapshot(PROJECT)
    snapshot.pop(collection)
    reject(records.validate_snapshot, snapshot, PROJECT)


def test_total_record_and_snapshot_byte_quotas_are_enforced(monkeypatch):
    snapshot = records.empty_snapshot(PROJECT)
    snapshot["instructions"] = [instruction(), instruction(revision=2)]
    monkeypatch.setattr(records, "MAX_RECORDS", 1)
    reject(records.validate_snapshot, snapshot, PROJECT)
    monkeypatch.setattr(records, "MAX_RECORDS", 2048)
    monkeypatch.setattr(records, "MAX_SNAPSHOT_BYTES", len(records.canonical(snapshot)) - 1)
    reject(records.validate_snapshot, snapshot, PROJECT)


def test_orphan_reservation_cannot_grant_or_silently_free_headroom():
    snapshot = records.empty_snapshot(PROJECT)
    snapshot["metadata_reservations"] = [{
        "operation_id": "task_" + "5" * 32,
        "reserved_bytes": 1024**2, "reserved_records": 16,
    }]
    reject(records.validate_snapshot, snapshot, PROJECT)


@pytest.mark.parametrize("operation", ["analysis", "edit"])
@pytest.mark.parametrize("delivery", ["none", "inline_post", "separate_upload"])
def test_complete_task_graph_validates_operation_specific_allocation(evidence, operation, delivery):
    snapshot = task_snapshot(operation=operation, delivery=delivery)
    assert records.validate_snapshot(snapshot, PROJECT) == snapshot
    assert bool(snapshot["materializations"]) == (operation == "edit")


@pytest.mark.parametrize("collection", ["consents", "submits", "tasks", "materializations"])
def test_all_task_record_keys_are_required_and_unknowns_rejected(evidence, collection):
    raw = task_snapshot(operation="edit")[collection][0]
    assert records.validate_record(collection, raw) == raw
    for key in raw:
        broken = deepcopy(raw)
        broken.pop(key)
        reject(records.validate_record, collection, broken)
    reject(records.validate_record, collection, raw | {"unapproved_field": None})


@pytest.mark.parametrize("collection,path,bad", [
    ("tasks", "revision", True), ("tasks", "revision", 2**53),
    ("tasks", "cancel_requested", 1), ("tasks", "reason_code", "PRIVATE_REASON"),
    ("tasks", "state", "provider_success"), ("tasks", "post_boundary", "retry"),
    ("tasks", "result_ref", {"kind": "candidate", "id": "cand_" + "9" * 32, "revision": 1}),
    ("tasks", "updated_at", "2026-09-19T23:00:00Z"),
    ("materializations", "reserved_bytes", True),
    ("materializations", "reserved_bytes", 512 * 1024**2 + 16385),
    ("materializations", "stage_identity", {"device": 1, "inode": "f"}),
    ("materializations", "stage_identity", {"device": "f" * 33, "inode": "f"}),
    ("materializations", "original_identity", {"device": "1", "inode": "AB"}),
    ("materializations", "digest", DIGEST),
    ("materializations", "state", "released"),
    ("consents", "authorized_actions", ["upload"]),
    ("consents", "authorized_actions", ["submit", "upload"]),
    ("consents", "expires_at", "2026-09-20T00:06:00Z"),
    ("submits", "idempotency_key", "caller-supplied-arbitrary"),
])
def test_task_allocation_and_receipt_types_are_strict(evidence, collection, path, bad):
    raw = task_snapshot(operation="edit")[collection][0]
    mutate_path(raw, path, bad)
    reject(records.validate_record, collection, raw)


@pytest.mark.parametrize("mutation", [
    "missing_consent", "missing_submit", "missing_task", "missing_reservation",
    "missing_materialization", "wrong_plan_digest", "wrong_consent_plan",
    "duplicate_consent_consumption", "reserved_slot_quota",
])
def test_task_graph_rejects_broken_links_and_capacity(evidence, monkeypatch, mutation):
    snapshot = task_snapshot(operation="edit")
    if mutation.startswith("missing_"):
        collection = {
            "missing_consent": "consents", "missing_submit": "submits", "missing_task": "tasks",
            "missing_reservation": "metadata_reservations",
            "missing_materialization": "materializations",
        }[mutation]
        snapshot[collection] = []
    elif mutation == "wrong_plan_digest":
        snapshot["consents"][0]["plan"]["digest"] = DIGEST
    elif mutation == "wrong_consent_plan":
        snapshot["submits"][0]["plan"]["plan_id"] = "edit_" + "a" * 32
    elif mutation == "duplicate_consent_consumption":
        duplicate = deepcopy(snapshot["submits"][0])
        duplicate["submit_id"] = "sub_" + "b" * 32
        snapshot["submits"].append(duplicate)
    else:
        monkeypatch.setattr(records, "MAX_RECORDS", sum(len(snapshot[key]) for key in COLLECTIONS) + 15)
    reject(records.validate_snapshot, snapshot, PROJECT)


@pytest.mark.parametrize("delivery,upload,post,state", [
    ("none", "possible", "possible", "submitted"),
    ("inline_post", "confirmed", "not_reached", "uploading"),
    ("inline_post", "possible", "not_reached", "upload_unknown"),
    ("separate_upload", "possible", "possible", "submitted"),
    ("none", "none", "possible", "cancelled"),
    ("none", "none", "confirmed", "interrupted"),
    ("separate_upload", "confirmed", "not_reached", "upload_unknown"),
])
def test_impossible_transport_boundaries_are_rejected(evidence, delivery, upload, post, state):
    snapshot = task_snapshot(delivery=delivery)
    snapshot["tasks"][0].update(upload_boundary=upload, post_boundary=post, state=state)
    if state in records.TERMINAL:
        snapshot["metadata_reservations"] = []
    reject(records.validate_snapshot, snapshot, PROJECT)


def test_complete_candidate_graph_has_independent_materialization_and_task_claim(evidence):
    snapshot = completed_candidate_snapshot()
    assert records.validate_snapshot(snapshot, PROJECT) == snapshot
    item = snapshot["candidates"][0]
    for key in item:
        broken = deepcopy(item)
        broken.pop(key)
        reject(records.validate_record, "candidates", broken)


@pytest.mark.parametrize("path,bad", [
    ("facts.byte_length", 0), ("facts.byte_length", 512 * 1024**2 + 1),
    ("facts.frame_count", True), ("facts.frame_count", 7203),
    ("facts.width", 1921), ("facts.height", 1081), ("facts.fps.num", 61),
    ("facts.time_base.den", 0), ("facts.max_cadence_error_us", -1),
    ("facts.duration_us", 120_002_001), ("facts.audio", {}),
    ("disposition", "accepted"), ("acceptance_id", "acc_" + "b" * 32),
])
def test_candidate_facts_and_disposition_strict_types(evidence, path, bad):
    item = completed_candidate_snapshot()["candidates"][0]
    mutate_path(item, path, bad)
    reject(records.validate_record, "candidates", item)


@pytest.mark.parametrize("mutation", ["digest", "byte_length", "asset_id", "task", "plan", "allocation"])
def test_candidate_snapshot_rejects_forged_claim_closure(evidence, mutation):
    snapshot = completed_candidate_snapshot()
    candidate = snapshot["candidates"][0]
    if mutation == "digest":
        candidate["digest"] = "sha256:" + "b" * 64
    elif mutation == "byte_length":
        candidate["facts"]["byte_length"] += 1
    elif mutation == "asset_id":
        candidate["asset_id"] = "different_asset"
    elif mutation == "task":
        candidate["task_id"] = "task_" + "b" * 32
    elif mutation == "plan":
        candidate["plan"]["digest"] = DIGEST
    else:
        snapshot["materializations"] = []
    reject(records.validate_snapshot, snapshot, PROJECT)


@pytest.mark.parametrize("state", ["prepared", "completed", "interrupted", "conflict"])
def test_acceptance_record_binds_exact_source_and_candidate_revisions(evidence, state):
    snapshot = acceptance_snapshot(state)
    assert records.validate_snapshot(snapshot, PROJECT) == snapshot
    receipt = snapshot["acceptances"][0]
    candidate = snapshot["candidates"][0]
    assert candidate["revision"] == receipt["candidate_revision"] + (state == "completed")
    for field in ("source_project_revision", "candidate_revision"):
        forged = deepcopy(snapshot)
        forged["acceptances"][0][field] = 999
        reject(records.validate_snapshot, forged, PROJECT)


@pytest.mark.parametrize("state", ["interrupted", "conflict"])
def test_discarded_candidate_may_settle_only_interrupted_or_conflict_acceptance(
    evidence, state,
):
    snapshot = acceptance_snapshot(state)
    candidate = snapshot["candidates"][0]
    candidate.update(disposition="discarded", revision=2)
    assert records.validate_snapshot(snapshot, PROJECT) == snapshot
    prepared = acceptance_snapshot("prepared")
    prepared["candidates"][0].update(disposition="discarded", revision=2)
    reject(records.validate_snapshot, prepared, PROJECT)


def test_completed_acceptance_cannot_point_to_discarded_candidate(evidence):
    snapshot = acceptance_snapshot("completed")
    snapshot["candidates"][0].update(disposition="discarded", acceptance_id=None)
    reject(records.validate_snapshot, snapshot, PROJECT)
