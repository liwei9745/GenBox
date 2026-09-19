"""Strict approved export API boundaries; real synthetic rendering unless fault-labelled."""

from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import json
import threading
import time

import main
import pytest

from test_video_workbench_api import HEADERS, PREFIX, runtime
from test_video_workbench_exports import project_with_clip, save
from video_workbench.assets import WORKSPACE_OWNER
from video_workbench.media import MediaIngestError
from video_workbench.media.ingest import _fail
from video_workbench import exports


JOB_FIELDS = {
    "job_id", "operation", "state", "stage", "progress", "asset_ids",
    "project_id", "request_id", "created_at", "updated_at",
}
ERROR_FIELDS = {"code", "stage", "message", "retryable", "field"}
PLAN_FIELDS = {
    "contract_version", "plan_id", "project_id", "project_revision",
    "snapshot_sha256", "output_profile", "duration_us", "has_audio",
    "warnings", "created_at", "expires_at",
}
FAKE_JOB = "exp_" + "a" * 32


def no_store(response):
    assert "no-store" in response.headers.get("cache-control", "")


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    no_store(response)
    data = response.json()
    assert set(data) == {"error"}
    assert set(data["error"]) == ERROR_FIELDS
    assert data["error"]["code"] == code
    assert type(data["error"]["retryable"]) is bool
    assert data["error"]["field"] is None or type(data["error"]["field"]) is str
    return data["error"]


def assert_envelope(response, status=200):
    assert response.status_code == status, response.text
    no_store(response)
    data = response.json()
    assert set(data) == {"job", "error"}
    assert set(data["job"]) == JOB_FIELDS
    assert data["job"]["operation"] == "export"
    assert data["job"]["progress"] is None or (
        type(data["job"]["progress"]) in {float, int} and 0 <= data["job"]["progress"] <= 1
    )
    if data["error"] is not None:
        assert set(data["error"]) == ERROR_FIELDS
        assert type(data["error"]["retryable"]) is bool
        assert data["error"]["field"] is None or type(data["error"]["field"]) is str
    return data


def plan_for(client, document):
    response = client.post(PREFIX + "/export-plans", headers=HEADERS, json={
        "project_id": document["project_id"], "expected_revision": document["revision"],
    })
    assert response.status_code == 200, response.text
    no_store(response)
    data = response.json()
    assert set(data) == PLAN_FIELDS
    return data


def submit(client, plan, key="synthetic-contract-export"):
    return client.post(PREFIX + "/exports", headers=HEADERS, json={
        "plan_id": plan["plan_id"], "idempotency_key": key,
    })


