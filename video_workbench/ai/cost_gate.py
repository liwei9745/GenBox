"""UA-2 understanding cost-evidence gate; admission, not billing enforcement.

Design reference: ``docs/VIDEO-WORKBENCH-UA2-CREDENTIAL-AND-COST-GATE-PROPOSAL.md``
sections 2 and 3.  Nothing here contacts a billing API, reads a credential or
is wired into a default registry.  The ``verified`` fields are external
declaration slots: setting them true does not verify anything, and this module
cannot guarantee a provider invoice or a hard dollar ceiling.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import threading
import time


COST_CAP_USD = Decimal("5.00")
MAX_REQUEST_BYTES = 12 * 1024 * 1024
# Structural allowance for JSON keys, quotes, separators and nesting when
# converting field maxima into a character bound.
STRUCTURAL_ALLOWANCE_CHARS = 4096
ATTEMPT_DIR = "ua2-understanding-attempts"
_ATTEMPT_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def attempt_root(root: object) -> Path:
    """Resolve and validate the explicit isolated root for attempt markers."""
    if not isinstance(root, (str, os.PathLike)):
        raise CostNotAuthorized("缺少隔离数据根；禁止启用持久尝试标记。")
    base = Path(root)
    if not base.is_absolute():
        raise CostNotAuthorized("隔离数据根必须是绝对路径。")
    try:
        resolved_root = base.resolve(strict=True)
    except OSError:
        raise CostNotAuthorized("隔离数据根不可用。") from None
    if not resolved_root.is_dir():
        raise CostNotAuthorized("隔离数据根无效。")
    return resolved_root


def open_attempt(root: object, attempt_id: object) -> "UnderstandingAttemptJournal":
    """Create one durable marker inside the validated isolated root.

    Confinement is by construction: the marker directory is derived inside the
    resolved root and the attempt id is a validated token, so no caller-supplied
    path or traversal can escape.  Callers must run all offline preflight first;
    creating the marker is itself the durable claim that the attempt has begun.
    Never called from a default or UI path.
    """
    if not isinstance(attempt_id, str) or not _ATTEMPT_ID.fullmatch(attempt_id):
        raise CostGateError("尝试标识无效。")
    resolved_root = attempt_root(root)
    directory = resolved_root / ATTEMPT_DIR
    try:
        directory.mkdir(mode=0o700, exist_ok=True)
        info = os.stat(directory, follow_symlinks=False)
    except OSError:
        raise CostNotAuthorized("尝试标记目录不可用。") from None
    if not stat.S_ISDIR(info.st_mode) or (
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
    ):
        raise CostNotAuthorized("尝试标记目录类型不允许。")
    try:
        (directory / f"{attempt_id}.jsonl").resolve(strict=False).relative_to(resolved_root)
    except (OSError, ValueError):
        raise CostNotAuthorized("尝试标记必须位于隔离数据根内。") from None
    journal = UnderstandingAttemptJournal(directory / f"{attempt_id}.jsonl")
    journal.claim()
    return journal


class CostGateError(RuntimeError):
    """Bounded public error; never contains a credential or provider text."""


class CostNotAuthorized(CostGateError):
    """Cost evidence is missing, unverified or inconsistent with the cap."""


@dataclass(frozen=True)
class BoundedBillingRiskApproval:
    """Explicit acceptance of bounded billing risk, never a billing guarantee.

    This value is channel-specific and contains no credential, provider handle,
    request identity or remote resource.  It only records that the user accepts
    the absence of a technically enforced account-side hard stop while the
    application estimate remains capped at the independently approved 5 USD.
    """

    channel: str
    application_estimate_cap_usd: object
    user_approved: bool = False
    no_hard_stop_acknowledged: bool = False
    decision_revision: int = 1

    def validate(self, *, expected_channel: str, expected_cap: Decimal) -> None:
        if self.channel != expected_channel:
            raise CostNotAuthorized("有限计费风险确认不适用于本调用通道。")
        if type(self.decision_revision) is not int or self.decision_revision != 1:
            raise CostNotAuthorized("有限计费风险确认版本无效。")
        if self.user_approved is not True or self.no_hard_stop_acknowledged is not True:
            raise CostNotAuthorized("尚未明确接受缺少账户硬停止的有限计费风险。")
        try:
            approved_cap = _decimal(
                self.application_estimate_cap_usd,
                field="application_estimate_cap_usd",
            )
        except CostGateError as error:
            raise CostNotAuthorized(str(error)) from None
        if approved_cap != expected_cap:
            raise CostNotAuthorized("有限计费风险确认必须精确绑定独立的 5 USD 应用估算上限。")


def _decimal(value: object, *, field: str) -> Decimal:
    if isinstance(value, bool):
        raise CostGateError(f"{field} 无效。")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise CostGateError(f"{field} 无效。") from None
    if not parsed.is_finite() or parsed <= 0:
        raise CostGateError(f"{field} 无效。")
    return parsed


def output_bound_chars(schema: object = None) -> int:
    """Derive a conservative character bound from the understanding output schema.

    Sums ``maxLength`` for strings and ``maxItems x item bound`` for arrays,
    then adds a fixed structural allowance.  Deriving rather than hardcoding
    keeps the bound in step with ``understanding.output_schema()``.
    """
    if schema is None:
        from .understanding import output_schema

        schema = output_schema()

    def bound(node: object) -> int:
        if not isinstance(node, dict):
            return 0
        if isinstance(node.get("enum"), list):
            return max((len(str(item)) for item in node["enum"]), default=0)
        kind = node.get("type")
        if kind == "string":
            return int(node.get("maxLength", 0) or 0)
        if kind == "array":
            return int(node.get("maxItems", 0) or 0) * bound(node.get("items"))
        if kind == "object":
            properties = node.get("properties")
            if not isinstance(properties, dict):
                return 0
            return sum(bound(value) for value in properties.values())
        return 0

    return bound(schema) + STRUCTURAL_ALLOWANCE_CHARS


@dataclass(frozen=True)
class UnderstandingPriceCard:
    """Caller-declared rates.  Not an official price lookup and not verified here."""

    text_input_usd_per_1k: object
    video_input_usd_per_1k: object
    text_output_usd_per_1k: object
    thinking_output_usd_per_1k: object

    def rates(self) -> dict[str, Decimal]:
        return {
            "text_input_usd_per_1k": _decimal(self.text_input_usd_per_1k, field="text_input_usd_per_1k"),
            "video_input_usd_per_1k": _decimal(self.video_input_usd_per_1k, field="video_input_usd_per_1k"),
            "text_output_usd_per_1k": _decimal(self.text_output_usd_per_1k, field="text_output_usd_per_1k"),
            "thinking_output_usd_per_1k": _decimal(self.thinking_output_usd_per_1k, field="thinking_output_usd_per_1k"),
        }


def worst_case_cost_usd(
    price_card: UnderstandingPriceCard,
    *,
    request_bytes: int,
    thinking_multiple: object,
) -> Decimal:
    """Conservative worst case for one synchronous understanding request.

    Token inputs are deliberately over-estimated: one token per request byte
    is a safe upper bound relative to real tokenization, so the result cannot
    understate input cost.  Output uses the schema-derived character bound.
    ``thinking_multiple`` must be >= 1 and scales the output bound to cover
    billed thinking tokens whose responses this code rejects.  Rejected or
    timed-out responses may still have been billed; this function bounds cost,
    not success.
    """
    if type(price_card) is not UnderstandingPriceCard:
        raise CostGateError("价格卡无效。")
    if type(request_bytes) is not int or request_bytes <= 0 or request_bytes > MAX_REQUEST_BYTES:
        raise CostGateError("请求字节数无效。")
    multiple = _decimal(thinking_multiple, field="thinking_multiple")
    if multiple < 1:
        raise CostGateError("思考 token 余量系数不得小于 1。")
    rates = price_card.rates()
    chars = output_bound_chars()
    output_tokens = Decimal(chars)
    input_tokens = Decimal(request_bytes)
    thousand = Decimal(1000)
    text_cost = input_tokens / thousand * rates["text_input_usd_per_1k"]
    video_cost = input_tokens / thousand * rates["video_input_usd_per_1k"]
    output_cost = output_tokens / thousand * rates["text_output_usd_per_1k"]
    thinking_cost = output_tokens * multiple / thousand * rates["thinking_output_usd_per_1k"]
    return text_cost + video_cost + output_cost + thinking_cost


@dataclass(frozen=True)
class UnderstandingCostEvidence:
    """External cost evidence.  An admission record, not a billing guarantee.

    All three declarations default to rejection.  ``verified`` means an
    external verification declaration, not a provider billing query.
    """

    price_card_verified: bool = False
    worst_case_verified: bool = False
    account_hard_stop_verified: bool = False
    price_card: UnderstandingPriceCard | None = None
    worst_case_cost_usd: object = None
    account_hard_stop_usd: object = None

    def validate(
        self,
        cap: Decimal,
        *,
        bounded_risk_approval: BoundedBillingRiskApproval | None = None,
    ) -> None:
        if (
            type(self.price_card_verified) is not bool
            or type(self.worst_case_verified) is not bool
            or type(self.account_hard_stop_verified) is not bool
            or not self.price_card_verified
            or not self.worst_case_verified
        ):
            raise CostNotAuthorized("费用证据未核验；禁止发放真实调用许可。")
        if type(self.price_card) is not UnderstandingPriceCard:
            raise CostNotAuthorized("缺少适用价格卡；禁止发放许可。")
        try:
            worst = _decimal(self.worst_case_cost_usd, field="worst_case_cost_usd")
            self.price_card.rates()
        except CostGateError as error:
            # Malformed evidence is an admission failure on this path, so the
            # caller sees one bounded "not authorized" surface.
            raise CostNotAuthorized(str(error)) from None
        if worst > cap:
            raise CostNotAuthorized("最坏费用超过本次费用上限。")
        if self.account_hard_stop_verified:
            try:
                hard_stop = _decimal(self.account_hard_stop_usd, field="account_hard_stop_usd")
            except CostGateError as error:
                raise CostNotAuthorized(str(error)) from None
            if worst > hard_stop or hard_stop > cap:
                raise CostNotAuthorized("最坏费用或账户硬停止超过本次费用上限。")
            return
        if self.account_hard_stop_usd is not None:
            raise CostNotAuthorized("未核验的账户硬停止数值不能作为费用证据。")
        if type(bounded_risk_approval) is not BoundedBillingRiskApproval:
            raise CostNotAuthorized("缺少账户硬停止或已批准的有限计费风险确认。")
        bounded_risk_approval.validate(
            expected_channel="understanding",
            expected_cap=COST_CAP_USD,
        )


@dataclass(frozen=True)
class UnderstandingExecutionPermit:
    """In-memory single-use permit.  Never serialized or persisted."""

    nonce: str
    estimated_cost_usd: str
    used: bool = False


class UnderstandingAttemptJournal:
    """Exclusive, opt-in durable marker for one authorized attempt.

    Constructing this claims a new path; an existing path is never resumed.
    It must be created explicitly with a caller-chosen path and is not part of
    any default configuration.  Remote identities are memory-only.
    """

    _STAGES = {"prepared", "submitting", "received", "failed", "cleanup"}
    _FAILURES = {"none", "submission_unknown", "receive_failed", "cleanup_failed"}
    _CLEANUP = {"not_needed", "cleanup_pending", "cleaned"}

    def __init__(self, path: object):
        self._path = Path(path)
        try:
            self._fd = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except OSError:
            raise CostNotAuthorized("单次理解尝试检查点已存在或不可写；禁止重放。") from None
        self._lock = threading.Lock()
        self._claimed = False
        try:
            self.write(stage="prepared", cleanup="not_needed", failure="none")
        except Exception:
            self.close()
            raise

    def claim(self) -> None:
        with self._lock:
            if self._claimed or self._fd is None:
                raise CostNotAuthorized("单次理解尝试检查点已使用；禁止重放。")
            self._claimed = True

    @property
    def claimed(self) -> bool:
        with self._lock:
            return self._claimed

    def write(self, *, stage: str, cleanup: str, failure: str) -> None:
        if stage not in self._STAGES or cleanup not in self._CLEANUP or failure not in self._FAILURES:
            raise CostGateError("尝试状态字段无效。")
        record = json.dumps(
            {"stage": stage, "cleanup": cleanup, "failure": failure},
            separators=(",", ":"),
        ).encode("ascii") + b"\n"
        with self._lock:
            try:
                if self._fd is None:
                    raise OSError()
                if os.write(self._fd, record) != len(record):
                    raise OSError()
                os.fsync(self._fd)
            except OSError:
                raise CostGateError("尝试检查点写入失败；禁止继续执行。") from None

    def close(self) -> None:
        with self._lock:
            if self._fd is not None:
                os.close(self._fd)
                self._fd = None


class UnderstandingController:
    """Single-use permit gate; defaults to rejection.

    When ``isolated_root`` and ``attempt_id`` are supplied, ``arm()`` first
    completes every offline check and then creates one exclusive durable marker
    before issuing the permit.  An existing marker rejects the attempt before
    any external call, which is the replay boundary for controlled attempts.
    Neither argument has a default value: a caller must opt in explicitly and
    no ordinary UI or default configuration path constructs this way.
    """

    def __init__(
        self,
        *,
        cost_cap_usd: object = COST_CAP_USD,
        isolated_root: object = None,
        attempt_id: object = None,
    ):
        cap = _decimal(cost_cap_usd, field="cost_cap_usd")
        if cap > COST_CAP_USD:
            raise CostNotAuthorized("费用上限不得超过已批准的 5 USD。")
        if (isolated_root is None) != (attempt_id is None):
            raise CostNotAuthorized("持久尝试标记与隔离数据根必须同时提供。")
        if attempt_id is not None and (
            not isinstance(attempt_id, str) or not _ATTEMPT_ID.fullmatch(attempt_id)
        ):
            raise CostGateError("尝试标识无效。")
        self._isolated_root = None if isolated_root is None else attempt_root(isolated_root)
        self._attempt_id = attempt_id
        self.cost_cap_usd = cap
        self.journal: UnderstandingAttemptJournal | None = None
        self._permit: UnderstandingExecutionPermit | None = None
        self._lock = threading.Lock()

    def arm(
        self,
        *,
        real_request_approved: bool,
        estimated_cost_usd: object,
        cost_evidence: UnderstandingCostEvidence | None = None,
        bounded_risk_approval: BoundedBillingRiskApproval | None = None,
    ) -> UnderstandingExecutionPermit:
        if real_request_approved is not True:
            raise CostNotAuthorized("尚未单独批准发送真实请求。")
        estimate = _decimal(estimated_cost_usd, field="estimated_cost_usd")
        if estimate > self.cost_cap_usd:
            raise CostNotAuthorized("预计费用超过本次费用上限。")
        if type(cost_evidence) is not UnderstandingCostEvidence:
            raise CostNotAuthorized("缺少价格卡、最坏费用和账户硬停止证据；禁止发放许可。")
        cost_evidence.validate(
            self.cost_cap_usd,
            bounded_risk_approval=bounded_risk_approval,
        )
        worst = _decimal(cost_evidence.worst_case_cost_usd, field="worst_case_cost_usd")
        if estimate < worst:
            raise CostNotAuthorized("调用方估价低于已核验的最坏费用；禁止发放许可。")
        with self._lock:
            if self._permit is not None:
                raise CostGateError("单次许可已创建；禁止再次授权。")
            if self._isolated_root is not None:
                # Durable claim before any factory, client or socket can exist.
                self.journal = open_attempt(self._isolated_root, self._attempt_id)
            nonce = hashlib.sha256(f"{time.time_ns()}".encode()).hexdigest()[:24]
            self._permit = UnderstandingExecutionPermit(nonce, format(estimate, "f"))
            return self._permit

    def consume(self, permit: UnderstandingExecutionPermit) -> None:
        with self._lock:
            if self._permit is None or permit is not self._permit or permit.used:
                raise CostNotAuthorized("单次许可无效或已使用。")
            object.__setattr__(permit, "used", True)
