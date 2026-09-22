# W3-2 Local AI Lifecycle Contract

Date: 2026-09-20. Revision: 1.0-rc3.
Status: USER-APPROVED for local implementation on 2026-09-20 ("确认").

Approved amendment UA-2a-d (2026-09-22): isolated offline implementation of
restricted analysis admission, not real-call permission. For the exact
understanding adapter/model/revision/protocol digest in `ai/understanding.py`,
TransportPolicy may use documented/live_scoped evidence matching its profile,
inline_post only. Non-fixture profiles require an explicitly isolated service
root. Other adapters and all edit/output policies retain fixture restrictions.
No fields, parallel store, automatic migration or production registration added.
Execution disclosure is controlled_live for this non-fixture analysis path,
not a claim a live call occurred. In-memory single-use authorization binds the
owner, service/root, task and full context; durable submission precedes any
injected factory. Restart/uncertainty never grants replay. Qualified analysis
uses existing explicit accept/provenance; it grants no edit authorization.
Old readers must not open the isolated root containing new evidence values:
roll back code only with its separate pre-UA-2 data root, never relabel records.
Historical fixture data remains supported. UA-3/preserve_source unchanged.
See `VIDEO-WORKBENCH-W3-3-UNDERSTANDING-ADAPTER-PROPOSAL.md` UA-2a-d.

Acceptance-scope amendment: the user approved revision 0.1 C1-C3 of
`VIDEO-WORKBENCH-W3-2-VISUAL-FIRST-PROPOSAL.md` on 2026-09-20. It permits
visual-local acceptance after all shared safety/non-audio/L5 gates, with
additional audio qualification explicitly deferred, not passed. The strict
audio/timing/consent semantics below remain unchanged. No soundtrack
composition or public/online operation is authorized.

This document replaces revision 0.2 of
[the working draft](VIDEO-WORKBENCH-W3-2-CONTRACT-PROPOSAL.md).
Approval freezes the local contract, not implementation acceptance.
Its implementation is governed by
[the execution packet](VIDEO-WORKBENCH-W3-2-EXECUTION.md).
W3-1 at `128fec6` remains the accepted implementation.

## 1. Objective And Boundary

Make prompt-directed editing durable and reviewable: saved instruction,
optional separately consented analysis, reviewed target, edit preflight,
one consent-bound task, private candidate, comparison, explicit acceptance
as a new populated project, or non-destructive discard.

W3-2 implements internal local services, private records and offline fixtures.
It does not implement public routes, browser storage, real providers, uploads,
credentials, remote handles, model registration, implicit schema migration,
remote deletion, live quality claims or release. Simulated side effects below
are in-process test callbacks with a deny-network test guard.

The full WB-3 objective still includes a qualified online adapter, AI-first UI
and a specifically authorized live edit. Fixture completion is not AI delivery.
All six existing semantic preset families plus free edit remain in scope.
Manual editing remains auxiliary. Provider names do not establish capabilities.

## 2. Common Types And Canonical Data (D3)

`V` means `record_version: 1`. Every record listed below has exactly its listed
keys. JSON duplicate keys, non-finite numbers, surrogate characters, unsupported
types, excessive depth (>32) and unknown fields fail closed. Revisions/counts/
times in microseconds are strict integers, never booleans, <=2^53-1.
Human text follows W3-1 text validation (including its whitespace policy);
identifiers and machine fields never permit control characters.

IDs are backend-issued lowercase 32-hex UUIDs with prefixes:
`prj_`, `int_`, `ana_`, `edit_`, `con_`, `sub_`, `task_`, `cand_`,
`acc_`, `idem_`. Clip/asset IDs retain the existing W3-1 asset-ID grammar.
Digests are `sha256:` plus 64 lowercase hex characters. Timestamps use the
project UTC syntax and validation; time comparison uses parsed UTC, not strings.
Each nullable key must exist; missing is not null. Arrays retain their declared
order. Duplicate IDs/revisions and duplicate source/reference assets are invalid.

Canonical AI JSON: UTF-8, no BOM, `ensure_ascii=False`, sorted keys, compact
separators, no Unicode normalization. Integers use decimal integer spelling.
Finite float inputs use Python JSON's shortest round-trip spelling; integer
and float forms (1 and 1.0), and negative zero, remain distinct digest inputs.
No later layer silently coerces them; the normalized W3-1 parameter result is
what is stored, reviewed and hashed. These are internal Python canonical bytes,
not a claim of RFC 8785 compatibility. Readers require canonical re-encoding
to match stored bytes. Existing project/export ASCII encodings are unchanged.

