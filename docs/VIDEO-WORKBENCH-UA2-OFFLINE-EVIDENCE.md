# UA-2 Restricted Analysis Admission

Date: 2026-09-22. Only `GenBox-wb1-20260918`.
Parent `3c83430`; original source `af70747`; approval/contract checkpoint `c0d0da9`.
USER-APPROVED UA-2a-d, isolated offline implementation and acceptance ONLY.
Status: final focused tests PASS; frozen regression 4124 passed/1 failed;
the single failure passed on separate rerun. Full rerun decision pending.
This is not live understanding acceptance, production enablement or UA-3.

## Implemented Boundary

- `admission.py` allowlists the existing understanding adapter, exact model,
  endpoint/capability revision, protocol digest, synchronous text/JSON operation,
  no parameters or extra constraints. Only analysis admits documented/live_scoped
  evidence, matching the exact profile and inline_post transport policy.
  Other adapters and all edit/output policies keep fixture admission.
- An explicit absolute `controlled_analysis_root` must match the service's
  resolved media root. Default workflows have no opt-in and no profiles.
  The caller must independently verify that this is an isolated nonproduction
  root; path matching is not production discovery or an OS sandbox.
- Existing profiles/PlanReview `execution_mode` discloses controlled_live.
  Each profile retains its evidence level; mixed discovery is conservatively
  controlled_live and each plan discloses its own profile mode. This describes
  the admitted execution path, not evidence that a live request happened.
  The ordinary browser cannot preflight/submit controlled mode; server-side
  authorization is separate. Historical fixture browser behavior is retained.
- `AnalysisAuthority` is a server-internal, in-memory single-use issuer. It binds
  owner/workflow/root, one reviewed consent/plan and the exact durable task
  context. A consent can be armed before dispatcher creates its task, or an
  existing queued task can be armed. A consumed/expired/mismatched permit
  cannot execute. No public permission endpoint or parallel task store exists.
- `ControlledUnderstanding` reuses UA-1's complete silent H.264 MP4 preparation:
  full source <=10 seconds, <=8 MiB, <=1920x1080, owned bytes and digest checks.
  Subranges/audio/wrong bindings reject before invocation. No clipping,
  transcoding, resampling, source replacement or audio mixing.
- AIRunner checks exact bound adapter callbacks before any injected prepare,
  upload, submit, poll or download hook. Ordinary fixture callbacks cannot
  execute controlled profiles. Actual client_factory construction occurs only
  after durable post_boundary=possible, revalidation and permit consumption.
  A factory is trusted server code, not a browser-provided script.
- The factory hook has no default implementation. Its synchronous response
  passes the already qualified bounded UA-1 REST parser and suggestion validator.
  Factory/connection/parser/HTTP/timeout failure yields conservative unknown
  submission with no result/retry. Late returns reject; interrupting a blocked
  network call requires the future transport's actual I/O deadlines.
- Existing analysis/history/result/accept records are reused. Only explicit
  acceptance creates analysis_reviewed; manual edits remain manual. Acceptance
  grants no editing consent/candidate, does not demote provenance and does not
  relax the real-edit UA-3 gate. Original project/source bytes remain unchanged.
- Restart uses existing reconciliation; permits/factories/raw responses are not
  persisted. Unknown submission is terminal and is not automatically resubmitted.

## Evidence And Review

All eligibility declarations and Google-shaped replies in new tests are
SYNTHETIC. `documented`/`live_scoped` test values exercise validation branches;
they are not official model/account/quality evidence. Unit tests deny sockets;
child tests deny connect/DNS/bind by audit hook; browser tests allow only their
loopback lab and block remote routes/connections. No actual Key or model call.

- `focused-1`: 329 passed, 2 failed, 90.53s. New test expected the wrong safe
  exception class; historical test rejected the newly approved evidence enum.
  Corrected assertions; the original failures remain in retained artifacts.
- `focused-2`: 277 passed, 1 failed, 66.23s. Test attempted two concurrent tasks
  in one project; existing capacity admission rejected it. Test now verifies
  consumed permit rejection on a subsequent task, without relaxing the limit.
- `combined-1`: 552 passed in 432.08s, exit 0; analysis/process/browser plus
  existing understanding/parser/browser/runner/dispatcher/API/records coverage.
  Later scope-specific tests and a bounded late-return check were added; this
  run alone does not cover that final source.
- `focused-final`: 49 passed, 1 failed, 103.16s. Test injected a cancellation
  record directly during preparation; replaced with the actual cancel API
  immediately before the durable post boundary. No production state relaxation.
- `focused-final-2`: 50 passed in 100.36s, exit 0, final source-specific unit,
  process and desktop/narrow browser coverage; XML failures/errors/skipped 0.
