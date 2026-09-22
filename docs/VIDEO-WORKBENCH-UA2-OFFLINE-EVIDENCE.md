# UA-2 Restricted Analysis Admission

## Bounded Billing-Risk Permit Path — 2026-09-22

The user accepted the documented risk that Google may not provide a strict
account-side `$5` hard stop and that one controlled request could slightly
exceed `$5`. This was implemented **offline only**. It is not a billing
guarantee, not an invoice, and not authorization to read a real key or send a
request.

`video_workbench/ai/cost_gate.py` now exposes the channel-specific
`BoundedBillingRiskApproval`. The existing verified hard-stop route remains
valid. When a hard stop is absent, a permit still requires a verified price
card, a verified worst-case estimate at or below the independent `$5`
understanding cap, and a revision-1 approval whose channel is exactly
`understanding`, whose acknowledgement flags are literally true, and whose
application cap is exactly `$5.00`. An unverified numeric hard-stop value is
rejected rather than treated as evidence. The editing path uses the same
shape with channel `editing`; the approvals are not interchangeable.

Offline evidence only:

```text
py -m pytest -q tests/test_video_workbench_ai_credential_cost_gate.py tests/test_video_workbench_ai_google_w35.py --tb=short
136 passed in 10.95s
py -m pytest -q [affected understanding/transport/controlled/UA-3 suite]
353 passed in 154.05s
py -m pytest -q --junitxml=artifacts/bounded-billing-risk-20260922/full-regression.xml
4224 passed, 1 warning, exit 0
```

The full-regression XML reports `failures=0`, `errors=0`, `skipped=0`; log,
XML, exit code and metadata are retained under
`artifacts/bounded-billing-risk-20260922/`. The warning is the existing pytest
JUnit `record_property` compatibility warning. Review was author static review
plus test/artifact reconciliation, not an independent audit.

This checkpoint does not deliver account-side billing controls, invoice
reconciliation, live credential access, provider activation or real model
compatibility. A fresh exact approval is still required before any real
understanding attempt.

## Model-Independent Offline Capability Catalog — 2026-09-22

This is a read-only capability directory, not a provider registry. The
catalog is exposed by `video_workbench/ai/understanding_catalog.py` only to
offline tests and documentation; the ordinary `AIWorkflow.profiles` mapping
remains empty. A user-selected model is preflighted on its own entry. There is
no automatic fallback or model switching.

The local input boundary is unchanged for every candidate: a complete,
server-owned silent H.264 MP4, at most 8 MiB and 10 seconds, full-source only,
with `preserve_source` unchanged. No long-video packaging, clipping,
transcoding, frame extraction, audio mixing or resampling is introduced here.

| Layer | Provider/model | Input modes | Structured output / text path | Readiness | Pricing and retention evidence | Availability |
| --- | --- | --- | --- | --- | --- | --- |
| Gemini | `google/gemini-3.8-flash` | native video file, file ID | JSON schema documented; raw `steps[].model_output.content[].text` | Files must be explicitly `ACTIVE` | Video-input price is not published separately; account retention/region unverified | **blocked** |
| Qwen | `qwen/qwen-vl-video-candidate` | native video/file or frame sequence candidate | Provider-specific path not sufficiently evidenced | Provider readiness not verified | Price, retention and regional evidence incomplete | **blocked** |
| Doubao | `doubao/doubao-video-understanding-candidate` | `file_id`, `video_url` candidate | Structured response path not sufficiently evidenced | `ACTIVE` is retained as a verification target; not treated as proven | Price, retention and regional evidence incomplete | **blocked** |
| OpenAI GPT | `openai/gpt-4o` | frame sequence only | Text/JSON response is documented for text/image workflows | No video-file readiness path | Video billing and account retention must be rechecked for a future frame contract | **blocked** |
| GLM | `glm/glm-video-unknown` | none admitted | unknown | unknown | Official protocol/price/retention evidence missing | **unverified** |
| MiniMax | `minimax/minimax-video-unknown` | none admitted | unknown | unknown | Official protocol/price/retention evidence missing | **unverified** |

The strict rule is fail-closed: a missing key protocol, price category or
retention/region fact keeps an entry blocked. The Gemini text-input price is
not copied into a video-input field. `gemini-omni-1.1-flash` and Veo 3.1 are
kept outside this directory's understanding layer because their documented
roles are video generation/editing, not the understanding interface. OpenAI
frame extraction is a separate input-contract proposal and is not implemented
in this package.

Official evidence ledger (accessed 2026-09-22): Google Gemini video
understanding, Files API, Interactions API and pricing pages; Alibaba Cloud
Model Studio Qwen multimodal/video documentation; Volcengine/BytePlus Doubao
multimodal file/video documentation; OpenAI vision/image-input documentation.
The Qwen and Doubao entries intentionally remain blocked where the public
materials did not prove the complete protocol, price and retention chain for
this product. GLM and MiniMax have no sufficient official chain recorded here.

Offline evidence: `tests/test_video_workbench_understanding_catalog.py` covers
all layers, Gemini's unknown video price, ACTIVE gating, OpenAI's frame-only
classification, no-fallback preflight and defensive copies. These tests use
no network, credentials or provider registry and do not establish live model
compatibility or output quality.

## Final Live-Call Preflight Evidence — 2026-09-22

This is an audit and official-documentation checkpoint only. No credential was
read, no provider was enabled, no private media was uploaded and no request was
sent.

### Officially qualified candidate

The first understanding candidate is **`gemini-3.8-flash`**. Google's model
page lists it as a stable model with text, image, video, audio and PDF inputs,
text output, structured outputs and configurable thinking levels (`low`,
`medium`, `high`). The model page also lists a 1,048,576-token input limit and
65,536-token output limit. The model page does not establish GenBox's local
H.264, silent-audio or ten-second policy; those remain stricter product-side
guards. Source: Google AI for Developers, *Gemini 3.8 Flash*, accessed
2026-09-22.

