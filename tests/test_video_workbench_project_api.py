"""Project route/asset integration using only synthetic temporary stores."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import main
import pytest

from test_video_workbench_api import runtime, PREFIX, HEADERS, upload, asset_id, FIXTURES
from video_workbench.assets import AssetService
from video_workbench.timeline.intervals import VideoInterval


PROJECTS = PREFIX + "/projects"
PROFILE = {
    "profile_id": "landscape_1080p_30", "canvas": {"width": 1920, "height": 1080},
    "fps": {"num": 30, "den": 1}, "fit_mode": "contain",
}


def create(client, title="Synthetic project"):
    response = client.post(PROJECTS, headers=HEADERS, json={"title": title, "output_profile": PROFILE})
    assert response.status_code == 201, response.text
    return response.json()


def save(client, document, expected=None):
    return client.put(
        PROJECTS + "/" + document["project_id"], headers=HEADERS,
        json={"expected_revision": document["revision"] if expected is None else expected, "document": document},
    )


def video_document(client, identity):
    asset = client.get(PREFIX + "/assets/" + identity, headers=HEADERS).json()
    document = create(client)
    document["asset_refs"] = [{
        "asset_id": identity, "kind": "video", "digest": asset["content_sha256"],
    }]
    duration = asset["metadata"]["duration_us"]
    interval = VideoInterval(duration, 100_000, duration - 100_000)
    document["tracks"][0]["clips"] = [{
        "clip_id": "clip_synthetic_video", "asset_id": identity,
        "source_in_us": interval.source_in_us, "source_out_us": interval.source_out_us,
        "timeline_start_us": 0, "duration_us": interval.duration_us,
        "playback_rate": {"num": 1, "den": 1},
    }]
    return document


@pytest.mark.parametrize("fixture", ["cfr-h264.mp4", "av-aac.mp4", "cfr-vp9.webm"])
def test_video_clip_save_split_reopen_preserves_original(runtime, monkeypatch, fixture):
    client, service = runtime
    original = (FIXTURES / fixture).read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    identity = asset_id(upload(client, fixture=fixture))
    document = video_document(client, identity)
    response = save(client, document)
    assert response.status_code == 200, response.text
    saved = response.json()
    first = saved["tracks"][0]["clips"][0]
    split_at = (first["source_in_us"] + first["source_out_us"]) // 2
    first["source_out_us"] = split_at
    first["duration_us"] = split_at - first["source_in_us"]
    second = deepcopy(document["tracks"][0]["clips"][0])
    second.update(
        clip_id="clip_synthetic_second", source_in_us=split_at,
        duration_us=second["source_out_us"] - split_at,
        timeline_start_us=first["duration_us"],
    )
    saved["tracks"][0]["clips"].append(second)
    split_response = save(client, saved)
    assert split_response.status_code == 200, split_response.text
    result = split_response.json()
    assert result["revision"] == 3
    assert sum(c["duration_us"] for c in result["tracks"][0]["clips"]) == document["tracks"][0]["clips"][0]["duration_us"]
    assert save(client, document).status_code == 409
    content_url = PREFIX + "/assets/" + identity + "/content"
    assert hashlib.sha256(client.get(content_url, headers=HEADERS).content).hexdigest() == digest
    project_path = service.projects.root / (result["project_id"] + ".json")
    persisted = project_path.read_bytes()
    service.close()
    restored = AssetService(service.media.root, service.gallery, service.videos)
    monkeypatch.setattr(main, "_workbench_asset_service", restored)
    try:
        assert client.get(PROJECTS + "/" + result["project_id"], headers=HEADERS).json() == result
        assert project_path.read_bytes() == persisted
        assert client.get(content_url, headers=HEADERS).content == original
        invalid = deepcopy(result)
        invalid["tracks"][0]["clips"][0]["source_out_us"] = 999_000_000
        assert save(client, invalid).status_code == 422
        assert project_path.read_bytes() == persisted
        assert str(service.media.root) not in split_response.text
    finally:
        restored.close()


@pytest.mark.parametrize("changed", [False, True])
def test_video_library_loss_keeps_old_clip_but_blocks_new_ranges(runtime, changed):
    client, service = runtime
    source = service.videos / "synthetic_segment.mp4"
    source.write_bytes((FIXTURES / "cfr-h264.mp4").read_bytes())
    imported = client.post(
        PREFIX + "/library", headers={**HEADERS, "X-Request-ID": "req_segment_library"},
        json={"library_kind": "video", "library_item_id": "synthetic_segment"},
    )
    document = video_document(client, asset_id(imported))
    response = save(client, document)
    assert response.status_code == 200, response.text
    saved = response.json()
    if changed:
        source.write_bytes(source.read_bytes() + b"synthetic-change")
    else:
        source.unlink()
    preserved = save(client, {**saved, "title": "Unavailable video"})
    assert preserved.status_code == 200, preserved.text
    draft = preserved.json()
    draft["tracks"][0]["clips"][0]["source_in_us"] += 1
    draft["tracks"][0]["clips"][0]["duration_us"] -= 1
    rejected = save(client, draft)
    assert rejected.status_code == 409, rejected.text
    assert rejected.json()["error"]["field"] == "tracks"
    assert client.get(PROJECTS + "/" + saved["project_id"], headers=HEADERS).json() == preserved.json()


def test_v2_mixed_media_tracks_save_and_restart_without_migrating_v1(runtime, monkeypatch):
    client, service = runtime
    old = create(client)
    old_path = service.projects.root / (old["project_id"] + ".json")
    old_bytes = old_path.read_bytes()
    created = client.post(
        PROJECTS, headers=HEADERS,
        json={"title": "Mixed synthetic project", "output_profile": PROFILE, "schema_version": 2},
    )
    assert created.status_code == 201, created.text
    document = created.json()
    assert document["schema_version"] == 2
    position = 0
    original_bytes = {}
    for index, fixture in enumerate(("av-aac.mp4", "still.png", "cfr-h264.mp4", "audio-pcm.wav")):
        identity = asset_id(upload(client, request_id=f"req_v2_media_{index}", fixture=fixture))
        view = client.get(PREFIX + "/assets/" + identity, headers=HEADERS).json()
        original_bytes[identity] = (FIXTURES / fixture).read_bytes()
        document["asset_refs"].append({
            "asset_id": identity, "kind": view["kind"], "digest": view["content_sha256"],
        })
        length = 1_000_000
        assert view["kind"] == "image" or view["metadata"]["duration_us"] >= length
        item = {
            "clip_id": f"clip_real_{index}", "asset_id": identity,
            "source_in_us": 0, "source_out_us": length,
            "timeline_start_us": 5_000_000 if view["kind"] == "audio" else position,
            "duration_us": length, "playback_rate": {"num": 1, "den": 1},
            "audio": {"muted": False, "gain_milli": 800}
            if view["metadata"]["audio_streams"] else None,
        }
        track = 1 if view["kind"] == "audio" else 0
        document["tracks"][track]["clips"].append(item)
        if track == 0:
            position += length
    response = save(client, document)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["tracks"] == document["tracks"]
    assert save(client, document).status_code == 409
    assert old_path.read_bytes() == old_bytes
    invalid = deepcopy(saved)
    invalid["tracks"][0]["clips"][0]["audio"] = None
    rejected = save(client, invalid)
    assert rejected.status_code == 422
    assert rejected.json()["error"]["field"] == "audio"
    persisted = service.projects.root / (saved["project_id"] + ".json")
    snapshot = persisted.read_bytes()
    service.close()
    restored = AssetService(service.media.root, service.gallery, service.videos)
    monkeypatch.setattr(main, "_workbench_asset_service", restored)
    try:
        assert client.get(PROJECTS + "/" + saved["project_id"], headers=HEADERS).json() == saved
        assert client.get(PROJECTS + "/" + old["project_id"], headers=HEADERS).json() == old
        assert old_path.read_bytes() == old_bytes
        assert persisted.read_bytes() == snapshot
        for identity, original in original_bytes.items():
            assert client.get(PREFIX + "/assets/" + identity + "/content", headers=HEADERS).content == original
    finally:
        restored.close()


@pytest.mark.parametrize("version", [None, True, False, "2", 2.0, 0, -1, 3])
def test_create_v2_rejects_invalid_explicit_version_without_writes(runtime, version):
    client, service = runtime
    response = client.post(
        PROJECTS, headers=HEADERS,
        json={"title": "Invalid version", "output_profile": PROFILE, "schema_version": version},
    )
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "schema_version"
    assert not service.projects.root.exists()


def test_v2_create_and_mutations_keep_auth_and_unknown_field_boundary(runtime):
    client, service = runtime
    body = {"title": "Synthetic V2", "output_profile": PROFILE, "schema_version": 2}
    assert client.post(PROJECTS, json=body).status_code == 401
    assert client.post(PROJECTS, headers={"X-Admin-Key": HEADERS["X-Admin-Key"]}, json=body).status_code == 401
    assert not service.projects.root.exists()
    assert client.post(PROJECTS, headers=HEADERS, json={**body, "migration": True}).status_code == 422
    assert not service.projects.root.exists()


def test_create_read_save_and_reopen_with_real_asset(runtime, monkeypatch):
    client, service = runtime
    document = create(client)
    identity = asset_id(upload(client, fixture="still.png"))
    asset = client.get(PREFIX + "/assets/" + identity, headers=HEADERS).json()
    document["asset_refs"] = [{"asset_id": identity, "kind": "image", "digest": asset["content_sha256"]}]
    document["title"] = "Renamed synthetic project"
    response = save(client, document)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["revision"] == 2
    assert saved["created_at"] == document["created_at"]
    assert saved["tracks"] == document["tracks"]
    assert saved["asset_refs"] == document["asset_refs"]
    assert set(saved) == {
        "schema_version", "project_id", "revision", "title", "output_profile",
        "asset_refs", "tracks", "candidate_refs", "created_at", "updated_at",
    }
    assert response.headers["cache-control"] == "private, no-store"
    stale = save(client, document)
    assert stale.status_code == 409
    path = PROJECTS + "/" + saved["project_id"]
    assert client.get(path, headers=HEADERS).json() == saved
    service.close()
    restored = AssetService(service.media.root, service.gallery, service.videos)
    monkeypatch.setattr(main, "_workbench_asset_service", restored)
    assert client.get(path, headers=HEADERS).json() == saved
    assert client.get(PREFIX + "/assets/" + identity, headers=HEADERS).status_code == 200
    assert str(service.media.root) not in response.text
    restored.close()


@pytest.mark.parametrize("headers", [
    {}, {"X-Admin-Key": "wrong"}, {"X-Admin-Key": HEADERS["X-Admin-Key"]},
    {**HEADERS, "Origin": "https://untrusted.invalid"},
    {**HEADERS, "Origin": "null"},
    {**HEADERS, "Sec-Fetch-Site": "cross-site"},
])
def test_project_mutation_auth_precedes_storage(runtime, headers):
    client, service = runtime
    assert client.post(PROJECTS, headers=headers, json={"title": "Synthetic", "output_profile": PROFILE}).status_code == 401
    assert client.put(PROJECTS + "/prj_" + "0" * 32, headers=headers, json={}).status_code == 401
    assert client.get(PROJECTS + "/prj_" + "0" * 32).status_code == 401
    assert not service.media.root.exists()


@pytest.mark.parametrize("body", [
    b'{"title":"A","title":"B","output_profile":{}}',
    b'{"title":"A","output_profile":NaN}',
    b'{"title":"A","output_profile":Infinity}',
    b"[" * 2000, b" " * 4097, b"\xff",
    b'{"title":"A","output_profile":{},"api_key":"synthetic"}',
])
def test_create_rejects_malformed_duplicate_nonfinite_or_unknown_fields(runtime, body):
    client, _ = runtime
    response = client.post(PROJECTS, headers=HEADERS, content=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_project_routes_reject_queries_and_oversized_save(runtime):
    client, service = runtime
    document = create(client)
    path = PROJECTS + "/" + document["project_id"]
    for response in (
        client.post(PROJECTS + "?extra=1", headers=HEADERS, json={"title": "Synthetic", "output_profile": PROFILE}),
        client.get(path + "?extra=1", headers=HEADERS),
        client.put(path + "?extra=1", headers=HEADERS, json={"expected_revision": 1, "document": document}),
        client.put(path, headers=HEADERS, content=b" " * (4 * 1024 * 1024 + 1025)),
    ):
        assert response.status_code == 422
    assert client.get(path, headers=HEADERS).json() == document
    assert len(list((service.media.root / "projects").glob("prj_*.json"))) == 1


@pytest.mark.parametrize("change", [
    {"schema_version": 2}, {"schema_version": True}, {"revision": True},
    {"project_id": "prj_" + "0" * 32}, {"created_at": "2000-01-01T00:00:00Z"},
    {"updated_at": "2000-01-01T00:00:00Z"}, {"path": "/synthetic/path"},
    {"title": "\x00"}, {"title": "x" * 201},
    {"asset_refs": [{"asset_id": "../escape", "kind": "image", "digest": "sha256:" + "0" * 64}]},
])
def test_invalid_document_never_changes_last_valid_snapshot(runtime, change):
    client, service = runtime
    document = create(client)
    file = service.media.root / "projects" / (document["project_id"] + ".json")
    before = file.read_bytes()
    response = save(client, {**document, **change})
    assert response.status_code in {404, 409, 422}, response.text
    assert file.read_bytes() == before
    assert client.get(PROJECTS + "/" + document["project_id"], headers=HEADERS).json() == document


def test_unimplemented_audio_and_candidates_are_explicitly_rejected(runtime):
    client, _ = runtime
    document = create(client)
    clip = deepcopy(document)
    clip["tracks"][1]["clips"] = [{"clip_id": "clip_synthetic"}]
    candidate = deepcopy(document)
    candidate["candidate_refs"] = ["ast_synthetic"]
    for draft in (clip, candidate):
        response = save(client, draft)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "unsupported_capability"


def test_new_reference_digest_and_kind_are_verified(runtime):
    client, _ = runtime
    document = create(client)
    identity = asset_id(upload(client, fixture="still.png"))
    asset = client.get(PREFIX + "/assets/" + identity, headers=HEADERS).json()
    for reference in (
        {"asset_id": identity, "kind": "image", "digest": "sha256:" + "0" * 64},
        {"asset_id": identity, "kind": "video", "digest": asset["content_sha256"]},
        {"asset_id": "ast_" + "0" * 32, "kind": "image", "digest": asset["content_sha256"]},
    ):
        response = save(client, {**document, "asset_refs": [reference]})
        assert response.status_code in {404, 409, 422}
    assert client.get(PROJECTS + "/" + document["project_id"], headers=HEADERS).json() == document


@pytest.mark.parametrize("change", ["missing", "changed"])
def test_existing_unavailable_library_reference_survives_read_and_rename(runtime, change):
    client, service = runtime
    source = service.gallery / "synthetic.png"
    source.write_bytes((FIXTURES / "still.png").read_bytes())
    imported = client.post(
        PREFIX + "/library", headers={**HEADERS, "X-Request-ID": "req_project_library"},
        json={"library_kind": "image", "library_item_id": "synthetic"},
    )
    identity = asset_id(imported)
    asset = client.get(PREFIX + "/assets/" + identity, headers=HEADERS).json()
    document = create(client)
    document["asset_refs"] = [{"asset_id": identity, "kind": "image", "digest": asset["content_sha256"]}]
    saved = save(client, document)
    assert saved.status_code == 200, saved.text
    document = saved.json()
    if change == "missing":
        source.unlink()
    else:
        source.write_bytes(source.read_bytes() + b"synthetic change")
    assert client.get(PROJECTS + "/" + document["project_id"], headers=HEADERS).json() == document
    assert client.get(PREFIX + "/assets/" + identity, headers=HEADERS).status_code in {404, 409}
    document["title"] = "Rename while reference unavailable"
    renamed = save(client, document)
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["asset_refs"] == document["asset_refs"]
    other = create(client, "New project cannot reuse unavailable source")
    assert save(client, {**other, "asset_refs": document["asset_refs"]}).status_code in {404, 409}


def test_two_simultaneous_saves_cannot_overwrite_each_other(runtime):
    client, _ = runtime
    document = create(client)

    def competing_save(title):
        return save(client, {**document, "title": title})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(competing_save, ("Synthetic A", "Synthetic B")))
    assert sorted(r.status_code for r in responses) == [200, 409]
    winner = next(r.json() for r in responses if r.status_code == 200)
    assert winner["revision"] == 2
    assert client.get(PROJECTS + "/" + document["project_id"], headers=HEADERS).json() == winner


@pytest.mark.parametrize("moment", ["before", "after"])
@pytest.mark.parametrize("with_clip", [False, True])
def test_process_crash_at_replace_preserves_valid_snapshot_and_unknown_files(runtime, monkeypatch, moment, with_clip):
    client, service = runtime
    if with_clip:
        document = video_document(client, asset_id(upload(client)))
        response = save(client, document)
        assert response.status_code == 200, response.text
        document = response.json()
    else:
        document = create(client)
    folder = service.media.root / "projects"
    file = folder / (document["project_id"] + ".json")
    before = file.read_bytes()
    unknown = folder / ".unclaimed-synthetic"
    unknown.write_bytes(b"must be retained")
    service.close()
    script = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from video_workbench.assets import AssetService, WORKSPACE_OWNER
service = AssetService(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
document = service.projects.read(WORKSPACE_OWNER, sys.argv[5])
document["title"] = "Interrupted synthetic save"
original_replace = os.replace
def crash_before_replace(source, target):
    if Path(target).name == document["project_id"] + ".json":
        if sys.argv[6] == "after":
            original_replace(source, target)
        os._exit(73)
    return original_replace(source, target)
os.replace = crash_before_replace
service.projects.save(WORKSPACE_OWNER, document["project_id"], document["revision"], document)
os._exit(74)
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(Path(__file__).resolve().parents[1]),
         str(service.media.root), str(service.gallery), str(service.videos), document["project_id"], moment],
        capture_output=True, timeout=20,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    assert result.returncode == 73, result.stderr.decode(errors="replace")
    expected = document
    if moment == "before":
        assert file.read_bytes() == before
    else:
        expected = json.loads(file.read_bytes())
        assert expected["revision"] == document["revision"] + 1
        assert expected["title"] == "Interrupted synthetic save"
    remnants = set(folder.iterdir()) - {file, unknown}
    assert bool(remnants) == (moment == "before")
    restored = AssetService(service.media.root, service.gallery, service.videos)
    monkeypatch.setattr(main, "_workbench_asset_service", restored)
    assert client.get(PROJECTS + "/" + document["project_id"], headers=HEADERS).json() == expected
    assert unknown.read_bytes() == b"must be retained"
    assert all(path.exists() for path in remnants)
    expected["title"] = "Explicit save after restart"
    assert save(client, expected).status_code == 200
    assert all(path.exists() for path in remnants)
    restored.close()


def test_corrupt_or_future_snapshot_is_not_rewritten(runtime):
    client, service = runtime
    document = create(client)
    file = service.media.root / "projects" / (document["project_id"] + ".json")
    for raw in (
        b"{", json.dumps({**document, "schema_version": 999}).encode(),
        json.dumps({**document, "secret": "synthetic-extra-field"}).encode(),
    ):
        file.write_bytes(raw)
        response = client.get(PROJECTS + "/" + document["project_id"], headers=HEADERS)
        assert response.status_code in {422, 500}
        assert str(file) not in response.text
        assert file.read_bytes() == raw