Separate content-addressed `values` store immutable canonical bytes keyed by
digest. A value has exactly `{kind, value}`, where kind is one of:

| Kind | Value and independently enforced budget |
| --- | --- |
| `profile` | Exact W3-1 CapabilityProfile; <=64 KiB for its value |
| `intent` | Exact W3-1 EditIntent; <=64 KiB for its value |
| `compiled` | Literal visible final instruction string; <=256 KiB encoded |
| `output_policy` | Exact policy from section 8; <=64 KiB |
| `transport_policy` | Exact fixture media-delivery policy below; <=64 KiB |
| `project_snapshot` | Exact valid project document; existing ASCII encoding <=4 MiB |

Value digest covers `{kind,value}`. The wrapper may add at most 64 bytes to
the independently budgeted value. For project snapshots the canonical AI
value is also <=4 MiB; the existing ASCII bound is checked separately.
No 64 KiB descriptor/intent is embedded in a second 64 KiB record.
All other records are <=64 KiB each. Reject before allocation/publication,
not after truncating. W3-1 collection/text/parameter bounds are retained.

Shared exact nested types:

```text
InstructionRef = {instruction_id, revision}
PlanRef = {operation: analysis|edit, plan_id, revision, digest}
Source = {asset_id, digest, source_in_us, source_out_us}
Reference = {asset_id, digest, role: reference_image|reference_video}
Binding = {project_id, expected_project_revision, clip_id,
  instruction: InstructionRef, source: Source, references: Reference[0..8],
  profile_digest, parameter_values, provider_omissions,
  compiled_digest, disclosure_digest, output_policy_digest, transport_policy_digest}
TransportPolicy = {policy_version: 1, profile_digest,
  media_delivery: none|inline_post|separate_upload,
  evidence_level: fixture|documented|live_scoped}
```

The two non-fixture evidence values are restricted by the approved UA-2
amendment above and full profile validation, not general transport eligibility.

`output_policy_digest` is null for analysis, mandatory for edit. The full
profile includes provider, adapter, model, operation, endpoint/capability
revisions, input/output rules, parameter rules, transport and disclosures.
Transport policy is supplied by trusted test configuration, never caller
input. It must agree with the profile and is independently bound into the plan.
`none` permits no media transfer in the fixture; it is not proof that an online
source-video editing operation can work without media input.
`disclosure_digest` hashes the exact profile disclosure object. It is a
derived hash checked against the stored profile, NOT a values-store reference.
Every plan
digest hashes its complete record, including binding, operation and expiry.
No separate partial manifest can substitute for the whole binding.
All content-addressed value references must exist, validate and match their
digest. PlanRef.digest is instead derived from its complete referenced plan.

## 3. Private Store And Transactions (D4)

Root: `<existing media root>/ai/<project_id>/state.json`; never caller-supplied.
Per-project snapshot exact fields:

```text
store_version: 1, project_id, store_revision,
values, instructions, analyses, results, edit_plans, consents,
submits, tasks, materializations, candidates, acceptances, metadata_reservations
```

Collections are arrays (`values` items are exactly
`{digest, content: {kind, value}}`);
all others contain the exact records below. Unique identities/revisions and
all foreign references are validated on read and before write. Limits:
32 MiB encoded snapshot; <=2048 total records/values per project;
<=256 MiB of committed AI snapshots and <=128 project stores per media root.
Admission reserves the full projected replacement delta under the writer lock.
`metadata_reservations` entries are exactly
`{operation_id, reserved_bytes, reserved_records}`, with unique operation_id
equal to an owning task_id or acceptance_id. These entries themselves count
as ordinary records. Before consuming consent, atomically reserve 1 MiB and
16 additional record slots for that task's complete result/candidate and
settlement growth, independently from its physical media reservation.
Before preparing acceptance, reserve 256 KiB and 4 additional slots for
its receipt/candidate settlement (the <=4 MiB snapshot value must already
fit in the prepared commit). Admission checks actual snapshot bytes/record
counts PLUS every outstanding reservation against project/root caps.
Unrelated instruction/plan writes cannot consume reserved headroom.

