# Video Workbench Development Plan

Date: 2026-09-19. Revision: 0.9.
Current primary objective: approved W3-2 local implementation after W3-1 acceptance.
Product identity: GenBox AI 视频导演工作台; AI intent resolution and
candidate comparison are primary, while WB-2 timeline/export are auxiliary.
Every phase entry/exit records the
[Omni source-to-feature mapping](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md) and the
[team alignment packet](VIDEO-WORKBENCH-TEAM.md); research, implemented,
fixture-tested and live-qualified states must remain distinct.
Authorization: user confirmed bounded cross-phase goal execution. WB-1 local
acceptance passed; checkpoint `06cb37a` preserves it and W2-0. W2-1 implements
existing video-clip fields. The user has now approved the WB-2 schema-2/audio/
export extension 0.1; its implementation now has
[WB-2 local acceptance](VIDEO-WORKBENCH-WB2-ACCEPTANCE.md).
W3-1's pure-local packet was approved on 2026-09-19; later new WB-3 contracts
still require separate approval.
No paid calls, private-media upload, push, release or deployment is authorized.
Agent dispatch is bounded by explicit packet ownership, not this roster.

## Reading And Authority

Read [PRD](VIDEO-WORKBENCH-PRD.md), [contract](VIDEO-WORKBENCH-CONTRACT.md),
[providers](VIDEO-WORKBENCH-PROVIDERS.md), [AI](VIDEO-WORKBENCH-AI.md),
[UX](VIDEO-WORKBENCH-UX.md), [acceptance](VIDEO-WORKBENCH-ACCEPTANCE.md)
and [team](VIDEO-WORKBENCH-TEAM.md). The detailed WB-1 packet is
[VIDEO-WORKBENCH-WB1-IMPLEMENTATION-PLAN.md](VIDEO-WORKBENCH-WB1-IMPLEMENTATION-PLAN.md).

Topic phases use WB IDs; they do not renumber or complete extension phases.
GSD execution artifacts are derived from these documents, not a rival source of
truth. Do not initialize over the existing historical `.planning/` contents.

## Dependency Graph

```text
WB-0 scope + contracts + feasibility
  -> WB-1 assets + project storage
  -> WB-2 deterministic editing/export
  -> WB-3 online edit + provider extension verification
  -> WB-4 integration, live acceptance, packaging
```

Research can proceed independently within a phase, but implementation starts
only after that phase's plan and evidence gates pass.

## Phase Ledger

| Phase | Status | Exit gate |
| --- | --- | --- |
| WB-0 | **Complete (2026-09-18): W0.2-W0.5 evidence and planning freeze accepted** | Approved scope, frozen schemas/limits, evidence-backed feasibility |
| WB-1 | **Complete: confirmed local scope; 2273-test regression and independent review** | Applicable local VA-01 through VA-04 and VA-12/13/15/20 |
| WB-2 | Complete: bounded local scope, reviewed `fd58b6e` and final evidence ledger | VA-05 through VA-07, designated local parts of VA-12/13/15/20 |
| WB-3 | In Progress (W3-1 accepted; W3-2 L1 implementing) | VA-08 through VA-11, VA-17 through VA-19; applicable VA-12/13 |
| WB-4 | Planned | All required cases, regressions, packaging and independent review |

Later-phase implementation and full phase acceptance remain pending. Local
W1-2 evidence is recorded in the implementation plan and acceptance matrix.

## Stage Goals

The workbench is advanced by evidence-backed stage goals. A stage is complete
only when its exit evidence is recorded; a document draft, UI mockup, catalog
entry or fake adapter is not implementation evidence.

