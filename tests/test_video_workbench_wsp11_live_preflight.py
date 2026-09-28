"""WSP-11 final offline preflight before the first real understanding call.

This package is evidence closure only: every assertion is offline and
synthetic.  Nothing here reads a real key, enables a Provider, opens a network
connection, uploads private media or creates a fee.
"""

import base64
from decimal import Decimal
import hashlib
import json

import httpx
import pytest

from video_workbench.ai import cost_gate as cg
from video_workbench.ai import credentials as cred
from video_workbench.ai import records as r
from video_workbench.ai import understanding as u
from video_workbench.ai import understanding_transport as ut
from video_workbench.ai.contracts import AIContractError
from video_workbench.ai.runner import AIRunner
from video_workbench.ai.synthetic_protocol import route_capability_result
from video_workbench.ai.understanding_catalog import (
    CATALOG_REVISION,
    LOCAL_INPUT_BOUNDARY,
    capability_catalog,
    capability_decision,
    catalog_preflight,
)
from test_video_workbench_ai_controlled_analysis import configure, controlled, queued
from test_video_workbench_ai_lifecycle import FIXTURES, OWNER, rig, snapshot  # noqa: F401
from test_video_workbench_ai_understanding_rest import synthetic_envelope


FIRST_PROVIDER = "google"
FIRST_MODEL = "gemini-3.8-flash"
FIRST_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
FIXTURE_NAME = "cfr-h264.mp4"
FIXTURE_SHA256 = "511D06B5A15B2D3609AAF35BB14CB9FF68B528C50F07143F7AC68BB7E935593F"


def first_entry():
    return next(
        item for item in capability_catalog()
        if item["provider_id"] == FIRST_PROVIDER and item["model_id"] == FIRST_MODEL
    )


def manifest_fixture():
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    return next(item for item in manifest["fixtures"] if item["path"] == FIXTURE_NAME)


def parse(value, *, http_status=200):
    return u.parse_remote_response(
        r.canonical(value), http_status=http_status, preset_id="free_edit",
    )


def test_first_understanding_model_endpoint_and_interface_are_frozen():
    assert u.MODEL == FIRST_MODEL
    assert u.ENDPOINT == FIRST_ENDPOINT
    assert u.ADAPTER == "ua1_understanding_fixture"
    assert u.REVISION == 2
    assert u.FIELDS.split() == "target_description ambiguity changes preserve unresolved".split()

    entry = first_entry()
    assert entry["capability"] == "understanding"
    assert entry["operation"] == "video_understand"
    assert entry["availability"] == "blocked"
    assert entry["catalog_revision"] == CATALOG_REVISION == 3
    assert entry["adapter_id"] == "offline_capability_catalog"
    assert set(entry["input_modes"]) >= {"native_video_file", "file_id"}
    assert entry["file_readiness"] == {
        "required": True, "states": ("ACTIVE",), "submit_before_active": False,
    }
    assert entry["structured_output"] == "documented_json_schema"
    assert entry["response_text_path"] == "steps[].model_output.content[].text"
    assert entry["synthetic_protocol"]["adapter"] == "not_callable"
    assert entry["synthetic_protocol"]["terminal_states"] == (
        "completed", "failed", "truncated", "unknown",
    )

    # Omni/Veo stay generation/editing providers and are never the understanding interface.
    assert not any(
        entry["capability"] == "understanding" and "omni" in entry["model_id"]
        for entry in capability_catalog()
    )


def test_product_input_is_the_bounded_silent_h264_envelope():
    assert LOCAL_INPUT_BOUNDARY == {
        "container": "mp4",
        "video_codec": "h264",
        "audio": "silent_only",
        "max_bytes": 8 * 1024 * 1024,
        "max_duration_seconds": 10,
        "source_interval": "full_source_only",
        "preserve_source": True,
    }
    entry = first_entry()
    assert entry["local_input_boundary"] == LOCAL_INPUT_BOUNDARY
    assert entry["limits"]["formats"] == ("video/mp4",)
    assert entry["limits"]["frame_sampling"] == "provider_managed"
    assert u.MAX_SOURCE == 8 * 1024 * 1024
    assert u.MAX_REQUEST == 12 * 1024 * 1024
    assert u.MAX_RESPONSE == 256 * 1024
    assert u.MAX_SECONDS == 60