Only the owning operation may spend its reservation. Commit its byte/slot
decrease and corresponding growth in the same snapshot; never reduce
reserved headroom before the result is durable. Settlement cannot append
new plans/profiles/instructions or unbounded histories. If measured result
encoding exceeds this bounded settlement envelope, fail with a sanitized
invalid_result using its still-reserved space, never truncate or resubmit.
Terminal result/unknown/cancel settlement atomically releases remaining
metadata reservation; unresolved physical cleanup remains separately counted.
Prepared acceptances retain their metadata reservation until recovery or
explicit retry reaches completed/interrupted/conflict. An interrupted retry
must reacquire it before any project write.
Reservation state is validated/recovered at startup; missing/mismatched
reservations on active work block new admissions, not silently free capacity.
This guards logical capacity, not unexpected physical disk failure; fsync/
replace failures still follow the conservative failure rules below.
No automatic pruning.
Cap exhaustion refuses new mutations without erasing prior records.
Expiry prevents actions but does not remove history.

Ownership uses `AssetService._owner/_ready`; project must exist under the
same service owner. Reuse `StoreRuntime` OS lock and `runtime.lock`, not a
second independent writer lease. Lock order is `_exclusive()` then runtime
lock. `_exclusive()` is not reentrant: internal locked helpers must not call
public mutators recursively. Reads retain runtime ownership.

Reuse established confinement, no-link/regular-file/single-link checks,
issued temp identity, file flush/fsync, atomic replace and POSIX directory
fsync. Windows retains existing atomic-replace semantics without promising
power-loss guarantees beyond the platform. Pre-replace failure leaves old
state; post-replace error means uncertain durability and a nonretryable conflict.
Reload under lock before interpreting state. Zero fixture side effects on any
uncertain/failed authorization commit. Never delete an unidentified temp file.

Store schema/version corruption blocks that project's AI mutations; it must
not be silently rebuilt. Startup recovery joins `_ready()` before normal
mutations. A second process is refused by the existing media-root lease.
Other stores' malformed snapshot sizes count conservatively against capacity;
unreadable ownership/accounting fails closed for new AI admissions.

Private is not encrypted. Visible instructions and digests persist locally;
no real credentials, paths, URLs, remote handles, raw provider replies, hidden
reasoning or private media bytes enter JSON. Media bytes use confined asset
storage. No private record is an API response. Ordinary logs allow only
record/project IDs, state, safe reason code and timestamps.

## 4. Instructions And Optional Analysis (D1, D2)

Exact records:

```text
Instruction = {V, instruction_id, revision, project_id, clip_id,
  preset_id, user_instruction, target_description,
  target_origin: manual|analysis_reviewed, changes, preserve, unresolved,
  accepted_analysis, created_at}
AnalysisPlan = {V, analysis_id, revision, binding: Binding,
  created_at, expires_at}
AnalysisResult = {V, analysis_id, result_revision, plan: PlanRef, task_id,
  target_description, ambiguity: none|low|medium|high,
  changes, preserve, unresolved, created_at, expires_at}
AnalysisAcceptance = {analysis_id, result_revision, plan_digest,
  input_instruction_revision, output_instruction_revision, accepted_at}
```

Instruction fields reuse W3-1 limits and change/preserve conflict validation.
Instruction revisions are immutable and sequential, with expected-head CAS.
Manual instructions require `accepted_analysis=null`. Analysis plans bind an
`operation=video_understand` profile and independently normalized parameters.
They may start with an empty target/unresolved questions, but validate source/
reference ownership, selected interval, profile and input rules as strictly as
edit preflight. They do not pass through an edit-only validator. Source interval
is within the saved clip and <=120 seconds, not an upper limit on full originals.

The analysis-only compiler produces canonical JSON text with exactly
`{operation:"video_understand", user_instruction, preset_id,
target_description, changes, preserve, unresolved}` from the selected
Instruction. It adds no hidden system prompt or inferred target. Store those
exact visible bytes as the compiled value (<=256 KiB) and pass them unchanged
to the fixture. It must not call the edit-only `compile_review` function.

Analysis uses a separately consented analysis plan/task (sections 6-7).
Results are visible structured suggestions, not hidden reasoning, instruction
execution or evidence of editing support. One result per completed analysis
task; its revision is 1. A new analysis requires a new plan/task.

`accept_analysis(owner, analysis_id, expected_instruction_revision)` atomically
requires the current instruction still at input R, exact plan/result/binding,
unexpired result, unchanged project/input bytes and current full analysis
profile. The result must have ambiguity none/low, no unresolved entries and
valid preset/change/preserve structure. In one snapshot transaction it creates
instruction R+1, applies the visible target/change/preserve fields, keeps the
original user instruction/preset, and binds input R plus output R+1.
Return of that exact R+1 on replay is allowed; never create R+2 on double click.

