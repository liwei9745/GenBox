# WB-3 W3-2 Durable AI Intent And Candidate Contract

Date: 2026-09-19. Revision: 0.2. Status: WORKING DRAFT; NOT APPROVAL-READY.
Prerequisite: [W3-1 local acceptance](VIDEO-WORKBENCH-W3-1-ACCEPTANCE.md).

Superseded for current preparation on 2026-09-20 by
[the consolidated contract](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md).
This historical draft and its unresolved review outcome are retained; its
fields are not normative for the replacement proposal.

The latest user message was "批准", following a proposal to prepare the W3-2
contract review. This is recorded as approval to proceed with preparation,
not as retrospective approval of fields written afterward. The draft below
has undergone independent review but has unresolved implementation decisions
listed in section 11. It is not a frozen or implementation-ready contract.

## 1. Scope And Hard Boundary

W3-2 proposes local durable records and deterministic offline lifecycle
semantics so W3-1 intents can survive refresh/restart and later produce a
revision-safe candidate. W3-2 implementation, if approved, is limited to:

- a private companion-store module;
- strict DTO validators and atomic local journal operations;
- deterministic offline analysis/result fixtures;
- deterministic fake sync/async task fixtures;
- local candidate lineage, comparison and accept/discard tests.

W3-2 does **not** implement public routes, browser persistence, provider
clients, upload transport, network calls, credentials, real adapters, model
registration, live analysis/editing, paid submissions, remote handles,
remote cleanup, existing-project schema migration, or source deletion.
The word `submitted` below describes a fixture/state-machine state only.

The target local lifecycle is:

```text
instruction -> optional analysis result -> visible review
  -> edit plan -> explicit consent -> durable submit intent
  -> offline fixture task -> private candidate -> compare -> accept/discard
```

Understanding and editing are separate operations. Manual target entry remains
valid without analysis. No analysis result silently becomes an instruction or
consent.

## 2. Common Record Rules

All records use `record_version=1`, exact keys, canonical UTF-8 JSON
(`ensure_ascii=false`, sorted keys, compact separators), and a maximum encoded
size of 64 KiB per record. Unknown keys, duplicate IDs, control/surrogate
characters, non-finite numbers, invalid Unicode and over-limit collections
fail closed.

Common identifiers:

```text
project_id     prj_[a-f0-9]{32}
instruction_id int_[a-f0-9]{32}
analysis_id    ana_[a-f0-9]{32}
edit_plan_id   edit_[a-f0-9]{32}
consent_id     con_[a-f0-9]{32}
submit_id      sub_[a-f0-9]{32}
task_id        task_[a-f0-9]{32}
candidate_id   cand_[a-f0-9]{32}
idempotency    idem_[a-f0-9]{32}
asset_id      [A-Za-z0-9][A-Za-z0-9_-]{0,127}
digest        sha256:[a-f0-9]{64}
```

Other provider/adapter/model IDs reuse W3-1 bounds. Timestamps use the
existing project UTC format `YYYY-MM-DDTHH:MM:SS[.ffffff]Z`. All positive
revisions are strict integers; booleans are never accepted as integers.

W3-1 bounds are reused unless a tighter bound is stated: instruction/target
text 8000 characters, change instruction 2048, visible target 256, at most
16 changes/preserve/unresolved entries, unresolved text 512, at most eight
references, at most 32 parameter keys, and selected interval no longer than
120 seconds. Source facts are digest/owner bound; a long original remains
valid when the selected interval is within the local limit.

Manifest digests use SHA-256 over canonical compact UTF-8 JSON with sorted
object keys and declared array order:

```text
source_manifest_digest =
  {"project_id":P,"clip_id":C,"source":{"asset_id":A,"digest":D,
   "source_in_us":I,"source_out_us":O}}
reference_manifest_digest =
  {"project_id":P,"clip_id":C,
   "references":[{"asset_id":A,"digest":D,"role":R}, ...]}
parameter_manifest_digest =
  {"profile_id":PID,"endpoint_revision":ER,"capability_revision":CR,
   "values":{sorted parameter keys -> normalized values},
   "provider_omissions":[keys in declared profile order]}
disclosure_manifest_digest =
  {"revision":R,"retention":...,"retention_summary":...,
   "cleanup":...,"pricing":...,"pricing_summary":...}
final_instruction_digest =
  {"instruction_id":IID,"instruction_revision":IR,"text": final_instruction}
```

No digest may omit the IDs, roles, intervals, omissions or disclosure fields
shown above.

## 3. Companion Store And Privacy

