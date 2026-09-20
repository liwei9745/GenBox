# W3-2 L4 Candidate Acceptance

Date: 2026-09-20  
Status: PASS - visual-local scope under approved C1/C2/C3; additional audio
qualification DEFERRED, not passed.

Final source `447a39b` passed the whole repository: **3662 passed in 1542.44s**,
no skips/failures. Independent scoped reviews have no remaining P1/P2.
See `VIDEO-WORKBENCH-W3-2-L5-ACCEPTANCE.md` for process/privacy evidence,
failed-run history, exact-source identity and final gate. The dated intermediate
entries below are historical; their pending actions are superseded by this exit.
No online model, public API, AI-first UI or semantic editing quality is claimed.

## Scope

This checkpoint covers the local, offline L4 candidate path in the approved
W3-2 contract revision 1.0-rc3:

- ffprobe/ffmpeg qualification with a shared wall deadline and cancellation;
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
  native sample boundaries. Native long-source/offset/gap coverage remains open.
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

## Durable Materialization And Execution Follow-Up

2026-09-20, local changes after `968c97e`:

- Stage paths derive from backend task IDs. Directory, original-file and
  manifest identities are separately committed before subsequent writes.
  Original bytes are written once; publication renames the same directory.
- Failed output cleanup uses persisted identities and exact known entries.
  Verified cleanup releases media capacity in the terminal task transaction.
  Unknown/substituted entries or already-published quarantine retain capacity.
- A failed durability acknowledgement after final state replacement still
  reports `conflict`, even when a completed record can be read back. Published
  bytes remain intact and task replay never dispatches another callback.
- Qualification shares a 120-second wall budget across native commands,
  Python timestamp/sample validation, source audio comparison and acceptance.
  Nested checks cannot extend it. Live cancellation signals the native worker;
  cancellation replay reconciles a persisted flag after an uncertain commit.
- Native decoder stdout streams into a retained issued handle with explicit
  byte caps; neither ffprobe nor ffmpeg reopens an output pathname. Parsing
  reads that same handle. Cleanup retains substituted paths.
- Transient timeout/dependency failures leave prepared acceptance reserved
  and retryable instead of classifying unverified content as corrupt.

The first execution-budget test run found three failures: cancellation used an
unsupported persisted reason code, and asset lookup hid a deadline error.
These were fixed without broadening the persisted error vocabulary; cancellation
keeps its existing conservative state/flag, and lookup propagates timeouts.
That failed run is not acceptance evidence.

Latest unchanged-production-source commands:

```text
python -m pytest -q tests/test_video_workbench_ai_candidate_execution.py tests/test_video_workbench_worker_lifecycle.py tests/test_video_workbench_ai_candidate_formats.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
29 passed in 48.87s
python -m pytest -q tests/test_video_workbench_ai_candidates.py tests/test_video_workbench_ai_candidate_allocations.py tests/test_video_workbench_ai_candidate_audio.py -W error::pytest.PytestUnhandledThreadExceptionWarning
59 passed in 142.19s
python -m pytest -q tests/test_video_workbench_ai_store.py tests/test_video_workbench_ai_records.py -W error::pytest.PytestUnhandledThreadExceptionWarning
295 passed in 8.26s
python -m pytest -q tests/test_video_workbench_ai_lifecycle.py tests/test_video_workbench_ai_runner.py tests/test_video_workbench_jobs.py tests/test_video_workbench_media.py tests/test_video_workbench_mp4_refs.py tests/test_video_workbench_ai_isolation.py -W error::pytest.PytestUnhandledThreadExceptionWarning
274 passed in 214.52s
```

These cover identity commits before/after faults; known-cleaned repeated
failures; unknown staging retention; actual new-service restart after each
issuance boundary and publication; native child termination and cancellation
replay; total-budget expiry before publication; output-path substitution;
stream-output limits; transient prepared recovery; wrong canvas/FPS/duration/
pixel format; measured VFR mismatch; and silent VP9/WebM acceptance.
WebM audio is NOT covered or claimed.

Independent read-only follow-up closed the scoped uncertain-final-commit,
native output-path, cancellation replay and transient-recovery findings.
Reviewer inspected code/tests and ran whitespace checking, not pytest.
Coordinator compilation and whitespace checks also passed. These are scoped
runs, not a new full-repository acceptance. The remaining L4/L5 gates below
are unchanged.

## Physical Capacity Follow-Up

2026-09-20, local changes after `9ff798e`:

- Measure actual files, including unknown nested entries, in allocated staging
  and candidate directories. Charge at least the recorded reserve/allowance,
  counting excess retained bytes without double-counting a normal rename.
- Reject unowned AI-looking paths, duplicate allocation claims, unreadable
  trees, links, hardlinked files, changing measured entries and excessive
  traversal. Released allocations with remaining directories block admission.
- Source-side `.frames-*`, `.audio-*` and `.audio-frames-*` decoder remnants
  also block admission; no file is deleted to make capacity available.
- Queued cancellation releases capacity only when both its asset and
  deterministic stage directory are absent.

Executed commands:

```text
python -m pytest -q tests/test_video_workbench_ai_candidate_allocations.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
26 passed in 63.00s
python -m pytest -q tests/test_video_workbench_ai_candidates.py tests/test_video_workbench_ai_lifecycle.py tests/test_video_workbench_ai_runner.py -W error::pytest.PytestUnhandledThreadExceptionWarning
242 passed in 355.95s
python -m pytest -q tests/test_video_workbench_ai_candidate_allocations.py tests/test_video_workbench_ai_candidate_audio.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
41 passed in 70.37s
python -m compileall -q video_workbench/ai/lifecycle.py tests/test_video_workbench_ai_candidate_allocations.py
git diff --check
```

The first two runs precede source-side scratch detection. The final 41-case
run covers that fix and the additional accounting tests on unchanged production
source. Counts overlap; do not sum. Root-cap arithmetic is tested with substituted
snapshot IO/byte measurements, not claimed as real multi-project integration.
Link rejection includes injected Windows-compatible behavior, not a native
symlink-platform qualification. Compilation and whitespace checks passed.

Independent read-only review identified the missing source-side decoder
accounting; the fix was rechecked with no remaining scoped P1/P2 findings.
Reviewer did not rerun pytest. This closes this bounded fix, not L4 acceptance.

Resume: the user now requests a checkpoint followed by a remaining L4/L5
audit and shortest delivery path. Do not begin another implementation packet
during that audit. Audio-policy/contract changes require a proposal first.

## Remaining L4/L5 Work

### R1 Non-Audio Adoption Evidence

2026-09-20, after `e13cbda`, production source unchanged from `0351e32`.
Only `tests/test_video_workbench_ai_candidates.py` changed in this packet.

```text
python -m pytest -q tests/test_video_workbench_ai_candidates.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
58 passed in 168.72s
```

This is the complete candidate test file, including existing and new tests;
do not add its count to older overlapping runs. New evidence establishes:

- Schema-1/2 start, middle and end selections replace only the chosen range;
  prefix/suffix, other picture clips, references, independent audio track,
  schema/output profile and source bytes survive in a populated new project.
- Splitting 18 clips produces 20; splitting 19/20 clips is refused before an
  acceptance/project write. Timeline starts and unique IDs remain valid.
- Missing/changed unrelated unselected assets block adoption.
- Wrong-owner preview/accept/discard cause no mutation; ordinary save and
  export independently reject private candidates, even with an injected
  project-file bypass.
- Accepted candidates support ordinary save and a real local original-source
  export; the output is derived, originals remain intact, and no library
  publication occurs.
- Prepared destinations cannot be ordinarily saved or discarded; recovery
  allows the later save. Before/after injected prepared/final receipt commits,
  retry follows the recorded destination rather than making another fork.
- Missing/corrupt completed destinations are never recreated by replay.

Audio-track retention here verifies existing project data preservation only:
no audio strategy, model output policy, composition or timing behavior changed.
This is local synthetic evidence, not online instruction-following. Independent
read-only review found no P1/P2 defect in the appended tests and confirmed the
named paths are exercised. Reviewer did not rerun pytest. Compilation and
whitespace checks passed. Saved test checkpoint: `21a1b26`.

Review limitations at `21a1b26`:

- The exported candidate equals the source fixture; no decoded output-pixel
  assertion proves a visual edit. Distinct green partial candidates are
  structurally checked, but not exported by those tests.
- Acceptance uncertainty injections target `_commit`, not actual fsync calls.
  Existing AIStore/project fsync/replace tests are separate evidence; integrated
  restart and write/callback counts remain to be verified.
- Partial replacement starts from an untrimmed saved source clip, not a clip
  with an already nonzero source-in point.

### R1 Trimmed Selection And Distinct Visual Export Follow-Up