Medium/high ambiguity or unresolved results require a manual revision first:
no automatic acceptance. Any manual edit to reviewed fields, user instruction
or preset creates R+1 with `target_origin=manual`, `accepted_analysis=null`.
It never carries forward an old acceptance. Reference/source/profile/project
changes invalidate downstream plans even when instruction text is unchanged.

Edit provenance validation checks both immutable instruction revisions and
the analysis receipt/result/plan; analysis and edit profiles may be different.
W3-1's fixture-only `analysis_reviewed` rule stays unchanged in this packet.
W3-2 fixtures satisfy both W3-1 checks and the new provenance checks. A real
profile's reviewed-origin admission must be explicitly covered in W3-3's
reviewed adapter contract; it may not silently relabel the origin as manual.

## 5. Edit Plan

```text
EditPlan = {V, edit_plan_id, revision, binding: Binding, intent_digest,
  created_at, expires_at}
```

Validate exact W3-1 intent against trusted saved project/current profile/assets.
Compare its instruction fields to the referenced Instruction, and its source,
references, parameters, project/clip/revision to Binding. Compile the existing
literal visible instruction, store it separately, and compare exact bytes.
Omissions come only from W3-1 normalization. A recomputed plan/current profile
mismatch fails; never repair consent-bound fields in place.

Plans expire 15 minutes after creation; results expire 24 hours after creation.
Instruction history and terminal receipts do not expire automatically.
Expiry and staleness are action predicates, not mutable plan fields.

## 6. Operation-Bound Consent And Consumption (D1, D4)

```text
Consent = {V, consent_id, plan: PlanRef,
  authorized_actions: [upload?, submit], created_at, expires_at}
Submit = {V, submit_id, task_id, consent_id, plan: PlanRef,
  idempotency_key, created_at}
```

Consent expires at the earlier of plan expiry or creation+5 minutes.
`authorized_actions` is exactly `[submit]` or `[upload,submit]`; upload-only
consents are deliberately excluded from this packet. The plan digest binds
all fields in section 2, the operation and instructions/disclosures/output
policy. The current profile and instruction head, project revision and all
local source/reference hashes are revalidated before consumption.

`submit(owner, consent_id)` first checks for an existing Submit. An exact replay
returns that same task, even after expiry or later project edits, with no new
calls; cross-owner access still fails. Otherwise consume the consent by
atomically inserting Submit and initial Task in one snapshot. Unique consent
and idempotency indexes are mandatory. Consent is immutable: presence of the
one Submit is its consumption receipt, not a separately written `used_at`.

Analysis consent cannot authorize edit or vice versa. No media selection,
analysis acceptance, preset/model change or preflight creates consent.
Both `inline_post` and `separate_upload` require `[upload,submit]`; `none`
requires exactly `[submit]`. Inline media sent in POST is also a disclosure/
upload of media, not an exemption. Unknown
retention/pricing is visibly unknown; the backend invents no estimate.
Provider idempotency is not presumed from a locally generated key.

## 7. Task States And Recovery (D5)

```text
Task = {V, task_id, revision, submit_id,
  state: queued|uploading|submitted|polling|downloading|completed|failed|
    cancelled|upload_unknown|submission_unknown|interrupted,
  upload_boundary: none|possible|confirmed,
  post_boundary: not_reached|possible|confirmed,
  result_ref, cancel_requested: bool, reason_code,
  created_at, updated_at}
```

`result_ref` is null or `{kind: analysis|candidate, id, revision}`; task
operation must match kind. `reason_code` is null or existing sanitized media/
AI public error vocabulary; no provider text or new public `unknown` code.
Revisions increment on every committed change; completion requires local
result and task linkage in one snapshot. Progress percentage is nullable
and transient, not inferred as provider-confirmed.

| Event/boundary | Durable state and permitted follow-up |
| --- | --- |
| Consent consumed | queued, none/not_reached; side effects still forbidden until their boundary commit |
| Before upload callback | uploading, possible/not_reached; only after successful commit call once |
| Upload confirmed | uploading, confirmed/not_reached; in-process may next submit once |
| Before POST callback | submitted, possible or confirmed upload as applicable, possible POST; call only after successful boundary commit |
| Authenticated fixture receipt | submitted then polling/downloading, confirmed POST; handles stay in memory |
| Local result fully verified and journaled | completed with immutable result_ref |
| Proven rejection with no operation created | failed with safe code; never automatic retry |
| Ambiguous upload, no possible POST | upload_unknown |
| Ambiguous POST/polling/lost handle | submission_unknown |
| Known received output failing local validation | failed; quarantined bytes or bounded mismatch candidate, never "provider did not run" |
| Restart queued, or confirmed upload before POST | interrupted; no automatic execution |
| Restart possible upload and not_reached POST | upload_unknown |
| Restart possible/confirmed POST without durable local result | submission_unknown |
| Restart completed/failed/cancelled/unknown/interrupted | unchanged terminal state |

