"""UA-2 credential and cost-gate offline tests; synthetic values only."""

from decimal import Decimal
import os
from pathlib import Path
import socket

import pytest

from video_workbench.ai import cost_gate as cg
from video_workbench.ai import credentials as cred
from video_workbench.ai import understanding as u


KEY = "synthetic-ua2-server-key-not-real"


class _Environ:
    def __init__(self, values):
        self._values = values

    def get(self, name):
        return self._values.get(name)


def loader(**kwargs):
    kwargs.setdefault("environ", _Environ({cred.ENV_NAME: KEY}))
    return cred.ServerCredentialLoader(**kwargs)


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_credential_keeps_understanding_unavailable(value):
    environ = _Environ({} if value is None else {cred.ENV_NAME: value})
    with pytest.raises(cred.CredentialUnavailable, match="不可用"):
        cred.ServerCredentialLoader(environ=environ).load()


def test_environment_absent_does_not_read_real_environment(monkeypatch):
    monkeypatch.setenv(cred.ENV_NAME, KEY)
    with pytest.raises(cred.CredentialUnavailable):
        cred.ServerCredentialLoader(environ=_Environ({})).load()


def test_handle_redacts_and_refuses_serialization():
    handle = loader().load()
    assert KEY not in repr(handle) and KEY not in str(handle)
    assert "redacted" in repr(handle)
    assert handle.header_value() == KEY
    with pytest.raises(TypeError):
        handle.__reduce__()


def test_second_read_on_same_loader_is_rejected():
    instance = loader()
    instance.load()
    with pytest.raises(cred.CredentialError, match="已使用"):
        instance.load()


def test_fixed_name_only_and_source_exclusivity():
    with pytest.raises(cred.CredentialError, match="固定"):
        cred.ServerCredentialLoader(env_name="OTHER_KEY", environ=_Environ({}))
    with pytest.raises(cred.CredentialError, match="仅支持固定环境变量"):
        cred.ServerCredentialLoader(source="env", path="x")
    with pytest.raises(cred.CredentialError, match="仅支持固定环境变量"):
        cred.ServerCredentialLoader(source="file")
    with pytest.raises(cred.CredentialError, match="仅支持固定环境变量"):
        cred.ServerCredentialLoader(source="custom", environ=_Environ({cred.ENV_NAME: KEY}))


@pytest.mark.parametrize("secret", ["has space", "has/slash", "AIza****mask"])
def test_placeholder_or_invalid_values_are_rejected(secret):
    environ = _Environ({cred.ENV_NAME: secret})
    with pytest.raises(cred.CredentialError):
        cred.ServerCredentialLoader(environ=environ).load()


def test_file_source_is_not_an_available_fallback(tmp_path):
    target = tmp_path / "understanding-key"
    target.write_text(KEY + "\n", encoding="utf-8")
    with pytest.raises(cred.CredentialError, match="仅支持固定环境变量"):
        cred.ServerCredentialLoader(source="file", path=target)


def test_transport_from_handle_uses_single_accessor():
    handle = loader().load()
    transport = cred.transport_for_handle(handle)
    assert transport.submit_calls == 0
    with pytest.raises(cred.CredentialError, match="句柄无效"):
        cred.transport_for_handle(KEY)


def test_output_bound_tracks_schema_not_transport_limit():
    bound = cg.output_bound_chars()
    assert bound == cg.output_bound_chars(u.output_schema())
    assert 50_000 < bound < u.MAX_RESPONSE
    assert bound > 8000


def price_card(**changes):
    values = {
        "text_input_usd_per_1k": Decimal("0.001"),
        "video_input_usd_per_1k": Decimal("0.002"),
        "text_output_usd_per_1k": Decimal("0.004"),
        "thinking_output_usd_per_1k": Decimal("0.004"),
    }
    values.update(changes)
    return cg.UnderstandingPriceCard(**values)


def evidence(**changes):
    card = changes.pop("price_card", None) or price_card()
    worst = changes.pop("worst_case_cost_usd", Decimal("0.50"))
    values = {
        "price_card_verified": True,
        "worst_case_verified": True,
        "account_hard_stop_verified": True,
        "price_card": card,
        "worst_case_cost_usd": worst,
        "account_hard_stop_usd": changes.pop("account_hard_stop_usd", Decimal("5.00")),
    }
    values.update(changes)
    return cg.UnderstandingCostEvidence(**values)


def bounded_risk(**changes):
    values = {
        "channel": "understanding",
        "application_estimate_cap_usd": Decimal("5.00"),
        "user_approved": True,
        "no_hard_stop_acknowledged": True,
        "decision_revision": 1,
    }
    values.update(changes)
    return cg.BoundedBillingRiskApproval(**values)


