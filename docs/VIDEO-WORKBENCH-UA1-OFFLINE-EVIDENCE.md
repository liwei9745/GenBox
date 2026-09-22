# UA-1 Offline Understanding Evidence

Historical source `f3ad4f6` acceptance record. The subsequent
[REST protocol packet](VIDEO-WORKBENCH-UA1-REST-PROTOCOL-EVIDENCE.md) qualifies
the strict single-text response subset. Its source `af70747` passed the frozen
repository regression (4075 passed, 1 warning, exit 0) on 2026-09-22; its own
evidence governs that new parser. The no-success-parser statements below
describe this earlier source, not the current parser. Neither record establishes
real model compatibility or understanding quality.

Implemented/tested: 2026-09-21. Closure review: 2026-09-22.
Parent: `46de5c4`. Frozen source/tests: `f3ad4f6`.
UA-1 revision 0.2 USER-APPROVED.
Only worktree: `GenBox-wb1-20260918`. UA-2/UA-3/live/production NOT approved.
Status: **IMPLEMENTED OFFLINE SUBSET VERIFIED; REMOTE RESPONSE PROTOCOL BLOCKED**.
This is not real understanding acceptance or completion of remote qualification.

## Capability And Boundaries

- `video_workbench/ai/understanding.py` constructs the proposed fixed-model
  inline video/text request, with a schema/static-policy digest in the explicitly
  injected fixture profile evidence. Profile/compiled/source/parameter mismatches
  fail closed. This is a pure byte constructor, not a sending function.
- Strict extracted-suggestion JSON validation rejects duplicates, extra fields,
  nonfinite/deep/oversized values, invalid presets/conflicts and audio properties.
  It cannot prove natural-language correctness or detect all semantic injection.
  Suggestions remain text for human review, never executable instructions.
- Actual bytes come from the owner-authorized original under existing leases,
  bounded read-only handles, identity and SHA-256 checks. Existing ingest facts
  are bound to that digest. Only full silent H.264 MP4, <=10 seconds, <=8 MiB,
  <=1920x1080; no references, subrange packaging or audio processing.
- `FixtureCallbacks.prepare` is an optional **internal local context manager**,
  not a production DTO/route/storage change. AIRunner validates the current plan
  before preparation and again before writing the existing possible boundary.
  Rejection before preparation completion leaves `post_boundary=not_reached`.
  Existing callbacks without preparation retain their original behavior.
- `OfflineUnderstanding` accepts only suggestion bytes, not executable factories
  or arbitrary transport callbacks. It binds preparation to the service's active
  task and durable context; consumes its memory slot once after the durable post
  boundary. It has no HTTP dependency, default client, Key/config reader, Provider
  registration or remote I/O path. Memory slots are removed in context cleanup.
- Existing analysis/consent/task/history/accept are reused. Simulated accept
  creates instruction R+1 with `analysis_reviewed`; hand edits remain `manual`;
  neither grants editing consent or creates candidates. Default profiles remain
  empty and the normal UI still says AI understanding/editing unavailable.

## Protocol Gap: Explicitly Blocked

The proposal's request examples are documentation evidence only. During UA-1,
the official Interactions reference fetch returned no usable body through the
web tool; the agent-reach/Jina fallback failed with connection reset.
No additional successful REST completion/text-path evidence was obtained.

`parse_remote_response` bounds and validates a JSON envelope then always raises
`unavailable / understanding_response_protocol`. It does NOT accept invented
`outputs`, `steps`, `output_text` or completion fixtures as official protocol.
`parse_suggestion` works on already-extracted local fixture text only. The
end-to-end positive test is explicitly a **GenBox simulation**, not a parsed
Google response. This affected response-envelope branch remains unimplemented
pending exact official evidence; the other implemented offline parts have the
verification evidence recorded below.

No network client is implemented: connect/write/read deadlines, streamed HTTP
response limits and account billing guarantees are NOT delivered. The fixture
has a 60-second prepared-context lifetime, not a claim about remote execution
time. The proposed 256 KiB envelope limit and 64 KiB suggestion limit apply to
bytes supplied to the offline parser; any future client must enforce limits
while streaming before allocation. No source range packager is implemented.

## Incremental Evidence

Artifacts are retained locally under `artifacts/ua1-offline/`, not published.

- `focused-1`: failed development run (6 failures, 142 passes, 2 setup errors).
  Windows path stat/fstat ctime semantics differed; changed cross-handle identity
  comparison to device/inode/size/mtime plus same-byte hash. Oversized pytest
  parameter IDs broke Windows test temp paths; added short stable IDs.
  The failed run is retained, not counted as acceptance.
- `focused-2`: 45 passed in 21.95s, exit 0, before additional boundary tests.
- `journey-1`: browser desktop/narrow passed; child recovery fixture setup
  failed because its task was created before process startup, so existing
  recovery correctly interrupted it. Fixed the test to create tasks in the
  first child before killing that child. No production recovery change.
- `process-2`: four actual interpreter interruption/recovery/replay scenarios
  passed in 10.67s, exit 0 (queued, post possible, completed, accepted).
- `combined`: 204 passed in 203.73s, exit 0. Includes UA-1 unit/process/browser
  and shared runner/dispatcher/API/isolation tests. Subsequently strengthened
  only browser text/label assertions and review screenshots; frozen regression
  below covers those latest assertions.
- `browser-final`: latest desktop/narrow assertions and screenshots passed,
  2 passed in 21.62s, exit 0.