For `none`, queued -> submitted persists none/possible boundaries.
For `separate_upload`, the upload callback and confirmation precede POST;
possible upload cannot fall through to POST. For `inline_post`, there is no
separate upload callback: queued -> submitted atomically persists
possible/possible boundaries before the single combined callback. An
authenticated receipt then confirms both boundaries. Ambiguity is
submission_unknown, never upload_unknown, because POST may have occurred.
No fabricated upload confirmation is required before inline POST.

Before EACH new upload/POST boundary, revalidate the unexpired plan/consent,
current full profiles/policies, instruction head, project revision and
source/reference hashes, under the service lock with path leases. Failed
revalidation before any possible POST ends interrupted (or upload_unknown
if upload is uncertain); it does not grant a new attempt. Boundary commits
release locks before a callback; the committed state is its single dispatch
permit, and concurrent cancellation cannot dispatch another call. Rechecks
do not make a second Submit. Expiry after confirmed POST does not prevent
same-process polling/downloading; it only prevents new upload/submission.
No loop transitions retry upload/POST, switch provider or reconcile on restart.
Polling/download callbacks may repeat only in the same process after confirmed
POST; local fixtures bound polling to 60 attempts/10 minutes and finish unknown
on exhaustion without resubmission.

Cancellation serialized before any boundary yields cancelled. While a callback
is in flight, record cancel_requested, block further calls and settle:
upload unresolved -> upload_unknown; any possible POST without local durable
result -> submission_unknown; confirmed upload/no POST -> cancelled.
No state claims remote cancellation or no charge. Completion already committed
wins a later cancel; terminal states never regress.

Edit task creation atomically inserts its allocation record with Submit/Task:

```text
Materialization = {V, task_id, revision, candidate_id, asset_id,
  state: reserved|staging|published|quarantined|released,
  reserved_bytes, stage_identity, original_identity, manifest_identity,
  digest, byte_length, created_at, updated_at}
```

Each nullable identity is exactly `{device, inode}` encoded as 1..32 lowercase
hex digits (native file identities can exceed JSON safe-integer bounds).
Digest and byte_length are null until bounded bytes have been read and hashed;
then length is 1..512 MiB. Backend IDs derive all paths; identities are for
the stage directory and its fixed original/manifest files. Record each issued
identity before subsequent writes/publication; a crash before an identity
commit leaves an unowned quarantine, never permission to delete by name.
Publish by same-filesystem rename, not a second media copy. Retain identities
after rename to verify the resulting asset directory.

Reserve 512 MiB plus 16 KiB manifest allowance at creation. After successful
candidate publication/accounting commit, reserved_bytes becomes zero and
the measured bytes plus manifest allowance count instead. Before that commit
the reservation continues to cover published output, avoiding undercounting.
Quarantine retains its reservation until an explicit verified local cleanup;
released means issued staging is absent and reservation is zero.
Analysis tasks create no media allocation record.

A crash after bytes are published but before the local result commit leaves
them quarantined, never silently completed. Restart keeps conservative task
state and performs no network/automatic download. A failed decode/hard media
limit creates no Candidate; Materialization describes retained bytes and Task
has result_ref=null. A bounded decodable policy mismatch may create a
Candidate with disposition=mismatch and a failed Task referencing it.
Completed edit tasks require private candidates; completed analysis tasks
require AnalysisResult. Candidate acceptance later does not mutate Task.
Unknown files are not deleted; unreadable quota accounting blocks new tasks.

## 8. Output Policy And Qualification (D6)

W3-1 OutputRule labels are insufficient for acceptance. New policy exact fields:

```text
OutputPolicy = {policy_version: 1, profile_digest,
  mime_type: video/mp4|video/webm, container: mp4|webm,
  video_codec: h264|vp8|vp9, pixel_format: yuv420p,
  canvas: {width,height}, fps: {num,den},
  expected_duration_us, audio_policy: preserve_source|use_generated|silent,
  audio: null|{codec: aac|opus|vorbis, sample_rate_hz, channels},
  canvas_binding: {mode: preserve|fixed|parameterized, parameter_keys},
  evidence_level: fixture}
```

