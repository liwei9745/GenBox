# WB-3 W3-1 Provider-Neutral AI Foundation

Date: 2026-09-19. Revision: 0.1. Status: USER-CONFIRMED for W3-1 only.
Prerequisite: [WB-2 local acceptance](VIDEO-WORKBENCH-WB2-ACCEPTANCE.md).
Parent decisions: [cross-phase review](VIDEO-WORKBENCH-CROSS-PHASE-REVIEW.md),
[provider policy](VIDEO-WORKBENCH-PROVIDERS.md) and
[AI direction](VIDEO-WORKBENCH-AI.md).

## Decision Approved

On 2026-09-19 the user explicitly stated "批准 W3-1 契约方案".
This authorizes only the bounded W3-1 implementation and local verification
below; W3-2 and later new contracts remain separate approval gates.

Approved bounded first implementation packet: pure local, typed capability
and instruction validation, six editable preset families and two fake adapter
contract fixtures. No public AI routes, project schema, persistent AI store,
credentials, uploads, provider calls or new dependencies in W3-1.

This is the foundation of the full AI editing workflow, not a substitute for
it and not whole WB-3 acceptance. The exact durable draft/consent/job/candidate
protocol is a following reviewed decision before W3-2 implementation.
Approval here cannot authorize those later fields by implication.

## Product Flow And Research Mapping

The complete target remains:

```text
existing library/external media -> chosen source interval
  -> editable user instruction + semantic preset
  -> optional separately consented understanding
  -> reviewed target description + modify/preserve constraints
  -> operation/model-specific parameter preflight
  -> explicit edit upload/cost/retention confirmation
  -> one submission -> validated local candidate
  -> source/candidate comparison -> explicit revision-safe acceptance
  -> existing local export/library delivery
```

WB-2 owns auxiliary timeline/export; it does not replace this primary flow.
The pinned paper/repository mapping in
[the knowledge base](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md) supplies taxonomy,
reviewed target-description and motion/continuity evaluation ideas, not a
cloud API, permission to copy code, guaranteed edit quality or provider specs.
This packet makes no newly verified external model claim.

W3-1 represents `local_add`, `local_remove`, `local_replace`,
`attribute_change`, `global_change`, `complex_edit` and `free_edit`.
Templates are original GenBox wording; no research/demo prompts are copied.
Preserve/modify fields express intent, not guaranteed identity/region locks.
Fast motion, occlusion and dynamic clothing are evaluation tags, never a
fabricated model switch.

## A. Internal Typed Contracts

Proposed module boundary: `video_workbench/ai/`. Existing strict project and
AssetView DTOs remain untouched. Types below are internal immutable value
objects; validators reject unknown fields, bool-as-int, nonfinite numbers,
unsafe IDs, invalid Unicode/control data and over-bound collections.
Tests must prove defensive copies of nested collections.

### A1. CapabilityProfile

Exact semantic fields:

```text
contract_version: 1
profile_id: local opaque ID
adapter_id: registered local ID
provider_id: existing local provider identity
model_id: exact model string
endpoint_revision: opaque configuration revision, never URL/credential
operation: video_understand | video_edit
capability_revision: local immutable revision
readiness: unavailable | experimental | verified
unavailable_reason: null | allowlisted reason
input_rules: tuple[InputRule]
output_rule: OutputRule
parameters: tuple[ParameterRule]
constraint_ids: tuple[registered backend predicate ID]
transport: TransportRule
disclosure: DisclosureRule
evidence: EvidenceRecord
```

Fixture profiles are created only through a test registry, not the application
registry or model-selection list. No production profile is installed by W3-1.
Profile identity binds all of adapter/provider/model/endpoint/operation/revision.
Understanding-only, generation-only and model-list entries cannot be edit
profiles. Unavailable profiles cannot pass execution eligibility.

W3-1 is NOT the full production capability freeze: codec/FPS, account/region
availability and detailed transport limits must be added through reviewed
W3-2/3 contracts before any real registration. `reference_video` is only a
fixture vocabulary placeholder; its existing deferred product status remains.