2026-09-20, after `37c6e44`; production and contract unchanged.

```text
python -m pytest -q tests/test_video_workbench_ai_candidates.py -k "accepted_candidate_reuses_existing_save_and_export or partial_adoption_of_already_trimmed_source" -x -W error::pytest.PytestUnhandledThreadExceptionWarning
3 passed, 57 deselected in 16.22s
```

The first selected run failed because the new native pixel-verification call
used the default probe worker with a decode timeout. The test now explicitly
uses `kind="decode"`; no production limit was changed. The successful command
above reruns all changed/added tests. Compilation and whitespace checks passed.
The 58-case previous run remains historical, not a run of all 60 current cases.

- A one-second green synthetic candidate replaces the middle of a two-second
  source, is adopted, ordinarily saved and exported through the existing service.
  Both source and export are natively decoded into 60 frames at 16x9 RGB.
  Every output frame is compared: first/last 15 match the corresponding source
  frames within mean per-channel error <5; middle 30 match green within <5,
  while original middle frames differ from green by >25. Native frame count,
  duration, unchanged source/project/candidate bytes and no publication are
  also asserted.
- Schema-1/2 clips already trimmed to source [0.5s,2s) accept a [0.75s,1.75s)
  candidate selection. Exact retained source intervals, new timeline offsets,
  clip IDs and original bytes are asserted.

This closes the two named local evidence gaps (trimmed source and distinct
visual output through export). It is downsampled synthetic-pixel verification,
not full-resolution/perceptual fidelity or actual model instruction-following.
Process-level restart/privacy and final-source regression remain open.
Independent read-only recheck found no actionable P1/P2 in the test-only
follow-up. Reviewer confirmed the named assertions and retained the limits:
one silent synthetic H.264 fixture, not general native-PTS/VFR, provider or
full-resolution fidelity evidence. No reviewer test rerun; no L4/L5 acceptance.

L4 and L5 remain unaccepted. The user's subsequent instruction prohibits new
features/audio expansion in this turn and requests report revalidation and a
minimal proposal. `VIDEO-WORKBENCH-W3-2-VISUAL-FIRST-PROPOSAL.md` classifies:

- Mandatory safety/correctness: remaining integrated restart/privacy and exact
  destination/write-count evidence; keep all closed quota/claim/source-retention
  fixes, without adding another generic hardening campaign.
- Current non-audio contract: silent VP8 candidate admission and long-source
  visual selection; trimmed selection/distinct export gaps now have the scoped
  evidence above.
- Current audio contract: native delayed/gap/sample-boundary/long-source and
  WebM-audio qualification. Still pending, not waived; do not expand this work
  while the visual-first scope amendment awaits a decision.
- Stage gate: independent integrated review and frozen-source full regression.
- Deferred enhancement: local soundtrack composition, normalization/retiming,
  more providers, manual editing features and visual redesign.

This file intentionally does not claim L4 or L5 completion.

## Approved Visual-First Follow-Up

USER-CONFIRMED on 2026-09-20: revision 0.1 C1/C2/C3 is approved.
Additional audio qualification listed above is deferred, not passed. Strict
`preserve_source`, consent, schema and timing semantics remain unchanged.
No soundtrack composition, audio expansion or online operations are authorized.

After checkpoint `4a08fdb`, candidate probing and manifest parsing admit silent
VP8 only on the internal AI-candidate path. Ordinary import probing remains
VP9-only for WebM; manifest parsing never replaces independent candidate claims.
Independent read-only review found no scoped P1/P2; no reviewer pytest rerun.
The reviewer did not claim VP8-specific export/forged-manifest coverage.

```text
python -m pytest -q tests/test_video_workbench_ai_candidate_formats.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
8 passed in 30.02s
python -m pytest -q tests/test_video_workbench_ai_candidate_formats.py tests/test_video_workbench_media.py tests/test_video_workbench_media_boundaries.py tests/test_video_workbench_ai_candidate_audio.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
70 passed in 72.89s
```

The second run includes the new long-source test: a real 130-second silent
synthetic source is imported, a saved [125s,128s) clip selects [126s,127s),
and the candidate is adopted between exact original prefix/suffix intervals.
Original bytes/project remain unchanged. The first isolated long-source run
failed because its test canvas contradicted the preserve-canvas policy; the
synthetic source was corrected to 640x360. No production limit was loosened.
The two runs overlap and are not additive. Real-process integration/privacy,
final review and frozen-source full regression remain open.
