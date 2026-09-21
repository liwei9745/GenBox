# A1 Freeze Review And Remaining Delivery Path

Date: 2026-09-21 (local clock). Source checkpoint: `facecec`.
Status: full local regression passed; A1 acceptance remains pending the
specific evidence gaps below. No online or browser-UI completion is claimed.

## Verified Changes

Independent read-only review identified two blockers: transient mutation-lock
contention could strand a worker's nonterminal task, and shutdown could miss a
worker not yet registered in `_ai_active`. Both are fixed in this checkpoint.
The reviewer's follow-up found no additional blocking lock-order/ownership
issue in the production changes; this was static review, not an independent
test execution.

- Worker exception settlement waits for the local mutation gate without
  repeating callbacks. Request admission remains fail-fast.
- Shutdown is checked at runner registration and existing dispatch boundaries.
  Already committed boundaries remain potentially in flight, not revoked.
- Admission, pending starts and failed settlement retain service ownership.
  Persistent storage faults deliberately prevent clean runtime release;
  process restart/recovery, not automatic in-process repair, is required.
- Candidate tests now verify both accept/open and discard/open conflicts,
  reading a retained handle after the transition, and new-open rejection.
- Candidate ASGI response tests cover disconnect before a body and during
  body delivery with handle/lease release.
- The HTTP journey reads both private and accepted candidates in separate
  interpreters, without restoring a dispatcher. Exact candidate/task
  projections, authenticated bytes, source retention and accepted-content
  denial are asserted. HTTP uses TestClient/ASGI, not a real browser or
  deployed network listener. P4 process checks allow only literal loopback
  connections for the test event loop.

## Test Evidence

Commands executed in `GenBox-wb1-20260918`, with
`-W error::pytest.PytestUnhandledThreadExceptionWarning`:

| Selection | Final result |
| --- | --- |
| `tests/test_video_workbench_ai_dispatcher.py` | 11 passed in 16.34s |
| `tests/test_video_workbench_ai_candidate_api.py` | 10 passed in 25.76s |
| `tests/test_video_workbench_ai_p4_http.py` | 1 passed in 9.61s |
| AI runner, process journey, lifecycle | 213 passed in 217.72s |
| AI API, contracts, records, store | 606 passed in 11.07s |
| Workbench API and jobs | 42 passed in 16.17s |
| `python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning` | **3694 passed in 1628.50s**, no failures/skips |

Do not sum overlapping selections. The full run used the production/test files
committed as `facecec`; subsequent changes are documentation only.
`git diff --check` passed before checkpoint creation.

Superseded development failures are not acceptance passes: the initial
new-process HTTP test omitted fixture evidence registration; three new
dispatcher expectations incorrectly used `failed` rather than `interrupted`;
the concurrent replay test initially required success instead of permitting
the existing `conflict`; and Windows ASGI disconnect tests initially blocked
the event loop's loopback socketpair. The intermediate combined run reported
123 passed, 3 failed, 2 errors and a warning. Final scoped/full results above
supersede it. No runtime contract was weakened to make these tests pass.

## Remaining Mandatory Evidence

Before declaring A1 accepted, complete only these existing P2/P4 obligations:

1. Inject dispatcher submit-commit failures before and after durable replace;
   verify consent/task reconciliation, slot accounting and no duplicate
   callback. Existing lifecycle tests are supporting, not dispatcher evidence.
2. Exercise disconnection/cancellation of an HTTP submission request after
   durable submission. Reconciliation must discover the owned task without
   auto-resubmission. Preview disconnect coverage is not this case.
3. Exercise a race between two first submissions of the same consent, not
   only concurrent replay of an already submitted task; conflict is allowed,
   duplicate tasks/callbacks are not.
4. Verify thread-start failure combined with mutation-gate contention retains
   its pending owner and prevents runtime release. Storage-fault owner
   retention and simple thread-start failure already have separate coverage.
5. Review new evidence and reconcile P1-P4 claims against exact tests. Include
   sanitized HTTP diagnostics/privacy assertions rather than relying solely
   on older core process-journey evidence.

Run relevant suites during these changes. When the final production/test
source is frozen, run the full repository regression again on that exact
source. Do not rerun accepted L4/L5 feature work without a demonstrated need.

## Next Phase Strategy

One objective at a time:

1. Close the mandatory A1 evidence list, independently review, freeze, record
   exact final regression and save a local acceptance checkpoint.
2. Prepare W3-3 provider qualification: map the frozen provider-neutral
   contract to one online visual-edit API using official documentation.
   Separate declared, fixture-verified and live-verified capabilities.
   No API invocation or credential/private-data access is part of planning.
3. Propose only necessary adapter/DTO changes for approval before implementing
   them. First adapter scope stays prompt -> reviewed target -> visual edit
   -> private candidate -> explicit adoption.
4. Only after adapter qualification, prepare W3-4 AI-first UI. W3-5 real
   model, input privacy and cost authorization remains a separate gate.

Deferred: audio composition/mixing, audio-policy changes, new editing
features, UI redesign, additional live providers, deployment and release.
Strict `preserve_source` is unchanged. No new dependency, real provider call,
private upload, paid request, public exposure, push or release is authorized.

## Resume

Use `GenBox-wb1-20260918`, branch `codex/wb1-baseline-20260918`.
Read STATUS and this ledger, then start at remaining evidence item 1.
Preserve all four untracked `tmp-debug-media*` directories. Do not work in
the ambient release checkout. Report capability, exact evidence and blockers,
not file counts or simulated online completion.
