# W3-2 A0: Private AI Workflow API Proposal

Revision: 0.2. Date: 2026-09-20. Status: APPROVED LOCAL CONTRACT; A1 P1/P2/P3
IMPLEMENTED LOCALLY.

UA-2a-d amendment approved 2026-09-22, restricted offline implementation only:
`execution_mode` additionally admits `controlled_live` for the allowlisted
non-fixture understanding profile on an explicitly isolated service. Profile
evidence remains visible per item; a mixed list uses controlled_live if any
controlled profile exists, and each plan discloses its own mode. This is an
execution classification, not actual-call or billing evidence. No permit route,
credential route or default profile is added. The ordinary browser submission
entry stays disabled for controlled mode; separately authorized server tooling
is required. Analysis review labels use the bound plan, not a hardcoded fixture
label. Edit admission remains unchanged.

This document completes the route gate in section 10 of
[W3-2 contract 1.0-rc3](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md).
It defines a local authenticated API over the accepted visual-local core.
A1 P1 read/review routes, the bounded fixture-only P2 dispatcher, and P3
candidate metadata/byte/adoption routes are implemented locally with the
required targeted safety coverage. Nothing here enables a model or establishes
live AI quality.
The subsequent local approval covers clauses A1/A2/A3 below, not a live
adapter, browser UI, public exposure or release authorization.

## 1. Scope And Approval

The approved local clauses are:

- **A1: Authenticated workflow and explicit review.** Add the exact routes,
  bounded requests and field-whitelisted responses below. Separate analysis
  consent, target review and edit consent remain mandatory. A user may also
  save a manually reviewed target under the existing manual provenance rules.
- **A2: Offline execution and recovery.** Add a bounded service-owned executor
  for explicitly injected synthetic fixtures, durable-submit reconciliation
  and refresh discovery. Default application registries remain empty. No
  endpoint accepts a provider URL, callback, credential, owner or network
  configuration. No real adapter is activated.
- **A3: Private candidate preview and adoption.** Add independently authorized
  candidate byte streaming and projected comparison data. Acceptance continues
  to create a populated new project; discard retains bytes. Ordinary asset
  access cannot bypass candidate acceptance.

No persisted record schema, strict `preserve_source`, timing, upload consent,
audio composition or audio processing change is proposed. The initial API
only admits edit plans with `audio_policy: "silent"`; this is a transport
scope restriction, not reinterpretation or removal of internal audio policies.
An existing non-silent plan cannot obtain new execution consent through these
routes. The dispatcher also rechecks the bound output policy's
`audio_policy == "silent"` before every **new** submission admission,
including a consent created by an older/internal caller. A consumed consent
replay returns its existing durable task without a new dispatch. Existing
history remains readable and cancellable; candidate adoption
is delegated to the unchanged qualified core, not silently downgraded.

Excluded: AI-first UI implementation, network adapters, real/private uploads,
paid calls, dependency installation, public deployment, push and release.
The first acceptance is **offline API integration**, not online editing.

## 2. Existing Foundations And Missing Work

Code inspection at `eaa9fea`:

- `video_workbench/api.py`: authenticated route class, fixed workspace owner,
  mutation-origin checks, bounded JSON, error envelope and leased byte ranges.
- `ai/lifecycle.py`: durable instruction/plan/consent/submit/task services;
  `submit` creates a queued record but does not execute it.
- `ai/runner.py`: explicit fixture callbacks; cancellation/uncertain boundaries;
  no application scheduler or real transport.
- `ai/candidates.py`: private candidate metadata, verified claims and journaled
  acceptance. `preview_candidate` alone does not verify/open media bytes.
- `assets.py`: shutdown checks active AI tasks, but does not yet own/signal/join
  an AI executor. An API must not abandon a runner when an HTTP request ends.

The remaining gaps require additional implementation and tests. Reusing internal
records verbatim, putting `AIRunner.run` on an unowned HTTP background task,
or authorizing media once and reopening its pathname are not acceptable.

## 3. Wire Rules

