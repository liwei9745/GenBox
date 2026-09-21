# A1 Freeze Review And Remaining Delivery Path

Date: 2026-09-21 (local clock). Frozen source checkpoint: `963e6ad`.
Status: five remaining evidence items passed focused tests and independent
static review. Frozen-source full regression also passed; A1 offline evidence
closure is complete. This does not claim online or browser-UI completion.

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

Do not sum overlapping selections. The historical full run above used the
production/test files committed as `facecec`; the final run below covers the
test-only additions frozen at `963e6ad`. Production code is unchanged from
`facecec`.
`git diff --check` passed before checkpoint creation.

Superseded development failures are not acceptance passes: the initial
new-process HTTP test omitted fixture evidence registration; three new
dispatcher expectations incorrectly used `failed` rather than `interrupted`;
the concurrent replay test initially required success instead of permitting
the existing `conflict`; and Windows ASGI disconnect tests initially blocked
the event loop's loopback socketpair. The intermediate combined run reported
123 passed, 3 failed, 2 errors and a warning. Final scoped/full results above
supersede it. No runtime contract was weakened to make these tests pass.

## Final Evidence Closure

The five existing P2/P4 obligations now have these bounded results:

1. Dispatcher commit faults before/after durable replace verify slot recovery,
   consent/task reconciliation and callback count. An uncertain committed task
   remains queued until service reconstruction marks it interrupted; replay
   never grants execution. This is not automatic continuation.
2. Submission response-start faults (`OSError` and `CancelledError`) leave
   the admitted worker owned. Consent/history reads discover its task without
   resubmission; releasing the held callback finishes it exactly once.
   These are ASGI fault injections, not browser/TCP disconnect evidence.
3. Barrier-synchronized first submissions both observe fresh consent before
   competing; conflict is permitted, duplicate task/submit/callback is not.
4. Combined thread-start failure and mutation contention retain the pending
   owner and OS runtime handle; shutdown reports cleanup_pending. Test-only
   fault removal is not a product automatic-repair capability.
5. Synthetic privacy markers are absent from tested status/history/diagnostic/
   error responses, captured logs and ordinary JSON artifacts. Explicit
   authenticated review retains prompt access with private/no-store; missing
   authentication is rejected. This does not certify every deployed log level.

Focused commands use the same thread-warning-as-error option:

| Selection at `963e6ad` | Result |
| --- | --- |
| `tests/test_video_workbench_ai_dispatcher.py` | 15 passed in 21.91s |
| `tests/test_video_workbench_ai_p4_http.py` | 4 passed in 14.44s |
| Dispatcher, P4 HTTP, candidate API, AI API, process journey | 45 passed in 102.98s |
| Full repository, `python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning` | **3701 passed in 2073.53s (34:33), no failures/skips** |

Independent read-only review found no additional blocker and confirmed the
five additions cover their specified gaps. It was a static review; the
coordinator ran the tests. The frozen-source full regression closes the A1
offline evidence gate. Do not redo accepted L4/L5 feature work without a
demonstrated regression.

## Next Phase Strategy

One objective at a time:

1. DONE: close the mandatory A1 evidence list, independently review, freeze,
   record exact final regression and save a local acceptance checkpoint.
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
Read STATUS and this ledger before starting W3-3. A1 is accepted only for the
offline authenticated fixture/API scope described here; live/provider/UI gates
remain separate.
Preserve all four untracked `tmp-debug-media*` directories. Do not work in
the ambient release checkout. Report capability, exact evidence and blockers,
not file counts or simulated online completion.