- Frozen repository: **3993 passed, 1 warning in 1851.94s**, exit **0**.
  Started 2026-09-21 23:18:36.4647147 +08:00; ended
  2026-09-21 23:49:30.8646343 +08:00. Final JUnit XML reports tests=3993,
  failures=0, errors=0, skipped=0. The warning is the existing
  `record_property` / JUnit xunit2 metadata incompatibility in
  `test_full_two_minute_twenty_clip_envelope`, not a functional failure.

On 2026-09-22, independently of the progress output, the author reconciled final
XML, log tail, exit file and run metadata against HEAD
`f3ad4f6950eb157b852359a7b4e9f48d6ddae93e`. Tracked staged/unstaged diff was empty;
only four preserved debug directories were untracked. The original exec session
also returned exit 0. No regression was restarted and no source/test was edited.
The retained metadata's initial `state=running` line is a start event; its later
`ended=...` and `exit_code=0`, corroborated by final XML, establish completion.
Raw evidence is preserved, not rewritten to remove that historical start event.

| Artifact in `artifacts/ua1-offline/` | SHA-256 checked at closure |
| --- | --- |
| `full-regression.xml` | `6b684244aaf3feba9bf94ce2c6093c58fc6ceb4c31c770bf376119b451c595ad` |
| `full-regression.log` | `078eb0a748eae0b224d294ecaa47668752a92c6e1a609c71d2a2d56302a981d6` |
| `full-run-meta.txt` | `01755b6a51a6fc946495b4071c461a89d2b0e768a02170ccf87c56c071fce9e9` |
| `full-regression.exit.txt` | `a9f58776a09b5dac438049683f24bf85764e0ff8e7455952456165c68c158627` |

Browser evidence uses a temporary authenticated loopback lab, synthetic
media, explicit fixture injection and blocked remote browser requests.
The first run verified both 1440px and 390px journeys; final assertions also
require the visible simulation label and literal hostile-looking HTML text.
Screenshots: `ua1-review-{width}.png`, `ua1-browser-{width}.png`.
Screenshots do not establish Google understanding quality.

## Review And Remaining Approval

Review method: author static review and test review, NOT independent audit.
Checked no default registration, no live client/factory, no key/config access,
no new public/persistent DTO, no source project mutation, preserved private
records and unchanged audio/`preserve_source` semantics. Tests include input
replacement/stale bindings, links, wrong owner, uncertainty, cancellation,
direct callback denial, duplicate consent/accept and fresh-process recovery.

Closure static review on 2026-09-22 re-read `understanding.py`, the runner diff
from `46de5c4` to `f3ad4f6`, new unit tests and actual child-process/browser
journeys. No blocking issue was identified for this implemented offline subset.
Specific boundaries checked:

- Public pure request/parser helpers do not confer execution authority. Only
  the explicitly injected fixture coordinator reaches `prepare`/`submit`;
  `_check` ties that path to an active service task and its durable context.
  Existing generic fixture callbacks remain trusted test code, not a sandbox
  for arbitrary untrusted extensions or an approved real-client injection point.
- Whole-source checks precede the possible boundary; the runner revalidates
  before that boundary, and prepared memory is consumed once and cleaned up.
  Metadata is reused from trusted local ingestion and checked against the same
  original digest; this does not claim a new independent media decoder/probe.
- The remote parser has no success branch. Positive suggestions come only from
  local synthetic bytes, not a purported Google HTTP response. Parser deadlines
  and network streaming remain undelivered as stated above.
- Browser tests assert visible simulation provenance and literal non-executable
  HTML, explicit acceptance, manual restoration and one submission after a lost
  response. Child tests use three fresh interpreters per crash scenario and
  verify no replay, no extra consent/candidate and unchanged source project.
- Source freeze and final regression cover the reviewed implementation;
  closure changes documentation only. This author review is not a second-agent
  review, independent security audit, live verification or billing guarantee.

Before UA-2, exact response shape and completion/truncation semantics need
official qualification. UA-2a-d require separate approval for analysis-only
evidence admission, honest `controlled_live` execution disclosure, controlled
runner admission and accepted-analysis provenance. Real invocation additionally
needs explicit synthetic input, account/privacy/price/worst-case evidence and
fresh budget/request authorization. UA-1 supplies none of that authorization.
UA-3 real-edit provenance and production enablement remain separately blocked.

## Recovery

Closure is complete for the implemented offline subset. Stop at the local
documentation checkpoint; source/test baseline remains `f3ad4f6`.
Inspect HEAD and diff; retain four `tmp-debug-media*` directories and unrelated
changes. Do not replay previous test tasks, use simulation as live evidence, or
rerun this completed regression merely to reconstruct history.

The completed command below is retained for traceability, **not a next action**:

```powershell
python -u -m pytest -q --tb=short -r f --junitxml=artifacts/ua1-offline/full-regression.xml -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Retain incremental log, start/end metadata, final XML and exit code. Next minimal
task, when resumed by the user: qualify exact official REST completion, text
location, refusal and truncation semantics; then scope only the currently
rejecting response branch and its offline tests. Do not fill the evidence gap
with invented successful envelopes or infer a live permission from this pass.
UA-2a-d and UA-3 still require separate approval; any actual call additionally
requires new explicit material/privacy/budget/request authorization.
No real request, fee, Key read, private upload, Provider enablement, retry,
model switch, audio/`preserve_source` change, push or release is authorized.