The logical store has `store_version=1`, project ownership, a monotonic
`store_revision`, and separate collections for instructions, analyses, edit
plans, consents, submits/tasks and candidates. It is not part of project JSON,
does not rewrite project bytes, and does not migrate schema-1/schema-2
projects. Startup never performs an implicit migration.

GenBox's single-process application is the sole writer. Each write validates
the complete new record and replaces the prior snapshot atomically under one
process-local store lock; a second writer process is refused rather than
merging snapshots. A torn write leaves the
previous valid snapshot. Recovery ignores a partial temporary file and marks
only ambiguous task state as `submission_unknown`; it never infers success.

The store contains no source bytes, filesystem paths, credentials, raw provider
payloads, hidden reasoning, browser tokens or remote handles. It may retain
bounded digests and visible instruction text needed for lineage and review.

Allowlisted ordinary log fields are record ID, project ID, task/candidate state,
sanitized reason code and timestamp. Logs must not contain instruction text,
target descriptions, final instructions, disclosure text, source/reference
digests, provider payloads, idempotency keys or exception tracebacks.

## 4. InstructionRecord

Exact fields:

```text
record_version: 1
instruction_id, revision, project_id
clip_id: [A-Za-z0-9][A-Za-z0-9_-]{0,127}
preset_id
user_instruction: 1..8000 characters
target_description: 0..8000 characters
target_origin: manual | analysis_reviewed
changes: tuple[Change] (0..16)
preserve: tuple[Preserve] (0..16)
unresolved: tuple[text] (0..16)
accepted_analysis: null | AnalysisAcceptance
created_at, updated_at
```

`Change`, `Preserve`, conflict normalization and preset rules are exactly
those accepted in W3-1. `accepted_analysis` is required when
`target_origin=analysis_reviewed` and forbidden for `manual`:

```text
analysis_id, plan_revision, result_revision
instruction_id, instruction_revision
source_manifest_digest: digest
source_in_us, source_out_us
reference_manifest_digest: digest
profile_id, capability_revision
accepted_at
```

This binding proves which plan revision and visible result revision the user
accepted. The `analysis_id` and instruction ID/revision must match both the
plan and result records. An analysis-derived instruction with a missing,
stale or mismatched acceptance record is invalid and cannot enter an edit plan.

Instruction revisions are immutable. Editing any field creates the next
revision; consent and submit records reference one exact revision. Analysis
acceptance refers to the instruction revision used as analysis input; the
acceptance command must produce a new instruction revision. The exact atomic
transition and manual override rules remain a section 11 decision.

## 5. AnalysisPlan And AnalysisResult

`AnalysisPlan` exact fields:

```text
record_version, analysis_id, revision
project_id, clip_id
instruction_id, instruction_revision
source_manifest_digest: digest
source_in_us, source_out_us
references: tuple[ReferenceDigest] (0..8)
profile_id, capability_revision
status: draft | consent_required | submitted | complete | failed | expired
expires_at, created_at, updated_at
```

`ReferenceDigest` is exactly `asset_id`, `digest`, `role`; roles are
`reference_image` or `reference_video`. The plan is bounded to one selected
source interval and the trusted current profile.

`AnalysisResult` exact fields:

```text
record_version, analysis_id, result_revision
plan_revision
instruction_id, instruction_revision
target_description: 1..8000 characters
ambiguity: none | low | medium | high
changes: tuple[Change] (0..16)
preserve: tuple[Preserve] (0..16)
unresolved: tuple[text] (0..16)
source_manifest_digest, reference_manifest_digest
profile_id, capability_revision
created_at, expires_at
```

The result contains only visible review data, never hidden reasoning. High
ambiguity or unresolved entries block an edit plan until the user manually
edits and accepts the visible result. A fixture result is not model evidence.

## 6. EditPlan

`EditPlan` is the exact W3-1 validated intent plus these bindings:

```text
record_version, edit_plan_id, revision
instruction_id, instruction_revision
analysis_id: null | analysis_id
project_id, expected_project_revision, clip_id
source_manifest_digest, source_in_us, source_out_us
references: tuple[ReferenceDigest] (0..8)
profile_id, endpoint_revision, capability_revision
parameter_values, provider_omissions
final_instruction: nonempty; exact byte budget remains a section 11 decision
final_instruction_digest: digest
disclosure_revision
target_canvas: null | {width, height}
created_at, expires_at
```

`parameter_values` and `provider_omissions` are the W3-1 normalized values.
The final instruction is the literal visible compilation; it may not invent or
drop requested changes. All manifest, instruction, profile, endpoint,
parameter and disclosure bindings must equal the trusted current context.
Any mismatch requires a new plan; there is no stale fallback.

## 7. ConsentReceipt

Consent is a single explicit user action immediately before a possible
side-effect boundary. It is immutable and single-use:

```text
record_version, consent_id
edit_plan_id, edit_plan_revision
project_id, expected_project_revision, clip_id
source_manifest_digest, source_in_us, source_out_us
reference_manifest_digest
instruction_id, instruction_revision
profile_id, endpoint_revision, capability_revision
parameter_manifest_digest
final_instruction_digest
disclosure_revision, disclosure_manifest_digest
authorized_actions: tuple[upload, submit] (nonempty, unique)
created_at, expires_at, used_at: null | timestamp
```

`submit` is allowed only when the receipt also authorizes `upload` if the
future provider requires an upload. An upload-only receipt can never reach a
submit state. No provider request is sent in W3-2.

Every digest and revision above is required. Any change to instruction,
target/preserve entries, source/reference bytes or interval, parameters,
provider/model/endpoint, disclosure, project revision or final instruction
invalidates the receipt. Unknown pricing or retention stays explicitly
unknown; no estimate is synthesized. Analysis preview, media selection and
model-picker interaction never create consent or upload.

## 8. SubmitIntent, Task And Crash Semantics

Before a possible future provider side effect, a `SubmitIntent` is atomically
written:

```text
record_version, submit_id, task_id
consent_id, edit_plan_id
project_id, expected_project_revision, clip_id
provider_id, adapter_id, model_id
endpoint_revision, capability_revision
idempotency_key: idem_<32 lowercase hex>
state: ready | upload_started | upload_complete | submitted
upload_boundary: none | possible | confirmed
post_boundary: not_reached | possible | confirmed
created_at, updated_at
```

The task projection uses:

```text
queued | uploading | submitted | polling | downloading
completed | failed | cancelled | upload_unknown | submission_unknown | interrupted
```

The deterministic transition table is:

| Event | Durable result |
| --- | --- |
| crash before submit-intent write | no task exists; no retry is inferred |
| write succeeds, no upload started | `ready`, `none`; new explicit consent required after interruption |
| upload begins and is confirmed | `upload_started`/`upload_complete`, `confirmed`; no automatic replay |
| upload begins or its completion is uncertain | `upload_started`, `possible`; restart becomes `upload_unknown` |
| immediately before POST | persist `post_boundary=possible` before any send; ambiguous outcome becomes `submission_unknown` |
| authenticated provider receipt arrives | `post_boundary=confirmed`; polling may continue only in the same process with its in-memory handle |
| local cancellation | `cancelled`; never claims upstream cancellation |
| restart after uncertain upload only | `upload_unknown`; never auto-replays or switches provider |
| restart after possible POST | `submission_unknown`; never auto-replays or switches provider |
| restart after confirmed POST but before durable local result | `submission_unknown` because the memory-only handle is lost; confirmation does not imply completion |

`idempotency_key` is unique per consent and retained only in the private
store. W3-2 does not assume that a provider supports idempotency. A future
adapter must document whether it can reconcile; absent authenticated evidence,
unknown remains unknown.

## 9. Candidate Lineage And Acceptance

Each locally decoded result is a private candidate:

```text
record_version, candidate_id, task_id
parent_project_id, parent_project_revision, clip_id
source_asset_id, source_manifest_digest, source_in_us, source_out_us
reference_manifest_digest
provider_id, adapter_id, model_id, endpoint_revision, capability_revision
instruction_id, instruction_revision
parameter_manifest_digest, disclosure_revision
final_instruction_digest
candidate_digest: digest
mime_type: video/mp4 | video/webm
byte_length, duration_us
canvas: {width, height}
output_canvas_behavior: preserve | parameterized | fixed | unknown
audio_behavior: preserves_source | generates | silent | unknown
state: private | accepted | discarded | decode_failed | mismatch
created_at
```

Candidate facts obey existing media limits. `canvas.width` and
`canvas.height` are positive strict integers within local video limits.
`preserve` requires equality with the selected source canvas. W3-1
`OutputRule` does not contain a fixed canvas value or parameter-to-canvas
mapping: `fixed` and `parameterized` therefore cannot authorize acceptance
until an exact output policy is reviewed. `unknown` cannot pass acceptance.
Duration tolerance must be defined from decoded frame/time-base facts, not
arbitrary exact floating-point equality. The current W3-1 `variable` label
does not authorize timeline retiming. These rules remain blocked as specified
in section 11.
`unknown` audio behavior,
undecodable media, output-limit violations, stale parent revision, or any
lineage mismatch cannot be accepted. The candidate must remain private until
an explicit acceptance command verifies:

1. the parent project revision and clip still match;
2. source/reference manifests and instruction/profile/parameter bindings match;
3. local decode, MIME, byte, duration and canvas rules pass;
4. output behavior is compatible with the profile; and
5. the original source remains retained and unchanged.