W3-2 only trusts fixture policies. MIME/container/codec combinations must
match (MP4/H.264 with null/AAC audio; WebM/VP8/VP9 with null/Opus/Vorbis).
No other streams; one video, <=one audio, no rotation; bytes <=512 MiB;
width<=1920, height<=1080; fps reduced positive rational, 1..60 inclusive,
numerator/denominator <=60000. Audio <=2 channels, rate 8000..96000.
Duration is the selected source interval, <=120 seconds. Profile rules,
parameters and policy must agree; unknown output behaviors fail preflight.
Fixed canvas comes from trusted policy; preserve equals source; parameterized
keys must exist in the normalized plan and map exactly through the trusted
fixture's declared rule. A browser cannot provide the policy or mapping.

Full bounded decode must establish actual container/codec, streams, dimensions,
frame timestamps, time base, constant frame cadence and audio facts, not just
trust filename/MIME/metadata. The existing ProbeMetadata does not prove FPS.
Keep these extra facts private in CandidateFacts; do not silently expand it.

```text
CandidateFacts = {mime_type, byte_length, duration_us, width, height,
  video_codec, pixel_format, fps: {num,den}, time_base: {num,den},
  frame_count, first_pts_us, last_frame_end_us, max_cadence_error_us,
  audio: null|{codec, sample_rate_hz, channels, channel_layout,
    duration_us, sample_count, pcm_format: f64le, pcm_digest}}
```

Use rational arithmetic; epsilon = min(2000us, ceil(one video time-base tick)).
Timestamp/cadence/start and measured duration difference must be <=epsilon;
audio/video tails must differ by <=one sample period plus epsilon.
Decode work has existing subprocess cancellation/sandbox constraints, a
120-second total wall deadline, <=7202 decoded video frames and bounded
streaming timestamp/PCM hashing (no complete raw video/audio in memory);
insufficient or unverifiable facts reject, not pass.

Qualification tolerance permits preview, not hidden retiming: automatic
project acceptance additionally requires integer decoded duration equal to
the selected duration. A near-match may be compared but cannot be accepted;
later timing normalization needs an explicit reviewed policy and user action.
No crop, scaling, FPS conversion, resampling, audio merge or frame synthesis.
Project output profile remains the existing auxiliary export profile and
does not imply candidate FPS is converted at acceptance.

`silent` requires no candidate audio. `use_generated` requires declared
audio matching the policy and explicit consent even when source has audio.
`preserve_source` requires both tracks absent, or identical canonical decoded
PCM for the selected source and candidate. Native rates/channel counts must
match; layouts are mono or stereo ordered left then right. Use the source's
first video presentation timestamp as ONE shared timeline origin and retain
every audio PTS relative to that origin. Never zero audio independently.
Select audio samples by that common media/video timeline; require continuous
coverage of the entire selected half-open interval with no gap/overlap.
Both interval endpoints must land exactly on actual native audio sample
boundaries after accounting for the relative audio start PTS. No rounding,
padding, offset shifting or resampling is permitted. Candidate video starts
at zero (within the video timing epsilon); its audio must start at the same
origin exactly and contain the same sample count. A delayed source audio
start outside the selected interval may be valid, but a delay leaving any
part of the selected interval uncovered fails. Missing PTS/layout/sample
facts reject preservation. Store sample_count for the selected comparison
interval, not the unrelated full original duration.
Canonical samples are interleaved IEEE-754 little-endian binary64: signed
integer decode samples divide by 2^(bits-1), unsigned 8-bit is centered at 128,
floating samples cast exactly to binary64; reject NaN/infinity, normalize
negative zero to positive zero. No gain/clipping/resampling/channel mixing.
Hash canonical UTF-8 JSON of `{pcm_format:"f64le", sample_rate_hz, channels,
channel_layout, sample_count}`, followed by one LF byte and the sample bytes.
Compare rate/layout/count and digest. This proves canonical decoded equality,
not bit-identical compressed streams or perceptual quality. Failure is
incompatible, not assumed preservation.
In schema-1 projects (no explicit clip audio settings), accept only when
source and candidate both have no audio. Other cases need existing explicit
schema-2 conversion first, never automatic migration.

## 9. Candidate Authorization And Acceptance (D7)

```text
Candidate = {V, candidate_id, revision, task_id, plan: PlanRef,
  asset_id, digest, facts: CandidateFacts,
  disposition: private|accepted|discarded|mismatch,
  acceptance_id, created_at, updated_at}
Acceptance = {V, acceptance_id, candidate_id, candidate_revision,
  source_project_id, source_project_revision, source_project_digest,
  plan_digest, destination_project_id, destination_snapshot_digest,
  state: prepared|completed|interrupted|conflict,
  created_at, updated_at}
```

