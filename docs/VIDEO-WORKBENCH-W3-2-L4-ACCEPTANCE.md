# W3-2 L4 Candidate Acceptance

Date: 2026-09-20  
Status: In progress; local implementation evidence only.

## Scope

This checkpoint covers the local, offline L4 candidate path in the approved
W3-2 contract revision 1.0-rc3:

- ffprobe/ffmpeg qualification of edit output (total deadline remains open);
- private candidate materialization and owner-bound claims;
- decoded timing, container, codec, canvas, pixel-format and audio facts;
- mismatch candidates for complete but policy-incompatible output;
- populated-project acceptance and crash recovery.

No provider call, private upload, public route, dependency installation,
production mutation, push or release is included.

## Evidence Run

Working tree: `GenBox-wb1-20260918`  
Branch: `codex/wb1-baseline-20260918`

Commands executed:

```text
python -m pytest -q tests/test_video_workbench_ai_candidates.py
python -m pytest -q tests/test_video_workbench_ai_records.py tests/test_video_workbench_ai_lifecycle.py tests/test_video_workbench_ai_runner.py
python -m compileall -q video_workbench
git diff --check
```

Historical results at or before source checkpoint `b9abeca`:

- candidate suite: **12 passed in 34.38s**
- records/lifecycle/runner regression: **445 passed in 277.61s**
- L1-L4 plus project/export/storage/jobs scoped regression:
  **1156 passed in 311.35s**
- Python compilation: passed
- whitespace check: passed

The candidate suite uses the real local media manager and synthetic fixture
video. It exercises private candidate preview/discard, normal asset isolation,
populated-fork acceptance, source/candidate tamper detection, missing/exact/
conflicting destination recovery, invalid bytes, and a fully decodable policy
mismatch (`av-aac.mp4`) that remains non-accepted.

## Implemented In This Checkpoint

- Actual container identification is derived from ffprobe `format_name`, not
  only the filename extension.
- Unknown streams, multiple video/audio streams, rotation metadata and
  unsupported container families fail closed.
- Candidate facts include frame timestamps and cadence measurements. Acceptance
  checks first PTS, cadence error, integer duration, output policy, and canvas.
- Audio facts are decoded to canonical little-endian binary64 PCM with chunked
  sample hashing. Selected intervals use the shared video timeline and exact
  native sample boundaries. Full shared-deadline and long-source coverage are
  not yet verified; per-command limits are not a total work budget.
- `preserve_source` compares selected source/candidate PCM facts rather than
  trusting compressed metadata.
- Private mismatch candidates are not ordinary assets and cannot be accepted.
- Staging cleanup is safe when no stage was allocated.
- Prepared acceptance recovery was exercised through a fresh `AssetService`
  initialization; an exact destination was completed and the candidate became
  accepted without recreating the project.

## Interruption Recovery And Review Fixes

2026-09-20: the previously running full-repository command completed:

```text
python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning
1 failed, 3546 passed in 1517.72s
```

It started on `b9abeca`, and source changed during execution. This is diagnostic
evidence, NOT final-source acceptance. The failure was
`test_ai_import_has_no_runtime_side_effects`: its exact export list still
expected the W3-1 surface without the approved W3-2 `AIWorkflow`. The expectation
now includes that class and checks its module; all filesystem-write, network,
subprocess and thread-start import guards remain.

Verified intermediate scoped runs (overlapping; do not add their counts):

- candidate + initial audio suites: **29 passed in 90.78s**.
- isolation + candidate + initial audio + runner: **145 passed in 295.08s**,
  before the subsequent three review fixes below. Additional test-only audio
  cases were added after collection and are not included in that count.
- expanded audio suite: **9 passed in 34.49s**. This uses synthetic 1.92-second
  mono AAC media with 92160 decoded samples. Equal PCM qualifies; changed tone
  is rejected by preservation and permitted only by the generated-audio policy.
  Schema-1 refuses audio, and pure interval tests reject gaps, overlaps and
  fractional-sample boundaries. Delayed timeline coverage here is a helper
  test, not a native delayed-audio integration fixture.

Independent review of `b9abeca` found eight issues. Fixes now cover immutable
accepted-asset claim checks, exact original acceptance replay, later ordinary
source/destination saves, post-publication error reconciliation, reservation-
aware staging settlement and cancellation checks before completion. Recursive
candidate cleanup was replaced by exact-entry identity checks and nonrecursive
removal; durable issuance before writes remains unresolved.

The first fix review additionally found three issues: private/prepared
acceptance did not use the strengthened verifier; candidate path lookup could
abort queued cancellation; and explicit `recover(owner)` omitted prepared
acceptances. Fixes reuse the verifier before acceptance/recovery, guard the
non-mutating target check, and invoke candidate recovery from the internal
recovery port. Targeted tests cover these cases plus project/root metadata
capacity pressure.

Queued, never-dispatched tasks now release unused physical reservations only
when the target is verifiably absent. Unexpected assets or unverifiable paths
remain quarantined and untouched. Failed decoding after actual allocation
still requires a verified-cleanup release path.

### Latest Fix Verification

Production source was held unchanged during this run:

```text
python -m pytest -q tests/test_video_workbench_ai_candidates.py tests/test_video_workbench_ai_candidate_audio.py tests/test_video_workbench_ai_isolation.py -W error::pytest.PytestUnhandledThreadExceptionWarning
54 passed in 139.54s
python -m pytest -q tests/test_video_workbench_ai_lifecycle.py tests/test_video_workbench_ai_runner.py -W error::pytest.PytestUnhandledThreadExceptionWarning
207 passed in 307.71s
```

This includes the private/prepared claim-substitution cases, conservative
queued cancellation/recovery, exact post-publication recovery through the
internal service port, repeated cancellation capacity reuse, and project/root
metadata-capacity pressure. Python compilation also passed.

Independent read-only recheck found no remaining P1/P2 in the three scoped
follow-up fixes. The reviewer did not rerun tests; the command above is
coordinator execution evidence. This scoped closure does not close the
remaining L4 gaps or accept L4/L5.

Resume from this local fix checkpoint on `codex/wb1-baseline-20260918`.
Next implement durable materialization identity issuance before any subsequent
write/publication in `video_workbench/ai/candidates.py`, with interrupted-write
and unknown-remnant tests. Then close cleaned-failure capacity and shared
deadline/native-cancellation gaps. Do not rerun the 25-minute full suite for
each small fix; use affected scoped suites until L4's acceptance blockers close.
The final frozen-source whole-suite gate remains mandatory for L5.

## Remaining L4/L5 Work

- Finish native delayed-start/gap/sample-boundary audio and long-source tests.
- Record issued directory/file identities durably before subsequent writes;
  preserve unowned crash remnants rather than deleting by pathname.
- Enforce one 120-second qualification wall deadline and native cancellation,
  not independent 120-second allowances per subprocess.
- Release failed-output physical reservations only after verified cleanup.
- Exercise wrong codec/FPS/canvas/pixel-format and VFR outputs with explicit
  assertions for candidate disposition and task state; qualify WebM without
  weakening legacy ingest rules.
- Complete allocation, reservation, quarantine and settlement fault coverage;
  the current scoped run is not the final full-repository regression.
- Add corruption/ownership/restart cases for prepared acceptances and ordinary
  project mutation blocking.
- Finish independent read-only review, fix remaining findings, then run the exact
  L1-L4 scoped regression and L5 integrated local restart/privacy/full suite.

This file intentionally does not claim L4 or L5 completion.