### Interface and video protocol

- Interface: `POST /v1beta/interactions` at the Gemini API endpoint, with the
  model id above and input content containing a video plus text. The official
  video-understanding guide demonstrates Files upload, file polling and an
  Interactions request using the file URI and MIME type.
- File path: upload through the Files API, poll `files.get`, and refuse to
  submit until the file state is explicitly `ACTIVE`. `PROCESSING` is not
  usable; `FAILED` is a terminal preparation failure. The official File API
  resource defines these states.
- Input limits from the official guide are broader than GenBox's boundary:
  File API up to 20 GB paid/2 GB free, inline data under 100 MB, and short
  inline videos under one minute. GenBox remains limited to a complete,
  locally validated, silent H.264 MP4 of at most 10 seconds and 8 MiB. No
  long-video upload, clipping, transcoding, audio mixing or
  `preserve_source` change is allowed.
- The official guide documents `video/mp4` MIME input but does not guarantee
  every H.264 encoder/profile or verify silence. Codec and silent-output
  compatibility therefore remain live evidence items, not claims of support.

### Response and failure semantics

The official Interactions resource defines `in_progress`, `requires_action`,
`completed`, `failed`, `cancelled` and `incomplete` statuses. `incomplete` is
the documented incomplete-result/truncation path (for example max-token
exhaustion); the older `budget_exceeded` status is documented as deprecated in
favor of `incomplete`. A non-streaming response is one interaction object with
a `steps` array. The documented text success shape is a `model_output` step
whose content contains a text item; the convenience `output_text` field is not
used as a substitute for validating the raw REST envelope. Unknown status,
missing steps, multiple/ambiguous model-output paths, refusal/error payloads,
or truncated/incomplete results remain safe rejects. Agentic processing may add
`processing_call`, `processing_result` and thought steps; the first bounded
short-clip attempt therefore stays on the documented static path and retains
the existing strict single-model-output parser.

### Pricing and account evidence

The official pricing page lists `gemini-3.8-flash` standard paid pricing as
$0.75 per 1M input tokens and $3.75 per 1M output tokens (including thinking
tokens) through December 31, 2026, changing to $1.50/$7.50 on January 1, 2027.
The model page confirms that video is an accepted input type, but the pricing
table does **not** publish a separate video-input price or an explicit
text/image/video/audio price breakdown for this model. Therefore
`video_input_usd_per_1k` remains **UNKNOWN** and the text-input price must not be
copied into it. The cost gate must continue to reject a real call until the
applicable video-input billing rule is independently verified.

`gemini-omni-1.1-flash` is recorded as a separate video-generation/editing
Provider, not as the understanding interface. Its official pricing row is
$1.50 per 1M input tokens for text/image/video/audio, $9.00 per 1M text output
tokens and $17.50 per 1M video output tokens. Veo 3.1 is a separate per-second
video-generation Provider with audio: Standard is $0.40/sec at 720p/1080p and
$0.60/sec at 4K; Fast is $0.10/$0.12/$0.30; Lite is $0.05/$0.08 and does not
support 4K. Neither Omni nor Veo prices are part of the independent $5
understanding budget.

These figures are official price-card evidence only; the applicable
account/tier, region, project billing mode, video-input treatment and effective
date must still be verified immediately before any call.

Google documents that ordinary alerts-only budgets do not automatically cap
usage. Google also documents project/service spend caps for eligible Gemini API
projects, but says enforcement is estimated, not instant, and in-flight
requests may still accrue charges. Therefore the application cannot
technically guarantee a hard `$5` invoice ceiling. A valid account-side spend
cap or equivalent stop, project scope, propagation state and overage posture
must be supplied and independently checked. `verified` fields remain
declarations, not billing proof.

### Final preflight checklist

| Item | State before a real call |
| --- | --- |
| Code-enforced input ownership, complete silent MP4, <=10s, <=8MiB, no subrange | **Ready offline** |
| No long-video upload, no transcode/clip/mix, preserve_source unchanged | **Ready offline** |
| Fixed model id and Interactions/Files protocol | **Officially documented; live compatibility untested** |
| File state ACTIVE before submit | **Code requirement; must be observed live** |
| Raw response status/steps/text validation | **Code-enforced strict reject policy** |
| Gemini 3.8 text input price | **Confirmed: $0.75/1M through 2026-12-31** |
| Gemini 3.8 output price including thinking tokens | **Confirmed: $3.75/1M through 2026-12-31** |
| Gemini 3.8 video-input price | **Unknown; must not reuse text price** |
| Omni/Veo generation pricing | **Separate Provider evidence; not in UA-2 budget** |
| Account-side <=$5 hard stop | **Missing; ordinary budget alerts are insufficient** |
| Real key read and Provider enablement | **Not approved** |
| One exact request authorization | **Not approved** |

Required user/account materials for a future approval: the selected Google
project and billing mode, the applicable paid/free tier and region, a current
price-card capture or export that explicitly covers **video input** for
`gemini-3.8-flash`, an account/project-scoped spend-cap or equivalent hard-stop
record with scope and effective time, and confirmation that no other consumer
shares the cap. These materials must not include the API key.

This checkpoint does not change DTOs, storage, providers, audio behavior or
`preserve_source`, and it does not authorize UA-3 or a real request.

## Offline Credential/Cost Wiring Checkpoint — 2026-09-22

The approved UA-2 section 3.2 items 1-3 are wired offline on top of `a9cbbfc`.
This checkpoint uses synthetic credentials and isolated tests only. It did not
read a real key, contact a provider, enable a profile, or create a charge.

- `ServerCredentialLoader` accepts only the fixed server environment variable
  `GENBOX_UA2_UNDERSTANDING_KEY`. File paths, alternate names, import-time reads
  and default-path reads are rejected. Each loader permits one read only; an
  unset value raises the explicit unavailable state.
