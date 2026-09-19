# W2-4 Durable Local Export

Date: 2026-09-19. Status: IMPLEMENTED BACKEND; acceptance pending.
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

1. Backend review findings are resolved with focused evidence. Preserve this
   checkpoint before the frontend integration delta.
2. Run final integrated-source regression after the UI packet; the old
   2623-pass/one-failure run is superseded by the 2694-pass checkpoint, but the
   final publication fixes have focused rather than exact-source full evidence.
3. Connect the real plan, submit, poll, cancel, authenticated result preview and
   explicit library publication flow in the workbench UI.
4. Verify real API/browser workflows, responsive layout and refresh/recovery.
   The existing source preview is not a final mixed-output preview.
5. Accept WB-2 only with the required combined evidence. Then prepare WB-3
   contracts without starting unapproved online calls.

## Resume

Read `docs/STATUS.md`, the approved WB-2 contract and this packet. Inspect
`git status --short`; preserve the four preexisting untracked debug-media
directories. Backend changes are in `video_workbench/exports.py`,
`export_records.py`, the render metadata/executor and existing API/asset wiring.
Export tests are `tests/test_video_workbench_exports.py` and
`tests/test_video_workbench_export_contract.py`.
Do not develop in the ambient release checkout or report design/mock results
as delivered AI editing. AI prompt-directed editing remains the product's
primary direction; this local export is supporting delivery infrastructure.