Prefix: `/api/video-workbench/ai`. JSON responses have
`Cache-Control: private, no-store`; success bodies use the named DTO directly.
All routes use the existing `X-Admin-Key` guard and trusted `WORKSPACE_OWNER`.
Missing server key fails closed. Mutations require the existing same/trusted
Origin or Referer and reject cross-site requests before parsing or staging.
DEV alone is not identity; the isolated loopback lab's existing guarded
identity injection is the only existing no-login exception.

Reject query parameters on every new route, unknown/duplicate JSON fields,
nonfinite values, invalid IDs, booleans as integers and excessive nesting.
POST requires `application/json`; GET has no request body. Integer timestamps
are microseconds where named `_us`; wall times use existing ISO timestamps.
IDs, text/list limits and nested Change/Preserve/parameter validation inherit
the accepted W3-1/W3-2 validators. No arbitrary dictionaries beyond validated
parameter values. Envelope limits below do not enlarge the 64 KiB record limit.
Errors retain `{error:{code,stage,message,retryable,field}}` with safe enums
and existing HTTP mapping; no exception/provider text. For executor shutdown
or saturation use `conflict`/409, stage `submit`, field `task`, retryable true.
Never return a successful task body when commit outcome cannot be established.

No credentials, prompts or media payloads in URLs or ordinary access/error
logs. Dynamic identifiers must not be logged in new AI diagnostics; use route
templates and bounded event/reason codes. Review bodies must not be logged.
No browser storage of administrator credentials.

## 4. Exact Routes

`{id}` means a validated backend-issued identity of the indicated kind.
All successful statuses are 200 unless stated otherwise. Body keys are exact.

| Method/path | Request and byte cap | Response |
| --- | --- | --- |
| GET `/profiles` | None | `{profiles: ProfileView[], execution_mode: "offline_fixture"|"controlled_live"|"unavailable"}` |
| POST `/projects/{project_id}/instructions` | `{expected_head_revision, fields}`; 128 KiB | InstructionView |
| GET `/projects/{project_id}/instructions/{instruction_id}` | None | Current InstructionView |
| POST `/analysis-plans` | `{instruction_ref, profile_id, parameter_values, selection}`; 128 KiB | PlanReview |
| POST `/edit-plans` | Same plus `audio_policy: "silent"`; 128 KiB | PlanReview |
| GET `/plans/{operation}/{plan_id}` | None; operation is `analysis` or `edit` | PlanReview |
| POST `/consents` | `{plan_ref, authorized_actions}`; 4 KiB | ConsentView |
| POST `/submissions` | `{consent_id}`; 4 KiB | TaskView; 202 nonterminal, 200 terminal replay |
| GET `/tasks/{task_id}` | None | TaskView |
| POST `/tasks/{task_id}/cancel` | `{}`; 1 KiB | TaskView |
| GET `/analyses/{analysis_id}/result` | None | AnalysisReview; not_found until a result exists |
| POST `/analyses/{analysis_id}/accept` | `{expected_instruction_revision}`; 1 KiB | InstructionView |
| POST `/projects/{project_id}/history` | `{kind, cursor, limit}`; 4 KiB | HistoryPage |
| GET `/candidates/{candidate_id}` | None | CandidateView |
| GET `/candidates/{candidate_id}/content` | None; optional single Range header | Bytes, 200/206/416 under section 7 |
| POST `/candidates/{candidate_id}/accept` | `{expected_candidate_revision, expected_project_revision}`; 1 KiB | AdoptionView |
| POST `/candidates/{candidate_id}/discard` | `{expected_candidate_revision}`; 1 KiB | CandidateView |

Instruction `fields` and `instruction_ref` are exactly the existing section-10
service types. `selection` is `{project_id, expected_project_revision, clip_id,
source:{asset_id,source_in_us,source_out_us}, references:[{asset_id,role}]}`.
The server resolves digests from authorized immutable assets under the same
trusted selection validation used by plan creation. Browser-supplied digests,
paths, remote URLs or ownership assertions are not accepted. Core plans still
bind exact digests; this wire projection does not relax stale-source checks.
Route project, instruction project and clip must agree.