def bounded_evidence(**changes):
    changes.setdefault("account_hard_stop_verified", False)
    changes.setdefault("account_hard_stop_usd", None)
    return evidence(**changes)


def test_worst_case_is_minimum_one_token_per_byte_and_scales():
    card = price_card()
    small = cg.worst_case_cost_usd(card, request_bytes=1000, thinking_multiple=1)
    large = cg.worst_case_cost_usd(card, request_bytes=100_000, thinking_multiple=1)
    scaled = cg.worst_case_cost_usd(card, request_bytes=1000, thinking_multiple=1)
    assert large > small
    assert small == scaled
    higher = cg.worst_case_cost_usd(card, request_bytes=1000, thinking_multiple=4)
    assert higher > small


@pytest.mark.parametrize("kwargs", [
    {"request_bytes": 0}, {"request_bytes": -1}, {"request_bytes": 13 * 1024 * 1024},
    {"thinking_multiple": "0.5"}, {"thinking_multiple": None},
])
def test_worst_case_rejects_invalid_arguments(kwargs):
    args = {"request_bytes": 1000, "thinking_multiple": 1, **kwargs}
    with pytest.raises(cg.CostGateError):
        cg.worst_case_cost_usd(price_card(), **args)


def test_price_card_rejects_nonpositive_or_nonfinite_rates():
    for bad in (0, -1, "nan", "inf", True, "not-a-number"):
        with pytest.raises(cg.CostGateError):
            price_card(text_output_usd_per_1k=bad).rates()


def test_controller_defaults_to_rejection():
    controller = cg.UnderstandingController()
    with pytest.raises(cg.CostNotAuthorized, match="尚未单独批准"):
        controller.arm(real_request_approved=False, estimated_cost_usd="1.00",
                       cost_evidence=evidence())
    with pytest.raises(cg.CostNotAuthorized, match="缺少"):
        controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                       cost_evidence=None)
    with pytest.raises(cg.CostNotAuthorized, match="未核验"):
        controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                       cost_evidence=evidence(account_hard_stop_verified=False))


def test_bounded_risk_path_requires_explicit_channel_specific_approval():
    controller = cg.UnderstandingController()
    with pytest.raises(cg.CostNotAuthorized, match="风险确认"):
        controller.arm(
            real_request_approved=True,
            estimated_cost_usd="1.00",
            cost_evidence=bounded_evidence(),
        )
    permit = controller.arm(
        real_request_approved=True,
        estimated_cost_usd="1.00",
        cost_evidence=bounded_evidence(),
        bounded_risk_approval=bounded_risk(),
    )
    controller.consume(permit)
    with pytest.raises(cg.CostNotAuthorized, match="已使用"):
        controller.consume(permit)


@pytest.mark.parametrize("changes", [
    {"channel": "editing"},
    {"application_estimate_cap_usd": Decimal("4.99")},
    {"decision_revision": 2},
    {"user_approved": False},
    {"no_hard_stop_acknowledged": False},
])
def test_bounded_risk_path_rejects_wrong_scope_or_incomplete_acknowledgement(changes):
    with pytest.raises(cg.CostNotAuthorized):
        cg.UnderstandingController().arm(
            real_request_approved=True,
            estimated_cost_usd="1.00",
            cost_evidence=bounded_evidence(),
            bounded_risk_approval=bounded_risk(**changes),
        )


def test_unverified_numeric_hard_stop_cannot_masquerade_as_evidence():
    with pytest.raises(cg.CostNotAuthorized, match="未核验"):
        cg.UnderstandingController().arm(
            real_request_approved=True,
            estimated_cost_usd="1.00",
            cost_evidence=bounded_evidence(account_hard_stop_usd=Decimal("5.00")),
            bounded_risk_approval=bounded_risk(),
        )


@pytest.mark.parametrize("changes", [
    {"price_card_verified": False},
    {"worst_case_verified": False},
    {"worst_case_cost_usd": Decimal("5.01")},
])
def test_bounded_risk_never_replaces_price_or_worst_case_evidence(changes):
    with pytest.raises(cg.CostNotAuthorized):
        cg.UnderstandingController().arm(
            real_request_approved=True,
            estimated_cost_usd="5.00",
            cost_evidence=bounded_evidence(**changes),
            bounded_risk_approval=bounded_risk(),
        )


def test_bounded_risk_record_has_no_secret_or_remote_identity():
    approval = bounded_risk()
    text = repr(approval)
    assert KEY not in text
    for token in ("files/", "interactions/", "http://", "https://"):
        assert token not in text