def test_fixture_material_hash_duration_size_and_silence_match_manifest():
    record = manifest_fixture()
    raw = (FIXTURES / FIXTURE_NAME).read_bytes()
    assert len(raw) == record["bytes"] == 198310
    assert 0 < len(raw) <= u.MAX_SOURCE
    assert hashlib.sha256(raw).hexdigest().upper() == record["sha256"] == FIXTURE_SHA256
    assert 0 < record["duration_us"] == 2_000_000 <= 10_000_000
    assert record["streams"] == ["video"]
    assert record["dimensions"] == [640, 360]
    assert record["format"] == "mp4/h264"


def test_built_request_binds_hashed_silent_mp4_and_static_flags(rig, monkeypatch):
    configure(rig, monkeypatch)
    task, _, _ = queued(rig)
    captured = []

    def factory():
        def send(raw):
            captured.append(raw)
            return 200, r.canonical(synthetic_envelope())
        return send

    local, _ = controlled(rig, task, factory=factory)
    result = AIRunner(rig.workflow, local.callbacks()).run(OWNER, task["task_id"])
    assert result["state"] == "completed"
    assert len(captured) == 1

    body = json.loads(captured[0])
    assert body["model"] == u.MODEL
    assert body["background"] is False
    assert body["stream"] is False
    assert body["store"] is False
    assert body["response_format"] == {
        "type": "text", "mime_type": "application/json", "schema": u.output_schema(),
    }

    video, instruction = body["input"]
    assert video["type"] == "video"
    assert video["mime_type"] == "video/mp4"
    assert video["processing"] == "static"
    assert instruction["type"] == "text"
    source = base64.b64decode(video["data"])
    assert source == (FIXTURES / FIXTURE_NAME).read_bytes()
    assert hashlib.sha256(source).hexdigest().upper() == FIXTURE_SHA256

    analysis = snapshot(rig)["analyses"][0]
    assert analysis["binding"]["source"]["digest"] == "sha256:" + rig.asset.content_sha256
    assert analysis["binding"]["source"]["source_in_us"] == 0
    assert analysis["binding"]["source"]["source_out_us"] == rig.asset.metadata.duration_us


def test_only_completed_model_matching_envelope_is_success():
    assert parse(synthetic_envelope())


@pytest.mark.parametrize("status", [
    "failed", "truncated", "unknown", "in_progress", "cancelled", "incomplete",
    "refused", "requires_action",
])
def test_non_completed_or_unknown_status_is_never_success(status):
    raw = synthetic_envelope()
    raw["status"] = status
    with pytest.raises(AIContractError):
        parse(raw)


@pytest.mark.parametrize("http_status", [0, 201, 204, 400, 401, 403, 429, 500, "200"])
def test_rejected_or_unverified_http_status_is_never_success(http_status):
    with pytest.raises(AIContractError):
        parse(synthetic_envelope(), http_status=http_status)


def test_wrong_model_or_extra_outputs_are_not_joined_or_selected():
    wrong_model = synthetic_envelope()
    wrong_model["model"] = "gemini-3.6-flash"
    with pytest.raises(AIContractError):
        parse(wrong_model)

    two_steps = synthetic_envelope()
    two_steps["steps"].append(two_steps["steps"][0])
    with pytest.raises(AIContractError):
        parse(two_steps)

    rejected = synthetic_envelope()
    rejected["errors"] = [{"code": "synthetic", "message": "synthetic refusal"}]
    with pytest.raises(AIContractError):
        parse(rejected)


class _BoomClient:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def __enter__(self):
        raise httpx.ConnectError("synthetic")

    def __exit__(self, *_):
        return False


class _FakeResponse:
    def __init__(self, chunks):
        self.status_code = 200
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


