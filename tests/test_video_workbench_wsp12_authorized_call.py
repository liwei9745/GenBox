"""WSP-12 offline tests for the single-use authorized understanding call.

Synthetic credentials and fake HTTP clients only; no real request is sent.
"""

from decimal import Decimal

import httpx
import pytest

from video_workbench.ai import cost_gate as cg
from video_workbench.ai import credentials as cred
from video_workbench.ai import records as r
from video_workbench.ai.live_understanding import (
    AuthorizedUnderstandingCall,
    LiveCallAuthorization,
    LiveCallError,
)
from test_video_workbench_ai_controlled_analysis import configure, queued
from test_video_workbench_ai_lifecycle import (  # noqa: F401
    OWNER, rig, snapshot, source_snapshot,
)
from test_video_workbench_ai_understanding_rest import synthetic_envelope


KEY = "synthetic-wsp12-server-key-not-real"
FIXTURE_SHA256 = "511D06B5A15B2D3609AAF35BB14CB9FF68B528C50F07143F7AC68BB7E935593F"


class _Environ:
    def __init__(self, values):
        self._values = values

    def get(self, name):
        return self._values.get(name)


class CountingLoader:
    def __init__(self, environ):
        self._inner = cred.ServerCredentialLoader(environ=environ)
        self.calls = 0

    def load(self):
        self.calls += 1
        return self._inner.load()


class _FakeResponse:
    def __init__(self, status_code=200, chunks=(b"{}",)):
        self.status_code = status_code
        self._chunks = chunks

    def iter_bytes(self, chunk_size):
        yield from self._chunks


class _Context:
    def __init__(self, response):
        self._response = response

    def __enter__(self):
        return self._response

    def __exit__(self, *_):
        return False


class _FakeClient:
    def __init__(self, response):
        self._response = response

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def stream(self, method, url, headers=None, content=None):
        return _Context(self._response)


class _BoomClient:
    def __init__(self, **_kwargs):
        pass

    def __enter__(self):
        raise httpx.ConnectError("synthetic")

    def __exit__(self, *_):
        return False


def envelope_client():
    envelope = r.canonical(synthetic_envelope())
    return lambda **_: _FakeClient(_FakeResponse(200, [envelope]))


def boom_client():
    return lambda **_: _BoomClient()


def price_card():
    return cg.UnderstandingPriceCard(
        text_input_usd_per_1k=Decimal("0.001"),
        video_input_usd_per_1k=Decimal("0.002"),
        text_output_usd_per_1k=Decimal("0.004"),
        thinking_output_usd_per_1k=Decimal("0.004"),
    )


def cost_evidence(**changes):
    values = {
        "price_card_verified": True,
        "worst_case_verified": True,
        "account_hard_stop_verified": True,
        "price_card": price_card(),
        "worst_case_cost_usd": Decimal("0.50"),
        "account_hard_stop_usd": Decimal("5.00"),
    }
    values.update(changes)
    return cg.UnderstandingCostEvidence(**values)


def authorization(**changes):
    values = {
        "real_request_approved": True,
        "estimated_cost_usd": "1.00",
        "cost_evidence": cost_evidence(),
    }
    values.update(changes)
    return LiveCallAuthorization(**values)


def build(rig, *, loader=None, client=None, **kwargs):
    return AuthorizedUnderstandingCall(
        rig.workflow, OWNER,
        authorization=kwargs.pop("authorization", authorization()),
        credential_loader=loader,
        client_factory=client,
        **kwargs,
    )


def test_requires_an_explicit_authorization_object(rig):
    with pytest.raises(LiveCallError, match="授权"):
        AuthorizedUnderstandingCall(rig.workflow, OWNER, authorization=None)
    with pytest.raises(LiveCallError, match="授权"):
        AuthorizedUnderstandingCall(
            rig.workflow, OWNER, authorization={"real_request_approved": True},
        )


def test_no_approval_refuses_before_reading_the_credential(rig):
    loader = CountingLoader(_Environ({cred.ENV_NAME: KEY}))
    call = build(rig, loader=loader,
                 authorization=authorization(real_request_approved=False))
    with pytest.raises(cg.CostNotAuthorized, match="尚未单独批准"):
        call.execute("task_not_reached")
    assert loader.calls == 0
    assert call.used is True