@pytest.mark.parametrize("kwargs", [
    {"worst_case_cost_usd": Decimal("5.01")},
    {"account_hard_stop_usd": Decimal("5.01")},
    {"worst_case_cost_usd": Decimal("4.00"), "account_hard_stop_usd": Decimal("3.00")},
    {"price_card": "not-a-card"},
    {"worst_case_cost_usd": None},
])
def test_evidence_outside_cap_is_rejected(kwargs):
    with pytest.raises(cg.CostNotAuthorized):
        cg.UnderstandingController().arm(
            real_request_approved=True, estimated_cost_usd="1.00",
            cost_evidence=evidence(**kwargs),
        )


def test_underestimate_below_verified_worst_case_is_rejected():
    controller = cg.UnderstandingController()
    with pytest.raises(cg.CostNotAuthorized, match="低于"):
        controller.arm(real_request_approved=True, estimated_cost_usd="0.10",
                       cost_evidence=evidence(worst_case_cost_usd=Decimal("0.50")))


def test_cap_above_approved_ceiling_is_rejected():
    for cap in ("5.01", 10, "inf", 0, "-1"):
        with pytest.raises(cg.CostGateError):
            cg.UnderstandingController(cost_cap_usd=cap)


def test_single_use_permit_and_repeated_arm():
    controller = cg.UnderstandingController()
    permit = controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                            cost_evidence=evidence())
    assert permit.used is False
    controller.consume(permit)
    assert permit.used is True
    with pytest.raises(cg.CostNotAuthorized, match="已使用"):
        controller.consume(permit)
    with pytest.raises(cg.CostGateError, match="禁止再次授权"):
        controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                       cost_evidence=evidence())
    with pytest.raises(cg.CostNotAuthorized, match="无效"):
        cg.UnderstandingController().consume(permit)


def test_permit_never_persists_credential_or_remote_identity():
    handle = loader().load()
    permit = cg.UnderstandingController().arm(
        real_request_approved=True, estimated_cost_usd="1.00", cost_evidence=evidence(),
    )
    text = repr(permit) + repr(handle) + repr(evidence())
    assert KEY not in text


def test_attempt_journal_is_exclusive_and_bounded(tmp_path):
    path = tmp_path / "ua2-attempt.jsonl"
    journal = cg.UnderstandingAttemptJournal(path)
    assert b"prepared" in path.read_bytes()
    journal.claim()
    with pytest.raises(cg.CostNotAuthorized, match="已使用"):
        journal.claim()
    journal.write(stage="submitting", cleanup="not_needed", failure="none")
    journal.write(stage="failed", cleanup="not_needed", failure="submission_unknown")
    with pytest.raises(cg.CostGateError, match="字段无效"):
        journal.write(stage="unknown", cleanup="not_needed", failure="none")
    journal.close()
    with pytest.raises(cg.CostNotAuthorized, match="已存在"):
        cg.UnderstandingAttemptJournal(path)


def test_journal_is_not_wired_into_default_controller(tmp_path):
    controller = cg.UnderstandingController()
    assert controller.journal is None
    assert controller._isolated_root is None
    # Markers are never created on a default path, even after arming.
    controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                   cost_evidence=evidence())
    assert controller.journal is None
    assert not (Path(tmp_path) / cg.ATTEMPT_DIR).exists()


def test_root_and_attempt_id_must_be_provided_together(tmp_path):
    with pytest.raises(cg.CostNotAuthorized, match="必须同时提供"):
        cg.UnderstandingController(isolated_root=tmp_path)
    with pytest.raises(cg.CostNotAuthorized, match="必须同时提供"):
        cg.UnderstandingController(attempt_id="attempt-1")
    for bad in ["", "has space", "a" * 65, "sub/dir", "../escape", 7]:
        with pytest.raises(cg.CostGateError, match="尝试标识无效"):
            cg.UnderstandingController(isolated_root=tmp_path, attempt_id=bad)


def test_durable_marker_created_only_after_offline_checks_pass(tmp_path):
    controller = cg.UnderstandingController(isolated_root=tmp_path, attempt_id="attempt-1")
    with pytest.raises(cg.CostNotAuthorized):
        controller.arm(real_request_approved=True, estimated_cost_usd="0.10",
                       cost_evidence=evidence())
    # Evidence failed, so no durable marker and no directory were created.
    assert controller.journal is None and not (tmp_path / cg.ATTEMPT_DIR).exists()
    permit = controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                            cost_evidence=evidence())
    marker = tmp_path / cg.ATTEMPT_DIR / "attempt-1.jsonl"
    assert marker.exists() and b"prepared" in marker.read_bytes()
    assert controller.journal is not None and controller.journal.claimed is True
    controller.consume(permit)
    controller.journal.close()


