"""Loopback-only WB-1 acceptance server; never loads the user's main runtime."""

from __future__ import annotations

import argparse
import ipaddress
from pathlib import Path
import secrets
import shutil
import sys
import tempfile

from fastapi import FastAPI, Request
from starlette.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from video_workbench.api import build_router
from video_workbench.assets import AssetService


def create_lab(root: Path, key: str, *, dev_no_login: bool = False):
    """Caller owns a new empty temporary directory; no existing data is used."""
    if not key:
        raise ValueError("A nonempty lab credential is required")
    root = Path(root)
    gallery, videos = root / "gallery", root / "videos"
    gallery.mkdir(parents=True)
    videos.mkdir(parents=True)
    fixtures = ROOT / "tests" / "fixtures" / "video_workbench"
    shutil.copyfile(fixtures / "still.png", gallery / "synthetic-still.png")
    shutil.copyfile(fixtures / "cfr-h264.mp4", videos / "synthetic-video.mp4")
    service = AssetService(root / "workbench", gallery, videos)
    app = FastAPI()
    lab_providers: list[dict] = []
    if dev_no_login:
        @app.middleware("http")
        async def local_dev_identity(request: Request, call_next):
            try:
                local_client = ipaddress.ip_address(request.client.host).is_loopback
            except (ValueError, AttributeError):
                local_client = False
            local_host = request.url.hostname in {"127.0.0.1", "localhost", "::1"}
            source = request.headers.get("origin")
            same_origin = not source or source == str(request.base_url).rstrip("/")
            if (not local_client or not local_host or not same_origin
                    or request.headers.get("sec-fetch-site") == "cross-site"):
                return JSONResponse({"detail": "Loopback development access only"}, status_code=403)
            # Only this synthetic lab supplies server-side identity. Router
            # authentication and mutation-origin checks remain unchanged.
            if request.url.path.startswith("/api/video-workbench/") or request.url.path.startswith("/api/providers"):
                headers = [(name, value) for name, value in request.scope["headers"]
                           if name.lower() != b"x-admin-key"]
                request.scope["headers"] = headers + [(b"x-admin-key", key.encode())]
            return await call_next(request)
    app.include_router(build_router(lambda: service, lambda: key, lambda: []))
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    app.state.workbench_service = service

    @app.get("/")
    async def index():
        return FileResponse(ROOT / "static" / "index.html", headers={"Cache-Control": "no-store"})

    @app.get("/api/providers")
    async def providers(request: Request):
        supplied = request.headers.get("x-admin-key", "")
        if not secrets.compare_digest(supplied.encode(), key.encode()):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
        return {"providers": [dict(provider) for provider in lab_providers]}

    @app.post("/api/providers")
    async def save_provider(request: Request):
        supplied = request.headers.get("x-admin-key", "")
        if not secrets.compare_digest(supplied.encode(), key.encode()):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
        payload = await request.json()
        provider_id = str(payload.get("id") or "synthetic-provider")
        # The lab never persists or echoes credentials. It stores only the
        # redacted shape needed to exercise the Provider UI.
        safe = {
            "id": provider_id,
            "name": str(payload.get("name") or provider_id),
            "type": str(payload.get("type") or "video"),
            "base_url": str(payload.get("base_url") or ""),
            "endpoint_type": str(payload.get("endpoint_type") or "auto"),
            "model": str(payload.get("model") or ""),
            "models": list(payload.get("models") or []),
            "capabilities": dict(payload.get("capabilities") or {}),
            "enabled": bool(payload.get("enabled", True)),
            "configured": bool(payload.get("api_key") or payload.get("has_key")),
            "has_key": bool(payload.get("api_key") or payload.get("has_key")),
        }
        lab_providers[:] = [item for item in lab_providers if item["id"] != provider_id]
        lab_providers.append(safe)
        return {"success": True, "provider": safe}

    @app.post("/api/providers/fetch-models-preview")
    async def preview_provider_models(request: Request):
        supplied = request.headers.get("x-admin-key", "")
        if not secrets.compare_digest(supplied.encode(), key.encode()):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
        payload = await request.json()
        if not (payload.get("api_key") or payload.get("has_key") or payload.get("api_keys")):
            return {"success": False, "provider_type": payload.get("type", "video"),
                    "detail": "API Key 未配置"}
        protocol = str(payload.get("endpoint_type") or "auto").lower()
        base_url = str(payload.get("base_url") or "")
        is_gemini = protocol == "gemini" or "generativelanguage.googleapis.com" in base_url
        if is_gemini:
            models = ["veo-3.1-generate-preview", "gemini-omni-1.1-flash"]
        else:
            models = ["synthetic-video-model"]
        return {
            "success": True,
            "models": models,
            "count": len(models),
            "provider_type": payload.get("type", "video"),
            "is_fallback": True,
            "message": "DEV 实验室合成模型目录，未访问上游。",
        }

    @app.get("/api/providers/fetch-models/{provider_id}")
    async def fetch_provider_models(provider_id: str, request: Request):
        supplied = request.headers.get("x-admin-key", "")
        if not secrets.compare_digest(supplied.encode(), key.encode()):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
        provider = next((item for item in lab_providers if item["id"] == provider_id), None)
        if provider is None:
            return JSONResponse({"detail": f"Provider '{provider_id}' 不存在"}, status_code=404)
        return {"success": True, "models": provider.get("models", []),
                "count": len(provider.get("models", [])), "provider_type": provider.get("type", "video"),
                "is_fallback": True, "message": "DEV 实验室合成模型目录，未访问上游。"}

    @app.get("/api/providers/test/{provider_id}")
    async def test_provider_connection(provider_id: str, request: Request):
        supplied = request.headers.get("x-admin-key", "")
        if not secrets.compare_digest(supplied.encode(), key.encode()):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
        provider = next((item for item in lab_providers if item["id"] == provider_id), None)
        if provider is None:
            return JSONResponse({"detail": f"Provider '{provider_id}' 不存在"}, status_code=404)
        if not provider.get("configured") or not provider.get("base_url"):
            return {"success": False, "error": "Provider 尚未完成配置", "endpoints": []}
        # This route verifies only the local Provider workflow. It deliberately
        # does not contact the configured URL or claim live model availability.
        return {
            "success": True,
            "synthetic": True,
            "message": "DEV 实验室本地配置检查通过，未访问上游。",
            "endpoints": [{
                "url": provider["base_url"],
                "name": "DEV 本地检查",
                "success": True,
                "latency_ms": 0,
                "status_code": 200,
                "error": None,
            }],
        }

    @app.get("/api/setup/status")
    async def setup_status():
        return {"auth_required": not dev_no_login, "needs_provider_setup": False,
                "needs_setup": False, "app_mode": "dev"}

    @app.get("/api/runtime/status")
    async def runtime_status(request: Request):
        return {"service": "genbox", "runtime_id": "synthetic-workbench-lab",
                "mode": "dev", "version": "WB1-LAB", "port": request.url.port}

    @app.get("/api/health")
    async def health():
        return {"status": "ok"}

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8906)
    parser.add_argument("--info-dir", type=Path)
    parser.add_argument("--dev-no-login", action="store_true",
                        help="Synthetic loopback lab only: no browser key entry")
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(prefix="genbox-wb1-lab-"))
    key = secrets.token_urlsafe(32)
    # Opt-in local lab delivery only. Never print credentials or use URL tokens.
    info = args.info_dir or root
    info.mkdir(parents=True, exist_ok=True)
    if not args.dev_no_login:
        with (info / "workbench-lab-key.txt").open("x", encoding="utf-8") as handle:
            handle.write(key)
    print(f"Synthetic WB-1 lab: http://127.0.0.1:{args.port}/#/workbench", flush=True)
    print(f"Runtime: {root}", flush=True)
    if not args.dev_no_login:
        print(f"Credential file: {info / 'workbench-lab-key.txt'}", flush=True)
    uvicorn.run(create_lab(root, key, dev_no_login=args.dev_no_login), host="127.0.0.1", port=args.port,
                access_log=False, log_level="warning")


if __name__ == "__main__":
    main()