`plan_ref` is exactly the existing `{operation,plan_id,revision,digest}`:
the digest is an opaque exact-plan comparison token, not authority.
Consent actions are exactly `["submit"]` for no-media delivery or
`["upload","submit"]` otherwise; no analysis consent authorizes editing.
Expiry and binding validation occur again on grant, submit and runner boundary.

## 5. Response Whitelists And Disclosure

All DTOs below have exactly the named fields. Nullable values are explicit.
Never spread internal store/record/value dictionaries into a response.

- **InstructionView:** `instruction_id, revision, project_id, clip_id,
  preset_id, user_instruction, target_description, changes, preserve,
  unresolved, target_origin, created_at`. No raw accepted-analysis record.
- **ProfileView:** `profile_id, provider_id, model_id, operation,
  capability_revision, readiness, unavailable_reason, parameters, input_rules,
  output_rule, disclosure, evidence_level`. The nested fields use the validated
  existing public capability types, except evidence references are omitted
  from ParameterRule and represented only by `evidence_level`. No endpoint,
  adapter configuration, transport policy or raw evidence object.
  Only explicitly injected eligible fixtures are listed for this packet;
  empty production registry returns `profiles: []`, mode `unavailable`.
- **PlanReview:** `plan_ref, instruction, selection, profile, parameter_values,
  provider_omissions, compiled_instruction, audio_policy, disclosure,
  expected_output, authorized_actions, created_at, expires_at`.
  `instruction` is InstructionView,
  `selection` uses the digest-free request type, `profile` is ProfileView,
  audio policy is null for analysis. Values come from the immutable plan's
  bound snapshot, never recomputed from a changed current instruction.
- **ExpectedOutput:** digest-free projection of the immutable output policy:
  `{mime_type, container, video_codec, pixel_format, width, height,
  fps_num, fps_den, expected_duration_us, audio_policy, audio_mode}`.
  `audio_mode` is the validated output-policy audio behavior; it does not
  authorize source-audio composition. `expected_output` is null for analysis.
  The same exact projection is returned by CandidateView as `expected`, so the
  client can compare numeric expectations without receiving policy digests or
  private provider metadata.
- **Disclosure:** existing validated disclosure fields plus
  `media_delivery, source_audio_may_be_uploaded, execution_mode`.
  Derive them from the bound profile and transport policy. A silent output
  is never described as audio stripping or as avoiding source audio upload.
  Keep unknown retention/pricing explicit; fixture status is conspicuous.
  Do not persist this additional projection or change consent hash semantics.
- **ConsentView:** `consent_id, plan_ref, authorized_actions, created_at,
  expires_at, task_id`. `task_id` is null until consumed; resolve it from the
  durable submit relation, not a second mutable receipt.
- **TaskView:** `task_id, revision, project_id, operation, state,
  cancel_requested, reason_code, result, created_at, updated_at`.
  `result` is null, `{kind:"analysis",analysis_id}` or
  `{kind:"candidate",candidate_id}`. States are exactly existing task states.
  No raw submit ID, idempotency key, boundary receipt, provider handle,
  compiled text, URL, digest or exception. Do not invent percentage progress.
- **AnalysisReview:** `analysis_id, result_revision, task_id, plan_ref,
  input_instruction_revision, target_description, ambiguity, changes,
  preserve, unresolved, created_at, expires_at`. Medium/high ambiguity,
  unresolved fields and stale provenance remain unacceptably reviewed until
  the existing explicit manual correction/new-plan path resolves them.
- **CandidateView:** `candidate_id, revision, task_id, disposition,
  source_project_id, source_project_revision, source_interval, actual,
  expected, mismatch_codes, preview_available, destination_project_id,
  created_at, updated_at`. `source_interval` is `{source_in_us,source_out_us}`;
  `actual` is `{mime_type,video_codec,width,height,fps_num,fps_den,duration_us,
  byte_length,has_audio}` from admitted facts. `expected` is
  ExpectedOutput, projected from the bound validated policy.
  `mismatch_codes` uses only existing safe validator codes; if details are
  unavailable use `["output_mismatch"]`, never speculate about visual quality.
  `preview_available` is true only for private/mismatch dispositions, subject
  to byte authorization on access. Destination is null until an accepted
  receipt exists. No asset ID, private manifest, path, source/PCM digest or
  internal claim. Accepted candidates open their destination project.
