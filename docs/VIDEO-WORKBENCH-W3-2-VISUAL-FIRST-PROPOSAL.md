# W3-2 Visual-First Scope Amendment Proposal

Date: 2026-09-20. Revision: 0.1. Status: USER-APPROVED (C1, C2, C3).
Existing normative contract: `VIDEO-WORKBENCH-W3-2-CONTRACT-V1.md`, 1.0-rc3.
Non-audio test checkpoint: `21a1b26`; production source: `0351e32`.

Implementation exit (2026-09-20): Class A/non-audio Class B/L5 PASS as
visual-local scope; frozen `447a39b` passed 3662 repository tests, no skips.
See `VIDEO-WORKBENCH-W3-2-L5-ACCEPTANCE.md`. Audio qualification is deferred,
not passed, and C3 still grants no composition implementation.

USER-CONFIRMED on 2026-09-20: C1, C2 and C3 are approved. This changes the
local acceptance gate only as specified below; it does not claim acceptance
or authorize audio composition, audio expansion, online calls, private uploads,
paid requests, public APIs, dependencies, push or release. Existing runtime
fields, strict audio/timing semantics and schema remain unchanged.

## Why A Revision Is Proposed

Independent rereading of the supplied 18-page Omni-Video 2 report establishes
prompt-directed VISUAL editing through explicit target descriptions. It does
not define audio-editing inputs/outputs, audio-training targets, soundtrack
preservation or audio evaluation. Evidence with physical page references and
the verified local PDF hash is in `VIDEO-WORKBENCH-OMNI-ALIGNMENT.md` section 2.6.

The current strict PCM-preservation rule is a GenBox contract choice, not a
requirement derived from that report. Weakening it would be unsafe and would
mislabel changed audio. Separating visual delivery from optional audio work is
preferable to asking a visual model to regenerate an identical soundtrack.

## Approval Clauses

### C1: Separate The First Visual Acceptance From Deferred Audio Qualification

Approve a named **W3-2 visual-local acceptance** followed by the existing A0
API proposal gate once the visual and all shared safety/L5 criteria pass.
This explicitly changes the present requirement that the entire rc3 audio
qualification matrix must close before proceeding to A0.

The initial eligible edit path uses the existing `silent` output policy, with
verified no-audio candidate output. It is a visual-only result, not an
audio-preserving result. A user must select/review this policy before consent;
there is no automatic fallback from another audio choice.

An audio-bearing source requires the existing explicit schema-2 conversion.
Its original media and prior project remain intact, but the replaced visual
clip is silent; do not imply that its original audio is heard in the new clip.
Independent existing audio tracks retain their current data and behavior.

Keep the current visual envelope and acceptance checks: declared supported
container/codec, full bounded decode, stream limits, dimensions, cadence,
exact selected duration for acceptance, <=20 picture clips/120 seconds,
private ownership and journaled populated-fork adoption.
The candidate-only silent VP8 gap remains a current visual codec obligation;
legacy import admission must not be broadened.

Defer these POSITIVE qualification targets into a separately tracked audio
packet: additional native preserve-source delayed/gap/sample-boundary cases,
long-source PCM-preservation qualification, and candidate WebM Opus/Vorbis
acceptance. Existing working audio cases/tests and refusal behavior remain.
Long-source VISUAL selection is not deferred and must not acquire a 120-second
source-duration limit.

Until the deferred packet is verified, no online profile or UI may advertise
those audio capabilities. Unknown/unqualified choices fail preflight; actual
unexpected audio in a silent candidate cannot be stripped or auto-accepted.
Existing internal test fixtures are not online qualification.

Label acceptance precisely. Deferred rc3 obligations remain listed as deferred,
never passed. Do not report the original all-audio rc3 packet, the broader goal,
or online editing as complete solely from visual-local acceptance.

### C2: Freeze Existing Audio And Timing Semantics

Keep `preserve_source` exactly as currently specified: common source-video
timeline, native sample boundaries/continuous coverage, canonical decoded PCM
equality and matching rate/layout/count. It never means "insert original audio
later." `use_generated` retains separate explicit consent; `silent` still
requires candidate audio to be absent.

Do not add an audio policy enum, migrate old records, rewrite consents, bypass
schema checks, or reinterpret completed receipts. Run existing audio tests in
the final repository regression even though further qualification is deferred.

No hidden crop, retiming, resampling, normalization, gap filling, audio mixing,
duration tolerance change or frame synthesis. A near-duration match may be
compared under the current rules but is not automatically accepted.

Visual-only describes the intended OUTPUT, not privacy of the uploaded INPUT.
Sending the original video may also send its audio. Upload disclosure and
consent must describe the actual bytes. Producing a stripped proxy for upload
would need an independently specified preparation/disclosure path; this
proposal does not authorize it.

### C3: Keep Source-Soundtrack Reuse Separate And Deferred

Approve the architectural separation only, NOT implementation of composition:
AI candidate validation handles model output; any future source-soundtrack
reuse is a distinct, explicit LOCAL post-processing operation.

