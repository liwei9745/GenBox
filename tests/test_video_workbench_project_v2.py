"""Approved schema-2 timeline boundaries in synthetic temporary stores."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from test_video_workbench_projects import OWNER, PROFILE, create, path_for, save, service
from video_workbench.assets import AssetService
from video_workbench.media import MediaIngestError
from video_workbench.media.ingest import _fail
from video_workbench.projects import schema, store


REFS = {
    name: {
        "asset_id": "ast_synthetic_" + name,
        "kind": kind,
        "digest": "sha256:" + digest * 64,
    }
    for name, kind, digest in (
        ("video", "video", "a"), ("silent", "video", "b"),
        ("image", "image", "c"), ("audio", "audio", "d"),
    )
}


def clip(name="video", identity=None, *, start=0, duration=2_000_000, timeline=0):
    return {
        "clip_id": identity or "clip_" + name,
        "asset_id": REFS[name]["asset_id"],
        "source_in_us": start,
        "source_out_us": start + duration,
        "timeline_start_us": timeline,
        "duration_us": duration,
        "playback_rate": {"num": 1, "den": 1},
        "audio": {"muted": False, "gain_milli": 1000} if name in {"video", "audio"} else None,
    }


def mixed_project(service, monkeypatch):
    assets = {
        name: SimpleNamespace(
            asset_id=ref["asset_id"], kind=ref["kind"], state="ready",
            content_sha256=ref["digest"].removeprefix("sha256:"),
            metadata=SimpleNamespace(
                duration_us=None if name == "image" else 180_000_000,
                video_streams=0 if name == "audio" else 1,
                audio_streams=1 if name in {"video", "audio"} else 0,
            ),
        )
        for name, ref in REFS.items()
    }
    by_id = {asset.asset_id: asset for asset in assets.values()}
    monkeypatch.setattr(service, "asset", lambda owner, identity: by_id[identity])
    document = service.projects.create(OWNER, "Mixed synthetic project", PROFILE, schema_version=2)
    document["asset_refs"] = deepcopy(list(REFS.values()))
    document["tracks"][0]["clips"] = [
        clip(), clip("image", timeline=2_000_000), clip("silent", timeline=4_000_000),
    ]
    document["tracks"][1]["clips"] = [
        clip("audio", timeline=1_000_000),
        clip("audio", "clip_audio_tail", timeline=8_000_000),
    ]
    return document, assets


def assert_rejected(service, document, code="invalid_request"):
    before = path_for(service, document).read_bytes()
    draft = deepcopy(document)
    with pytest.raises(MediaIngestError) as error:
        save(service, document)
    assert error.value.code == code
    assert path_for(service, document).read_bytes() == before
    assert document == draft


def test_mixed_roundtrip_restart_is_detached_and_never_rewrites(service, monkeypatch):
    document, _ = mixed_project(service, monkeypatch)
    draft = deepcopy(document)
    saved = save(service, document)
    assert saved["schema_version"] == 2
    assert saved["revision"] == 2
    assert saved["tracks"] == draft["tracks"]
    assert document == draft
    raw = path_for(service, saved).read_bytes()
    saved["tracks"][0]["clips"][0]["audio"]["gain_milli"] = 0
    assert service.projects.read(OWNER, saved["project_id"])["tracks"] == draft["tracks"]
    service.close()
    reopened = AssetService(service.media.root, service.gallery, service.videos)
    try:
        assert reopened.projects.read(OWNER, saved["project_id"])["tracks"] == draft["tracks"]
        assert path_for(reopened, saved).read_bytes() == raw
    finally:
        reopened.close()


@pytest.mark.parametrize("version", [None, True, False, 0, 3, -1, 2.0, "2", [], {}])
def test_create_version_is_strict_and_does_not_create_files(service, version):
    with pytest.raises(MediaIngestError) as error:
        service.projects.create(OWNER, "Synthetic", PROFILE, schema_version=version)
    assert error.value.code == "invalid_request"
    assert not service.projects.root.exists()


@pytest.mark.parametrize("field", list(clip()))
def test_all_eight_clip_fields_are_required(service, monkeypatch, field):
    document, _ = mixed_project(service, monkeypatch)
    del document["tracks"][0]["clips"][0][field]
    assert_rejected(service, document)


@pytest.mark.parametrize("field", ["source_in_us", "source_out_us", "timeline_start_us", "duration_us"])
@pytest.mark.parametrize("value", [True, False, 1.0, "1", None])
def test_time_numbers_are_never_coerced(service, monkeypatch, field, value):
    document, _ = mixed_project(service, monkeypatch)
    document["tracks"][1]["clips"][0][field] = value
    assert_rejected(service, document)


@pytest.mark.parametrize("audio", [
    {}, {"muted": False}, {"gain_milli": 1000},
    {"muted": 0, "gain_milli": 1000}, {"muted": "false", "gain_milli": 1000},
    {"muted": False, "gain_milli": True}, {"muted": False, "gain_milli": 1000.0},
    {"muted": False, "gain_milli": "1000"}, {"muted": False, "gain_milli": -1},
    {"muted": False, "gain_milli": 2001},
    {"muted": False, "gain_milli": 1000, "pan": 0}, [], 1,
])
def test_audio_settings_are_exact_strict_and_bounded(service, monkeypatch, audio):
    document, _ = mixed_project(service, monkeypatch)
    document["tracks"][1]["clips"][0]["audio"] = audio
    assert_rejected(service, document)


@pytest.mark.parametrize("gain", [0, 1000, 2000])
@pytest.mark.parametrize("muted", [False, True])
def test_audio_control_boundary_values_survive_roundtrip(service, monkeypatch, gain, muted):
    document, _ = mixed_project(service, monkeypatch)
    settings = {"muted": muted, "gain_milli": gain}
    document["tracks"][0]["clips"][0]["audio"] = dict(settings)
    document["tracks"][1]["clips"][0]["audio"] = dict(settings)
    saved = save(service, document)
    assert saved["tracks"] == document["tracks"]
    assert service.projects.read(OWNER, saved["project_id"]) == saved


@pytest.mark.parametrize("rate", [
    {"num": True, "den": 1}, {"num": 1, "den": 1.0}, {"num": 2, "den": 2},
    {"num": 2, "den": 1}, {"num": 1, "den": 0},
    {"num": 1, "den": 1, "extra": 0}, {"num": 1}, 1,
])
def test_playback_rate_remains_exact_integer_one(service, monkeypatch, rate):
    document, _ = mixed_project(service, monkeypatch)
    document["tracks"][1]["clips"][0]["playback_rate"] = rate
    assert_rejected(service, document)


@pytest.mark.parametrize("target", ["project", "track", "clip"])
def test_unknown_fields_are_rejected(service, monkeypatch, target):
    document, _ = mixed_project(service, monkeypatch)
    value = {
        "project": document, "track": document["tracks"][0],
        "clip": document["tracks"][0]["clips"][0],
    }[target]
    value["unapproved"] = 1
    assert_rejected(service, document)


@pytest.mark.parametrize("duration", [500_000, 30_000_000])
def test_still_virtual_duration_boundaries_need_no_source_duration(service, monkeypatch, duration):
    document, assets = mixed_project(service, monkeypatch)
    assert assets["image"].metadata.duration_us is None
    document["tracks"][0]["clips"] = [clip("image", duration=duration)]
    saved = save(service, document)
    assert saved["tracks"][0]["clips"][0]["source_out_us"] == duration
    assert assets["image"].metadata.duration_us is None


@pytest.mark.parametrize("start,duration", [(0, 499_999), (0, 30_000_001), (1, 500_000)])
def test_still_spans_outside_contract_are_rejected(service, monkeypatch, start, duration):
    document, _ = mixed_project(service, monkeypatch)
    document["tracks"][0]["clips"] = [clip("image", start=start, duration=duration)]
    assert_rejected(service, document)


@pytest.mark.parametrize("name", ["video", "silent", "image", "audio"])
def test_audio_presence_must_match_verified_streams(service, monkeypatch, name):
    document, _ = mixed_project(service, monkeypatch)
    item = next(item for track in document["tracks"] for item in track["clips"]
                if item["asset_id"] == REFS[name]["asset_id"])
    item["audio"] = None if item["audio"] is not None else {"muted": False, "gain_milli": 1000}
    assert_rejected(service, document)


@pytest.mark.parametrize("name,field,value", [
    ("video", "video_streams", 0), ("video", "video_streams", True),
    ("image", "video_streams", 0), ("audio", "video_streams", 1),
    ("audio", "video_streams", 0.0), ("video", "audio_streams", True),
    ("video", "audio_streams", 2), ("silent", "audio_streams", None),
    ("image", "audio_streams", 1), ("audio", "audio_streams", 0),
    ("audio", "audio_streams", 1.0),
])
def test_contradictory_managed_stream_metadata_fails_closed(service, monkeypatch, name, field, value):
    document, assets = mixed_project(service, monkeypatch)
    setattr(assets[name].metadata, field, value)
    assert_rejected(service, document, "conflict")


@pytest.mark.parametrize("name", ["video", "audio"])
@pytest.mark.parametrize("duration", [None, True, 0, -1, 180_000_000.0, "180000000"])
def test_source_duration_requires_positive_managed_integer(service, monkeypatch, name, duration):
    document, assets = mixed_project(service, monkeypatch)
    assets[name].metadata.duration_us = duration
    assert_rejected(service, document, "conflict")


@pytest.mark.parametrize("name", ["video", "audio"])
def test_source_bounds_use_server_duration_not_project_length(service, monkeypatch, name):
    document, assets = mixed_project(service, monkeypatch)
    assets[name].metadata.duration_us = 1_999_999
    assert_rejected(service, document)


@pytest.mark.parametrize("case", ["picture_gap", "picture_overlap", "audio_overlap", "audio_order", "cross_track_id"])
def test_track_placement_and_global_clip_identity_constraints(service, monkeypatch, case):
    document, _ = mixed_project(service, monkeypatch)
    picture, audio = [track["clips"] for track in document["tracks"]]
    if case == "picture_gap":
        picture[1]["timeline_start_us"] += 1
    elif case == "picture_overlap":
        picture[1]["timeline_start_us"] -= 1
    elif case == "audio_overlap":
        audio[1]["timeline_start_us"] = 2_999_999
    elif case == "audio_order":
        audio.reverse()
    else:
        audio[0]["clip_id"] = picture[0]["clip_id"]
    assert_rejected(service, document)


@pytest.mark.parametrize("track_index,name", [(0, "audio"), (1, "video"), (1, "image")])
def test_media_kind_must_match_track(service, monkeypatch, track_index, name):
    document, _ = mixed_project(service, monkeypatch)
    document["tracks"][track_index]["clips"] = [clip(name)]
    assert_rejected(service, document)


def test_twenty_clips_per_track_and_maximum_track_end_are_independent(service, monkeypatch):
    document, _ = mixed_project(service, monkeypatch)
    for index, name in enumerate(("video", "audio")):
        document["tracks"][index]["clips"] = [
            clip(name, f"clip_{name}_{number}", duration=6_000_000, timeline=number * 6_000_000)
            for number in range(20)
        ]
    saved = save(service, document)
    assert [len(track["clips"]) for track in saved["tracks"]] == [20, 20]
    assert saved["tracks"] == document["tracks"]


@pytest.mark.parametrize("track_index,name", [(0, "video"), (1, "audio")])
def test_twenty_first_clip_is_rejected_per_track(service, monkeypatch, track_index, name):
    document, _ = mixed_project(service, monkeypatch)
    document["tracks"][track_index]["clips"] = [
        clip(name, f"clip_{name}_{number}", duration=1_000_000, timeline=number * 1_000_000)
        for number in range(21)
    ]
    assert_rejected(service, document)


@pytest.mark.parametrize("end", [120_000_000, 120_000_001])
def test_audio_tail_controls_project_duration_even_after_short_picture(service, monkeypatch, end):
    document, _ = mixed_project(service, monkeypatch)
    document["tracks"][1]["clips"] = [clip("audio", timeline=end - 2_000_000)]
    if end == 120_000_000:
        assert save(service, document)["tracks"] == document["tracks"]
    else:
        assert_rejected(service, document, "duration_limit")


def test_picture_trim_reorder_delete_do_not_ripple_independent_audio(service, monkeypatch):
    document, _ = mixed_project(service, monkeypatch)
    saved = save(service, document)
    expected_audio = deepcopy(saved["tracks"][1])
    saved["tracks"][0]["clips"] = [
        clip("silent"), clip("video", start=1_000_000, duration=1_000_000, timeline=2_000_000),
    ]
    edited = save(service, saved)
    assert edited["tracks"][1] == expected_audio
    assert service.projects.read(OWNER, edited["project_id"])["tracks"][1] == expected_audio


@pytest.mark.parametrize("reason", ["not_found", "conflict"])
def test_missing_mixed_sources_only_preserve_unchanged_clips(service, monkeypatch, reason):
    document, _ = mixed_project(service, monkeypatch)
    saved = save(service, document)

    def missing(*_):
        raise _fail(reason, "lookup")

    monkeypatch.setattr(service, "asset", missing)
    renamed = save(service, {**saved, "title": "Sources unavailable"})
    assert renamed["tracks"] == saved["tracks"]
    for change in ("gain", "mute", "position", "new_id", "bounds", "duplicate", "digest"):
        draft = deepcopy(renamed)
        item = draft["tracks"][1]["clips"][1]
        if change == "gain":
            item["audio"]["gain_milli"] = 2000
        elif change == "mute":
            item["audio"]["muted"] = True
        elif change == "position":
            item["timeline_start_us"] += 1
        elif change == "new_id":
            item["clip_id"] = "clip_new"
        elif change == "bounds":
            item["source_in_us"] += 1
            item["duration_us"] -= 1
        elif change == "duplicate":
            draft["tracks"][1]["clips"].append(clip("audio", "clip_new", timeline=12_000_000))
        else:
            draft["asset_refs"][-1]["digest"] = "sha256:" + "e" * 64
        assert_rejected(service, draft, reason if change == "digest" else "conflict")
    renamed["tracks"][1]["clips"] = []
    assert save(service, renamed)["tracks"][1]["clips"] == []


def test_missing_retained_reference_cannot_authorize_new_clip(service, monkeypatch):
    document, _ = mixed_project(service, monkeypatch)
    document["tracks"][1]["clips"] = []
    saved = save(service, document)
    lookup = service.asset

    def unavailable_audio(owner, identity):
        if identity == REFS["audio"]["asset_id"]:
            raise _fail("not_found", "lookup")
        return lookup(owner, identity)

    monkeypatch.setattr(service, "asset", unavailable_audio)
    saved["tracks"][1]["clips"] = [clip("audio")]
    assert_rejected(service, saved, "conflict")


def test_relink_revalidates_bounds_and_audio_presence(service, monkeypatch):
    document, assets = mixed_project(service, monkeypatch)
    saved = save(service, document)
    replacement = saved["tracks"][0]["clips"][0]
    replacement["asset_id"] = REFS["silent"]["asset_id"]
    assert_rejected(service, saved)
    replacement["audio"] = None
    assets["silent"].metadata.duration_us = 1_999_999
    assert_rejected(service, saved)
    assets["silent"].metadata.duration_us = 2_000_000
    assert save(service, saved)["tracks"][0]["clips"][0] == replacement


def test_schema1_default_reads_and_explicit_new_id_conversion_leave_original_bytes(service, monkeypatch):
    document, _ = mixed_project(service, monkeypatch)
    original = create(service)
    original["asset_refs"] = [deepcopy(REFS["video"])]
    original["tracks"][0]["clips"] = [clip()]
    del original["tracks"][0]["clips"][0]["audio"]
    original = save(service, original)
    original_bytes = path_for(service, original).read_bytes()
    assert original["schema_version"] == 1
    converted = deepcopy(document)
    converted["asset_refs"] = deepcopy(original["asset_refs"])
    converted["tracks"] = deepcopy(original["tracks"])
    converted["tracks"][0]["clips"][0]["audio"] = {"muted": False, "gain_milli": 1000}
    converted = save(service, converted)
    assert converted["project_id"] != original["project_id"]
    assert converted["schema_version"] == 2
    assert service.projects.read(OWNER, original["project_id"]) == original
    assert path_for(service, original).read_bytes() == original_bytes


@pytest.mark.parametrize("source,target", [(1, 2), (2, 1)])
def test_in_place_version_switch_is_rejected_even_for_empty_project(service, source, target):
    document = service.projects.create(OWNER, "Synthetic", PROFILE, schema_version=source)
    document["schema_version"] = target
    assert_rejected(service, document)


def test_missing_asset_blocks_new_id_conversion_without_touching_original(service, monkeypatch):
    document, _ = mixed_project(service, monkeypatch)
    original = save(service, document)
    original_bytes = path_for(service, original).read_bytes()
    converted = service.projects.create(OWNER, "Save as", PROFILE, schema_version=2)
    converted["asset_refs"] = deepcopy(original["asset_refs"])
    converted["tracks"] = deepcopy(original["tracks"])

    def missing(*_):
        raise _fail("not_found", "lookup")

    monkeypatch.setattr(service, "asset", missing)
    assert_rejected(service, converted, "not_found")
    assert path_for(service, original).read_bytes() == original_bytes


def test_revision_conflict_and_atomic_publication_failure_preserve_v2_snapshot(service, monkeypatch):
    document, _ = mixed_project(service, monkeypatch)
    saved = save(service, document)
    assert_rejected(service, document, "conflict")

    def fail_replace(*_):
        raise OSError("synthetic private storage failure")

    monkeypatch.setattr(store.os, "replace", fail_replace)
    saved["tracks"][1]["clips"][0]["audio"]["muted"] = True
    assert_rejected(service, saved, "disk_space")
    assert not list(service.projects.root.glob(".project-*.tmp"))


def test_unknown_persisted_version_fails_without_rewriting(service, monkeypatch):
    document, _ = mixed_project(service, monkeypatch)
    saved = save(service, document)
    saved["schema_version"] = 3
    raw = schema.encode(saved)
    path = path_for(service, saved)
    path.write_bytes(raw)
    with pytest.raises(MediaIngestError) as error:
        service.projects.read(OWNER, saved["project_id"])
    assert error.value.code == "internal"
    assert path.read_bytes() == raw
