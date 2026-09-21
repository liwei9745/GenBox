# W3-5 Controlled Live Preflight

Date: 2026-09-21. Baseline: `a958cea`.
Worktree: `GenBox-wb1-20260918`, branch `codex/wb1-baseline-20260918`.

最终状态：**离线修复完成情况待验收，真实调用仍被费用证据与重新授权阻塞**。

No real request is authorized in this continuation. Earlier live approval
cannot override the user's subsequent no-request instructions.

## Actual Outcome

- No Google API request, paid invocation, account lookup, private upload,
  Provider activation, original-project mutation, push or release.
- No real credential/configuration read, raw response or remote handle
  persisted. No live remote resource or generated candidate was created.
- No API charges caused by this continuation; account-wide charges are UNKNOWN.
- Offline tests produce temporary private fixture candidates, not online results.
- Four pre-existing `tmp-debug-media*` directories remain untouched/untracked.

Source evidence retained from the baseline, not re-measured in this repair:
`tests/fixtures/video_workbench/cfr-h264.mp4`, MP4/H.264, 198310 bytes,
2.000000 seconds, 640x360, 30 fps, one video stream, no audio; full decode
exited 0. Intended interval: [0, 2000000) microseconds, the entire fixture.
No source clipping, mixing or resampling is added.

## Three Necessary Gaps

| Gap | Offline repair | Online acceptance |
| --- | --- | --- |
| Synchronous result reception | Completed POST body retained; no interaction GET for `store=false`; streamed bounded JSON/MP4, model/ID/MIME/URI validation, duplicate JSON fields rejected | NOT RUN |
| Input readiness | Matching uploaded file must be ACTIVE; processing is count/deadline bounded; failed, unknown and mismatched states stop before submit | NOT RUN |
| Owned upload cleanup | Context-owned cleanup on return/failure; one DELETE of the confirmed upload, durable pending intent and sanitized failure codes | NOT RUN |

The three code gaps are repaired and offline-tested; user acceptance and live
compatibility remain unclaimed. Files upload is ONE logical upload: one start
POST and one upload/finalize POST. Interactions adds at most ONE POST.
Bounded readiness GETs are status observations, not upload/submission retries.
An uncertain synchronous result stops: no polling of an unstored interaction.

`W35AttemptJournal` exclusively creates and fsyncs an allowlisted local marker.
Every transport constructor, including a custom `client_factory`, requires
that journal and an exact controller-issued unused permit. The journal is
claimed and the permit consumed BEFORE any custom factory can execute.
No in-memory journal fallback or custom-factory admission exception remains.
Re-arm, repeated consumption, reuse of the claimed marker and reopening an
existing marker path are rejected. This protects the fixed authorized attempt,
not arbitrary new attempts created by a trusted operator.

Cleanup uses only the confirmed uploaded input name. Only 200/204/404 from
that bounded DELETE counts as clean. Failure or missing upload identity leaves
`cleanup_pending`, without automatic retry. Remote identities are memory-only:
crash recovery requires manual reconciliation, not listing or guessed deletes.
The cleanup authority does not include arbitrary generated-result URIs.
Remote generated-file retention remains a live evidence item.

## Cost Evidence Gate And Limits

`W35Controller.arm()` defaults to rejection unless typed evidence declares
ALL THREE independently verified: applicable price card, conservative
worst-case estimate, and account-side hard stop. Invalid/nonfinite amounts,
fractional overages, underestimation and a hard stop above USD 5 are rejected
without rounding. Approval must be literal true.

**The `verified` fields are external verification declarations, not Google
billing queries, authenticated evidence or a billing guarantee.** Setting them
true does not verify the underlying facts. No real evidence is supplied or
attested in this continuation; only tests use synthetic declarations.

1. **Application count:** one logical upload and one model submit per fixed
   attempt. This cannot bound the price of one request.
2. **Pre-call cost:** verify current model-specific rates and defensible maximum
   quantities for every charged category (input, thinking/text, video output),
   with overhead. Short input duration or average per-second rates do not
   establish a worst-case bound.
3. **Account control:** verify an effective hard spending/quota control for the
   selected account/project, remaining allowance, other consumers, in-flight
   charges, enforcement timing and overshoot. Alerts and rate quotas alone do
   not prove a dollar ceiling. Such a control is NOT proven available or
   configured for this account.
