# W2-0: AI Source-Segment Preparation

Date: 2026-09-19. Status: first internal slice PASS.
Video project integration continues in W2-1; source-selection UI remains pending.
This packet is subordinate to the core contract and accepted W1-5 phase
allocation. It does not enable online calls, migrate stored projects or change
the current schema-1 API behavior.

## First Bounded Slice

Implement an internal, side-effect-free video-interval domain module and tests.
This prepares the math used by later source selection without shipping a
nonworking AI button or changing existing project storage. No new dependencies.

Existing frozen clip fields are the target:

```text
clip_id, asset_id, source_in_us, source_out_us,
timeline_start_us, duration_us, playback_rate
```

For the first slice:

- Consume a verified positive integer source duration, not browser metadata.
- Source intervals are integer microseconds, half-open `[in, out)`.
- Require `0 <= in < out <= source_duration`; reject booleans, floats and
  strings rather than coercing them. The 120-second project bound constrains
  the selected duration `out - in`, not source duration or absolute out-point.
  Selecting `[150s, 180s)` from a 180-second source must succeed. Aggregate
  project duration remains a later integration check.
- Duration is computed as `out - in`, never trusted separately.
- Playback rate stays exactly 1. No speed change, padding, rounding or silent
  clamping to make an invalid interval valid.
- Splitting at an interior source timestamp yields contiguous left/right
  ranges whose integer durations add to the original exactly.
- Trimming returns a new value, preserving the input. A rejected edit changes
  neither interval nor source media.
- Unknown keys are rejected by any dictionary conversion. Native paths,
  commands, credentials and model wire fields are outside this module.

Only video interval math is implemented in this first slice. Still duration,
audio positioning/gain/mute, aggregate timeline limits, clip IDs and project
asset ownership are not inferred from it and remain integration requirements.

## Ownership And Verification

Coordinator owns `video_workbench/timeline/` and
`tests/test_video_workbench_intervals.py` for this slice, plus this packet.
No changes to `projects/schema.py`, `projects/store.py`, `api.py`, `main.py`,
UI, media workers or runtime user files. Independent reviewer checks the
packet/implementation; this packet dispatches no additional workers.

Tests cover exact endpoints, reversed/empty/out-of-range intervals, bool/float/
string/NaN/infinity rejection, duration cap, immutability, interior splitting
and repeated split conservation. Tests are pure local Python and never call a
provider, decode private media or submit a job.

Acceptance of this slice means tested domain math only, not WB-2 completion,
saved source selection, timeline playback, export or live AI editing.

## Next Integration Packet

The [W2-1 packet](VIDEO-WORKBENCH-W2-1-PROJECT-SEGMENTS.md) now implements
the reviewed frozen video-clip subset. Audio/export additions remain in the
separate unapproved WB-2 proposal. Original integration checklist:

Before wiring selection into projects, review the complete clip validation
and compatibility plan:

1. Keep existing empty schema-1 projects readable with unchanged bytes.
2. Reuse frozen fields only when their complete semantics are honored.
   Any added audio/intent/lineage fields require explicit schema-version review.
3. Validate asset ID/digest/type and source duration against managed metadata,
   inside existing ownership/revision boundaries. Retained missing sources may
   preserve old data, but must not authorize a new interval or export.
4. Reject invalid spans/track overlap/count/project duration before atomic save.
   Stale saves preserve both the stored revision and user's draft.
5. Add bounded source in/out controls with keyboard alternatives, preview
   mapping and save/reopen tests across four viewports.
6. Export from immutable original-source snapshots, never from preview proxies;
   no UI field or model response may become a raw FFmpeg expression.

The subsequent full WB-2 work still includes the frozen basic operations,
audio policy, undo/redo, source-safe export and performance/A/V tests.

## Omni Alignment

Reference: `VIDEO-WORKBENCH-OMNI-ALIGNMENT.md`, fixed source
`adcee0a4a5b439ad3615f825298221b21177d4e3`, PDF SHA-256
`7ccd3f4631df83bc8dd9111be47ee23a67cf3f82be68f9d2f308180753876269`.

- Paper concept: source video conditions an edit; GenBox chooses an explicit
  source interval without silently adopting the research script's sampling.
- Requirements: VW-04/05/11; future acceptance VA-05/06/07/20.
- Implemented behavior: `timeline/intervals.py` immutable microsecond ranges,
  derived duration, non-expanding trim and exact interior split.
- Live qualification: not applicable; no AI edit is implied by valid intervals.
- Remaining gap: project/UI integration, export, understanding, edit adapters
  and user-confirmed candidate comparison.

## Evidence

WB-1 final-source regression passed before starting this slice:
`2273 passed in 513.53s`. Independent packet review required clarifying that
the 120-second limit applies to selection length, not source length; that
clarification and long-source late-range tests are included.

```powershell
python -m pytest tests/test_video_workbench_intervals.py tests/test_video_workbench_projects.py tests/test_video_workbench_project_api.py -q -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Result: **205 passed in 7.31s**. New module is not imported by runtime routes;
existing schema-1 rejection/preservation behavior remains unchanged. The
whole-suite result above predates this additive internal module; no new full
run is claimed for the W2 slice.

Independent read-only review found no actionable issue and independently
repeated the same three suites: **205 passed in 7.17s**, no skips. This accepts
only internal interval math, not the remaining integration packet.
