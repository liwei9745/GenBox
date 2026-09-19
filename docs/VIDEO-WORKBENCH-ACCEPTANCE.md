# Video Workbench Acceptance Matrix

Date: 2026-09-19. Revision: 0.9 (proposed AI-first subcases; frozen gates unchanged).
Status: **WB-0, confirmed WB-1 and bounded WB-2 local scope PASS.
Full multi-phase cases and live/platform acceptance remain open.**
No historical generation test result counts as workbench acceptance.

## WB-2 Export Evidence

Final [WB-2 ledger](VIDEO-WORKBENCH-WB2-ACCEPTANCE.md) supersedes pending
whole-phase statements below: production checkpoint `fd58b6e` passed **2720**
full-suite tests; two later test-only complete-envelope/restart cases passed
separately. Local VA-05/06/07 and designated VA-12/13/15/20 subcases are accepted.
Live AI, abnormal power-loss guarantees and packaged-platform cases are not.

The [W2-3 packet](VIDEO-WORKBENCH-W2-3-EDITOR-RENDER.md) owns the auxiliary
editor and mixed-media render evidence. The
[W2-4 packet](VIDEO-WORKBENCH-W2-4-EXPORT.md) records durable export backend
tests and independent review on 2026-09-19. These supersede older NOT RUN
subcases only at their tested scope:

- VA-07: immutable submit snapshot, real decodable local export, portrait
  output, independent derived digest claim and explicit idempotent publication
  are locally tested through the API.
- VA-12/13: exact auth/CSRF/error envelopes, bounded cancellation, cleanup
  pending, known staging identity, interrupted recovery without rerender,
  source changes and no-clobber publication have focused local evidence.
- Final export contract file: **71 passed in 51.58s**. Render suite:
  **35 passed in 90.48s**. Independent review's two findings were fixed and
  passed focused tests plus read-only re-review.
- VA-07/12/15 UI: 17 real export browser cases plus the scoped 20-clip timing
  test passed together (**18 passed in 138.18s**) after independent review fixes.
  Covers explicit confirmation, mixed output playback, publish, cancellation,
  refresh, uncertain response/auth recovery, safe failures and cleanup pending.
  Two concurrent cleanup cases and normal router shutdown also passed.
- VA-20 local timeline sample: 120 seconds / 20 picture clips / independent
  audio / 1080p source; ten warm opens max 46.60 ms, 100 move/undo/redo actions
  p95 49.90 ms. Other edit-operation latency is not inferred from this sample.
- Final production-source regression and acceptance reconciliation passed;
  complete-envelope A/V/memory and true process-restart browser evidence are
  in the final ledger. Online AI and packaged-platform cases are unchanged.

## W1-5 Local Evidence Update

The [integrated packet](VIDEO-WORKBENCH-W1-5-INTEGRATION.md) records current
review, regression and measurement results. This supersedes the older table's
UI `NOT RUN` entries only for the observed W1-4 local workflows; later timeline
and packaged requirements remain unchanged.

- VA-01/02/03: real browser save/reopen/conflict, file picker/drop,
  lazy/digest-bound library registration and media URL cleanup are verified.
  Lost accepted-response coverage proves no automatic resubmission, not
  automatic discovery of an unknown job ID.
- VA-12/15: integrated review found and fixed premature terminal reporting
  before cleanup. Delayed-cleanup API/browser tests and independent recheck pass.
- VA-20: warm 21-reference project shell p95 223.93 ms; 20-item library page
  p95 174.17 ms on the recorded Windows hardware. The frozen two-minute
  timeline, seek/actions/export and A/V-sync benchmarks remain NOT RUN.
- VA-04/13: earlier local boundary/auth/error fixtures remain evidence.
  Physical byte-limit stress, broader hostile corpus, deployment access logs
  and packaged/cross-platform execution are not promoted to PASS.

Whole-phase completion still requires the final evidence/remaining-gap decision
and stable integrated checkpoint. No contract target is silently reduced.

