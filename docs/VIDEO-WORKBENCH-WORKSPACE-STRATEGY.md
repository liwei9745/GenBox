# GenBox Video Workbench Workspace Strategy

Date: 2026-09-23. Status: local workspace shell implemented and browser-tested;
live-model behavior remains a separate gate.

## Product Decision

GenBox uses one video project, one task history and one candidate set with five
switchable workspace presets. A workspace changes panel arrangement and
visibility only. It never creates another project, submits a task, changes a
model, accepts a candidate or grants cloud consent.

`A1` is the default workspace:

| Workspace | Primary job | Visible emphasis |
| --- | --- | --- |
| A1 Edit | Daily prompt-driven editing | Asset/context rail, large preview, AI edit inspector |
| A2 Inspect | Check source and project facts | Full-width preview, on-demand project properties, AI inspector |
| D1 Storyboard | Organize shots and source ranges | Asset rail, preview, expanded manual timeline |
| D2 Compare | Review private candidates | Original/candidate surface and task/candidate records |
| E1 Progressive | Guide a new user | Prepare source, describe/preflight, review result as separate tasks |

The workspace bar follows the familiar professional-editor model used by
Premiere, Resolve and Final Cut: high-level activity presets share the same
document state. GenBox does not copy their manual-edit complexity; its primary
workflow remains AI-first.

## Implemented Local Boundary

- `A1` is the first-use default; a validated local UI preference remembers the
  last chosen workspace.
- Five toolbar choices switch immediately without a backend request.
- Per-workspace AI-panel width and main-stage height are kept as bounded,
  non-sensitive browser UI preferences.
- Pointer drag, arrow-key adjustment and double-click reset are available on
  desktop Splitters. The medium and narrow layouts remove Splitters when the
  preview would become too small.
- Prompt and target text areas are vertically resizable. Provider parameters
  stay in a separate bottom disclosure and appear only when a profile declares
  them.
- `E1` exposes three task tabs without changing the underlying source,
  instruction, consent, task or candidate records.
- Existing asset, project, interval, analysis, consent, history, task,
  candidate, accept and discard APIs are unchanged.
- The preview stage now fills the media work area allocated by the main
  Splitter. The desktop media section uses a bounded stage overlay so the
  native `details` disclosure wrapper cannot leave a blank lower band. Loaded
  media remains `object-fit: contain`; the stage is not a crop or edit.
- A2 is preview-first: its existing property inspector is hidden from the
  default preview view and exposed through the existing panel switch. This
  keeps source/project facts available without permanently taking a preview
  column. At narrow widths the established panel switcher remains the fallback.
- The empty preview state uses a restrained media outline and the existing
  local import/library flows. It does not add a new API, upload path or
  implicit selection.
- A local inspection viewport provides fit, 1:1, continuous 100%-800% zoom and
  a click-set zoom anchor. The anchor and zoom reset when the selected asset
  changes and are not persisted in the project, task, instruction or browser
  preference records. They inspect pixels only; they are not crop, transform,
  keyframe or edit instructions.

The preference keys contain only workspace IDs and bounded integer dimensions.
They contain no project content, prompt, asset ID, credential, remote handle or
provider response.

## Non-Negotiable Invariants

1. Workspace switching is presentation-only and sends no POST request.
2. A refresh may reconcile existing tasks but never resubmits an uncertain
   request.
3. Analysis acceptance remains separate from edit authorization.
4. Candidate preview remains private; acceptance creates a new project and
   leaves the source project unchanged.
5. Manual target edits retain `manual` provenance. Simulated results retain
   their synthetic/fixture disclosure.
6. Default profiles remain empty and the UI says AI understanding/editing is
   unavailable.
7. Audio and `preserve_source` semantics are unchanged.

## Development Sequence

### WSP-1 — Workspace Shell Acceptance

Freeze the five layout presets, keyboard/pointer Splitters, medium-width
preview minimum and narrow-screen fallback. Verify state continuity while
switching with a populated synthetic project. This package does not require a
real model.

### WSP-2 — A1 Daily Editing Polish

Use A1 as the main product surface. Improve only the common path: source
selection, preset/free prompt, target/change/preserve review, preflight and
task status. Keep project metadata, local export and manual timeline in their
supporting locations.