| Stage | Goal | Required evidence | Exit decision |
| --- | --- | --- | --- |
| G0 Release baseline | Keep v2.6.12 reproducible and separate from workbench scope | Merged release, hosted checks, client/container assets, status record | Baseline is frozen; no WB code is mixed into release repair work |
| G1 Media feasibility (W0.2) | Prove the local media path can import, probe, proxy and render bounded synthetic assets | Codec/engine matrix, resource limits, synthetic render report, dependency risks | Choose the supported local media engine and limits |
| G2 AI feasibility (W0.3) | Define a provider-neutral online edit contract and qualify the first evidence-backed adapter boundary | Official-source review, canonical intents, capability matrix, privacy/recovery matrix, no-paid-call fixture tests | Freeze adapter contract; keep unsupported capabilities explicit |
| G3 UX feasibility (W0.4) | Validate the smallest usable editor workflow before implementation | Low-fidelity flow, state matrix, consent/error states, performance envelope | Freeze the WB-1 interaction path and measurable UX constraints |
| G4 Contract review (W0.5) | Consolidate G1-G3 into implementation-ready contracts and ownership packets | Reviewed project schema, asset identity, limits, error enum, ownership map and task packets | Authorize WB-1 only after coordinator and independent review pass |
| G5 Asset vertical slice (WB-1) | Import external media and select GenBox library assets into restart-safe projects | Browser journey, persistence/restart evidence, malformed/disk-full/auth tests | Authorize WB-2 local editing |
| G6 Local editing slice (WB-2) | Deliver non-destructive trim/split/reorder/save/export without online AI | Mixed-media render, A/V sync, revision and conflict evidence | Authorize WB-3 online editing |
| G7 Online editing (WB-3) | Add bounded provider adapters, AI target-description reasoning, six Omni-aligned preset families and candidate comparison | Fake second adapter, recovery tests, authorized live evidence | Authorize WB-4 integration and packaging |
| G8 Integrated delivery (WB-4) | Verify the complete workbench across supported targets and release boundaries | Independent review, regression, performance, packaging and clean-install evidence | Release or return to the failed stage |

G1-G4 are complete. W1-0/W1-1 are now complete on the isolated WB-1 branch.
WB-1 local acceptance is complete. The user confirmed
phase-exit ownership in `VIDEO-WORKBENCH-W1-5-GATE-DECISION.md`; the allocation
is not itself a WB-1 PASS or permission to skip WB-2 contract review.
The W1-2 backend handoff is not full media/browser/packaged acceptance.
No real Provider call is authorized. WB-2 acceptance and explicit W3-1 approval
now permit its bounded fixture implementation, not later persistent/remote work.

## Next Development Queue (2026-09-19)