- Frozen full-repository regression (`7f2599b`, 2026-09-22 09:05:54 to
  09:43:06 +08:00, 2228.66s): **4124 passed, 1 warning, 1 failed**, exit **1**.
  The only failure was
  `test_video_workbench_timeline_performance.py::test_warm_twenty_clip_open_and_one_hundred_visible_timeline_actions`.
  XML/log/exit/meta retained under `artifacts/ua2-offline/`.
- USER-REQUESTED SEPARATE RERUN (no source change): same test file only,
  2026-09-22 09:56:20 +08:00: **1 passed in 14.46s (XML 14.267s)**, exit **0**,
  XML failures/errors/skipped 0. This supports a load-related intermittent
  failure during the full run, but does NOT convert the failed frozen run into
  a full-repository PASS. Frozen source remained unchanged; failure and rerun
  artifacts are retained.

  | Artifact | SHA-256 |
  | --- | --- |
  | `full-regression.log` | `7a852ed1205940eacd6720ac676c8261ad0ad469b623da69a8d569b26b3c22f8` |
  | `full-regression.xml` | `0b6c296428da877e798967b567be0e3289a89099c4d384235b99631788c8c12a` |
  | `full-run-meta.txt` | `2d9c5fc964f7bc72bd6a79c4c075c3b8d7f793e0bd80fa95af35173afa474aa7` |
  | `full-regression.exit.txt` | `4fa76b808b0441857562232acabf29490555d9e389f4509f2b240b0a5b5e3812` |
  | `timeline-performance-rerun.log` | `78dcdcb50033c272b7b53dc265900fd075974e2bf232e93678514327b7781626` |
  | `timeline-performance-rerun.xml` | `d0c0e7268e1a6408d3afdebeae4d7389aecb71bd20591c971120b8e50a094e6c` |
  | `timeline-performance-rerun.exit.txt` | `a9f58776a09b5dac438049683f24bf85764e0ff8e7455952456165c68c158627` |

Retain log/XML/exit files under `artifacts/ua2-offline/`. Browser evidence:
`ua2-review-1440.png`, `ua2-review-390.png`, explicitly marked synthetic in the
test-only screenshot banner. Source markup uses text nodes, not executable
model output. Author visually inspected desktop/narrow screenshots.

Review method: author static code/test/diff review and artifact reconciliation;
NOT independent reviewer audit. Checked analysis-only policy closure, profile
hashes, exact callbacks, default unavailable behavior, durable-before-factory,
single-use grants, redacted failure state, unchanged source/media/provenance and
no DTO/storage/dependency/default-client registration changes. No new external
research or repeat UA-1 qualification is claimed.

## Data Roots And Rollback

Legacy fixture values keep their original schema/digests/bytes. New evidence
values are backward-incompatible with old fixture-only readers. Do not point
old code at the isolated UA-2 root, relabel evidence or migrate it implicitly.
Keep it private and intact; roll back to the old binary with its separate
pre-UA-2 data root. Current code with missing evidence config rejects a read
without rewriting the file. Tests cover history roundtrip, wrong root/workflow,
missing-evidence fail-closed reads and real interpreter termination/restart.
This does not claim a migration facility or successful opening by old code.

## Missing Real Transport And One-Call Preconditions

No HTTP client, credentials loader, live response capture, production registry
or budget enforcement was delivered. The factory hook/permit issuer is neither
an external authorization verifier nor a billing guarantee.

Before one real understanding test, all of the following remain necessary:

1. Separately approve a minimal real transport/controlled runner package:
   fixed qualified endpoint/model, secure server-only credential injection,
   TLS/redirect policy, bounded reads and actual connect/write/read timeouts,
   redacted errors, no retries and private cleanup. No model/SDK fallback.
2. Verify account/model/region availability, video+structured-output support,
   documented retention/store behavior, exact applicable price/worst-case cost
   and account-side stopping controls. Application counters/permits are not
   invoices or guaranteed billing caps; unknown expense evidence blocks sending.
3. Confirm a nonprivate synthetic whole silent short H.264 clip, immutable hash,
   full interval and reviewed instruction; independently verify isolated roots
   and rollback copies. No long-source selection or private source upload.
4. Obtain fresh explicit authorization for the exact request, credential access,
   material and budget. UI consent alone and this UA-2 implementation approval
   are insufficient. Issue the in-memory permit only after those checks.
5. Keep default profiles empty; use one isolated service and one submission.
   Unknown/timeout fails safely with read-only reconciliation, no resend.
6. Check actual response shape and suggestion quality privately. Clearly label
   real vs simulated provenance; user must explicitly accept, and even accepted
   analysis does not authorize real editing. UA-3 remains separately unapproved.

## Recovery

Continue only in the named worktree. Preserve four tmp-debug-media directories
and unrelated files. Inspect current test process/log/exit/XML before a rerun.
Focused-final-2 passed; freeze source then run the repository regression with
source/start/end metadata and final XML/exit. Do not repeat earlier passed work.
After final documentation checkpoint STOP; no live request, fees, Key read,
private upload, Provider activation, retry/model switching, audio/preserve_source
change, push or release.