- An explicit isolated root and validated attempt id enable the durable
  `O_EXCL`/`fsync` marker. Existing markers, marker-directory/write failures and
  repeat consumption reject before any external factory/client path. The default
  controller remains unmounted and ordinary UI paths cannot opt in.
- The understanding channel keeps an independent 5 USD code cap. This is an
  admission bound, not a billing guarantee. Application counts and `verified`
  declarations do not prove an invoice or an account-side hard stop.

Evidence for this checkpoint:

- `tests/test_video_workbench_ai_credential_cost_gate.py`: **40 passed in 1.24s**.
- Related offline suite (credential/cost, understanding flow, REST, transport,
  process/browser isolation and provider credential contract): **201 passed in
  63.17s**, exit 0.
- Covered missing credentials, one-read/fixed-source enforcement, marker replay
  with zero client construction, marker-write failure, redacted marker fields,
  repeated permit consumption, missing/over-limit cost evidence and default
  unavailable behavior.

Review method: author self-review of implementation diff, tests and retained
evidence; not an independent audit. Full regression was not repeated in this
checkpoint. Real credential reading, real transport activation, billing
reconciliation, production enablement and first-call authorization remain
blocked.

Date: 2026-09-22. Only `GenBox-wb1-20260918`.
Parent `3c83430`; original source `af70747`; approval/contract checkpoint `c0d0da9`.
USER-APPROVED UA-2a-d, isolated offline implementation and acceptance ONLY.
Status: final focused tests PASS; both frozen full-repository runs returned
4124 passed/1 failed. The separate performance rerun passed, but the same
performance gate failed again in the authorized full rerun. Closure BLOCKED.
Two subsequently authorized targeted diagnostic rounds passed, and a third
full-collection/execution-only round reproduced the failure. A fourth authorized
collection bisection localized it to cumulative import volume (threshold ~62-68
test files), not a single module. No production fix was made.
After user-authorized memory release, the final full-repository regression
PASSED (4125 passed, 0 failed). The environment-sensitive blocker is RESOLVED.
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
  XML failures/errors/skipped 0. This initially suggested an environment/load
  hypothesis, not a proven cause. The later full rerun below reproduced the
  failure, so it cannot be dismissed as a single transient event or converted
  into a full-repository PASS. All original artifacts are retained.

  | Artifact | SHA-256 |
  | --- | --- |
  | `full-regression.log` | `7a852ed1205940eacd6720ac676c8261ad0ad469b623da69a8d569b26b3c22f8` |
  | `full-regression.xml` | `0b6c296428da877e798967b567be0e3289a89099c4d384235b99631788c8c12a` |
  | `full-run-meta.txt` | `2d9c5fc964f7bc72bd6a79c4c075c3b8d7f793e0bd80fa95af35173afa474aa7` |
  | `full-regression.exit.txt` | `4fa76b808b0441857562232acabf29490555d9e389f4509f2b240b0a5b5e3812` |
  | `timeline-performance-rerun.log` | `78dcdcb50033c272b7b53dc265900fd075974e2bf232e93678514327b7781626` |
  | `timeline-performance-rerun.xml` | `d0c0e7268e1a6408d3afdebeae4d7389aecb71bd20591c971120b8e50a094e6c` |
  | `timeline-performance-rerun.exit.txt` | `a9f58776a09b5dac438049683f24bf85764e0ff8e7455952456165c68c158627` |

### Authorized Full Rerun And Classification

- Started 2026-09-22 10:19:41.7495531 +08:00; ended
  10:55:18.2910321 +08:00. Pytest: **4124 passed, 1 failed, 1 warning in
  2132.34s**, exit **1**. Final XML: 4125 tests, 1 failure, 0 errors, 0 skipped.
  The warning remains JUnit record_property/xunit2 compatibility.
- Execution HEAD `99c6de49c459a28b03a5a2777c20b03128d850e2` differs from source
  freeze `7f2599bb2fd6a9cce48710ba1866000b78c11ea2` only in two evidence docs.
  Source/test/static diffs are empty. Before this run the worktree had no
  tracked changes, only the four preserved debug directories.
- Command:
  `python -u -m pytest -q --tb=short -r f --junitxml=artifacts/ua2-offline/full-regression-rerun.xml -W error::pytest.PytestUnhandledThreadExceptionWarning`.
- Same sole failing test and assertion: timeline performance line 179,
  `action_p95_ms <= 100`. First full run: P95 **118.2ms**, maximum **191.8ms**;
  second full run: P95 **114.7ms**, maximum **159.5ms**. The new value exceeds
  the unchanged threshold by 14.7ms. Warm project-open maximum/P95 was
  **63.1ms**, below its 2000ms threshold (first full run 58.7ms).
- Both reports record the same workbench JavaScript SHA-256:
  `fafa5333d9bd931fb09f39c1c0449a4caae7634501393a878bb865b9743cdc79`.
  The test measures 100 actual DOM/requestAnimationFrame interactions with
  metadata requests and preview refresh enabled. Its action count, source
  hashes and persisted-project checks occur before the failing assertion.
  The final browser-error assertion occurs after it and was not reached;
  do not infer that check passed.
- Classification: repeatable **full-suite-context interaction latency gate
  failure**, not an analysis protocol/authorization failure. The isolated
  pass establishes that the threshold can pass separately, not why it fails
  in the suite. Resource contention, accumulated process/resource state,
  ordering effects and an actual performance issue remain hypotheses.
  No synchronized resource trace or controlled order experiment exists here,
  so neither a root cause nor exclusion of a regression is established.
- Captured asyncio WinError 10054 connection-reset callbacks and Uvicorn
  graceful-shutdown timeout messages are retained in the log. They are
  observations, not demonstrated causes of the latency assertion.
