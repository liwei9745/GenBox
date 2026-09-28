"""WSP-12 single-use authorized live-understanding execution package.

This module is the one explicit entry point that composes the existing
credential, cost-gate, transport and controlled-understanding boundaries into
a single authorized call.  It is deliberately not registered anywhere:

* no default credential source beyond the fixed server environment variable;
* no provider registration, browser route or UI wiring;
* no retry, fallback, model switch or automatic acceptance;
* the durable one-shot journal marker is created before a credential is read
  or a transport can exist.

Every package test uses synthetic credentials and a fake HTTP client.  This
module never sends a request by itself; a caller must supply a complete,
evidence-backed :class:`LiveCallAuthorization` for exactly one call.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import cost_gate as cg
from . import credentials as cred
from . import understanding as u
from .runner import AIRunner


LIVE_CALL_SCHEMA = "wsp12.authorized_understanding_call.v1"
SUCCESS_STATES = frozenset({"completed"})
CLEANUP_NOT_NEEDED = "not_needed"


class LiveCallError(RuntimeError):
    """Bounded public error; never contains a credential or remote handle."""


@dataclass(frozen=True)
class LiveCallAuthorization:
    """In-memory authorization bundle for exactly one live understanding call.

    ``cost_evidence`` carries the external price/worst-case/hard-stop
    declarations and ``bounded_risk_approval`` is the optional channel-specific
    acknowledgement when no account-side hard stop exists.  ``real_request_
    approved`` must be explicitly set; nothing defaults to authorized.
    """

    real_request_approved: bool = False
    estimated_cost_usd: object = None
    cost_evidence: object = None
    bounded_risk_approval: object = None


class AuthorizedUnderstandingCall:
    """Single-use, evidence-gated composition of the existing safety boundaries.

    The call is intentionally not reusable: construction alone grants no
    authority, and one instance can attempt at most one task.  A missing
    credential, missing cost evidence or missing approval fails closed before
    any transport or injected client can exist.
    """

    def __init__(
        self,
        workflow,
        owner,
        *,
        authorization,
        credential_loader=None,
        client_factory=None,
        controller=None,
        isolated_root=None,
        attempt_id=None,
    ):
        if type(authorization) is not LiveCallAuthorization:
            raise LiveCallError("缺少显式真实调用授权。")
        self.workflow = workflow
        self.owner = owner
        self._authorization = authorization
        self._credential_loader = credential_loader or cred.ServerCredentialLoader()
        self._client_factory = client_factory
        self._controller = controller or cg.UnderstandingController(
            isolated_root=isolated_root, attempt_id=attempt_id,
        )
        self._used = False

    @property
    def used(self):
        return self._used

    def execute(self, task_id):
        """Run exactly one bounded understanding attempt for a queued task."""
        if self._used:
            raise LiveCallError("真实调用执行包为一次性使用；禁止重放。")
        self._used = True
        auth = self._authorization

        # 1. Cost evidence and the durable one-shot marker come first, so no
        #    credential is read and no client can exist before this passes.
        permit = self._controller.arm(
            real_request_approved=auth.real_request_approved,
            estimated_cost_usd=auth.estimated_cost_usd,
            cost_evidence=auth.cost_evidence,
            bounded_risk_approval=auth.bounded_risk_approval,
        )
        journal = self._controller.journal

        state = "rejected"
        submit_calls = 0
        try:
            # 2. One credential read -> exactly one transport construction.
            handle = self._credential_loader.load()
            transport = cred.transport_for_handle(
                handle, client_factory=self._client_factory,
            )

            # 3. Durable task-bound authority and the controlled adapter.
            authority = u.AnalysisAuthority(self.workflow, self.owner)
            authority_permit = authority.issue(task_id)
            adapter = u.ControlledUnderstanding(
                authority, authority_permit, client_factory=lambda: transport.submit,
            )

            # 4. Exactly one runner attempt. Unknown or failed outcomes are
            #    recorded as such and are never retried.
            result = AIRunner(self.workflow, adapter.callbacks()).run(
                self.owner, task_id,
            )
            submit_calls = transport.submit_calls
            state = result["state"]
            if journal is not None:
                if state in SUCCESS_STATES:
                    journal.write(
                        stage="received", cleanup=CLEANUP_NOT_NEEDED, failure="none",
                    )
                else:
                    journal.write(
                        stage="failed", cleanup=CLEANUP_NOT_NEEDED,
                        failure="submission_unknown",
                    )
            self._controller.consume(permit)
        finally:
            if journal is not None:
                journal.close()

        return {
            "schema": LIVE_CALL_SCHEMA,
            "state": state,
            "credential_read": True,
            "submit_calls": submit_calls,
            "journal_claimed": journal is not None and journal.claimed,
            "cleanup": CLEANUP_NOT_NEEDED,
            "automatic_retry": False,
            "automatic_fallback": False,
            "automatic_model_switch": False,
            "requires_explicit_review": True,
            "replaces_source": False,
            "modifies_original_project": False,
        }