class _OversizeClient:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def stream(self, *_args, **_kwargs):
        return _Context(_FakeResponse([b"x" * (u.MAX_RESPONSE + 1)]))


def test_transport_is_single_shot_bounded_and_runs_unknown_without_retry():
    transport = ut.ControlledUnderstandingHTTPTransport(
        "synthetic-wsp11-key", client_factory=lambda **kwargs: _BoomClient(**kwargs),
    )
    with pytest.raises(ut.UnderstandingUnknownError):
        transport.submit(b"{}")
    with pytest.raises(ut.UnderstandingTransportError, match="已使用"):
        transport.submit(b"{}")

    oversize = ut.ControlledUnderstandingHTTPTransport(
        "synthetic-wsp11-key", client_factory=lambda **kwargs: _OversizeClient(**kwargs),
    )
    with pytest.raises(ut.UnderstandingUnknownError):
        oversize.submit(b"{}")

    probe = {}

    def capturing(**kwargs):
        probe.update(kwargs)
        return _BoomClient(**kwargs)

    with pytest.raises(ut.UnderstandingUnknownError):
        ut.ControlledUnderstandingHTTPTransport(
            "synthetic-wsp11-key", client_factory=capturing,
        ).submit(b"{}")
    timeout = probe["timeout"]
    assert probe["follow_redirects"] is False and probe["trust_env"] is False
    assert timeout.read == u.MAX_SECONDS and timeout.connect == 15
    with pytest.raises(ut.UnderstandingTransportError, match="请求大小无效"):
        ut.ControlledUnderstandingHTTPTransport("k").submit(None)


def test_credential_boundary_is_fixed_single_use_and_redacted():
    assert cred.ENV_NAME == "GENBOX_UA2_UNDERSTANDING_KEY"
    secret = "synthetic-wsp11-server-key"

    class Env:
        def get(self, name):
            return secret if name == cred.ENV_NAME else None

    loader = cred.ServerCredentialLoader(environ=Env())
    handle = loader.load()
    assert handle.origin == "env:" + cred.ENV_NAME
    assert secret not in repr(handle) and secret not in str(handle)
    assert handle.header_value() == secret
    with pytest.raises(cred.CredentialError, match="已使用"):
        loader.load()
    with pytest.raises(cred.CredentialError, match="固定"):
        cred.ServerCredentialLoader(env_name="OTHER_KEY")
    with pytest.raises(cred.CredentialUnavailable):
        cred.ServerCredentialLoader(
            environ=type("Empty", (), {"get": lambda self, name: None})(),
        ).load()


def test_video_input_price_is_unknown_and_text_price_is_not_reused():
    pricing = first_entry()["pricing"]
    assert pricing["status"] == "blocked_unknown_video_input_price"
    assert pricing["input_video_usd_per_1m"] is None
    assert pricing["input_text_usd_per_1m"] == 0.75
    assert pricing["output_usd_per_1m_including_thinking"] == 3.75
    assert pricing["effective_through"] == "2026-12-31"

    preflight = catalog_preflight(FIRST_PROVIDER, FIRST_MODEL, "understanding")
    assert preflight["allowed"] is False
    assert preflight["reason"] == "missing_or_unverified_evidence"
    assert preflight["automatic_fallback"] is False
    assert preflight["availability"] == "blocked"

    with pytest.raises(cg.CostGateError):
        cg.UnderstandingPriceCard(
            text_input_usd_per_1k="0.00075",
            video_input_usd_per_1k=None,
            text_output_usd_per_1k="0.00375",
            thinking_output_usd_per_1k="0.00375",
        ).rates()


