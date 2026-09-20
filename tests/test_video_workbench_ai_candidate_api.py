"""P3 candidate projection and same-handle preview authorization."""

import socket
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient
import pytest

import main
from video_workbench.ai.views import AIViews
from video_workbench.media import MediaIngestError

from test_video_workbench_ai_candidates import (
    candidate_record, candidate_rig, copied_candidate_bytes, run_candidate,
)
from test_video_workbench_ai_lifecycle import OWNER, rig
from test_video_workbench_api import HEADERS, PREFIX


_REAL_SOCKET_CONNECT = socket.socket.connect
_REAL_SOCKET_CREATE_CONNECTION = socket.create_connection

_REAL_CREATE_CONNECTION = socket.create_connection
_REAL_SOCKET_CONNECT = socket.socket.connect


@pytest.fixture
def http_candidate(candidate_rig, monkeypatch):
    monkeypatch.setenv("APP_MODE", "prod")
    monkeypatch.setenv("ADMIN_KEY", HEADERS["X-Admin-Key"])
    monkeypatch.setattr(main, "_workbench_asset_service", candidate_rig.service)
    # The shared lifecycle rig denies networking; TestClient itself needs a
    # loopback socketpair for its event-loop portal.
    monkeypatch.setattr(socket, "create_connection", _REAL_CREATE_CONNECTION)
    monkeypatch.setattr(socket.socket, "connect", _REAL_SOCKET_CONNECT)
    finished, _, _ = run_candidate(candidate_rig)
    assert finished["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    with TestClient(main.app) as client:
        yield client, candidate_rig, candidate


def test_private_candidate_view_and_same_handle_preview(candidate_rig):
    finished, _, _ = run_candidate(candidate_rig)
    assert finished["state"] == "completed"
    candidate = candidate_record(candidate_rig)
    view = AIViews(candidate_rig.service).candidate(OWNER, candidate["candidate_id"])
    assert view["candidate_id"] == candidate["candidate_id"]
    assert view["preview_available"] is True
    assert view["expected"]["audio_policy"] == "silent"
    assert "digest" not in str(view)
    opened = candidate_rig.service.ai_candidates.open_preview(
        OWNER, candidate["candidate_id"],
    )
    try:
        content = opened["handle"].read()
        assert len(content) == candidate["facts"]["byte_length"]
        assert opened["mime_type"] == "video/mp4"
    finally:
        opened["handle"].close()
        opened["release"]()


def test_discarded_candidate_cannot_open_preview(candidate_rig):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    candidate_rig.service.ai_candidates.discard_candidate(
        OWNER, candidate["candidate_id"], candidate["revision"],
    )
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.service.ai_candidates.open_preview(
            OWNER, candidate["candidate_id"],
        )
    assert caught.value.code == "conflict"


def test_candidate_http_metadata_content_range_and_empty_body_contract(http_candidate):
    client, candidate_rig, candidate = http_candidate
    base = PREFIX + "/ai/candidates/" + candidate["candidate_id"]
    metadata = client.get(base, headers=HEADERS)
    assert metadata.status_code == 200
    assert metadata.json()["preview_available"] is True
    content_url = base + "/content"
    full = client.get(content_url, headers=HEADERS)
    assert full.status_code == 200
    assert full.content == (candidate_rig.service.media.assets_root
                            / candidate["asset_id"] / "original").read_bytes()
    partial = client.get(content_url, headers={**HEADERS, "Range": "bytes=10-19"})
    assert partial.status_code == 206
    assert partial.content == full.content[10:20]
    assert partial.headers["content-range"] == f"bytes 10-19/{len(full.content)}"
    invalid = client.get(content_url, headers={**HEADERS, "Range": "bytes=999999999-"})
    assert invalid.status_code == 416
    assert invalid.headers["cache-control"] == "private, no-store"
    with_body = client.request("GET", content_url, headers=HEADERS, content=b"{}")
    assert with_body.status_code == 422
    assert with_body.json()["error"]["code"] == "invalid_request"


def test_candidate_http_accept_and_discard_are_private_and_cas(http_candidate):
    client, candidate_rig, candidate = http_candidate
    base = PREFIX + "/ai/candidates/" + candidate["candidate_id"]
    discarded = client.post(
        base + "/discard", headers={**HEADERS, "Content-Type": "application/json"},
        json={"expected_candidate_revision": candidate["revision"]},
    )
    assert discarded.status_code == 200
    assert discarded.json()["disposition"] == "discarded"
    denied = client.get(base + "/content", headers=HEADERS)
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "conflict"
    ordinary = client.get(
        PREFIX + "/assets/" + candidate["asset_id"], headers=HEADERS,
    )
    assert ordinary.status_code == 404


def test_candidate_http_accept_creates_populated_fork_and_exact_replay(http_candidate):
    client, candidate_rig, candidate = http_candidate
    base = PREFIX + "/ai/candidates/" + candidate["candidate_id"]
    body = {
        "expected_candidate_revision": candidate["revision"],
        "expected_project_revision": candidate_rig.project["revision"],
    }
    first = client.post(
        base + "/accept",
        headers={**HEADERS, "Content-Type": "application/json"},
        json=body,
    )
    assert first.status_code == 200
    adoption = first.json()
    assert adoption["candidate_id"] == candidate["candidate_id"]
    assert adoption["destination_project_id"].startswith("prj_")
    destination = client.get(
        PREFIX + "/projects/" + adoption["destination_project_id"],
        headers=HEADERS,
    )
    assert destination.status_code == 200
    assert any(
        ref["asset_id"] == candidate["asset_id"]
        for ref in destination.json()["asset_refs"]
    )
    replay = client.post(
        base + "/accept",
        headers={**HEADERS, "Content-Type": "application/json"},
        json=body,
    )
    assert replay.status_code == 200
    assert replay.json() == adoption
    assert client.get(base + "/content", headers=HEADERS).status_code == 409


@pytest.mark.parametrize("action", ["discard", "accept"])
def test_authorized_preview_survives_transition_but_new_open_is_denied(candidate_rig, action):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    entered, release = Event(), Event()
    original_verify = candidate_rig.service.ai_candidates._verify_claim

    def held_verify(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return original_verify(*args, **kwargs)

    candidate_rig.service.ai_candidates._verify_claim = held_verify
    candidates = candidate_rig.service.ai_candidates
    transition = getattr(candidates, action + "_candidate")
    arguments = [OWNER, candidate["candidate_id"], candidate["revision"]]
    if action == "accept":
        arguments.append(candidate_rig.project["revision"])
    opened = None
    with ThreadPoolExecutor(max_workers=2) as pool:
        opening = pool.submit(
            candidates.open_preview,
            OWNER, candidate["candidate_id"],
        )
        try:
            assert entered.wait(5)
            changing = pool.submit(transition, *arguments)
            with pytest.raises(MediaIngestError) as error:
                changing.result(timeout=5)
            assert error.value.code == "conflict"
        finally:
            release.set()
            opened = opening.result(timeout=5)
    try:
        transition(*arguments)
        assert candidate_record(candidate_rig)["disposition"] == (
            "accepted" if action == "accept" else "discarded"
        )
        # The retained handle must survive the completed state transition.
        assert opened["handle"].read() == copied_candidate_bytes(candidate_rig)
        with pytest.raises(MediaIngestError) as caught:
            candidates.open_preview(OWNER, candidate["candidate_id"])
        assert caught.value.code == "conflict"
    finally:
        opened["handle"].close()
        opened["release"]()
    assert not candidate_rig.service.runtime._leases


def test_candidate_preview_rejects_path_swap(candidate_rig):
    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    path = candidate_rig.service.media.assets_root / candidate["asset_id"] / "original"
    replacement = path.with_name("replacement")
    path.rename(replacement)
    path.write_bytes(b"swapped synthetic candidate")
    with pytest.raises(MediaIngestError) as caught:
        candidate_rig.service.ai_candidates.open_preview(
            OWNER, candidate["candidate_id"],
        )
    assert caught.value.code in {"conflict", "not_found"}
    assert path.read_bytes() == b"swapped synthetic candidate"
    assert replacement.read_bytes() != b"swapped synthetic candidate"


@pytest.mark.parametrize("disconnect_at", ["http.response.start", "http.response.body"])
def test_candidate_disconnect_releases_exact_handle(candidate_rig, monkeypatch, disconnect_at):
    from starlette.requests import ClientDisconnect, Request
    from video_workbench.api import _candidate_response

    run_candidate(candidate_rig)
    candidate = candidate_record(candidate_rig)
    opened_handles = []
    original = candidate_rig.service.ai_candidates.open_preview

    def capture(*args):
        result = original(*args)
        opened_handles.append(result["handle"])
        return result

    monkeypatch.setattr(candidate_rig.service.ai_candidates, "open_preview", capture)
    scope = {"type": "http", "headers": [], "asgi": {"spec_version": "2.4"}}
    response = _candidate_response(
        candidate_rig.service, candidate["candidate_id"], Request(scope),
    )
    assert candidate_rig.service.runtime._leases

    async def disconnect():
        async def send(message):
            if message["type"] == disconnect_at:
                raise OSError("synthetic disconnect")

        async def receive():
            return {"type": "http.disconnect"}

        with pytest.raises(ClientDisconnect):
            await response(scope, receive, send)

    # The lifecycle fixture blocks networking; asyncio's Windows proactor
    # creates a loopback socketpair while exercising the ASGI response.
    monkeypatch.setattr(socket.socket, "connect", _REAL_SOCKET_CONNECT)
    monkeypatch.setattr(socket, "create_connection", _REAL_SOCKET_CREATE_CONNECTION)
    asyncio.run(disconnect())
    assert opened_handles[0].closed
    assert not candidate_rig.service.runtime._leases
