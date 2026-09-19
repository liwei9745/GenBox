"""Immutable internal values for the approved W3-1 fixture foundation."""

from dataclasses import dataclass, fields
from types import MappingProxyType
from collections.abc import Mapping


def freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(freeze(item) for item in value)
    return value


class Value:
    def __post_init__(self):
        for field in fields(self):
            object.__setattr__(self, field.name, freeze(getattr(self, field.name)))

    def as_dict(self):
        def plain(value):
            if isinstance(value, Value):
                return {field.name: plain(getattr(value, field.name)) for field in fields(value)}
            if isinstance(value, Mapping):
                return {key: plain(item) for key, item in value.items()}
            if isinstance(value, tuple):
                return [plain(item) for item in value]
            return value
        return plain(self)


class AIContractError(ValueError):
    _CODES = {
        "invalid_input": "invalid_request", "unavailable": "unsupported_capability",
        "stale_profile": "conflict", "unresolved_intent": "invalid_request",
    }

    def __init__(self, category="invalid_input", field="profile"):
        self.category = category
        self.field = field
        self.public_code = self._CODES[category]
        super().__init__(f"{category}: {field}")


@dataclass(frozen=True, repr=False)
class InputRule(Value):
    role: str
    kinds: tuple[str, ...]
    mime_types: tuple[str, ...]
    min_count: int
    max_count: int
    max_bytes_each: int
    min_duration_us: int | None
    max_duration_us: int | None
    max_width: int
    max_height: int


@dataclass(frozen=True, repr=False)
class OutputRule(Value):
    kinds: tuple[str, ...]
    mime_types: tuple[str, ...]
    duration_behavior: str
    audio_behavior: str
    canvas_behavior: str


@dataclass(frozen=True, repr=False)
class ParameterRule(Value):
    key: str
    label: str
    value_type: str
    unit: str | None
    required: bool
    editable: bool
    allowed_values: tuple[str, ...] | None
    minimum: int | float | None
    maximum: int | float | None
    step: int | float | None
    default_mode: str
    default_value: str | bool | int | float | None
    evidence_ref: str


@dataclass(frozen=True, repr=False)
class TransportRule(Value):
    submission_mode: str
    idempotency: str
    cancellation: str
    reconciliation: str


@dataclass(frozen=True, repr=False)
class DisclosureRule(Value):
    revision: int
    retention: str
    retention_summary: str
    cleanup: str
    pricing: str
    pricing_summary: str


@dataclass(frozen=True, repr=False)
class EvidenceRecord(Value):
    level: str
    reviewed_at: str
    source_refs: tuple[str, ...]
    verified_scope: str


@dataclass(frozen=True, repr=False)
class CapabilityProfile(Value):
    contract_version: int
    profile_id: str
    adapter_id: str
    provider_id: str
    model_id: str
    endpoint_revision: int
    operation: str
    capability_revision: int
    readiness: str
    unavailable_reason: str | None
    input_rules: tuple[InputRule, ...]
    output_rule: OutputRule
    parameters: tuple[ParameterRule, ...]
    constraint_ids: tuple[str, ...]
    transport: TransportRule
    disclosure: DisclosureRule
    evidence: EvidenceRecord


@dataclass(frozen=True, repr=False)
class NormalizedParameters(Value):
    values: Mapping
    provider_omissions: tuple[str, ...]


@dataclass(frozen=True, repr=False)
class Change(Value):
    target: str
    property: str
    instruction: str


@dataclass(frozen=True, repr=False)
class Preserve(Value):
    target: str
    property: str


@dataclass(frozen=True, repr=False)
class SourceFact(Value):
    asset_id: str
    digest: str
    kind: str
    mime_type: str
    byte_length: int
    width: int
    height: int
    duration_us: int | None
    ready: bool
    owner_matches: bool


@dataclass(frozen=True, repr=False)
class SourceInterval(Value):
    asset_id: str
    digest: str
    source_in_us: int
    source_out_us: int


@dataclass(frozen=True, repr=False)
class Reference(Value):
    asset_id: str
    digest: str
    role: str


@dataclass(frozen=True, repr=False)
class ClipFact(Value):
    clip_id: str
    asset_id: str
    source_in_us: int
    source_out_us: int


@dataclass(frozen=True, repr=False)
class ValidationContext(Value):
    project_id: str
    project_revision: int
    clip: ClipFact
    current_profile: CapabilityProfile
    assets: tuple[SourceFact, ...]


@dataclass(frozen=True, repr=False)
class PresetFields(Value):
    preset_id: str
    user_instruction: str
    target_description: str
    target_origin: str
    changes: tuple[Change, ...]
    preserve: tuple[Preserve, ...]
    unresolved: tuple[str, ...]


@dataclass(frozen=True, repr=False)
class EditIntent(Value):
    contract_version: int
    intent_id: str
    revision: int
    project_id: str
    expected_project_revision: int
    clip_id: str
    source: SourceInterval
    references: tuple[Reference, ...]
    preset_id: str
    user_instruction: str
    target_description: str
    target_origin: str
    changes: tuple[Change, ...]
    preserve: tuple[Preserve, ...]
    unresolved: tuple[str, ...]
    profile_id: str
    capability_revision: int
    parameter_values: Mapping
    audio_policy: str


@dataclass(frozen=True, repr=False)
class ReviewedInstruction(Value):
    user_instruction: str
    target_description: str
    changes: tuple[Change, ...]
    preserve: tuple[Preserve, ...]
    final_instruction: str
    profile_id: str
    capability_revision: int
