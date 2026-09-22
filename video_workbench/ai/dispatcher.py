"""Service-owned explicit callbacks; runner enforces UA-2 analysis admission."""

from copy import deepcopy
import threading

from . import records as r
from .runner import AIRunner, FixtureCallbacks
from ..media import MediaIngestError
from ..media.ingest import _fail


class AIDispatcher:
    """Bounded runner ownership; no default callbacks or built-in transport."""

    def __init__(self, service, callbacks, *, max_workers=2):
        if type(callbacks) is not FixtureCallbacks:
            raise ValueError("fixture callbacks required")
        if type(max_workers) is not int or not 1 <= max_workers <= 2:
            raise ValueError("invalid worker limit")
        self.service = service
        self.workflow = service.ai_workflow
        self.callbacks = callbacks
        self._slots = threading.BoundedSemaphore(max_workers)
        self._lock = threading.RLock()
        self._threads = {}
        self._closed = False
        self._stop = threading.Event()
        self._admitting = 0

    def _task_info(self, owner, consent_id):
        with self.workflow._locked(owner):
            snapshot, consent = self.workflow._locate(
                owner, "consents", "consent_id", consent_id,
            )
            previous = next((
                item for item in snapshot["submits"]
                if item["consent_id"] == consent_id
            ), None)
            if previous is not None:
                task = next(item for item in snapshot["tasks"]
                            if item["task_id"] == previous["task_id"])
                return deepcopy(task), False
            if consent["plan"]["operation"] == "edit":
                _, plan = self.workflow._locate_plan(owner, consent["plan"])
                output_digest = plan["binding"]["output_policy_digest"]
                output = self.workflow._value(snapshot, output_digest, "output_policy")
                if output["audio_policy"] != "silent":
                    raise _fail("unsupported_capability", "submit", field="audio_policy")
            return None, True

    def _settle_unstarted(self, owner, task_id, *, wait=False):
        with self.workflow._locked(owner, wait=wait):
            snapshot, task = self.workflow._locate(owner, "tasks", "task_id", task_id)
            if task["state"] in r.TERMINAL:
                return deepcopy(task)
            # A runner can fail after it has crossed an upload or provider
            # boundary.  Do not leave that durable task looking active: the
            # existing uncertainty classifier maps the last boundary to the
            # correct non-replayable terminal state.
            return self.workflow._finish_task(
                snapshot, task, self.workflow._uncertain_state(
                    task, cancelled=task["cancel_requested"],
                ), reason_code="internal",
            )

    def submit(self, owner, consent_id):
        r.identity(consent_id, "con")
        existing, fresh = self._task_info(owner, consent_id)
        if not fresh:
            return existing
        with self._lock:
            if self._closed:
                raise _fail("conflict", "submit", retryable=True, field="task")
            if not self._slots.acquire(blocking=False):
                raise _fail("conflict", "submit", retryable=True, field="task")
            self._admitting += 1
        owned = False
        try:
            task, created = self.workflow.submit(
                owner, consent_id, _return_created=True,
            )
            if not created:
                return task
            with self._lock:
                owned = True
                self._threads[task["task_id"]] = None
                if not self._closed:
                    thread = threading.Thread(
                        target=self._run, args=(owner, task["task_id"]),
                        name="genbox-ai-fixture", daemon=True,
                    )
                    self._threads[task["task_id"]] = thread
                    try:
                        thread.start()
                    except RuntimeError:
                        self._threads[task["task_id"]] = None
                    else:
                        return task
            # Never wait for workflow/runtime locks under the dispatcher lock.
            result = self._settle_unstarted(owner, task["task_id"])
            with self._lock:
                self._threads.pop(task["task_id"], None)
                owned = False
            return result
        finally:
            with self._lock:
                self._admitting -= 1
            if not owned:
                self._slots.release()

    def _run(self, owner, task_id):
        settled = False
        try:
            AIRunner(self.workflow, self.callbacks, stop_event=self._stop).run(owner, task_id)
            settled = True
        except Exception:
            # Runner boundaries settle known/unknown states. This guard keeps
            # worker exceptions out of the request thread and preserves records.
            try:
                # Only local settlement waits; a callback is never replayed.
                self._settle_unstarted(owner, task_id, wait=True)
                settled = True
            except (MediaIngestError, OSError, RuntimeError):
                pass
        finally:
            if settled:
                with self._lock:
                    self._threads.pop(task_id, None)
                    self._slots.release()

    def close(self, timeout=5):
        with self._lock:
            self._closed = True
            threads = list(self._threads.values())
        with self.service.runtime.lock:
            self._stop.set()
            for event in self.service._ai_active.values():
                event.set()
        for thread in threads:
            if thread is not None:
                thread.join(timeout=timeout)
        with self._lock:
            # A failed durable settlement retains ownership even if its
            # thread exited. Storage recovery must precede runtime release.
            return bool(self._threads) or self._admitting > 0