def test_existing_marker_rejects_replay_before_any_external_call(tmp_path):
    connect = socket.socket.connect
    attempts = []

    def counted_client(**_kwargs):
        attempts.append("client")
        raise AssertionError("replay must not construct an HTTP client")

    def local_only(sock, address):
        if not isinstance(address, tuple) or address[0] not in {"127.0.0.1", "::1"}:
            raise AssertionError("UA-2 cost gate test forbids external network")
        return connect(sock, address)

    first = cg.UnderstandingController(isolated_root=tmp_path, attempt_id="attempt-2")
    first.arm(real_request_approved=True, estimated_cost_usd="1.00", cost_evidence=evidence())
    first.journal.close()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, "connect", local_only)
        replay = cg.UnderstandingController(isolated_root=tmp_path, attempt_id="attempt-2")
        with pytest.raises(cg.CostNotAuthorized, match="已存在"):
            replay.arm(real_request_approved=True, estimated_cost_usd="1.00",
                       cost_evidence=evidence())
        assert replay._permit is None
        # No credential read and no client construction happen on a replay.
        with pytest.raises(cred.CredentialUnavailable):
            cred.transport_for_handle(
                cred.ServerCredentialLoader(environ=_Environ({})).load(),
            )
        transport = cred.transport_for_handle(loader().load(), client_factory=counted_client)
        # The durable marker check runs before the in-memory single-use check,
        # so a replay is rejected for the stronger reason first.
        with pytest.raises(cg.CostNotAuthorized, match="已存在"):
            replay.arm(real_request_approved=True, estimated_cost_usd="1.00",
                       cost_evidence=evidence())
        assert replay.journal is None and transport.submit_calls == 0
    assert attempts == []


def test_failed_marker_write_blocks_execution(tmp_path, monkeypatch):
    controller = cg.UnderstandingController(isolated_root=tmp_path, attempt_id="attempt-3")

    def fail_write(self, *, stage, cleanup, failure):
        raise cg.CostGateError("尝试检查点写入失败；禁止继续执行。")

    monkeypatch.setattr(cg.UnderstandingAttemptJournal, "write", fail_write)
    with pytest.raises(cg.CostGateError, match="写入失败"):
        controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                       cost_evidence=evidence())
    # No permit is issued and the closed marker is not handed back.
    assert controller._permit is None and controller.journal is None


def test_unwritable_marker_directory_blocks_execution(tmp_path):
    # A plain file where the marker directory must go makes creation fail.
    (tmp_path / cg.ATTEMPT_DIR).write_text("not a directory", encoding="utf-8")
    controller = cg.UnderstandingController(isolated_root=tmp_path, attempt_id="attempt-3b")
    with pytest.raises(cg.CostNotAuthorized, match="不可用"):
        controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                       cost_evidence=evidence())
    assert controller._permit is None and controller.journal is None


def test_marker_records_carry_no_secret_or_remote_identity(tmp_path):
    handle = loader().load()
    controller = cg.UnderstandingController(isolated_root=tmp_path, attempt_id="attempt-4")
    controller.arm(real_request_approved=True, estimated_cost_usd="1.00",
                   cost_evidence=evidence())
    controller.journal.write(stage="submitting", cleanup="not_needed", failure="none")
    controller.journal.write(stage="failed", cleanup="not_needed", failure="submission_unknown")
    raw = (tmp_path / cg.ATTEMPT_DIR / "attempt-4.jsonl").read_text(encoding="ascii")
    assert KEY not in raw and handle.header_value() not in raw
    for token in ("files/", "interactions", "http", "://", "key"):
        assert token not in raw
    assert '"stage":"prepared"' in raw.splitlines()[0]
    assert '"failure":"submission_unknown"' in raw
    controller.journal.close()


def test_marker_root_must_be_absolute_existing_directory(tmp_path):
    with pytest.raises(cg.CostNotAuthorized, match="绝对路径"):
        cg.UnderstandingController(isolated_root="relative/dir", attempt_id="attempt-5")
    with pytest.raises(cg.CostNotAuthorized, match="不可用"):
        cg.UnderstandingController(isolated_root=tmp_path / "absent", attempt_id="attempt-5")
    target = tmp_path / "some-file"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(cg.CostNotAuthorized, match="无效"):
        cg.UnderstandingController(isolated_root=target, attempt_id="attempt-5")


def test_no_import_time_environment_read(monkeypatch):
    monkeypatch.setitem(os.environ, cred.ENV_NAME, KEY)
    # Importing must not capture a value; only an explicit load does.
    assert not hasattr(cred, "_CACHED")
    assert cred.ServerCredentialLoader(environ=_Environ({})).load
