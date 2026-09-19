"""Frozen video-clip persistence in isolated, synthetic project stores."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from test_video_workbench_projects import (
    OWNER, create, path_for, save, service,
)
from video_workbench.assets import AssetService
from video_workbench.media import MediaIngestError
from video_workbench.media.ingest import _fail
from video_workbench.projects import schema


VIDEO_REF = {
    "asset_id": "ast_synthetic_video", "kind": "video",
    "digest": "sha256:" + "b" * 64,
}


def clip(identity="clip_synthetic", *, start=0, end=2_000_000, timeline=0):
    return {
        "clip_id": identity, "asset_id": VIDEO_REF["asset_id"],
        "source_in_us": start, "source_out_us": end,
        "timeline_start_us": timeline, "duration_us": end - start,
        "playback_rate": {"num": 1, "den": 1},
    }


def video_project(service, monkeypatch, *, duration=180_000_000):
    asset = SimpleNamespace(
        asset_id=VIDEO_REF["asset_id"], kind="video", state="ready",
        content_sha256=VIDEO_REF["digest"].removeprefix("sha256:"),
        metadata=SimpleNamespace(duration_us=duration, video_streams=1),
    )
    monkeypatch.setattr(service, "asset", lambda owner, identity: asset)
    document = create(service)
    document["asset_refs"] = [dict(VIDEO_REF)]
    document["tracks"][0]["clips"] = [clip()]
    return document, asset


def assert_rejected(service, document, *, code="invalid_request"):
    before = path_for(service, document).read_bytes()
    draft = deepcopy(document)
    with pytest.raises(MediaIngestError) as error:
        save(service, document)
    assert error.value.code == code
    assert path_for(service, document).read_bytes() == before
    assert document == draft


def test_video_interval_roundtrip_detached_and_restart_preserves_bytes(service, monkeypatch):
    document, _ = video_project(service, monkeypatch)
    document["tracks"][0]["clips"] = [clip(start=150_000_000, end=180_000_000)]
    draft = deepcopy(document)
    result = save(service, document)
    assert result["schema_version"] == 1
    assert result["revision"] == 2
    assert result["tracks"] == draft["tracks"]
    assert document == draft
    raw = path_for(service, result).read_bytes()
    result["tracks"][0]["clips"][0]["source_out_us"] = 1
    assert service.projects.read(OWNER, document["project_id"])["tracks"] == draft["tracks"]
    service.close()
    restored = AssetService(service.media.root, service.gallery, service.videos)
    try:
        assert restored.projects.read(OWNER, document["project_id"])["tracks"] == draft["tracks"]
        assert path_for(restored, document).read_bytes() == raw
    finally:
        restored.close()


@pytest.mark.parametrize("field", [
    "source_in_us", "source_out_us", "timeline_start_us", "duration_us",
])
@pytest.mark.parametrize("value", [True, False, 1.0, "1", None, float("nan"), float("inf")])
def test_clip_times_are_strict_integers(service, monkeypatch, field, value):
    document, _ = video_project(service, monkeypatch)
    document["tracks"][0]["clips"][0][field] = value
    assert_rejected(service, document)


@pytest.mark.parametrize("change", [
    {"source_in_us": -1},
    {"source_out_us": 0},
    {"source_in_us": 2_000_001},
    {"duration_us": 0},
    {"duration_us": 1_999_999},
    {"timeline_start_us": 1},
    {"clip_id": ""},
    {"clip_id": "../escape"},
    {"clip_id": "x" * 129},
    {"clip_id": []},
    {"asset_id": "ast_unknown"},
    {"asset_id": "../escape"},
    {"source_duration_us": 999_999_999},
    {"muted": True},
    {"gain": 1},
    {"playback_rate": {"num": True, "den": 1}},
    {"playback_rate": {"num": 1.0, "den": 1}},
    {"playback_rate": {"num": 1, "den": False}},
    {"playback_rate": {"num": 2, "den": 2}},
    {"playback_rate": {"num": 1, "den": 1, "extra": 0}},
    {"playback_rate": 1},
])
def test_invalid_clip_shape_never_changes_snapshot(service, monkeypatch, change):
    document, _ = video_project(service, monkeypatch)
    document["tracks"][0]["clips"][0].update(change)
    assert_rejected(service, document)


@pytest.mark.parametrize("field", list(clip()))
def test_missing_clip_fields_are_rejected(service, monkeypatch, field):
    document, _ = video_project(service, monkeypatch)
    del document["tracks"][0]["clips"][0][field]
    assert_rejected(service, document)


@pytest.mark.parametrize("count", [1, 20])
def test_contiguous_videos_at_exact_project_limit(service, monkeypatch, count):
    document, _ = video_project(service, monkeypatch)
    duration = 120_000_000 // count
    document["tracks"][0]["clips"] = [
        clip(f"clip_{index}", end=duration, timeline=index * duration)
        for index in range(count)
    ]
    saved = save(service, document)
    assert sum(item["duration_us"] for item in saved["tracks"][0]["clips"]) == 120_000_000


@pytest.mark.parametrize("case", ["count", "duration", "duplicate", "gap", "overlap"])
def test_aggregate_constraints(service, monkeypatch, case):
    document, _ = video_project(service, monkeypatch)
    items = [clip(), clip("clip_second", timeline=2_000_000)]
    code = "invalid_request"
    if case == "count":
        items = [clip(f"clip_{index}", end=1, timeline=index) for index in range(21)]
    elif case == "duration":
        items = [clip(end=60_000_000), clip("clip_second", end=60_000_001, timeline=60_000_000)]
        code = "duration_limit"
    elif case == "duplicate":
        items[1]["clip_id"] = items[0]["clip_id"]
    elif case == "gap":
        items[1]["timeline_start_us"] += 1
    else:
        items[1]["timeline_start_us"] -= 1
    document["tracks"][0]["clips"] = items
    assert_rejected(service, document, code=code)


@pytest.mark.parametrize("kind", ["image", "audio"])
def test_nonvideo_picture_clips_remain_explicitly_unsupported(service, monkeypatch, kind):
    document, _ = video_project(service, monkeypatch)
    document["asset_refs"][0]["kind"] = kind
    assert_rejected(service, document, code="unsupported_capability")


def test_server_duration_not_browser_claim_controls_bounds(service, monkeypatch):
    document, _ = video_project(service, monkeypatch, duration=1_999_999)
    assert_rejected(service, document)


@pytest.mark.parametrize("value", [None, True, 0, -1, "2000000", 2_000_000.0])
def test_invalid_managed_duration_fails_closed(service, monkeypatch, value):
    document, _ = video_project(service, monkeypatch, duration=value)
    assert_rejected(service, document, code="conflict")


def test_verified_asset_lookup_is_reused_for_multiple_clips(service, monkeypatch):
    document, asset = video_project(service, monkeypatch)
    calls = []

    def lookup(owner, identity):
        calls.append((owner, identity))
        return asset

    monkeypatch.setattr(service, "asset", lookup)
    document["tracks"][0]["clips"].append(clip("clip_second", timeline=2_000_000))
    save(service, document)
    assert calls == [(OWNER, VIDEO_REF["asset_id"])]


@pytest.mark.parametrize("reason", ["not_found", "conflict"])
def test_unavailable_source_can_preserve_but_not_change_or_duplicate_clip(service, monkeypatch, reason):
    document, _ = video_project(service, monkeypatch)
    saved = save(service, document)

    def unavailable(owner, identity):
        raise _fail(reason, "lookup", field="asset_id")

    monkeypatch.setattr(service, "asset", unavailable)
    assert service.projects.read(OWNER, saved["project_id"]) == saved
    renamed = save(service, {**saved, "title": "Source missing"})
    assert renamed["tracks"] == saved["tracks"]
    for change in ("range", "identity", "duplicate", "digest"):
        draft = deepcopy(renamed)
        items = draft["tracks"][0]["clips"]
        if change == "range":
            items[0].update(source_out_us=1_000_000, duration_us=1_000_000)
        elif change == "identity":
            items[0]["clip_id"] = "clip_changed"
        elif change == "duplicate":
            items.append(clip("clip_duplicate", timeline=2_000_000))
        else:
            draft["asset_refs"][0]["digest"] = "sha256:" + "c" * 64
        assert_rejected(service, draft, code=reason if change == "digest" else "conflict")
    renamed["tracks"][0]["clips"] = []
    removed = save(service, renamed)
    assert removed["tracks"][0]["clips"] == []
    assert removed["asset_refs"] == saved["asset_refs"]


def test_retained_reference_without_clip_cannot_authorize_new_interval(service, monkeypatch):
    document, _ = video_project(service, monkeypatch)
    document["tracks"][0]["clips"] = []
    saved = save(service, document)
    monkeypatch.setattr(service, "asset", lambda *_: (_ for _ in ()).throw(_fail("not_found", "lookup")))
    saved["tracks"][0]["clips"] = [clip()]
    assert_rejected(service, saved, code="conflict")


def test_retained_reference_does_not_hide_authorization_error(service, monkeypatch):
    document, _ = video_project(service, monkeypatch)
    saved = save(service, document)
    monkeypatch.setattr(service, "asset", lambda *_: (_ for _ in ()).throw(_fail("forbidden", "ownership")))
    assert_rejected(service, saved, code="forbidden")


def test_missing_clip_cannot_be_ripple_moved(service, monkeypatch):
    document, _ = video_project(service, monkeypatch)
    document["tracks"][0]["clips"].append(clip("clip_second", timeline=2_000_000))
    saved = save(service, document)
    monkeypatch.setattr(service, "asset", lambda *_: (_ for _ in ()).throw(_fail("not_found", "lookup")))
    moved = deepcopy(saved)
    moved["tracks"][0]["clips"].pop(0)
    moved["tracks"][0]["clips"][0]["timeline_start_us"] = 0
    assert_rejected(service, moved, code="conflict")


def test_changed_ready_asset_cannot_authorize_new_range(service, monkeypatch):
    document, asset = video_project(service, monkeypatch)
    saved = save(service, document)
    asset.content_sha256 = "c" * 64
    assert save(service, saved)["tracks"] == saved["tracks"]
    saved = service.projects.read(OWNER, saved["project_id"])
    saved["tracks"][0]["clips"][0].update(source_in_us=1, duration_us=1_999_999)
    assert_rejected(service, saved, code="conflict")


def test_stale_segment_draft_and_write_failure_preserve_snapshot(service, monkeypatch):
    document, _ = video_project(service, monkeypatch)
    saved = save(service, document)
    assert_rejected(service, document, code="conflict")
    saved["tracks"][0]["clips"][0].update(source_in_us=1, duration_us=1_999_999)

    def fail_write(*_):
        raise _fail("disk_space", "publish")

    monkeypatch.setattr(service.projects, "_write", fail_write)
    assert_rejected(service, saved, code="disk_space")


def test_read_detects_invalid_persisted_clip_without_rewriting(service, monkeypatch):
    document, _ = video_project(service, monkeypatch)
    saved = save(service, document)
    saved["tracks"][0]["clips"][0]["duration_us"] = 1
    path = path_for(service, saved)
    raw = schema.encode(saved)
    path.write_bytes(raw)
    with pytest.raises(MediaIngestError) as error:
        service.projects.read(OWNER, saved["project_id"])
    assert error.value.code == "internal"
    assert path.read_bytes() == raw