Identifier rules for this packet: `profile_id=cap_<32 lowercase hex>`;
adapter/provider IDs match `[a-zA-Z0-9_-]{1,128}`; model ID is nonempty plain
text <=256 characters. `endpoint_revision` and `capability_revision` are
positive strict integers. Local source/predicate/evidence IDs match
`[a-zA-Z0-9_-]{1,128}`. No URL, credential or remote handle is an identity.
W3-1 does not impose these rules on existing provider configurations.
`unavailable_reason` is one of not_implemented, unsupported_operation,
missing_evidence, missing_credentials, account_unavailable, stale_profile when
readiness is unavailable; otherwise it is null. Timestamps use the existing
project UTC timestamp validator. No duplicate profile, rule or reference IDs.

`InputRule` contains exact fields: `role`, `kinds`, `mime_types`, `min_count`,
`max_count`, `max_bytes_each`, `min_duration_us`, `max_duration_us`,
`max_width`, `max_height`. Roles: source_video, reference_image, reference_video.
An editing profile must require exactly one source_video. Unsupported roles
have no rule and are rejected, not dropped. No actual provider limits are
invented; production rules require a later pinned official-operation review.

Counts and limits are strict integers, not booleans. Unique roles only;
0 <= min_count <= max_count <=8, max_count >=1, and source_video min=max=1.
`kinds` is an immutable singleton tuple: image for reference_image, video
for source_video/reference_video. MIME tuple is nonempty, unique, <=8 entries:
video roles use video/mp4 or video/webm; image uses image/png, image/jpeg,
image/webp. These are fixture vocabulary, not newly admitted formats.
`max_bytes_each` is positive and <=the corresponding frozen input byte limit.
Image duration bounds are both null; video duration bounds are positive
integers with min<=max. For source_video they constrain the proposed selected
interval, not the source file's full duration. Eligibility intersects the
profile bounds with the existing local selected-interval/project bound of
120 seconds; it does not create an import duration limit. For the deferred
reference_video fixture role (no interval field), use the entire referenced
video duration against the fixture rule; no real reference-video is enabled.
Width/height limits are positive strict integers within frozen input bounds.
No other InputRule field is nullable. Roles cannot declare capabilities that
the existing local media boundary cannot admit.

`OutputRule` fields: `kinds`, `mime_types`, `duration_behavior`,
`audio_behavior`, `canvas_behavior`. Each behavior is a closed value:
duration preserve/variable/unknown; audio preserves_source/generates/silent/
unknown; canvas preserve/parameterized/fixed/unknown. Unknown is not a default
and cannot authorize candidate replacement; W3-2 must define compatibility.

`TransportRule` fields: `submission_mode` (sync/async),
`idempotency` (unsupported/documented), `cancellation` (unsupported/
request_only/confirmed), `reconciliation` (unavailable/read_only).
These are declared protocol capabilities, not automatically exposed network
methods. A fixture demonstrates shape separation, never live support.

`DisclosureRule` fields: `revision`, `retention` (known/unknown),
`retention_summary`, `cleanup` (unsupported/owned_uploads),
`pricing` (known/unknown), `pricing_summary`.
Bound plain text, no HTML or fee estimate synthesized from missing values.
W3-1 has no consent action; disclosure objects cannot authorize a network call.

`EvidenceRecord` fields: `level` (fixture/documented/live_scoped),
`reviewed_at` (UTC timestamp), `source_refs` (tuple of local evidence IDs),
`verified_scope` (bounded text). Source references resolve through a local
registry, not arbitrary browser URLs. Verified requires live_scoped evidence;
fixture cannot be promoted to a production verified profile.

### A2. ParameterRule

Exact fields: `key`, `label`, `value_type`, `unit`, `required`, `editable`,
`allowed_values`, `minimum`, `maximum`, `step`, `default_mode`,
`default_value`, `evidence_ref`.

- Type: enum, integer, number or boolean. Strings are enum values, not free
  request JSON or expressions. Max 32 parameters/profile, key <=64 ASCII
  identifier characters, label <=128 characters, <=64 enum values.
- Each enum value is a string <=128 characters; values unique. Booleans use
  strict booleans. Numbers are finite, non-boolean and validated against
  their declared range/step without binary-float equality traps.