Progress on 2026-09-23: the center preview surface, bounded local inspection
viewport and preview-first stage sizing are implemented. A2 now treats source
and project properties as an on-demand specialist view. This closes the
preview-space and empty-state ergonomics package, but it does not complete the
remaining A1 prompt/preflight polish or D2 candidate review.

The second 2026-09-23 package completes the bounded prompt/preflight
presentation slice without changing its server contract:

- The seven frozen preset values are shown as compact parallel choices while
  the existing `wbAIPreset` value contract remains unchanged.
- The free prompt is the dominant input. Target description, change items and
  preserve items form one review block; manual provenance remains visible.
- Saved-intent history is a secondary disclosure rather than a peer of the
  primary save action.
- Preflight now distinguishes an unsaved project, unsaved intent, unavailable
  capability, stale confirmation and ready offline preflight. These are views
  of existing state and do not grant execution.
- The numbered process rail was replaced with a quiet semantic path. Existing
  IDs, APIs, DTOs, persistence, consent and task/candidate behavior remain
  unchanged.

The approved visual prototypes are also integrated into the production
workbench as seven selectable token sets. Mica Silver is the default; Cloud
Blue, Pearl Gray, Mist Sage, Moon Lilac, Navy Steel and Arctic Teal remain
available from the title toolbar. This choice is presentation-only, persists a
validated local theme ID and sends no backend request. It does not create seven
parallel workbench implementations or change any workspace behavior.

### WSP-3 — D2 Candidate Review

Bind the existing authenticated original/private-candidate comparison to the
D2 composition. Add candidate navigation and clear accept/discard affordances
without adding candidate storage or automatic adoption.

Implemented locally on 2026-09-24 at functional source `1e8a5b6`:

- Candidate navigation is derived from existing task results and is not
  persisted separately. Previous/next changes perform only existing reads and
  release old browser Blob URLs.
- Opening a candidate selects D2 for the current review without overwriting the
  persisted default workspace. Source-only, candidate-only and side-by-side
  modes share the same authenticated comparison state.
- Eligibility copy names the blocking state before accept: unavailable or
  mismatch, unsaved project, unsaved intent, stale project revision, already
  accepted or already discarded. Accept/discard confirmation, source-project
  immutability, private disposition and read-only reconciliation are unchanged.
- Focused evidence is `24` AI browser tests, `10` candidate API tests and `5`
  workspace browser tests, all passing. Author static review is not an
  independent audit. The full repository run remains pending because available
  memory was below the accepted performance-test floor before invocation.

### WSP-4 — D1 And A2 Specialist Refinement

Refine D1 only for multi-clip/source-range preparation and A2 only for source,
canvas and task diagnostics. Do not turn either workspace into a parallel
editing workflow.

Implemented locally on 2026-09-24:

- D1 derives its shot count and current position from the existing picture
  track. Previous/next selects the existing clip and source interval; adjustment
  opens the existing clip editor and remains inert until its explicit Apply.
- A2 derives source, canvas, project/revision and local-task facts from the
  existing browser state. Its task command only opens and scrolls to the
  original task center.
- Neither surface adds a DTO, API, persistence key or mutation path. The final
  affected browser/API regression passed `74` tests in `427.13s`; JavaScript
  syntax, patch whitespace, a 390px overflow check and headed loopback console
  inspection also passed.
- An initial affected run exposed a pre-existing asynchronous test wait that
  treated the first candidate as evidence that a second candidate had arrived.
  The test now waits for the explicit candidate count within its existing
  20-second task window. This was test synchronization, not a candidate-product
  behavior change.
- Evidence was collected by the implementation author and is not an independent
  audit. Full-repository regression remains pending until the host satisfies the
  established timeline-performance memory floor.

### WSP-5 — E1 Guided Journey

Make E1 a beginner presentation of the same APIs. It may recommend the next
step, but it cannot fabricate AI availability, grant consent, submit on behalf
of the user or hide an unknown task state.

Implemented locally on 2026-09-24 as an offline guidance layer:

- E1 now shows one plain-language next action derived from the existing saved
  project, selected video clip, hand-authored instruction, capability profile,
  task and candidate state. Unsaved projects, missing clips, unavailable
  profiles, stale/unknown task states and empty review records are named
  explicitly.
