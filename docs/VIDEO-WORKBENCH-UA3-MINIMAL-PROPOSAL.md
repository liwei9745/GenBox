# UA-3: Narrow Real-Edit Handoff Proposal

Revision 0.1, 2026-09-22. **UA-3a-c offline implementation approved; live
requests and production activation remain unapproved.** Worktree:
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`; parent `8e16162`.
W3-3 remains PARTIAL, W3-4 offline UI is accepted, and W3-5 is an offline
preflight rather than a live-model acceptance. The default profile registry
must remain empty. This proposal does not reopen UA-1/UA-2 or the completed
W3-4 regression.

## 1. User path and evidence level

| Step | Actual state | Remaining gate |
| --- | --- | --- |
| Save prompt/preset, target, change/preserve list and source interval | Implemented W3-4 UI/API; manual provenance and dirty-project protection | None for the existing offline path |
| Analyze, review, manually change or explicitly accept a suggestion | Existing analysis/consent/history/accept records; fixture and controlled-analysis code tested offline | A real understanding result, provenance and semantic quality are not accepted online; manual change remains manual |
| Independently plan and consent to editing | Existing edit plan, profile/parameter preflight, PlanRef digest, revalidation and consent APIs; synthetic browser workflow tested | No qualified, enabled real edit profile; `analysis_reviewed` with non-fixture edit evidence is deliberately rejected |
| Submit/reconcile and receive video | Existing durable task boundaries, private candidate verification and synthetic comparison | W3-5 Files/Interactions path is isolated; no real output, fee, cleanup or browser live proof |
| Compare and accept/discard | Authenticated bounded private preview; explicit accept creates a new project and preserves the source project; discard is recorded | Real output must pass decode, timing, canvas, codec, audio and ownership checks; visual edit quality still needs human review |

The offline UI and fixture results are usable today. They do not mean a real
model edited a video. `accept_analysis` creates an `analysis_reviewed`
instruction only after fresh source/profile checks, low/no ambiguity and no
unresolved items. It **does not** grant edit consent, change the original
project, or turn manual edits into model results. `plan_edit` performs a new
source/revision/profile preflight; a later independent edit consent is needed.

## 2. One edit candidate and official evidence

Select **Google `gemini-omni-1.1-flash`** only, not the Gemini understanding
model, Veo or the legacy `providers/google_video.py` image-input route. Google
documents uploaded-video editing through Files upload/get followed by
`POST /v1beta/interactions` with a video URI and text; its raw REST result
locates a video item in `steps[].model_output.content[]` and may contain MP4
inline data or a Google Files URI. The SDK convenience `output_video` is not a
raw REST field. Uploaded video for editing is limited to <=10 seconds by the
official guide and is unavailable for this operation in EEA, Switzerland and
the UK; account/region eligibility must be checked separately. Sources,
accessed 2026-09-22: [Omni edit guide](https://ai.google.dev/gemini-api/docs/omni),
[Files API](https://ai.google.dev/gemini-api/docs/files),
[File resource](https://ai.google.dev/api/files),
[Interactions](https://ai.google.dev/gemini-api/docs/interactions-overview),
[pricing](https://ai.google.dev/gemini-api/docs/pricing).

| Question | Documented vs local acceptance |
| --- | --- |
| Input readiness | Files `PROCESSING` is unusable, `ACTIVE` is usable, `FAILED` rejects. W3-5 offline code requires an exact owned `ACTIVE` upload before one submit. The first scope remains a complete owned silent H.264 MP4 <=10s; do not upload an entire long source or auto-package a selected subrange. The UA-2 8 MiB cap is an understanding boundary, not silently a new edit profile limit. |
| Result/status | Inline MP4 or URI from the initial completed Interactions response; URI result must become `ACTIVE` before bounded download. With `store=false`, `background=false`, `stream=false`, no GET-based recovery of an unstored submission is promised. Unknown submit/response remains terminal for that attempt; read local records, never POST again. |
| Cleanup/retention | Files API supports deletion of the precisely owned uploaded input; files otherwise expire after 48h. W3-5 has a single bounded delete and `cleanup_pending` on failure/unknown identity. That is not proof of remote erasure; generated output URI cleanup ownership is not established. `store=false` opts out of Interaction object storage and prevents multi-turn, but does not prove zero provider logs or zero retention. Account/region data terms must be reviewed before upload. |
| Output acceptance | Official example shows `video/mp4`, aspect ratios 16:9/9:16 and resolution options with 720p default; it does **not** guarantee this source's exact duration, canvas, frame rate, codec/pixel format or no audio. Local candidate acceptance must probe and fully decode exact bytes and enforce the preflight output policy. Mismatched but decodable output may remain private for comparison, never adoptable. |
| Audio | Google's guide says an audio track is generated by default and does not promise silent output merely because the prompt asks. A source with audio plus `preserve_source` remains subject to strict decoded PCM/layout/count/timeline equality. No stripping, mixing, resampling, policy downgrade or prompt-only substitution. Until a model output passes the requested policy, mark it unavailable for adoption. First trial, if separately authorized, is silent input and `audio_policy=silent`; a generated audio stream fails that policy. |

The isolated W3-5 implementation and MockTransport tests establish local
bounded parsing, readiness, one submit, URI/inline receiving and owned input
cleanup, **not** Google live compatibility, generated silence, edit quality or
retention compliance. It does not register a Provider or attach the live path
to normal W3-4 submission.

## 3. Minimal UA-3 contract change approved for offline implementation

**UA-3a, narrowly scoped edit eligibility.** In `intents.validate_intent_fields`
and `AIWorkflow._profile`/record-policy validation, allow a non-fixture
`analysis_reviewed` instruction only for one explicitly allowlisted qualified
real-edit profile and an accepted real-analysis provenance that survives
`_reviewed_context` source, references, digest, owner, revision, profile and
current-context revalidation. The analysis result expiry is checked at the
acceptance boundary; the existing edit-plan path intentionally revalidates
the accepted provenance with `expiry=False`. Do not globally remove fixture-only edit admission,
demote the origin to manual, broaden the evidence enum, or modify DTO fields.
Existing fixture histories must remain readable, and old isolated roots must
not be silently migrated to an incompatible binary. This is a **semantic
contract revision requiring user approval** even if the record shape stays
unchanged. If existing records cannot prove the real origin level, stop and
submit the smallest explicit provenance proposal instead of guessing.

**UA-3b, independent edit boundary.** Reuse existing edit-plan/consent/task
records and private candidate APIs. Bind exactly the saved instruction and
reviewed target, source bytes/digest and full interval, references (none for
first candidate), output/audio policy, adapter/model/revision, disclosure and
plan digest. A change to prompt, source interval, parameters, project revision
or capability invalidates the old plan/consent. Acceptance of analysis alone
never issues a new edit consent. Persist the possible-upload/submit boundary
before any client factory; all injection points obey the same one-attempt
journal and permit. No automatic retry, model fallback or resubmission after
disconnect/restart. Candidate bytes enter only the authenticated private
area; preview never adopts. Explicit candidate acceptance creates a new
project, keeping the source project unchanged; discard does not publish.

**UA-3c, output and data boundary.** Reuse the existing candidate validator
for full decode, duration/timing/fps/canvas/codec and strict audio policy;
no new audio processing. A mismatched but decodable candidate can be compared
privately but cannot be accepted. Cleanup has its own pending/failure state;
task completion cannot imply deletion. No remote handle, private URI, prompt,
Key or raw response enters browser/history/log/ordinary error. Keep normal
profiles empty until a separate production enablement decision.

Do not reinterpret the earlier W3-3 approval as approval of UA-3a or live
activation. No new DTO, parallel task store, dependency or public API is
proposed. If those become necessary, pause that part and submit a revision.

## 4. Cost gate decision

Google's standard price card lists `gemini-omni-1.1-flash` paid input at
$1.50/1M tokens across text/image/video/audio, output at $9/1M text and
$17.50/1M video tokens including thinking; its 720p equivalence is about
$0.10/s. These are **official published prices**, not a worst-case bill for
the specific input/output. The generated duration, resolution and any other
billed output must have a defensible maximum before a worst-case estimate can
be accepted. W3-5's independent $5 code cap and `verified` flags are
declarations/attempt limits, not authenticated bills or a dollar hard stop.
An account spend cap may be delayed/estimated and shared with other traffic;
ordinary budget alerts are not a guaranteed invoice ceiling. No evidence for
an effective <=$5 hard stop, account scope, remaining budget, other consumers
or overshoot bound is present. **The current gate therefore rejects live
authorization.** Do not set `verified=true` merely to pass tests.

Decision requested only if the account cannot meet the current hard-stop
criterion: (A) retain fail-closed live blocking (recommended); or (B) submit a
separate, explicit risk/contract revision stating a bounded-request exposure
and possible bill over $5, with account controls and human authorization.
Option B is not approved here and is not a technical $5 guarantee. This
proposal does not build billing infrastructure or alter W3-5's gate.

## 5. Shortest delivery order and approval points

1. **After UA-3a-c offline approval:** implement only the narrow real-edit
   provenance/admission and existing API handoff in an isolated root using
   synthetic values. Test stale analysis, edit-profile mismatch, consent
   separation, exact source/compiled instruction, one factory/submit, restart
   unknown, private output, mismatch/strict audio rejection, accept/discard
   and unchanged source project. Run focused API/browser tests, then freeze
   and run one full regression. No Key, upload or real request.
2. **External evidence gate:** separately substantiate exact account/region,
   current model and REST/Files behavior, output bounds and privacy/cleanup,
   price categories plus worst-case estimate, and enforceable account control.
   UA-2 real understanding quality/provenance is a separate prerequisite for
   claiming a real prompt-to-edit chain. Continue to reject unsupported
   subranges or source audio without a separately approved contract.
3. **One live edit trial, only by fresh exact authorization:** specify one
   nonsensitive, owned silent complete short clip/hash, one model/account,
   one logical Files upload (resumable start/finalize) and one Interactions
   submit, budget and cleanup behavior,
   plus server-only credential access. Receive privately, qualify output,
   compare; never auto-adopt/publish/retry. Report actual billing separately
   from application counters. Production registration remains a later gate.

**Approval recorded:** UA-3a-c as an isolated *offline-only* semantic contract
and test package; see `VIDEO-WORKBENCH-UA3-OFFLINE-EVIDENCE.md`. No live call,
real Key, private upload, fee or Provider enablement was approved or performed.
The account/risk decision and exact live attempt require their own future
approvals. The existing strict `preserve_source` and all audio policies remain
unchanged.

## Recovery

Start with `git status --short --branch` and HEAD in the named worktree, then
read this proposal, `VIDEO-WORKBENCH-UA3-OFFLINE-EVIDENCE.md` and current
STATUS. UA-3a-c offline work is complete; do not repeat it or its full
regression. Preserve four untracked `tmp-debug-media*` directories. Any real
attempt, credential access, upload, fee, Provider activation, push or release
requires a new explicit authorization.