- No further rerun, threshold relaxation, source/test/contract change or
  unrelated fix was performed. The full-regression acceptance blocker remains.

SHA-256, local `artifacts/ua2-offline/`:

| Artifact | SHA-256 |
| --- | --- |
| `full-regression-rerun.log` | `26a09cde2c094f983f2ef7345df0787826b11c90471d5ca73668a8611bd74e3f` |
| `full-regression-rerun.xml` | `af42500d98cb36f6950a6aa30126011dd89d0ba3d4bd78496b3def7681352001` |
| `full-rerun-meta.txt` | `d1184966e5788e3fcbb83ce30327dfd9b25577ef334d10482601113ca783a09c` |
| `full-regression-rerun.exit.txt` | `4fa76b808b0441857562232acabf29490555d9e389f4509f2b240b0a5b5e3812` |

The metadata preserves the start-time running entry; appended end/exit and
final XML establish that this run is finished and failed, not still pending.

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

Closure-pass author static re-review on 2026-09-22 checked the frozen analysis
allowlist, profile/transport closure, explicit root opt-in, exact callback
admission, durable-before-factory ordering and UA-3 provenance rejection.
It also reconciled final XML/exit/meta, both timing reports and unchanged source.
No new blocking finding in those inspected admission paths; the measured
performance failure remains open. This is author self-review, NOT an independent
audit or proof of live safety, billing control, model compatibility or quality.

## Bounded Timeline Diagnosis / 2026-09-22

USER-APPROVED: at most two targeted diagnostic rounds from `3bb55a0`;
production source/tests stay at `7f2599b`. No threshold relaxation, skipped
assertion, repeated full-suite run or unrelated optimization is authorized.
The preceding full failures remain acceptance evidence, not superseded by
a smaller passing run.

### Measurement And Static Review

- P95 is the nearest-rank sample at `ceil(n * .95) - 1`, index 94 for the
  100 actions. The test times actual clicks through the expected visible
  state and an additional animation frame. Opens, warmup and media import
  are outside the action sample. This is not a zero-network JS benchmark.
- Both historical reports contain 25 MoveRight, 50 Undo and 25 Redo samples.
  All samples above 100ms are MoveRight: 17 in the first full run, 12 in the
  second. There are no Undo/Redo samples above 100ms. Per-operation P95 below
  is diagnostic only; the acceptance gate still uses all 100 actions.

  | Run | Overall P95 | MoveRight P95 | Undo P95 | Redo P95 |
  | --- | ---: | ---: | ---: | ---: |
  | Original full failure | 118.2ms | 132.0ms | 59.0ms | 49.6ms |
  | Authorized full failure | 114.7ms | 142.2ms | 60.9ms | 66.9ms |
  | Diagnostic round 1 | 67.8ms | 81.1ms | 35.3ms | 35.3ms |
  | Diagnostic round 2 | 69.6ms | 83.3ms | 36.6ms | 35.7ms |
  | Diagnostic round 3 | 120.2ms | 149.3ms | 54.8ms | 51.1ms |

- Author traced `commitTimeline -> verifiedAsset -> GET /assets/{id} ->
  AssetService.asset -> _asset_authorized/_read_record`. MoveRight waits
  for fresh owner/reference/content verification before applying the draft;
  Undo/Redo restores history synchronously. Preview refresh then requests
  metadata/media again. `_read_record` verifies the actual content digest.
  None of these safety checks was bypassed, cached away or weakened.
- The test creates a new temporary root, service and browser. Its loopback
  lab joins the server thread and closes the service on exit. This reduces
  direct shared-project/browser-state explanations; it does not exclude
  process-global imports, native resources or machine-wide contention.

### Diagnostic Harness And Round 1

`scripts/timeline_performance_probe.py` is an opt-in local diagnostic harness,
not an application client or default pytest plugin. It executes the original
test expression/assertions unchanged. It records only synthetic test values,
request categories (no URLs/headers/body), initial click-handler timing,
animation-frame gaps, service asset-read duration and sampled resource counts.
Instrumentation can perturb timing; these runs are not replacements for an
uninstrumented frozen full acceptance run.

- Round 1: the entire immediately preceding timeline browser module, then
  the original performance test: **34 passed in 197.45s**, exit **0**.
  XML: 34 tests, 0 failures/errors/skips (XML timer 189.419s).
  Started 11:12:21, ended 11:15:41 +08:00. Overall P95 **67.8ms**,
  maximum **82.2ms**, maximum project-open time **49.2ms**.
- Each MoveRight had its initial metadata verification plus a subsequent
  preview metadata request. First-request header latency ranged **28.4-58.6ms**;
  initial synchronous click handling ranged **1.0-2.1ms**. The latter is
  NOT total JS time after async continuations. Fetch timing ends at response
  headers, not after body parsing/decoding. The trace localizes a material
  wait on the passing path; it does not prove the cause of historical failures.
- Across the whole round, available RAM was **555,827,200-1,533,440,000 bytes**,
  sampled system CPU averaged **28.8%**, maximum **56.9%**. These are
  half-second samples, not attribution to a particular action or evidence
  of a peak-free machine. Low available RAM coexisted with a pass; it is
  not by itself a sufficient explanation. No unrelated process was stopped.
- Round 1 artifacts: `artifacts/ua2-performance/round1.log`, `round1.xml`,
  `round1.exit.txt`, `round1-meta.txt`, `round1-probe.json`.
  Round 2 adds test start/end markers to the diagnostic harness only.

### Round 2 And Bounded Conclusion

- Round 2 adds the preceding render, render-acceptance, restart-browser and
  storage-fault modules before timeline-browser/performance. This covers an
  81-test contiguous execution suffix from the prior full XML, not all earlier
  imports or executed predecessors. **81 passed, 1 warning in 362.58s**,
  exit **0**; XML 81 tests, 0 failures/errors/skips. The warning is the existing
  `record_property`/xunit2 compatibility warning.
  Started 11:17:43, ended 11:23:48 +08:00.