- Guidance actions only focus an existing control, switch the existing E1
  stage, open the existing media surface, refresh existing task records, or
  invoke an already-rendered read-only review/comparison action. The layer
  never calls a new endpoint and never clicks consent, confirmation, accept,
  discard or submit on the user's behalf.
- Analysis acceptance remains separate from edit authorization. Private
  candidate comparison remains separate from acceptance; the original project
  is not changed by the guidance layer. Unknown task states remain visible and
  recommend reconciliation rather than resubmission.
- The guidance region collapses away outside E1 and uses the existing narrow
  layout fallback. No DTO, storage path, Provider, dependency, audio behavior
  or `preserve_source` semantics changed.

Stage semantics closeout on 2026-09-24:

- The three reversible stage buttons expose `aria-current="step"` for the
  active stage and `aria-controls` for the existing source, intent or result
  region. This keeps keyboard and assistive-technology users oriented without
  adding another workflow state.
- The closeout is local presentation/accessibility work only. It does not
  alter preflight eligibility, consent, submission, task reconciliation,
  candidate privacy or acceptance rules.

Focused evidence: `tests/test_video_workbench_workspace_browser.py` passed `9`
tests; `tests/test_video_workbench_ai_browser.py`
`tests/test_video_workbench_ai_candidate_api.py` passed `34` tests combined;
`node --check static/js/workbench.js` and `git diff --check` passed. These are
author-run local checks, not an independent audit. Full-repository regression
remains pending the established timeline-performance memory gate.

### WSP-6 — Offline Preflight And Separately Authorized Live Evidence

WSP-6 first closes the offline evidence gate before any live understanding call.
The first catalog candidate remains `google/gemini-3.8-flash`; the product
envelope is a complete silent H.264 MP4, at most 10 seconds and 8 MiB, with no
implicit trim, transcode, mix or `preserve_source` change. The controlled path
is fixed-model/fixed-protocol, bounded and no-retry. `ACTIVE` readiness,
response text parsing, terminal failures, truncation and unknown state must be
explicit; refresh or disconnect only reconciles existing records.

The recorded Gemini text prices are `$0.75/1M` input and `$3.75/1M` output
including thinking through the recorded 2026-12-31 validity date. A separate
Gemini video-input price is still unknown, so the gate rejects a real call and
never copies text pricing into the video field. The understanding channel keeps
an independent `$5` application cap; it is not combined with W3-5 or
video-generation budgets. `verified`, counters and code caps are evidence or
admission fields, not billing guarantees.

Account-side project/region/tier availability, explicit video pricing and a
spend cap or equivalent hard-stop remain required before a fresh exact
authorization can be considered. UA-3 is not implied by analysis acceptance.
The three existing UA-2 credential/cost-gate, catalog and transport suites
passed **69 tests in 2.99s** on 2026-09-24. This is author-collected evidence,
not an independent audit. See `docs/VIDEO-WORKBENCH-WSP6-PREFLIGHT-EVIDENCE.md`
and `docs/VIDEO-WORKBENCH-WSP6-RECOVERY.md` for the matrix and stop conditions.

Only after offline workspace acceptance may a separately approved provider
attempt supply real latency, output and failure evidence. Live transport,
credential access, fees and Provider enablement remain outside the workspace
shell package.

### WSP-7 — Domestic Model Capability Catalogue And Synthetic Protocol

WSP-7 adds the first provider-neutral catalogue entries for Qwen and Doubao
without making either provider callable. Their records reuse the existing
profile/capability vocabulary and preserve explicit `blocked` availability until
protocol, price, retention, region and account-stop evidence are complete.

The offline adapter accepts only local synthetic envelopes. It validates the
shared complete silent H.264 MP4 boundary (≤8 MiB, ≤10 seconds, full source
interval, unchanged `preserve_source`), requires `ACTIVE` for the Doubao-shaped
file/url mode, binds events to a request digest and permits exactly one local
submission. `failed`, `truncated` and `unknown` are visible terminal outcomes;
there is no retry, fallback, polling loop or model switch. Completed text is
passed through the existing suggestion parser rather than a parallel DTO.

WSP-7 does not implement frame extraction for OpenAI, vendor uploads, real
credentials, network calls, production registration or billing. See
`docs/VIDEO-WORKBENCH-WSP7-CAPABILITY-EVIDENCE.md` and
`docs/VIDEO-WORKBENCH-WSP7-RECOVERY.md`.

