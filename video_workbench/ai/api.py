"""AI review/discovery routes attached to the existing workbench auth guard."""

import json

from fastapi import Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from . import records
from .views import AIViews
from ..assets import WORKSPACE_OWNER


def register_read_routes(router, resolve_service, json_body, no_query, candidate_response):
    async def body(request, fields, limit):
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            records.invalid()
        value = await json_body(request, limit)
        if not isinstance(value, dict):
            records.invalid()
        if fields:
            records.keys(value, fields)
        elif value != {}:
            records.invalid()
        records.canonical(value, limit=limit)
        return value

    async def empty(request):
        no_query(request)
        async for chunk in request.stream():
            if chunk:
                records.invalid()

    async def respond(method, *args, **kwargs):
        view = AIViews(resolve_service())
        result = await run_in_threadpool(getattr(view, method), WORKSPACE_OWNER, *args, **kwargs)
        return JSONResponse(result, headers={"Cache-Control": "private, no-store"})

    async def candidate_bytes(candidate_id, request):
        no_query(request)
        await empty(request)
        # Candidate authorization hashes and opens the exact claimed file.
        # Keep that bounded but potentially expensive work off the event loop.
        return await run_in_threadpool(
            candidate_response, resolve_service(), candidate_id, request,
        )

    @router.get("/ai/profiles")
    async def profiles(request: Request):
        await empty(request)
        return await respond("profiles")

    @router.get("/ai/capability-catalog")
    async def capability_catalog(request: Request):
        await empty(request)
        return await respond("capability_catalog")

    @router.post("/ai/capability-preflight")
    async def capability_preflight(request: Request):
        value = await body(request, "provider_id model_id capability", 4096)
        return await respond("capability_preflight", **value)

    @router.post("/ai/capability-result-route")
    async def capability_result_route(request: Request):
        value = await body(
            request,
            "provider_id model_id capability state has_suggestion has_video_url "
            "expired decision_id",
            4096,
        )
        return await respond("capability_result_route", **value)

    @router.post("/ai/projects/{project_id}/instructions")
    async def save_instruction(project_id: str, request: Request):
        value = await body(request, "expected_head_revision fields", 128 * 1024)
        return await respond("save_instruction", project_id, **value)

    @router.get("/ai/projects/{project_id}/instructions/{instruction_id}")
    async def instruction(project_id: str, instruction_id: str, request: Request):
        await empty(request)
        return await respond("instruction", project_id, instruction_id)

    @router.post("/ai/analysis-plans")
    async def create_analysis_plan(request: Request):
        value = await body(request, "instruction_ref profile_id parameter_values selection", 128 * 1024)
        return await respond("create_analysis_plan", **value)

    @router.post("/ai/edit-plans")
    async def create_edit_plan(request: Request):
        value = await body(
            request, "instruction_ref profile_id parameter_values selection audio_policy",
            128 * 1024,
        )
        return await respond("create_edit_plan", **value)

    @router.get("/ai/plans/{operation}/{plan_id}")
    async def plan(operation: str, plan_id: str, request: Request):
        await empty(request)
        return await respond("plan", operation, plan_id)

    @router.post("/ai/consents")
    async def grant_consent(request: Request):
        value = await body(request, "plan_ref authorized_actions", 4096)
        return await respond("grant_consent", **value)

    @router.get("/ai/consents/{consent_id}")
    async def consent(consent_id: str, request: Request):
        await empty(request)
        return await respond("consent", consent_id)

    @router.post("/ai/submissions")
    async def submit(request: Request):
        value = await body(request, "consent_id", 4096)
        result = await respond("submit", **value)
        state = json.loads(result.body).get("state")
        result.status_code = 200 if state in {
            "completed", "failed", "cancelled", "upload_unknown",
            "submission_unknown", "interrupted",
        } else 202
        return result

    @router.get("/ai/tasks/{task_id}")
    async def task(task_id: str, request: Request):
        await empty(request)
        return await respond("task", task_id)

    @router.post("/ai/tasks/{task_id}/cancel")
    async def cancel(task_id: str, request: Request):
        await body(request, "", 1024)
        return await respond("cancel", task_id)

    @router.get("/ai/candidates/{candidate_id}")
    async def candidate(candidate_id: str, request: Request):
        await empty(request)
        return await respond("candidate", candidate_id)

    @router.get("/ai/candidates/{candidate_id}/content")
    async def candidate_content(candidate_id: str, request: Request):
        return await candidate_bytes(candidate_id, request)

    @router.post("/ai/candidates/{candidate_id}/accept")
    async def accept_candidate(candidate_id: str, request: Request):
        value = await body(
            request, "expected_candidate_revision expected_project_revision", 1024,
        )
        return await respond("accept_candidate", candidate_id, **value)

    @router.post("/ai/candidates/{candidate_id}/discard")
    async def discard_candidate(candidate_id: str, request: Request):
        value = await body(request, "expected_candidate_revision", 1024)
        return await respond("discard_candidate", candidate_id, **value)

    @router.get("/ai/analyses/{analysis_id}/result")
    async def analysis(analysis_id: str, request: Request):
        await empty(request)
        return await respond("analysis", analysis_id)

    @router.post("/ai/analyses/{analysis_id}/accept")
    async def accept_analysis(analysis_id: str, request: Request):
        value = await body(request, "expected_instruction_revision", 1024)
        return await respond("accept_analysis", analysis_id, **value)

    @router.post("/ai/projects/{project_id}/history")
    async def history(project_id: str, request: Request):
        value = await body(request, "kind cursor limit", 4096)
        return await respond("history", project_id, **value)