def test_five_usd_cap_is_independent_and_account_evidence_is_required():
    assert cg.COST_CAP_USD == Decimal("5.00")
    assert cg.UnderstandingController().cost_cap_usd == Decimal("5.00")
    assert cg.UnderstandingController().journal is None

    with pytest.raises(cg.CostNotAuthorized):
        cg.UnderstandingController().arm(
            real_request_approved=True, estimated_cost_usd="1.00",
            cost_evidence=cg.UnderstandingCostEvidence(),
        )

    approval = cg.BoundedBillingRiskApproval(
        channel="understanding", application_estimate_cap_usd=Decimal("5.00"),
        user_approved=True, no_hard_stop_acknowledged=True, decision_revision=1,
    )
    with pytest.raises(cg.CostNotAuthorized):
        approval.validate(expected_channel="editing", expected_cap=cg.COST_CAP_USD)

    for cap in ("5.01", 10, 0, "-1"):
        with pytest.raises(cg.CostGateError):
            cg.UnderstandingController(cost_cap_usd=cap)

    card = cg.UnderstandingPriceCard(
        text_input_usd_per_1k=Decimal("0.001"),
        video_input_usd_per_1k=Decimal("0.002"),
        text_output_usd_per_1k=Decimal("0.004"),
        thinking_output_usd_per_1k=Decimal("0.004"),
    )
    evidence = cg.UnderstandingCostEvidence(
        price_card_verified=True, worst_case_verified=True,
        account_hard_stop_verified=True, price_card=card,
        worst_case_cost_usd=Decimal("0.50"), account_hard_stop_usd=Decimal("5.00"),
    )
    with pytest.raises(cg.CostNotAuthorized, match="低于"):
        cg.UnderstandingController().arm(
            real_request_approved=True, estimated_cost_usd="0.10", cost_evidence=evidence,
        )
    # An unverified numeric hard stop must not masquerade as account evidence.
    with pytest.raises(cg.CostNotAuthorized):
        cg.UnderstandingController().arm(
            real_request_approved=True, estimated_cost_usd="1.00",
            cost_evidence=cg.UnderstandingCostEvidence(
                price_card_verified=True, worst_case_verified=True,
                account_hard_stop_verified=False, price_card=card,
                worst_case_cost_usd=Decimal("0.50"), account_hard_stop_usd=Decimal("5.00"),
            ),
        )


@pytest.mark.parametrize("state", [
    "unknown", "expired", "submission_unknown", "failed", "truncated", "interrupted",
])
def test_first_understanding_decision_never_routes_non_success(state):
    decision = capability_decision(FIRST_PROVIDER, FIRST_MODEL, "understanding")
    routed = route_capability_result(
        decision, state=state, has_suggestion=True, decision_id=decision["decision_id"],
    )
    assert routed["success"] is False
    assert routed["disposition"] is None
    assert routed["automatic_accept"] is False
    assert routed["automatic_retry"] is False
    assert routed["automatic_model_switch"] is False
    assert routed["replaces_source"] is False
    assert routed["modifies_original_project"] is False


def test_first_understanding_decision_freezes_the_private_suggestion_lane():
    decision = capability_decision(FIRST_PROVIDER, FIRST_MODEL, "understanding")
    assert decision["availability"] == "blocked"
    assert decision["allowed"] is False
    assert decision["result_lane"] == "private_understanding_suggestion"
    assert decision["reuse_api"] == "analysis"

    success = route_capability_result(
        decision, state="completed", has_suggestion=True,
        decision_id=decision["decision_id"],
    )
    assert success["success"] is True
    assert success["disposition"] == "private"
    assert success["requires_explicit_review"] is True
    assert success["automatic_accept"] is False
    assert success["automatic_model_switch"] is False
    assert success["replaces_source"] is False

    stale = route_capability_result(
        decision, state="completed", has_suggestion=True,
        decision_id="sha256:" + "0" * 64,
    )
    assert stale["success"] is False and stale["reason"] == "stale_decision"


def test_catalog_keeps_every_candidate_blocked_without_a_live_registration(rig):
    assert all(
        entry["availability"] in {"blocked", "unverified"}
        for entry in capability_catalog()
    )
    assert all(
        entry["adapter_id"] == "offline_capability_catalog"
        for entry in capability_catalog()
    )
    assert capability_decision(FIRST_PROVIDER, FIRST_MODEL, "understanding")["allowed"] is False
    assert rig.workflow.controlled_analysis_root is None
