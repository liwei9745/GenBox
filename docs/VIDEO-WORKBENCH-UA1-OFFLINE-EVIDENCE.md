# UA-1 Offline Understanding Evidence

Date: 2026-09-21. Parent: `46de5c4`. UA-1 revision 0.2 USER-APPROVED.
Only worktree: `GenBox-wb1-20260918`. UA-2/UA-3/live/production NOT approved.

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
pending exact official evidence; the other approved offline parts can be tested.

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
  must cover those latest assertions.
- `browser-final`: latest desktop/narrow assertions and screenshots passed,
  2 passed in 21.62s, exit 0.
- Frozen repository results: PENDING at source-freeze preparation.
  Do not infer success from progress dots or older XML.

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

Before UA-2, exact response shape and completion/truncation semantics need
official qualification. UA-2a-d require separate approval for analysis-only
evidence admission, honest `controlled_live` execution disclosure, controlled
runner admission and accepted-analysis provenance. Real invocation additionally
needs explicit synthetic input, account/privacy/price/worst-case evidence and
fresh budget/request authorization. UA-1 supplies none of that authorization.
UA-3 real-edit provenance and production enablement remain separately blocked.

## Recovery

Inspect HEAD and diff; retain four `tmp-debug-media*` directories and unrelated
changes. Do not replay previous test tasks or use simulation as live evidence.
Before freeze, continue only this packet's test failures and evidence review.
After freeze, run:

```powershell
python -u -m pytest -q --tb=short -r f --junitxml=artifacts/ua1-offline/full-regression.xml -W error::pytest.PytestUnhandledThreadExceptionWarning
```

Retain incremental log, start/end metadata, final XML and exit code. On
interruption, absence of final XML/exit 0 means NOT PASS; recheck live process
before restarting. No source/test edit after freeze without a new final run.
After final evidence/doc checkpoint stop; do not enter UA-2/UA-3 or enable any
real request, fee, private upload, retry, model switch, audio work, push/release.