- **AdoptionView:** `candidate_id, candidate_revision, destination_project_id,
  destination_project_revision`. Resolve from the completed acceptance and
  returned destination; no automatic library publication/export/deletion.
- **HistoryPage:** `store_revision, items, next_cursor`. `kind` is
  `instructions|plans|consents|tasks|analyses|candidates`. History items are
  compact identities, not full review objects: `{id,revision,created_at}`.
  `revision` is the actual record revision, result_revision for analyses,
  and 1 for immutable consents. Instructions list heads only; plans include
  `{operation}` in addition to these fields. Fetch full views on explicit open.
  Add GET `/consents/{consent_id}` returning ConsentView to reconcile history.

Sensitive prompt/target text belongs only in authenticated explicit review,
not task/status/list responses. Render as text in the later UI, not HTML.
History pages have required `limit` integer 1..50 and nullable `cursor`.
Cursor is a validated bounded opaque encoding of project, kind,
store_revision and last sort key `(created_at,id)`; it is not authorization.
Mismatch/stale revision returns conflict; restart listing with null cursor.
Bound decoding to 1 KiB; verify all cursor fields and ownership on every call.
Results are sorted ascending. Snapshot quota remains the upper bound.

## 6. Executor, Retry And Restart

No browser-triggered registry mutation. An explicit test/lab factory injects
the existing FixtureCallbacks and matching profiles/policies; normal app
startup does not construct an executable fixture or provider adapter.

Use a service-owned dispatcher with at most two admitted running/starting
tasks per media root, no unbounded in-memory queue, and the existing one
nonterminal task per project. Reserve an execution slot before a new durable
submit. Under coordinated locks, determine whether consent was already
consumed; replay returns its same durable task without taking a new slot or
starting a second runner. A narrow internal created/replayed result may be
added without changing stored records or the external TaskView.

Only a successfully confirmed new commit receives the current process's
dispatch permit. Commit uncertainty, lost worker start or process restart
never licenses POST replay. Failure to start after a known new commit settles
the untouched queued task to interrupted through the existing lifecycle;
unknown commit state is reconciled from storage, not guessed. Duplicate HTTP
requests, cancelled requests and lost responses do not duplicate callbacks.
Request disconnect after durable admission does not cancel the owned worker.
Cancellation remains an explicit command.

HTTP work does not block the event loop; service-owned worker registration,
slot release and shutdown use finally blocks and consistent lock ordering.
Shutdown first closes admission, then requests lifecycle cancellation for
owned tasks and joins workers outside the runtime lock with a bounded wait.
If callbacks do not return, retain the OS store lock and report cleanup_pending;
do not pretend Python threads were forcibly stopped. Keep the existing
60-poll/600-second runner limits; these are not a timeout on blocked callbacks.
Offline tests include a callback released after shutdown timeout.

Startup invokes existing recovery before discovery or writes. Queued work
without a live permit becomes interrupted; upload/POST uncertainty remains
upload_unknown/submission_unknown. Refresh only reads history/tasks/consents.
Neither restart nor polling automatically resubmits, regenerates consent or
creates an acceptance destination. A deliberate new attempt requires a fresh
review/plan/consent. Existing exact acceptance replay reuses its destination.

## 7. Candidate Byte Authorization

Do not redirect to external URLs or return file paths, temporary auth URLs,
cookies or a public candidate asset URL. A separate candidate-authorized
service method must:

1. Validate owner and candidate identity/disposition under the runtime lock.
   Only private/mismatch claims may use this preview route. Discarded,
   accepted, corrupt, wrong-owner and orphan claims fail closed.