4. **Post-call cost:** actual charges require billing/usage reconciliation.
   Response usage is evidence, not necessarily the final bill. Unknown cost
   blocks further execution; owned cleanup remains separately bounded.

**This code cannot technically guarantee a USD 5 Google bill.** Without a
defensible worst-case bound and verified effective account control, do not arm.
No billing-system development or account setting changes are part of this task.

## Independent Review

Separate local static/test review pass, not a second-agent audit or live
qualification:

- Every factory has the same permit/journal gate; unauthorized custom factories
  are never invoked. Test-only injection cannot skip admission.
- Key is header-only, never a URL, journal field or receipt repr. Remote names,
  upload URLs and raw responses are memory-only. The standard httpx/httpcore
  loggers loaded by the client are filtered for the attempt thread; other
  threads are not globally muted. Synthetic DEBUG capture checks redaction.
  Custom instrumentation must not log raw requests; it is not a sandbox.
- No old `providers/google_video.py` path, registry wiring, public route,
  production DTO, `preserve_source` change or audio implementation.
- `AIRunner` and the unchanged candidate validator own private admission:
  authorization, full decode, duration/canvas and strict silence. Transport
  MIME/MP4 headers alone never qualify a candidate. No adoption callback.
- Cleanup status is independent from candidate task state: `completed` does
  not imply remote cleanup succeeded. Unknown identity stays pending.
- Journal write failure stops execution. A surviving pending marker blocks
  replay; remote handles intentionally are not reconstructed after a crash.

## Verification

New HTTP execution tests use `httpx.MockTransport`. An autouse guard rejects
real `HTTPTransport.handle_request`; constructor-only gate tests send nothing.

```text
python -m pytest -q tests/test_video_workbench_ai_google_w35.py -W error::pytest.PytestUnhandledThreadExceptionWarning
55 passed in 4.41s

python -m pytest -q tests/test_video_workbench_ai_google_w35.py tests/test_video_workbench_ai_omni.py tests/test_video_workbench_ai_omni_wire.py tests/test_video_workbench_ai_omni_fixture.py -W error::pytest.PytestUnhandledThreadExceptionWarning
196 passed in 26.47s

python -m py_compile video_workbench/ai/google_w35.py video_workbench/ai/omni_wire.py tests/test_video_workbench_ai_google_w35.py
PASS

git diff --check
PASS
```

Coverage includes synchronous private candidate reception, ACTIVE denial/count
and deadline exhaustion, submission disconnect/timeout/nonterminal response,
single cleanup/failure, download limits/MIME/interruption, duplicate JSON,
redaction, replay refusal and custom-factory admission denial.

Intermediate combination results: 162, then 168 passed before final review
fixes. They are superseded by the final-source run, not added to its count.
The historical full-repository 3837-test result belongs to `87b48d8`, not this
repair. No fresh whole-repository acceptance is claimed.

## Final Live Checklist And Resume

1. Fresh explicit user approval of the exact one-upload/one-submit attempt
   after reviewing the real cost evidence. Current permission is offline only.
2. Reverify current raw REST input/output and Files readiness/delete/download
   semantics for `gemini-omni-flash-preview`. Baseline official-page observations
   are historical, not fresh pricing or successful wire compatibility.
3. Confirm server-owned credential scope without printing it; only the approved
   synthetic silent H.264 fixture and <=10-second interval. Bind exact bytes
   and reviewed synthetic instruction to the private candidate plan.
4. Independently verify all three cost categories above before attesting.
   Do not treat a budget alert as a hard stop or reuse guessed estimates.
5. Fix one private local marker path for this authorization. Never remove it
   or choose a new path to replay an uncertain attempt. Retain the pending
   state if manual remote reconciliation is still required.
6. Use `run_with_transport` for owned cleanup and the unchanged candidate
   validator; no audio postprocessing, automatic retry/adoption or model switch.
7. Report actual stage outcomes, unknown vs confirmed charge, output
   qualification, local cleanup and remote cleanup separately.

Planned, NOT CALLED: Files start
`https://generativelanguage.googleapis.com/upload/v1beta/files`;
Interactions POST
`https://generativelanguage.googleapis.com/v1beta/interactions`.
Fixed model, Files-backed video and text; `background=false`,
`store=false`, `stream=false`. Status/download/owned deletion use allowlisted
HTTPS Google Files paths. Credentials never go into URLs.

Resume from the local checkpoint containing this report, with parent
`a958cea`; preserve unrelated files. Do not automatically execute on restart.