Nullable acceptance_id becomes mandatory only for accepted candidates.
Task/plan binding supplies immutable source/reference/intent/profile lineage;
compare exact references, not only user-supplied IDs.

Add distinct internal `origin=ai_candidate` manifest admission and an
independent owner-bound candidate claim. Do not widen `derived` export rules
or fabricate export journals. The existing manifest shape otherwise remains;
claim checks candidate/task/plan linkage, output validation, digest, length,
metadata and ready state. A ready manifest alone is insufficient.
Private/mismatch candidates have ONLY a separate internal comparison-preview
permission. Ordinary `AssetService.asset`, asset listing, project saves and
exports must deny them. A trusted prepared Acceptance permits its exact
candidate ONLY inside the internal populated-fork validator for its reserved
destination. No caller-supplied flag bypasses normal project admission.
After acceptance completes, owner-bound accepted assets may be reused in
ordinary saves/exports, still with hash/claim validation. Freeze one additive
existing AssetRecord view value, `origin=ai_candidate`, for accepted assets;
no private AI record fields enter that DTO. All other existing view fields
and auth requirements stay unchanged. AI-specific preview/list routes await A0.
Discarded/quarantined assets are neither listed nor streamable through normal
asset APIs. Publication to the GenBox library is not added in W3-2.
AssetService and ingest integration are
coordinator-owned changes requiring regression tests for old claim isolation.

Stage/manifest/output paths are derived only from backend IDs. Publication
uses issued identities and the existing fsync/rename/confinement discipline.
Leases protect source/reference/candidate paths throughout validation/accept/
stream operations. Memory leases are not durable claims.

`accept_candidate(owner, candidate_id, expected_candidate_revision,
expected_project_revision)` creates ONE populated project fork, not an
accepted flag or create-empty-then-save. Exact replay returns its original
destination even if the source project has since changed. Otherwise:

1. Under exclusivity/runtime lock, verify private candidate, expected
   revisions, current project snapshot, current instruction/profile and all
   source/reference bytes, plus candidate bytes/qualification. Missing
   unrelated project assets also block a populated fork.
2. Build a complete schema-valid destination revision 1 with backend ID and
   fresh timestamps, same title/schema/output profile, retained original
   asset_refs plus candidate ref, empty candidate_refs. Preserve other clips
   and audio track. Replace the selected interval with candidate [0,duration].
   For partial clip selection, split prefix/candidate/suffix at rate 1;
   retain original clip ID on the first segment, issue fresh IDs for the
   rest, preserve contiguous starts, enforce <=20 picture clips/120 seconds.
   Schema-2 retained source segments keep audio settings; candidate copies
   source gain/mute when both have audio, otherwise null for silence or
   `{muted:false,gain_milli:1000}` for explicitly generated new audio.
3. Persist prepared Acceptance plus immutable exact destination snapshot.
   No project write if that commit is uncertain. Destination is reserved;
   ordinary project mutations for that ID are blocked until recovery settles.
4. Publish the complete destination once with a new internal ProjectStore
   populated-fork primitive using existing schema/asset/clip checks and
   `_write`. Never overwrite a different file and never nest public mutators.
5. Atomically complete Acceptance and mark candidate accepted in the AI store.
   The source project bytes and all originals remain unchanged.

Recovery runs before project writes: destination absent -> interrupted, never
auto-create; exact snapshot present -> complete receipt/candidate state;
different/corrupt destination -> conflict and no overwrite. An explicit retry
of an interrupted acceptance rechecks current source/plan/candidate bindings
and reuses the reserved destination; stale state stays conflict. Prepared
receipts cannot be discarded. Completed receipt replay wins later source edits;
if its destination is now missing/corrupt, return conflict, never recreate.
Normal later edits to an existing completed destination do not create a fork.
`source_project_digest` hashes the exact bytes from existing `schema.encode`
of the source snapshot; `destination_snapshot_digest` references the canonical
AI project_snapshot value. These are deliberately different encodings.

Discard is a CAS transition private/mismatch -> discarded and
is idempotent. Accepted/prepared candidates cannot be discarded. Retain local
bytes, lineage and tombstones; no automatic GC, remote deletion or original
deletion. Asset acceptance adds at most one candidate asset and one project.
Physical candidate allocation has a 2 GiB per-project / 8 GiB per-root cap,
including quarantines and staging reservations; at most one nonterminal task
per project. Use section 7 allocation records; reject capacity exhaustion
before edit task creation. Count unpublished/orphan bytes conservatively,
and never erase them to satisfy a quota. Cancel/failure releases a reservation
only after issued staging cleanup is verified; otherwise it remains counted.

