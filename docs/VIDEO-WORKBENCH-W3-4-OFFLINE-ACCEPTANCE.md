# W3-4 Offline UI Evidence

## WSP-3 D2 Candidate Review Addendum — 2026-09-24

Functional source `1e8a5b6415281fc2c5d2bfa8af2f42370ae4b761` extends the
already accepted offline comparison surface without changing the W3-4 API or
storage contract:

- current-project task results are the sole candidate directory;
- D2 shows previous/next navigation and `n / total` position;
- source-only, candidate-only and side-by-side A/B views use the existing
  authenticated source and private candidate content reads;
- switching candidates revokes prior Blob URLs and sends no submission,
  consent, accept or discard request;
- the UI states why accept is allowed or blocked, including unsaved project,
  unsaved manual intent and stale project revision;
- accept still creates a populated new project while the source project remains
  byte-for-byte unchanged; discard does not claim physical deletion; and
- an unknown accept/discard response is reconciled only after an explicit read
  action and is never automatically resubmitted.

Offline focused evidence:

```text
C:\Python314\python.exe -m pytest -q tests/test_video_workbench_ai_browser.py
24 passed in 173.01s

C:\Python314\python.exe -m pytest -q tests/test_video_workbench_ai_candidate_api.py
10 passed in 27.19s

C:\Python314\python.exe -m pytest -q tests/test_video_workbench_workspace_browser.py
5 passed in 14.76s
```

`node --check static/js/workbench.js` and `git diff --check` passed. Existing
desktop and 390px browser coverage includes authenticated private preview,
source-project immutability, accept/discard confirmation, lost-response
reconciliation, no horizontal overflow and Blob URL cleanup. Added coverage
proves multiple candidates, D2 auto-selection, A/B modes, navigation count,
read-only switching and explicit eligibility reasons.

The one full-repository regression required after source freeze is still
pending. It was intentionally not started when pre-run available physical
memory measured `1.63 GB` and then `1.33 GB`, below the previously accepted
`3-4 GB` performance-test stability floor. This is an environment gate, not a
reported test pass or failure. Resume by releasing memory, confirming no pytest
process exists, and running one durable full regression with log, JUnit XML,
exit code and runtime metadata. Do not retry merely to hide a failure.

Review method is author static review plus isolated browser/API evidence, not an
independent audit. The default capability remains unavailable; all candidates
used here are synthetic and visibly non-live. No real credential, request,
upload, Provider, fee, retry, model switch, audio expansion or
`preserve_source` change is included.

## AI-First Closure Recheck — 2026-09-22

Resumed from local checkpoint `36896c0` without redoing the approved UA-2
credential/cost work. The W3-4 offline AI-first surface was rechecked against
the existing contracts and APIs; no new DTO, storage, provider, dependency,
audio or `preserve_source` change was made.

The user-visible offline flow remains:

```text
素材/源区间 -> 七个 preset 或自由提示词 -> 目标描述/修改清单/保留清单
-> 能力预检与明确确认 -> 任务状态/刷新对账 -> 原片与私有候选比较
-> 明确接受（新工程）或放弃
```

Focused AI-first/browser/API recheck:

```text
python -m pytest -q tests/test_video_workbench_ai_browser.py tests/test_video_workbench_ai_api.py tests/test_video_workbench_ai_candidate_api.py tests/test_video_workbench_ai_p4_http.py -W error::pytest.PytestUnhandledThreadExceptionWarning
47 passed in 179.32s
```

The frozen-source full regression on the current checkpoint completed with
`4177 passed, 1 warning, exit 0` in `1872.13s`. The warning is the existing
`record_property`/JUnit `xunit2` compatibility warning. Local artifacts are
under `artifacts/w3-4-ai-first-20260922/`; they are evidence only and are not
published. The run did not read a real key or contact a provider.

Audit classification for this checkpoint:

- **Required and closed offline:** material/source-range selection, seven
  preset IDs plus free instruction, manual intent save/restore with
  `target_origin=manual`, dirty-project protection, stale confirmation
  invalidation, explicit unavailable state when profiles are empty, isolated
  synthetic analysis/task/candidate flow, original/private comparison,
  accept-as-new-project, discard, refresh/reconnect reconciliation, and no
  automatic resubmission or adoption.
- **Current contract:** existing material, interval, analysis, consent,
  history, task, candidate and accept APIs are reused; simulated results remain
  explicitly synthetic and never become online success.
- **Deferred or externally blocked:** real understanding transport, real model
  quality, exact provider protocol/retention/cleanup evidence, account-side
  cost evidence, real credential read, provider activation and UA-3 editing.

Review method is author static review plus focused/full regression evidence, not
an independent audit. This recheck closes no W3-3 or W3-5 live gate and does not
authorize a real AI request.