- Overall P95 **69.6ms**, maximum **99.7ms**, maximum open time **76.9ms**.
  First MoveRight metadata header latency **29.1-71.4ms**; initial synchronous
  handler **1.1-2.6ms**. Again, these do not establish historical causality.
- Whole-round available RAM **521,953,280-2,157,723,648 bytes**; sampled
  system CPU mean **31.6%**, maximum **60.8%**. The performance test's own
  22 resource samples show RAM **1,214,005,248-1,781,207,040 bytes** and CPU
  mean **39.1%**, maximum **51.4%**. The final sample reports zero pytest
  descendants; that is not proof of no earlier leak or no external contention.
- Both rounds use Python **3.14.3**, and captured browser measurements identify
  Windows 10 / HeadlessChrome **145.0.7632.6**, 16 logical CPUs, matching the
  historical reports. Same `workbench.js` hash as both full failures.
  Browser `deviceMemory=8` is a browser hint, not measured physical RAM.
  No environment standard, affinity, priority, cache, running service or
  unrelated process was changed for these experiments.
- **Excluded within these observations:** incorrect P95 indexing, an open-time
  failure, Undo/Redo being the >100ms samples, a source/test change between the
  full failures and diagnostics. The immediate predecessor and expanded
  81-test suffix did not reproduce the failure under sampled conditions;
  this does NOT prove they are harmless under full-suite accumulated state.
- **Unresolved:** full-collection import/global state, older executed-test
  resource accumulation, scheduler/disk/memory contention and repeated
  integrity/preview work on the actual hot path. Historical failures have no
  synchronized resource or request trace. No evidence supports removing
  revalidation, changing preview semantics or claiming a regression fixed.
- **Decision at that point:** stop after two rounds. No production/test/
  threshold change and no full rerun. The conditional post-fix full regression
  was not invoked because no justified fix/source freeze occurred. UA-2 full
  acceptance remained BLOCKED. This two-round stop was later superseded by the
  separately authorized Round 3 below; the original failures still stand.
- **Next minimum experiment, proposed only:** collect the whole suite but
  execute only the exact performance test, with the same opt-in probe and
  unchanged assertion (`-k` exact test name, without positional test files).
  Compare with these limited-collection runs to isolate collection/import
  effects from preceding test execution. If that fails, inspect collection
  state; if it passes, the next decision is a bounded predecessor bisection,
  not another blind full rerun. Neither experiment has been run or authorized
  beyond the exhausted two-round budget.

### Round 3 Collection-Only Repro

- USER-AUTHORIZED third diagnostic: collect the whole suite, execute only the
  exact performance test, unchanged assertion, no positional test files.
  `1 failed, 4124 deselected in 27.27s`, exit **1**. XML: 1 test, 1 failure,
  0 errors/skips (XML timer 16.509s). Started 11:52:58, ended 11:53:27 +08:00.
  Overall P95 **120.2ms** > 100ms, maximum **229ms**; maximum project-open
  time **77.9ms** passes 2000ms. This reproduces both historical full-suite
  failures with no predecessor test execution.
- Per-action: MoveRight P95 **149.3ms**, maximum **229ms**, **9** samples over
  100ms; Undo P95 **54.8ms** (max 56.6ms); Redo P95 **51.1ms** (max 53.0ms).
  Over-100 samples are again exclusively MoveRight.
- Server asset-read duration (the MoveRight hot path) worsened markedly:

  | Run | asset P95 | asset max | asset >85ms | overall P95 |
  | --- | ---: | ---: | ---: | ---: |
  | Round 1 | 45.8ms | 70.7ms | 0 | 67.8ms |
  | Round 2 | 37.9ms | 83.5ms | 0 | 69.6ms |
  | Round 3 | 74.4ms | 154.6ms | 8 | 120.2ms |

  The slowest MoveRight (229ms) had its first metadata request at 180.8ms while
  initial synchronous click handling was 2.2ms. Across all MoveRight actions,
  first metadata header latency averaged 65.5ms (max 180.8ms) versus the
  28.4-71.4ms range of the passing limited rounds. This localizes the wait to
  the in-process `/assets/{id}` verification, not the click handler or browser
  rendering.
- Collection-phase sampling was coarse: only 4 half-second samples over a
  ~2.15s observed span because the sampler thread itself was starved during
  collection. Those samples show CPU mean 17.2%/max 27.4%, available RAM
  ~1.10-1.23GB, threads growing 5 to 20, test RSS growing 60MB to 151MB, zero
  children. Do not over-read these sparse figures; they only show collection is
  import/CPU-light but not that it is side-effect free.
- Execution-phase sampling (25 samples, ~13.85s): system CPU mean 39.0%/max
  68%, available RAM min 562MB/max 1290MB, child count mean 5.08/max 8,
  threads 20 to 33, test RSS 175.9MB to 228.4MB. These do not prove a specific
  mechanism; they are similar in shape to the passing rounds and do not show a
  decisive machine-wide saturation spike.
- **Eliminated by Round 3:** preceding test execution is not a necessary
  trigger, because Round 2 executed an expanded predecessor set and passed,
  while Round 3 executed no predecessors but still failed after full collection.
  Combined with Round 1/2, the effect correlates with full-test collection
  (all module imports), not with running the preceding tests.
- **Most likely remaining cause:** full collection changes process-global
  state, such as imported module singletons, cached objects, background
  threads/locks or memory footprint, and this slows the in-process asset
  verification path that MoveRight awaits. The measured server asset latency
  supports "the hot path itself gets slower", but the exact global-state
  mechanism is not isolated. No evidence supports removing revalidation or
  changing preview semantics, and no source change was made.