Superseding final update: the user confirmed phase-local ownership; the W1-5
packet records 30 presented proxy seeks (p95 18.80 ms), three real native
cancellations, stable independent review and **2273 passed** in the full run.
WB-1 local scope is accepted. W2 internal intervals plus existing project/API
tests pass **205 tests** independently repeated; this does not pass whole
VA-05, timeline/export or online-edit cases.

## WB-1 Backend Local Evidence

See [the integration checkpoint](VIDEO-WORKBENCH-W1-2-INTEGRATION.md),
[the local lifecycle checkpoint](VIDEO-WORKBENCH-W1-2-LIFECYCLE.md), and
[diagnostics/catalogue/fault evidence](VIDEO-WORKBENCH-W1-2-USABILITY.md), and
[boundary/index/interrupt evidence](VIDEO-WORKBENCH-W1-2-BOUNDARIES.md), and
[candidate backend evidence](VIDEO-WORKBENCH-W1-2-PICKER.md), and
[project backend evidence](VIDEO-WORKBENCH-W1-3-PROJECTS.md) for
commands, runtime, fixtures, ownership and limitations. These are subcase
results, not phase acceptance:

| Case | Observed subcase | Result | Still required |
| --- | --- | --- | --- |
| VA-01 | Create/read/save/reopen, optimistic revisions, simultaneous saves, real process exit before/after replace, invalid/corrupt-schema preservation | PASS locally (backend) | W1-4 browser refresh/reopen journey and full integrated review; no power-loss guarantee |
| VA-02 | Synthetic external media API, hashes, repeated request and original preservation | PASS locally | File picker/drop UI and complete interrupted-upload recovery |
| VA-03 | Exact registration, managed-asset thumbnails/index, authenticated candidate keyset pagination and lazy PNG/MP4 previews with digest-bound explicit import | PASS locally | W1-4 picker journey, browser object-URL lifecycle and latency |
| VA-04 | Format/timing/display fixtures, real dimension/audio/stream boundaries, MP4 reference preflight, diagnostics and injected disk/journal failures | PASS locally | Physical maximum-byte stress, broader hostile-container corpus and independent review |
| VA-12 | Cancellation, child termination, leases, disk recovery, multipart spool closure and actual pre-journal crash retention | PASS locally | Browser cancellation journey, operator-assisted orphan repair, remaining fault matrix and later upstream-unknown cases |
| VA-13 | Auth/CSRF, single-workspace ownership, path/reparse guards, candidate input validation and bounded errors | PASS locally | Independent integrated review, private-data deployment access-log redaction and broader hostile-media coverage |
| VA-15 / VA-16 | Workbench UI and packaged execution | NOT RUN | Implement and verify at their designated gates |

The old-generation regression suite is compatibility evidence only. No online
Provider acceptance or paid generation was performed.

## WB-0 Preparation Gates

These gates certify preparation artifacts, not product implementation:

| Gate | Expected proof | Result |
| --- | --- | --- |
| WB0-01 Stage goals | G0-G8 ledger and dependency graph in `VIDEO-WORKBENCH-PLAN.md` | PASS |
| WB0-02 Read-only feasibility | W0.2 media, W0.3 provider and W0.4 UX reports; no private upload or paid call | PASS |
| WB0-03 Contract freeze | Core/provider/UX contracts contain first-release scope, schema, limits and error boundary | PASS |
| WB0-04 Acceptance freeze | VA-01 through VA-20 map to phases; WB-0 targets and later live gates remain explicit | PASS |
| WB0-05 Agent protocol | Coordinator ownership, WB1 packets and independent review boundary are recorded | PASS |

The evidence for these gates is the WB-0 document set at commit `44c3f27`
plus the follow-up freeze revision. They do not mark VA-01 through VA-20 as
passed.

## Requirements And Cases

