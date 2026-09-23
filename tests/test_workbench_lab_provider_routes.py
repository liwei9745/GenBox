"""The synthetic WB lab must expose the Provider UX without upstream access."""

from pathlib import Path

from fastapi.testclient import TestClient

from scripts.workbench_lab import create_lab


def test_lab_preview_is_synthetic_and_key_only_gemini_uses_v1beta_shape(tmp_path: Path):
    root = tmp_path / "lab"
    root.mkdir()
    app = create_lab(root, "synthetic-lab-key", dev_no_login=False)
    client = TestClient(app, base_url="http://127.0.0.1", headers={"X-Admin-Key": "synthetic-lab-key"})
    response = client.post("/api/providers/fetch-models-preview", json={
        "id": "",
        "name": "Gemini Video",
        "type": "video",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "endpoint_type": "gemini",
        "api_key": "synthetic-only-key",
        "capabilities": {"video_generation": True},
    })
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["is_fallback"] is True
    assert data["models"] == ["veo-3.1-generate-preview", "gemini-omni-1.1-flash"]
    assert "synthetic-only-key" not in response.text
    assert "未访问上游" in data["message"]


def test_lab_provider_save_redacts_secret_and_supports_followup_fetch(tmp_path: Path):
    root = tmp_path / "lab"
    root.mkdir()
    app = create_lab(root, "synthetic-lab-key", dev_no_login=False)
    client = TestClient(app, base_url="http://127.0.0.1", headers={"X-Admin-Key": "synthetic-lab-key"})
    saved = client.post("/api/providers", json={
        "id": "gemini-video",
        "name": "Gemini Video",
        "type": "video",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "endpoint_type": "gemini",
        "api_key": "synthetic-only-key",
        "models": ["gemini-omni-1.1-flash"],
        "capabilities": {"video_edit": True},
    })
    assert saved.status_code == 200
    assert "synthetic-only-key" not in saved.text
    listed = client.get("/api/providers")
    assert listed.status_code == 200
    assert listed.json()["providers"][0]["has_key"] is True
    assert "synthetic-only-key" not in listed.text
    fetched = client.get("/api/providers/fetch-models/gemini-video")
    assert fetched.status_code == 200
    assert fetched.json()["models"] == ["gemini-omni-1.1-flash"]
    tested = client.get("/api/providers/test/gemini-video")
    assert tested.status_code == 200
    assert tested.json()["success"] is True
    assert tested.json()["synthetic"] is True
    assert tested.json()["endpoints"][0]["url"].endswith("/v1beta")
    assert "未访问上游" in tested.json()["message"]
    assert "synthetic-only-key" not in tested.text


def test_lab_preview_without_key_is_unavailable(tmp_path: Path):
    root = tmp_path / "lab"
    root.mkdir()
    app = create_lab(root, "synthetic-lab-key", dev_no_login=False)
    response = TestClient(app, base_url="http://127.0.0.1", headers={"X-Admin-Key": "synthetic-lab-key"}).post("/api/providers/fetch-models-preview", json={
        "id": "",
        "name": "Gemini Video",
        "type": "video",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "endpoint_type": "gemini",
        "api_key": "",
    })
    assert response.status_code == 200
    assert response.json()["success"] is False
    assert "API Key" in response.json()["detail"]