The intended acceptance outcome is an explicit project revision retaining the
original. Its journal/asset-claim/project transaction is not yet frozen: a
companion-only `accepted` flag is not a completed clip replacement. Discard
must not remove source media, remote media, accepted project references, or
artifacts needed for recovery. Exact local retention/lease behavior remains
a section 11 decision.

W3-2 does not claim semantic quality. Requested-change, collateral, motion,
occlusion and audio observations remain W3-5 evaluation evidence.

## 10. Error Projections And Required Evidence

Reuse W3-1 mappings to `invalid_request`, `unsupported_capability` and
`conflict`. Do not invent a public `unknown` error code from the
`submission_unknown` task state. Other error mappings remain subject to
checking the existing media/router vocabulary. Public/task projections contain only bounded IDs,
state, sanitized reason code, progress and timestamps. Exception messages and
tracebacks are redacted; private fields never enter browser storage or
ordinary logs.

W3-2 tests must prove:

- exact DTO keys, limits, digest/ID/timestamp rules and immutable revisions;
- analysis acceptance is required and source/profile-bound;
- every consent binding invalidates on the corresponding change;
- every crash point in the table is conservative and non-replaying;
- idempotency is not assumed when unsupported;
- candidate lineage, media facts, compatibility and accept/discard are atomic;
- partial-store writes preserve the last valid snapshot;
- fake sync/async fixtures perform no network or private upload;
- existing full regression passes and an independent review finds no leakage.

## 11. Open Decisions Before Implementation Approval

The following are unresolved design work, not delegate-to-implementation
details. They do not require repeated user approval while the proposal is
being refined; present one coherent reviewed revision when they are closed.

| Item | Required resolution / recommended direction |
| --- | --- |
| D1 Separate analysis consent | Define an operation-bound analysis plan/consent/submit path. The current edit-only ConsentReceipt must never authorize analysis or vice versa. Bind instruction, full current profile and endpoint, parameters, source/reference manifests, visible final text and disclosures independently for each operation. |
| D2 Analysis acceptance transaction | Bind analysis input revision R and result/plan revisions, create reviewed instruction revision R+1 atomically, and specify that later manual edits cannot retain stale reviewed provenance. Decide whether unresolved/high-ambiguity results must be converted to manual input before proceeding. |
| D3 Record composition and digest coverage | Replace "W3-1 intent plus" with exact nested DTOs or immutable references. Freeze whole-profile/plan digests, canonical numeric handling, missing/null distinctions and ordered omission/reference arrays. Avoid reducing W3-1's valid 64 KiB intent/descriptor budget by embedding both in a 64 KiB wrapper. |
| D4 Store and task transactions | Specify store root and owner checks, aggregate/record-count limits, existing OS-level single-writer lease reuse, fsync/replace failure behavior and exact TaskRecord fields/transitions. Consent consumption and submit creation must commit atomically before any simulated side-effect callback; failed commits permit zero calls. |
| D5 Upload versus submission recovery | Complete the transition matrix for confirmed upload before POST, queued cancellation, confirmed POST, partially downloaded output, terminal restart and cleanup. Preserve separate upload uncertainty; no automatic retry, remote deletion, resume polling after lost handle or terminal-state regression. |
| D6 Output qualification | Add a reviewed output-policy DTO with MIME/container/codec/FPS and decoded timing tolerances, fixed/parameterized canvas bindings, audio policy and compatibility. No implicit crop, resample, retime or source-audio overwrite. Local decoding alone is not semantic correctness. |
| D7 Candidate ownership and application | Define derived-asset authorization, leases, candidate provenance, project revision compare-and-swap, crash-safe accept journal and explicit discard/tombstone behavior. Reconcile source-retaining project updates with companion-store isolation; changing only a candidate flag is insufficient. |
| D8 Implementation and API ownership | Define internal service ports and fixture ownership first. No routes in this local packet; assign the later authenticated route/response freeze explicitly before W3-4, since the current queue assumes routes already exist. No online adapter or public registry entry by implication. |

Read-only code cross-check on 2026-09-19: W3-1's
`video_workbench/ai/contracts.py` has behavior labels but no numeric output
policy; `projects/store.py` already uses service exclusivity/runtime locks
and atomic replacement. Reuse those boundaries after inspecting their exact
fault semantics; this draft is not evidence that cross-store transactions
have been implemented.

## Review Outcome

Independent review returned **REVISE BEFORE APPROVAL**. The source-binding,
manifest-preimage and upload/POST distinctions were improved, but section 11
is not closed. Do not ask for implementation approval or label this revision
frozen yet. W3-1 at `128fec6` remains the latest accepted implementation.