- Only numeric rules use min/max/step; only enum rules use allowed_values.
  Inapplicable fields are null. Invalid rule combinations reject registration.
  Numeric bounds are finite, ordered and required; step is finite and positive.
  Integer rules require integer bounds/step/default/value. Number-rule step
  validation uses Decimal(str(value)) with minimum as anchor: (value-minimum)/
  step must be integral. No epsilon-based out-of-range acceptance.
- default_mode: none, value, provider_omission. Only value carries a non-null,
  validated default_value. No missing value is converted to zero/false.
- Fixed (`editable=false`) requires a documented valid value. A user value
  must equal it; unsupported values cause a field error, not coercion.
- Normalized results separate explicit values and provider omissions. Required
  values cannot be omitted unless a documented provider_omission permits it.
- Defaults initialize only a new draft. Switching profiles preserves the
  user's values and returns errors for conflicts; it does not reset them.
  `validate_parameters` NEVER inserts defaults. Missing required values with
  default_mode=value still fail validation. `initial_parameters(profile)`
  inserts only declared value defaults for a newly created draft; optional
  none fields stay absent, provider_omission fields appear only in the
  separate omission list. Callers may not use initialization as revalidation.
- Only registered Python predicates perform cross-field validation. No eval,
  downloaded JavaScript/HTML, arbitrary rules, unrecognized vendor wire fields
  or generic CFG/steps/solver controls.

Hard limits for the whole descriptor: 64 KiB canonical UTF-8, <=3 role rules,
<=32 predicates, <=32 evidence references. Nested text <=2048 characters unless
more tightly bounded above. Registration limits are internal W3-1 limits, not
changes to admitted media limits. Conflicting global/local limits fail closed.

### A3. EditIntent

Exact fields:

```text
contract_version: 1
intent_id: int_<32 lowercase hex>
revision: positive integer
project_id: existing prj_ ID
expected_project_revision: positive integer
clip_id: existing validated video clip ID
source: {asset_id, digest, source_in_us, source_out_us}
references: tuple[{asset_id, digest, role}]
preset_id: one of the seven IDs above
user_instruction: text (1..8000 characters)
target_description: text (0..8000 characters)
target_origin: manual | analysis_reviewed
changes: tuple[Change]
preserve: tuple[Preserve]
unresolved: tuple[bounded text]
profile_id: CapabilityProfile ID
capability_revision: matching revision
parameter_values: validated map
audio_policy: preserve_source | use_generated | silent
```

Source data will be bound through the existing owner/digest-checked AssetService
at a later integration gate, not trusted because it arrived in a dictionary.
W3-1 uses only the injected immutable trusted context below, without starting
AssetService, recovery or filesystem mutation. It must match the chosen saved
video clip and still be ready; interval is nonempty integer microseconds within
that clip. W3-1 implements resolver-based validation; no source extraction or
upload. At most eight references, only managed assets allowed by the profile.

`Change`: exact `target`, `property`, `instruction`.
`Preserve`: exact `target`, `property`.
`target`: visible user-defined nonempty text <=256 characters.
`property`: presence, identity, appearance, clothing, motion, background,
lighting, camera, style, audio or other. `instruction` <=2048 characters.
At most 16 changes, 16 preserve entries, 16 unresolved entries (each <=512).
Whole intent <=64 KiB canonical UTF-8. Parameter map <=32 keys.

Deterministic checks reject duplicate entries and matching normalized
target/property modify-preserve conflicts, an empty edit instruction or any
unresolved item at edit preflight. These checks do not claim natural-language
semantic completeness; model interpretation cannot silently mark them solved.
Editing requires a nonempty reviewed target description; manual authorship is
valid without analysis. `analysis_reviewed` cannot be self-authorized for real
execution: W3-2 must bind it to a reviewed analysis record. W3-1 only fixtures it.

### A4. Trusted Validation Context

The caller injects a read-only `resolve_context(project_id, clip_id, profile_id)`
callable, returning an immutable `ValidationContext` with exact fields:

```text
project_id, project_revision
clip: {clip_id, asset_id, source_in_us, source_out_us}
current_profile: CapabilityProfile
assets: tuple[SourceFact]
```

