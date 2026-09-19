# W2-4 Durable Local Export

Date: 2026-09-19. Status: IMPLEMENTED API AND UI; final regression pending.
Authority: approved WB-2 extension revision 0.1, sections B/C.
Workspace: `GenBox-wb1-20260918`, branch `codex/wb1-baseline-20260918`.
No new packages, model calls, private uploads, service restarts or releases.

## Implemented Boundary

- Strict 15-minute immutable plans bind a saved revision and verified original
  inputs. Submission revalidates the revision, digests and metadata; subsequent
  project edits cannot change an admitted snapshot.
- Owner-bound bounded journals use separate `export_plans` and `exports`
  directories. Existing import recovery cannot interpret them as import jobs.
- Idempotent admission checks existing receipts before expiry. Corrupt journal
  records fail closed rather than being skipped and allowing duplicate work.
- Local jobs expose exact no-store envelopes and sanitized nullable errors.
  Cancellation reaches the existing native worker. Cleanup remains nonterminal
  on failure and retains leases and the shared render reservation.
- Original-source rendering shares proxy capacity. Derived output metadata has
  a separate fixed-profile validator: portrait export does not expand external
  input admission. Finalized export claims independently pin owner, output
  digest, length and metadata before asset access.
- Explicit library publication uses a durable receipt and same-filesystem
  atomic no-clobber creation. Repeats validate existing bytes. Missing or changed
  published files report conflict, never silent recreation or overwrite.
- Restart never starts FFmpeg for an unfinished export. Already atomically
  published results can be verified and reconciled; other work is interrupted.
  Cleanup only handles declared files in the recorded staging-directory identity.

## Local Evidence

All inputs are synthetic fixtures in temporary stores. Counts overlap and must
not be summed as independent acceptance evidence.

- Initial export API and contract run: **65 passed in 37.59s**.
- Original-source rendering: **35 passed in 90.48s**. The cancellation assertion
  now measures a single total five-second budget, including child termination.
- Existing asset/project/job/storage integration:
  **429 passed in 35.82s**.
- Expanded export contract file: **66 passed in 38.00s**, including five new
  lifecycle cases. Those five separately passed in 8.11s.
- Final review-regression file: **71 passed in 51.58s**. Added missing/changed
  derived-list isolation, known pre-link failure retry, post-link failure
  reconciliation and restart-pending missing-target rejection.
- Independent review reproduced two P2 issues: one damaged derived result
  prevented browsing all assets, and a known synchronous pre-link publication
  failure prevented retry. Both were fixed and passed read-only re-review.
  Only individual missing/conflicting results are omitted from listing; direct
  access still fails. Only a live observed failure before linking, with no
  target or temporary residue, may roll back its pending publication intent.
  Restart ambiguity and already-published missing files remain fail-closed.
- Cases include exact request/error envelopes, auth/CSRF before side effects,
  cancellation before publication, safe worker failures, cleanup pending,
  snapshot isolation after submission, source changes, unknown staging files,
  staging identity mismatch, corrupt journals, restart without rerender,
  derived-claim ownership/digest binding and valid portrait export.
- Whole-repository regression: **2694 passed in 826.76s** with
  `python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning`.
  The 71-case focused run includes the final review fixes; the full run began
  before those two fixes and before collection of the five review-regression
  cases. Final integrated UI-source regression remains required.
  No final WB-2 acceptance is asserted by these focused results.

## Remaining Gates

1. Run final integrated-source whole-repository regression after the reviewed
   UI/cleanup fixes below. A diagnostic full run was deliberately stopped
   after independent review found two P2 defects; it is not passing evidence.
2. Reconcile individual WB-2 criteria with the combined evidence and preserve
   the reviewed local checkpoint.
3. Accept WB-2 only with the required combined evidence. Then prepare WB-3
   contracts without starting unapproved online calls.

## Integrated UI And Review

The real UI now confirms immutable plans, submits only on explicit approval,
polls/cancels jobs, previews authenticated mixed outputs and publishes to the
library explicitly. Only opaque project/job/plan/request IDs enter browser
storage; drafts, media and keys do not. An uncertain submission survives refresh
and explicit reconciliation reuses the original key. Publication response loss
also uses the original job and never rerenders.