def test_missing_cost_evidence_refuses_before_reading_the_credential(rig):
    loader = CountingLoader(_Environ({cred.ENV_NAME: KEY}))
    call = build(
        rig, loader=loader,
        authorization=authorization(cost_evidence=cg.UnderstandingCostEvidence()),
    )
    with pytest.raises(cg.CostNotAuthorized):
        call.execute("task_not_reached")
    assert loader.calls == 0


def test_unverified_numeric_hard_stop_is_not_account_evidence(rig):
    loader = CountingLoader(_Environ({cred.ENV_NAME: KEY}))
    call = build(
        rig, loader=loader,
        authorization=authorization(cost_evidence=cost_evidence(
            account_hard_stop_verified=False, account_hard_stop_usd=Decimal("5.00"),
        )),
    )
    with pytest.raises(cg.CostNotAuthorized, match="未核验"):
        call.execute("task_not_reached")
    assert loader.calls == 0


def test_single_call_completes_journals_and_binds_the_source(rig, monkeypatch, tmp_path):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    before = source_snapshot(rig)
    loader = CountingLoader(_Environ({cred.ENV_NAME: KEY}))
    call = build(rig, loader=loader, client=envelope_client(),
                 isolated_root=tmp_path, attempt_id="wsp12-attempt-1")

    result = call.execute(task["task_id"])

    assert result["schema"] == "wsp12.authorized_understanding_call.v1"
    assert result["state"] == "completed"
    assert result["credential_read"] is True
    assert result["submit_calls"] == 1
    assert result["journal_claimed"] is True
    assert result["cleanup"] == "not_needed"
    assert result["automatic_retry"] is False
    assert result["automatic_fallback"] is False
    assert result["automatic_model_switch"] is False
    assert result["requires_explicit_review"] is True
    assert result["replaces_source"] is False
    assert result["modifies_original_project"] is False
    assert KEY not in repr(result) and loader.calls == 1

    marker = tmp_path / cg.ATTEMPT_DIR / "wsp12-attempt-1.jsonl"
    raw = marker.read_text(encoding="ascii")
    assert '"stage":"prepared"' in raw and '"stage":"received"' in raw
    assert KEY not in raw and "https" not in raw and "interactions" not in raw

    analysis = snapshot(rig)["analyses"][0]
    assert analysis["binding"]["source"]["digest"] == "sha256:" + rig.asset.content_sha256
    assert rig.asset.content_sha256.upper() == FIXTURE_SHA256
    assert not snapshot(rig)["candidates"]
    assert source_snapshot(rig) == before

    with pytest.raises(LiveCallError, match="一次性"):
        call.execute(task["task_id"])


def test_unknown_submission_is_recorded_and_never_retried(rig, monkeypatch, tmp_path):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    loader = CountingLoader(_Environ({cred.ENV_NAME: KEY}))
    call = build(rig, loader=loader, client=boom_client(),
                 isolated_root=tmp_path, attempt_id="wsp12-attempt-2")

    result = call.execute(task["task_id"])

    assert result["state"] in {"submission_unknown", "interrupted"}
    assert result["submit_calls"] == 1
    assert loader.calls == 1
    raw = (tmp_path / cg.ATTEMPT_DIR / "wsp12-attempt-2.jsonl").read_text(encoding="ascii")
    assert '"failure":"submission_unknown"' in raw
    assert not snapshot(rig)["results"]

    with pytest.raises(LiveCallError, match="一次性"):
        call.execute(task["task_id"])

    replay = build(rig, loader=loader, client=envelope_client(),
                   isolated_root=tmp_path, attempt_id="wsp12-attempt-2")
    with pytest.raises(cg.CostNotAuthorized, match="已存在"):
        replay.execute(task["task_id"])
    assert loader.calls == 1


def test_missing_credential_fails_closed_after_the_durable_claim(rig, monkeypatch, tmp_path):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    loader = CountingLoader(_Environ({}))
    call = build(rig, loader=loader, client=envelope_client(),
                 isolated_root=tmp_path, attempt_id="wsp12-attempt-3")

    with pytest.raises(cred.CredentialUnavailable):
        call.execute(task["task_id"])

    marker = tmp_path / cg.ATTEMPT_DIR / "wsp12-attempt-3.jsonl"
    assert marker.exists() and '"stage":"prepared"' in marker.read_text(encoding="ascii")
    assert loader.calls == 1
    assert call.used is True