`SourceFact` has exactly `asset_id`, `digest`, `kind`, `mime_type`, `byte_length`,
`width`, `height`, `duration_us`, `ready`, `owner_matches`.
Existing asset/project/clip formats apply; digest is `sha256:<64 lowercase hex>`.
kind is image/video for this packet; duration null only for an image; byte/
dimension fields follow frozen media validation. duration_us for video is
its actual full positive source duration and may exceed 120 seconds; never
truncate or reject a long original merely because a selected interval is short.
Flags are strict
booleans. Facts are bounded to the source plus at most eight selected references.
No file paths, keys or URLs. Trusted means produced by the application boundary,
never supplied as browser request fields or by an understanding model.

The validator requires matching project ID/revision, clip ID/source/interval
(a nonempty subset of the saved clip), unique asset facts, ready and owner-
matched inputs, and equality of digest/role/kind/count/limits to both intent and
profile. Compare supplied profile against the entire current_profile, not just
model name: any changed identity/revision/descriptor fails as stale_profile.
No trusted fact available, unavailable source or ownership mismatch fails
invalid_input with a known field; no stale-value fallback. Unexpected resolver
failure becomes a sanitized internal exception, never an accepted intent.
W3-1 tests use constructed facts only and assert the callable performs no
I/O. Future live context construction/revalidation is W3-2 authority.

### A5. Preset Fields And Deterministic Conflicts

`create_preset(preset_id, user_fields)` accepts exactly:
`user_instruction`, `target_description`, `target`, `property`,
`change_instruction`, `changes`, `preserve`.
Text/Change/Preserve bounds are those in A3; no source, profile or credentials.
No unknown or missing keys. Original instruction is nonempty; target description
may be empty while drafting. The change/preserve arrays default only in the
explicit caller, not by silently accepting malformed input.

| Preset | Required target/property/change_instruction | changes input |
| --- | --- | --- |
| local_add, local_remove | nonempty target; property=presence; nonempty instruction | empty tuple |
| local_replace | nonempty target; property=identity; nonempty instruction | empty tuple |
| attribute_change | nonempty target; property=appearance or clothing; nonempty instruction | empty tuple |
| global_change | nonempty target; property=background, lighting, camera or style; nonempty instruction | empty tuple |
| complex_edit | all three scalar fields null | 2..16 explicit Change objects |
| free_edit | all three scalar fields null | 0..16 explicit Change objects |

`preserve` is always an explicit tuple (possibly empty), never invented by
templates. Simple presets produce one Change from the three supplied fields;
complex/free copy the supplied tuple. No model infers a subject or action.
Return exactly `preset_id`, `user_instruction`, `target_description`,
`target_origin=manual`, `changes`, `preserve`, `unresolved`.
An empty target description yields unresolved=["target_description_required"];
otherwise unresolved=[] at creation. Missing required target/change rejects
creation rather than filling placeholders. Later intent validation still checks
all unresolved entries and conflicts; removing a warning never supplies a
missing target description. Analysis-derived ambiguity is a W3-2 decision.

For conflict keys only, apply Unicode NFKC, casefold, strip and collapse
Unicode whitespace runs to one ASCII space to target. Property is its exact
closed token. Preserve original displayed text. A normalized target/property
pair may occur only once in changes and once in preserve; a pair in both
rejects. No stemming, synonym guessing or fuzzy identity matching.
This detects structural conflicts, not every semantic contradiction.

## B. Pure Validation Interface

W3-1 internal Python interface, no new HTTP routes or network clients:

```text
validate_profile(raw) -> CapabilityProfile
initial_parameters(profile) -> NormalizedParameters
validate_parameters(profile, user_values) -> NormalizedParameters
create_preset(preset_id, user_fields) -> editable intent fields
validate_intent(raw, profile, resolve_context) -> EditIntent
compile_review(intent, profile) -> ReviewedInstruction
```

`NormalizedParameters`: exact `values`, `provider_omissions`.
`ReviewedInstruction`: exact `user_instruction`, `target_description`,
`changes`, `preserve`, `final_instruction`, `profile_id`,
`capability_revision`. It contains the actual visible instruction proposed for
the adapter; compilation may not invent or silently discard requested changes.
Free-form text remains data, never filesystem paths, network targets or commands.

