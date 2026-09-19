# W1-5 Exit Boundary Decision

Date: 2026-09-19. Status: USER-CONFIRMED phase ownership.
The user approved this proposal with "同意，继续开发" after the explicit
phase-ownership question. This approves the allocation below, not a WB-1 PASS.
WB-2 implementation still requires WB-1 evidence/review and its contract packet.

## Conflict

The WB-1 implementation packet explicitly excludes timeline clips and export.
The acceptance matrix also asks WB-1/WB-4 to measure a two-minute, 20-clip
timeline including seek, 100 editing actions, export duration and A/V sync.
The general development plan assigns local VA-15/20 to WB-2. Requiring those
measurements before implementing WB-2 creates a circular dependency.

The current 21-reference shell benchmark cannot prove timeline performance.
No target, fixture size, media limit or security requirement should be reduced
to make this dependency disappear.

## Accepted Decision

Retain all frozen limits and targets; distinguish phase-local acceptance from
full product acceptance:

| Gate | Owning phase | Required evidence |
| --- | --- | --- |
| Asset/project persistence and local UI | WB-1 | Import/library, revision safety, restart/recovery, four viewports and current error states |
| Byte staging admission | WB-1 | Real exact/plus-one 64 MiB / 512 MiB / 1 GiB tests plus existing streaming/request tests |
| Warm shell open and metadata-only library | WB-1 | Recorded synthetic 21-reference shell and paginated lazy library measurements |
| Warm proxy seek for existing local playback | WB-1 | Original p95 500 ms over 30 seeks; measurable without timeline, evidence still required |
| Local job cancellation | WB-1 | Acknowledge within 1 s; owned worker stops within 5 s or bounded cleanup-pending; timing evidence still required |
| Two-minute / 20-clip timeline open and 100-action latency | WB-2 | Original 2 s / 100 ms targets, unchanged |
| Mixed-media export duration and A/V sync | WB-2 | Original one-frame / 50 ms targets, unchanged |
| Clean packaged clients, maximum-size decode and deployment access-log checks | WB-4 | Declared platform/build identity and actual installation/operation evidence |
| Broader hostile-media corpus | WB-4 hardening, with WB-1 known cases mandatory | Known path/network/codec attacks remain fail-closed; no known critical issue deferred |
| Unknown pre-journal remnants | WB-1 safe retention; any repair feature separately designed | No automatic deletion; explicit operator ownership/backup/rollback before mutation |

No absent feature is marked PASS: deferred subcases remain NOT RUN and block
their owning phase's completion. No known critical data-loss/auth/secret-leakage
defect may be deferred. Full source regression and stable-checkpoint independent
review still precede a WB-1 local acceptance decision.

Independent proposal review explicitly retained proxy seeking and cancellation
timing in WB-1: neither depends on timeline implementation, so neither can be
deferred using the circular-dependency argument.

## Authorized Next Actions

1. Align phase assignments in acceptance/implementation documents while
   preserving numeric targets and existing evidence limitations.
2. Close WB-1 only after its applicable evidence and final review pass.
3. Prepare and freeze the WB-2 task packet, then start its first bounded
   implementation slice. Do not add cloud calls or deployment privileges.

## WB-2 Execution Outline

This is dependency planning, not implemented functionality:

1. **W2-0 contract packet:** Freeze clip fields, gain/mute representation,
   output/job operations and compatibility with existing empty schema-1
   projects. Any new fields require explicit schema revision review.
2. **W2-1 timeline core:** One contiguous picture track and one independently
   positioned audio track. Integer microsecond ranges, rational frame rate,
   trim/split/reorder/duplicate/remove and still duration validation.
3. **W2-2 usable editing:** Selection/playhead, preview, keyboard alternatives,
   session undo/redo, save conflict preservation and missing-media handling.
4. **W2-3 local export:** Immutable saved revision, external bounded FFmpeg
   worker, original-source rendering, cancellation and verified MP4 publication.
5. **W2-4 integrated acceptance:** Import video/audio/library image, arrange,
   save/restart/reopen/export; verify decoded frames, A/V sync, unchanged
   original hashes and the full frozen performance envelope.

Coordinator owns shared schemas/routes/docs and integration. After contracts
freeze, at most two explicitly assigned workers may handle disjoint timeline
and render packages; one independent reviewer verifies the integrated result.
No workers are dispatched by this proposed outline alone.

Still deferred: transitions, multi-track compositing, animated text/subtitles,
speed ramps, online AI editing and paid-provider qualification.
