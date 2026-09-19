"""The development lab cannot fall through to production generation handlers."""

from fastapi.testclient import TestClient
import pytest

from scripts.workbench_lab import create_lab


def test_lab_only_exposes_isolated_synthetic_workbench(tmp_path):
    app = create_lab(tmp_path, "synthetic-lab-key")
    headers = {"X-Admin-Key": "synthetic-lab-key", "Origin": "http://testserver"}
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/providers").status_code == 401
        assert client.get("/api/providers", headers=headers).json() == {"providers": []}
        assert client.get("/api/setup/status").json()["auth_required"] is True
        assert client.post("/api/video/generate", headers=headers, json={}).status_code == 404
        assert client.post("/api/generate", headers=headers, json={}).status_code == 404
        candidates = client.get("/api/video-workbench/library/candidates", headers=headers).json()
        assert len(candidates["items"]) == 2
        assert {item["library_item_id"] for item in candidates["items"]} == {
            "synthetic-still", "synthetic-video",
        }
        assert client.get("/api/video-workbench/assets", headers=headers).json()["items"] == []
    assert app.state.workbench_service.gallery == tmp_path / "gallery"


def test_lab_rejects_empty_credentials_and_existing_store(tmp_path):
    with pytest.raises(ValueError):
        create_lab(tmp_path, "")
    (tmp_path / "gallery").mkdir()
    with pytest.raises(FileExistsError):
        create_lab(tmp_path, "synthetic-lab-key")


def test_dev_no_login_is_loopback_only_and_keeps_csrf(tmp_path):
    app = create_lab(tmp_path, "synthetic-server-only-key", dev_no_login=True)
    try:
        with TestClient(app, base_url="http://127.0.0.1:8906", client=("127.0.0.1", 50100)) as client:
            assert client.get("/api/setup/status").json()["auth_required"] is False
            assert client.get("/api/providers").status_code == 200
            assert client.get("/api/video-workbench/assets").status_code == 200
            assert client.post("/api/video-workbench/projects", json={}).status_code == 401
            assert client.get("/api/video-workbench/assets", headers={"Origin": "https://outside.invalid"}).status_code == 403
            assert client.get("/", headers={"Host": "outside.invalid"}).status_code == 403
            assert client.get("/", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        with TestClient(app, base_url="http://127.0.0.1:8906", client=("192.0.2.1", 50100)) as remote:
            assert remote.get("/api/video-workbench/assets").status_code == 403
    finally:
        app.state.workbench_service.close()
