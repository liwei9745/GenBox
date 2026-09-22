"""Explicit trusted callbacks with durable, analysis-scoped UA-2 admission."""

from contextlib import ExitStack
from copy import deepcopy
from dataclasses import dataclass
import time
import threading

from . import records as r
from . import lifecycle
from ..media.ingest import _fail, _SAFE_MESSAGES
from ..projects import schema


@dataclass(frozen=True)
class FixtureReceipt:
    """Internal receipt shape; provenance comes from the bound profile, not this name."""

    status: str
    handle: object = None
    result: object = None
    reason_code: str | None = None


@dataclass(frozen=True)
class FixtureCallbacks:
    submit: object
    upload: object = None
    poll: object = None
    download: object = None
    # Optional local-only preparation context manager, before possible I/O.
    prepare: object = None


class AIRunner:
    """One explicit execution, bounded polling and no retry of dispatch."""

    def __init__(self, workflow, callbacks, *, stop_event=None):
        if type(callbacks) is not FixtureCallbacks or not callable(callbacks.submit):
            raise ValueError("fixture callbacks required")
        if any(value is not None and not callable(value)
               for value in (callbacks.upload, callbacks.poll, callbacks.download, callbacks.prepare)):
            raise ValueError("invalid fixture callback")
        self.workflow = workflow
        self.service = workflow.service
        self.callbacks = callbacks
        self.stop_event = stop_event

    def _stopping(self):
        return self.stop_event is not None and self.stop_event.is_set()

    def _task(self, owner, task_id):
        snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
        submit = next(item for item in snapshot["submits"] if item["submit_id"] == task["submit_id"])
        _, plan = self.workflow._locate_plan(owner, submit["plan"])
        return snapshot, task, submit, plan

    def _check_boundary(self, owner, snapshot, submit, plan, resources):
        consent = next(item for item in snapshot["consents"] if item["consent_id"] == submit["consent_id"])
        if schema.timestamp(lifecycle._now()) >= schema.timestamp(consent["expires_at"]):
            raise _fail("conflict", "submit", field="expires_at")
        self.workflow._revalidate(owner, snapshot, plan, resources)

    def _context(self, task_id, snapshot, submit, plan):
        binding = plan["binding"]
        return {
            "task_id": task_id, "operation": submit["plan"]["operation"],
            "compiled_instruction": self.workflow._value(snapshot, binding["compiled_digest"], "compiled"),
            "plan": deepcopy(plan),
            "profile": self.workflow._value(snapshot, binding["profile_digest"], "profile"),
            "idempotency_key": submit["idempotency_key"],
        }

    def _boundary(self, owner, task_id, stage, resources):
        flow = self.workflow
        with flow._locked(owner):
            snapshot, task, submit, plan = self._task(owner, task_id)
            if task["state"] in r.TERMINAL:
                return None
            if task["cancel_requested"] or self._stopping():
                flow._finish_task(snapshot, task, flow._uncertain_state(task, cancelled=True))
                return None
            try:
                self._check_boundary(owner, snapshot, submit, plan, resources)
            except Exception:
                flow._finish_task(snapshot, task, flow._uncertain_state(task), reason_code="conflict")
                return None
            binding = plan["binding"]
            transport = flow._value(snapshot, binding["transport_policy_digest"], "transport_policy")
            mode = transport["media_delivery"]
            if stage == "upload":
                if task["state"] != "queued" or mode != "separate_upload":
                    raise _fail("conflict", "submit")
                flow._change_task(task, state="uploading", upload_boundary="possible")
            else:
                if task["state"] not in {"queued", "uploading"} or (
                    mode == "separate_upload" and task["upload_boundary"] != "confirmed"
                ):
                    raise _fail("conflict", "submit")
                flow._change_task(
                    task, state="submitted", post_boundary="possible",
                    upload_boundary="possible" if mode == "inline_post" else task["upload_boundary"],
                )
            # Any exception here aborts this run; no callback may consume an
            # uncertain permit, even when replace has already changed the file.
            flow._settle(snapshot, task_id)
            return self._context(task_id, snapshot, submit, plan)

    def _finish_unknown(self, owner, task_id):
        with self.workflow._locked(owner):
            snapshot, task, _, _ = self._task(owner, task_id)
            if task["state"] in r.TERMINAL:
                return deepcopy(task)
            return self.workflow._finish_task(
                snapshot, task, self.workflow._uncertain_state(
                    task, cancelled=task["cancel_requested"]),
                reason_code="internal",
            )

    def _upload_confirmed(self, owner, task_id):
        with self.workflow._locked(owner):
            snapshot, task, _, _ = self._task(owner, task_id)
            if task["state"] in r.TERMINAL:
                return False
            if task["cancel_requested"] or self._stopping():
                self.workflow._finish_task(snapshot, task, "cancelled", upload_boundary="confirmed")
                return False
            self.workflow._change_task(task, upload_boundary="confirmed")
            self.workflow._settle(snapshot, task_id)
            return True

    @staticmethod
    def _valid_receipt(receipt):
        if type(receipt) is not FixtureReceipt or type(receipt.status) is not str or (
            receipt.status not in {"pending", "complete", "rejected"}
        ):
            return False
        if receipt.reason_code is not None and (
            type(receipt.reason_code) is not str or receipt.reason_code not in _SAFE_MESSAGES
        ):
            return False
        if receipt.status == "pending":
            return receipt.handle is not None and receipt.result is None and receipt.reason_code is None
        if receipt.status == "complete":
            return receipt.handle is None and receipt.reason_code is None
        return receipt.handle is None and receipt.result is None and receipt.reason_code is not None

    def _receipt(self, owner, task_id, receipt):
        if not self._valid_receipt(receipt):
            self._finish_unknown(owner, task_id)
            return False
        flow = self.workflow
        with flow._locked(owner):
            snapshot, task, _, plan = self._task(owner, task_id)
            if task["state"] in r.TERMINAL:
                return False
            if task["cancel_requested"] or self._stopping():
                flow._finish_task(snapshot, task, "submission_unknown")
                return False
            mode = flow._value(snapshot, plan["binding"]["transport_policy_digest"],
                               "transport_policy")["media_delivery"]
            if receipt.status == "rejected":
                # A rejection during polling cannot prove that the acknowledged
                # operation was never created.
                state = "submission_unknown" if task["post_boundary"] == "confirmed" else "failed"
                flow._finish_task(snapshot, task, state, reason_code=receipt.reason_code)
                return False
            flow._change_task(
                task, state="polling" if receipt.status == "pending" else "downloading",
                post_boundary="confirmed",
                upload_boundary="confirmed" if mode == "inline_post" else task["upload_boundary"],
            )
            flow._settle(snapshot, task_id)
            return True

    def _may_continue(self, owner, task_id):
        with self.workflow._locked(owner):
            snapshot, task, _, _ = self._task(owner, task_id)
            if task["state"] in r.TERMINAL:
                return False
            if task["cancel_requested"] or self._stopping():
                self.workflow._finish_task(snapshot, task, "submission_unknown")
                return False
            return True

    def _output(self, owner, task_id, output):
        flow = self.workflow
        edit = False
        with flow._locked(owner):
            snapshot, task, submit, plan = self._task(owner, task_id)
            if task["state"] in r.TERMINAL:
                return deepcopy(task)
            if task["cancel_requested"] or self._stopping():
                return flow._finish_task(snapshot, task, "submission_unknown")
            if submit["plan"]["operation"] == "edit":
                edit = True
            else:
                try:
                    r.keys(output, "target_description ambiguity changes preserve unresolved")
                    now = lifecycle._now()
                    result = {
                        **deepcopy(output), "record_version": 1, "analysis_id": plan["analysis_id"],
                        "result_revision": 1, "plan": deepcopy(submit["plan"]), "task_id": task_id,
                        "created_at": now, "expires_at": lifecycle._expires(now, 24 * 60),
                    }
                    r.validate_record("results", result)
                    # Validate suggestions against the unchanged visible preset.
                    ins = flow._instruction(snapshot, plan["binding"]["instruction"], head=False)
                    r._edits({**ins, **output})
                except Exception:
                    return flow._finish_task(snapshot, task, "failed", reason_code="invalid_result")
                snapshot["results"].append(result)
                return flow._finish_task(
                    snapshot, task, "completed",
                    result_ref={"kind": "analysis", "id": plan["analysis_id"], "revision": 1},
                )
        # Candidate qualification owns decoded facts, private materialization
        # and final task/result closure. It must acquire the lock itself.
        candidate_service = getattr(self.service, "ai_candidates", None)
        if edit and candidate_service is not None:
            return candidate_service.complete_edit(owner, task_id, output)
        return flow.get_task(owner, task_id)

    @lifecycle._port
    def run(self, owner, task_id):
        r.identity(task_id, "task")
        flow = self.workflow
        token = threading.Event()
        with flow._locked(owner):
            snapshot, task, _, plan = self._task(owner, task_id)
            if task["state"] in r.TERMINAL or task_id in self.service._ai_active:
                return deepcopy(task)
            if self._stopping():
                return flow._finish_task(
                    snapshot, task, flow._uncertain_state(task, cancelled=True),
                )
            if task["state"] != "queued":
                return flow._finish_task(snapshot, task, flow._uncertain_state(task),
                                         reason_code="internal")
            mode = flow._value(snapshot, plan["binding"]["transport_policy_digest"],
                               "transport_policy")["media_delivery"]
            self.service._ai_active[task_id] = token
        try:
            with ExitStack() as resources:
                try:
                    from .understanding import admit_callbacks
                    with flow._locked(owner):
                        snapshot, _, submit, plan = self._task(owner, task_id)
                        admit_callbacks(
                            flow, owner, self._context(task_id, snapshot, submit, plan),
                            self.callbacks,
                        )
                except Exception:
                    return self._finish_unknown(owner, task_id)
                if self.callbacks.prepare is not None:
                    try:
                        with flow._locked(owner):
                            snapshot, task, submit, plan = self._task(owner, task_id)
                            if task["cancel_requested"] or self._stopping():
                                return flow._finish_task(snapshot, task, "cancelled")
                            self._check_boundary(owner, snapshot, submit, plan, resources)
                            context = self._context(task_id, snapshot, submit, plan)
                        resources.enter_context(self.callbacks.prepare(deepcopy(context)))
                    except Exception:
                        return self._finish_unknown(owner, task_id)
                uploaded = None
                if mode == "separate_upload":
                    if self.callbacks.upload is None:
                        return self._finish_unknown(owner, task_id)
                    context = self._boundary(owner, task_id, "upload", resources)
                    if context is None:
                        return flow.get_task(owner, task_id)
                    try:
                        uploaded = self.callbacks.upload(deepcopy(context))
                    except Exception:
                        return self._finish_unknown(owner, task_id)
                    if not self._upload_confirmed(owner, task_id):
                        return flow.get_task(owner, task_id)
                context = self._boundary(owner, task_id, "post", resources)
                if context is None:
                    return flow.get_task(owner, task_id)
                started = time.monotonic()
                try:
                    receipt = self.callbacks.submit(deepcopy(context), uploaded)
                except Exception:
                    return self._finish_unknown(owner, task_id)
                if not self._receipt(owner, task_id, receipt):
                    return flow.get_task(owner, task_id)
                polls = 0
                while receipt.status == "pending":
                    if polls >= 60 or time.monotonic() - started >= 600 or self.callbacks.poll is None:
                        return self._finish_unknown(owner, task_id)
                    if not self._may_continue(owner, task_id):
                        return flow.get_task(owner, task_id)
                    polls += 1
                    try:
                        receipt = self.callbacks.poll(deepcopy(context), receipt.handle)
                    except Exception:
                        return self._finish_unknown(owner, task_id)
                    if time.monotonic() - started >= 600:
                        return self._finish_unknown(owner, task_id)
                    if not self._receipt(owner, task_id, receipt):
                        return flow.get_task(owner, task_id)
                if not self._may_continue(owner, task_id):
                    return flow.get_task(owner, task_id)
                output = receipt.result
                if self.callbacks.download is not None:
                    try:
                        output = self.callbacks.download(deepcopy(context), output)
                    except Exception:
                        return self._finish_unknown(owner, task_id)
                return self._output(owner, task_id, output)
        finally:
            with self.service.runtime.lock:
                if self.service._ai_active.get(task_id) is token:
                    del self.service._ai_active[task_id]
