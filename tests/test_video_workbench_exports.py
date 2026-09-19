"""Export-plan/job/publication journeys against synthetic local storage."""

from copy import deepcopy
from datetime import timedelta
import hashlib
from pathlib import Path
import time

import main
import pytest
from video_workbench import exports

from test_video_workbench_api import HEADERS, PREFIX, asset_id, runtime, upload


PROFILE = {
    "profile_id": "landscape_1080p_30",
    "canvas": {"width": 1920, "height": 1080},
    "fps": {"num": 30, "den": 1},
    "fit_mode": "contain",
}


def create(client, *, schema_version=2):
    result = client.post(
        PREFIX + "/projects", headers=HEADERS,
        json={"title": "Export synthetic", "output_profile": PROFILE, "schema_version": schema_version},
    )
    assert result.status_code == 201, result.text
    return result.json()


def save(client, document):
    result = client.put(
        PREFIX + "/projects/" + document["project_id"], headers=HEADERS,
        json={"expected_revision": document["revision"], "document": document},
    )
    assert result.status_code == 200, result.text
    return result.json()


def wait(client, job_id, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = client.get(PREFIX + "/exports/" + job_id, headers=HEADERS)
        assert result.status_code == 200, result.text
        data = result.json()
        if data["job"]["state"] in {"succeeded", "failed", "cancelled", "interrupted"}:
            return data
        time.sleep(.05)
    pytest.fail("export did not settle")


def project_with_clip(client, fixture="cfr-h264.mp4", *, schema_version=2):
    identity = asset_id(upload(client, request_id="export_upload_" + fixture.replace(".", "_"), fixture=fixture))
    asset = client.get(PREFIX + "/assets/" + identity, headers=HEADERS).json()
    document = create(client, schema_version=schema_version)
    document["asset_refs"] = [{
        "asset_id": identity, "kind": asset["kind"], "digest": asset["content_sha256"],
    }]
    duration = 3_000_000 if asset["kind"] == "image" else min(asset["metadata"]["duration_us"], 500_000)
    clip = {
        "clip_id": "clip_export_source", "asset_id": identity,
        "source_in_us": 0, "source_out_us": duration, "timeline_start_us": 0,
        "duration_us": duration, "playback_rate": {"num": 1, "den": 1},
    }
    if schema_version == 2:
        clip["audio"] = {"muted": False, "gain_milli": 1000} if asset["metadata"]["audio_streams"] else None
    document["tracks"][0]["clips"] = [clip]
    return save(client, document), identity


def test_plan_exact_view_and_rejects_unknown_or_stale_revision(runtime):
    client, _service = runtime
    document, _identity = project_with_clip(client)
    result = client.post(
        PREFIX + "/export-plans", headers=HEADERS,
        json={"project_id": document["project_id"], "expected_revision": document["revision"]},
    )
    assert result.status_code == 200, result.text
    plan = result.json()
    assert set(plan) == {
        "contract_version", "plan_id", "project_id", "project_revision",
        "snapshot_sha256", "output_profile", "duration_us", "has_audio",
        "warnings", "created_at", "expires_at",
    }
    assert plan["contract_version"] == 1
    assert plan["project_revision"] == document["revision"]
    assert client.post(PREFIX + "/export-plans", headers=HEADERS, json={
        "project_id": document["project_id"], "expected_revision": document["revision"], "extra": 1,
    }).status_code == 422
    stale = deepcopy(document)
    stale["title"] = "Changed"
    newer = save(client, stale)
    conflict = client.post(PREFIX + "/export-plans", headers=HEADERS, json={
        "project_id": document["project_id"], "expected_revision": document["revision"],
    })
    assert conflict.status_code == 409
    assert newer["revision"] != document["revision"]


def test_submit_is_idempotent_survives_restart_and_publish_is_idempotent(runtime, monkeypatch):
    client, service = runtime
    document, identity = project_with_clip(client, fixture="still.png")
    plan = client.post(PREFIX + "/export-plans", headers=HEADERS, json={
        "project_id": document["project_id"], "expected_revision": document["revision"],
    }).json()
    first = client.post(PREFIX + "/exports", headers=HEADERS, json={
        "plan_id": plan["plan_id"], "idempotency_key": "export-idempotent",
    })
    assert first.status_code == 202
    first_body = first.json()
    assert set(first_body) == {"job", "error"} and first_body["error"] is None
    job_id = first_body["job"]["job_id"]
    second = client.post(PREFIX + "/exports", headers=HEADERS, json={
        "plan_id": plan["plan_id"], "idempotency_key": "export-idempotent",
    })
    assert second.status_code == 202
    assert second.json()["job"]["job_id"] == job_id
    settled = wait(client, job_id)
    assert settled["job"]["state"] == "succeeded", settled
    assert settled["error"] is None
    derived_id = settled["job"]["asset_ids"][0]
    view = client.get(PREFIX + "/assets/" + derived_id, headers=HEADERS)
    assert view.status_code == 200 and view.json()["origin"] == "derived"
    assert client.get(PREFIX + "/assets/" + identity, headers=HEADERS).status_code == 200
    service.close()
    restored = type(service)(service.media.root, service.gallery, service.videos)
    monkeypatch.setattr(main, "_workbench_asset_service", restored)
    try:
        assert client.get(PREFIX + "/assets/" + derived_id, headers=HEADERS).status_code == 200
        published = client.post(PREFIX + "/exports/" + job_id + "/publish", headers=HEADERS, json={})
        assert published.status_code == 200, published.text
        payload = published.json()
        assert payload["asset_id"] == derived_id
        repeated = client.post(PREFIX + "/exports/" + job_id + "/publish", headers=HEADERS, json={})
        assert repeated.json() == payload
        library = restored.videos / (payload["library_item_id"] + ".mp4")
        assert library.is_file()
        assert hashlib.sha256(library.read_bytes()).hexdigest() == view.json()["content_sha256"].split(":", 1)[1]
    finally:
        restored.close()


def test_submit_rejects_changed_project_and_different_idempotency_intent(runtime, monkeypatch):
    client, _service = runtime
    document, _identity = project_with_clip(client)
    plan = client.post(PREFIX + "/export-plans", headers=HEADERS, json={
        "project_id": document["project_id"], "expected_revision": document["revision"],
    }).json()
    changed = deepcopy(document)
    changed["title"] = "Changed before submit"
    save(client, changed)
    result = client.post(PREFIX + "/exports", headers=HEADERS, json={
        "plan_id": plan["plan_id"], "idempotency_key": "stale-plan",
    })
    assert result.status_code == 409
    later = exports._now() + timedelta(minutes=16)
    monkeypatch.setattr(exports, "_now", lambda: later)
    result = client.post(PREFIX + "/exports", headers=HEADERS, json={
        "plan_id": plan["plan_id"], "idempotency_key": "expired-plan",
    })
    assert result.status_code == 409


def test_cancel_empty_body_and_no_private_paths_in_failure(runtime):
    client, _service = runtime
    document, _identity = project_with_clip(client, fixture="cfr-h264.mp4")
    plan = client.post(PREFIX + "/export-plans", headers=HEADERS, json={
        "project_id": document["project_id"], "expected_revision": document["revision"],
    }).json()
    submitted = client.post(PREFIX + "/exports", headers=HEADERS, json={
        "plan_id": plan["plan_id"], "idempotency_key": "cancel-export",
    }).json()
    job_id = submitted["job"]["job_id"]
    cancelled = client.post(PREFIX + "/exports/" + job_id + "/cancel", headers=HEADERS, json={})
    assert cancelled.status_code == 200
    settled = wait(client, job_id)
    assert settled["job"]["state"] in {"cancelled", "succeeded"}
    assert "_pytest" not in cancelled.text
    assert "storage" not in cancelled.text