USER-CONFIRMED: online-model capabilities control parameter presets.
The [parameter policy](VIDEO-WORKBENCH-PROVIDERS.md#online-parameter-presets-2026-09-19)
now records this decision. The subsequent "同意，继续开发" confirmed phase-gate
allocation and continuing local development, not an implicit schema migration.
WB-2 local acceptance is complete. Its original internal first slice
and limits remain in [W2-0](VIDEO-WORKBENCH-W2-0-SEGMENTS.md).

| Order | Work packet | Concrete outcome and gate |
| --- | --- | --- |
| 1 / W1-5 | COMPLETE: existing local evidence | Recorded timings, final regression and independent review; do not rerun as a pending task |
| 2 / W2-0 | Complete; WB-2 extension approved | Internal math and versioned schema without implicit migration |
| 3 / W2-1 first slice | Complete | Source-validated persistence and shell save-as preservation |
| 4 / remaining WB-2 | Complete, bounded local acceptance | Editor/export/recovery, final regression, full A/V/memory and actual restart evidence |
| 5 / WB-3 foundation | Qualified model parameter profiles | Operation-scoped descriptors, defaults, fixed fields, cross-field validation, stale-plan rejection and two fake adapters |
| 6 / WB-3 user flow | Prompt-based video editing | Preset/free instruction, separately authorized understanding, reviewed target description, one confirmed edit, playable candidate and explicit comparison/acceptance |
| 7 / WB-4 | Whole-product readiness | Six-family scoped quality evidence, existing-generation regression, packaging and supported-platform checks |

W3-1 types, presets, validation and two fake protocols have
[local acceptance](VIDEO-WORKBENCH-W3-1-ACCEPTANCE.md): 3033 full-suite
tests and independent review. The W3-2 private lifecycle, candidate acceptance
and separately bound analysis/edit consent now have a
[consolidated proposal](VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md) and
[ordered execution/Agent packet](VIDEO-WORKBENCH-W3-2-EXECUTION.md).
Independent rc3 documentation review is complete; explicit user confirmation
on 2026-09-20 approves local implementation.
L1-L5 can proceed without routine per-wave approvals; a separate API
contract/implementation gate must pass before the AI-first UI.
The [readiness queue](VIDEO-WORKBENCH-WB3-READINESS.md) separates W3-0..W3-5.
The [approved W3-1 packet](VIDEO-WORKBENCH-W3-1-CONTRACT-PROPOSAL.md) is a bounded
pure-local foundation, not approval for later persistent/remote protocols.
The [cross-phase review](VIDEO-WORKBENCH-CROSS-PHASE-REVIEW.md) distinguishes
existing fields from new schemas and records the later WB-3 decision boundary.

### Historical W1-5 Evidence Packet (Completed)

Code inspection on 2026-09-19 found the current measured-shell test in
`tests/test_video_workbench_acceptance.py`; it explicitly excludes seeking and
export. `tests/test_video_workbench_jobs.py` covers cancellation correctness,
but those cases do not establish the latency budget.

- Extend the acceptance test packet with a manifest-bound synthetic video and
  the actual generated preview proxy; record 30 warm forward/backward seeks,
  raw samples, nearest-rank p95, browser/decoder/hardware and cache state.
  Measure until the requested frame is presented, not merely until assigning
  `currentTime` or updating a label. Keep p95 <=500 ms; record unsupported
  measurement APIs as a gap rather than silently using a weaker measurement.
- Measure cancellation acknowledgement <=1 s and owned worker termination
  <=5 s, or report the explicitly bounded cleanup-pending outcome. Observe
  actual owned processes and leases; a hidden spinner or synthetic sleep-loop
  alone is not proof of native-worker cancellation latency.
- Preserve failures and raw timing evidence; do not retry until a faster sample
  appears. Keep later timeline/export benchmarks NOT RUN and obtain explicit
  ownership from the confirmed `VIDEO-WORKBENCH-W1-5-GATE-DECISION.md`.
- Run current workbench/security and final-source whole-repository regression,
  then review the stable integrated result. No phase completion is implied by
  this research update.

### First User-Visible AI Milestone

After the dependency gates, demonstrate a single authorized source clip plus
an instruction such as changing a garment color while preserving other
content as intent. The user reviews the interpreted target and exact model
settings, approves submission, compares a locally playable candidate and
accepts or discards it. Local playback alone is not semantic edit success.

Prioritize `video_edit`; later text-to-video entry may reuse existing generation
through a separately reviewed bridge. Do not rewrite generation transports,
invent A14B/1.3B cloud profiles, add local generative weights or silently move
later work into WB-1. No paid trial is implied.

Coordinator owns shared contracts, this queue and integration. User-confirmed
bounded coordination reuses the reviewer; future parallel media/UI assignments
require frozen disjoint packets. Do not dispatch an adapter worker before the
WB-2 gate or construct an automatic agent tree.

## WB-0: Preparation

| Task | Owner | Dependencies | Deliverable |
| --- | --- | --- | --- |
| W0.1 | Coordinator | User direction | Requirements, scope/deferred list, acceptance IDs, team protocol |
| W0.2 | Media engineer | W0.1 | Decoder/export/OS dependency matrix, bounded import limits, synthetic render spike |
| W0.3 | AI adapter specialist | W0.1 | Current official edit sources, pinned fixtures, provider-neutral type proposal, privacy/recovery limits |
| W0.4 | Product/UX specialist | W0.1 | Low-fidelity flows, empty/error states, local vs cloud consent |
| W0.5 | Coordinator + reviewer | W0.2-W0.4 | Reviewed schemas, ownership map, measurable budget, task packages |

W0.2-W0.4 may be researched in parallel when explicitly dispatched. Media spike
and mock protocol tests may not upload private media or call paid APIs.

Decisions frozen for WB-1 planning:

- FFmpeg/ffprobe worker boundary and the conservative input/output/resource
  matrix in the core contract.
- Project JSON schema, rational time representation, output profiles and proxy
  mapping.
- Logical asset/project/job storage, revision/lease strategy, bounded
  multipart import and restart-safe cleanup.
- Logical API operations, error enum, auth/CSRF, conflict and idempotency
  semantics.
- Low-fidelity UX path, fixed viewports and frozen interaction/performance
  targets.

Additional decisions before WB-3: verified source upload/edit shape, initial
provider capabilities, private remote-handle lifecycle and storage disclosure,
post-submit reconciliation policy and authorized live-test plan. Packaged
cross-target media behavior remains a WB-4 gate.

## WB-1: Assets And Durable Projects

Implement managed external image/video/audio import, exact-ID library selection,
bounded probing, metadata pagination, lazy thumbnails/proxies and project
create/read/save. Prove auth, atomic publication, malformed-media rejection,
missing dependency, disk-full behavior and restart-safe state.

Possible independent packages after schema freeze: media ingestion backend and
asset-browser frontend with contract fixtures. Coordinator alone wires shared
entry points. Integrate early; frontend mocks are not end-to-end evidence.
Exit: imported assets and projects survive restart without changing originals.
Detailed execution strategy:
[VIDEO-WORKBENCH-WB1-IMPLEMENTATION-PLAN.md](VIDEO-WORKBENCH-WB1-IMPLEMENTATION-PLAN.md).

## WB-2: Local Editing Vertical Slice

This is bounded preparation and delivery for AI editing, not a full traditional
NLE. Prioritize selected intervals, immutable source snapshots, time/audio
semantics and candidate-compatible output. Keep existing acceptance targets.

Implement sequential picture track, audio track, trim/split/reorder/duplicate,
undo/redo, save conflict and missing-media handling. Render immutable project
revisions with the selected engine; validate output and publish once.

Independent packages: timeline/UI state and render executor against the same
fixtures. Add real mixed-media render and A/V sync tests, then browser journey:
external video + audio + library image -> arrange -> save -> restart -> export.
Exit: useful non-AI editing slice accepted; AI workbench is not yet complete.

## WB-3: Online Editing And Extensibility

Implement the adapter registry and canonical intent before Google-specific
transport. Integrate one evidence-backed source-video-edit adapter, bounded
upload/poll/result handling and six editable preset families.

Proposed refinement to freeze before coding:

1. Review versioned understanding/target-description DTOs and separate
   analysis/edit consent; preserve schema-1 compatibility.
2. Build understanding/intent fixtures: bounded source analysis, uncertain
   subject resolution, original instruction, editable target description and
   modify/preserve conflicts. No cloud call merely on media selection.
3. Compile the confirmed intent into a qualified edit adapter. User-authored
   target descriptions remain available when analysis is declined.
4. Evaluate six preset families and difficult motion/occlusion cases with
   independent local, fake and explicitly authorized live evidence.

Test a second fake adapter with different sync/async behavior to detect vendor
coupling. This does not advertise another live provider.
Implement source/candidate comparison, explicit replacement/audio policy,
unknown-submission recovery and no automatic paid retry.

Independent packages: adapter/backend and candidate/preset UI against frozen
schemas. A reference-image combination remains unavailable until qualified.
Exit includes a specifically authorized real edit and comparison. Without that
authorization, record the live gate as pending rather than declaring completion.

## WB-4: Hardening And Delivery Readiness

Independent reviewer reruns critical cases against the integrated commit.
Test all declared package targets, dependency discovery, safe cancellation,
export correctness, user-facing failures and performance budgets.
Run existing generation/provider/browser regression suites and full tests.

Release actions require current explicit authorization and the existing
development lifecycle. Review dependency distribution, sanitized source,
clean-install behavior and package artifacts before any new tag.
This plan neither verifies nor re-runs the pending v2.6.12 release workflows.

## Subsequent Backlog

Only after WB-4: additional qualified live editing adapters; ASR/subtitles/TTS;
transitions/text/PiP/keyframes; intelligent reframing; text-driven rough cuts;
recipes and confirmed-cost batches. Each needs its own requirements and gates.

## Current Handoff

W0.1: Complete as the planning baseline.
W0.2: Evidence report complete; frozen planning matrix accepted. Cross-target
packaging and fault evidence remain later-phase gates.
W0.3: Official-source research report complete; source-video editing remains
unavailable until WB-3 qualification.
W0.4: Low-fidelity UX baseline frozen; browser journey evidence remains
implementation acceptance.
W0.5: PASS recorded in
[VIDEO-WORKBENCH-W0.5-REVIEW.md](VIDEO-WORKBENCH-W0.5-REVIEW.md);
W1-2/W1-3 backends and W1-4 UI have local verification.

Next action: continue the W2-0 integration packet after its reviewed internal
slice; preserve schema-1 until clip validation/compatibility is explicitly frozen.
See [W1-5](VIDEO-WORKBENCH-W1-5-INTEGRATION.md) and the user-confirmed
[exit boundary](VIDEO-WORKBENCH-W1-5-GATE-DECISION.md).
Do not silently launch paid calls, upload private media, or auto-upgrade
GSD/Agency tools.
Retain existing user changes and release handoff in STATUS.