| Case | Requirements | Expected proof | Phase |
| --- | --- | --- | --- |
| VA-01 | VW-01 | Create/save/reopen; restart restores project; stale revisions cannot overwrite; invalid schemas preserve prior snapshot | WB-1, WB-2 |
| VA-02 | VW-02, VW-11 | File picker and drop import image/video/audio; bytes validated; interrupted/duplicate uploads safe; originals unchanged | WB-1 |
| VA-03 | VW-03, VW-04 | Exact-ID library registration; paginated search; lazy thumbnails; no substring substitution or eager Base64 gallery | WB-1 |
| VA-04 | VW-04, VW-11 | Codec/rotation/VFR fixtures, no-audio clip, corrupt file, oversize dimensions, network playlist, probe timeout and disk-full handling | WB-1 |
| VA-05 | VW-05 | Trim/split/reorder/duplicate/delete; still duration; gain/mute; undo/redo; invalid ranges rejected | WB-2 |
| VA-06 | VW-01, VW-04 | Missing source is visible; explicit relink validates content/type/duration; save conflict preserves user draft | WB-2 |
| VA-07 | VW-06 | Mixed-media timeline exports decodable MP4 with expected frames/audio; immutable revision; original hashes unchanged | WB-2 |
| VA-08 | VW-07, VW-11, VW-13 | Capability preflight rejects invalid source/reference roles, model/profile and expired confirmation before any upload/paid call | WB-3 |
| VA-09 | VW-08 | All six presets and free edit produce visible editable intent; conflicting preserve/change fields block submit | WB-3 |
| VA-10 | VW-09 | Linked comparison, retained original/candidate, revision-safe acceptance, mismatch rejection and explicit audio handling | WB-3 |
| VA-11 | VW-10 | Duplicate click, refresh, restart, timeout-after-POST and late results never trigger duplicate paid submissions | WB-3 |
| VA-12 | VW-10, VW-11 | Cancel local work; distinguish upstream unknown; cleanup confined; referenced sources and active leases retained | WB-1 through WB-3 |
| VA-13 | VW-11 | Auth/CSRF, ownership, path/reparse escape, hostile media, SSRF/redirect and secret-redaction tests | Every implementation phase |
| VA-14 | VW-12 | Existing native Google, gateway, provider selection, composer and generation experience regression tests | WB-4 |
| VA-15 | VW-01, VW-05, VW-10 | Responsive workflows, keyboard alternatives, focus, no overlaps, truthful save/progress state | WB-2 through WB-4 |
| VA-16 | VW-12 | Clean packaged runtime: dependencies, codec behavior, import/restore/render on declared supported clients/container | WB-4 |
| VA-17 | VW-07, VW-09 | Explicitly authorized real online video edit, locally playable candidate, user comparison and acceptance | WB-3, WB-4 |
| VA-18 | VW-13 | Two fake adapters with different transport shapes pass the same interface tests; no Google fields in shared UI/project schema | WB-3 |
| VA-19 | VW-11, VW-13 | Provider switch invalidates consent; unsupported options are not dropped; gateway/model listing cannot self-grant editing capability | WB-3 |
| VA-20 | VW-04, VW-05, VW-06 | Reproducible local performance baseline and agreed budgets on fixed fixtures/hardware | WB-0, WB-4 |

## Media Fixture Set

### Proposed AI-First Subcases (2026-09-19)

The following WB-3/4 refinements map to existing case IDs, do not mark them
passed, and require contract/type review before implementation. All are
**NOT RUN**. Frozen WB-1 gates and performance targets remain unchanged.

| Parent case | Added evidence requirement |
| --- | --- |
| VA-08/19 | Understanding and editing are separately qualified and authorized; input/model/instruction changes invalidate the corresponding plan; selecting an asset sends nothing to a provider |
| VA-09 | Original instruction, target description and modify/preserve fields remain visible/editable; ambiguity blocks submission; declining analysis permits manual target input without a false AI-analysis claim |
| VA-11/12 | Cancelled/stale analysis never triggers editing; unknown paid outcomes never auto-retry or auto-switch providers |
| VA-13 | Subtitles, filenames and understanding output cannot execute commands, fetch arbitrary URLs or silently expand uploaded media |
| VA-17 | Authorized simple/difficult cases for each preset family record requested changes, collateral changes, temporal/motion continuity and audio; untested profiles remain experimental |
| VA-18 | Understanding-only fake profile cannot register as an edit provider; shared state contains no vendor wire fields |