- **Next minimum experiment, proposed only:** with the same probe and
  unchanged assertion, collect a bisected half of the test modules while
  executing only the exact performance test, to locate which module import
  introduces the slowdown. This was run under the following Round 4.
- Round 3 artifacts: `artifacts/ua2-performance/collect-only.log`,
  `collect-only.xml`, `collect-only.exit.txt`, `collect-only-meta.txt`,
  `collect-only-probe.json`.

### Round 4 Collection-Volume Bisection

USER-AUTHORIZED continuation: bisect collected test modules, still executing
only the exact performance test, to find which import introduces the slowdown.
Same opt-in probe and unchanged 100ms assertion; no source/test change.

- Result: there is no single offending module. Halved collections pass, while
  larger collections reproducibly fail, identifying a collection-volume
  threshold rather than one import. Every failing run keeps Undo/Redo maxima
  below 100ms; only MoveRight crosses the gate.

  | Collection | Exit | Overall P95 | MoveRight P95 | MoveRight max | Undo max | Redo max |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: |
  | 6 files (R2) | 0 | 69.6ms | 83.3ms | 99.7ms | 40.7ms | 39.4ms |
  | 61 files (L1) | 0 | 66.9ms | 83.7ms | 102.8ms | 35.4ms | 35.5ms |
  | 62 files (R1) | 0 | 71.0ms | 85.5ms | 97.8ms | 36.6ms | 35.0ms |
  | 68 files | 1 | 117.2ms | 174.0ms | 179.9ms | 55.5ms | 66.0ms |
  | 75 files | 1 | 138.8ms | 166.4ms | 172.1ms | 58.3ms | 50.5ms |
  | 90 files | 1 | 124.4ms | 162.2ms | 169.8ms | 61.3ms | 63.7ms |
  | Full collection (R3) | 1 | 120.2ms | 149.3ms | 229.0ms | 56.6ms | 53.0ms |
  | Full collection (full2) | 1 | 124.5ms | 163.2ms | 200.2ms | 64.7ms | 56.1ms |

- The threshold lies between 62 and 68 collected test files. R1 (62 files)
  passes even though it contains the same boundary files that trigger when
  added to L1, which rules out a specific module and points to cumulative
  import footprint. Collection-phase peak process RSS was **151-163MB** for
  full collection versus **111-116MB** for the halves; execution-phase peak
  RSS was **218MB** versus **175-203MB**. Available RAM stayed low throughout
  (~376MB-1.2GB) on a machine with long-lived Python/Chrome processes.
- Proximate cause is unchanged: MoveRight awaits in-process asset verification
  (`/assets/{id}` to owner/reference/content checks), and the failing runs show
  server asset-read P95/max of 74.4/154.6ms (R3) versus 37.9/83.5ms or lower in
  passing runs. The larger aggregate import state coincides with that tail
  latency; the exact global mechanism (GC, memory/cache pressure, thread
  scheduling) is not isolated to one line. No asset safety check was weakened.
- **Eliminated:** P95 indexing, open-time, Undo/Redo, source/test drift,
  predecessor execution, a single-module import, and a pure one-off flake.
  Full collection failed 2/2 and 68/75/90-file subsets each failed, so the
  failure is reproducible at sufficient collection volume, not random noise.
- A mislabeled run `bisect-confirm-full-*` exists and must be disregarded:
  a harness invocation bug made it collect only the single performance test
  (it passed), so it is not full-collection evidence. It is retained with this
  note rather than deleted.
- **USER DECISION 2026-09-22 (option 1):** keep the existing 100ms P95 gate,
  do not isolate the performance test, and do not re-evaluate the criterion.
  UA-2 full acceptance is recorded as an environment-sensitive BLOCKER:
  the same gate passes on limited collections on this host but reproducibly
  fails at sufficient collection volume; both original full-repository failures
  remain valid. This decision changes no source, test, threshold or
  verification behavior. The two other options remain separate future proposals
  requiring fresh approval; this decision does not authorize test-infrastructure
  or contract changes.
- Round 4 artifacts: `artifacts/ua2-performance/bisect-{L1,R1,L1-repeat,68,75,90,full2,confirm-full}-*`.

### Final Regression After Memory Release

- USER-AUTHORIZED: release host memory, ensure >=3-4GB available, then rerun
  the full-repository regression once. User approved stopping Chrome (about
  1.7GB), Hermes CLI (343MB) and Word MCP (86MB). After closure, available RAM
  was **4.19GB**; before test start it was **4.04GB**.
- Full-repository regression, HEAD `7771671` (source/tests identical to frozen
  `7f2599b`), 2026-09-22 13:01:46 to 13:32:55 +08:00, **4125 passed,
  1 warning in 1866.76s**, exit **0**. XML: 4125 tests, 0 failures, 0 errors,
  0 skips. The warning is the existing `record_property`/xunit2 compatibility.
  The timeline performance test passed (XML time 10.797s); its assertion
  `action_p95_ms <= 100` was satisfied. The exact P95 value is not in the
  retained log/XML because this run did not use the diagnostic probe plugin;
  only pass/fail and duration are available. The gate is met.
- Artifacts: `artifacts/ua2-performance/final-regression.log`, `.xml`,
  `.exit.txt`, `.meta.txt`. SHA-256:

  | Artifact | SHA-256 |
  | --- | --- |
  | `final-regression.log` | `ee03d066a272d68d0a13a231959de9948349fa74042f47a9ac30f4aa17b0a08f` |
  | `final-regression.xml` | `4bf21ccb52d4033e5928dab512fd0f2d3dc8bd6e4d23df1ef066804898bba0d2` |
  | `final-regression.exit.txt` | `13bf7b3039c63bf5a50491fa3cfd8eb4e699d1ba1436315aef9cbe5711530354` |
  | `final-regression-meta.txt` | `838a421d97ea577c3c0f30332254af8699590a038cbd9b210f1c4873f8192a13` |