### WSP-8 — Provider Capability Conformance

WSP-8 makes capability selection explicit at the
`provider/model/capability` level. Qwen is recorded only as an understanding
candidate with video URL, frame-sequence, structured-output and text-response
evidence slots. Seedance is recorded only as a generation candidate with
asynchronous state and expiring-output-URL slots. MiniMax-H3 Context-IR and H3
video generation are separate profiles; neither implies editing.

The offline conformance adapter keeps every candidate `blocked` until protocol,
price, region, retention, cleanup and account-stop evidence is complete. It
tests the shared silent H.264 MP4 boundary, one selected capability at a time,
single submission, no retry/fallback/model switch, explicit unknown/expired
handling and private-candidate disposition. It never extracts frames,
transcodes, mixes audio, sends a request or changes `preserve_source`.

### WSP-9 — Model-Agnostic Capability Selection

WSP-9 projects the WSP-8 catalog into the existing workbench without turning
catalog entries into registered executors. The model selector distinguishes
`catalog:<profile_id>` choices from injected offline fixture profiles, shows the
selected provider/model/capability and its independent evidence state, and sends
only a read-only single-model preflight request to the catalog projection.

Blocked catalog entries remain selectable for inspection but cannot enter the
consent/submission path. Unknown, expired and submission-unknown outcomes never
become success. The private-candidate disposition is retained as the only allowed
result boundary; actual candidate creation continues to require the existing
offline fixture or separately authorized provider path. No fallback, retry,
implicit frame extraction/transcoding, audio expansion or `preserve_source`
change is introduced.

### WSP-10 — Capability-Type Result Routing And Private Review Closure

WSP-10 adds the result-disposition layer above the WSP-7/WSP-8 catalogue. Each
selected `provider/model/capability` freezes into a `decision_id` that binds the
provider, model, capability, catalogue revision and resolved private result lane.
Understanding success routes to the private understanding-suggestion area (the
existing analysis/accept boundary); generation success routes to
`private_candidate` (the existing candidate/accept/discard boundary); `editing`
stays `blocked_unverified` because no editing capability is registered.

The offline routing projection is pure and read-only. It never accepts a
candidate, replaces source media or modifies the original project, and reports
`unknown`, `expired` and `submission_unknown` as explicit non-success reasons.
Changing the provider, model, capability or key parameters invalidates the
frozen preflight, so a stale `decision_id` is rejected instead of routed. No new
DTO, storage path, Provider, dependency, audio behaviour or live call is
introduced; catalog entries remain `blocked`.

### WSP-11 — Final Offline Preflight And Evidence Closure

WSP-11 re-checks the first understanding candidate end to end before any live
call and closes the evidence package. The candidate stays
`google/gemini-3.8-flash` on the fixed `v1beta/interactions` endpoint with the
inline static `video/mp4` request shape and the single
`steps[].model_output.content[].text` response path. Only
`200 + completed + matching model + one text` is success; non-200 responses,
failures, truncation, unknown states, timeouts and oversize responses are never
success and are never retried.

The offline pin also fixes the product envelope (complete silent H.264 MP4,
≤8 MiB, ≤10 seconds, full source interval, unchanged `preserve_source`), the
synthetic fixture hash, the unknown Gemini video-input price category (never
replaced by the text price), the independent `$5` understanding cap and the
account-side hard-stop requirement. It produces an explicit waiting-for-approval
checklist; the live gate stays closed until the user supplies the missing
official, account and one-time authorization evidence. No Key, Provider,
request, upload, fee, retry, model switch, video edit or `preserve_source`
change is introduced. See `docs/VIDEO-WORKBENCH-WSP11-LIVE-PREFLIGHT.md` and
`docs/VIDEO-WORKBENCH-WSP11-RECOVERY.md`.

### WSP-12 — One-shot Authorized Live-Call Execution Package

WSP-12 composes the existing UA-2 credential reader, cost gate, bounded
transport and one-shot journal into a single explicit entry point,
`video_workbench/ai/live_understanding.py`. The entry point refuses to read a
credential until the cost evidence, worst-case bound, independent `$5` cap and
either an account hard stop or a channel-specific bounded-risk acknowledgement
all pass, and it creates a durable replay marker before any external call can
exist. One instance performs at most one attempt; `completed` is the only
success, while unknown, interrupted and failed outcomes are journaled as
`submission_unknown` and never retried, fallen back or model-switched.

