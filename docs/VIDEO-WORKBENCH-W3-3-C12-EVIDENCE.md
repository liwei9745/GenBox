# W3-3 C1/C2 Offline Evidence

Date: 2026-09-21. Base: `0a055c8`.
Worktree: `GenBox-wb1-20260918` only. W3-3 remains PARTIAL.
No live request, fee, real Key read, Provider enablement, private upload,
audio/DTO/contract change, push or release is authorized or performed.

## Actual Scope

- G1 already separates accepted W3-4 U1-U3 offline UI from W3-3 online
  qualification. The old UI prerequisite/C3/resume text is historical and
  corrected; no G1 reapproval or UI rebuild is required.
- C1: server-owned source resolver replaces caller-supplied bytes/text.
  Upload/submit callbacks validate edit context, plan, exact interval,
  compiled instruction digest, idempotency context, byte length and SHA-256.
  The existing AIRunner still owns consent, owner/revision revalidation,
  durable boundaries and private candidate reception.
- No selected-range packager exists here. Subranges are rejected BEFORE
  upload, including when their fields agree with preflight. Sending the whole
  file would violate the selected interval. This fail-closed fix is not a
  new clipping feature. Only the complete short synthetic source is exercised
  by the successful transport fixture.
- C2: isolated transport model identity matches the previously observed
  official `gemini-omni-1.1-flash` example and existing isolated parser/profile.
  No guessed wire fields or default registration are added. Public source and
  observed anchors are in `VIDEO-WORKBENCH-W3-3-OMNI-EVIDENCE.md`; no paper
  research is repeated. Documentation evidence is not account qualification.
- Real understanding is only proposed in
  `VIDEO-WORKBENCH-W3-3-UNDERSTANDING-ADAPTER-PROPOSAL.md`, not implemented.
  It reuses analysis fields including ambiguity and explicit target acceptance.

## User Capability And Evidence

Default users retain local material/range selection, seven presets and manual
target/change/preserve save/restore. AI understanding/editing remains unavailable.
Private comparison/accept-as-new-project/discard is implemented and exercised
with isolated synthetic model output, not Google-generated video. This package
does not add browser controls or new browser acceptance; existing browser
tests run as part of full regression.

Focused command:

```text
python -m pytest -q tests/test_video_workbench_ai_google_w35.py tests/test_video_workbench_ai_omni.py tests/test_video_workbench_ai_omni_wire.py tests/test_video_workbench_ai_omni_fixture.py tests/test_video_workbench_ai_contracts.py tests/test_video_workbench_ai_api.py tests/test_video_workbench_ai_isolation.py -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Final focused result before refreeze: **529 passed in 29.95s**.
W3-5-only repeat: **65 passed in 16.18s** using
`python -m pytest -q tests/test_video_workbench_ai_google_w35.py -W error::pytest.PytestUnhandledThreadExceptionWarning`.
Actual HTTP transport is prohibited by the W3-5 test guard; all requests there
use MockTransport and synthetic keys.

Review found an earlier negative source-digest test was masked by a mismatched
instruction. It now starts from a valid stored plan/compiled instruction,
mutates one field per case, checks the specific rejection reason and zero HTTP.
The wrong-digest case keeps byte length unchanged. Positive journey asserts
the uploaded bytes and submitted instruction exactly, then receives only a
private candidate. Subrange rejection adds a missing local privacy boundary.
One intermediate test run failed because the new helper read a nonexistent
record field; fixed using the existing `_value` resolver. No production record
schema was changed.

## Freeze Ledger

First freeze `09e2df4006343a11766f4eeaf182908f2c99dd31`:
2026-09-21 21:09:09 to 21:38:25 +08:00; **3922 passed, 1 warning in
1754.56s**, exit 0; XML 3922 tests, zero failures/errors/skips.
Local ignored files: `artifacts/w3-3-c12/` (`run-meta.txt`, log, XML).
This run predates the review follow-up and is NOT the final-source result.

Final source/test freeze: `4587a05f3b340f500d68853483493b63671c16c7`.
Whole-repository regression: **PASS**. Executed command:

```text
python -u -m pytest -q --tb=short -r f --junitxml=artifacts/w3-3-c12-final/full-regression.xml -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Ran 2026-09-21 21:50:49 to 22:20:38 +08:00:
**3930 passed, 1 warning in 1785.82s**, exit **0**.
Parsed XML: **3930 tests, 0 failures, 0 errors, 0 skips**.
The warning is the existing render-envelope `record_property`/JUnit xunit2
metadata incompatibility, not a failed functional assertion.

`full-regression.log`, final XML and `run-meta.txt` (source, exact command,
timestamps and exit code) remain in local ignored `artifacts/w3-3-c12-final/`.
Both earlier evidence and four `tmp-debug-media*` directories are retained.
Source/test diff was empty after the run; only documentation changes follow.

| Local artifact | SHA-256 |
| --- | --- |
| `full-regression.xml` | `37325f141fb056a443a304bfa5acef80aee71707fd33e0501597b8db9cd02a13` |
| `full-regression.log` | `615c4a6d868d15655beb02d560ec7fcd31eebd93524d07257152a86ef1dcec07` |

This closes the bounded offline regression gate, not online qualification.
No test or lab session required by this package is left running.

## Review And Remaining Gates

Review method: author static/test re-review, NOT a second reviewer/agent audit.
Checked callback/runner handoff, failure-before-upload, reviewed text actually
sent, private-only reception, unchanged permit/journal and empty registration,
and documentation honesty. Existing W3-5 mocks cover ACTIVE, synchronous
reception, cleanup_pending, custom-client admission and uncertainty; this is
regression reuse, not rebuilding W3-5.

| Gate | Current disposition |
| --- | --- |
| C1 isolated callback binding | Offline checks and frozen full regression PASS; not a general live adapter |
| General selected-range upload | Not implemented/qualified; subrange refused, not silently widened |
| C2 exact REST/lifecycle qualification | PARTIAL; official examples do not prove every current transport field |
| Account, region, retention/deletion/cancellation | UNVERIFIED; cleanup_pending is local state, not remote deletion proof |
| Generated silence/duration/canvas/decode/semantic editing | NOT RUN; local candidate validator remains strict |
| Fees and fresh call authorization | BLOCKED; verified fields are declarations, not a USD 5 billing guarantee |
| Real understanding | PROPOSED only; independent implementation/evidence approval required |

Next minimal task after this offline package: review the separate understanding
proposal and resolve exact official protocol/output evidence without enabling
a Provider. A selected-range packager needs its own bounded implementation and
qualification plan before lifting refusal; no audio processing workaround.
Real calls remain forbidden until all applicable gates and fresh authorization.

Recovery: first check HEAD/status and this freeze ledger. The C1/C2 offline
packet is closed; do not rerun U1-U3, W3-5 or paper research to recreate history.
Inspect the retained XML/meta if verifying this result. Only a relevant new
source change needs fresh test evidence; a new capability/contract needs its
own approval. Default profiles remain unavailable.