Internal `AIContractError` has `category` (invalid_input, unavailable,
stale_profile, unresolved_intent), `field` (bounded known field path), no raw
payload. At the eventual API boundary map to existing public codes:
invalid_input/unresolved_intent -> invalid_request; unavailable ->
unsupported_capability; stale_profile -> conflict. No public error enum change.

Two fake adapters must normalize deliberately different result shapes
(synchronous bytes vs asynchronous fixture job) through test-only protocol
contracts. Network/upload/paid transitions are counters/events inside fixtures.
They prove separation, not execution support or acceptance of any real model.
Real transport methods and recovery DTOs remain the W3-2/W3-3 decision.

## C. Required W3-1 Tests

- Unknown keys, sizes, strict types, invalid ranges/defaults, fixed options,
  omission semantics and bounded descriptor registration.
- Distinct fake profiles: duration/resolution/reference constraints differ;
  selecting one never emits the other's options or expands admitted media.
- Stale endpoint/model/operation/revision and unavailable capability rejection.
- Two fake protocol shapes without vendor branches in common validation.
- Six families plus free edit generate visible editable changes/preservation;
  contradictory fields block; no AI semantic-success claim from templates.
- User original text survives compilation. Empty target or unresolved input
  blocks editing; declining understanding still permits manual target.
- Source owner/digest/kind/interval and explicit-reference checks, no
  source metadata/filename/subtitle instructions execute.
- Every invalid preflight leaves fake upload/submit counters at zero.
- No real registry entries, network calls, public routes, persistent writes,
  project changes, logging of private intent or browser-storage additions.

## D. Delivery And Review

Coordinator first implements immutable types, error mapping and resolver
interfaces; owned files `video_workbench/ai/contracts.py`,
`validation.py`, `presets.py`, `__init__.py` and matching tests.
Once interfaces are fixed, a bounded test implementer may own only
`tests/test_video_workbench_ai_contracts.py` and test-only fake adapters;
no parallel overlapping implementation. Existing independent reviewer checks
the stable delta, failure counters and no-side-effect boundaries.

Completion requires focused tests, current full regression, evidence and
local commit. Do not modify main.py, existing generation adapters, core project
schema or app UI under this packet. No dependency installation. Rollback is
code-only on the dedicated worktree; no migration or data cleanup exists.

## E. Remaining WB-3 Contract Decisions

Before W3-2, prepare a separate exact protocol covering:

1. Durable private instruction/analysis records, revisions and limits; whether
   to use companion records or explicit new project version. No implicit
   migration and no browser persistence of private prompts/media.
2. Separate analysis/edit plans and expiring consent bound to source bytes,
   interval, references, instruction revision, profile, endpoint configuration,
   actual final instruction and disclosures; no selection-triggered upload.
3. Durable submit intent before any possible billable POST. Proposed default:
   remote handles memory-only; restart after possible submit yields unknown,
   no automatic repeat/provider switch. Remote cleanup may be unverifiable;
   disclose before consent. Review any durable recovery handle separately.
4. Exact public state/envelope semantics for unknown outcome, local versus
   upstream cancellation, bounded polling/download and safe error mapping.
5. Candidate ownership/lineage/result limits/duration/audio rules. Local
   decodability is not semantic correctness. Mismatched output cannot silently
   replace clips or overwrite originals.
6. Explicit revision-safe accept/discard, retained original/result, atomic
   journal/project recovery and common comparison UX. Discard is not permission
   to delete source or remote media.

This packet deliberately does not freeze these unresolved objects. Their
decision is necessary before side effects, not permission to skip them.
First native adapter additionally requires current official documentation,
request/response fixtures, privacy/retention/error review and no guessed fields.
Live tests require per-attempt user approval of model/input/possible cost.

## Proposal Review

Independent read-only review required exact trusted-context semantics,
InputRule/default/step rules and preset shapes/conflict normalization; these
are now explicit in A1-A5. Final review required distinguishing full source
duration from selected-interval limits; the corrected rule above preserves
long-source admission. Reviewer concluded the bounded proposal can be presented
for approval after that correction. This is document review only, no runtime
tests, user approval, production freeze or online model qualification.