## 10. Service Ports, Errors And Route Gate (D8)

Internal ports receive owner context from trusted service wiring, never raw
browser identity. Coordinator freezes these names/signatures before parallel
implementation:

```text
save_instruction(owner, project_id, expected_head_revision, fields)
plan_analysis(owner, instruction_ref, profile_id, parameter_values, selection)
accept_analysis(owner, analysis_id, expected_instruction_revision)
plan_edit(owner, instruction_ref, profile_id, parameter_values, selection, audio_policy)
grant_consent(owner, plan_ref, authorized_actions)
submit(owner, consent_id)
cancel(owner, task_id)
get_task(owner, task_id)
preview_candidate(owner, candidate_id)
accept_candidate(owner, candidate_id, expected_candidate_revision, expected_project_revision)
discard_candidate(owner, candidate_id, expected_candidate_revision)
recover(owner)
```

`selection` is exactly `{project_id, expected_project_revision, clip_id,
source: Source, references: Reference[]}`. Creation uses expected head 0;
updates require the current positive revision. Plan IDs are new per preflight
(revision 1), never mutated. ID/version syntax must be checked before lookup.
`save_instruction` fields are exactly `{instruction_id, clip_id, preset_id,
user_instruction, target_description, changes, preserve, unresolved}`:
instruction_id is null for creation and a backend-issued existing ID for
updates. This command is always manual; backend sets target_origin and
accepted_analysis as section 4 specifies. Caller cannot set IDs on creation,
timestamps, provenance or revisions. `instruction_ref` is exactly
InstructionRef; lookup resolves its owner/project/clip before use.
Results are typed internal records, not raw exception/provider responses.

Use existing `invalid_request`, `unsupported_capability`, `conflict`,
`not_found`, `disk_space`, `cleanup_pending`, `internal` mappings as applicable;
unknown outcomes are task states. No raw exception text/tracebacks in ordinary
logs/status. No public route or credential handling is introduced here.

After local W3-2 acceptance, a mandatory **W3-2 API gate** freezes authenticated
routes, request/response/error envelopes, browser-visible review/disclosure,
candidate streaming and CSRF/auth tests. That is a separate proposal requiring
approval before route implementation. W3-4 depends on that API implementation,
not an assumption that this document already supplies routes.

## 11. Decision Closure And Evidence

| Prior item | Proposed resolution |
| --- | --- |
| D1 | Whole operation-bound plan digest; distinct analysis/edit consent; sections 4-6 |
| D2 | Atomic input R -> reviewed R+1; manual edits clear provenance; section 4 |
| D3 | Separate values with independent budgets; whole-profile/plan hashes; section 2 |
| D4 | Existing OS lease, bounded project snapshot, atomic consume/create; section 3 |
| D5 | Upload/POST uncertainty, terminal immutability and conservative cancellation; section 7 |
| D6 | Exact trusted output policy plus decoded timing/audio facts; section 8 |
| D7 | Separate candidate origin/claim, journaled populated fork, retained originals; section 9 |
| D8 | Internal service ports, owned execution waves and later explicit API gate; section 10 |

Local code review on 2026-09-20 (not runtime verification):
`runtime.py`, `assets.py`, `projects/store.py`, `projects/schema.py`,
`media/ingest.py`, `media/models.py`, `exports.py`, `export_records.py`,
`render/metadata.py`, `ai/contracts.py`, `ai/intents.py`.
Current derived export claim does not authorize arbitrary cloud output;
project create/save is not an atomic populated fork; candidate_refs must stay
empty. This proposal approves none of those changes until the user accepts it.

Required tests and review receipts are in the execution packet. No new test
run, runtime implementation, live API verification or user approval is claimed.

### Independent Review Receipt

2026-09-20: rc1/rc2 required revision. Findings addressed in rc3 include
preview/project-admission separation, inline versus separate upload, analysis
compilation, derived disclosure hashing, exact materialization/quota records,
invalid-output shape, per-boundary revalidation, settlement capacity and
shared-timeline PCM comparison.

Final read-only rc3 recheck found no remaining P1/P2 blockers in its scoped
review and judged the packet ready for explicit implementation approval.
This is documentation readiness only, not runtime verification, user approval
or live-call permission. Lower-severity or implementation-discovered issues
remain subject to ordinary review; no guarantee of defect-free code is implied.