The package is offline wiring only: it registers no provider, exposes no HTTP
route and is referenced only by its own tests, which use synthetic credentials
and a fake HTTP client. The inline static path has no owned remote input, so
rollback/cleanup is `not_needed`, and a failed call neither mutates the original
project nor creates a candidate. A real call still requires the operator to
supply the WSP-11 evidence checklist and inject
`GENBOX_UA2_UNDERSTANDING_KEY`. See
`docs/VIDEO-WORKBENCH-WSP12-AUTHORIZED-CALL.md` and
`docs/VIDEO-WORKBENCH-WSP12-RECOVERY.md`.

### WSP-13 — Controlled Live-Call Bootstrap

WSP-13 closes the runtime gap between the WSP-12 entry point and a real
operator process. Production builds a default `AIWorkflow` with an empty
evidence registry and no controlled root, so the controlled understanding path
had no callable task. The bootstrap derives the single controlled understanding
profile from the frozen `u.ADAPTER`/`u.MODEL`/`u.REVISION` protocol, admits the
protocol evidence reference only inside an explicit
`controlled_evidence_registry` scope (restored on exit), pins the controlled
analysis root to the isolated runtime, and stages one queued task from synthetic
media within the silent H.264 MP4 boundary.

The module is an operator tool the app never imports. It reads no credential and
sends no request; the staged attempt still requires the WSP-12 authorization and
an injected `GENBOX_UA2_UNDERSTANDING_KEY`. Cost and account evidence remain the
operator's responsibility; the bootstrap neither fabricates nor infers external
facts. See `docs/VIDEO-WORKBENCH-WSP13-LIVE-BOOTSTRAP.md` (one-shot runbook) and
`docs/VIDEO-WORKBENCH-WSP13-RECOVERY.md`.

## WSP-1 Acceptance Evidence

- Targeted responsive and workspace regression: `10 passed in 31.72s`.
- Workspace, AI-flow and existing workbench browser combination: `61 passed in
  285.68s`.
- Headed author checks covered 1440x900, 1024x768 and 390x844. At 390px the A1
  preview measured 332px and the document had no horizontal overflow.
- All five presets changed the `data-workspace` presentation state while the
  same project title and unavailable capability state remained intact.
- Browser tests cover zero-POST switching, Splitter pointer/keyboard/reset,
  narrow-panel fallback, A1 prompt flow, D1 timeline, D2 comparison, E1 stages
  and the existing reconciliation/private-candidate boundaries.
- JavaScript syntax and patch whitespace checks passed. Browser console errors
  were empty during the final narrow check.

This evidence was collected by the implementation author. It is not an
independent UI audit and it does not validate a real model.

## Resume

WSP-1 through WSP-5 are locally accepted with focused evidence, and WSP-6 is
offline-only with the live evidence gate still closed. WSP-7 through WSP-10 are
offline-only capability layers: the provider/model/capability catalogue, its
synthetic protocol, model-agnostic selection/preflight and capability-type result
routing. WSP-11 adds the final offline preflight and evidence closure for the
first understanding candidate, including an explicit waiting-for-approval
checklist. WSP-12 adds the one-shot authorized live-call execution package that
composes the existing credential, cost-gate, transport and journal boundaries
into one gated entry point. WSP-13 adds the controlled bootstrap that builds the
isolated controlled runtime and stages one queued synthetic task so that entry
point is reachable from a real operator process. Every catalogued candidate
remains `blocked`, and no result lane grants execution authority. The latest
frozen source
still needs one full regression after at least `3 GB` physical memory is
available; do not repeat older frozen-source runs merely to advance a
checkpoint. E1 remains a guided view of the same workflow, not a second
implementation. It may recommend the next user action, but cannot grant
consent, submit automatically, fabricate AI availability or hide unknown task
state. Before any live understanding attempt, re-check the WSP-6/WSP-11 price,
account-hard-stop and exact-authorization evidence. Do not add a Provider, DTO,
storage path, dependency, audio behavior or live call without that separate
approval.