- Conclusion: the environment-sensitive blocker is resolved. The original
  failures were caused by cumulative import footprint on a memory-constrained
  host; with adequate available memory (>=4GB), the unchanged source, tests and
  100ms gate pass. UA-2 offline acceptance is no longer performance-blocked.

Reproduction commands (historical, do not automatically rerun):

```text
python -u scripts/timeline_performance_probe.py artifacts/ua2-performance/round1-probe.json -q tests/test_video_workbench_timeline_browser.py tests/test_video_workbench_timeline_performance.py --tb=short -r f --junitxml=artifacts/ua2-performance/round1.xml
python -u scripts/timeline_performance_probe.py artifacts/ua2-performance/round2-probe.json -q tests/test_video_workbench_render.py tests/test_video_workbench_render_acceptance.py tests/test_video_workbench_restart_browser.py tests/test_video_workbench_storage_faults.py tests/test_video_workbench_timeline_browser.py tests/test_video_workbench_timeline_performance.py --tb=short -r f --junitxml=artifacts/ua2-performance/round2.xml
python -u scripts/timeline_performance_probe.py artifacts/ua2-performance/collect-only-probe.json -q -k "test_warm_twenty_clip_open_and_one_hundred_visible_timeline_actions" --tb=short -r f --junitxml=artifacts/ua2-performance/collect-only.xml
```

PowerShell wrappers retained stdout/stderr, start/end, HEAD and final exit code.
All final XMLs are complete. `round1.exit.txt` uses `exit_code=0`;
`round2.exit.txt` contains `0`; `collect-only.exit.txt` contains `1`. Artifacts
are local ignored files, not uploaded or committed media. Round-1 harness lacks
only the later test-span markers. Frozen application/test identity is `7f2599b`;
execution HEAD is `3bb55a0` (diagnostic HEAD `d767d2f` for Round 3).
Performance test SHA-256:
`34310cb551a37e15c1379cfe62c0ef875cc4b4346be4aec1d1e27b020988d8a3`.
Final diagnostic harness SHA-256:
`760a22ca962418e2c69735879f18bb4918ffb639749df42644281b89b24522ee`.

Round 3 SHA-256 under `artifacts/ua2-performance/`:

| Artifact | SHA-256 |
| --- | --- |
| `collect-only.log` | `019b040e9d5cf0ebdfebdcce2b874808d77d8df79d387c732132f480ab0b33ac` |
| `collect-only.xml` | `6c2e77f676a3b7bf6f8e8d1cb43feff1206ee04589615a0471f8e086fd0fcbb1` |
| `collect-only.exit.txt` | `f1b2f662800122bed0ff255693df89c4487fbdcf453d3524a42d4ec20c3d9c04` |
| `collect-only-meta.txt` | `5ce1bd5421c6ad54403ecc6236c89675130a96d7fb8fc5ea2d86ba67aee21b63` |
| `collect-only-probe.json` | `03aad81ff1467b9cffed5a82efe73bbe7342fca77e321ae363dfad966eeb05fb` |

Round 4 SHA-256 (probe/log/xml only; exit/meta retained locally):

| Artifact | SHA-256 |
| --- | --- |
| `bisect-L1-probe.json` | `e4d1cd55ae895a369196793f08ab6715b9d2860136b3e28d67386a42680393cf` |
| `bisect-L1.log` | `9a612f7a75562289f3a5f326b89f5683245dc232319d9dd307b90850b21e5720` |
| `bisect-L1.xml` | `7406826837fdbbea4e450e5b9ec293352b800224c1fe6898dc349f0f998781c9` |
| `bisect-R1-probe.json` | `1b332f22334861d98f2e616b8dcf85828fdd818f0307e93f6c8eb20a5ad8f4b9` |
| `bisect-R1.log` | `3d142a9fc9f76f9d1c6c1e25811cd3d5019bf460b50ada96ea45184795afb1de` |
| `bisect-R1.xml` | `40903aaf14cdf8a44676c1415dfee94ab1e8b20e6468be0ab82b06105db6ec96` |
| `bisect-68-probe.json` | `d64de34c323ede2e164aac928f4fc6937c55b9cdf94ca705b19884ae416f23d7` |
| `bisect-68.log` | `8fa86a49a56fbd14e22d98ae5ea13939e2e423f81fbfb3abd363e4140336d8a0` |
| `bisect-68.xml` | `544b1307cbfe3784c0f6749b8601ab8bc31c3abe79cc52944ff8701720e12a58` |
| `bisect-75-probe.json` | `5dfa6525e9c2afd8fde1744ff35a44874d41d54a6b01ce953a0dff30a0cd832a` |
| `bisect-75.log` | `4519768728e2b36d05b7a27161c74da0a5bc07097b602de891508e34bc91c736` |
| `bisect-75.xml` | `6258a268f6d7711aa7b76dc576cb0bcce6d98abd611029d035297383789fdd7b` |
| `bisect-90-probe.json` | `169670ae9726c532fe0d881341d2a95cf2957915306763dc7234e030c0628862` |
| `bisect-90.log` | `bad6360c4b96b1f2f33fc190319bf00fe6e8c85e22c3362af09908a2647b48a2` |
| `bisect-90.xml` | `e008f8947a61a2a22e90790e1f6eff6ecd68150833146d8fae3be4fa55cfa837` |
| `bisect-full2-probe.json` | `04910dbf6560314e9b6dd177290d2ca640e76f76a86edc7418f7f7359047d4d5` |
| `bisect-full2.log` | `9adfd5cd7df9d010a689c2686a43dd6acd4331a6a296767b4ca81ccb514b9fbc` |
| `bisect-full2.xml` | `0b1e89e399fa3ffe60bbc4e0e042d99e6cde0525cb26ee325dfccd8a4c965dca` |

