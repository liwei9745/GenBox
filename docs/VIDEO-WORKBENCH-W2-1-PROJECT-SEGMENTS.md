# W2-1: Persist Verified Video Segments

Date: 2026-09-19. Status: bounded backend slice PASS, scoped re-review complete.
Baseline: `06cb37a`, branch `codex/wb1-baseline-20260918`.
Parent: core contract 0.2; W2-0 interval packet; unattended protocol.

## Scope And Ownership

Coordinator owns `projects/schema.py`, `projects/store.py`, matching project
tests and this packet. Reuse the independent reviewer after a stable delta.
Scoped compatibility addendum: coordinator also owns the `saveProject` tracks
snapshot in `static/js/workbench.js` and its real API browser regression.
Existing save-as must not lose clips created through the newly supported API.
This adds no controls, style or editing UI.
No changes to auth, shared routes, media admission/worker, dependencies,
existing generation or user runtime files. Only synthetic temporary stores.
No network, paid request, push, release or service restart.

This implements the already frozen seven-field video clip in schema 1, not
an extension of its field set. The W1-3 empty-track restriction explicitly
lasted until this phase. Audio/image clips, candidate refs, gain/mute,
understanding, jobs and export remain unavailable in this packet.
Requirements VW-04/05/11; partial VA-05/06/12/13. No whole WB-2 acceptance.

## Validation

- Exact clip fields: `clip_id`, `asset_id`, `source_in_us`, `source_out_us`,
  `timeline_start_us`, `duration_us`, `playback_rate`.
- IDs use the existing bounded opaque-ID validator. Clip IDs are unique
  across the project. A clip references a listed video asset.
- All times are strict integers, excluding bool. Half-open source interval
  is positive; declared duration must equal out minus in, not be silently fixed.
- Rate is exactly the integer rational `{num: 1, den: 1}`.
- At most 20 picture clips, contiguous from zero in array order, aggregate
  duration at most 120 seconds. Reject gaps, overlap or inconsistent starts.
- Saving resolves each asset only once through the existing owner-bound
  asset service and validates identity, ready state, kind and digest.
  Bounds come from verified managed metadata, never browser source duration.
- Reading checks structural consistency without requiring missing sources
  to reappear or touching the file. Save rechecks sources under existing locks.
- An unavailable retained asset may keep ONLY a fully equal validated clip object
  with the same asset-ref triplet. Rename/save/read remains possible.
  Object equality covers all fields, not JSON whitespace or key order.
  A changed range, ID, start, duplication, replacement or newly added clip
  cannot borrow retained-reference permission. Removing a missing clip is
  non-destructive and permitted if remaining clips are valid.
- Missing/corrupt metadata for an otherwise returned asset fails closed.
  Future rendering must revalidate and lease inputs independently; a readable
  project is not export authorization.

## Compatibility And Verification

Empty schema-1 projects remain readable without any rewrite/migration.
Unknown fields/versions remain rejected. Old binaries reject populated
projects without rewriting them; returning to an old binary does not make
new clips editable there. No production data is migrated.

Test strict types, unknown/missing keys, duplicate IDs, track limits, exact
120-second endpoint, long-source late intervals, source overrun, stale
revision, detached drafts, retained missing/changed-source behavior,
atomic-write failure and genuine synthetic-video API save/read/restart.
Retain prior process-crash/auth/storage regression coverage.

## Omni Alignment And Handoff

This supplies an explicit source interval for the later prompt-edit intent.
It does not copy sampling parameters or imply an online editing capability.
The fixed source/PDF identities remain in `VIDEO-WORKBENCH-OMNI-ALIGNMENT.md`.
After backend verification, UI source selection needs its own bounded packet.
Audio/AI additions require the separate consolidated contract decision.

## Evidence

Independent plan review accepted the frozen-field/missing-source scope.
Initial code review found shell save-as omitted loaded clips. Coordinator
added only tracks snapshot preservation; ordinary/conflict save-as now have
real API browser regressions. No new editing controls are implied.

```powershell
python -m pytest tests/test_video_workbench_project_segments.py tests/test_video_workbench_intervals.py tests/test_video_workbench_projects.py tests/test_video_workbench_project_api.py -q -W error::pytest.PytestUnhandledThreadExceptionWarning
```

**294 passed in 12.94s**; independent review run **294 passed in 14.47s**.
The expanded process-crash fixture initially created one extra empty project,
causing one residual-file assertion failure (293 passed). Corrected fixture
construction, keeping the original strict assertion unchanged.

```powershell
python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning
python -m pytest tests/test_video_workbench_browser.py -q -W error::pytest.PytestUnhandledThreadExceptionWarning
node --check static/js/workbench.js
git diff --check
```

Whole repository: **2416 passed in 518.08s**. Its collection preceded the two
new save-as browser cases. Separate final browser suite: **35 passed in
129.72s**, including those cases; syntax/diff checks passed. Results overlap
and must not be added together or described as a later 2418-test full run.

Real synthetic H.264, H.264/AAC and VP9 import/API save/split/reopen retain
original bytes. Library disappearance/change and process exit before/after
atomic replacement are covered. No user media, cloud calls, export/A/V result
or new timeline performance evidence is claimed.

Independent final re-review accepted the save-as fix and ran the two new
browser cases: **2 passed in 13.18s**. No remaining actionable implementation
finding in the reviewed W2-1 scope. This accepts the packet, not the whole
WB-2 phase or the separate proposed audio/export contract.

Resume from `git status --short`, this packet and the WB-2 contract proposal.
Do not alter schema/audio/export envelopes until explicit proposal approval.
