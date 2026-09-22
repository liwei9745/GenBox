"""Explicit, isolated Omni edit handoff; no default transport or credentials."""

from contextlib import contextmanager
from copy import deepcopy
import threading

from . import records as r
from .admission import controlled_edit_profile
from .google_w35 import GoogleOmniW35Transport, callbacks_for_transport
from .runner import AIRunner, FixtureCallbacks
from ..media.ingest import _fail


def _reject():
    raise _fail("unsupported_capability", "submit", field="profile")


class EditAuthority:
    """Single task-bound, in-memory grant; not a live-call or cost permit."""

    def __init__(self, workflow, owner):
        self.workflow, self.owner = workflow, owner
        self._grants = {}
        self._issued = set()
        self._lock = threading.RLock()
        self._root()

    def _root(self):
        root = self.workflow.controlled_edit_root
        if root is None or root != self.workflow.service.media.root.resolve(strict=True):
            _reject()
        return root

    def issue(self, task_id):
        with self.workflow._locked(self.owner), self._lock:
            runner = AIRunner(self.workflow, FixtureCallbacks(submit=lambda *_: None))
            snapshot, task, submit, plan = runner._task(self.owner, task_id)
            context = runner._context(task_id, snapshot, submit, plan)
            if (task_id in self._issued or not controlled_edit_profile(context["profile"])
                or context["operation"] != "edit" or task["state"] != "queued"
                or task["upload_boundary"] != "none" or task["post_boundary"] != "not_reached"
                or task["cancel_requested"]):
                _reject()
            token = object()
            self._grants[token] = (task_id, r.digest(context), self._root())
            self._issued.add(task_id)
            return token

    def check(self, token, context, *, consume=False):
        with self._lock:
            grant = self._grants.get(token)
            if grant is None or grant != (context["task_id"], r.digest(context), self._root()):
                _reject()
            if consume:
                del self._grants[token]


class ControlledOmniEdit:
    """Only a durable upload boundary may construct the server-owned transport.

    The injected factory is trusted server code. It must create the W3-5
    journal, cost permit and transport inside this call, never ahead of the
    persisted task boundary. Isolated tests inject synthetic MockTransport.
    """

    def __init__(self, authority, permit, *, transport_factory, source_resolver):
        if (type(authority) is not EditAuthority or not callable(transport_factory)
            or not callable(source_resolver)):
            _reject()
        self.authority, self.permit = authority, permit
        self.workflow, self.owner = authority.workflow, authority.owner
        self._transport_factory, self._source_resolver = transport_factory, source_resolver
        self._lock = threading.RLock()
        self._context_digest = None
        self._transport = None
        self._callbacks = None
        self._uploaded = None
        self._prepared = self._claimed = self._submitted = self._downloaded = False

    def _check(self, context, state):
        runner = AIRunner(self.workflow, FixtureCallbacks(submit=lambda *_: None))
        snapshot, task, submit, plan = runner._task(self.owner, context["task_id"])
        if (context != runner._context(task["task_id"], snapshot, submit, plan)
            or not controlled_edit_profile(context["profile"])
            or context["operation"] != "edit" or task["state"] != state
            or task["cancel_requested"] or self.workflow.controlled_edit_root
            != self.workflow.service.media.root.resolve(strict=True)):
            _reject()
        if state == "uploading" and task["upload_boundary"] != "possible":
            _reject()
        if state == "submitted" and (task["upload_boundary"] != "confirmed"
                                     or task["post_boundary"] != "possible"):
            _reject()
        if state == "downloading" and task["post_boundary"] != "confirmed":
            _reject()
        if self._context_digest is not None and self._context_digest != r.digest(context):
            _reject()

    def admit(self, workflow, owner, context):
        if workflow is not self.workflow or owner != self.owner:
            _reject()
        self._check(context, "queued")
        self.authority.check(self.permit, context)

    @contextmanager
    def prepare(self, context):
        with self._lock:
            if self._prepared:
                _reject()
            with self.workflow._locked(self.owner):
                self.admit(self.workflow, self.owner, context)
            self._prepared = True
            self._context_digest = r.digest(context)
        try:
            yield
        finally:
            if self._transport is not None:
                self._transport.__exit__(None, None, None)

    def upload(self, context):
        with self._lock:
            if not self._prepared or self._claimed:
                _reject()
            with self.workflow._locked(self.owner):
                self._check(context, "uploading")
                self.authority.check(self.permit, context, consume=True)
            self._claimed = True
        transport = self._transport_factory(deepcopy(context))
        if type(transport) is not GoogleOmniW35Transport:
            _reject()
        self._transport = transport
        transport.__enter__()
        self._callbacks = callbacks_for_transport(transport, self._source_resolver)
        self._uploaded = self._callbacks.upload(deepcopy(context))
        return self._uploaded

    def submit(self, context, uploaded):
        with self._lock:
            if not self._claimed or self._submitted or uploaded != self._uploaded:
                _reject()
            with self.workflow._locked(self.owner):
                self._check(context, "submitted")
            self._submitted = True
        return self._callbacks.submit(deepcopy(context), uploaded)

    def download(self, context, output):
        with self._lock:
            if not self._submitted or self._downloaded:
                _reject()
            with self.workflow._locked(self.owner):
                self._check(context, "downloading")
            self._downloaded = True
        return self._callbacks.download(deepcopy(context), output)

    def callbacks(self):
        return FixtureCallbacks(
            submit=self.submit, prepare=self.prepare, upload=self.upload,
            download=self.download,
        )