`bisect-confirm-full-*` is INVALID full-collection evidence (single-file
collection due to a harness invocation bug); its pass is disregarded.
`bisect-L1-repeat-*` corroborates the L1 pass and is retained without a table row.

SHA-256 under `artifacts/ua2-performance/`:

| Artifact | SHA-256 |
| --- | --- |
| `round1.log` | `65dc4699ca5d14ac4bf591ed807c8e8512cef59edf0814fb6c1744ea4f6c60bc` |
| `round1.xml` | `cd955c45807991da41429b34557042d089590b7ac62fbb27deaad425a9072ab4` |
| `round1.exit.txt` | `a9f58776a09b5dac438049683f24bf85764e0ff8e7455952456165c68c158627` |
| `round1-meta.txt` | `ef324ca2fce374b688091404324a0a8a902a6b37de56927608c4de1bd202fe69` |
| `round1-probe.json` | `3fcd952356d80beb601bdc2813ccd329aff254a6bc938743b65655efcf82631f` |
| `round2.log` | `0a590891973e14210d3e5e1ea509c0e6f21fb320ac36a6c7e353a5adfa1a8f07` |
| `round2.xml` | `ce6f20b37799caf78a22a8c398e714c79754fe76cb42a56b94f5dc6b72a5bbed` |
| `round2.exit.txt` | `13bf7b3039c63bf5a50491fa3cfd8eb4e699d1ba1436315aef9cbe5711530354` |
| `round2-meta.txt` | `8f17573eae45284770a9619f2400ae572ebb5ef756ead82bb1295a7499af064c` |
| `round2-probe.json` | `941f6ad5564a26304d435b2c769996b91e19433af3a77df5f952cfd52d052640` |

Review method: **author static review and artifact reconciliation, not an
independent audit**. Reviewed sample definition, operation handlers, asset
authorization/content verification, synthetic fixture isolation/teardown,
diagnostic redaction and unchanged production/test diff. No real Key or model
request was used. Existing synthetic audio fixtures test unchanged auxiliary
timeline behavior; this is not new audio capability or a preserve_source change.
Actual user capability is unchanged: isolated simulated suggestion review/
accept/manual/recovery and restricted analysis admission exist; default AI
profiles remain empty and real understanding/editing remain unavailable.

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

### Implemented Minimal Transport (offline acceptance only)

Status update 2026-09-22, after the user-approved minimal transport package:
`video_workbench/ai/understanding_transport.py` now provides
`ControlledUnderstandingHTTPTransport` matching the boundary above, minus
real-call authorization: one bounded POST to the qualified endpoint,
caller-supplied server-side key, injected `httpx` client factory,
`trust_env=False`, `follow_redirects=False`, `Timeout(60, connect=15)`,
streaming bounded reads (64KB chunks, 256KB response cap), 12MB request cap,
no retry/poll/fallback and a thread-scoped httpx/httpcore log filter.
`submit` returns `(status_code, raw_bytes)`; any I/O failure or oversized
response raises a bounded unknown error and never retries; non-200 statuses
are handed to the existing parser which rejects them. Integration is limited
to the existing `ControlledUnderstanding` zero-arg factory contract
(`lambda: transport.submit`); no default client, endpoint, profile, DTO,
storage or registry wiring exists and no credential is read anywhere.
Tests: `tests/test_video_workbench_ai_understanding_transport.py`, 12 passed
including a full isolated lifecycle through admission with a fake client;
related REST/controlled/transport suite 142 passed, exit 0 (see STATUS).
This remains an offline capability: real requests still require separately
approved credential injection plus external cost/account evidence.

### Proposed Next Package: Minimal Controlled Understanding HTTP Transport

Proposal only, NOT implemented or authorized by this diagnosis:

- One explicit server-side transport for the already qualified analysis
  model/protocol/endpoint; reuse the existing authority, durable task,
  parser and history boundaries. No new DTO, store, default client,
  public permission endpoint or Provider registration.
- Fixed TLS destination, no redirects, retries, model fallback or ambiguous
  resubmission; bounded request/response and actual I/O deadlines. Persist
  the existing possible-submission boundary before constructing the client.
- Complete synthetic silent short-clip envelope only. No subrange packaging,
  audio work, remote Files path or real edit/UA-3 extension.
- First implementation/testing would use a local fake transport with external
  egress denied; no actual Key read. Server-only credential injection needs
  a separately approved source/lifetime/redaction design before any real use.
- One real call still requires all six prerequisites below, including
  independently checked cost/account evidence and fresh exact-request
  authorization. Application permits and `verified` statements do not
  guarantee invoices or a hard billing ceiling. Unknown cost blocks sending.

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
and unrelated files. The bounded billing-risk permit path is offline-complete;
the latest frozen-source evidence is `4224 passed, 1 warning, exit 0` under
`artifacts/bounded-billing-risk-20260922/`. The risk acceptance does not remove
the requirement for a fresh exact live-call authorization, server-side Key
access, external protocol/account evidence or billing reconciliation.
The model-independent catalog remains offline-only; prior UA-1/U1-U3/Omni/
W3-5 checkpoints remain unchanged.
The original failures are retained as historical evidence; they do not need
further investigation. On resume, first run
`PYTHONPATH=. python -m pytest -q
tests/test_video_workbench_understanding_catalog.py`, then re-check the
selected model's official protocol, price category and retention/region
evidence. The next step is a separately authorized real-call preflight
decision, not an automatic live request. Do not repeat
UA-1/U1-U3/Omni/W3-5 research or implement transport without fresh approval.
OpenAI frame extraction also requires a separate input-contract proposal. The
transport section is a separately approvable scope proposal, not authority to
access credentials, send requests or enter UA-3.
After this checkpoint STOP; no live request, fees, Key read,
private upload, Provider activation, retry/model switching, audio/preserve_source
change, push or release.