Before implementation, that operation requires its own minimal reviewed
contract covering:

- An immutable plan binding the accepted visual candidate, exact source asset
  hashes/revisions, selected source interval and explicit audio choice.
- Exact common-timeline mapping; reject incompatible duration/coverage instead
  of silently padding, truncating, shifting, stretching or mixing.
- A new derived result with its own receipt/lineage and cancellation/restart
  accounting; never overwrite the source or raw AI candidate.
- Distinct preview/confirmation so users can tell AI-generated visuals from
  reused source audio; preserve existing private/publication boundaries.
- Privacy and owner checks; local composition itself must not upload audio.
  Any new API remains subject to A0 approval.

These are constraints for a later contract, not a new implementation packet.
No helper, muxing/transcoding path, UI control, new dependency or timing change
is authorized by this document. Audio repair and unequal-duration handling
remain outside the first visual delivery.

## Remaining Acceptance Checklist

Class A items remain mandatory regardless of amendment approval.
Class B items are existing contract duties; they cannot be silently waived.
Class C items are optional/deferred enhancements, not current blockers.

| Class / item | Current evidence | Required next action |
| --- | --- | --- |
| A: original retention, private claims, owner checks, populated fork, ordinary-save/export separation | R1 candidate file: 58 passing tests at `21a1b26`; scoped review found no P1/P2 | Reuse evidence; include representative assertions in integrated acceptance, not a rewrite |
| A: source/destination revisions, partial clip replacement and limits | Start/middle/end selections, other clips/audio-track retention, 18->20 success and 19/20 split refusal verified; already-trimmed schema-1/2 follow-up also passes | Reuse evidence in integration; do not invent additional timeline features |
| A: task uncertainty, atomic consumption, no duplicate dispatch | L2/L3 accepted; existing real store fsync/replace fault tests; six real-process journeys pass | Reuse evidence in final regression; process crash is not power-loss proof |
| A: candidate acceptance replay/recovery | Prepared/exact/missing/conflicting/committed outcomes and process-level replay/write counts pass | Preserve exact destination and explicit retry behavior in final regression |
| A: path safety, unknown-data retention, quota | `0351e32` scoped repair closed; 41 affected tests, scoped review | Carry into integrated fault/privacy checks; no automatic cleanup or new quota tooling |
| A: end-to-end privacy and final-source regression | Process privacy markers and no-network/no-publication pass; independent review has no P1/P2; final 3662 tests pass | Closed for visual-local acceptance |
| B: actual visual output correctness | Distinct green candidate adopted/exported; all 60 downsampled frames verify exact splice regions in the 3-case follow-up | Reuse local evidence; real online prompt fidelity remains a separately authorized gate |
| B: candidate silent VP8 / supported visual codecs | Candidate-only VP8 and legacy rejection pass at c118e9d | Carry fixed source into full regression |
| B: long source with <=120s visual selection | Actual 130s source, [126s,127s) selection/adoption passes | Carry evidence into full regression; no source-duration cap |
| B: additional strict audio and WebM-audio cases | Short AAC cases pass; native edge cases incomplete | DEFERRED by approved C1, not passed; C2 remains unchanged |
| C: local source-soundtrack composition and unequal-duration repair | Not implemented/approved | Defer under C3; a separate exact contract precedes any implementation |
| C: more providers, advanced timeline tools, visual redesign, automatic cleanup | Outside first qualified editing loop | Defer; do not substitute these for prompt editing |

The existing AIStore/project tests already exercise fsync-before-replace,
precommit failure and postpublication sync failure. Do not reproduce that
entire matrix per candidate test. The missing item is integration across
stores/process restart, not a new storage subsystem.

## Shortest Delivery Path

1. DONE: current non-audio tests pass and checkpoint `21a1b26` is saved.
   Report reread and this proposal are documentation only.
2. DONE: C1-C3 explicitly approved on 2026-09-20. Close shared safety and
   non-audio obligations; deferred audio qualification is not passed evidence.
3. DONE: close the finite Class A and non-audio Class B gaps; fix only demonstrated
   violations. No new features or generic hardening campaigns.
4. DONE: run an integrated synthetic prompt -> target review -> consent -> task ->
   private candidate -> comparison metadata -> explicit new-project adoption
   journey, including the separate analysis branch and restart/privacy cases.
   A fixture result proves orchestration, not semantic AI editing.
5. DONE: freeze source, review, and run the full repository suite. Label a passing
   outcome visual-local acceptance plus explicit deferred audio items; never
   claim the original all-audio rc3 packet passed.
6. A0 approved API -> A1 -> one officially qualified online video-edit adapter
   -> AI-first comparison/confirmation UI -> separately authorized live trial.
   No API implementation, real upload or paid call is authorized in this turn.

Small fixes use related tests. A final source-changing failure invalidates
final-source acceptance and requires appropriate reruns. No synthetic/local
test, plan, screenshot or document is described as a delivered online feature.