Independent read-only review found two additional P2 defects:

- 401/403 and transient admission 409 could discard the uncertain intent.
  They now preserve its IDs. Only a preflight conflict returned after existing
  receipt lookup permits a new plan. Lost-ack/auth/conflict/refresh journeys
  verify the same job and exactly one real render.
- Concurrent pending-cleanup observers could regress succeeded to finalizing.
  Pending settlement, terminal publication and resource release now share the
  existing runtime lock with close. Real-service poll/poll and poll/close tests
  verify a single cleanup owner, one release and no terminal regression.

Independent re-review of both fixes found no further blocking issue. The
reviewer did not run the full/browser suites; coordinator results follow:

- Before these two fixes: export/render suites **110 passed in 139.94s**;
  original browser suite **36 passed in 126.31s**. These are scoped historical
  evidence, not the final source baseline.
- After fixes: `python -m pytest -q
  tests/test_video_workbench_export_contract.py -k pending_cleanup_has_one_owner
  -W error::pytest.PytestUnhandledThreadExceptionWarning`
  -> **2 passed, 71 deselected in 5.83s**.
- `python -m pytest -q tests/test_video_workbench_timeline_performance.py
  tests/test_video_workbench_export_browser.py
  -W error::pytest.PytestUnhandledThreadExceptionWarning`
  -> **18 passed in 138.18s** (17 export browser cases and one timing case).
  Desktop 1440x900 and mobile 390x844 plan/result screenshots were inspected;
  real synthetic output decoded and no horizontal page overflow was detected.
- Normal router-lifespan shutdown test -> **1 passed, 36 deselected in 1.43s**.
  The fixture bounds connection draining to one second and no longer uses
  force_exit; it verifies the service closes through lifespan before the
  explicit fallback close. Earlier forced-shutdown passes do not prove this.

### Scoped Timeline Timing

The 18-test run generated a real 120-second project with 20 picture clips,
one independent audio clip and a 1920x1080/30-fps synthetic video source.
Ten warm real-API opens: max/p95 **46.60 ms** (target <=2000 ms).
100 DOM/rAF-timed move-right/undo/redo/undo actions: p95 **49.90 ms**,
max **68.80 ms** (p95 target <=100 ms). This sample does not claim timing of
every edit operation, cold decode, arbitrary user media or cloud inference.
Server metadata/preview requests remained enabled; hashes and saved project
were unchanged. Raw report: per-test `timeline-performance.json` in pytest's
temporary artifact directory; the test regenerates it.

Runtime: Windows 10 build 19045, Intel Family 6 Model 183, 10 physical /
16 logical cores, 16772829184 bytes RAM, Python 3.14.3, Chromium 145.0.7632.6,
FFmpeg 7.0.2 full Gyan build, viewport 1440x900. Warm process/filesystem;
one excluded full open/source decode. Base HEAD `9ceb50e` plus reviewed delta;
measured JS SHA-256:
`a7899267a6b647ebf52fcca10f2ad8a07685de068c25d96598a2422292733269`.
Video source SHA-256:
`555b4b1510d7b5b230f708ec7d91f9e6ed81576b7b264bc7238c2dad446739fb`;
audio fixture SHA-256:
`a200c5a63ba9aad32bca927f6b33ad27fc64016cc08e28277347789e62e8181a`.

## Resume

Read `docs/STATUS.md`, the approved WB-2 contract and this packet. Inspect
`git status --short`; preserve the four preexisting untracked debug-media
directories. Backend changes are in `video_workbench/exports.py`,
`export_records.py`, the render metadata/executor and existing API/asset wiring.
Export tests are `tests/test_video_workbench_exports.py` and
`tests/test_video_workbench_export_contract.py`; UI/timing evidence is in
`tests/test_video_workbench_export_browser.py` and
`tests/test_video_workbench_timeline_performance.py`.
Do not develop in the ambient release checkout or report design/mock results
as delivered AI editing. AI prompt-directed editing remains the product's
primary direction; this local export is supporting delivery infrastructure.