2. Verify the native manifest, issued identities, byte length and digest.
   Acquire a runtime lease and a confined non-link file handle. Verify/hash
   the exact opened handle against the claim before serving any bytes.
   Path reopens or manifest metadata alone cannot authorize a different file.
3. Stream from that same handle with idempotent close/release on normal finish,
   Range error, exception and disconnect before/after the first chunk.
   Keep no-store headers on errors including 416. Support only the existing
   single-range semantics; no multipart Range, ETag or shared caching.

The authorization/open step linearizes against accept/discard. A stream
authorized first may finish using its retained lease; a new open after
accept/discard is denied. These operations do not physically delete bytes.
Tests must cover handle/path swaps, concurrent state transitions and release.
No proxy/transcode/thumbnail generation is added in A1.

Later browser integration uses authenticated fetch and memory-only object URLs,
not `<video src>` with a key in the URL. The existing 64 MiB browser fetch cap
must remain explicit: larger valid candidates are not marked invalid or
truncated, but inline browser preview is unavailable until a separately scoped
bounded playback design is approved. API Range tests do not prove that later
browser playback. No UI completion is claimed in this packet.

## 8. A1 Implementation Packets And Acceptance

One coordinator owns shared wiring; reuse one independent read-only reviewer.
No new agent tree. Do not redo accepted decoder/export/process tests unless
the changed path requires their regression coverage.

| Packet | Deliverable | Required new evidence |
| --- | --- | --- |
| P1 | DTOs, exact read/review/consent routes and bounded discovery | Auth/CSRF/DEV, duplicate/unknown keys, caps, wrong owner, stale plan/cursor, explicit review privacy, no internal dictionary leakage |
| P2 | Owned offline executor, submission and cancellation routes | Two-slot bound, concurrent replay, commit/start failure, disconnect, saturation, shutdown timeout, process restart, zero duplicate callbacks |
| P3 | Candidate metadata/bytes/accept/discard routes | Same-handle digest/identity, Range/416/early disconnect, discard/open race, private asset bypass rejection, populated fork and exact replay |
| P4 | Frozen integration and independent review | Synthetic HTTP analysis -> reviewed target -> edit -> candidate comparison/preview -> explicit adoption; refresh and real-process restart; source unchanged; sanitized diagnostics; whole-repo regression |

Use existing test tools and native synthetic fixtures only. Deny network in
fixture tests and assert callback counts; no real provider keys or personal
media. Targeted suites per packet, full
`python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning`
only after production/test source freeze. Record exact source, commands,
counts, unrun cases and failures; offline mocks are not online completion.

After A1 offline acceptance, next gate is W3-3 provider contract qualification,
then W3-4 AI-first UI. Live model/input/privacy/cost approval remains W3-5.

## 9. Review And Checkpoint

Independent review: revision 0.1 found two P2 gaps; revision 0.2 adds the
legacy non-silent consent admission check and freezes the exact expected-output
projection. P1/P2/P3 implementation and focused evidence are recorded in
`docs/STATUS.md`; the P3 matrix includes HTTP adoption/replay, Range/416,
private-bypass, handle/path-swap and discard/open linearization coverage.
Existing accepted source `447a39b` remains unchanged; its 3662-pass run is
historical evidence, not an A1 API test result. P4 now has a local synthetic
HTTP closed-loop test and a same-root service rebuild readback. The subsequent
`facecec` checkpoint adds real-interpreter HTTP readbacks and reviewed worker
ownership fixes, passing 3694 tests. Test-only checkpoint `963e6ad` closes the
five remaining dispatcher/HTTP gaps in focused runs and independent static
review. Final frozen-source full regression passed 3701 tests in 2073.53s,
with no failures/skips, completing A1 offline acceptance. Exact results and
limitations in `VIDEO-WORKBENCH-A1-FREEZE-REVIEW.md` control acceptance.

Resume only in `GenBox-wb1-20260918`. Read STATUS, this proposal and the
visual-local L5 evidence. Preserve four untracked `tmp-debug-media*` folders.
Do not implement live providers, browser UI, or public API exposure from this
local contract. Those remain separately gated by W3-3 through W3-5.