def settle(client, identity, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = assert_envelope(client.get(PREFIX + "/exports/" + identity, headers=HEADERS))
        if data["job"]["state"] in {"succeeded", "failed", "cancelled", "interrupted"}:
            return data
        time.sleep(.03)
    pytest.fail("Synthetic export failed to settle")


def completed(runtime, *, portrait=False):
    client, service = runtime
    document, source_id = project_with_clip(client, fixture="av-aac.mp4")
    if portrait:
        document["output_profile"]["profile_id"] = "portrait_1080p_30"
        document["output_profile"]["canvas"] = {"width": 1080, "height": 1920}
        document = save(client, document)
    source = service.asset(WORKSPACE_OWNER, source_id)
    before = source.storage_path.read_bytes()
    plan = plan_for(client, document)
    submitted = assert_envelope(submit(client, plan), 202)
    result = settle(client, submitted["job"]["job_id"])
    assert result["job"]["state"] == "succeeded", result
    assert result["error"] is None
    assert source.storage_path.read_bytes() == before
    return document, plan, result


def files_under(path):
    return {str(item.relative_to(path)): item.read_bytes()
            for item in path.rglob("*") if item.is_file()} if path.exists() else {}


@pytest.mark.parametrize("action", ["cancel", "publish"])
@pytest.mark.parametrize("body", [b"", b"null", b"[]", b"true", b'""', b'{"extra":1}', b'{"job_id":"x"}', b"{"])
def test_cancel_publish_require_exact_json_object_before_lookup(runtime, action, body):
    client, service = runtime
    before = files_under(service.media.root)
    response = client.post(PREFIX + "/exports/" + FAKE_JOB + "/" + action,
                           headers={**HEADERS, "Content-Type": "application/json"}, content=body)
    assert_error(response, 422, "invalid_request")
    assert files_under(service.media.root) == before


@pytest.mark.parametrize("action", ["cancel", "publish"])
def test_explicit_empty_object_is_valid_request_not_missing_body(runtime, action):
    client, _ = runtime
    response = client.post(PREFIX + "/exports/" + FAKE_JOB + "/" + action, headers=HEADERS, json={})
    assert_error(response, 404, "not_found")


@pytest.mark.parametrize("route,body", [
    ("/export-plans", {"project_id": "prj_" + "a" * 32, "expected_revision": 1}),
    ("/exports", {"plan_id": "pln_" + "a" * 32, "idempotency_key": "contract-auth"}),
    ("/exports/" + FAKE_JOB + "/cancel", {}),
    ("/exports/" + FAKE_JOB + "/publish", {}),
])
@pytest.mark.parametrize("headers", [
    {}, {"X-Admin-Key": "wrong", "Origin": "http://testserver"},
    {"X-Admin-Key": HEADERS["X-Admin-Key"]},
    {**HEADERS, "Origin": "https://untrusted.invalid"},
    {**HEADERS, "Sec-Fetch-Site": "cross-site"},
])
def test_export_auth_csrf_precedes_all_storage_effects(runtime, route, body, headers):
    client, service = runtime
    response = client.post(PREFIX + route, headers=headers, json=body)
    assert_error(response, 401, "auth_required")
    assert not service.media.root.exists()
    assert not list(service.videos.iterdir())


def test_export_read_requires_auth_and_rejects_query(runtime):
    client, service = runtime
    assert_error(client.get(PREFIX + "/exports/" + FAKE_JOB), 401, "auth_required")
    assert_error(client.get(PREFIX + "/exports/" + FAKE_JOB + "?path=anything", headers=HEADERS),
                 422, "invalid_request")
    assert not service.media.root.exists()


@pytest.mark.parametrize("route,body", [
    ("/export-plans", {"project_id": "prj_" + "a" * 32, "expected_revision": True}),
    ("/export-plans", {"project_id": "prj_" + "a" * 32, "expected_revision": 1.0}),
    ("/export-plans", {"project_id": "prj_" + "a" * 32, "expected_revision": 1, "output_profile": {}}),
    ("/exports", {"plan_id": "pln_" + "a" * 32, "idempotency_key": "bounded", "path": "elsewhere"}),
    ("/exports", {"plan_id": "pln_" + "a" * 32, "idempotency_key": True}),
    ("/exports", {"plan_id": "pln_" + "a" * 32, "idempotency_key": "../outside"}),
])
def test_export_admission_is_exact_and_does_not_invent_job(runtime, route, body):
    client, service = runtime
    response = client.post(PREFIX + route, headers=HEADERS, json=body)
    assert_error(response, 422, "invalid_request")
    assert not list(service.exports.jobs_root.glob("*.json"))


def test_plan_lifetime_exact_profile_snapshot_and_no_render(runtime):
    client, service = runtime
    document, _ = project_with_clip(client)
    before = files_under(service.media.assets_root)
    plan = plan_for(client, document)
    created, expires = [datetime.fromisoformat(plan[key].replace("Z", "+00:00"))
                        for key in ("created_at", "expires_at")]
    assert expires - created == timedelta(minutes=15)
    assert plan["output_profile"] == document["output_profile"]
    assert plan["duration_us"] == 500000
    assert plan["has_audio"] is False
    assert plan["warnings"] == []
    assert plan["project_revision"] == document["revision"]
    assert len(plan["snapshot_sha256"].removeprefix("sha256:")) == 64
    assert files_under(service.media.assets_root) == before
    assert not list(service.exports.jobs_root.glob("*.json"))


def test_expired_plan_rejected_but_existing_idempotency_receipt_precedes_expiry(runtime, monkeypatch):
    client, service = runtime
    _, plan, result = completed(runtime)
    expires = datetime.fromisoformat(plan["expires_at"].replace("Z", "+00:00"))
    monkeypatch.setattr(exports, "_now", lambda: expires + timedelta(seconds=1))
    before = files_under(service.exports.jobs_root)
    repeated = assert_envelope(submit(client, plan), 202)
    assert repeated["job"]["job_id"] == result["job"]["job_id"]
    assert files_under(service.exports.jobs_root) == before
    assert_error(submit(client, plan, "fresh-after-expiry"), 409, "conflict")
    assert files_under(service.exports.jobs_root) == before


def test_idempotency_key_conflicts_for_a_different_plan(runtime):
    client, service = runtime
    document, _, result = completed(runtime)
    another = plan_for(client, document)
    before = files_under(service.exports.jobs_root)
    assert_error(submit(client, another), 409, "conflict")
    assert files_under(service.exports.jobs_root) == before
    assert settle(client, result["job"]["job_id"])["job"]["state"] == "succeeded"


def test_stale_revision_and_changed_source_cannot_submit_captured_plan(runtime):
    client, service = runtime
    document, source_id = project_with_clip(client)
    plan = plan_for(client, document)
    document["title"] = "Changed before submission"
    newer = save(client, document)
    assert_error(submit(client, plan), 409, "conflict")
    fresh = plan_for(client, newer)
    source = service.asset(WORKSPACE_OWNER, source_id)
    raw = bytearray(source.storage_path.read_bytes())
    raw[-1] ^= 1
    source.storage_path.write_bytes(raw)
    assert_error(submit(client, fresh, "source-changed"), 409, "conflict")
    assert not list(service.exports.jobs_root.glob("*.json"))


def test_success_cancel_and_publish_exact_envelopes_and_no_store(runtime):
    client, service = runtime
    document, _, result = completed(runtime)
    identity = result["job"]["job_id"]
    assert result["job"]["project_id"] == document["project_id"]
    assert len(result["job"]["asset_ids"]) == 1
    cancel = assert_envelope(client.post(PREFIX + "/exports/" + identity + "/cancel", headers=HEADERS, json={}))
    assert cancel["job"]["state"] == "succeeded" and cancel["error"] is None
    published = client.post(PREFIX + "/exports/" + identity + "/publish", headers=HEADERS, json={})
    assert published.status_code == 200, published.text
    no_store(published)
    assert set(published.json()) == {"job_id", "asset_id", "library_item_id"}
    repeated = client.post(PREFIX + "/exports/" + identity + "/publish", headers=HEADERS, json={})
    assert repeated.json() == published.json()
    assert len(list(service.videos.glob("*.mp4"))) == 1


@pytest.mark.parametrize("mutation", ["missing", "changed"])
def test_published_receipt_never_recreates_or_accepts_changed_library_bytes(runtime, mutation):
    client, service = runtime
    _, _, result = completed(runtime)
    identity = result["job"]["job_id"]
    response = client.post(PREFIX + "/exports/" + identity + "/publish", headers=HEADERS, json={})
    assert response.status_code == 200, response.text
    target = service.videos / (response.json()["library_item_id"] + ".mp4")
    if mutation == "missing":
        target.unlink()
    else:
        raw = bytearray(target.read_bytes())
        raw[-1] ^= 1
        target.write_bytes(raw)
    before = files_under(service.videos)
    repeated = client.post(PREFIX + "/exports/" + identity + "/publish", headers=HEADERS, json={})
    assert_error(repeated, 409, "conflict")
    assert files_under(service.videos) == before


def test_unknown_worker_fault_is_failed_sanitized_and_never_replayed(runtime, monkeypatch):
    client, service = runtime
    calls = []

    def failed_render(*_, **kwargs):
        calls.append(1)
        raise RuntimeError("synthetic-private-path C:\\private\\user-media.mov credential-marker")

    monkeypatch.setattr(service.exports.renderer, "render", failed_render)
    document, _ = project_with_clip(client)
    plan = plan_for(client, document)
    result = assert_envelope(submit(client, plan), 202)
    settled = settle(client, result["job"]["job_id"])
    assert settled["job"]["state"] == "failed"
    assert settled["error"]["code"] == "internal"
    assert settled["error"]["field"] is None
    public = json.dumps(settled)
    assert "private" not in public and "credential-marker" not in public
    assert str(service.media.root) not in public
    for _ in range(3):
        assert_envelope(client.get(PREFIX + "/exports/" + result["job"]["job_id"], headers=HEADERS))
    assert_envelope(submit(client, plan), 202)
    assert calls == [1]
    assert not list(service.media.assets_root.glob("*/export.mp4"))


@pytest.mark.parametrize("code", ["disk_space", "invalid_result"])
def test_known_worker_fault_preserves_safe_cause_and_exact_error(runtime, monkeypatch, code):
    client, service = runtime

    def failed_render(*_, **kwargs):
        raise _fail(code, "render", retryable=False)

    monkeypatch.setattr(service.exports.renderer, "render", failed_render)
    document, _ = project_with_clip(client)
    submitted = assert_envelope(submit(client, plan_for(client, document)), 202)
    result = settle(client, submitted["job"]["job_id"])
    assert result["job"]["state"] == "failed"
    assert result["error"]["code"] == code
    assert result["error"]["stage"] == "render"
    assert result["error"]["retryable"] is False
    assert result["error"]["field"] is None


def test_cancel_request_has_null_error_and_stops_before_real_render(runtime, monkeypatch):
    client, service = runtime
    entered, release = threading.Event(), threading.Event()
    render = service.exports.renderer.render

    def held_render(*args, **kwargs):
        entered.set()
        assert release.wait(15)
        return render(*args, **kwargs)

    monkeypatch.setattr(service.exports.renderer, "render", held_render)
    document, source_id = project_with_clip(client)
    source = service.asset(WORKSPACE_OWNER, source_id)
    before = source.storage_path.read_bytes()
    submitted = assert_envelope(submit(client, plan_for(client, document)), 202)
    identity = submitted["job"]["job_id"]
    try:
        assert entered.wait(10)
        result = assert_envelope(client.post(PREFIX + "/exports/" + identity + "/cancel", headers=HEADERS, json={}))
        assert result["job"]["state"] == "cancel_requested"
        assert result["error"] is None
    finally:
        release.set()
    result = settle(client, identity)
    assert result["job"]["state"] == "cancelled"
    assert result["error"] is None
    assert result["job"]["asset_ids"] == []
    assert source.storage_path.read_bytes() == before


def test_injected_cleanup_fault_stays_nonterminal_and_exposes_safe_error(runtime, monkeypatch):
    client, service = runtime
    entered, release = threading.Event(), threading.Event()
    cleanup = service.exports._cleanup_render

    def held_failed_cleanup(path):
        entered.set()
        assert release.wait(15)
        raise _fail("cleanup_pending", "cleanup", retryable=True)

    monkeypatch.setattr(service.exports, "_cleanup_render", held_failed_cleanup)
    document, _ = project_with_clip(client)
    submitted = assert_envelope(submit(client, plan_for(client, document)), 202)
    identity = submitted["job"]["job_id"]
    try:
        assert entered.wait(30), "Real export did not reach cleanup"
        observed = assert_envelope(client.get(PREFIX + "/exports/" + identity, headers=HEADERS))
        assert observed["job"]["state"] not in {"succeeded", "failed", "cancelled", "interrupted"}
    finally:
        release.set()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        observed = assert_envelope(client.get(PREFIX + "/exports/" + identity, headers=HEADERS))
        if observed["error"] is not None:
            break
        time.sleep(.03)
    assert observed["error"]["code"] == "cleanup_pending"
    assert observed["job"]["state"] not in {"succeeded", "failed", "cancelled", "interrupted"}
    monkeypatch.setattr(service.exports, "_cleanup_render", cleanup)


def test_persisted_unfinished_job_recovers_interrupted_without_render(runtime, monkeypatch):
    client, service = runtime
    _, _, result = completed(runtime)
    identity = result["job"]["job_id"]
    path = service.exports.jobs_root / (identity + ".json")
    service.close()
    data = json.loads(path.read_bytes())
    data["view"].update(state="running", stage="render", asset_ids=[])
    data["output"] = None
    data["outcome"] = None
    data["error"] = None
    path.write_text(json.dumps(data), encoding="utf-8")
    restored = type(service)(service.media.root, service.gallery, service.videos)
    monkeypatch.setattr(main, "_workbench_asset_service", restored)
    try:
        monkeypatch.setattr(restored.exports.renderer, "render", lambda *_: pytest.fail("Recovery must not render"))
        recovered = assert_envelope(client.get(PREFIX + "/exports/" + identity, headers=HEADERS))
        assert recovered["job"]["state"] == "interrupted"
        assert recovered["error"]["code"] == "internal"
        assert recovered["error"]["stage"] == "recovery"
        assert recovered["error"]["retryable"] is False
        assert recovered["error"]["field"] is None
        assert "interrupted" not in recovered["error"]["message"]
    finally:
        restored.close()


@pytest.mark.parametrize("second_action", ["poll", "close"])
def test_pending_cleanup_has_one_owner_and_terminal_state_cannot_regress(runtime, monkeypatch, second_action):
    client, service = runtime
    manager = service.exports
    cleanup = manager._cleanup_render

    def unavailable_cleanup(data):
        raise _fail("cleanup_pending", "cleanup", retryable=True)

    monkeypatch.setattr(manager, "_cleanup_render", unavailable_cleanup)
    document, _ = project_with_clip(client)
    identity = assert_envelope(submit(client, plan_for(client, document)), 202)["job"]["job_id"]
    deadline = time.monotonic() + 30
    pending = None
    while time.monotonic() < deadline:
        with manager._lock:
            pending = manager._pending.get(identity)
        if pending is not None:
            break
        time.sleep(.02)
    assert pending is not None
    resources = pending[1]
    close_resources = resources.close
    released, calls, responses, faults, states = [], [], [], [], []
    entered, release, concurrent, attempted = (threading.Event() for _ in range(4))
    write = manager._write

    def counted_release():
        released.append(1)
        close_resources()

    def record_write(path, data):
        states.append(data["view"]["state"])
        write(path, data)

    def held_cleanup(data):
        calls.append(1)
        if len(calls) > 1:
            concurrent.set()
            raise _fail("cleanup_pending", "cleanup", retryable=True)
        entered.set()
        assert release.wait(10)
        cleanup(data)

    def observe(action):
        try:
            if action == "close":
                manager.close()
            else:
                responses.append(manager.get(WORKSPACE_OWNER, identity))
        except BaseException as error:
            faults.append(error)

    def second_observer():
        attempted.set()
        observe(second_action)

    monkeypatch.setattr(resources, "close", counted_release)
    monkeypatch.setattr(manager, "_write", record_write)
    monkeypatch.setattr(manager, "_cleanup_render", held_cleanup)
    first = threading.Thread(target=observe, args=("poll",))
    second = threading.Thread(target=second_observer)
    try:
        first.start()
        assert entered.wait(10)
        second.start()
        assert attempted.wait(5)
        assert not concurrent.wait(.25), "Two observers entered pending cleanup"
    finally:
        release.set()
        first.join(15)
        if second.ident is not None:
            second.join(15)
        monkeypatch.setattr(manager, "_cleanup_render", cleanup)
    assert not first.is_alive() and not second.is_alive()
    assert not faults
    assert calls == released == [1]
    assert states == ["succeeded"]
    assert responses and all(item["job"]["state"] == "succeeded" for item in responses)
    assert manager._read(manager.journal.path(identity))["view"]["state"] == "succeeded"
    assert identity not in manager._pending


def test_derived_claim_owner_mismatch_cannot_authorize_asset_or_publication(runtime):
    client, service = runtime
    _, _, result = completed(runtime)
    identity, asset_id = result["job"]["job_id"], result["job"]["asset_ids"][0]
    path = service.exports.jobs_root / (identity + ".json")
    data = json.loads(path.read_bytes())
    data["owner"] = "synthetic-other-owner"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert_error(client.get(PREFIX + "/exports/" + identity, headers=HEADERS), 403, "forbidden")
    asset = client.get(PREFIX + "/assets/" + asset_id, headers=HEADERS)
    assert asset.status_code in {403, 404}, asset.text
    assert client.get(PREFIX + "/assets/" + asset_id + "/content", headers=HEADERS).status_code in {403, 404}
    assert_error(client.post(PREFIX + "/exports/" + identity + "/publish", headers=HEADERS, json={}), 403, "forbidden")


def test_derived_claim_pins_digest_independently_of_mutated_asset_record(runtime):
    client, service = runtime
    _, _, result = completed(runtime)
    asset_id = result["job"]["asset_ids"][0]
    asset = service.asset(WORKSPACE_OWNER, asset_id)
    record_path = service.media.assets_root / asset_id / "asset.json"
    record = json.loads(record_path.read_bytes())
    altered = asset.storage_path.read_bytes() + b"synthetic-trailing-bytes"
    asset.storage_path.write_bytes(altered)
    record["content_sha256"] = hashlib.sha256(altered).hexdigest()
    record["byte_length"] = len(altered)
    record_path.write_text(json.dumps(record), encoding="utf-8")
    response = client.get(PREFIX + "/assets/" + asset_id, headers=HEADERS)
    assert_error(response, 409, "conflict")
    assert_error(client.get(PREFIX + "/assets/" + asset_id + "/content", headers=HEADERS), 409, "conflict")


def test_portrait_export_is_accessible_but_reimport_keeps_original_input_dimension_limit(runtime):
    client, service = runtime
    _, _, result = completed(runtime, portrait=True)
    asset_id = result["job"]["asset_ids"][0]
    view = client.get(PREFIX + "/assets/" + asset_id, headers=HEADERS)
    assert view.status_code == 200, view.text
    no_store(view)
    assert view.json()["origin"] == "derived"
    assert (view.json()["metadata"]["width"], view.json()["metadata"]["height"]) == (1080, 1920)
    content = client.get(PREFIX + "/assets/" + asset_id + "/content", headers=HEADERS)
    assert content.status_code == 200
    incoming = client.post(PREFIX + "/imports", headers=HEADERS, data={"request_id": "portrait-reimport"},
                           files={"files": ("synthetic-portrait.mp4", content.content, "video/mp4")})
    assert incoming.status_code == 200, incoming.text
    assert incoming.json()["job"]["state"] == "failed"
    assert incoming.json()["files"][0]["error"]["code"] == "dimension_limit"
    assert service.asset(WORKSPACE_OWNER, asset_id).origin == "derived"


def test_project_save_after_submit_does_not_change_real_render_snapshot(runtime, monkeypatch):
    client, service = runtime
    entered, release = threading.Event(), threading.Event()
    render = service.exports.renderer.render
    captured = []

    def held_render(document, assets, **kwargs):
        captured.append(deepcopy(document))
        entered.set()
        assert release.wait(15)
        return render(document, assets, **kwargs)

    monkeypatch.setattr(service.exports.renderer, "render", held_render)
    original, source_id = project_with_clip(client, fixture="av-aac.mp4")
    source = service.asset(WORKSPACE_OWNER, source_id)
    source_bytes = source.storage_path.read_bytes()
    plan = plan_for(client, original)
    submitted = assert_envelope(submit(client, plan), 202)
    identity = submitted["job"]["job_id"]
    try:
        assert entered.wait(10)
        draft = deepcopy(original)
        draft["title"] = "New revision while export runs"
        draft["tracks"][0]["clips"][0].update(source_out_us=1000000, duration_us=1000000)
        newer = save(client, draft)
        assert newer["revision"] == original["revision"] + 1
    finally:
        release.set()
    result = settle(client, identity)
    assert result["job"]["state"] == "succeeded", result
    assert captured == [original]
    journal = json.loads((service.exports.jobs_root / (identity + ".json")).read_bytes())
    assert journal["snapshot"]["document"] == original
    assert journal["snapshot_sha256"] == plan["snapshot_sha256"]
    output = client.get(PREFIX + "/assets/" + result["job"]["asset_ids"][0], headers=HEADERS)
    assert output.status_code == 200, output.text
    assert abs(output.json()["metadata"]["duration_us"] - 500000) <= 33334
    assert client.get(PREFIX + "/projects/" + original["project_id"], headers=HEADERS).json() == newer
    assert source.storage_path.read_bytes() == source_bytes


@pytest.mark.parametrize("mismatch", ["unknown-file", "directory-identity"])
def test_cleanup_rejects_unknown_staging_or_directory_identity_without_deleting(runtime, mismatch):
    _, service = runtime
    directory = service.media.staging_root / ("stage_" + "a" * 32)
    directory.mkdir(parents=True)
    allowed = directory / "output.mp4"
    allowed.write_bytes(b"owned synthetic output")
    unknown = directory / "unknown-retained.bin"
    if mismatch == "unknown-file":
        unknown.write_bytes(b"unowned synthetic neighbor")
    info = directory.stat()
    data = {"staging": {
        "directory": directory.name, "device": info.st_dev,
        "inode": info.st_ino + (1 if mismatch == "directory-identity" else 0),
        "files": ["output.mp4"],
    }}
    before = files_under(directory)
    with pytest.raises(MediaIngestError) as error:
        service.exports._cleanup_render(data)
    assert error.value.code == "cleanup_pending"
    assert directory.is_dir()
    assert files_under(directory) == before


def test_corrupt_existing_job_is_not_skipped_to_replay_idempotent_export(runtime):
    client, service = runtime
    _, plan, result = completed(runtime)
    identity = result["job"]["job_id"]
    path = service.exports.jobs_root / (identity + ".json")
    path.write_bytes(b'{"contract_version":1,"broken":')
    before_jobs = files_under(service.exports.jobs_root)
    before_assets = files_under(service.media.assets_root)
    response = submit(client, plan)
    assert_error(response, 500, "internal")
    assert files_under(service.exports.jobs_root) == before_jobs
    assert files_under(service.media.assets_root) == before_assets
    assert not service.exports._active


def test_cancel_after_real_render_before_publication_creates_no_asset_or_claim(runtime, monkeypatch):
    client, service = runtime
    entered, release = threading.Event(), threading.Event()
    publish = service.exports._publish_derived
    output_observed = []

    def held_publication(path, data, rendered, event):
        output_observed.append(rendered.path.is_file())
        entered.set()
        assert release.wait(15)
        return publish(path, data, rendered, event)

    monkeypatch.setattr(service.exports, "_publish_derived", held_publication)
    original, source_id = project_with_clip(client, fixture="av-aac.mp4")
    source_bytes = service.asset(WORKSPACE_OWNER, source_id).storage_path.read_bytes()
    assets_before = files_under(service.media.assets_root)
    submitted = assert_envelope(submit(client, plan_for(client, original)), 202)
    identity = submitted["job"]["job_id"]
    derived_id = "ast_" + identity[4:]
    try:
        assert entered.wait(30), "Real renderer did not reach publication boundary"
        cancelled = assert_envelope(client.post(
            PREFIX + "/exports/" + identity + "/cancel", headers=HEADERS, json={},
        ))
        assert cancelled["job"]["state"] == "cancel_requested"
        assert cancelled["error"] is None
    finally:
        release.set()
    result = settle(client, identity)
    assert output_observed == [True]
    assert result["job"]["state"] == "cancelled", result
    assert result["job"]["asset_ids"] == []
    assert result["error"] is None
    assert service.exports.claim(WORKSPACE_OWNER, derived_id) is None
    assert client.get(PREFIX + "/assets/" + derived_id, headers=HEADERS).status_code == 404
    assert files_under(service.media.assets_root) == assets_before
    assert service.asset(WORKSPACE_OWNER, source_id).storage_path.read_bytes() == source_bytes
    assert not list(service.media.staging_root.glob("stage_*"))


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_broken_derived_output_does_not_hide_intact_source_from_asset_listing(runtime, damage):
    client, service = runtime
    document, _, result = completed(runtime)
    source_id = document["asset_refs"][0]["asset_id"]
    derived_id = result["job"]["asset_ids"][0]
    source_path = service.asset(WORKSPACE_OWNER, source_id).storage_path
    source_before = source_path.read_bytes()
    derived = service.asset(WORKSPACE_OWNER, derived_id)
    if damage == "missing":
        derived.storage_path.unlink()
    else:
        raw = bytearray(derived.storage_path.read_bytes())
        raw[-1] ^= 1
        derived.storage_path.write_bytes(raw)
    listing = client.get(PREFIX + "/assets", headers=HEADERS)
    assert listing.status_code == 200, listing.text
    assert source_id in {item["asset_id"] for item in listing.json()["items"]}
    assert derived_id not in {item["asset_id"] for item in listing.json()["items"]}
    assert_error(client.get(PREFIX + "/assets/" + derived_id, headers=HEADERS), 409, "conflict")
    assert source_path.read_bytes() == source_before


def forbid_rerender(service, monkeypatch):
    def unexpected_render(*args, **kwargs):
        pytest.fail("Publication retry must never render again")

    monkeypatch.setattr(service.exports.renderer, "render", unexpected_render)


def publish_job(client, identity):
    return client.post(PREFIX + "/exports/" + identity + "/publish", headers=HEADERS, json={})


def test_live_prelink_failure_rolls_back_intent_and_retry_publishes_without_render(runtime, monkeypatch):
    client, service = runtime
    _, _, result = completed(runtime)
    identity = result["job"]["job_id"]
    journal = service.exports.jobs_root / (identity + ".json")
    target = service.videos / ("genbox_" + identity[4:] + ".mp4")
    forbid_rerender(service, monkeypatch)
    real_link = exports.os.link

    def failed_link(*args, **kwargs):
        raise OSError("synthetic prelink failure")

    monkeypatch.setattr(exports.os, "link", failed_link)
    assert_error(publish_job(client, identity), 507, "disk_space")
    assert not target.exists()
    assert json.loads(journal.read_bytes())["publication"] is None
    assert not list(service.videos.glob(".export-*.tmp"))
    monkeypatch.setattr(exports.os, "link", real_link)
    response = publish_job(client, identity)
    assert response.status_code == 200, response.text
    no_store(response)
    assert response.json() == {
        "job_id": identity, "asset_id": result["job"]["asset_ids"][0],
        "library_item_id": target.stem,
    }
    assert json.loads(journal.read_bytes())["publication"]["state"] == "complete"
    assert target.is_file()
    assert publish_job(client, identity).json() == response.json()
    assert list(service.videos.glob("*.mp4")) == [target]


def test_postlink_failure_keeps_pending_and_retry_verifies_same_output_without_render(runtime, monkeypatch):
    client, service = runtime
    _, _, result = completed(runtime)
    identity = result["job"]["job_id"]
    journal = service.exports.jobs_root / (identity + ".json")
    target = service.videos / ("genbox_" + identity[4:] + ".mp4")
    forbid_rerender(service, monkeypatch)
    real_link = exports.os.link
    calls = []

    def linked_then_failed(*args, **kwargs):
        real_link(*args, **kwargs)
        calls.append(1)
        raise OSError("synthetic postlink response failure")

    monkeypatch.setattr(exports.os, "link", linked_then_failed)
    assert_error(publish_job(client, identity), 507, "disk_space")
    assert target.is_file()
    before = target.read_bytes()
    pending = json.loads(journal.read_bytes())["publication"]
    assert pending["state"] == "pending"
    assert pending["library_item_id"] == target.stem
    assert not list(service.videos.glob(".export-*.tmp"))
    response = publish_job(client, identity)
    assert response.status_code == 200, response.text
    assert response.json()["library_item_id"] == target.stem
    assert response.json()["asset_id"] == result["job"]["asset_ids"][0]
    assert target.read_bytes() == before
    assert json.loads(journal.read_bytes())["publication"]["state"] == "complete"
    assert calls == [1]


def test_restart_pending_publication_with_missing_target_conflicts_without_recreation(runtime, monkeypatch):
    client, service = runtime
    _, _, result = completed(runtime)
    identity = result["job"]["job_id"]
    journal = service.exports.jobs_root / (identity + ".json")
    target = service.videos / ("genbox_" + identity[4:] + ".mp4")
    real_link = exports.os.link

    def linked_then_failed(*args, **kwargs):
        real_link(*args, **kwargs)
        raise OSError("synthetic postlink failure before restart")

    monkeypatch.setattr(exports.os, "link", linked_then_failed)
    assert_error(publish_job(client, identity), 507, "disk_space")
    assert json.loads(journal.read_bytes())["publication"]["state"] == "pending"
    target.unlink()
    monkeypatch.setattr(exports.os, "link", real_link)
    service.close()
    restored = type(service)(service.media.root, service.gallery, service.videos)
    monkeypatch.setattr(main, "_workbench_asset_service", restored)
    forbid_rerender(restored, monkeypatch)
    try:
        before = journal.read_bytes()
        assert_error(publish_job(client, identity), 409, "conflict")
        assert not target.exists()
        assert journal.read_bytes() == before
        assert json.loads(before)["publication"]["state"] == "pending"
        assert not list(restored.videos.glob(".export-*.tmp"))
    finally:
        restored.close()