Date: 2026-09-21. G1 approval `5c82016`, source baseline `eda96ea`.
U1 `3c84b4a`, U2 `2fe655e`, U3 `ddeaef9`; prompt source button correction
`ad710a8`, pre-mount cleanup correction/frozen source `7cabae1`.
Status: G1 W3-4 offline UI substage PASS; frozen-source full regression PASS.
This is NOT W3-3, W3-5 or WB-3 live acceptance.

## Delivered Surface

| User action | Existing API | Evidence / boundary |
| --- | --- | --- |
| Select video clip and source interval | Existing project/assets/range workflow | Uses saved source identity; unsaved project blocks preflight |
| Seven preset IDs, free instruction, target and change/preserve lists | Project instructions POST/GET and history | Real local save/restore; `manual` provenance; seven shapes covered |
| Inspect capability and parameters | Profiles | Default empty/unavailable; only explicit isolated fixture injection executes |
| Review plan, explicitly consent and submit | analysis/edit-plans, consents, submissions | Bound disclosure; separate analysis/edit consent; input/context changes invalidate old UI confirmation |
| Inspect/cancel/reconcile tasks | tasks, cancel, history | Refresh reads durable records; lost response never resubmits |
| Review simulated analysis | analyses result/accept | No implicit target adoption; `none`/`low` ambiguity only, server still authoritative |
| Compare original/private candidate | candidates, consent/plan reads, authenticated content | Blob URLs only; 64 MiB cap; source interval; no key-bearing URL |
| Accept or discard candidate | candidates accept/discard | Accept forks a populated project, original unchanged; discard retains bytes |

Six preset IDs plus free edit: `local_add`, `local_remove`, `local_replace`,
`attribute_change`, `global_change`, `complex_edit`, `free_edit`.
Manual editing remains auxiliary. No diffusion parameters, model weights,
new DTOs, persistence workflow, libraries or audio processing were introduced.

## Focused Evidence

```text
python -m pytest -q tests/test_video_workbench_ai_browser.py tests/test_video_workbench_ai_api.py tests/test_video_workbench_ai_candidate_api.py tests/test_video_workbench_ai_p4_http.py -W error::pytest.PytestUnhandledThreadExceptionWarning
46 passed in 230.79s
```

Navigation repair refreeze: same command plus `tests/test_dock_lock_browser.py`,
including the new pre-mount-leave regression: **48 passed in 214.41s**.

Playwright Chromium operates against real loopback FastAPI/temporary storage,
not browser-mocked success responses. Only fault/limit cases intercept selected
responses. Source/output are the repository's synthetic silent H.264 fixture.
Injected callbacks return synthetic analysis or copy that fixture: they DO NOT
prove semantic editing, model understanding, cloud compatibility or visual quality.
No real provider credentials are needed or read by the lab.

Desktop 1440x900 and narrow 390px screenshots are generated by the tests:
`u1-1440.png`, `u1-390.png`, `u3-accept-1440.png`, `u3-discard-390.png`.
Tests assert no horizontal overflow, video decode readiness, authenticated
candidate requests, blob URLs and revocation, no source-project mutation,
default unavailable, manual provenance, restore, seven preset shapes, dirty
protection, stale parameters/ranges/instructions, late consent cancellation,
separate analysis acceptance/edit authorization, missing POST response
reconciliation and preview-size rejection without calling media corrupt.

## Necessary Integration Repair

The already approved A1 contract requires digest-free browser selections.
Previously `AIViews` passed those directly to an internal digest-requiring
validator, while its HTTP test supplied the internal digest itself.
`_wire_selection` now resolves authorized asset digests server-side, rejects
browser-supplied digests and delegates to unchanged core validation.
The HTTP fixture now uses the public contract. Both analysis and edit have
positive/negative regression coverage. This is an implementation correction,
not a production DTO or source-binding contract amendment.

## Review Method

Separate author self-review, not an independent person/agent audit:

- Dynamic instruction/model/target fields render through `textContent`, not HTML.
- No AI prompt, credential, remote handle, candidate URL or task copy is written
  to browser storage. Existing project IDs alone permit server-side discovery.
- New AI routes remain under existing authentication/CSRF/ownership guards.
- Grant and submit are separate guarded boundaries; modified context after grant
  prevents this UI from proceeding to submit. Unknown outcomes require reads.
- No automatic submission retry, model switching, result adoption or publication.
- Candidate preview uses authenticated fetch, bounds streamed bytes and releases
  memory URLs on close, selection/context change, disposal and route exit.
- Existing production registry, Google/W3-5 paths and strict audio semantics are
  unchanged. The lab starts without importing the user's main runtime/config.

