# W3-2 Visual-Local Integrated Acceptance

Date: 2026-09-20. Status: PASS - W3-2 visual-local acceptance only.
Scope: contract 1.0-rc3 plus USER-APPROVED visual-first revision 0.1 C1/C2/C3.

Final frozen production/test source: `447a39b346e180b32ddfc69b791b76f6e3f30414`.
Whole-repository regression: **3662 passed in 1542.44s**, no skips or failures.
The final source was unchanged throughout execution. Subsequent acceptance
edits are documentation only. Earlier failures below are retained as history.

## Actual Capability And Limits

The internal offline service chain persists an instruction, separately consents
to analysis, explicitly reviews its target description, separately consents to
editing, qualifies a private candidate, supplies comparison metadata and creates
one populated new project after explicit acceptance. The completed project can
use the existing local export path. Originals and the prior project remain
unchanged. There is no new public route, online provider, real upload, paid call,
AI-first browser integration or claim of semantic model-editing quality.

## Remaining-Item Evidence

| Class / obligation | Evidence / result |
| --- | --- |
| A: original/private ownership, revision binding, split/count limits, unknown-file retention and quota | Reuse L1-L3 acceptance, `0351e32`, `21a1b26` and L4 ledger; not rewritten |
| A: real restart without duplicate dispatch | New process journey: callback POST exits via `os._exit`; two fresh interpreters preserve submission_unknown, with exactly one analysis and one edit callback |
| A: acceptance recovery and explicit confirmation | Separate missing/exact/conflicting/complete destination scenarios; missing requires explicit retry into reserved ID, exact completes receipt, conflict retains existing file, complete replay does not write another project |
| A: privacy and no implicit publication | Synthetic instruction/reply markers only in private AI state, not ordinary JSON/stdout/stderr; raw callback URL never persisted; socket/DNS/bind audit denial, no gallery/library publication; original/project bytes retained |
| A: lease/reservation lifecycle | Recovery leaves no active AI executor/in-memory media lease or metadata settlement reservation; existing physical-allocation suite retains orphan/quarantine guarantees |
| B: native visual candidate correctness | `4a08fdb`: all 60 downsampled exported frames verify original prefix/suffix and distinct green candidate interval; trimmed schema-1/2 ranges verified |
| B: silent VP8 + legacy isolation | `c118e9d`: actual VP8 candidate admission/adoption; ordinary import probe still rejects VP8; WebM-audio admission unchanged |
| B: long original, short selection | `c118e9d`: actual 130-second source, saved [125s,128s), selected [126s,127s), exact populated-fork intervals and original retention |
| L5: independent integrated review | Read-only review found no P1/P2 in process journey/long-source test and no additional required matrix before full regression; reviewer did not rerun pytest |
| L5: frozen-source full repository regression | PASS: 3662 passed, no skips/failures, at 447a39b; includes existing audio tests |

Native delayed/gap/overlap/sample-boundary/long-source PCM and WebM-audio
qualification remain DEFERRED under C1, not passed. Strict `preserve_source`,
`use_generated` consent, silent-output rejection and schema/timing rules remain.
Local original-soundtrack composition remains NOT IMPLEMENTED/NOT AUTHORIZED.

## Focused Verification

Worktree: `GenBox-wb1-20260918`; branch: `codex/wb1-baseline-20260918`.

```text
python -m pytest -q tests/test_video_workbench_ai_process_journey.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
6 passed in 35.04s
```

Initial run failed because the test called a nonexistent export convenience
method; fixed to use existing `service.exports.plan/submit/get`. No production
change was needed. A subsequent assertion-only addition checks source/candidate
digests are absent from captured ordinary output: same command, **6 passed in
34.97s** on final test source. Counts overlap; do not add historical runs.

Each scenario launches three separate Python interpreters. Abrupt exit proves
process-crash recovery, not power-loss durability. Reuse existing AIStore/project
fsync-before-replace, precommit and postpublication fault evidence; do not turn
commit injection or process exit into a stronger physical-durability claim.
The runner's callbacks return synthetic fixture media, not AI-generated edits.

## Freeze And Resume

Do not modify production/test source during the final regression. Exact source
identity and command/result will be recorded below. If a failure requires a
source/test change, rerun the affected selection and obtain a new frozen-source
full run before acceptance. Four pre-existing `tmp-debug-media*` directories
are untouched and excluded from commits.