The [knowledge base](VIDEO-WORKBENCH-OMNI-ALIGNMENT.md) owns source attribution
and test-design rationale. Research benchmark scores are never product success
rates. Fake tests and local decodability cannot substitute for visual acceptance.

### Existing Local Fixture Requirements

Use generated synthetic fixtures or redistributable fixtures with provenance:
short CFR video with audio, VFR video, portrait/rotation metadata, silent clip,
PNG/JPEG/WebP stills, supported WAV/MP3 audio, mixed sample rates, corrupt
containers and boundary-limit files. These match the frozen WB-1 planning
matrix in the core contract; do not silently expand support.

Record source checksums, duration/time-base metadata and expected rendering
outcomes. Never include user footage, private prompts or real credentials.
AI-quality examples need authorized reference footage separate from fixtures.

## Frozen Measurement Targets And Phase Ownership

The frozen test envelope is a two-minute project with
20 picture clips, one audio track and 1080p source media; proxy preview up to
720p. Record OS, CPU, RAM, storage, codec build, browser and cache state.

- Warm project open: usable controls within 2 seconds, excluding full media
  decoding and network provider discovery.
- Warm proxy seek: p95 visible response within 500 ms over 30 seeks.
- Local timeline controls: p95 feedback within 100 ms over 100 actions.
- Export duration: within one project frame; synthetic A/V sync within 50 ms.
- No cumulative drift beyond the chosen tolerance after repeated clip splits.
- Cancellation: acknowledge within 1 second; owned local worker stops within
  5 seconds or reports bounded cleanup-pending state.

The user confirmed [phase ownership](VIDEO-WORKBENCH-W1-5-GATE-DECISION.md)
on 2026-09-19: WB-1 owns existing shell/proxy/cancellation measurements;
WB-2 owns the two-minute timeline, controls, export and A/V envelope;
WB-4 owns packaged-platform revalidation and the specified hardening cases.
The 30-seek and cancellation local measurements now have evidence in the
[W1-5 packet](VIDEO-WORKBENCH-W1-5-INTEGRATION.md); later cases remain NOT RUN.
Targets may be revised only through a contract change.
Record render time and memory, but do not promise real-time
encoding across all machines. Cloud latency is measured separately and is not
included in local-interaction promises.

## Test Layers And Evidence

Unit tests cover schema/timeline math, serializers and capability mapping.
Route tests cover auth, validation, idempotency and safe errors.
Integration tests use actual media processing, storage faults and restart.
Browser tests cover user journeys and viewport screenshots.
Live AI tests require per-attempt authorization; CI only uses mocks/fixtures.

Existing baseline commands (not executed for this documentation change):

```powershell
python -m pytest tests/test_google_native_video.py tests/test_gemini_official_diagnostics.py tests/test_provider_model_categories.py -q
python -m pytest tests/test_google_video_browser.py tests/test_video_composer_browser.py tests/test_generation_experience_browser.py -q
```

New suite names/commands are added only when files exist. Do not report a planned
command as runnable verification. Full regression and release checks follow
DEVELOPMENT-LIFECYCLE.md when WB-4 reaches release preparation.

Each evidence entry names case IDs, code commit, runtime identity, fixture
digests, exact command, result, limitations and reviewer. Screenshots alone do
not prove request correctness, durability, billing behavior or output quality.

## Exit Rules

Use NOT RUN, PASS, FAIL, BLOCKED and NOT APPLICABLE with reason.
Only mark PASS for observed evidence. A conditional feature can be unavailable,
but must not be counted as an accepted requirement.

No open critical data-loss, auth, secret leakage, duplicate-billing or corrupt
output defect may be deferred to declare completion. Mock-only AI behavior is
labelled mock-only. WB-2 can be accepted as a local editing slice while WB-3
remains pending; the whole AI workbench remains incomplete.

Release is a separate gate from local implementation and user acceptance.
Independent review, authorized real edits and packaged-runtime results remain
pending until recorded. Do not update historical extension-phase statuses.