The completed frozen-source result below closes the offline regression gate.
Full regression does not grant live scope.
The first full run at `ddeaef9` was stopped before completion when review found
the source-button refresh defect; it already showed failures whose details were
not yet emitted. It is NOT counted as a completed regression. The fixed source
adds a direct prompt-entry browser test and requires a fresh full run.
The next run at `ad710a8` was also stopped after reproducing a navigation
regression: global navigation invokes workbench `leave()` before its first
mount, and the new cleanup accessed an undefined root. The follow-up guards
unmounted leave and adds coverage. The independently rerun Dock test now passes;
only the subsequent full run can establish the final repository result.

## Frozen-Source Recovery Run

Recovery on 2026-09-21 confirmed HEAD
`7cabae122e35c97c9dfddb77ceb19573b98bcdf0`, only `docs/STATUS.md`
modified, no staged changes and the four pre-existing `tmp-debug-media*`
directories retained. No pytest or workbench lab process remained.
The previous run on this same source was interrupted: no final XML or durable
full-run log existed. Its partial console progress is not a completed result.

A new run started at 2026-09-21 19:26:49 +08:00 on unchanged source:

```text
python -u -m pytest -q --tb=short -r f --junitxml=artifacts/w3-4-offline/full-regression.xml -W error::pytest.PytestUnhandledThreadExceptionWarning
```

PowerShell captures stdout/stderr with `Tee-Object` to
`artifacts/w3-4-offline/full-regression.log`, recording start/source identity
and the final timestamp/exit code. `full-regression.exitcode` is written only
after pytest terminates. These local ignored artifacts are not published.
Result: **3920 passed, 1 warning in 1791.05s (0:29:51)**.
Finished 2026-09-21 19:56:44 +08:00, process exit code **0**.
Parsed final XML: **3920 tests, 0 failures, 0 errors, 0 skipped**.
The one warning is the existing render-envelope test's `record_property`
incompatibility with JUnit `xunit2` metadata; it is not a failed test or missing
functional assertion. No source correction was needed in this closure.

Local artifact SHA-256:

| Artifact | SHA-256 |
| --- | --- |
| `full-regression.xml` | `711e8d4871c059274328b14030b9b88bfecdcab9320907387bdd1e60e38def64` |
| `full-regression.log` | `ed6159d0a2d81a663ed942517170a88d0789d0ddd6d5a0cd49857ea013419b6e` |

Closure review checked source freeze, matching terminal/log/XML/exit-code
results, existing desktop/narrow synthetic screenshots and the documentation
boundaries. This is author verification, NOT an independent reviewer audit.
Only documentation changed after this full run. Existing browser/API assertions
were rerun as part of the whole suite, not replaced by screenshot inspection.
There is no unresolved W3-4 offline test failure. All real-model blockers below
remain unchanged. No real model call, Key read, upload or Provider activation
was performed.

Interruption recovery rule for any future rerun: inspect the process and log first.
If that invocation is still
running, follow it rather than starting a duplicate. If it terminated, compare
the log's final summary, exit-code file and XML totals. If any final evidence is
missing, retain the interrupted artifacts under a distinct attempt name and
rerun the command on the recorded frozen source with the same durable capture.
Do not alter the four debug directories or repeat G1/W3-5/Omni work.
This recorded invocation is complete; do not restart it merely to resume work.

## Local Acceptance Entry

The existing synthetic lab can be started with:

```text
python -B scripts/workbench_lab.py --port 8914 --dev-no-login
```

Earlier 2026-09-21 local checks: loopback health `ok`; AI profiles
`{"profiles":[],"execution_mode":"unavailable"}`. Entry:
`http://127.0.0.1:8914/#/workbench`.
It contains synthetic library media only, uses temporary storage, does not
register a model and does not require a browser key. Import the synthetic video
from its local library, select a source interval, save the project, then save a
manual intent. Model execution remains unavailable. Full fixture execution is
confined to tests, not injected into this default acceptance lab.
At this recovery no lab process remained; the URL is not claimed to be live.
Starting it again requires a fresh health/profile check before reporting it as
an available service.

## Remaining Boundaries

- Real understanding adapter is independently undelivered.
- W3-3 remains PARTIAL: C1/C2 and E1-E4 are not resolved by this interface.
- Real model result quality, exact transport qualification, external retention/
  cleanup and price/account hard-stop evidence remain unverified.
- `verified` declarations are not billing guarantees. Application code does not
  guarantee a USD 5 bill. No billing-system work was added.
- No real request, paid operation, private upload, Provider enablement, audio
  expansion, `preserve_source` change, push or release is authorized.

Next task: keep this offline substage closed; separately scope W3-3 C1/C2
production binding and exact adapter qualification before any live permission.
Real understanding remains independently undelivered. No new implementation
or live authorization is implied by this next-task description.

Resume only from the recorded source and final regression status. Do not repeat
G1 approval, rebuild W3-5/Omni, or call an offline fixture a working online model.