After visual-local acceptance, the next permissible planning action is the A0
API contract proposal. Implementation still requires separate approval. No
online model, private material, paid request, public API, push or release.

## Final Regression Attempt And Minimal Fix

The first frozen-source whole-repository run completed with **3659 passed,
3 failed in 1547.58s**. All three failures were the existing
`failed_decode_preserves_substituted_or_unknown_staging` cases. The new
candidate-only probe was invoked with a keyword-only flag, so the one-argument
test replacement raised before it could perform its deliberate staging
substitution; the cleanup path then released a reservation that the test
intended to quarantine. This was a test-double compatibility regression, not
an admission or cleanup-policy bypass.

An intermediate repair added an internal `probe_candidate` entry point and kept the
existing `probe(staged)` call shape for injected media probes. Candidate-only
VP8 admission remains confined to that internal path; ordinary probing and
legacy WebM import behavior are unchanged. Affected tests then passed:

```text
python -m pytest -q tests/test_video_workbench_ai_candidate_allocations.py -k failed_decode_preserves_substituted_or_unknown_staging -x -W error::pytest.PytestUnhandledThreadExceptionWarning
3 passed, 29 deselected in 5.88s
python -m pytest -q tests/test_video_workbench_ai_candidate_formats.py tests/test_video_workbench_ai_process_journey.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
15 passed in 59.17s
```

The source-changing fix invalidated the earlier whole-repository run. A new
frozen-source full regression is required before visual-local acceptance.

The second run at `aec470d` completed with **3661 passed, 1 failed in
1632.31s**. The unrelated existing 1024x768 browser scenario timed out awaiting
a file chooser after separate focus and page-global Enter actions. An unchanged
source rerun of all four viewports passed (**4 passed, 33 deselected in 18.96s**).
This is not an all-green full run or proof of a production defect.

Independent review rejected the intermediate wrapper as unnecessary production
complexity for a test-signature problem. The final repair restores the
explicit per-call `ai_candidate=True` argument and updates the tamper replacement
to accept and assert that flag before performing its original fault injection.
The temporary shared path set/wrapper is removed. This preserves the reviewed
candidate-only admission rule with no ambient mutable policy.

The browser test now targets Enter directly at the visible/enabled import
button, avoiding the gap between a separate focus call and a page-global
keypress. It still opens a real file chooser through keyboard activation; no
direct input injection, timeout increase, retry or application UI change is added.

Final scoped fix review found no actionable P1/P2; no reviewer test rerun.
Coordinator reran all affected allocation/format/media-boundary/browser files:

```text
python -m pytest -q tests/test_video_workbench_ai_candidate_allocations.py tests/test_video_workbench_ai_candidate_formats.py tests/test_video_workbench_media_boundaries.py tests/test_video_workbench_browser.py -x -W error::pytest.PytestUnhandledThreadExceptionWarning
107 passed in 203.04s
```

This is scoped evidence only; final full-repository evidence follows.

## Final Evidence And Exit

Executed unchanged at `447a39b346e180b32ddfc69b791b76f6e3f30414`:

```text
python -m pytest -q -W error::pytest.PytestUnhandledThreadExceptionWarning
3662 passed in 1542.44s
```

The test process exited 0. No skip/failure was reported. Worktree status before
and after the run contained only the four pre-existing untracked debug
directories. Production code equals reviewed `c118e9d`; later code changes are
test-only after removal of the intermediate wrapper. Independent bounded
reviews of production, process evidence and final regression fixes found no
remaining P1/P2. No required Class A or non-audio Class B item remains open.
Independent documentation-only closure review also found no P1/P2 and confirmed
the visual-only claim boundaries, unchanged production identity and explicit
A0 approval gate; reviewer did not rerun the coordinator's full test command.

L4/L5 are accepted ONLY as the approved visual-local packet. Additional audio
qualification remains explicitly deferred, not accepted. Existing strict
audio semantics and original-source retention are unchanged.
The current requested local objective is complete. Next is an A0 proposal for
authenticated review/consent/candidate streaming; obtain approval before
implementation. Online adapter qualification, AI-first UI and separately
authorized real editing remain later undelivered gates.
